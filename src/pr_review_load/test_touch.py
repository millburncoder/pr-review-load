"""Detect whether a pull request changed a test file.

The metric is a floor when GitHub's file list is truncated. Existing census
snapshots collected before file paths were stored cannot compute this metric.
"""

from __future__ import annotations

import re
from typing import Any

# Directory and filename patterns covering the portfolio languages and common
# layouts: pytest, Go, JS/TS, Java, C++, Ruby, and Kubernetes-style e2e trees.
_TEST_DIR = re.compile(
    r"(^|/)(tests?|specs?|__tests__|testdata|e2e|testing)(/|$)",
    re.IGNORECASE,
)
_TEST_FILE = re.compile(
    r"(^|/)"
    r"("
    r"test_[^/]+|"
    r"[^/]+_test\.[^/]+|"
    r"[^/]+\.(test|spec)\.[^/]+|"
    r"[^/]+_spec\.[^/]+|"
    r"conftest\.py"
    r")$",
    re.IGNORECASE,
)


def is_test_path(path: str) -> bool:
    text = (path or "").replace("\\", "/").strip()
    if not text:
        return False
    if _TEST_DIR.search(text):
        return True
    return bool(_TEST_FILE.search(text))


def file_paths(bundle: dict[str, Any]) -> list[str] | None:
    """Return stored file paths, or None when the snapshot has no file list."""
    if "files" not in bundle:
        pull = bundle.get("pull") or {}
        if "files" not in pull and "changed_files" not in pull:
            return None
        raw = pull.get("files") or pull.get("changed_files") or []
    else:
        raw = bundle.get("files") or []
    paths: list[str] = []
    for item in raw:
        if isinstance(item, str):
            paths.append(item)
        elif isinstance(item, dict):
            path = item.get("path") or item.get("filename")
            if path:
                paths.append(str(path))
    return paths


def touches_test_file(bundle: dict[str, Any]) -> bool | None:
    paths = file_paths(bundle)
    if paths is None:
        return None
    return any(is_test_path(path) for path in paths)


def files_truncated(bundle: dict[str, Any]) -> bool:
    return bool(bundle.get("files_truncated"))
