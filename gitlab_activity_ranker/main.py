#!/usr/bin/env python3
"""GitLab Activity Ranker: generate one ranking report from summarizer outputs."""

import argparse
import logging
import sys
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.processor import run


def main() -> int:
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Join developer summary files and generate one Markdown ranking report through an LLM."
    )
    parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    return run()


if __name__ == "__main__":
    raise SystemExit(main())
