"""JSON file exporter for activity records."""

from __future__ import annotations

import json
import os
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, List, Tuple

from app.models import ActivityRecord


def _get_max_output_file_size_kb() -> int:
    """Return EXTRACT_OUTPUT_FILE_MAX_SIZE_KB from env (KB). 0 or invalid means no limit."""
    raw = os.getenv("EXTRACT_OUTPUT_FILE_MAX_SIZE_KB", "0").strip()
    if not raw:
        return 0
    try:
        val = int(raw)
        return max(0, val)
    except ValueError:
        return 0


def _get_max_changes_files() -> int:
    """Return EXTRACT_OUTPUT_CHANGES_MAX_FILES from env. 0 or invalid means no limit."""
    raw = os.getenv("EXTRACT_OUTPUT_CHANGES_MAX_FILES", "0").strip()
    if not raw:
        return 0
    try:
        val = int(raw)
        return max(0, val)
    except ValueError:
        return 0


def _created_at_yyyymm(record: ActivityRecord) -> str:
    """Return YYYYMM string from record's created_at; '000000' if missing/invalid."""
    if not record.created_at:
        return "000000"
    try:
        dt = datetime.fromisoformat(record.created_at.replace("Z", "+00:00"))
        return dt.strftime("%Y%m")
    except (ValueError, TypeError):
        return "000000"


# Per-file fields moved into the "changes" array when grouping by link.
_CHANGE_KEYS = {"file", "added", "removed", "full_code_diff"}


def _activity_records_to_payload(
    records: List[ActivityRecord],
    collapse_threshold: int = 3,
    include_diffs: bool = True,
    max_changes_files: int = 0,
) -> List[dict[str, Any]]:
    """
    Convert activity records to JSON-serializable list, grouping merge_request
    and commit activities by link. Each grouped activity gets a "changes" array (per-file entries).
    When max_changes_files > 0 and the changes list exceeds it, the list is truncated and
    a "files_truncated" object is added with "shown" and "total" counts.
    """
    result: List[dict[str, Any]] = []
    groups: dict[tuple[str, str], List[ActivityRecord]] = defaultdict(list)
    for r in records:
        if r.type in ("MR", "commit") and r.link:
            groups[(r.type, r.link)].append(r)

    emitted: set[tuple[str, str]] = set()
    for r in records:
        if r.type in ("MR", "commit") and r.link:
            key = (r.type, r.link)
            if key not in emitted:
                emitted.add(key)
                group = groups[key]
                first = group[0]
                d = first.to_dict()
                for k in _CHANGE_KEYS:
                    d.pop(k, None)
                changes = [
                    {
                        "files": [x.file] if x.file else [],
                        "added": x.added,
                        "removed": x.removed,
                        "full_code_diff": x.full_code_diff if include_diffs else "",
                    }
                    for x in group
                ]
                changes = _collapse_repetitive_changes(changes, collapse_threshold)
                if max_changes_files > 0:
                    for change in changes:
                        files = change.get("files", [])
                        if len(files) > max_changes_files:
                            change["files_truncated"] = {"shown": max_changes_files, "total": len(files)}
                            change["files"] = files[:max_changes_files]
                d["changes"] = changes
                result.append(d)
        else:
            d = r.to_dict()
            if not include_diffs:
                d["full_code_diff"] = ""
            if "file" in d:
                d["files"] = [d["file"]] if d["file"] else []
                del d["file"]
            result.append(d)

    return result


def _sanitize_path_segment(s: str) -> str:
    """Make a string safe for use as a path component."""
    s = (s or "").strip()
    s = re.sub(r'[<>:"/\\|?*]', "_", s)
    s = re.sub(r"\s+", "_", s).strip("._") or "unknown"
    return s[:200]


def _get_user_languages_map() -> dict[str, str]:
    """Parse EXTRACT_USER_LANGUAGES env (comma-separated 'user:lang') into lowercase username -> language."""
    raw = os.getenv("EXTRACT_USER_LANGUAGES", "").strip()
    if not raw:
        return {}
    result: dict[str, str] = {}
    for part in raw.split(","):
        part = part.strip()
        if ":" in part:
            user, lang = part.split(":", 1)
            user = user.strip().lower()
            lang = lang.strip()
            if user and lang:
                result[user] = lang
    return result


