"""Configuration loading from environment."""

import os
from pathlib import Path

from dotenv import load_dotenv


load_dotenv()


def _parse_list(value: str) -> list[str]:
    """Parse comma-separated string into list of stripped non-empty strings."""
    if not value or not value.strip():
        return []
    return [s.strip() for s in value.split(",") if s.strip()]


def _parse_banned_comment_authors(value: str) -> set[str]:
    """Parse comma-separated usernames into lowercase set."""
    result: set[str] = set()
    for part in value.split(","):
        author = part.strip().lower()
        if author:
            result.add(author)
    return result


def _parse_user_languages(value: str) -> dict[str, str]:
    """Parse comma-separated 'user:lang' into lowercase username -> language map."""
    result: dict[str, str] = {}
    if not value or not value.strip():
        return result
    for part in value.split(","):
        part = part.strip()
        if ":" in part:
            user, lang = part.split(":", 1)
            user = user.strip().lower()
            lang = lang.strip()
            if user and lang:
                result[user] = lang
    return result


def load_config() -> dict:
    """Load configuration from environment. Raises ValueError on missing required vars."""
    base_url = os.getenv("GIT_BASE_URL", "").strip()
    token = os.getenv("GIT_TOKEN", "").strip()
    output_folder = os.getenv("EXTRACT_FOLDER", "").strip()
    page_size = int(os.getenv("GIT_PAGE_SIZE", "100"))
    retries = int(os.getenv("EXTRACT_ATTEMPTS_NUMBER", "3"))
    timeout = int(os.getenv("EXTRACT_API_TIMEOUT_SEC", "60"))

    raw_max_size = os.getenv("EXTRACT_OUTPUT_FILE_MAX_SIZE_KB", "0").strip()
    max_output_file_size_kb = int(raw_max_size) if raw_max_size.isdigit() else 0
    max_output_file_size_kb = max(0, max_output_file_size_kb)

    raw_max_files = os.getenv("EXTRACT_OUTPUT_CHANGES_MAX_FILES", "0").strip()
    max_changes_files = int(raw_max_files) if raw_max_files.isdigit() else 0
    max_changes_files = max(0, max_changes_files)

    banned_users = _parse_list(os.getenv("EXTRACT_BANNED_USERS", ""))
    banned_projects = _parse_list(os.getenv("EXTRACT_BANNED_PROJECTS", ""))
    banned_file_patterns = _parse_list(os.getenv("EXTRACT_BANNED_FILE_PATTERNS", ""))
    banned_comment_authors = _parse_banned_comment_authors(os.getenv("EXTRACT_BANNED_COMMENT_AUTHORS", ""))
    user_languages = _parse_user_languages(os.getenv("EXTRACT_USER_LANGUAGES", ""))

    for name, val in [
        ("GIT_BASE_URL", base_url),
        ("GIT_TOKEN", token),
        ("EXTRACT_FOLDER", output_folder),
    ]:
        if not val:
            raise ValueError(f"{name} is required. Set it in .env")

    return {
        "base_url": base_url.rstrip("/"),
        "token": token,
        "output_folder": Path(output_folder),
        "page_size": page_size,
        "retries": retries,
        "timeout": timeout,
        "max_output_file_size_kb": max_output_file_size_kb,
        "max_changes_files": max_changes_files,
        "banned_users": banned_users,
        "banned_projects": banned_projects,
        "banned_file_patterns": banned_file_patterns,
        "banned_comment_authors": banned_comment_authors,
        "user_languages": user_languages,
    }
