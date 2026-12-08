"""Streamlit-Oberfläche der Outreach-Engine.

Start:  .venv/bin/streamlit run app.py

Die Eingabefelder werden aus der gewählten Konfiguration erzeugt – die Oberfläche
kennt weder "Sales" noch "Recruiting".
"""

from __future__ import annotations

import html
import time
from pathlib import Path

import streamlit as st

from core.config import EngineConfig, has_profile, list_configs, load_config, reset_profile, save_profile
from core.llm import LLMError, describe
from core.models import STATUS_LABEL, Claim, Fact, RunResult
from core.pipeline import list_demo_runs, list_runs, load_run, run
from sources.web import FetchError

ROOT = Path(__file__).resolve().parent

ICON = {"supported": "✅", "unsupported": "❌", "generic": "💬", "violation": "⛔"}
KIND_LABEL = {"fact_based": "Inhalt", "match": "Brücke", "greeting": "Anrede/Gruß", "call_to_action": "Bitte"}

st.set_page_config(page_title="Outreach-Engine", page_icon="✉️", layout="wide")


# ---------------------------------------------------------------------------
# Seitenleiste: Anwendungsfall, Modell, gespeicherte Läufe
# ---------------------------------------------------------------------------

configs = {name: load_config(name) for name in list_configs()}

with st.sidebar:
    st.header("Outreach-Engine")
    config_name = st.radio(
        "Anwendungsfall",
        options=list(configs),
        format_func=lambda n: configs[n].label,
        help="Jeder Anwendungsfall ist eine YAML-Datei in configs/. Der Kern ist für alle gleich.",
    )
    st.caption(f"Modell: `{describe()}`")

    st.divider()
    st.subheader("Gespeicherte Läufe")
    demo_runs = [p for p in list_demo_runs() if f"_{config_name}" in p.stem]
    runs = demo_runs + [p for p in list_runs() if p.stem.endswith(f"_{config_name}")]

    def run_label(p: Path) -> str:
        if p in demo_runs:
            return "⭐ Demo · " + p.stem.split("_", 2)[-1].replace("-", " ")
        return p.stem.replace("_", " · ", 1)

    if runs:
        chosen = st.selectbox("Lauf", options=runs, format_func=run_label, label_visibility="collapsed")
        if st.button("Lauf laden", use_container_width=True):
            st.session_state["result"] = load_run(chosen)
    else:
        st.caption("Noch keine Läufe für diesen Anwendungsfall.")

    with st.expander("So funktioniert es"):
        st.markdown(
            "1. **Recherche-Agent** sammelt Fakten, jeweils mit wörtlichem Zitat.\n"
            "2. **Code** prüft jedes Zitat gegen den Quelltext (ohne KI).\n"
            "3. **Schreib-Agent** formuliert nur aus belegten Fakten.\n"
            "4. **Prüf-Agent** bewertet jeden Satz gegen die Zitate.\n"
            "5. Abgelehnte Sätze → Überarbeitung (max. 2 Runden).\n"
            "6. Was danach noch unbelegt ist, wird entfernt.\n\n"
            "Ergebnis ist immer ein **Entwurf** – es wird nichts versendet."
        )

config: EngineConfig = configs[config_name]

# Ein geladener Lauf eines anderen Anwendungsfalls passt nicht zur Auswahl
if "result" in st.session_state and st.session_state["result"].config_name != config_name:
    del st.session_state["result"]


# ---------------------------------------------------------------------------
# Eingabe
# ---------------------------------------------------------------------------

