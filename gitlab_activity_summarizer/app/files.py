"""File discovery, grouping by user, and path mapping utilities."""

import re
from pathlib import Path

from app.config import FILE_PATTERN


MONTH_PATTERN = re.compile(r"user_gitlab_activity_(\d{6})\.md$", re.IGNORECASE)


def find_md_files(input_dir: Path) -> list[Path]:
    """Return sorted paths to Markdown files under input_dir."""
    return sorted(input_dir.rglob(FILE_PATTERN))


def group_by_user(md_files: list[Path], input_root: Path) -> dict[str, list[Path]]:
    """Group files by username (the directory that directly contains the MD files)."""
    groups: dict[str, list[Path]] = {}
    for path in md_files:
        username = path.parent.name
        groups.setdefault(username, []).append(path)
    return {k: sorted(v) for k, v in groups.items()}


def _extract_month_from_filename(path: Path) -> str | None:
    """Extract YYYYMM from filename like user_gitlab_activity_202602.md."""
    match = MONTH_PATTERN.search(path.name)
    return match.group(1) if match else None


def user_output_path(
    username: str,
    file_paths: list[Path],
    output_root: Path,
) -> Path:
    """Return output path for user summary."""
    months = []
    for p in file_paths:
        m = _extract_month_from_filename(p)
        if m:
            months.append(m)
    month_range = f"{min(months)}_{max(months)}" if months else "all_time"
    filename = f"{username}_gitlab_activity_summary_{month_range}.md"
    return output_root / filename
