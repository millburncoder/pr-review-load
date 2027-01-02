"""Fail a weekly run if published files contain names or free text."""

from __future__ import annotations

import csv
import gzip
import json
import re
from pathlib import Path
from typing import Any, Iterable

from pr_review_load.slim import COLUMNS

FORBIDDEN_KEYS = {
    "author",
    "merged_by",
    "triggering_user",
    "login",
    "user",
    "user_id",
    "email",
    "title",
    "body",
    "comment",
    "comments",
    "commit_message",
    "commit_messages",
    "branch",
    "head_ref",
    "html_url",
    "url",
}

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
TEXT_SUFFIXES = {".md", ".json", ".csv", ".txt"}


def _walk_json(value: Any, path: str, problems: list[str]) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            key_text = str(key)
            if key_text in FORBIDDEN_KEYS:
                problems.append(f"{path}: forbidden key {key_text}")
            _walk_json(child, f"{path}.{key_text}", problems)
        return
    if isinstance(value, list):
        for index, child in enumerate(value):
            _walk_json(child, f"{path}[{index}]", problems)
        return
    if isinstance(value, str) and EMAIL.search(value):
        problems.append(f"{path}: email address")


def _check_csv_header(header: Iterable[str], path: str, problems: list[str]) -> None:
    names = [name.strip() for name in header]
    banned = set(names) & FORBIDDEN_KEYS
    if banned:
        problems.append(f"{path}: forbidden columns {sorted(banned)}")


def _read_text(path: Path) -> str:
    if str(path).endswith(".gz"):
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            return handle.read()
    return path.read_text(encoding="utf-8")


def check_public_tree(root: str | Path) -> list[str]:
    """Return problems found under ``root``. An empty list means the tree is clean."""
    base = Path(root)
    problems: list[str] = []
    if not base.exists():
        return [f"missing results directory: {base}"]
    for path in sorted(base.rglob("*")):
        if not path.is_file():
            continue
        relative = str(path.relative_to(base))
        suffixes = "".join(path.suffixes)
        if path.suffix == ".png":
            continue
        if suffixes.endswith(".csv.gz") or path.suffix == ".csv":
            text = _read_text(path)
            reader = csv.reader(text.splitlines())
            try:
                header = next(reader)
            except StopIteration:
                problems.append(f"{relative}: empty CSV")
                continue
            _check_csv_header(header, relative, problems)
            if suffixes.endswith(".csv.gz"):
                expected = list(COLUMNS)
                if header != expected:
                    problems.append(f"{relative}: slim dataset columns do not match main")
            if EMAIL.search(text):
                problems.append(f"{relative}: email address")
            continue
        if path.suffix == ".json" or path.name.endswith(".json"):
            try:
                payload = json.loads(_read_text(path))
            except json.JSONDecodeError as exc:
                problems.append(f"{relative}: invalid JSON ({exc})")
                continue
            _walk_json(payload, relative, problems)
            continue
        if path.suffix in TEXT_SUFFIXES or path.name == "README.md":
            text = _read_text(path)
            if EMAIL.search(text):
                problems.append(f"{relative}: email address")
    return problems


def assert_public_tree(root: str | Path) -> None:
    problems = check_public_tree(root)
    if problems:
        joined = "\n".join(problems)
        raise RuntimeError(f"public-data check failed:\n{joined}")
