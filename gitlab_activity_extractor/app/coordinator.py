"""Export coordinator: orchestrates collection, filtering, dedup, export."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import List

from app.api import GitLabApiClient
from app.collectors import collect_commit_activity, collect_merge_request_activity
from app.export import export_json_per_project
from app.filter import ActivityFilter
from app.fingerprint import InMemoryFingerprintStore
from app.models import ActivityRecord, CliOptions, ExportContext, GitLabUser


async def _export_one_user(
    client: GitLabApiClient,
    options: CliOptions,
    user: GitLabUser,
) -> List[Path]:
    """Run the full export pipeline for a single user. Returns list of written paths."""
    context = ExportContext(
        options=options,
        user=user,
        since_iso=options.since_iso,
        until_iso=options.until_iso,
    )
    activity_filter = ActivityFilter(context)
    fingerprint_store = InMemoryFingerprintStore()

    all_records: List[ActivityRecord] = []

    if options.include_commits:
        commit_records = await collect_commit_activity(client, context, activity_filter, fingerprint_store)
        all_records.extend(commit_records)

    if options.include_merge_requests:
        mr_records = await collect_merge_request_activity(client, context, activity_filter, fingerprint_store)
        all_records.extend(mr_records)

    project_ids = {r.project_id for r in all_records if r.project_id is not None}
    projects: dict[str, dict] = {}
    for pid in project_ids:
        try:
            project = await client.get_project(pid)
            lang = await client.get_main_project_language_name(pid)
            projects[str(pid)] = {
                "name": project.get("name", ""),
                "language": lang,
            }
        except Exception:
            projects[str(pid)] = {"name": "", "language": ""}

    written = await export_json_per_project(
        options.out_path,
        user.username,
        all_records,
        projects,
        collapse_threshold=options.collapse_threshold,
        include_diffs=options.include_diffs,
    )
    return written


async def run_export(options: CliOptions) -> None:
    """Run the full export pipeline: resolve user(s), collect activities, dedupe, export to JSON."""
    async with GitLabApiClient(options) as client:
        if options.included_user_list:
            for uid in options.included_user_list:
                user = await client.get_user(uid.strip())
                print(f"Processing user: {user.username}")
                try:
                    written = await _export_one_user(client, options, user)
                    for path in written:
                        print(f"  Wrote {path}")
                except Exception as e:
                    print(f"  Skipped {user.username}: {e}", file=sys.stderr)
            return

        users = await client.list_users(per_page=options.page_size)
        if not users:
            print("No users found.", file=sys.stderr)
            return

        excluded = {s.strip().lower() for s in options.excluded_user_list if s}
        excluded_ids = {s.strip() for s in options.excluded_user_list if s and s.strip().isdigit()}

        for user in users:
            if user.username.lower() in excluded or str(user.id) in excluded_ids:
                print(f"Skipping excluded user: {user.username}")
                continue
            print(f"Processing user: {user.username}")
            try:
                written = await _export_one_user(client, options, user)
                for path in written:
                    print(f"  Wrote {path}")
            except Exception as e:
                print(f"  Skipped {user.username}: {e}", file=sys.stderr)