class StepTracker:
    """Zeigt die Schritte der Pipeline als Liste: erledigt (✅ + Dauer), laufend (Ladekreis).

    Die Pipeline meldet über on_progress Texte. Endet ein Text mit "…", beginnt ein neuer
    Schritt; sonst ist es ein Ergebnis (z. B. "Entwurf 2 freigegeben.") ohne Laufzeit.
    """

    def __init__(self, placeholder, status) -> None:
        self.placeholder = placeholder
        self.status = status
        self.steps: list[dict] = []  # {"text", "start", "end", "state"}

    def _close_running(self, state: str = "done") -> None:
        for s in self.steps:
            if s["state"] == "running":
                s["state"], s["end"] = state, time.monotonic()

    def update(self, message: str) -> None:
        self._close_running()
        now = time.monotonic()
        running = message.rstrip().endswith("…")
        self.steps.append({"text": message, "start": now, "end": None if running else now,
                           "state": "running" if running else "info"})
        if running:
            self.status.update(label=message)  # Kopfzeile zeigt ebenfalls den aktuellen Schritt
        self._render()

    def finish(self) -> None:
        self._close_running()
        self._render()

    def fail(self) -> None:
        self._close_running("failed")
        self._render()

    def _render(self) -> None:
        rows = []
        for s in self.steps:
            text = html.escape(s["text"])
            if s["state"] == "running":
                rows.append(f'<div class="oe-step oe-running"><span class="oe-spinner"></span>{text}</div>')
            elif s["state"] == "done":
                secs = s["end"] - s["start"]
                text = text.removesuffix("…").rstrip()
                rows.append(f'<div class="oe-step">✅ {text} <span class="oe-time">{secs:.0f} s</span></div>')
            elif s["state"] == "failed":
                rows.append(f'<div class="oe-step">❌ {text}</div>')
            else:
                rows.append(f'<div class="oe-step oe-info">↳ {text}</div>')
        self.placeholder.markdown(STEP_CSS + "\n".join(rows), unsafe_allow_html=True)


STEP_CSS = """<style>
.oe-step { padding: 0.15rem 0; }
.oe-running { font-weight: 600; }
.oe-info { opacity: 0.75; padding-left: 1.6rem; }
.oe-time { opacity: 0.55; font-size: 0.85em; margin-left: 0.4rem; }
.oe-spinner {
  display: inline-block; width: 0.95em; height: 0.95em; margin-right: 0.55rem;
  vertical-align: -0.12em; border-radius: 50%;
  border: 2px solid rgba(128,128,128,0.3); border-top-color: #ff4b4b;
  animation: oe-spin 0.8s linear infinite;
}
@keyframes oe-spin { to { transform: rotate(360deg); } }
</style>
"""


def profile_editor(config: EngineConfig) -> None:
    """Absender und Nachrichtenwerte bearbeiten; gespeichert in profiles/<name>.yaml."""
    own = has_profile(config.name)
    title = f"👤 Profil: {config.sender.name}, {config.sender.organization}"
    with st.expander(title + (" · eigenes Profil" if own else " · Standard"), expanded=False):
        st.caption(
            "Diese Werte nutzt der Schreib-Agent. Absender-Fakten gelten als belegt, "
            "darum nur Aussagen eintragen, die wirklich stimmen. Ein Fakt pro Zeile."
        )
        version = st.session_state.get(f"profile-version-{config.name}", 0)
        k = f"{config.name}-profile-{version}"  # neuer Key nach Speichern/Zurücksetzen -> Felder neu befüllt
        with st.form(f"profile-{config.name}"):
            c1, c2, c3 = st.columns(3)
            name = c1.text_input("Name", value=config.sender.name, key=f"{k}-name")
            role = c2.text_input("Rolle", value=config.sender.role, key=f"{k}-role")
            org = c3.text_input("Unternehmen", value=config.sender.organization, key=f"{k}-org")
            facts = st.text_area(
                "Fakten über den Absender (einer pro Zeile)",
                value="\n".join(f.statement for f in config.sender.facts),
                height=120, key=f"{k}-facts",
            )
            recipient = st.text_input("Empfänger", value=config.recipient, key=f"{k}-recipient")
            goal = st.text_input("Ziel der Nachricht", value=config.goal, key=f"{k}-goal")
            tone = st.text_area("Ton", value=config.tone, height=68, key=f"{k}-tone")
            c4, c5 = st.columns(2)
            language = c4.selectbox("Sprache", options=["de", "en"], index=["de", "en"].index(config.language),
                                    key=f"{k}-language")
            max_words = c5.number_input("Maximale Wortzahl", min_value=40, max_value=400, step=10,
                                        value=config.max_words, key=f"{k}-max_words")
            b1, b2 = st.columns(2)
            save = b1.form_submit_button("Profil speichern", type="primary", use_container_width=True)
            reset = b2.form_submit_button("Auf Standard zurücksetzen", use_container_width=True, disabled=not own)

        if save:
            profile = {
                "sender": {
                    "name": name.strip(), "role": role.strip(), "organization": org.strip(),
                    "facts": [{"statement": line.strip()} for line in facts.splitlines() if line.strip()],
                },
                "recipient": recipient.strip(), "goal": goal.strip(), "tone": tone.strip(),
                "language": language, "max_words": int(max_words),
            }
            empty = [label for label, v in [("Name", name), ("Unternehmen", org), ("Ziel", goal)] if not v.strip()]
            if empty:
                st.warning(f"Bitte ausfüllen: {', '.join(empty)}")
            else:
                try:
                    save_profile(config.name, profile)
                except ValueError as e:
                    st.error(f"Profil ungültig: {e}")
                else:
                    st.session_state[f"profile-version-{config.name}"] = version + 1
                    st.toast("Profil gespeichert.")
                    st.rerun()
        if reset:
            reset_profile(config.name)
            st.session_state[f"profile-version-{config.name}"] = version + 1
            st.toast("Standardwerte aus der Konfiguration wiederhergestellt.")
            st.rerun()


