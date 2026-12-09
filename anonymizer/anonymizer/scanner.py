"""Folder scanning and source → target path mapping."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Iterator, List, Optional

from .config import REPORTS_DIRNAME


def validate_folders(source: str, target: str) -> List[str]:
    errors = []
    if not source:
        errors.append("Choose a source folder.")
    if not target:
        errors.append("Choose a target folder.")
    if errors:
        return errors
    src, tgt = Path(source).expanduser(), Path(target).expanduser()
    if not src.is_dir():
        errors.append(f"Source folder does not exist: {src}")
    if tgt.exists() and not tgt.is_dir():
        errors.append(f"Target is not a folder: {tgt}")
    if src.is_dir() and tgt.resolve() == src.resolve():
        errors.append("Target folder must be different from the source folder.")
    return errors


def _is_within(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def scan(source: Path, target: Path) -> Iterator[Path]:
    """All files under source (recursively), sorted; hidden files/folders, the target
    folder (if inside source) and report folders are skipped."""
    source, target = source.resolve(), target.resolve()
    for root, dirs, files in os.walk(source):
        root_path = Path(root)
        dirs[:] = sorted(
            d for d in dirs
            if not d.startswith(".")
            and d != REPORTS_DIRNAME
            and not _is_within(root_path / d, target)
        )
        for name in sorted(files):
            if name.startswith(".") or name.startswith("~$"):  # hidden / Office lock files
                continue
            yield root_path / name


def target_path(source_root: Path, target_root: Path, file: Path, output_name: str) -> Path:
    """Same relative folder as in the source, with the output file name."""
    rel_parent = file.resolve().parent.relative_to(source_root.resolve())
    return target_root / rel_parent / output_name


def resolve_conflict(path: Path, policy: str) -> Optional[Path]:
    """Apply the existing-file policy: overwrite | skip (returns None) | number."""
    if not path.exists() or policy == "overwrite":
        return path
    if policy == "skip":
        return None
    n = 2
    while True:
        candidate = path.with_name(f"{path.stem} ({n}){path.suffix}")
        if not candidate.exists():
            return candidate
        n += 1