def _extract_diff_signature(diff_text: str) -> str:
    """Extract signature from diff: only +/- lines, stripped and sorted."""
    lines = []
    for line in diff_text.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            lines.append(line[1:].strip())
        elif line.startswith("-") and not line.startswith("---"):
            lines.append(line[1:].strip())
    return "\n".join(sorted(lines))


def _collapse_repetitive_changes(
    changes: list[dict[str, Any]],
    min_group_size: int = 3,
) -> list[dict[str, Any]]:
    """Collapse structurally identical diffs within an MR into summary entries."""
    if min_group_size <= 1 or not changes:
        return changes

    # Group by signature
    groups: dict[str, list[dict[str, Any]]] = {}
    for ch in changes:
        sig = _extract_diff_signature(ch.get("full_code_diff", ""))
        if sig not in groups:
            groups[sig] = []
        groups[sig].append(ch)

    result: list[dict[str, Any]] = []
    for sig, group in groups.items():
        if len(group) >= min_group_size:
            # Collapse: one representative with summary
            rep = group[0].copy()
            rep["files"] = [f for g in group for f in g.get("files", [])]
            result.append(rep)
        else:
            result.extend(group)
    return result


def _split_oversized_mr_or_commit(
    proj_idx: int,
    act: dict[str, Any],
    projects_payload: List[dict[str, Any]],
    username: str,
    max_size_bytes: int,
) -> List[Tuple[int, dict[str, Any]]]:
    """
    If an MR/commit activity with a 'changes' array exceeds max_size_bytes when
    written to a file, split it by partitioning the changes array. Each output
    activity keeps the same metadata (type, link, title, created_at, etc.) and
    gets a subset of changes, plus split_part/split_total for reassembly.
    Returns [(proj_idx, act), ...] - either the original or split parts.
    """
    changes = act.get("changes")
    if not changes or not isinstance(changes, list):
        return [(proj_idx, act)]

    # Build metadata (activity without changes) for split parts
    meta = {k: v for k, v in act.items() if k != "changes"}

    # Check if single activity with all changes fits
    full_act = {**meta, "changes": changes}
    by_proj: dict[int, List[dict[str, Any]]] = defaultdict(list)
    by_proj[proj_idx].append(full_act)
    file_projects = [
        {
            "project_id": p["project_id"],
            "project_name": p["project_name"],
            "language": p["language"],
            "activities": by_proj.get(idx, []),
        }
        for idx, p in enumerate(projects_payload)
    ]
    trial_payload = {"username": username, "projects": file_projects}
    if len(json.dumps(trial_payload, ensure_ascii=False)) <= max_size_bytes:
        return [(proj_idx, full_act)]

    # Split changes into chunks that fit
    parts: List[dict[str, Any]] = []
    start = 0
    total_changes = len(changes)

    while start < total_changes:
        # Find largest chunk that fits
        end = start
        best_end = start
        for i in range(start + 1, total_changes + 1):
            chunk_changes = changes[start:i]
            part_act = {**meta, "changes": chunk_changes}
            by_proj_test: dict[int, List[dict[str, Any]]] = defaultdict(list)
            by_proj_test[proj_idx].append(part_act)
            file_projects_test = [
                {
                    "project_id": p["project_id"],
                    "project_name": p["project_name"],
                    "language": p["language"],
                    "activities": by_proj_test.get(idx, []),
                }
                for idx, p in enumerate(projects_payload)
            ]
            trial = {"username": username, "projects": file_projects_test}
            if len(json.dumps(trial, ensure_ascii=False)) <= max_size_bytes:
                best_end = i
            else:
                break
        end = best_end
        if end <= start:
            end = start + 1  # At least one change per part
        chunk_changes = changes[start:end]
        part_act = {**meta, "changes": chunk_changes}
        parts.append(part_act)
        start = end

    # Add split_part/split_total to each part
    total_parts = len(parts)
    for i, part in enumerate(parts):
        part["split_part"] = i + 1
        part["split_total"] = total_parts

    return [(proj_idx, p) for p in parts]


