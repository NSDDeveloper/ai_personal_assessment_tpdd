"""Data models for GitLab activity export."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, List, Optional


def _parse_yyyymmdd(value: str) -> datetime:
    """Parse YYYYMMDD string to UTC datetime at start of day. Raises ValueError if invalid."""
    if len(value) != 8 or not value.isdigit():
        raise ValueError(f"Invalid date format '{value}'; expected YYYYMMDD")
    year = int(value[0:4])
    month = int(value[4:6])
    day = int(value[6:8])
    return datetime(year, month, day, 0, 0, 0, tzinfo=timezone.utc)


def _format_date_for_output(iso_str: Optional[str]) -> Optional[str]:
    """Convert ISO date string to 'YYYY-MM-DD HH:mm' for output."""
    if not iso_str:
        return iso_str
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        return dt.strftime("%Y-%m-%d %H:%M")
    except (ValueError, TypeError):
        return iso_str


@dataclass
class CliOptions:
    """Command-line options for the export tool."""

    base_url: str
    token: str
    included_user_list: List[str] = field(default_factory=list)
    date_from: str = ""  # YYYYMMDD
    date_to: str = ""  # YYYYMMDD
    out_path: str = "output"
    include_merge_requests: bool = True
    include_commits: bool = True
    page_size: int = 100
    retries: int = 3
    timeout_seconds: int = 60
    excluded_user_list: List[str] = field(default_factory=list)
    excluded_project_list: List[str] = field(default_factory=list)
    include_project_list: List[int] = field(default_factory=list)
    include_comments: bool = False
    diff_context_lines: int = 3
    collapse_threshold: int = 3
    include_diffs: bool = True

    @property
    def since_iso(self) -> str:
        """ISO date string for 'since' (start of date_from day)."""
        dt = _parse_yyyymmdd(self.date_from)
        return dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    @property
    def until_iso(self) -> str:
        """ISO date string for 'until' (end of date_to day, 23:59:59)."""
        dt = _parse_yyyymmdd(self.date_to)
        from datetime import timedelta

        end_of_day = dt + timedelta(days=1) - timedelta(seconds=1)
        return end_of_day.strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass
class GitLabUser:
    """GitLab user from API."""

    id: int
    username: str
    name: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "username": self.username,
            "name": self.name,
        }


@dataclass
class ActivityRecord:
    """One exported activity (commit or MR-related)."""

    project_id: Optional[int] = None
    type: str = ""
    link: str = ""
    action: str = ""
    author_username: str = ""  # local part of author_email when available; used for own-commit matching
    created_at: Optional[str] = None
    merged_at: Optional[str] = None
    file: str = ""
    added: int = 0
    removed: int = 0
    full_code_diff: str = ""
    is_own_code: bool = False
    is_code_change: bool = False
    comments: Optional[List[dict]] = None

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d.pop("project_id", None)
        d.pop("is_own_code", None)
        d.pop("is_code_change", None)
        d.pop("author_username", None)  # internal only; not exported
        d["created_at"] = _format_date_for_output(d.get("created_at"))
        d["merged_at"] = _format_date_for_output(d.get("merged_at"))
        return d


@dataclass
class ExportContext:
    """Context for a single export run."""

    options: CliOptions
    user: GitLabUser
    since_iso: str
    until_iso: str = ""

    def __post_init__(self) -> None:
        if not self.since_iso:
            self.since_iso = self.options.since_iso
        if not self.until_iso:
            self.until_iso = self.options.until_iso
