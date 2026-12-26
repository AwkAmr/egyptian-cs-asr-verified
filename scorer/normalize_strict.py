"""Frozen strict normalizer for Egyptian Arabic-English code-switching ASR.

Matches csasr.normalize exactly:
- Normalizes alif/hamza (أ إ آ ٱ -> ا), ya (ى -> ي), taa marbuta (ة -> ه)
- Strips Arabic diacritics (tashkeel), tatweel (ـ), and punctuation
- Lowercases Latin text
- Splits Arabic prefixes/suffixes attached directly to Latin words (الproject -> ال project)
"""
import re
import unicodedata

_DIACRITICS = re.compile(r"[\u064B-\u065F\u0670\u0640]")
_PUNCT = re.compile(r"[^\w\s]", re.UNICODE)
_AR_EN_BOUNDARY = re.compile(r"([\u0600-\u06FF])([A-Za-z0-9])|([A-Za-z0-9])([\u0600-\u06FF])")
_ATTACH_WAW = re.compile(r"(?:^|\s)و\s+(?=[\u0600-\u06FF])")

_AR_MAP = str.maketrans({
    "أ": "ا",
    "إ": "ا",
    "آ": "ا",
    "ٱ": "ا",
    "ى": "ي",
    "ة": "ه",
    "ؤ": "و",
    "ئ": "ي",
})


def normalize_strict(text: str) -> str:
    """Layer 2 frozen official normalizer (applied identically to ref and hyp)."""
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", str(text))
    text = _DIACRITICS.sub("", text)
    text = text.translate(_AR_MAP)
    text = text.lower()
    text = _PUNCT.sub(" ", text)
    text = _AR_EN_BOUNDARY.sub(
        lambda m: f"{m.group(1)} {m.group(2)}" if m.group(1) else f"{m.group(3)} {m.group(4)}",
        text,
    )
    return " ".join(text.split())


def attach_waw(text: str) -> str:
    """Layer 3 output post-processing: attach detached Arabic conjunction 'و ' to next Arabic word."""
    return _ATTACH_WAW.sub(
        lambda m: (m.group(0)[0] + "و") if m.group(0).startswith(" ") else "و",
        str(text),
    )
