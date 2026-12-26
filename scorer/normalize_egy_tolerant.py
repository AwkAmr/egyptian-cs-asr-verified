"""Secondary Layer 2 normalizer unifying valid Egyptian Arabic orthographic doublets.

Applied identically to BOTH reference and hypothesis ONLY as a clearly labeled
secondary metric alongside the frozen strict normalizer.
"""
from .normalize_strict import normalize_strict

# Explicit, model-agnostic table of valid Egyptian Arabic orthographic doublets
# (after normalize_strict has unified alif/hamza, ya, and taa marbuta).
EGYPTIAN_DOUBLETS: dict[str, str] = {
    "تلت": "تلات",
    "دلوقت": "دلوقتي",
    "مافيش": "مفيش",
    "فيه": "في",
    "علشان": "عشان",
    "عاشان": "عشان",
    "الشتاء": "الشتا",
    "معملتش": "ماعملتش",
    "ماكنش": "ماكانش",
    "مكنش": "ماكانش",
    "ديه": "دي",
    "كدا": "كده",
    "برضه": "برضو",
    "برده": "برضو",
    "بردو": "برضو",
    "البنادمين": "البني ادمين",
    "باعمل": "بعمل",
    "باخد": "بخد",
    "باجي": "بجي",
    "عاوزه": "عايزه",
    "عاوز": "عايز",
    "ظلمه": "ضلمه",
    "حاجة": "حاجه",
    "انها": "انها",
    "لا": "لا",
    "لأ": "لا",
}


def normalize_egy_tolerant(text: str) -> str:
    """Apply strict normalization followed by Egyptian orthographic doublet unification."""
    norm = normalize_strict(text)
    if not norm:
        return ""
    out_tokens: list[str] = []
    for tok in norm.split():
        mapped = EGYPTIAN_DOUBLETS.get(tok, tok)
        out_tokens.extend(mapped.split())
    return " ".join(out_tokens)
