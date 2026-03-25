"""Activity and code-file filtering."""

from __future__ import annotations

import fnmatch
import os
import re
from typing import Protocol

from app.models import ActivityRecord, ExportContext


def _parse_banned_file_patterns(value: str) -> list[str]:
    """Parse comma-separated glob patterns."""
    return [p.strip() for p in value.split(",") if p.strip()]


def _load_banned_file_patterns() -> list[str]:
    raw = os.getenv("EXTRACT_BANNED_FILE_PATTERNS", "")
    return _parse_banned_file_patterns(raw)


EXTRACT_BANNED_FILE_PATTERNS = _load_banned_file_patterns()


def _parse_banned_comment_authors(value: str) -> set[str]:
    authors: set[str] = set()
    for part in value.split(","):
        author = part.strip().lower()
        if author:
            authors.add(author)
    return authors


def _load_banned_comment_authors() -> set[str]:
    raw = os.getenv("EXTRACT_BANNED_COMMENT_AUTHORS", "")
    return _parse_banned_comment_authors(raw)


EXTRACT_BANNED_COMMENT_AUTHORS = _load_banned_comment_authors()


class CodeFilePolicy(Protocol):
    def is_banned(self, path: str) -> bool: ...


class DefaultCodeFilePolicy:
    def is_banned(self, path: str) -> bool:
        """Check if path matches any banned file pattern (glob/fnmatch)."""
        filename = os.path.basename(path).lower()
        path_lower = path.lower()
        return any(
            fnmatch.fnmatch(filename, pat.lower()) or fnmatch.fnmatch(path_lower, pat.lower())
            for pat in EXTRACT_BANNED_FILE_PATTERNS
        )


class CodeClassifier:
    """Decides if a file path is a code file."""

    def __init__(self, policy: CodeFilePolicy | None = None) -> None:
        self._policy = policy or DefaultCodeFilePolicy()

    def is_code_file(self, path: str | None) -> bool:
        if not path or not path.strip():
            return False
        if not self._policy.is_banned(path):
            return True
        return False


def _diff_stats_count(diff_text: str) -> tuple[int, int]:
    """Count added and removed lines"""
    added = removed = 0
    for line in diff_text.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            added += 1
        elif line.startswith("-") and not line.startswith("---"):
            removed += 1
    return added, removed


def is_meaningful_diff(diff_text: str | None, min_lines: int = 10) -> bool:
    """True if diff has enough added/removed lines (code change)."""
    if not diff_text:
        return False
    added, removed = _diff_stats_count(diff_text)
    return (added + removed) >= min_lines


def _is_context_line(line: str) -> bool:
    """True if line is unchanged context (starts with space, not + or -)."""
    return len(line) > 0 and line[0] == " " and not line.startswith("+++") and not line.startswith("---")


def _is_added_line(line: str) -> bool:
    return line.startswith("+") and not line.startswith("+++")


def _is_removed_line(line: str) -> bool:
    return line.startswith("-") and not line.startswith("---")


def trim_diff_context(diff_text: str, context_lines: int = 1) -> str:
    """Re-process unified diff to keep only `context_lines` lines of context per change block."""
    if not diff_text or context_lines < 0:
        return diff_text

    lines = diff_text.splitlines()
    output: list[str] = []
    i = 0

    while i < len(lines):
        line = lines[i]
        if line.startswith("@@ ") and " @@" in line:
            output.append(line)
            i += 1
            hunk_body: list[str] = []
            while i < len(lines) and not (lines[i].startswith("@@ ") and " @@" in lines[i]):
                hunk_body.append(lines[i])
                i += 1

            trimmed = _trim_hunk_context(hunk_body, context_lines)
            output[-1] = _recalc_hunk_header(line, trimmed)
            output.extend(trimmed)
        else:
            output.append(line)
            i += 1

    return "\n".join(output)


def _trim_hunk_context(body: list[str], context_lines: int) -> list[str]:
    """Keep only context_lines of context before/after each contiguous block of changes."""
    if not body:
        return []
    result: list[str] = []
    i = 0
    context_buf: list[str] = []

    def flush_context_before(n: int) -> None:
        """Keep last n lines (immediately before the change block)."""
        for ctx in context_buf[-n:]:
            result.append(ctx)
        context_buf.clear()

    def flush_context_after(n: int) -> None:
        """Keep first n lines (immediately after the change block)."""
        for ctx in context_buf[:n]:
            result.append(ctx)
        context_buf.clear()

    while i < len(body):
        line = body[i]
        if _is_context_line(line):
            context_buf.append(line)
            i += 1
        elif _is_added_line(line) or _is_removed_line(line):
            flush_context_before(context_lines)
            result.append(line)
            i += 1
            while i < len(body) and (_is_added_line(body[i]) or _is_removed_line(body[i])):
                result.append(body[i])
                i += 1
            context_buf.clear()
            while i < len(body) and _is_context_line(body[i]):
                context_buf.append(body[i])
                i += 1
            flush_context_after(context_lines)
        else:
            result.append(line)
            i += 1

    return result


def _recalc_hunk_header(header: str, body: list[str]) -> str:
    """Recalculate @@ -start,count +start,count @@ from trimmed body."""
    m = re.match(r"^@@ -(\d+),?(\d*) \+(\d+),?(\d*) @@(.*)$", header)
    if not m:
        return header
    old_start = int(m.group(1))
    old_count_str = m.group(2)
    new_start = int(m.group(3))
    new_count_str = m.group(4)
    rest = m.group(5) or ""

    old_count = int(old_count_str) if old_count_str else 0
    new_count = int(new_count_str) if new_count_str else 0

    old_lines = 0
    new_lines = 0
    for line in body:
        if _is_context_line(line) or _is_removed_line(line):
            old_lines += 1
        if _is_context_line(line) or _is_added_line(line):
            new_lines += 1

    return f"@@ -{old_start},{old_lines} +{new_start},{new_lines} @@{rest}"


class ActivityFilter:
    """Filters activities: own commits, meaningful diffs, code files."""

    def __init__(
        self,
        context: ExportContext,
        code_classifier: CodeClassifier | None = None,
    ) -> None:
        self._context = context
        self._classifier = code_classifier or CodeClassifier()
        self._user_id = context.user.id
        self._username = (context.user.username or "").lower()

    def is_own_commit(self, record: ActivityRecord) -> bool:
        """True if the activity is attributed to the export user."""
        if record.author_username == self._username:
            return True
        return False

    def is_meaningful_diff(self, record: ActivityRecord) -> bool:
        return is_meaningful_diff(record.full_code_diff)

    def is_code_file(self, record: ActivityRecord, path: str | None = None) -> bool:
        p = path or record.file
        return self._classifier.is_code_file(p)

    def is_banned_comment_author(self, username: str) -> bool:
        """True if comments by this author should be excluded from export."""
        if not username:
            return False
        return (username.strip().lower()) in EXTRACT_BANNED_COMMENT_AUTHORS
