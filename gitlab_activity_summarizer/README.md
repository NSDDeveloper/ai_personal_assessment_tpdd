# GitLab Activity Summarizer

Python utility that processes GitLab user activity analysis Markdown files (output of `gitlab_activity_analyzer`) through an LLM prompt and produces developer summary reports for guild rating.

## Requirements

- Python 3.11+
- OpenAI-compatible LLM API

## Installation

```bash
pip install -r requirements.txt
```
or
```bash
pip install -e ".[dev]"
```

## Configuration

Copy `.env.example` to `.env` and set the required variables:

| Variable | Description |
|----------|-------------|
| `ANALYSIS_FOLDER` | Path to folder with analysis Markdown files. Supports: user folder (e.g. `output/Python/sergey.boykov`), language folder (e.g. `output/Python`), or root (e.g. `output`). Username is derived from the directory that directly contains the MD files. |
| `SUMMARY_FOLDER` | Path for output summary reports |
| `SUMMARY_USER_PROMPT` | Path to summary prompt file (e.g. `prompts/USER_PROMPT.md`) |
| `SUMMARY_SYSTEM_PROMPT` | Optional. Path to system prompt file (e.g. `prompts/SYSTEM_PROMPT.md`).
| `SUMMARY_LLM_API_KEY` | API key for the LLM provider |
| `SUMMARY_LLM_MODEL` | Model name |
| `SUMMARY_LLM_API_BASE` | API base URL |
| `SUMMARY_LLM_TEMPERATURE` | Sampling temperature for LLM (default: `0.2`) |
| `SUMMARY_LLM_MAX_TOKENS` | Maximum tokens in LLM response (default: `8000`) |
| `SUMMARY_API_TIMEOUT_SEC` | Request timeout in seconds (default: `60`) |
| `SUMMARY_ATTEMPTS_NUMBER` | Max retries on timeout before marking user as Not Processed (default: `3`) |
| `SUMMARY_PARALLEL_REQUESTS_NUMBER` | Number of parallel requests to LLM (default: `3`) |

## Prompt Template

The prompt file must contain the placeholder `{{ user_gitlab_activity_analysis_file }}`. It will be replaced with the concatenated content of all analysis reports for each user before sending to the LLM.

If `SUMMARY_SYSTEM_PROMPT` is set, its content is sent as a system message to define the LLM's role, style, and constraints.

## Usage

```bash
python main.py
python main.py --overwrite      # Force reprocess all users
```

Or via the installed CLI:

```bash
gitlab-activity-summarizer
gitlab-activity-summarizer --overwrite
```

All configuration is read from `.env`.
By default, unchanged users are skipped (detected by `report.csv` + latest input file modified date).

### CLI arguments

| Argument | Default | Description |
|----------|---------|-------------|
| `--overwrite` | `False` | Reprocess all users even if input was not modified since last run |

## Input / Output Structure

**Input:** Nested folders with Markdown analysis files (from gitlab_activity_analyzer). `ANALYSIS_FOLDER` can point to:

- **User folder** (e.g. `output/Python/sergey.boykov`) — MD files directly in this folder; username = folder name
- **Language folder** (e.g. `output/Python`) — MD files in subfolders per user; username = each subfolder name
- **Root folder** (e.g. `output`) — MD files in nested structure; username = innermost folder containing the files

Example structure:

```
input/
  Python/
    sergey.boykov/
      user_gitlab_activity_202602.md
      user_gitlab_activity_202603.md
      user_gitlab_activity_202604.md
    ivan.ivanov/
      user_gitlab_activity_202602.md
      user_gitlab_activity_202603.md
```

**Output:** One summary per user with month range in filename:

```
output/
  Python/
    sergey.boykov_gitlab_activity_summary_202602_202604.md
    ivan.ivanov_gitlab_activity_summary_202602_202603.md
  report.csv
```

## Report

`report.csv` is written to the output folder with a table:

| User | User Modified Date | Status | Process Start | Process Finish | Process Time |
|------|--------------------|--------|---------------|----------------|--------------|
| Python/sergey.boykov | 2026-02-27 15:35:12 | Processed | 2026-02-27 15:36:06 | 2026-02-27 15:37:39 | 92.3s |
| ... | ... | Skipped | ... | ... | - |
| ... | ... | Not Processed | ... | ... | - |

## Linting & Formatting

```bash
# Config pre-commit
pre-commit install

# Run pre-commit for all the files
pre-commit run --all-files
```
