"""Multi-model automated error flagger for blind audio-verified benchmark auditing.

Pools predictions from multiple diverse ASR architectures, skips clips where
models agree with the reference (or only differ by Layer 2 Egyptian doublets),
prioritizes high-confidence reference errors (misaligned clips, typos,
Arabic-transliterated English loanwords), and shuffles candidate hypotheses
with no model labels so human review is completely blind.

Usage:
    python tools/flag_candidates.py \
      --dataset perle \
      --dataset-dir "/path/to/data/perle" \
      --predictions m1.csv m2.csv m3.csv m4.csv \
      --attach-waw \
      --out work/perle_queue.json
"""
import argparse
import json
import random
import re
import sys
from pathlib import Path

import jiwer
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scorer.normalize_egy_tolerant import normalize_egy_tolerant
from scorer.normalize_strict import attach_waw, normalize_strict

_LATIN_RE = re.compile(r"[a-z]")


def load_audio_map(dataset: str, dataset_dir: Path, split: str = "test") -> dict[str, str]:
    """Map utt_id -> absolute audio file path for Perle or ArzEn."""
    if dataset == "perle":
        csv_path = dataset_dir / "egyptian_arabic_english.csv"
        df = pd.read_csv(csv_path, keep_default_na=False)
        id_col = "id" if "id" in df.columns else "utt_id"
        audio_map = {}
        for r in df.itertuples(index=False):
            uid = str(getattr(r, id_col))
            candidates = []
            for col in ("audio_path", "audio", "file_name"):
                val = getattr(r, col, "")
                if val:
                    vp = Path(str(val))
                    candidates.append(vp if vp.is_absolute() else dataset_dir / vp)
                    candidates.append(dataset_dir / vp.name)
                    if vp.parent.name in ("wavs", "audio"):
                        candidates.append(dataset_dir / vp.parent.name / vp.name)
            candidates.append(dataset_dir / "wavs" / f"{uid}.wav")
            candidates.append(dataset_dir / "audio" / f"{uid}.wav")
            resolved = next((c.resolve() for c in candidates if c.is_file()), candidates[-2].resolve())
            audio_map[uid] = str(resolved)
        return audio_map

    if dataset == "arzen":
        meta_path = dataset_dir / split / "metadata.csv"
        df = pd.read_csv(meta_path, keep_default_na=False)
        audio_map = {}
        for r in df.itertuples(index=False):
            uid = str(r.utt_id)
            audio_map[uid] = str((meta_path.parent / str(r.file_name)).resolve())
        return audio_map

    raise ValueError(f"Unsupported dataset: {dataset}")


def _has_en_translit_diff(ref_norm: str, hyp_norm: str) -> bool:
    if not ref_norm or not hyp_norm:
        return False
    out = jiwer.process_words(ref_norm, hyp_norm)
    rt, ht = out.references[0], out.hypotheses[0]
    for ch in out.alignments[0]:
        if ch.type == "substitute":
            for i, j in zip(range(ch.ref_start_idx, ch.ref_end_idx), range(ch.hyp_start_idx, ch.hyp_end_idx)):
                if not _LATIN_RE.search(rt[i]) and _LATIN_RE.search(ht[j]):
                    return True
    return False


