"""Activity collectors: commits and merge requests."""

from __future__ import annotations

from typing import Any, Dict, List

from app.api import GitLabApiClient
from app.filter import ActivityFilter, trim_diff_context
from app.fingerprint import InMemoryFingerprintStore
from app.models import ActivityRecord, ExportContext


async def _get_project_web_url(client: GitLabApiClient, project_id: int, cache: Dict[int, str]) -> str:
    """Get project web_url, using cache to avoid repeated API calls."""
    if project_id not in cache:
        try:
            project = await client.get_project(project_id)
            cache[project_id] = (project.get("web_url") or "").rstrip("/")
        except Exception:
            cache[project_id] = ""
    return cache[project_id]


def _normalize_iso(s: str) -> str:
    """Normalize ISO 8601 string for lexicographic comparison (Z -> +00:00)."""
    return (s or "").replace("Z", "+00:00")


def _iso_before_or_equal(iso_str: str, until_iso: str) -> bool:
    """True if iso_str <= until_iso (both ISO 8601)."""
    if not until_iso or not iso_str:
        return True
    return _normalize_iso(iso_str) <= _normalize_iso(until_iso)


def _parse_diff_line_counts(diff: dict[str, Any]) -> tuple[int, int]:
    added = diff.get("additions", 0) or 0
    removed = diff.get("deletions", 0) or 0
    if added == 0 and removed == 0 and "diff" in diff:
        text = diff.get("diff", "") or ""
        plus = sum(1 for line in text.splitlines() if line.startswith("+") and not line.startswith("+++"))
        minus = sum(1 for line in text.splitlines() if line.startswith("-") and not line.startswith("---"))
        return plus, minus
    return added, removed


def _clean_diff_text(raw: str) -> str:
    """Return empty string for binary/non-textual diffs."""
    stripped = raw.strip()
    if not stripped:
        return ""
    if stripped.startswith("Binary files ") or stripped.startswith("GIT binary patch"):
        return ""
    return raw


async def collect_commit_activity(
    client: GitLabApiClient,
    context: ExportContext,
    activity_filter: ActivityFilter,
    fingerprint_store: InMemoryFingerprintStore,
) -> List[ActivityRecord]:
    """Collect commit-based activities: events -> commits -> diffs, then filter and dedupe."""
    records: List[ActivityRecord] = []
    project_cache: Dict[int, str] = {}
    user_id = context.user.id
    since = context.since_iso
    until = context.until_iso
    per_page = context.options.page_size
    excluded_projects = {s.strip() for s in context.options.excluded_project_list if s}

    async for event in client.get_user_events(user_id, since, per_page):
        if not _iso_before_or_equal(event.get("created_at") or "", until):
            continue
        action = (event.get("action_name") or "").lower()
        target_type = event.get("target_type") or ""
        if target_type != "" and action not in ("pushed new", "pushed to"):
            continue

        project_id = event.get("project_id") or event.get("target_id")
        if not project_id:
            continue
        if context.options.include_project_list and project_id not in context.options.include_project_list:
            continue
        if excluded_projects and str(project_id) in excluded_projects:
            continue

        # Resolve commit SHAs from event (push_data) or by listing project commits
        commit_ids: list[str] = []
        push_data = event.get("push_data") or {}
        if isinstance(push_data, dict):
            ref = (push_data.get("ref") or "").strip()
            if ref and ref.startswith("refs/heads/"):
                ref = ref.replace("refs/heads/", "", 1)
            commit_to = push_data.get("commit_to")
            if commit_to is not None:
                if isinstance(commit_to, str) and commit_to:
                    commit_ids = [commit_to]
                elif isinstance(commit_to, list):
                    for c in commit_to[:15]:
                        if isinstance(c, dict):
                            sha = c.get("sha") or c.get("id")
                            if sha:
                                commit_ids.append(str(sha))
                        elif c:
                            commit_ids.append(str(c))
            if not commit_ids and ref:
                try:
                    commits = await client.get_project_commits(project_id, ref, since, until, 20)
                    commit_ids = [c.get("id") for c in (commits or []) if c]
                except Exception:
                    pass

        for sha in commit_ids[:15]:
            if not sha:
                continue
            try:
                commit = await client.get_commit(project_id, sha)
                diff_list = await client.get_commit_diff(project_id, sha)
            except Exception:
                continue

            author_email = (commit.get("author_email") or "").strip()
            author_username = author_email.split("@")[0].lower() if author_email else ""
            created_at = commit.get("created_at")
            if created_at and not _iso_before_or_equal(created_at, until):
                continue

            for d in diff_list:
                new_path = (
                    d.get("new_path") or d.get("new_file") or d.get("old_path") or d.get("old_file") or ""
                ).strip()
                if not new_path:
                    new_path = d.get("old_path") or ""
                added, removed = _parse_diff_line_counts(d)
                diff_text = trim_diff_context(
                    _clean_diff_text(d.get("diff") or ""),
                    context.options.diff_context_lines,
                )

                web_url = await _get_project_web_url(client, project_id, project_cache)
                link = f"{web_url}/-/commit/{sha}" if web_url else ""

                rec = ActivityRecord(
                    type="commit",
                    action="pushed",
                    created_at=created_at,
                    project_id=project_id,
                    link=link,
                    author_username=author_username,
                    file=new_path,
                    added=added,
                    removed=removed,
                    full_code_diff=diff_text,
                    is_own_code=activity_filter.is_own_commit(ActivityRecord(author_username=author_username)),
                    is_code_change=activity_filter.is_code_file(
                        ActivityRecord(file=new_path),
                        new_path,
                    ),
                )

                fp = fingerprint_store.make_fingerprint(str(project_id), sha, new_path)
                if fingerprint_store.try_get_duplicate(fp, rec) is not None:
                    continue
                fingerprint_store.remember(fp, rec)

                if rec.is_own_code and rec.is_code_change:
                    records.append(rec)
            else:
                # No diff list: one record per commit
                if not diff_list:
                    web_url = await _get_project_web_url(client, project_id, project_cache)
                    link = f"{web_url}/-/commit/{sha}" if web_url else ""
                    rec = ActivityRecord(
                        type="commit",
                        action="pushed",
                        created_at=created_at,
                        project_id=project_id,
                        link=link,
                        author_username=author_username,
                        is_own_code=activity_filter.is_own_commit(ActivityRecord(author_username=author_username)),
                    )
                    fp = fingerprint_store.make_fingerprint(str(project_id), sha, "")
                    if fingerprint_store.try_get_duplicate(fp, rec) is None:
                        fingerprint_store.remember(fp, rec)
                        if rec.is_own_code:
                            records.append(rec)

    return records


