#!/usr/bin/env bash
#
# AI Personal Assessment TPDD Pipeline Orchestrator
# Runs extractor -> analyzer -> summarizer -> ranker for a given user list and date range.
# Requires .env files in each module directory to be pre-configured with consistent paths.
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

DATE_FROM=""
DATE_TO=""
USERS=()
PROJECTS=()
OVERWRITE=false
NO_MERGE_REQUESTS=false
NO_COMMITS=false
INCLUDE_COMMENTS=false
NO_DIFFS=false
DIFF_CONTEXT=""
COLLAPSE_THRESHOLD=""

log() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*"
}

usage() {
    cat <<EOF
Usage: $0 --date-from YYYYMMDD --date-to YYYYMMDD [options]
For example: $0 --date-from 20260101 --date-to 20260228 --included-user-list 50 --include-comments --overwrite

For more details see README.md
EOF
    exit 1
}

validate_yyyymmdd() {
    local val="$1"
    if [[ ! "$val" =~ ^[0-9]{8}$ ]]; then
        echo "Error: Invalid date format '$val'. Use YYYYMMDD (e.g. 20260201)." >&2
        exit 1
    fi
}

# Parse arguments
while [[ $# -gt 0 ]]; do
    case "$1" in
        --date-from)
            DATE_FROM="$2"
            shift 2
            ;;
        --date-to)
            DATE_TO="$2"
            shift 2
            ;;
        --included-user-list)
            shift
            while [[ $# -gt 0 && ! "$1" =~ ^-- ]]; do
                for u in $1; do
                    USERS+=("$u")
                done
                shift
            done
            ;;
        --include-project-list)
            shift
            while [[ $# -gt 0 && ! "$1" =~ ^-- ]]; do
                for p in $1; do
                    PROJECTS+=("$p")
                done
                shift
            done
            ;;
        --no-merge-requests)
            NO_MERGE_REQUESTS=true
            shift
            ;;
        --no-commits)
            NO_COMMITS=true
            shift
            ;;
        --include-comments)
            INCLUDE_COMMENTS=true
            shift
            ;;
        --no-diffs)
            NO_DIFFS=true
            shift
            ;;
        --diff-context)
            DIFF_CONTEXT="$2"
            shift 2
            ;;
        --collapse-threshold)
            COLLAPSE_THRESHOLD="$2"
            shift 2
            ;;
        --overwrite)
            OVERWRITE=true
            shift
            ;;
        -h|--help)
            usage
            ;;
        *)
            echo "Error: Unknown option '$1'." >&2
            usage
            ;;
    esac
done

# Validation
if [[ -z "$DATE_FROM" ]]; then
    echo "Error: --date-from is required." >&2
    usage
fi
if [[ -z "$DATE_TO" ]]; then
    echo "Error: --date-to is required." >&2
    usage
fi
validate_yyyymmdd "$DATE_FROM"
validate_yyyymmdd "$DATE_TO"

# Virtual environment check
if [[ -z "${VIRTUAL_ENV:-}" ]]; then
    log "WARNING: No Python virtual environment detected. Consider activating one first."
fi

log "Prerequisites: Ensure .env files in each module are configured with consistent paths."
if [[ ${#USERS[@]} -gt 0 ]]; then
    log "Users: ${USERS[*]}"
else
    log "Users: all"
fi
log "Period: $DATE_FROM - $DATE_TO"
log ""

OVERWRITE_FLAG=""
if [[ "$OVERWRITE" == "true" ]]; then
    OVERWRITE_FLAG="--overwrite"
fi

log "=== Stage 1/4: Extracting GitLab activity ==="
EXTRACTOR_ARGS=(--date-from "$DATE_FROM" --date-to "$DATE_TO")
[[ ${#USERS[@]} -gt 0 ]] && EXTRACTOR_ARGS+=(--included-user-list "${USERS[@]}")
[[ ${#PROJECTS[@]} -gt 0 ]] && EXTRACTOR_ARGS+=(--include-project-list "${PROJECTS[@]}")
[[ "$NO_MERGE_REQUESTS" == "true" ]] && EXTRACTOR_ARGS+=(--no-merge-requests)
[[ "$NO_COMMITS" == "true" ]] && EXTRACTOR_ARGS+=(--no-commits)
[[ "$INCLUDE_COMMENTS" == "true" ]] && EXTRACTOR_ARGS+=(--include-comments)
[[ "$NO_DIFFS" == "true" ]] && EXTRACTOR_ARGS+=(--no-diffs)
[[ -n "$DIFF_CONTEXT" ]] && EXTRACTOR_ARGS+=(--diff-context "$DIFF_CONTEXT")
[[ -n "$COLLAPSE_THRESHOLD" ]] && EXTRACTOR_ARGS+=(--collapse-threshold "$COLLAPSE_THRESHOLD")

python -m gitlab_activity_extractor.main "${EXTRACTOR_ARGS[@]}"

log "=== Stage 2/4: Analyzing activity via LLM ==="
python -m gitlab_activity_analyzer.main ${OVERWRITE_FLAG}

log "=== Stage 3/4: Summarizing analysis ==="
python -m gitlab_activity_summarizer.main ${OVERWRITE_FLAG}

log "=== Stage 4/4: Ranking developers from summaries ==="
python -m gitlab_activity_ranker.main

log "=== Pipeline complete ==="
