"""File discovery and concatenation utilities."""

import logging
from pathlib import Path

from app.config import FILE_PATTERN


def find_md_files(input_dir: Path) -> list[Path]:
    """Return sorted paths to Markdown files under input_dir."""
    return sorted(input_dir.rglob(FILE_PATTERN))


def concatenate_files(file_paths: list[Path]) -> str:
    """Read and concatenate Markdown files with traceable headers."""
    parts = []
    for path in file_paths:
        try:
            content = path.read_text(encoding="utf-8")
        except OSError as e:
            logging.warning("Cannot read %s: %s", path, e)
            continue
        parts.append(f"--- {path.name} ---\n\n{content}")
    return "\n\n".join(parts)
