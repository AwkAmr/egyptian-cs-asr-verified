"""Secondary Layer 2 normalizer unifying valid Egyptian Arabic orthographic doublets.

Applied identically to BOTH reference and hypothesis ONLY as a clearly labeled
secondary metric alongside the frozen strict normalizer.
"""
from .normalize_strict import normalize_strict

# Explicit, model-agnostic table of human-approved Egyptian Arabic orthographic doublets
# (applied after normalize_strict has already unified alif/hamza, ya, and taa marbuta).
EGYPTIAN_DOUBLETS: dict[str, str] = {
    # Core Egyptian spelling doublets
    "تلت": "تلات",
    "دلوقت": "دلوقتي",
    "مافيش": "مفيش",
    "فيه": "في",
    "علشان": "عشان",
    "عاشان": "عشان",
    "الشتاء": "الشتا",
    "ديه": "دي",
    "كدا": "كده",
    "برضه": "برضو",
    "برده": "برضو",
    "بردو": "برضو",
    "البنادمين": "البني ادمين",
    "جوا": "جوه",
    "برا": "بره",
    "لسا": "لسه",
    "اصحابي": "صحابي",
    "اصحاب": "صحاب",
    "انهارده": "النهارده",
    "كذه": "كذا",
    "قوي": "اوي",
    "بتاعت": "بتاعه",
    "فكراها": "فاكراها",
    # Negation ما- <-> م-
    "معملتش": "ماعملتش",
    "ماكنش": "ماكانش",
    "مكنش": "ماكانش",
    "مكانش": "ماكانش",
    "مكنتش": "ماكنتش",
    "ماكتش": "ماكنتش",
    "معرفش": "ماعرفش",
    "محدش": "ماحدش",
    "متعملش": "ماتعملش",
    "متعرفش": "ماتعرفش",
    "ملوش": "مالوش",
    "ملهاش": "مالهاش",
    "ماعلش": "معلش",
    "مبعرفش": "مابعرفش",
    "مبتبقاش": "مابتبقاش",
    "معرفهاش": "ماعرفهاش",
    "معملناش": "ماعملناش",
    "مبتحسيش": "مابتحسيش",
    "مبداتش": "مابداتش",
    "ميتهياليش": "مايتهياليش",
    # Present tense با- <-> ب-
    "باعمل": "بعمل",
    "بجي": "باجي",
    "باصحي": "بصحي",
    "باروح": "بروح",
    "باتكلم": "بتكلم",
    "باسمع": "بسمع",
    "بانزل": "بنزل",
    "باقعد": "بقعد",
    "باعملها": "بعملها",
    "باقرا": "بقرا",
    "باعمله": "بعمله",
    "باتعرف": "بتعرف",
    # Future tense ها- <-> ه-
    "هاعرف": "هعرف",
    "هاقدر": "هقدر",
    "هابقي": "هبقي",
    "هاقولك": "هقولك",
    "هاعمل": "هعمل",
    "هاقول": "هقول",
    "هاروح": "هروح",
    "هاحاول": "هحاول",
    "هايجي": "هيجي",
    "هادخلهم": "هدخلهم",
    "هانروح": "هنروح",
    "هابعد": "هبعد",
    # Dialectal ث/ت, ذ/د, ظ/ض
    "الاثنين": "الاتنين",
    "اكثر": "اكتر",
    "كثير": "كتير",
    "بكثير": "بكتير",
    "كثيره": "كتيره",
    "ثاني": "تاني",
    "ثانيه": "تانيه",
    "الثانيه": "التانيه",
    "ثلاثه": "تلاته",
    "ياخذ": "ياخد",
    "ياخذوا": "ياخدوا",
    "ناخذ": "ناخد",
    "ظلمه": "ضلمه",
    "الظهر": "الضهر",
    "مظغوطه": "مضغوطه",
    "الظاهر": "الضاهر",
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
