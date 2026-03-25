"""Main workflow: process JSON files and generate report."""

import csv
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Iterable

from app.config import PLACEHOLDER, load_config, load_prompt_template, load_system_prompt
from app.files import find_json_files, input_to_output_path
from app.llm_client import LLMClient


def process_single_file(
    input_path: Path,
    input_root: Path,
    output_root: Path,
    prompt_template: str,
    client: LLMClient,
    config: dict,
) -> tuple[str, str, str, str, str, str]:
    """
    Process one JSON file: read, send to LLM (with retries), write output.
    Returns (file_display, status, process_start, process_finish, process_time).
    """
    rel_path = input_path.relative_to(input_root)
    file_display = str(Path(input_root.name) / rel_path).replace("\\", "/")
    process_start = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    try:
        mtime = input_path.stat().st_mtime
        file_modified_date = datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M:%S")
    except OSError as e:
        logging.warning("Cannot stat %s: %s", input_path, e)
        file_modified_date = "-"

    output_path = input_to_output_path(input_path, input_root, output_root)

    if not config.get("overwrite", False):
        existing_entries: Iterable[tuple[str, str]] = config.get("existing_entries", ())
        if (file_display, file_modified_date) in existing_entries and output_path.exists():
            process_finish = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            logging.info("Skipped %s (input not modified since last run)", file_display)
            return (file_display, file_modified_date, "Skipped", process_start, process_finish, "-")

    try:
        with open(input_path, encoding="utf-8") as f:
            file_content = f.read()
    except OSError as e:
        logging.warning("Cannot read %s: %s", input_path, e)
        process_finish = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        return (file_display, file_modified_date, "Not Processed", process_start, process_finish, "-")

    user_message = prompt_template.replace(PLACEHOLDER, file_content)
    start = time.perf_counter()
    success = False

    for attempt in range(config["attempts"]):
        content, success = client.complete(user_message)
        elapsed = time.perf_counter() - start

        if success:
            break
        logging.info(
            "Timeout for %s (attempt %d/%d), retrying",
            file_display,
            attempt + 1,
            config["attempts"],
        )

    if not success:
        logging.warning("Failed %s after %d attempts", file_display, config["attempts"])
        process_finish = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        return (file_display, file_modified_date, "Not Processed", process_start, process_finish, "-")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(content)
    except OSError as e:
        logging.error("Cannot write %s: %s", output_path, e)
        process_finish = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        return (file_display, file_modified_date, "Not Processed", process_start, process_finish, f"{elapsed:.1f}s")

    logging.info("Processed %s in %.1fs", file_display, elapsed)
    process_finish = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return (file_display, file_modified_date, "Processed", process_start, process_finish, f"{elapsed:.1f}s")


def run(overwrite: bool = False) -> int:
    """Process all JSON files and generate report. Returns exit code."""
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
                    file_name = row.get("File Name")
                    file_modified_date = row.get("File Modified Date")
                    if file_name and file_modified_date:
                        existing_entries.add((file_name, file_modified_date))
        except OSError as e:
            logging.warning("Cannot read existing report %s: %s", report_path, e)

    json_files = find_json_files(input_root)
    logging.info("Found %d JSON files in %s", len(json_files), input_root)

    if not json_files:
        logging.info("No files to process.")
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
            writer.writerow(
                ["File Name", "File Modified Date", "Status", "Process Start", "Process Finish", "Process Time"]
            )
            for file_name in sorted(report_data):
                file_modified_date, status, process_start, process_finish, process_time = report_data[file_name]
                writer.writerow([file_name, file_modified_date, status, process_start, process_finish, process_time])

    def update_report(
        file_name: str,
        file_modified_date: str,
        status: str,
        process_start: str,
        process_finish: str,
        process_time: str,
    ) -> None:
        with report_lock:
            report_data[file_name] = (file_modified_date, status, process_start, process_finish, process_time)
            _write_report()

    with ThreadPoolExecutor(max_workers=parallel) as executor:
        future_to_path = {
            executor.submit(
                process_single_file,
                input_path,
                input_root,
                output_root,
                prompt_template,
                client,
                config,
            ): input_path
            for input_path in json_files
        }
        for future in as_completed(future_to_path):
            input_path = future_to_path[future]
            try:
                stat = future.result()
                stats.append(stat)
                file_name, file_modified_date, status, process_start, process_finish, process_time = stat
                update_report(file_name, file_modified_date, status, process_start, process_finish, process_time)
            except Exception as e:
                rel_path = input_path.relative_to(input_root)
                file_display = str(Path(input_root.name) / rel_path).replace("\\", "/")
                logging.error("Unexpected error for %s: %s", file_display, e)
                ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                file_modified_date = "-"
                stats.append((file_display, file_modified_date, "Not Processed", ts, ts, "-"))
                update_report(file_display, file_modified_date, "Not Processed", ts, ts, "-")

    logging.info("Report written to %s", report_path)
    processed = sum(1 for _, _, status, *_ in stats if status == "Processed")
    skipped = sum(1 for _, _, status, *_ in stats if status == "Skipped")
    not_processed = len(stats) - processed - skipped
    logging.info("Summary: %d processed, %d skipped, %d not processed", processed, skipped, not_processed)
    return 0
