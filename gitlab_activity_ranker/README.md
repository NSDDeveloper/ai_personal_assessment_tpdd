# GitLab Activity Ranker

Python utility that processes Markdown summaries (output of `gitlab_activity_summarizer`) through an LLM prompt and produces one developer ranking report.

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
| `SUMMARY_FOLDER` | Path to folder with summary Markdown files (output of `gitlab_activity_summarizer`) |
| `RANKER_FOLDER` | Path for output ranking report |
| `RANKER_USER_PROMPT` | Path to user prompt file (e.g. `prompts/USER_PROMPT.md`) |
| `RANKER_SYSTEM_PROMPT` | Optional. Path to system prompt file (e.g. `prompts/SYSTEM_PROMPT.md`) |
| `RANKER_LLM_API_KEY` | API key for the LLM provider |
| `RANKER_LLM_MODEL` | Model name |
| `RANKER_LLM_API_BASE` | API base URL |
| `RANKER_LLM_TEMPERATURE` | Sampling temperature |
| `RANKER_LLM_MAX_TOKENS` | Maximum response tokens |
| `RANKER_API_TIMEOUT_SEC` | API timeout in seconds |
| `RANKER_ATTEMPTS_NUMBER` | Retry attempts for failed LLM requests |

## Usage

```bash
python main.py
```

or, when installed as a package:

```bash
gitlab-activity-ranker
```

## Input / Output Structure

- **Input:** `SUMMARY_FOLDER` with nested `.md` summary files.
- **Process:** all `.md` files are concatenated into one request body with block dividers.
- **Output:** one file `gitlab_activity_rank.md` in `RANKER_FOLDER`.
