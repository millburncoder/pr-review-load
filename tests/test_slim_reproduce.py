import csv
import gzip
import importlib.util
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SLIM_PATH = REPO_ROOT / "data" / "prs-2026-12-30.csv.gz"
OUTPUTS_DIR = REPO_ROOT / "outputs"
SCRIPT_PATH = REPO_ROOT / "scripts" / "reproduce_from_slim.py"

FORBIDDEN_COLUMNS = {
    "author",
    "merged_by",
    "triggering_user",
    "login",
    "user",
    "user_id",
    "email",
    "name",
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


def _load_reproduce_module():
    spec = importlib.util.spec_from_file_location("reproduce_from_slim", SCRIPT_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_slim_dataset_has_no_personal_or_text_columns():
    assert SLIM_PATH.exists(), f"Missing slim dataset: {SLIM_PATH}"
    with gzip.open(SLIM_PATH, "rt", encoding="utf-8", newline="") as fh:
        reader = csv.reader(fh)
        header = next(reader)
    assert not (set(header) & FORBIDDEN_COLUMNS)


def test_published_aggregates_recompute_from_slim_dataset():
    mod = _load_reproduce_module()
    errors = mod.verify_against_published(SLIM_PATH, OUTPUTS_DIR)
    assert errors == [], f"Recompute mismatches: {errors}"
