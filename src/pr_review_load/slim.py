"""Write and read the slim public dataset.

One row per pull request, without logins, titles, bodies, branches or comment
text. ``author_cluster`` is a per-repository key numbered by first appearance.
It lets readers recompute author-clustered results without republishing names.
"""

from __future__ import annotations

import csv
import gzip
import io
from pathlib import Path
from typing import Any

BOOL, INT, FLOAT, TEXT, LIST = "bool", "int", "float", "text", "list"

COLUMNS: dict[str, str] = {
    "repo": TEXT,
    "number": INT,
    "state": TEXT,
    "created_at": TEXT,
    "merged_at": TEXT,
    "closed_at": TEXT,
    "hours_to_merge": FLOAT,
    "changed_lines": INT,
    "size_bucket": TEXT,
    "excluded": BOOL,
    "exclusion_kind": TEXT,
    "exclusion_reasons": LIST,
    "in_main_metrics": BOOL,
    "in_merge_rate": BOOL,
    "agent_marked": BOOL,
    "agent": TEXT,
    "signal_reliability": TEXT,
    "disclosure_only": BOOL,
    "disclosure_answer": TEXT,
    "has_any_human_review": BOOL,
    "human_review_count": INT,
    "has_human_review": BOOL,
    "has_human_approval": BOOL,
    "has_comment_review_signal": BOOL,
    "formal_review_only_after_merge": BOOL,
    "human_review_comments": INT,
    "review_comments_per_100_lines": FLOAT,
    "bot_merged": BOOL,
    "merge_kind": TEXT,
    "self_merged": BOOL,
    "touches_test_file": BOOL,
    "files_truncated": BOOL,
    "author_cluster": TEXT,
    "repo_owner_type": TEXT,
    "repo_stars": INT,
}


def slim_rows(
    records: list[dict[str, Any]],
    unmerged: list[dict[str, Any]],
    repo_meta: dict[str, Any],
) -> list[dict[str, Any]]:
    merged = [{**r, "state": "merged", "in_merge_rate": r["in_main_metrics"]} for r in records]
    closed = [{**r, "state": "closed_unmerged", "in_main_metrics": False} for r in unmerged]
    clusters: dict[str, str] = {}
    rows = []
    for record in merged + closed:
        author = str(record.get("author") or "")
        if author and author not in clusters:
            clusters[author] = f"a{len(clusters) + 1:04d}"
        row = {name: record.get(name) for name in COLUMNS}
        row["exclusion_reasons"] = [
            str(reason).split(":", 1)[0] for reason in record.get("exclusion_reasons") or []
        ]
        row["disclosure_only"] = record.get("signal_reliability") == "self_reported_disclosure"
        row["author_cluster"] = clusters.get(author)
        row["repo_owner_type"] = repo_meta.get("owner_type")
        row["repo_stars"] = repo_meta.get("stars")
        rows.append(row)
    return rows


def write_slim(path: str | Path, rows: list[dict[str, Any]]) -> None:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=list(COLUMNS), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        out = {name: "" if row[name] is None else row[name] for name in COLUMNS}
        out["exclusion_reasons"] = ";".join(row["exclusion_reasons"])
        writer.writerow(out)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    # A fixed gzip timestamp keeps the file identical for identical rows.
    with open(path, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0, filename="") as gz:
        gz.write(buffer.getvalue().encode("utf-8"))


def _parse(value: str, kind: str) -> Any:
    if kind == LIST:
        return value.split(";") if value else []
    if value == "":
        return None
    if kind == BOOL:
        return {"True": True, "False": False}[value]
    if kind == INT:
        return int(value)
    if kind == FLOAT:
        return float(value)
    return value


def read_slim(path: str | Path) -> list[dict[str, Any]]:
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        rows = [
            {name: _parse(raw[name], kind) for name, kind in COLUMNS.items()}
            for raw in csv.DictReader(handle)
        ]
    for row in rows:
        row["author"] = row["author_cluster"] or ""
        row["merged"] = row["state"] == "merged"
    return rows
