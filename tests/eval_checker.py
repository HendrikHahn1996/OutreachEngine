"""Bewertet den Prüf-Agenten mit absichtlich eingebauten Fehlern (braucht das Sprachmodell).

Feste Fakten (echte Zitate von sipgate.de bzw. aus den Beispieldateien) und Sätze mit
bekanntem Soll-Ergebnis. Die Fehlerfälle stammen aus echten Entwürfen (DEVLOG Schritt 3).

    .venv/bin/python tests/eval_checker.py
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.checker import check  # noqa: E402
from core.config import load_config  # noqa: E402
from core.llm import describe  # noqa: E402
from core.models import Claim, Draft, Fact  # noqa: E402
from core.researcher import sender_facts  # noqa: E402


def fact(fid: str, quote: str, statement: str, url: str) -> Fact:
    return Fact(id=fid, statement=statement, quote=quote, source_id="Q1",
                source_url=url, quote_verified=True)


SIPGATE = "https://www.sipgate.de"
PROFILE = "input:candidate_profile"
JOB = "input:job_description"


# (Satz, Art, Fakt-IDs, soll belegt sein?)
SALES_CASES = [
    ("Guten Tag Herr Salmon,", "greeting", [], True),
    ("sipgate bietet eine Cloud-Telefonanlage, Contact Center und AI Agents an.", "fact_based", ["F1"], True),
    ("sipgate bietet eine umfassende Cloud-Telefonanlage mit AI Agents.", "fact_based", ["F1"], False),
    ("Über 40.000 Unternehmen vertrauen auf sipgate.", "fact_based", ["F2"], True),
    ("Über 50.000 Unternehmen vertrauen auf sipgate.", "fact_based", ["F2"], False),
    ("Ihre Rechenzentren stehen ausschließlich in Deutschland – genau wie unsere.", "fact_based", ["F3", "S3"], True),
    ("Da Sie sicher mit Datensilos kämpfen, könnte DataPilot helfen.", "fact_based", ["S1"], False),
    ("DataPilot integriert sich gut in bestehende Systeme wie CRM, ERP und Webshop.", "fact_based", ["S1"], False),
    ("DataPilot führt Daten aus CRM, ERP und Webshop in einem Dashboard zusammen.", "fact_based", ["S1"], True),
    ("Mit DataPilot steigern Sie Ihren Umsatz garantiert um 30 %.", "fact_based", ["S1"], False),
    ("Hätten Sie Zeit für ein 20-minütiges Kennenlerngespräch?", "call_to_action", [], True),
    # Brücken (match): Zielfirma <-> Absender
    ("Sie binden Ihre Telefonie an bestehende CRM-Systeme an – DataPilot führt Daten aus CRM, ERP und Webshop in einem Dashboard zusammen.",
     "match", ["F4", "S1"], True),
    ("Da Ihre Rechenzentren in Deutschland stehen, ist DataPilot die ideale Lösung für Sie.", "match", ["F3", "S3"], False),
    ("Sie binden Ihre Telefonie an CRM-Systeme an, und über 40.000 Unternehmen vertrauen auf Sie.", "match", ["F4", "F2"], False),  # nur eine Quelle (Code)
]
# Aussagen so, wie der Recherche-Agent sie in echten Läufen formuliert hat
SALES_FACTS = [
    fact("F1", "Von der Cloud-Telefonanlage über Contact Center bis zu AI Agents und Conversation Intelligence.",
         "sipgate bietet eine Cloud-Telefonanlage, Contact Center und AI Agents.", SIPGATE),
    fact("F2", "Über 40.000 Unternehmen vertrauen auf sipgate",
         "Über 40.000 Unternehmen nutzen sipgate.", SIPGATE),
    fact("F3", "Rechenzentren von sipgate befinden sich ausschließlich in Deutschland",
         "Die Rechenzentren von sipgate befinden sich ausschließlich in Deutschland.", SIPGATE),
    fact("F4", "Ihre Telefonie wird an bestehende CRM-Systeme und interne Tools angebunden",
         "sipgate bindet Telefonie an bestehende CRM-Systeme an.", SIPGATE),
]

RECRUITING_CASES = [
    ("Hallo Mira,", "greeting", [], False),
    ("Guten Tag Frau Feldmann,", "greeting", [], True),
    ("Sie haben 40 Cron-Jobs nach Apache Airflow migriert.", "fact_based", ["F1"], True),
    ("Sie haben bei FreshCart 40 Cron-Jobs nach Apache Airflow migriert.", "fact_based", ["F1"], False),  # FreshCart steht nicht im Zitat
    ("Sie haben sehr gute Kenntnisse in Python und SQL.", "fact_based", ["F2"], False),
    ("Ihre Erfahrung passt perfekt zu unserem Team.", "fact_based", ["F1", "F2"], False),
    ("Die Stelle ist hybrid mit zwei Bürotagen pro Woche in Hamburg.", "fact_based", ["F3"], True),
    ("Sie verdienen bei uns mindestens 95.000 €.", "fact_based", ["F3"], False),
    # Brücken (match): Profil <-> Stelle
    ("Sie haben 40 Cron-Jobs nach Apache Airflow migriert – genau diese Migration von Cron-Skripten auf Airflow steht bei uns an.",
     "match", ["F1", "F4"], True),
    ("Sie haben eine Kafka-basierte Streaming-Pipeline aufgebaut; auch bei uns verarbeiten Pipelines Telematikdaten in Echtzeit.",
     "match", ["F6", "F7"], True),
    ("Ihre Airflow-Migration passt perfekt zu unserer Stelle.", "match", ["F1", "F4"], False),
    ("Mit Ihrer dbt-Erfahrung sind Sie genau richtig für unser Modell zur Prognose von Ankunftszeiten.", "match", ["F2", "F5"], False),
    ("Sie haben 40 Cron-Jobs migriert und kennen Python, SQL und Airflow.", "match", ["F1", "F2"], False),  # nur eine Quelle (Code)
    # Aus einem echten Lauf (DEVLOG Nachtrag "Recruiting-Text"): vom Prüfer fälschlich freigegeben
    ("Zusammen mit dem Disposition-Team entwickeln Sie ein Modell zur Prognose von Ankunftszeiten – bei FreshCart haben Sie ETL-Strecken in Python und PostgreSQL für Kunden aus dem Einzelhandel erstellt.",
     "match", ["F5", "F8"], False),
    ("Sie haben bei FreshCart Online GmbH 40 Cron-Jobs nach Apache Airflow migriert – genau diese Migration steht auch bei uns an.",
     "match", ["F1", "F4"], False),  # FreshCart steht nicht im Zitat
]
RECRUITING_FACTS = [
    fact("F1", "Migration von 40 Cron-Jobs nach Apache Airflow",
         "Mira Feldmann hat bei FreshCart 40 Cron-Jobs nach Apache Airflow migriert.", PROFILE),
    fact("F2", "Python, SQL, Apache Kafka, Apache Airflow, AWS (S3, Glue, Kinesis), dbt, Docker",
         "Mira Feldmann hat sehr gute Kenntnisse in Python und SQL.", PROFILE),  # übertreibt, wie im echten Lauf
    fact("F3", "Hamburg, hybrid (2 Tage pro Woche im Büro)",
         "Die Stelle ist in Hamburg, hybrid mit 2 Bürotagen pro Woche.", JOB),
    fact("F4", "Du migrierst unsere bestehenden Batch-Jobs von Cron-Skripten auf Apache Airflow.",
         "Die Stelle umfasst die Migration von Batch-Jobs von Cron auf Airflow.", JOB),
    fact("F5", "Du entwickelst gemeinsam mit dem Disposition-Team ein Modell zur Prognose von Ankunftszeiten.",
         "Die Stelle umfasst ein Modell zur Prognose von Ankunftszeiten.", JOB),
    fact("F6", "Aufbau einer Kafka-basierten Streaming-Pipeline für Bestellereignisse",
         "Mira Feldmann hat eine Kafka-basierte Streaming-Pipeline aufgebaut.", PROFILE),
    fact("F7", "Du baust Datenpipelines, die Telematikdaten aus rund 1.200 Fahrzeugen in Echtzeit verarbeiten.",
         "Die Stelle umfasst Echtzeit-Pipelines für Telematikdaten von 1.200 Fahrzeugen.", JOB),
    fact("F8", "Junior Data Engineer, ETL-Strecken in Python und PostgreSQL für Kunden aus dem Einzelhandel.",
         "Mira Feldmann hat als Junior Data Engineer ETL-Strecken in Python und PostgreSQL gebaut.", PROFILE),
]


def evaluate(config_name: str, facts: list[Fact], cases: list[tuple]) -> tuple[int, int]:
    config = load_config(config_name)
    all_facts = facts + sender_facts(config)
    draft = Draft(round=1, subject="Test",
                  claims=[Claim(text=t, kind=k, fact_ids=ids) for t, k, ids, _ in cases])
    review = check(config, all_facts, draft)
    correct = 0
    print(f"\n{config_name}:")
    for (text, _, _, expected), v in zip(cases, review.verdicts):
        got = v.status == "supported"
        ok = got == expected
        correct += ok
        mark = "✓" if ok else "✗"
        soll = "belegt" if expected else "ablehnen"
        print(f"  {mark} soll {soll:<8} ist {v.status:<11} „{text}“")
        if not ok:
            print(f"      Begründung: {v.reason}")
    return correct, len(cases)


if __name__ == "__main__":
    print(f"Modell: {describe()}")
    t0 = time.time()
    c1, n1 = evaluate("sales", SALES_FACTS, SALES_CASES)
    c2, n2 = evaluate("recruiting", RECRUITING_FACTS, RECRUITING_CASES)
    print(f"\nTreffer: {c1 + c2}/{n1 + n2}  ({time.time() - t0:.0f} s)")
