"""Tests für die deterministische Zitat-Prüfung (laufen ohne Sprachmodell)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.quotes import quote_in_text  # noqa: E402

TEXT = """Nordlicht Logistik organisiert Lkw-Transporte für über 400 mittelständische
Händler in Norddeutschland. Unser Data-Team besteht aktuell aus fünf Personen –
und baut gerade eine „neue Datenplattform“ auf.
- **Mindestens 4 Jahre** Erfahrung im Data Engineering"""


def test_exact_quote():
    assert quote_in_text("organisiert Lkw-Transporte für über 400 mittelständische Händler", TEXT)


def test_whitespace_and_case_tolerated():
    assert quote_in_text("ORGANISIERT   Lkw-Transporte\nfür über 400", TEXT)


def test_typographic_variants_tolerated():
    assert quote_in_text('fünf Personen - und baut gerade eine "neue Datenplattform" auf', TEXT)


def test_markdown_ignored():
    assert quote_in_text("Mindestens 4 Jahre Erfahrung im Data Engineering", TEXT)


def test_ellipsis_parts_in_order():
    assert quote_in_text("Nordlicht Logistik organisiert ... Händler in Norddeutschland", TEXT)


def test_ellipsis_wrong_order_rejected():
    assert not quote_in_text("Händler in Norddeutschland ... Nordlicht Logistik organisiert", TEXT)


def test_paraphrase_rejected():
    assert not quote_in_text("organisiert Transporte für mehr als 400 Händler", TEXT)


def test_changed_number_rejected():
    assert not quote_in_text("Unser Data-Team besteht aktuell aus sechs Personen", TEXT)


def test_heading_as_label_tolerated():
    text = "## Skills\nPython, SQL, Apache Kafka"
    assert quote_in_text("Skills: Python, SQL, Apache Kafka", text)


def test_omitted_word_rejected():
    text = "Data Engineer bei FreshCart Online GmbH (fiktiv), Bremen, seit 2021"
    assert not quote_in_text("Data Engineer bei FreshCart Online GmbH, Bremen, seit 2021", text)


def test_too_short_rejected():
    assert not quote_in_text("Data", TEXT)


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
        print(f"  ✓ {t.__name__}")
    print(f"{len(tests)} Tests bestanden.")
