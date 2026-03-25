# GitLab Solid Export

Export GitLab user activity (commits and merge requests) to JSON files.

## Requirements

- Python 3.11+

## Install

```bash
pip install -r requirements.txt
```
or
```bash
pip install -e ".[dev]"
```

## Configuration

Required and optional settings are provided via a `.env` file in the project root (or environment variables). Copy `.env.example` to `.env` and adjust as needed.

**Required:**

| Variable | Description |
|----------|-------------|
| `GIT_BASE_URL` | GitLab instance URL (e.g. `https://gitlab.com`) |
| `GIT_TOKEN` | Personal access token for GitLab API |

**Optional:**

| Variable | Description | Default |
|----------|-------------|---------|
| `EXTRACT_FOLDER` | Output directory for JSON files ||
| `GIT_PAGE_SIZE` | Number of items per GitLab API page | `100` |
| `EXTRACT_ATTEMPTS_NUMBER` | Number of HTTP retry attempts on API errors | `3` |
| `EXTRACT_API_TIMEOUT_SEC` | HTTP timeout for API calls (seconds) | `60` |
| `EXTRACT_OUTPUT_FILE_MAX_SIZE_KB` | Maximum output file size in KB. If a monthly export exceeds this, it is split into files `_1`, `_2`, … Each part keeps full metadata; MRs/commits too large on their own are split by partitioning their `changes` array with `split_part`/`split_total` for reassembly. `0` = no limit. | `0` |
| `EXTRACT_OUTPUT_CHANGES_MAX_FILES` | Maximum number of file paths listed in each `changes[].files` array. When exceeded, the list is truncated and a `files_truncated` object (`shown`/`total`) is added to that change entry. `0` = no limit. | `0` |
| `EXTRACT_BANNED_FILE_PATTERNS` | Comma-separated glob patterns for files excluded from scanning (e.g. `*.md,*.lock`) | — |
| `EXTRACT_BANNED_COMMENT_AUTHORS` | Comma-separated usernames whose MR comments are excluded from export | — |
| `EXTRACT_BANNED_USERS` | Comma-separated usernames or user IDs to skip (ignored when `--included-user-list` is set) | — |
| `EXTRACT_BANNED_PROJECTS` | Comma-separated project IDs to skip | — |
| `EXTRACT_USER_LANGUAGES` | Manual user → language mapping, e.g. `alice:Python,bob:Go` | — |

## Usage

```bash
python main.py --date-from 20260101 --date-to 20260228 [options]
```

or, when installed as a package:

```bash
gitlab-activity-extractor --date-from 20260101 --date-to 20260228 [options]
```

### Options

| Option | Description | Default |
|--------|-------------|---------|
| `--date-from YYYYMMDD` | Start date (inclusive) | required |
| `--date-to YYYYMMDD` | End date (inclusive) | required |
| `--included-user-list` | User IDs or usernames to export; if omitted, all users are exported | `[]` |
| `--no-merge-requests` | Skip MR activity | off |
| `--no-commits` | Skip commit activity | off |
| `--include-comments` | Include MR comments (notes) in the export | off |
| `--include-project-list` | Only export activity for these GitLab project IDs | `[]` |
| `--diff-context` | Context lines kept before and after each diff hunk | `3` |
| `--collapse-threshold` | Collapse identical diffs within an MR when ≥ N files share the same diff (0 to disable) | `3` |
| `--no-diffs` | Strip diff content; keep only `file`, `added`, `removed` metadata | off |

### Examples

```bash
# Export a single user for February 2026
python main.py --included-user-list 50 --date-from 20260201 --date-to 20260228

# Export several users, include MR comments, skip commit activity
python main.py --included-user-list alice bob --date-from 20260101 --date-to 20260228 \
    --include-comments --no-commits

python main.py --date-from 20260101 --date-to 20260228
```

## Output

The tool writes JSON files per user per month under `{EXTRACT_FOLDER}/{language}/{username}/user_gitlab_activity_{YYYYMM}.json`. Each file contains `username` and `projects` with activity records (commits and merge requests, including file-level diffs).