def build_queue(
    dataset: str,
    dataset_dir: Path,
    pred_paths: list[Path],
    split: str = "test",
    use_attach_waw: bool = False,
    min_models_disagree: int = 2,
    include_all: bool = False,
    seed: int = 42,
) -> dict:
    audio_map = load_audio_map(dataset, dataset_dir, split=split)
    dfs = []
    for p in pred_paths:
        df = pd.read_csv(p, keep_default_na=False)
        id_col = "id" if "id" in df.columns else "utt_id"
        df = df.rename(columns={id_col: "utt_id"})
        dfs.append(df.set_index("utt_id"))

    common_ids = list(dfs[0].index)
    for df in dfs[1:]:
        common_ids = [uid for uid in common_ids if uid in df.index]

    rng = random.Random(seed)
    items = []
    skipped_clean = 0
    skipped_doublet_only = 0

    for uid in common_ids:
        orig_ref = str(dfs[0].loc[uid, "reference"])
        ref_strict = normalize_strict(orig_ref)
        ref_tol = normalize_egy_tolerant(orig_ref)
        if not ref_strict:
            continue

        raw_hyps = []
        norm_hyps_strict = []
        norm_hyps_tol = []
        wers_tol = []
        en_translit_votes = 0

        for df in dfs:
            h_raw = str(df.loc[uid, "hypothesis"])
            h_proc = attach_waw(h_raw) if use_attach_waw else h_raw
            h_s = normalize_strict(h_proc)
            h_t = normalize_egy_tolerant(h_proc)
            raw_hyps.append(h_proc)
            norm_hyps_strict.append(h_s)
            norm_hyps_tol.append(h_t)
            w_t = jiwer.wer(ref_tol, h_t) if ref_tol else 0.0
            wers_tol.append(w_t)
            if _has_en_translit_diff(ref_strict, h_s):
                en_translit_votes += 1

        n_disagree_strict = sum(1 for h_s in norm_hyps_strict if h_s != ref_strict)
        n_disagree_tol = sum(1 for h_t in norm_hyps_tol if h_t != ref_tol)

        if n_disagree_strict == 0 and not include_all:
            skipped_clean += 1
            continue
        if n_disagree_tol == 0 and not include_all:
            skipped_doublet_only += 1
            continue

        # Pairwise agreement among models that disagreed with ref
        disagree_hyps = [h_t for h_t in norm_hyps_tol if h_t != ref_tol]
        max_exact_consensus = max((disagree_hyps.count(h) for h in set(disagree_hyps)), default=0)
        mean_wer = sum(wers_tol) / len(wers_tol)
        min_wer = min(wers_tol)

        # Inter-model similarity among disagreeing hypotheses
        inter_wers = []
        for i in range(len(disagree_hyps)):
            for j in range(i + 1, len(disagree_hyps)):
                if disagree_hyps[i] and disagree_hyps[j]:
                    inter_wers.append(jiwer.wer(disagree_hyps[i], disagree_hyps[j]))
        min_inter_wer = min(inter_wers) if inter_wers else 1.0

        reasons = []
        priority = 0.0
        if min_wer >= 0.35 and min_inter_wer <= 0.25:
            reasons.append("likely_misaligned")
            priority += 100.0 + 50.0 * mean_wer
        if en_translit_votes >= 2:
            reasons.append("en_translit")
            priority += 60.0 + 10.0 * en_translit_votes
        if max_exact_consensus >= 2:
            reasons.append(f"consensus_{max_exact_consensus}of{len(dfs)}")
            priority += 40.0 * max_exact_consensus
        if n_disagree_tol >= min_models_disagree:
            reasons.append(f"disagree_{n_disagree_tol}of{len(dfs)}")
            priority += 15.0 * n_disagree_tol + 20.0 * mean_wer

        if not reasons:
            if not include_all:
                continue
            reasons.append("exhaustive_audit")

        # Deduplicate and blindly shuffle candidate hypotheses (no model names!)
        seen_norm = {ref_strict}
        blind_candidates = []
        for h_proc, h_s in zip(raw_hyps, norm_hyps_strict):
            if h_s not in seen_norm:
                seen_norm.add(h_s)
                blind_candidates.append(h_proc)
        rng.shuffle(blind_candidates)

        items.append({
            "utt_id": str(uid),
            "audio_path": audio_map.get(str(uid), ""),
            "original_ref": orig_ref,
            "candidates": blind_candidates,
            "reasons": reasons,
            "priority": round(priority, 2),
            "mean_wer_pct": round(100.0 * mean_wer, 1),
            "n_models_disagree": n_disagree_tol,
        })

    items.sort(key=lambda x: (-x["priority"], -x["mean_wer_pct"], x["utt_id"]))
    return {
        "dataset": dataset,
        "split": split,
        "total_clips": len(common_ids),
        "skipped_exact_match": skipped_clean,
        "skipped_doublet_only": skipped_doublet_only,
        "flagged_clips": len(items),
        "num_models_pooled": len(dfs),
        "items": items,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", choices=["perle", "arzen"], required=True)
    parser.add_argument("--dataset-dir", type=Path, required=True)
    parser.add_argument("--split", default="test", help="ArzEn split (train/dev/test)")
    parser.add_argument("--predictions", type=Path, nargs="+", required=True)
    parser.add_argument("--attach-waw", action="store_true", help="Apply attach_waw before comparing (recommended for Perle)")
    parser.add_argument("--min-models-disagree", type=int, default=2)
    parser.add_argument(
        "--include-all",
        action="store_true",
        help="Include every clip (even exact matches) for exhaustive 100%% full-corpus auditing",
    )
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    queue = build_queue(
        dataset=args.dataset,
        dataset_dir=args.dataset_dir,
        pred_paths=args.predictions,
        split=args.split,
        use_attach_waw=args.attach_waw,
        min_models_disagree=args.min_models_disagree,
        include_all=args.include_all,
        seed=args.seed,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(queue, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        f"[{args.dataset}/{args.split}] total={queue['total_clips']} | "
        f"skipped_clean={queue['skipped_exact_match']} | "
        f"skipped_doublet_only={queue['skipped_doublet_only']} | "
        f"flagged={queue['flagged_clips']} -> {args.out}"
    )


if __name__ == "__main__":
    main()
