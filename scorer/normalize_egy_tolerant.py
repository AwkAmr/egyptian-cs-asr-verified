"""Secondary Layer 2 normalizer unifying valid Egyptian Arabic orthographic doublets.

Applied identically to BOTH reference and hypothesis ONLY as a clearly labeled
secondary metric alongside the frozen strict normalizer.
Loads the human-approved doublet table from guidelines/egyptian_doublets.csv.
"""
import csv
from pathlib import Path

from .normalize_strict import normalize_strict

DOUBLETS_CSV = Path(__file__).resolve().parents[1] / "guidelines" / "egyptian_doublets.csv"


def load_egyptian_doublets(csv_path: Path = DOUBLETS_CSV) -> dict[str, str]:
    """Load variant -> canonical mappings from a UTF-8 CSV file."""
    doublets: dict[str, str] = {}
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            variant = row["variant"].strip()
            canonical = row["canonical"].strip()
            if variant and canonical:
                doublets[variant] = canonical
    return doublets


EGYPTIAN_DOUBLETS: dict[str, str] = load_egyptian_doublets()


def normalize_egy_tolerant(text: str) -> str:
    """Apply strict normalization followed by Egyptian orthographic doublet unification."""
    norm = normalize_strict(text)
    if not norm:
        return ""
    out_tokens: list[str] = []
    for tok in norm.split():
        if tok in EGYPTIAN_DOUBLETS:
            mapped = EGYPTIAN_DOUBLETS[tok]
        elif tok.startswith("و") and tok[1:] in EGYPTIAN_DOUBLETS:
            mapped = "و" + EGYPTIAN_DOUBLETS[tok[1:]]
        else:
            mapped = tok
        out_tokens.extend(mapped.split())
    return " ".join(out_tokens)
