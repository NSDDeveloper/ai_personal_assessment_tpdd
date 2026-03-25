# AI Personal Assessment TPDD (Test Prompt Driven Development)

Utilities for analyzing GitLab activity: extract commits and merge requests, analyze them via LLM, and produce developer summaries for guild rating.

## Overview


| Component                      | Description                                                                         | Readme                                         |
| ------------------------------ | ----------------------------------------------------------------------------------- | ---------------------------------------------- |
| **gitlab_activity_extractor**  | Exports GitLab user activity (commits, merge requests) to JSON files                | [README](gitlab_activity_extractor/README.md)  |
| **gitlab_activity_analyzer**   | Processes activity JSON through an LLM and produces Markdown reports                | [README](gitlab_activity_analyzer/README.md)   |
| **gitlab_activity_summarizer** | Processes analysis Markdown through an LLM and produces developer summary reports   | [README](gitlab_activity_summarizer/README.md) |
| **gitlab_activity_ranker**     | Processes summary Markdown through an LLM and produces one developer ranking report | [README](gitlab_activity_ranker/README.md)     |
| **run_pipeline.sh**            | Orchestrates the full pipeline: extractor → analyzer → summarizer → ranker          |                                                |


## Pipeline Diagram

```mermaid
flowchart LR
    A[gitlab_activity_extractor<br/>JSON activity files]
    B[gitlab_activity_analyzer<br/>Markdown analysis files]
    C[gitlab_activity_summarizer<br/>Markdown summary files]
    D[gitlab_activity_ranker<br/>gitlab_activity_rank.md]

    A --> B --> C --> D
```



---

## Quick Start

```bash
# 1. Install dependencies (use a virtual environment)
pip install -r requirements.txt

# 2. Configure .env files in each module (see Prerequisites)

# 3. Run the pipeline
./run_pipeline.sh --date-from 20260101 --date-to 20260228
```

---

## Installation

```bash
python -m venv .venv
.venv/scripts/activate
pip install -r requirements.txt
```

---

## Pipeline Options

### Required


| Option                 | Description                           |
| ---------------------- | ------------------------------------- |
| `--date-from YYYYMMDD` | Start date for extraction (inclusive) |
| `--date-to YYYYMMDD`   | End date for extraction (inclusive)   |


### Optional


| Option                       | Description                                                          |
| ---------------------------- | -------------------------------------------------------------------- |
| `--included-user-list LIST`  | Space-separated GitLab usernames; if omitted, all users are exported |
| `--include-project-list IDS` | Space-separated GitLab project IDs                                   |
| `--no-merge-requests`        | Exclude merge request activity                                       |
| `--no-commits`               | Exclude commit activity                                              |
| `--include-comments`         | Include MR comments (notes) in export                                |
| `--no-diffs`                 | Strip diff content, keep metadata only                               |
| `--diff-context N`           | Context lines before/after each diff hunk (default: 3)               |
| `--collapse-threshold N`     | Collapse identical diffs when ≥ N files (0=disable, default: 3)      |
| `--overwrite`                | Reprocess analyzer/summarizer outputs even when inputs are unchanged |

---

## Prerequisites

Configure `.env` files in `gitlab_activity_extractor`, `gitlab_activity_analyzer`, `gitlab_activity_summarizer`, and `gitlab_activity_ranker` with consistent paths:

- Extractor `EXTRACT_FOLDER` must match analyzer's `EXTRACT_FOLDER`
- Analyzer's `ANALYSIS_FOLDER` must match summarizer's `ANALYSIS_FOLDER`
- Summarizer's `SUMMARY_FOLDER` must match ranker's `SUMMARY_INPUT_FOLDER`

---

## Examples

```bash
# Full pipeline for a date range
./run_pipeline.sh --date-from 20260101 --date-to 20260228

# Specific users, no commits, include comments, and force full reprocessing
./run_pipeline.sh --date-from 20260101 --date-to 20260228 \
  --included-user-list user1 user2 \
  --no-commits \
  --include-comments \
  --overwrite

# Only merge requests, strip diffs
./run_pipeline.sh --date-from 20260101 --date-to 20260228 \
  --no-commits \
  --no-diffs
```
