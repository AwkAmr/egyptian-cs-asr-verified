"""Tests for Egyptian-Arabic-Lectures clean training index and rule filter."""
import csv
from pathlib import Path

from tools.filter_lectures import load_clean_index, rule_drop_reason

INDEX_PATH = Path(__file__).resolve().parents[1] / "patches" / "lectures_train_clean_index.csv"


def test_rule_drop_catches_garbage_and_preserves_valid_cs():
    assert rule_drop_reason("Error: 403 You do not have permission to access the File abc or it may not exist.") == "api_or_music_garbage"
    assert rule_drop_reason("Error: 500 Internal error encountered.") == "api_or_music_garbage"
    assert rule_drop_reason("[Music]") == "api_or_music_garbage"
    assert rule_drop_reason("") == "empty"
    assert rule_drop_reason("error ده الكمال لله وحده في ال accuracy") == ""
    assert rule_drop_reason("لو القيمة بتاعة ال foreign key does not exist") == ""


def test_clean_index_integrity_and_no_test_rows():
    with INDEX_PATH.open("r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 3770
    assert all("test" not in Path(r["shard"]).parts for r in rows)
    assert sum(1 for r in rows if r["tier"] == "garbage") == 27

    strict_set = load_clean_index(INDEX_PATH, mode="strict")
    standard_set = load_clean_index(INDEX_PATH, mode="standard")
    assert len(strict_set) == 3292
    assert len(standard_set) == 3611
    assert strict_set.issubset(standard_set)
