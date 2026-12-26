# Egyptian Arabic-English Code-Switching Audit Guidelines

These guidelines govern all human-verified edits in `patches/*.csv` so that edits remain consistent, reproducible, and unbiased toward any single ASR system.

## Core Principles

1. **Audio is the only ground truth.** Never accept a candidate transcript without listening to the clip.
2. **Blind review.** Candidates from multiple diverse ASR architectures are shuffled and unlabeled (`Option A`, `Option B`, ...) during review.
3. **Minimal necessary edits.** If the original reference accurately reflects what was spoken, keep it unchanged (`verified_ok`).

## Transcription Rules

1. **Fix clear reference typos and misheard words (`typo`):**
   - Correct unmistakable spelling mistakes or wrong words verified against the audio (e.g., `نعقد` -> `نقعد`, `هعقد` -> `هقعد`).
2. **Write spoken English words and modern loanwords in standard Latin script (`en_translit`):**
   - When the speaker clearly pronounces an English word or technical loanword (e.g., `instagram`, `social`, `media`, `system`, `mobile`, `application`, `code`, `brand`, `post`), write it in standard English Latin spelling rather than Arabic transliteration (`انستجرام`, `السوشيال`, `ميديا`, `السيستم`, `الموبايل`, `الابليكيشن`).
   - Preserve spoken Arabic affixes attached to English words cleanly using space separation (`ال system`, `ال application`, `ب code`), matching standard strict normalization (`الproject -> ال project`).
3. **Preserve Egyptian dialect verbatim (never formalize to MSA):**
   - Keep natural Egyptian pronunciation and vocabulary (`عشان`, `دلوقتي`, `كده`, `مفيش`, `ازاي`). Never rewrite colloquial Egyptian into Modern Standard Arabic.
4. **Do not "correct" valid Egyptian orthographic doublets in the patch:**
   - Pairs such as `تلت`/`تلات`, `دلوقتي`/`دلوقت`, `مفيش`/`مافيش`, `فيه`/`في`, `عشان`/`علشان`, `الشتاء`/`الشتا`, `معملتش`/`ماعملتش` are all valid Egyptian Arabic spellings. Leave the original spelling intact in Layer 1; these are unified identically for both reference and hypothesis in Layer 2 (`scorer/normalize_egy_tolerant.py`).
5. **Flag misaligned or corrupted segments (`misaligned`):**
   - If the reference belongs to a different segment of the recording or the audio is unintelligible, mark `issue_type=misaligned` and either transcribe the true spoken audio or mark `DROP_CORRUPTED` if unintelligible.
6. **Keep `و` spacing untouched in Layer 1:**
   - Do not rewrite detached `و ` in ArzEn references just to match Perle; `attach_waw` is handled cleanly as Layer 3 output post-processing.

## Patch CSV Schema

Each file in `patches/` uses UTF-8 CSV with columns:

- `utt_id`: Exact utterance ID from the official dataset.
- `original_ref`: Untouched official reference text.
- `verified_ref`: Audio-verified reference text (equal to `original_ref` when `issue_type=verified_ok`).
- `issue_type`: One of `verified_ok`, `typo`, `en_translit`, `misaligned`, `mixed`, `drop_corrupted`.
- `notes`: Optional short reviewer note.
