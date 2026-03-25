#!/usr/bin/env python3
"""
GitLab Solid Export - Export a user's GitLab activity (commits, merge requests) to JSON.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path


# Add app to path when run as script
sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.config import load_config
from app.coordinator import run_export
from app.models import CliOptions


def _validate_date_range(date_from: str, date_to: str) -> None:
    """Validate YYYYMMDD format and that date_from <= date_to. Raises ValueError on error."""
    from app.models import _parse_yyyymmdd

    dt_from = _parse_yyyymmdd(date_from)
    dt_to = _parse_yyyymmdd(date_to)
    if dt_from > dt_to:
        raise ValueError(f"--date-from ({date_from}) must be <= --date-to ({date_to})")


def parse_args() -> CliOptions:
    parser = argparse.ArgumentParser(
        description="Export GitLab user activity (commits, merge requests) to a JSON file.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--included-user-list",
        nargs="*",
        default=[],
        dest="included_user_list",
        help="User IDs or usernames to export; if omitted, export all users",
    )
    parser.add_argument(
        "--date-from",
        dest="date_from",
        required=True,
        metavar="YYYYMMDD",
        help="Start date for export (inclusive), format YYYYMMDD",
    )
    parser.add_argument(
        "--date-to",
        dest="date_to",
        required=True,
        metavar="YYYYMMDD",
        help="End date for export (inclusive), format YYYYMMDD",
    )
    parser.add_argument(
        "--no-merge-requests",
        action="store_false",
        dest="include_merge_requests",
        help="Do not include merge request activity",
    )
    parser.add_argument(
        "--no-commits",
        action="store_false",
        dest="include_commits",
        help="Do not include commit activity",
    )
    parser.add_argument(
        "--include-project-list",
        nargs="*",
        type=int,
        default=[],
        dest="include_project_list",
        help="If set, only export activity for these GitLab projects (numeric IDs)",
    )
    parser.add_argument(
        "--include-comments",
        action="store_true",
        dest="include_comments",
        help="Include merge request comments (notes) in the export",
    )
    parser.add_argument(
        "--diff-context",
        type=int,
        default=3,
        dest="diff_context_lines",
        help="Number of context lines to keep in diffs before and after changes",
    )
    parser.add_argument(
        "--collapse-threshold",
        type=int,
        default=3,
        dest="collapse_threshold",
        help="Collapse identical diffs within an MR if >= N files affected (0 to disable, default: 3)",
    )
    parser.add_argument(
        "--no-diffs",
        action="store_false",
        dest="include_diffs",
        help="Strip all diff content from export (keep file, added, removed metadata only)",
    )
    args = parser.parse_args()
    try:
        cfg = load_config()
    except ValueError as e:
        parser.error(str(e))
    _validate_date_range(args.date_from, args.date_to)
    return CliOptions(
        base_url=cfg["base_url"],
        token=cfg["token"],
        included_user_list=args.included_user_list or [],
        date_from=args.date_from,
        date_to=args.date_to,
        out_path=str(cfg["output_folder"]),
        include_merge_requests=args.include_merge_requests,
        include_commits=args.include_commits,
        page_size=cfg["page_size"],
        retries=cfg["retries"],
        timeout_seconds=cfg["timeout"],
        excluded_user_list=cfg["banned_users"],
        excluded_project_list=cfg["banned_projects"],
        include_project_list=args.include_project_list or [],
        include_comments=args.include_comments,
        diff_context_lines=args.diff_context_lines,
        collapse_threshold=args.collapse_threshold,
        include_diffs=args.include_diffs,
    )


def main() -> None:
    options = parse_args()
    try:
        asyncio.run(run_export(options))
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        sys.exit(130)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    print(f"Export written to {options.out_path}/")


if __name__ == "__main__":
    main()
