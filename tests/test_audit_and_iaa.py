"""Unit tests for exhaustive audit flagging and Inter-Annotator Agreement (IAA) scoring."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.compute_iaa import cohens_kappa, compute_iaa


def test_cohens_kappa_perfect_and_partial():
    assert cohens_kappa(["typo", "ok", "en", "ok"], ["typo", "ok", "en", "ok"]) == 1.0
    k = cohens_kappa(["typo", "ok", "en", "ok"], ["typo", "ok", "ok", "ok"])
    assert 0.5 < k < 1.0


def test_compute_iaa_metrics():
    df_a = pd.DataFrame(
        [
            {"utt_id": "1", "original_ref": "افتح انستجرام", "verified_ref": "افتح instagram", "issue_type": "en_translit", "notes": ""},
            {"utt_id": "2", "original_ref": "انا رايح البيت", "verified_ref": "انا رايح البيت", "issue_type": "verified_ok", "notes": ""},
            {"utt_id": "3", "original_ref": "نعقد هنا", "verified_ref": "نقعد هنا", "issue_type": "typo", "notes": ""},
            {"utt_id": "4", "original_ref": "شغل السيستم", "verified_ref": "شغل ال system", "issue_type": "en_translit", "notes": ""},
        ]
    )
    df_b = pd.DataFrame(
        [
            {"utt_id": "1", "original_ref": "افتح انستجرام", "verified_ref": "افتح instagram", "issue_type": "en_translit", "notes": ""},
            {"utt_id": "2", "original_ref": "انا رايح البيت", "verified_ref": "انا رايح البيت", "issue_type": "verified_ok", "notes": ""},
            {"utt_id": "3", "original_ref": "نعقد هنا", "verified_ref": "نقعد هنا", "issue_type": "typo", "notes": ""},
            {"utt_id": "4", "original_ref": "شغل السيستم", "verified_ref": "شغل السيستم", "issue_type": "verified_ok", "notes": ""},
        ]
    )
    res = compute_iaa(df_a, df_b)
    assert res["shared_clips"] == 4
    assert res["exact_strict_match_pct"] == 75.0
    assert res["edit_decision_agreement_pct"] == 75.0
    assert res["issue_type_agreement_pct"] == 75.0
    assert res["word_agreement_pct"] > 70.0
    assert res["issue_type_kappa"] > 0.6
