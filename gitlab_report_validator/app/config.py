"""Configuration loading from environment."""

import os
from pathlib import Path

from dotenv import load_dotenv


load_dotenv()


def load_config() -> dict:
    """Load validator configuration from environment."""
    output_folder = os.getenv("VALIDATOR_OUTPUT_FOLDER")
    test_cases_folder = os.getenv("VALIDATOR_TEST_CASES_FOLDER")
    prompt_path = os.getenv("VALIDATOR_PROMPT_PATH")

    api_key = os.getenv("VALIDATOR_LLM_API_KEY")
    model = os.getenv("VALIDATOR_LLM_MODEL")
    api_base = os.getenv("VALIDATOR_LLM_API_BASE")

    timeout = int(os.getenv("VALIDATOR_LLM_TIMEOUT_SEC", "30"))
    temperature = float(os.getenv("VALIDATOR_LLM_TEMPERATURE", "0.0"))
    max_tokens = int(os.getenv("VALIDATOR_LLM_MAX_TOKENS", "8000"))

    for name, val in [
        ("VALIDATOR_OUTPUT_FOLDER", output_folder),
        ("VALIDATOR_PROMPT_PATH", prompt_path),
        ("VALIDATOR_LLM_API_KEY", api_key),
        ("VALIDATOR_LLM_MODEL", model),
        ("VALIDATOR_LLM_API_BASE", api_base),
    ]:
        if not val:
            raise ValueError(f"{name} is required. Set it in .env")

    return {
        "output_folder": Path(output_folder),
        "test_cases_folder": Path(test_cases_folder) if test_cases_folder else None,
        "prompt_path": Path(prompt_path),
        "api_key": api_key,
        "model": model,
        "api_base": api_base.rstrip("/"),
        "timeout": timeout,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }


def load_prompt_template(prompt_path: Path) -> str:
    """Load evaluation prompt template."""
    with open(prompt_path, encoding="utf-8") as f:
        return f.read()
