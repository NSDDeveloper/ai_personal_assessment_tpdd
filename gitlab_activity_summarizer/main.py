#!/usr/bin/env python3
"""
GitLab Activity Summarizer: Process GitLab user activity analysis Markdown files through an LLM prompt.

"""

import argparse
import logging
import sys
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.processor import run


def main() -> int:
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Process GitLab user activity analysis Markdown files through an LLM and produce developer summaries."
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        default=False,
        help="Reprocess all users even if input was not modified since last run.",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    return run(overwrite=args.overwrite)


if __name__ == "__main__":
    raise SystemExit(main())
