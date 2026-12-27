"""Model-agnostic training-split cleaning helper for Egyptian-Arabic-Lectures.

Refuses to touch or filter the official test/ split. Supports:
1. Rule-based detection of API crash messages (Error: 403/500/Timeout,
   httperror, googleapis), [Music]-only rows, and empty transcripts.
2. Loading curated clean training subsets from patches/lectures_train_clean_index.csv
   ('strict' = 3,292 clips / 27.35 h; 'standard' = 3,611 clips / 30.00 h).
"""
from __future__ import annotations

import argparse
import csv
import re
from pathlib import Path

from scorer.normalize_strict import normalize_strict

API_GARBAGE_RE = re.compile(
    r"^\s*Error:\s*(?:400|403|404|429|500|502|503|Timeout)"
    r"|httperror|generativelanguage\.googleapis\.com"
    r"|permission to access the File|Internal error encountered"
    r"|^\s*\[Music\]\s*$",
    re.I,
)


def rule_drop_reason(text: str) -> str:
    """Return a non-empty drop reason if a transcript is API/music garbage or empty."""
    s = str(text or "").strip()
    if not s:
        return "empty"
    if API_GARBAGE_RE.search(s):
        return "api_or_music_garbage"
    if not re.search(r"[\u0600-\u06ff]", s):
        return "no_arabic_text"
    if len(normalize_strict(s).split()) < 2:
        return "too_short"
    return ""


def load_clean_index(index_csv: Path, mode: str = "strict") -> set[tuple[str, int]]:
    """Return (shard, row_idx) pairs passing the selected tier ('strict' or 'standard')."""
    if mode == "strict":
        allowed = {"clean_strict"}
    elif mode == "standard":
        allowed = {"clean_strict", "clean_standard"}
    else:
        raise ValueError(f"Unsupported mode: {mode} (use 'strict' or 'standard')")

    keep: set[tuple[str, int]] = set()
    with index_csv.open("r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            shard = row["shard"]
            assert "test" not in Path(shard).parts, f"Refusing test/ shard in index: {shard}"
            if row["tier"] in allowed:
                keep.add((shard, int(row["row_idx"])))
    return keep


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--index",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "patches" / "lectures_train_clean_index.csv",
    )
    parser.add_argument("--mode", choices=["strict", "standard"], default="strict")
    args = parser.parse_args()
    pairs = load_clean_index(args.index, mode=args.mode)
    print(f"Loaded {len(pairs)} clean training rows ({args.mode}) from {args.index}")


if __name__ == "__main__":
    main()