st.title(config.label)
st.caption(config.description)
profile_editor(config)

# Beispiel-Auswahl (aus der Konfiguration). Ein Wechsel füllt die Felder neu.
example_values: dict[str, str] = {}
example_key = "leer"
if config.examples:
    options = [None] + config.examples
    chosen_example = st.selectbox(
        "Beispiel",
        options=options,
        index=1,
        format_func=lambda e: "– eigene Eingabe –" if e is None else e.label,
        help="Fiktive Beispiele aus der Konfiguration. Die Felder lassen sich danach frei bearbeiten.",
    )
    if chosen_example is not None:
        example_values = chosen_example.load()
        example_key = chosen_example.name

with st.form("inputs"):
    inputs: dict[str, str] = {}
    for field in config.inputs:
        value = example_values.get(field.name, "")
        key = f"{config.name}-{field.name}-{example_key}"  # neuer Key je Beispiel -> Feld wird neu befüllt
        if field.kind == "url":
            inputs[field.name] = st.text_input(
                field.label, value=value, placeholder="https://www.beispiel.de", help=field.help, key=key
            )
        else:
            inputs[field.name] = st.text_area(field.label, value=value, height=220, help=field.help, key=key)
    use_cache = True
    if any(f.kind == "url" for f in config.inputs):
        use_cache = not st.checkbox(
            "Website neu abrufen",
            value=False,
            help="Standardmäßig wird ein früherer Abruf aus cache/web/ genutzt – die Demo läuft so ohne Netz.",
        )
    submitted = st.form_submit_button("Entwurf erstellen", type="primary")

if submitted:
    missing = [f.label for f in config.inputs if not inputs.get(f.name, "").strip()]
    if missing:
        st.warning(f"Bitte ausfüllen: {', '.join(missing)}")
    else:
        with st.status("Pipeline läuft …", expanded=True) as status:
            tracker = StepTracker(st.empty(), status)
            try:
                result = run(config, inputs, on_progress=tracker.update, use_cache=use_cache)
                tracker.finish()
                st.session_state["result"] = result
                status.update(label=f"Fertig nach {result.duration_s:.0f} s", state="complete", expanded=False)
            except (LLMError, FetchError, ValueError) as e:
                tracker.fail()
                status.update(label="Fehler", state="error")
                st.error(str(e))


# ---------------------------------------------------------------------------
# Ergebnis
# ---------------------------------------------------------------------------


def fact_block(fact: Fact) -> None:
    if fact.origin == "sender":
        st.markdown(f"**[{fact.id}]** {fact.statement}  \n*Angabe des Absenders (Konfiguration)*")
        return
    source = fact.source_url
    link = f"[{source}]({source})" if source.startswith("http") else f"`{source}`"
    st.markdown(f"**[{fact.id}]** {fact.statement}")
    st.markdown(f"> „{fact.quote}“  \n> — {link}")


def claim_row(claim: Claim, status: str, reason: str, facts_by_id: dict[str, Fact]) -> None:
    label = f"{ICON[status]}  {claim.text}"
    with st.expander(label, expanded=False):
        cols = st.columns([1, 1, 3])
        cols[0].markdown(f"**Art:** {KIND_LABEL[claim.kind]}")
        cols[1].markdown(f"**Urteil:** {STATUS_LABEL[status]}")
        cols[2].markdown(f"**Begründung:** {reason}")
        if claim.fact_ids:
            st.markdown("**Belege**")
            for fid in claim.fact_ids:
                if fid in facts_by_id:
                    fact_block(facts_by_id[fid])
                else:
                    st.markdown(f"**[{fid}]** – *unbekannte Fakt-ID*")


