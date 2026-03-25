"""Core validation logic for report rules and LLM-judge checks."""

import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from app.llm_client import LLMClient


REPORT_PATTERN = "*.md"


@dataclass(frozen=True)
class Rule:
    """One semantic rule validated by the judge LLM."""

    id: str
    criteria: str
    context: str = ""
    severity: str = "error"


@dataclass(frozen=True)
class RuleFile:
    """Parsed rule file with optional scope."""

    path: Path
    guild: str | None
    user: str | None
    rules: list[Rule]


@dataclass(frozen=True)
class ValidationResult:
    """Result of validating one report against one rule."""

    rule_id: str
    passed: bool
    explanation: str
    severity: str


@dataclass(frozen=True)
class ReportRuleCase:
    """Parametrized pytest case."""

    report_path: Path
    rule: Rule
    test_id: str


def _normalize(text: str | None) -> str | None:
    """Normalize values for stable case-insensitive matching."""
    if text is None:
        return None
    cleaned = text.strip().casefold()
    return cleaned if cleaned else None


def _iter_rule_files(directory: Path) -> list[Path]:
    """Return sorted YAML files in rule directory recursively."""
    return sorted(directory.rglob("*.yaml"))


def _extract_guild_from_path(rule_file: Path, source_dir: Path) -> str | None:
    """
    Infer guild from test case directory hierarchy.

    Example:
    - source_dir: .../test_cases
    - rule_file: .../test_cases/QA/user_rules.yaml
    - inferred guild: QA
    """
    try:
        relative_parent = rule_file.parent.relative_to(source_dir)
    except ValueError:
        return None
    parts = [part for part in relative_parent.parts if part not in (".", "")]
    return parts[0] if parts else None


def _extract_user_from_path(rule_file: Path, source_dir: Path) -> str | None:
    """
    Infer user from test case directory hierarchy.

    Example:
    - source_dir: .../test_cases
    - rule_file: .../test_cases/QA/Petrov.VS/user_rules.yaml
    - inferred user: Petrov.VS
    """
    try:
        relative_parent = rule_file.parent.relative_to(source_dir)
    except ValueError:
        return None
    parts = [part for part in relative_parent.parts if part not in (".", "")]
    if len(parts) >= 2:
        return parts[-1]
    return None


def _parse_rule_file(rule_file: Path, source_dir: Path) -> RuleFile | None:
    """Parse one YAML rule file into RuleFile."""
    try:
        raw = yaml.safe_load(rule_file.read_text(encoding="utf-8"))
    except OSError as exc:
        logging.warning("Cannot read rule file %s: %s", rule_file, exc)
        return None
    except yaml.YAMLError as exc:
        logging.warning("Invalid YAML in %s: %s", rule_file, exc)
        return None

    if not isinstance(raw, dict):
        logging.warning("Rule file %s is not a mapping", rule_file)
        return None

    parsed_rules: list[Rule] = []
    for item in raw.get("rules", []):
        if not isinstance(item, dict):
            continue
        rule_id = str(item.get("id", "")).strip()
        criteria = str(item.get("criteria", "")).strip()
        if not rule_id or not criteria:
            continue
        severity = str(item.get("severity", "error")).strip().lower()
        parsed_rules.append(
            Rule(
                id=rule_id,
                criteria=criteria,
                context=str(item.get("context", "")).strip(),
                severity=severity if severity in {"error", "warning"} else "error",
            )
        )

    if not parsed_rules:
        return None

    inferred_guild = _normalize(_extract_guild_from_path(rule_file, source_dir))
    inferred_user = _normalize(_extract_user_from_path(rule_file, source_dir))

    return RuleFile(
        path=rule_file,
        guild=inferred_guild,
        user=inferred_user,
        rules=parsed_rules,
    )


def load_rule_files(directories: list[Path]) -> list[RuleFile]:
    """Load and parse all rules from provided directories."""
    rule_files: list[RuleFile] = []
    for directory in directories:
        if not directory.exists():
            logging.warning("Rule directory does not exist: %s", directory)
            continue
        for path in _iter_rule_files(directory):
            parsed = _parse_rule_file(path, directory)
            if parsed:
                rule_files.append(parsed)
    return rule_files


def discover_reports(output_dir: Path) -> list[Path]:
    """Find report markdown files."""
    reports: list[Path] = []
    for path in sorted(output_dir.rglob(REPORT_PATTERN)):
        reports.append(path)
    return reports


def _report_matches_scope(report_path: Path, output_dir: Path, rule_file: RuleFile) -> bool:
    """Check if report path matches guild and user scope."""
    rel = report_path.relative_to(output_dir)
    rel_path = rel.as_posix()
    rel_path_norm = rel_path.casefold()
    parts = [part.casefold() for part in rel.parts]
    root_name = output_dir.name.casefold()

    if rule_file.guild:
        # Two valid layouts:
        # 1) output_dir = .../output, reports under output/QA/...  -> parts[0] == guild
        # 2) output_dir = .../output/QA, reports directly inside    -> root_name == guild
        if root_name != rule_file.guild and (not parts or parts[0] != rule_file.guild):
            return False
    if rule_file.user and rule_file.user not in rel_path_norm:
        return False
    return True


def match_cases(rule_files: list[RuleFile], reports: list[Path], output_dir: Path) -> list[ReportRuleCase]:
    """Generate report-rule cases for pytest parametrization."""
    cases: list[ReportRuleCase] = []
    for report in reports:
        rel_report = report.relative_to(output_dir).as_posix()
        for rule_file in rule_files:
            if not _report_matches_scope(report, output_dir, rule_file):
                continue
            for rule in rule_file.rules:
                cases.append(
                    ReportRuleCase(
                        report_path=report,
                        rule=rule,
                        test_id=f"{rel_report}::{rule.id}",
                    )
                )
    return cases


def _extract_json_object(text: str) -> dict[str, Any] | None:
    """Extract JSON object from a potentially noisy LLM response."""
    cleaned = text.strip()
    try:
        data = json.loads(cleaned)
        return data if isinstance(data, dict) else None
    except json.JSONDecodeError:
        pass

    match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def validate_rule(
    report_content: str,
    rule: Rule,
    prompt_template: str,
    client: LLMClient,
) -> ValidationResult:
    """Validate report content against a rule using judge LLM."""
    prompt = (
        prompt_template.replace("{{ rule_id }}", rule.id)
        .replace("{{ rule_criteria }}", rule.criteria)
        .replace("{{ rule_context }}", rule.context or "-")
        .replace("{{ report_content }}", report_content)
    )
    content, success = client.complete(prompt)
    if not success or not content:
        return ValidationResult(
            rule_id=rule.id,
            passed=False,
            explanation="Judge LLM call failed or returned empty output.",
            severity=rule.severity,
        )

    payload = _extract_json_object(content)
    if payload is None:
        return ValidationResult(
            rule_id=rule.id,
            passed=False,
            explanation=f"Judge returned non-JSON response: {content}",
            severity=rule.severity,
        )

    passed = bool(payload.get("passed", False))
    explanation = str(payload.get("explanation", "")).strip() or "No explanation provided by judge."
    return ValidationResult(
        rule_id=rule.id,
        passed=passed,
        explanation=explanation,
        severity=rule.severity,
    )