def _split_payload_by_size(
    payload: dict[str, Any],
    max_size_bytes: int,
) -> List[dict[str, Any]]:
    """
    If payload JSON size exceeds max_size_bytes, split into multiple payloads.
    Each output has same username and projects (project_id, project_name, language)
    but activities are partitioned so each file stays under the limit.
    Activities without 'changes' are never split. MR/commit activities with
    'changes' that exceed the limit are split by partitioning the changes array;
    each part keeps full MR/commit metadata and gets split_part/split_total.
    """
    raw = json.dumps(payload, ensure_ascii=False)
    if len(raw) <= max_size_bytes:
        return [payload]

    username = payload["username"]
    projects_payload = payload["projects"]
    # Flatten: (project_index, activity)
    flat: List[Tuple[int, dict[str, Any]]] = []
    for i, p in enumerate(projects_payload):
        for act in p.get("activities", []):
            flat.append((i, act))

    if not flat:
        return [payload]

    # Expand oversized MR/commit activities into split parts before chunking
    expanded: List[Tuple[int, dict[str, Any]]] = []
    for proj_idx, act in flat:
        changes = act.get("changes")
        # Quick heuristic: skip json.dumps if activity has no changes or small changes
        needs_split = False
        if changes and isinstance(changes, list):
            est = len(username) + sum(len(str(c.get("full_code_diff", ""))) + 200 for c in changes)
            if est > max_size_bytes:
                by_proj: dict[int, List[dict[str, Any]]] = defaultdict(list)
                by_proj[proj_idx].append(act)
                file_projects = [
                    {
                        "project_id": p["project_id"],
                        "project_name": p["project_name"],
                        "language": p["language"],
                        "activities": by_proj.get(idx, []),
                    }
                    for idx, p in enumerate(projects_payload)
                ]
                trial_payload = {"username": username, "projects": file_projects}
                needs_split = len(json.dumps(trial_payload, ensure_ascii=False)) > max_size_bytes
        if needs_split:
            expanded.extend(_split_oversized_mr_or_commit(proj_idx, act, projects_payload, username, max_size_bytes))
        else:
            expanded.append((proj_idx, act))

    # Pack activities into chunks so each full file payload is <= max_size_bytes
    chunks: List[List[Tuple[int, dict[str, Any]]]] = []
    current: List[Tuple[int, dict[str, Any]]] = []

    for proj_idx, act in expanded:
        trial = current + [(proj_idx, act)]
        by_proj = defaultdict(list)
        for pidx, a in trial:
            by_proj[pidx].append(a)
        file_projects = [
            {
                "project_id": p["project_id"],
                "project_name": p["project_name"],
                "language": p["language"],
                "activities": by_proj.get(idx, []),
            }
            for idx, p in enumerate(projects_payload)
        ]
        trial_payload = {"username": username, "projects": file_projects}
        trial_size = len(json.dumps(trial_payload, ensure_ascii=False))
        if trial_size <= max_size_bytes:
            current = trial
        else:
            if current:
                chunks.append(current)
            current = [(proj_idx, act)]

    if current:
        chunks.append(current)

    result: List[dict[str, Any]] = []
    for chunk in chunks:
        by_proj = defaultdict(list)
        for proj_idx, act in chunk:
            by_proj[proj_idx].append(act)
        file_projects = [
            {
                "project_id": p["project_id"],
                "project_name": p["project_name"],
                "language": p["language"],
                "activities": by_proj.get(idx, []),
            }
            for idx, p in enumerate(projects_payload)
        ]
        result.append({"username": username, "projects": file_projects})

    return result


def _sort_payload(payload: dict[str, Any]) -> None:
    """
    Sort output payload in place: projects by project_id, activities by type,
    created_at, then split_part.
    """
    projects = payload.get("projects", [])
    projects.sort(key=lambda p: (p.get("project_id") is None, p.get("project_id") or 0))
    for proj in projects:
        activities = proj.get("activities", [])
        activities.sort(
            key=lambda a: (
                (a.get("type") or ""),
                (a.get("created_at") or ""),
                a.get("split_part") or 0,
            )
        )


