"""Configuration loading from environment."""

import os
from pathlib import Path

from dotenv import load_dotenv


load_dotenv()

PLACEHOLDER = "{{ user_gitlab_activity_file }}"
FILE_PATTERN = "*.json"


def load_config() -> dict:
    """Load configuration from environment. Raises ValueError on missing required vars."""
    input_folder = os.getenv("EXTRACT_FOLDER")
    output_folder = os.getenv("ANALYSIS_FOLDER")
    prompt_path = os.getenv("ANALYSIS_USER_PROMPT")
    system_prompt_path = os.getenv("ANALYSIS_SYSTEM_PROMPT")
    api_key = os.getenv("ANALYSIS_LLM_API_KEY")
    model = os.getenv("ANALYSIS_LLM_MODEL")
    api_base = os.getenv("ANALYSIS_LLM_API_BASE")
    timeout = int(os.getenv("ANALYSIS_API_TIMEOUT_SEC", "60"))
    attempts = int(os.getenv("ANALYSIS_ATTEMPTS_NUMBER", "3"))
    parallel_requests = int(os.getenv("ANALYSIS_PARALLEL_REQUESTS_NUMBER", "3"))
    temperature = float(os.getenv("ANALYSIS_LLM_TEMPERATURE", "0.2"))
    max_tokens = int(os.getenv("ANALYSIS_LLM_MAX_TOKENS", "8000"))

    for name, val in [
        ("EXTRACT_FOLDER", input_folder),
        ("ANALYSIS_FOLDER", output_folder),
        ("ANALYSIS_USER_PROMPT", prompt_path),
        ("ANALYSIS_LLM_API_KEY", api_key),
        ("ANALYSIS_LLM_MODEL", model),
        ("ANALYSIS_LLM_API_BASE", api_base),
    ]:
        if not val:
            raise ValueError(f"{name} is required. Set it in .env")

    return {
        "input_folder": Path(input_folder),
        "output_folder": Path(output_folder),
        "prompt_path": Path(prompt_path),
        "system_prompt_path": Path(system_prompt_path) if system_prompt_path else None,
        "api_key": api_key,
        "model": model,
        "api_base": api_base.rstrip("/"),
        "timeout": timeout,
        "attempts": attempts,
        "parallel_requests": parallel_requests,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }


def load_prompt_template(prompt_path: Path) -> str:
    """Load prompt file. Must contain PLACEHOLDER."""
    with open(prompt_path, encoding="utf-8") as f:
        content = f.read()
    if PLACEHOLDER not in content:
        raise ValueError(f"Prompt file must contain placeholder: {PLACEHOLDER}")
    return content


def load_system_prompt(system_prompt_path: Path | None) -> str | None:
    """Load system prompt file. Returns None if path is None or file does not exist."""
    if system_prompt_path is None or not system_prompt_path.exists():
        return None
    with open(system_prompt_path, encoding="utf-8") as f:
        return f.read().strip() or None
