"""Score ASR predictions across Official, +attach_waw, Verified, and Egy-Tolerant layers.

Usage:
    python scorer/evaluate.py --predictions runs/.../predictions.csv --patch patches/perle_egy_verified.csv
"""
import argparse
import json
from pathlib import Path

import jiwer
import pandas as pd

from .normalize_egy_tolerant import normalize_egy_tolerant
from .normalize_strict import attach_waw, normalize_strict


def _wer_cer(refs: list[str], hyps: list[str]) -> dict:
    pairs = [(r, h) for r, h in zip(refs, hyps) if r]
    if not pairs:
        return {"utterances": 0, "wer": 0.0, "cer": 0.0, "errors": 0, "ref_words": 0}
    r_list, h_list = zip(*pairs)
    w = jiwer.process_words(list(r_list), list(h_list))
    c = jiwer.process_characters(list(r_list), list(h_list))
    return {
        "utterances": len(pairs),
        "wer": round(100.0 * w.wer, 2),
        "cer": round(100.0 * c.cer, 2),
        "errors": int(w.substitutions + w.deletions + w.insertions),
        "ref_words": int(w.hits + w.substitutions + w.deletions),
    }


def evaluate(pred_csv: Path, patch_csv: Path | None = None) -> dict:
    df = pd.read_csv(pred_csv, keep_default_na=False)
    id_col = "id" if "id" in df.columns else "utt_id"
    ids = df[id_col].astype(str).tolist()
    orig_refs = df["reference"].astype(str).tolist()
    hyps = df["hypothesis"].astype(str).tolist()
    hyps_waw = [attach_waw(h) for h in hyps]

    results = {
        "official_strict": _wer_cer([normalize_strict(r) for r in orig_refs], [normalize_strict(h) for h in hyps]),
        "official_strict_attach_waw": _wer_cer([normalize_strict(r) for r in orig_refs], [normalize_strict(h) for h in hyps_waw]),
        "official_egy_tolerant_attach_waw": _wer_cer([normalize_egy_tolerant(r) for r in orig_refs], [normalize_egy_tolerant(h) for h in hyps_waw]),
    }

    if patch_csv and patch_csv.is_file():
        pdf = pd.read_csv(patch_csv, keep_default_na=False)
        patch_map = {str(r.utt_id): (str(r.verified_ref), str(r.issue_type)) for r in pdf.itertuples(index=False)}
        ver_refs, ver_hyps, ver_hyps_waw = [], [], []
        patched_count = 0
        dropped_count = 0
        for uid, oref, h, hw in zip(ids, orig_refs, hyps, hyps_waw):
            if uid in patch_map:
                vref, itype = patch_map[uid]
                if itype == "drop_corrupted" or vref == "DROP_CORRUPTED":
                    dropped_count += 1
                    continue
                if vref != oref:
                    patched_count += 1
                ver_refs.append(vref)
            else:
                ver_refs.append(oref)
            ver_hyps.append(h)
            ver_hyps_waw.append(hw)

        results["patch_summary"] = {
            "patch_file": str(patch_csv),
            "reviewed_rows": len(patch_map),
            "modified_refs": patched_count,
            "dropped_corrupted": dropped_count,
        }
        results["verified_strict"] = _wer_cer([normalize_strict(r) for r in ver_refs], [normalize_strict(h) for h in ver_hyps])
        results["verified_strict_attach_waw"] = _wer_cer([normalize_strict(r) for r in ver_refs], [normalize_strict(h) for h in ver_hyps_waw])
        results["verified_egy_tolerant_attach_waw"] = _wer_cer([normalize_egy_tolerant(r) for r in ver_refs], [normalize_egy_tolerant(h) for h in ver_hyps_waw])

    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--patch", type=Path, default=None)
    args = parser.parse_args()
    res = evaluate(args.predictions, args.patch)
    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