async def export_json_per_project(
    out_dir: str,
    username: str,
    records: List[ActivityRecord],
    projects: dict[str, dict],
    collapse_threshold: int = 3,
    include_diffs: bool = True,
) -> List[Path]:
    """
    Write one JSON file per user per month (by created_at): user_gitlab_activity_YYYYMM.json.
    Output folder is the project-derived language, or EXTRACT_USER_LANGUAGES (user:lang) override if set for this user.
    Skips writing when the user has no Git activity (empty languages/projects).
    """
    if not records:
        return []

    base = Path(out_dir)
    # Group records by YYYYMM from created_at
    by_yyyymm: dict[str, list[ActivityRecord]] = defaultdict(list)
    for r in records:
        by_yyyymm[_created_at_yyyymm(r)].append(r)

    # Resolve folder language from first record's project (same as before)
    by_project_temp: dict[int, list[ActivityRecord]] = defaultdict(list)
    for r in records:
        if r.project_id is not None:
            by_project_temp[r.project_id].append(r)
    by_language_temp: dict[str, list] = defaultdict(list)
    for pid, project_records in by_project_temp.items():
        proj = projects.get(str(pid), {})
        language = proj.get("language", "") or ""
        if not isinstance(language, str):
            language = str(language)
        lang_key = language.strip() or "unknown"
        by_language_temp[lang_key].append((pid, proj, project_records))
    languages_sorted = sorted(by_language_temp.keys())
    first_language = languages_sorted[0] if languages_sorted else "unknown"
    user_languages = _get_user_languages_map()
    folder_language = user_languages.get(username.strip().lower(), first_language)
    seg = _sanitize_path_segment(folder_language)
    username_segment = _sanitize_path_segment(username)
    project_dir = base / seg / username_segment
    project_dir.mkdir(parents=True, exist_ok=True)

    written: List[Path] = []
    for yyyymm in sorted(by_yyyymm.keys()):
        month_records = by_yyyymm[yyyymm]
        by_project: dict[int, list[ActivityRecord]] = defaultdict(list)
        for r in month_records:
            if r.project_id is not None:
                by_project[r.project_id].append(r)

        by_language: dict[str, list[tuple[int, dict, list[ActivityRecord]]]] = defaultdict(list)
        for pid, project_records in by_project.items():
            proj = projects.get(str(pid), {})
            language = proj.get("language", "") or ""
            if not isinstance(language, str):
                language = str(language)
            lang_key = language.strip() or "unknown"
            by_language[lang_key].append((pid, proj, project_records))

        max_changes_files = _get_max_changes_files()
        projects_payload: List[dict[str, Any]] = []
        for lang_key in sorted(by_language.keys()):
            for pid, proj, project_records in by_language[lang_key]:
                projects_payload.append(
                    {
                        "project_id": pid,
                        "project_name": proj.get("name", ""),
                        "language": lang_key,
                        "activities": _activity_records_to_payload(
                            project_records,
                            collapse_threshold,
                            include_diffs,
                            max_changes_files,
                        ),
                    }
                )

        payload = {
            "username": username,
            "projects": projects_payload,
        }
        max_kb = _get_max_output_file_size_kb()
        max_size_bytes = (max_kb * 1024) if max_kb > 0 else 0
        if max_size_bytes > 0:
            payloads = _split_payload_by_size(payload, max_size_bytes)
        else:
            payloads = [payload]
        for part_index, part_payload in enumerate(payloads, start=1):
            _sort_payload(part_payload)
            if len(payloads) == 1:
                out_path = project_dir / f"user_gitlab_activity_{yyyymm}.json"
            else:
                out_path = project_dir / f"user_gitlab_activity_{yyyymm}_{part_index}.json"
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(part_payload, f, ensure_ascii=False)
            written.append(out_path)

    return written
