# Egyptian Code-Switching ASR Verified Benchmarks

Human-verified, audio-checked annotation patches and a transparent three-layer evaluation suite for Egyptian Arabic-English code-switching automatic speech recognition (ASR) benchmarks:

- **`Perle-Verified`** (`patches/perle_egy_verified.csv`, **Complete**): Verified reference patch for the Egyptian Arabic-English split of `Perle-ai/ASR_Code_Switch` (300 clips; 118 audited rows, 77 verified fixes).
- **`Egyptian-Arabic-Lectures` Clean Train Index** (`patches/lectures_train_clean_index.csv`, **Training-only filter**): Quality-tiered row index for all 3,770 training clips of `ismaeeelxd/Egyptian-Arabic-Lectures` (removes 27 API-crash/`[Music]` garbage rows and flags noisy auto-transcripts, providing `strict` 3,292 clips / 27.35 h and `standard` 3,611 clips / 30.00 h tiers while leaving the official `test/` split untouched).
- **`ArzEn-Verified`** (`patches/arzen_test_verified.csv`, **Work in Progress - currently on hold**): Verified reference patch for the `ArzEn` Speech Corpus test split (1,470 clips; audit unfinished and not yet published).

> **No audio is re-hosted here.** This repository distributes lightweight UTF-8 annotation patches, guidelines, and evaluation scripts that join onto your own official download of ArzEn and Perle.

## Why separate patches in one repository?

1. **License compliance:** ArzEn and Perle carry distinct licenses; distributing text-only patches keeps redistribution clean.
2. **Domain separation:** ArzEn consists of spontaneous, unscripted bilingual interviews; Perle consists of curated 2026 code-switching clips. Reporting both separately prevents domain conflation.
3. **Contamination isolation:** Several public models show training overlap on ArzEn while remaining unseen on Perle. Keeping splits separate preserves contamination visibility.

## Three-Layer Evaluation Boundary

| Layer | Touches | Runs when | Purpose |
|---|---|---|---|
| **1. Dataset patches** | Ground-truth references only (`patches/*.csv`) | Offline, once | Audio-verified typos (`نعقد -> نقعد`), misaligned segments, and Arabic-transliterated English loanwords (`انستجرام -> instagram`). Never overwrites official sets. |
| **2. Evaluation normalization** | Both `reference` and `hypothesis` identically | At scoring time only | Frozen `normalize_strict` (alif/hamza, ya, taa marbuta, diacritics, punctuation, English lowercase, Latin-affix split) plus optional secondary `normalize_egy_tolerant` for valid Egyptian orthographic doublets (`تلت/تلات`, `دلوقتي/دلوقت`, `مفيش/مافيش`, `فيه/في`, `عشان/علشان`). |
| **3. Output post-processing** | Model `hypothesis` only | After decoding | Deterministic formatting (`remove_loops`, `attach_waw`), reported alongside raw output and applied identically to every system. |

## Quickstart

### 1. Flag candidate annotation issues (multi-model, blind)

```bash
python tools/flag_candidates.py \
  --dataset perle \
  --audio-map /path/to/perle/egyptian_arabic_english.csv \
  --predictions model1.csv model2.csv model3.csv model4.csv \
  --out work/perle_queue.json
```

### 2. Run the local blind audio reviewer

```bash
python tools/review_ui.py \
  --queue work/perle_queue.json \
  --patch patches/perle_egy_verified.csv \
  --port 8765
```

Open `http://127.0.0.1:8765` in your browser. Candidates are deduplicated and randomly shuffled with no model labels so every decision is grounded strictly in the audio.

### 3. Score any model across all three layers

```bash
python scorer/evaluate.py \
  --predictions /path/to/predictions.csv \
  --patch patches/perle_egy_verified.csv
```

### 4. Filter `Egyptian-Arabic-Lectures` training split (leaving `test/` untouched)

```bash
python tools/filter_lectures.py \
  --index patches/lectures_train_clean_index.csv \
  --mode strict
```

## License

Annotation patches, guidelines, and scripts are released under the [MIT License](LICENSE). Original audio and base transcripts remain under the respective licenses of `ArzEn`, `Perle-ai/ASR_Code_Switch`, and `ismaeeelxd/Egyptian-Arabic-Lectures`.
