"""Mine candidate Egyptian Arabic orthographic doublets for human approval.

Combines two model-agnostic signals (run strictly on train/dev splits, never test):
1. Corpus-internal orthographic patterns: finds pairs of spellings that BOTH appear
   in human-written transcripts and follow known Egyptian spelling alternations
   (ما-/م-, با-/ب-, ها-/ه-, ث/ت, ذ/د/ز, ظ/ض, final ا/ه/اء/و, initial alif drop).
2. Optional multi-model word-level consensus: finds substitution pairs (ref -> hyp)
   where all supplied models independently predict the exact same word against ref.

Every candidate is printed for manual native-speaker approval before adding to
scorer/normalize_egy_tolerant.py.

Usage:
    python tools/mine_doublets.py \
      --transcripts /path/to/train/metadata.csv /path/to/dev/metadata.csv \
      --predictions dev_model1.csv dev_model2.csv
"""
import argparse
import re
import sys
from collections import Counter
from pathlib import Path

import jiwer
import pandas as pd
from rapidfuzz.distance import Levenshtein

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scorer.normalize_egy_tolerant import EGYPTIAN_DOUBLETS
from scorer.normalize_strict import normalize_strict

_LATIN_RE = re.compile(r"[a-z0-9]")

# High-precision Egyptian orthographic transformation rules: (pattern_name, fn(word) -> list[candidate])
def _generate_variants(word: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    n = len(word)
    if n < 3:
        return out

    # 1. Negation ما- <-> م- (verbs ending in ش, e.g. ماعرفش / معرفش)
    if word.startswith("ما") and word.endswith("ش") and n >= 5:
        out.append(("neg_ma_m", "م" + word[2:]))
    # 2. Present tense با- <-> ب- (e.g. باعمل / بعمل)
    if word.startswith("با") and n >= 5:
        out.append(("pres_ba_b", "ب" + word[2:]))
    # 3. Future tense ها- <-> ه- (e.g. هاعمل / هعمل)
    if word.startswith("ها") and n >= 5:
        out.append(("fut_ha_h", "ه" + word[2:]))
    # 4. Dialectal consonant shifts (single-letter or all occurrences)
    for src, dst, tag in [
        ("ث", "ت", "shift_th_t"),
        ("ذ", "د", "shift_dh_d"),
        ("ذ", "ز", "shift_dh_z"),
        ("ظ", "ض", "shift_z_d"),
    ]:
        if src in word:
            out.append((tag, word.replace(src, dst)))
    # 5. Final vowel / hamza alternations
    if word.endswith("اء") and n >= 4:
        out.append(("final_hamza_drop", word[:-1]))
    if word.endswith("ا") and n >= 3:
        out.append(("final_a_h", word[:-1] + "ه"))
    if word.endswith("و") and n >= 4:
        out.append(("final_w_h", word[:-1] + "ه"))
    if word.endswith("يه") and n >= 4:
        out.append(("final_yh_y", word[:-1]))
    # 6. Initial alif drop (e.g. اصحابي / صحابي, امبارح / مبارح)
    if word.startswith("ا") and not word.startswith("ال") and n >= 5:
        out.append(("init_alif_drop", word[1:]))
    if word.startswith("ال") and n >= 6:
        out.append(("init_al_a", "ا" + word[2:]))

    return out


def _is_already_unified(a: str, b: str) -> bool:
    return EGYPTIAN_DOUBLETS.get(a, a) == EGYPTIAN_DOUBLETS.get(b, b)


def mine_corpus_patterns(transcript_paths: list[Path], min_count: int = 2) -> list[dict]:
    vocab: Counter[str] = Counter()
    for p in transcript_paths:
        df = pd.read_csv(p, keep_default_na=False)
        col = "text" if "text" in df.columns else "reference"
        for text in df[col].astype(str):
            for tok in normalize_strict(text).split():
                if not _LATIN_RE.search(tok):
                    vocab[tok] += 1

    found: dict[tuple[str, str], dict] = {}
    for w, cnt in vocab.items():
        if cnt < min_count:
            continue
        for tag, var in _generate_variants(w):
            if var == w or vocab[var] < min_count:
                continue
            if _is_already_unified(w, var):
                continue
            pair = tuple(sorted((w, var)))
            score = min(cnt, vocab[var]) * 2 + (cnt + vocab[var]) * 0.1
            if pair not in found or score > found[pair]["score"]:
                found[pair] = {
                    "w1": w,
                    "c1": cnt,
                    "w2": var,
                    "c2": vocab[var],
                    "pattern": tag,
                    "score": round(score, 1),
                }

    return sorted(found.values(), key=lambda x: (-x["score"], -min(x["c1"], x["c2"])))


def mine_model_consensus(pred_paths: list[Path], min_agree: int = 2) -> list[dict]:
    if len(pred_paths) < 2:
        return []
    dfs = []
    for p in pred_paths:
        df = pd.read_csv(p, keep_default_na=False)
        id_col = "id" if "id" in df.columns else "utt_id"
        dfs.append(df.rename(columns={id_col: "utt_id"}).set_index("utt_id"))

    common_ids = list(dfs[0].index)
    for df in dfs[1:]:
        common_ids = [uid for uid in common_ids if uid in df.index]

    consensus: Counter[tuple[str, str]] = Counter()
    for uid in common_ids:
        ref = normalize_strict(str(dfs[0].loc[uid, "reference"]))
        if not ref:
            continue
        sub_maps = []
        for df in dfs:
            hyp = normalize_strict(str(df.loc[uid, "hypothesis"]))
            if not hyp:
                sub_maps.append({})
                continue
            out = jiwer.process_words(ref, hyp)
            rt, ht = out.references[0], out.hypotheses[0]
            smap = {}
            for ch in out.alignments[0]:
                if ch.type == "substitute":
                    for i, j in zip(range(ch.ref_start_idx, ch.ref_end_idx), range(ch.hyp_start_idx, ch.hyp_end_idx)):
                        smap[i] = (rt[i], ht[j])
            sub_maps.append(smap)

        shared_positions = set(sub_maps[0].keys())
        for sm in sub_maps[1:]:
            shared_positions &= set(sm.keys())

        for pos in shared_positions:
            pairs_at_pos = {sm[pos] for sm in sub_maps}
            if len(pairs_at_pos) == 1:
                rw, hw = next(iter(pairs_at_pos))
                if _LATIN_RE.search(rw) or _LATIN_RE.search(hw):
                    continue
                if _is_already_unified(rw, hw):
                    continue
                if Levenshtein.distance(rw, hw) <= 2 and max(len(rw), len(hw)) >= 3:
                    consensus[(rw, hw)] += 1

    return [
        {"ref": rw, "hyp": hw, "consensus_count": c}
        for (rw, hw), c in consensus.most_common()
        if c >= min_agree
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--transcripts", type=Path, nargs="+", required=True)
    parser.add_argument("--predictions", type=Path, nargs="*", default=[])
    parser.add_argument("--min-count", type=int, default=2)
    parser.add_argument("--top", type=int, default=40)
    args = parser.parse_args()

    corpus_hits = mine_corpus_patterns(args.transcripts, min_count=args.min_count)
    print(f"=== Signal 1: Corpus-internal Egyptian orthographic pattern pairs (top {args.top} of {len(corpus_hits)}) ===")
    for item in corpus_hits[: args.top]:
        print(f"  [{item['pattern']:16s}] {item['w1']} ({item['c1']}x)  <->  {item['w2']} ({item['c2']}x)")

    if args.predictions:
        cons_hits = mine_model_consensus(args.predictions, min_agree=2)
        print(f"\n=== Signal 2: Multi-model word-level consensus pairs on dev (top {args.top} of {len(cons_hits)}) ===")
        for item in cons_hits[: args.top]:
            print(f"  {item['consensus_count']:3d}x  ref: {item['ref']}  ->  all models: {item['hyp']}")


if __name__ == "__main__":
    main()
