"""Tests für die formalen Prüfungen des Prüf-Agenten, die ohne Sprachmodell laufen."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.checker import _code_check, numbers_in  # noqa: E402
from core.models import Claim, Fact  # noqa: E402


def fact(fid: str, quote: str, url: str) -> Fact:
    return Fact(id=fid, statement=quote, quote=quote, source_id="Q1", source_url=url, quote_verified=True)


FACTS = {
    "F1": fact("F1", "Über 40.000 Unternehmen vertrauen auf sipgate", "https://www.sipgate.de"),
    "F2": fact("F2", "Gehaltsband: 75.000 – 90.000 € brutto jährlich", "input:job_description"),
    "F3": fact("F3", "Migration von 40 Cron-Jobs nach Apache Airflow", "input:candidate_profile"),
    "F4": fact("F4", "Du migrierst unsere Batch-Jobs von Cron-Skripten auf Apache Airflow.", "input:job_description"),
}


def claim(text: str, ids: list[str], kind: str = "fact_based") -> Claim:
    return Claim(text=text, kind=kind, fact_ids=ids)


def test_numbers_normalized():
    assert numbers_in("über 40.000 und 1,5 sowie 2 Tage") == {"40000", "15", "2"}


def test_correct_number_passes():
    assert _code_check(claim("Über 40.000 Unternehmen vertrauen auf sipgate.", ["F1"]), FACTS) is None


def test_changed_number_rejected():
    assert "50000" in _code_check(claim("Über 50.000 Unternehmen vertrauen auf sipgate.", ["F1"]), FACTS)


def test_invented_salary_rejected():
    assert "95000" in _code_check(claim("Sie verdienen bei uns mindestens 95.000 €.", ["F2"]), FACTS)


def test_salary_band_passes():
    assert _code_check(claim("Das Gehaltsband liegt bei 75.000 bis 90.000 € brutto.", ["F2"]), FACTS) is None


def test_bridge_needs_two_sources():
    assert "zweite Seite" in _code_check(claim("Sie haben 40 Cron-Jobs migriert.", ["F3"], "match"), FACTS)


def test_bridge_two_sources_passes():
    c = claim("Sie haben 40 Cron-Jobs nach Airflow migriert – genau das steht bei uns an.", ["F3", "F4"], "match")
    assert _code_check(c, FACTS) is None


def test_fact_without_id_rejected():
    assert _code_check(claim("Wir sind toll.", []), FACTS) is not None


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
        print(f"  ✓ {t.__name__}")
    print(f"{len(tests)} Tests bestanden.")
