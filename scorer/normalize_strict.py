"""Frozen strict normalizer for Egyptian Arabic-English code-switching ASR.

Applies standard Arabic-English code-switching normalization:
- Normalizes alif/hamza (أ إ آ ٱ -> ا), ya (ى -> ي), taa marbuta (ة -> ه)
- Converts Eastern Arabic and Persian digits (٠-٩, ۰-۹) to ASCII 0-9
- Removes apostrophes, tatweel (ـ), Arabic diacritics (Mn), and punctuation
- Lowercases Latin text
- Splits Arabic prefixes/suffixes attached directly to Latin words (الproject -> ال project)
"""
import re
import unicodedata

_LETTERS = str.maketrans(
    {"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه", "ـ": None}
)
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_APOSTROPHES = re.compile(r"['’‘`]")
_ARABIC = "\u0621-\u064a"
_SCRIPT_SWITCH = re.compile(rf"(?<=[{_ARABIC}])(?=[a-z])|(?<=[a-z])(?=[{_ARABIC}])")
_ATTACH_WAW = re.compile(r"(?:^|\s)و\s+(?=[\u0600-\u06FF])")


def normalize_strict(text: str) -> str:
    """Layer 2 frozen official normalizer (applied identically to ref and hyp)."""
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", str(text)).translate(_LETTERS).translate(_DIGITS).lower()
    text = _APOSTROPHES.sub("", text)
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    text = "".join(c if c.isalnum() else " " for c in text)
    text = _SCRIPT_SWITCH.sub(" ", text)
    return " ".join(text.split())


def attach_waw(text: str) -> str:
    """Layer 3 output post-processing: attach detached Arabic conjunction 'و ' to next Arabic word."""
    return _ATTACH_WAW.sub(
        lambda m: (m.group(0)[0] + "و") if m.group(0).startswith(" ") else "و",
        str(text),
    )
