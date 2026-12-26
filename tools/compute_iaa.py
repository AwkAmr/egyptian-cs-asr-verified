"""Inter-Annotator Agreement (IAA) helper for blind double-annotation audits.

Supports two workflows:
1. Build a blind random subset queue for a second independent annotator:
     python tools/compute_iaa.py sample --queue work/perle_full_queue.json --n 50 --seed 42 --out work/iaa_50_queue.json
2. Compute inter-annotator agreement between two patch CSV files:
     python tools/compute_iaa.py score --patch-a patches/perle_egy_verified.csv --patch-b work/perle_annotator2.csv
"""
import argparse
import json
import random
import sys
from collections import Counter
from pathlib import Path

import jiwer
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scorer.normalize_strict import normalize_strict


def cohens_kappa(labels_a: list[str], labels_b: list[str]) -> float:
    """Compute unweighted Cohen's kappa across two aligned categorical label lists."""
    n = len(labels_a)
    if n == 0:
        return 0.0
    po = sum(1 for a, b in zip(labels_a, labels_b) if a == b) / n
    ca, cb = Counter(labels_a), Counter(labels_b)
    pe = sum((ca[k] / n) * (cb[k] / n) for k in set(ca) | set(cb))
    if pe >= 1.0:
        return 1.0 if po == 1.0 else 0.0
    return round((po - pe) / (1.0 - pe), 4)


def compute_iaa(patch_a: pd.DataFrame, patch_b: pd.DataFrame) -> dict:
    """Compute transcript, word-level, edit-decision, and issue-category IAA on shared utt_ids."""
    da = patch_a.assign(utt_id=patch_a["utt_id"].astype(str)).set_index("utt_id")
    db = patch_b.assign(utt_id=patch_b["utt_id"].astype(str)).set_index("utt_id")
    shared = [uid for uid in db.index if uid in da.index]
    if not shared:
        raise ValueError("No overlapping utt_id rows between patch A and patch B")

    refs_a, refs_b = [], []
    edit_a, edit_b = [], []
    cat_a, cat_b = [], []
    exact_norm = 0

    for uid in shared:
        orig = str(da.loc[uid, "original_ref"])
        va = str(da.loc[uid, "verified_ref"])
        vb = str(db.loc[uid, "verified_ref"])
        na, nb = normalize_strict(va), normalize_strict(vb)
        refs_a.append(na)
        refs_b.append(nb)
        if na == nb:
            exact_norm += 1
        edit_a.append("modified" if normalize_strict(va) != normalize_strict(orig) else "unchanged")
        edit_b.append("modified" if normalize_strict(vb) != normalize_strict(orig) else "unchanged")
        cat_a.append(str(da.loc[uid, "issue_type"]))
        cat_b.append(str(db.loc[uid, "issue_type"]))

    pairs = [(a, b) for a, b in zip(refs_a, refs_b) if a]
    inter_wer = jiwer.wer([p[0] for p in pairs], [p[1] for p in pairs]) if pairs else 0.0

    return {
        "shared_clips": len(shared),
        "exact_strict_match_pct": round(100.0 * exact_norm / len(shared), 2),
        "word_agreement_pct": round(100.0 * max(0.0, 1.0 - inter_wer), 2),
        "inter_annotator_wer_pct": round(100.0 * inter_wer, 2),
        "edit_decision_agreement_pct": round(100.0 * sum(a == b for a, b in zip(edit_a, edit_b)) / len(shared), 2),
        "edit_decision_kappa": cohens_kappa(edit_a, edit_b),
        "issue_type_agreement_pct": round(100.0 * sum(a == b for a, b in zip(cat_a, cat_b)) / len(shared), 2),
        "issue_type_kappa": cohens_kappa(cat_a, cat_b),
    }


def sample_blind_queue(queue_path: Path, n: int, seed: int, out_path: Path) -> dict:
    """Create a blind random N-clip queue for an independent second annotator."""
    q = json.loads(queue_path.read_text(encoding="utf-8"))
    items = list(q["items"])
    rng = random.Random(seed)
    chosen = rng.sample(items, min(n, len(items)))
    for it in chosen:
        rng.shuffle(it["candidates"])
    out_q = {
        **q,
        "flagged_clips": len(chosen),
        "iaa_sample_size": len(chosen),
        "iaa_seed": seed,
        "items": chosen,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out_q, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out_q


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("sample", help="Sample a blind N-clip queue for Annotator 2")
    sp.add_argument("--queue", type=Path, required=True)
    sp.add_argument("--n", type=int, default=50)
    sp.add_argument("--seed", type=int, default=42)
    sp.add_argument("--out", type=Path, required=True)

    sc = sub.add_parser("score", help="Score IAA between two completed patch CSV files")
    sc.add_argument("--patch-a", type=Path, required=True)
    sc.add_argument("--patch-b", type=Path, required=True)
    sc.add_argument("--out", type=Path, default=None)

    args = parser.parse_args()
    if args.cmd == "sample":
        res = sample_blind_queue(args.queue, args.n, args.seed, args.out)
        print(f"Wrote {res['iaa_sample_size']} blind IAA clips -> {args.out}")
    else:
        df_a = pd.read_csv(args.patch_a, keep_default_na=False)
        df_b = pd.read_csv(args.patch_b, keep_default_na=False)
        res = compute_iaa(df_a, df_b)
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
