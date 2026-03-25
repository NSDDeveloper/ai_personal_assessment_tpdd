"""Main workflow: process Markdown analysis files per user and generate summary reports."""

import csv
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Iterable

from app.config import PLACEHOLDER, load_config, load_prompt_template, load_system_prompt
from app.files import find_md_files, group_by_user, user_output_path
from app.llm_client import LLMClient


def _concatenate_user_reports(file_paths: list[Path]) -> str:
    """Read and concatenate MD files with traceable headers."""
    parts = []
    for path in file_paths:
        try:
            content = path.read_text(encoding="utf-8")
        except OSError as e:
            logging.warning("Cannot read %s: %s", path, e)
            continue
        parts.append(f"--- {path.name} ---\n\n{content}")
    return "\n\n".join(parts)


def _user_display(username: str, file_paths: list[Path], input_root: Path) -> str:
    """Return display name for user based on input path structure."""
    first_file = file_paths[0]
    if first_file.parent.resolve() == input_root.resolve():
        return username
    return str(first_file.parent.relative_to(input_root)).replace("\\", "/")


def process_single_user(
    username: str,
    file_paths: list[Path],
    input_root: Path,
    output_root: Path,
    prompt_template: str,
    client: LLMClient,
    config: dict,
) -> tuple[str, str, str, str, str, str]:
    """
    Process one user: concatenate reports, send to LLM (with retries), write output.
    Returns (user_display, status, process_start, process_finish, process_time).
    """
    process_start = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    output_path = user_output_path(username, file_paths, output_root)
    user_display = _user_display(username, file_paths, input_root)

    try:
        latest_mtime = max(p.stat().st_mtime for p in file_paths)
        user_modified_date = datetime.fromtimestamp(latest_mtime).strftime("%Y-%m-%d %H:%M:%S")
    except OSError as e:
        logging.warning("Cannot stat files for %s: %s", user_display, e)
        user_modified_date = "-"

    if not config.get("overwrite", False):
        existing_entries: Iterable[tuple[str, str]] = config.get("existing_entries", ())
        if (user_display, user_modified_date) in existing_entries and output_path.exists():
            process_finish = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            logging.info("Skipped %s (input not modified since last run)", user_display)
            return (user_display, user_modified_date, "Skipped", process_start, process_finish, "-")

    concatenated = _concatenate_user_reports(file_paths)
    if not concatenated:
        logging.warning("No readable content for %s", user_display)
        process_finish = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        return (user_display, user_modified_date, "Not Processed", process_start, process_finish, "-")

    user_message = prompt_template.replace(PLACEHOLDER, concatenated)
    start = time.perf_counter()
    success = False

    for attempt in range(config["attempts"]):
        content, success = client.complete(user_message)
        elapsed = time.perf_counter() - start

        if success:
            break
        logging.info(
            "Timeout for %s (attempt %d/%d), retrying",
            user_display,
            attempt + 1,
            config["attempts"],
        )

    if not success:
        logging.warning("Failed %s after %d attempts", user_display, config["attempts"])
        process_finish = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        return (user_display, user_modified_date, "Not Processed", process_start, process_finish, "-")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        output_path.write_text(content, encoding="utf-8")
    except OSError as e:
        logging.error("Cannot write %s: %s", output_path, e)
        process_finish = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        return (user_display, user_modified_date, "Not Processed", process_start, process_finish, f"{elapsed:.1f}s")

    logging.info("Processed %s in %.1fs", user_display, elapsed)
    process_finish = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return (user_display, user_modified_date, "Processed", process_start, process_finish, f"{elapsed:.1f}s")


def run(overwrite: bool = False) -> int:
    """Process all users and generate summary reports. Returns exit code."""
    try:
        config = load_config()
    except ValueError as e:
        logging.error("%s", e)
        return 1

    config["overwrite"] = overwrite

    try:
        prompt_template = load_prompt_template(config["prompt_path"])
    except OSError as e:
        logging.error("Cannot read prompt file: %s", e)
        return 1

    system_prompt_path = config.get("system_prompt_path")
    config["system_prompt"] = load_system_prompt(system_prompt_path)
    if config["system_prompt"]:
        logging.info("Using system prompt from %s", system_prompt_path)
    elif system_prompt_path and system_prompt_path.exists() is False:
        logging.warning("System prompt file not found: %s", system_prompt_path)

    input_root = config["input_folder"]
    output_root = config["output_folder"]
    if not input_root.exists():
        logging.error("Input folder does not exist: %s", input_root)
        return 1

    report_path = output_root / "report.csv"
    existing_entries: set[tuple[str, str]] = set()
    if report_path.exists():
        try:
            with open(report_path, newline="", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    user_name = row.get("User")
                    user_modified_date = row.get("User Modified Date")
                    if user_name and user_modified_date:
                        existing_entries.add((user_name, user_modified_date))
        except OSError as e:
            logging.warning("Cannot read existing report %s: %s", report_path, e)

    md_files = find_md_files(input_root)
    user_groups = group_by_user(md_files, input_root)
    logging.info("Found %d Markdown files for %d users in %s", len(md_files), len(user_groups), input_root)

    if not user_groups:
        logging.info("No users to process.")
        return 0

    client = LLMClient(config)
    stats: list[tuple[str, str, str, str, str, str]] = []
    parallel = config["parallel_requests"]
    logging.info("Processing with %d parallel requests", parallel)
    output_root.mkdir(parents=True, exist_ok=True)
    report_lock = threading.Lock()
    report_data: dict[str, tuple[str, str, str, str, str]] = {}

    config["existing_entries"] = existing_entries

    def _write_report() -> None:
        with open(report_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["User", "User Modified Date", "Status", "Process Start", "Process Finish", "Process Time"])
            for user_name in sorted(report_data):
                (
                    user_modified_date,
                    status,
                    process_start,
                    process_finish,
                    process_time,
                ) = report_data[user_name]
                writer.writerow([user_name, user_modified_date, status, process_start, process_finish, process_time])

    def update_report(
        user_name: str,
        user_modified_date: str,
        status: str,
        process_start: str,
        process_finish: str,
        process_time: str,
    ) -> None:
        with report_lock:
            report_data[user_name] = (user_modified_date, status, process_start, process_finish, process_time)
            _write_report()

    with ThreadPoolExecutor(max_workers=parallel) as executor:
        future_to_user = {
            executor.submit(
                process_single_user,
                username,
                paths,
                input_root,
                output_root,
                prompt_template,
                client,
                config,
            ): username
            for username, paths in user_groups.items()
        }
        for future in as_completed(future_to_user):
            username = future_to_user[future]
            try:
                stat = future.result()
                stats.append(stat)
                user_display, user_modified_date, status, process_start, process_finish, process_time = stat
                update_report(user_display, user_modified_date, status, process_start, process_finish, process_time)
            except Exception as e:
                paths = user_groups[username]
                user_display = _user_display(username, paths, input_root)
                logging.error("Unexpected error for %s: %s", user_display, e)
                ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                user_modified_date = "-"
                stats.append((user_display, user_modified_date, "Not Processed", ts, ts, "-"))
                update_report(user_display, user_modified_date, "Not Processed", ts, ts, "-")

    logging.info("Report written to %s", report_path)
    processed = sum(1 for _, _, status, *_ in stats if status == "Processed")
    skipped = sum(1 for _, _, status, *_ in stats if status == "Skipped")
    not_processed = len(stats) - processed - skipped
    logging.info("Summary: %d processed, %d skipped, %d not processed", processed, skipped, not_processed)
    return 0
