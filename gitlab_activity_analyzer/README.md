# GitLab Activity Analyser

Python utility that processes GitLab user activity JSON files through an LLM prompt and produces Markdown reports. Designed for developer productivity analysis and code quality assessment.

## Requirements

- Python 3.10+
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
| `EXTRACT_FOLDER` | Path to folder with GitLab activity JSON files (e.g. `output` from assembly_inspector) |
| `ANALYSIS_FOLDER` | Path for output Markdown reports |
| `ANALYSIS_USER_PROMPT` | Path to prompt file (e.g. `prompts/USER_PROMPT.md`) |
| `ANALYSIS_SYSTEM_PROMPT` | Optional. Path to system prompt file (e.g. `prompts/SYSTEM_PROMPT.md`). Sets LLM role and constraints. |
| `ANALYSIS_LLM_API_KEY` | API key for the LLM provider |
| `ANALYSIS_LLM_MODEL` | Model name (default: `gpt-4o-mini`) |
| `ANALYSIS_LLM_API_BASE` | API base URL (default: `https://api.openai.com/v1`) |
| `ANALYSIS_LLM_TEMPERATURE` | Sampling temperature for LLM (default: `0.2`) |
| `ANALYSIS_LLM_MAX_TOKENS` | Maximum tokens in LLM response (default: `8000`) |
| `ANALYSIS_API_TIMEOUT_SEC` | Request timeout in seconds (default: `60`) |
| `ANALYSIS_ATTEMPTS_NUMBER` | Max retries on timeout before marking file as Not Processed (default: `3`) |
| `ANALYSIS_PARALLEL_REQUESTS_NUMBER` | Number of parallel requests to LLM (default: `3`) |

## Prompt Template

The prompt file must contain the placeholder `{{ user_gitlab_activity_file }}`. It will be replaced with the content of each JSON file before sending to the LLM.

If `ANALYSIS_SYSTEM_PROMPT` is set, its content is sent as a system message to define the LLM's role, style, and constraints.

Example (in `SYSTEM_PROMPT.md`):

```
... your instructions ...
А теперь проанализируй следующий git-лог: {{ user_gitlab_activity_file }}
```

## Usage

```bash
python main.py
python main.py --overwrite      # Force reprocess all files
```

or, when installed as a package:

```bash
gitlab-activity-analyzer
gitlab-activity-analyzer --overwrite      # Force reprocess all files
```

All configuration is read from `.env`.
By default, unchanged files are skipped (detected by `report.csv` + input file modified date).

### CLI arguments

| Argument | Default | Description |
|----------|---------|-------------|
| `--overwrite` | `False` | Reprocess all files even if input was not modified since last run |

## Input / Output Structure

**Input:** Nested folders with JSON files, e.g.:

```
input/
  Python/
    sergey.boykov/
      user_gitlab_activity_202602.json
```

**Output:** Same structure with `.md` files:

```
output/
  Python/
    sergey.boykov/
      user_gitlab_activity_202602.md
  report.csv
```

## Report

`report.csv` is written to the output folder with a table:

| File Name | File Modified Date | Status | Process Start | Process Finish | Process Time |
|-----------|--------------------|--------|---------------|----------------|--------------|
| Python/sergey.boykov/user_gitlab_activity_202602.json | 2026-02-27 15:35:12 | Processed | 2026-02-27 15:36:06 | 2026-02-27 15:37:39 | 92.3s |
| ... | ... | Skipped | ... | ... | - |
| ... | ... | Not Processed | - |


## Linting & Formatting

```bash
# Config pre-commit
pre-commit install

# Run pre-commit for all the files
pre-commit run --all-files
```