def show_result(result: RunResult) -> None:
    draft, review = result.final_draft, result.final_review
    if draft is None or review is None:
        st.info("Lauf enthält keinen geprüften Entwurf.")
        return
    facts_by_id = {f.id: f for f in result.facts}
    safe = result.safe_claims()
    removed = len(draft.claims) - len(safe)
    has_content = any(c.kind == "fact_based" for c in safe)

    st.divider()

    # Kennzahlen
    m = st.columns(5)
    m[0].metric("Quellen", len(result.sources))
    m[1].metric("Fakten belegt", len(result.facts))
    m[2].metric("Fakten verworfen", len(result.rejected_facts), help="Zitat stand nicht im Quelltext")
    m[3].metric("Entwürfe", len(result.drafts))
    m[4].metric("Dauer", f"{result.duration_s:.0f} s" if result.duration_s else "–")

    left, right = st.columns([1, 1], gap="large")

    # Links: die fertige Nachricht
    with left:
        st.subheader("Entwurf")
        if result.approved:
            st.success("Alle Sätze belegt.")
        elif not has_content:
            st.error(
                f"{removed} Satz/Sätze entfernt – es bleibt kein inhaltlicher Satz übrig. "
                "Bitte manuell ergänzen oder ein stärkeres Modell verwenden."
            )
        else:
            st.warning(f"{removed} unbelegte(r) Satz/Sätze entfernt (Sicherheitsnetz).")
        message = f"Betreff: {draft.subject}\n\n" + "\n".join(c.text for c in safe)
        st.text_area("Nachricht", value=message, height=300, label_visibility="collapsed")
        st.caption(f"{sum(len(c.text.split()) for c in safe)} Wörter · Entwurf, kein automatischer Versand")

    # Rechts: jeder Satz mit Urteil und Belegen
    with right:
        st.subheader("Satz für Satz")
        st.caption("Satz aufklappen, um Belege und Prüfergebnis zu sehen.")
        for v in review.verdicts:
            claim_row(draft.claims[v.claim_index], v.status, v.reason, facts_by_id)
        for issue in review.draft_issues:
            st.warning(issue)

    # Details
    st.divider()
    tab_hist, tab_facts, tab_sources, tab_log = st.tabs(
        [f"Verlauf ({len(result.drafts)} Entwürfe)", f"Fakten ({len(result.facts)})",
         f"Quellen ({len(result.sources)})", "Protokoll"]
    )

    with tab_hist:
        for d, r in zip(result.drafts, result.reviews):
            state = "freigegeben" if r.approved else f"{len(r.rejected)} abgelehnt"
            with st.container(border=True):
                st.markdown(f"**Entwurf {d.round}** – {state}")
                for v in r.verdicts:
                    c = d.claims[v.claim_index]
                    st.markdown(f"{ICON[v.status]} {c.text}")
                    if v.status != "supported":
                        st.caption(f"↳ {STATUS_LABEL[v.status]}: {v.reason}")
                for issue in r.draft_issues:
                    st.caption(f"⚠ {issue}")

    with tab_facts:
        for f in result.facts:
            fact_block(f)
        if result.rejected_facts:
            st.markdown("#### Verworfen – Zitat nicht im Quelltext gefunden")
            st.caption("Diese Aussagen hätte das Modell gern verwendet. Die Zitat-Prüfung hat sie gestoppt.")
            for f in result.rejected_facts:
                st.markdown(f"~~[{f.id}] {f.statement}~~  \n> „{f.quote}“")

    with tab_sources:
        for s in result.sources:
            note = " · gekürzt" if s.truncated else ""
            with st.expander(f"{s.id} · {s.title} · {len(s.text)} Zeichen{note}"):
                st.caption(s.url)
                st.text(s.text)

    with tab_log:
        st.caption("Vollständiges Prüfprotokoll dieses Laufs: Quellen, Fakten, alle Entwürfe und Urteile.")
        st.download_button(
            "JSON herunterladen",
            data=result.model_dump_json(indent=2),
            file_name=f"{result.started_at:%Y%m%d-%H%M%S}_{result.config_name}.json",
            mime="application/json",
        )


if "result" in st.session_state:
    show_result(st.session_state["result"])
