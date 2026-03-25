"""Main workflow: process summary Markdown files and generate ranking report."""

import logging
import time

from app.config import PLACEHOLDER, load_config, load_prompt_template, load_system_prompt
from app.files import concatenate_files, find_md_files
from app.llm_client import LLMClient


def run() -> int:
    """Generate one ranking report from all summary Markdown files. Returns exit code."""
    try:
        config = load_config()
    except ValueError as e:
        logging.error("%s", e)
        return 1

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

    md_files = find_md_files(input_root)
    logging.info("Found %d Markdown files in %s", len(md_files), input_root)
    if not md_files:
        logging.info("No Markdown files to process.")
        return 0

    concatenated = concatenate_files(md_files)
    if not concatenated:
        logging.warning("No readable content found in input files.")
        return 1

    user_message = prompt_template.replace(PLACEHOLDER, concatenated)
    client = LLMClient(config)

    start = time.perf_counter()
    content: str | None = None
    success = False
    for attempt in range(config["attempts"]):
        content, success = client.complete(user_message)
        if success:
            break
        logging.info(
            "LLM request failed (attempt %d/%d), retrying",
            attempt + 1,
            config["attempts"],
        )

    elapsed = time.perf_counter() - start
    if not success or content is None:
        logging.error("Failed to generate ranking after %d attempts", config["attempts"])
        return 1

    output_path = output_root / "gitlab_activity_rank.md"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        output_path.write_text(content, encoding="utf-8")
    except OSError as e:
        logging.error("Cannot write %s: %s", output_path, e)
        return 1

    logging.info("Ranking report written to %s", output_path)
    logging.info("Completed in %.1fs", elapsed)
    return 0
