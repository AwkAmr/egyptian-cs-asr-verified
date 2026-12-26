"""Unit tests for strict and Egyptian-tolerant normalizers."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scorer.normalize_egy_tolerant import normalize_egy_tolerant
from scorer.normalize_strict import attach_waw, normalize_strict


def test_strict_arabic_and_latin_rules():
    assert normalize_strict("أإآٱ ى ة ـ") == "اااا ي ه"
    assert normalize_strict("النهائي يؤمنوا") == "النهائي يؤمنوا"
    assert normalize_strict("الـproject بتاع الclient") == "ال project بتاع ال client"
    assert normalize_strict("I'm sure that's foo_bar ١٢٣") == "im sure thats foo bar 123"


def test_attach_waw():
    assert attach_waw("و ده و عملت و project") == "وده وعملت و project"


def test_egy_tolerant_doublets_and_waw_prefix():
    assert normalize_egy_tolerant("علشان دلوقت مافيش") == "عشان دلوقتي مفيش"
    assert normalize_egy_tolerant("ومعملتش وعلشان") == "وماعملتش وعشان"
    assert normalize_egy_tolerant("I'm gonna test النهائي") == "im gonna test النهائي"
