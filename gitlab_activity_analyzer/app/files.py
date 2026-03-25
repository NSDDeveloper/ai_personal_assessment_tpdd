"""File discovery and path mapping utilities."""

from pathlib import Path

from app.config import FILE_PATTERN


def find_json_files(input_dir: Path) -> list[Path]:
    """Return sorted paths to JSON files under input_dir."""
    return sorted(input_dir.rglob(FILE_PATTERN))


def input_to_output_path(input_path: Path, input_root: Path, output_root: Path) -> Path:
    """Map input file path to output .md path preserving structure."""
    rel = input_path.relative_to(input_root)
    md_name = rel.with_suffix(".md")
    return output_root / md_name
