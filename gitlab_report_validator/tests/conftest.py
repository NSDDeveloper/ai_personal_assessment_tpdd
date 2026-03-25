"""Pytest configuration and parametrization for report validator."""

from pathlib import Path

import pytest
from app.config import load_config, load_prompt_template
from app.llm_client import LLMClient
from app.validator import ReportRuleCase, discover_reports, load_rule_files, match_cases


def pytest_addoption(parser: pytest.Parser) -> None:
    """Register CLI options used by test discovery."""
    parser.addoption(
        "--output-dir",
        action="store",
        default=None,
        help="Path to output folder with generated markdown reports.",
    )
    parser.addoption(
        "--test-cases-dir",
        action="store",
        default=None,
        help="Path to utility-specific test_cases directory.",
    )


@pytest.fixture(scope="session")
def validator_config(pytestconfig: pytest.Config) -> dict:
    """Load validator config and apply optional CLI overrides."""
    config = load_config()
    output_override = pytestconfig.getoption("--output-dir")
    test_cases_override = pytestconfig.getoption("--test-cases-dir")

    if output_override:
        config["output_folder"] = Path(output_override)
    if test_cases_override:
        config["test_cases_folder"] = Path(test_cases_override)
    return config


@pytest.fixture(scope="session")
def llm_client(validator_config: dict) -> LLMClient:
    """Create judge LLM client."""
    return LLMClient(
        {
            "api_base": validator_config["api_base"],
            "model": validator_config["model"],
            "api_key": validator_config["api_key"],
            "timeout": validator_config["timeout"],
            "temperature": validator_config["temperature"],
            "max_tokens": validator_config["max_tokens"],
        }
    )


@pytest.fixture(scope="session")
def prompt_template(validator_config: dict) -> str:
    """Load validation prompt template."""
    return load_prompt_template(validator_config["prompt_path"])


def _build_cases(config: dict, framework_root: Path) -> list[ReportRuleCase]:
    """Build report-rule combinations for pytest parametrization."""
    global_cases_dir = framework_root / "test_cases"
    utility_cases_dir = config["test_cases_folder"]
    output_dir = config["output_folder"]

    rule_dirs = [global_cases_dir]
    if utility_cases_dir and utility_cases_dir.resolve() != global_cases_dir.resolve():
        rule_dirs.append(utility_cases_dir)

    rule_files = load_rule_files(rule_dirs)
    reports = discover_reports(output_dir)
    return match_cases(rule_files, reports, output_dir)


def pytest_generate_tests(metafunc: pytest.Metafunc) -> None:
    """Parametrize report_rule_case fixture dynamically."""
    if "report_rule_case" not in metafunc.fixturenames:
        return
    config = load_config()
    output_override = metafunc.config.getoption("--output-dir")
    test_cases_override = metafunc.config.getoption("--test-cases-dir")
    if output_override:
        config["output_folder"] = Path(output_override)
    if test_cases_override:
        config["test_cases_folder"] = Path(test_cases_override)

    framework_root = Path(__file__).resolve().parent.parent
    cases = _build_cases(config, framework_root)
    metafunc.parametrize("report_rule_case", cases, ids=[case.test_id for case in cases])