async def collect_merge_request_activity(
    client: GitLabApiClient,
    context: ExportContext,
    activity_filter: ActivityFilter,
    fingerprint_store: InMemoryFingerprintStore,
) -> List[ActivityRecord]:
    """Collect MR-based activities: list MRs by author, then changes (diffs), filter and dedupe."""
    records: List[ActivityRecord] = []
    project_cache: Dict[int, str] = {}
    user_id = context.user.id
    since = context.since_iso
    until = context.until_iso
    per_page = context.options.page_size
    excluded_projects = {s.strip() for s in context.options.excluded_project_list if s}

    async for mr in client.get_merge_requests(user_id, since, per_page):
        created_at = mr.get("created_at") or ""
        if created_at and not _iso_before_or_equal(created_at, until):
            continue
        project_id = mr.get("project_id")
        iid = mr.get("iid")
        if not project_id or not iid:
            continue
        if context.options.include_project_list and project_id not in context.options.include_project_list:
            continue
        if excluded_projects and str(project_id) in excluded_projects:
            continue
        try:
            changes = await client.get_merge_request_changes(project_id, iid)
        except Exception:
            continue

        mr_comments: list[dict] = []
        if context.options.include_comments:
            try:
                raw_comments = await client.get_merge_request_notes(project_id, iid, per_page=context.options.page_size)
                mr_comments = [
                    c
                    for c in raw_comments
                    if not activity_filter.is_banned_comment_author((c.get("author") or "").strip())
                ]
            except Exception:
                pass

        created_at = mr.get("created_at")
        state = mr.get("state")
        merged_at = mr.get("merged_at")
        author_data = mr.get("author") or {}
        author_name = author_data.get("username") or ""

        first_in_mr = True
        for ch in changes:
            new_path = (ch.get("new_path") or ch.get("old_path") or "").strip()
            diff_text = trim_diff_context(
                _clean_diff_text(ch.get("diff") or ""),
                context.options.diff_context_lines,
            )
            added, removed = _parse_diff_line_counts(ch) if isinstance(ch, dict) else (0, 0)
            if isinstance(ch, dict) and "diff" in ch:
                a, r = 0, 0
                for line in (ch.get("diff") or "").splitlines():
                    if line.startswith("+") and not line.startswith("+++"):
                        a += 1
                    elif line.startswith("-") and not line.startswith("---"):
                        r += 1
                added, removed = a, r

            web_url = await _get_project_web_url(client, project_id, project_cache)
            link = f"{web_url}/-/merge_requests/{iid}" if web_url else ""

            rec = ActivityRecord(
                type="MR",
                action=state,
                created_at=created_at,
                merged_at=merged_at,
                project_id=project_id,
                link=link,
                file=new_path,
                added=added,
                removed=removed,
                full_code_diff=diff_text,
                is_own_code=True,  # we filtered by author_id
                is_code_change=activity_filter.is_code_file(
                    ActivityRecord(file=new_path),
                    new_path,
                ),
                comments=mr_comments if first_in_mr else None,
            )
            first_in_mr = False

            fp = fingerprint_store.make_fingerprint(str(project_id), f"mr_{iid}", new_path)
            if fingerprint_store.try_get_duplicate(fp, rec) is not None:
                continue
            fingerprint_store.remember(fp, rec)
            if rec.is_code_change:
                records.append(rec)

    return records
