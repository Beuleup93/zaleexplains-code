"""Interface en direct : on regarde l'agent travailler, et le compteur d'échecs descendre."""

import sys
import tempfile
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from data_agent.cli import DATA, SCENARIOS, make_llm  # noqa: E402
from data_agent.corrupt import write_all  # noqa: E402
from data_agent.graph import run_agent  # noqa: E402

st.set_page_config(page_title="Agent data analyst", layout="wide")
st.title("Agent data analyst autonome")
st.caption("Il reçoit un CSV cassé, écrit du code, le fait tourner dans un bac à sable, et recommence tant que le validateur proteste.")

with st.sidebar:
    provider = st.selectbox("Modèle", ["scripted", "groq", "openai"], help="« scripted » rejoue du code écrit à l'avance : gratuit et sans réseau.")
    scenario = st.selectbox("Scénario scripté", list(SCENARIOS)) if provider == "scripted" else "success"
    model = st.text_input("Nom du modèle (facultatif)") if provider != "scripted" else None
    max_it = st.slider("Essais maximum", 1, 8, 5)
    confirmed = provider == "scripted" or st.checkbox(f"Je confirme l'appel réel à {provider} (quota ou crédit consommé)")
    go = st.button("Lancer l'agent", type="primary", disabled=not confirmed)

if not (DATA / "casse.csv").exists():
    write_all(DATA)
st.subheader("Le fichier de départ")
import pandas as pd  # noqa: E402

st.dataframe(pd.read_csv(DATA / "casse.csv", dtype=str).head(8), width="stretch")

if go:
    class Args:
        pass
    args = Args()
    args.provider, args.scenario, args.model = provider, scenario, model or None
    try:
        llm = make_llm(args)
    except Exception as exc:  # clé absente, par exemple
        st.error(str(exc))
        st.stop()
    counter, history_box, log_box = st.empty(), st.empty(), st.container()
    lines: list[str] = []

    def on_update(node, update, journal):
        event = journal.events[-1]
        lines.append(f"`{event['t']:6.1f}s` **{node}** — {event['message']}")
        log_box.markdown("\n\n".join(lines[-14:]))
        if "history" in update and update["history"]:
            counts = [h["checks_failed"] for h in update["history"]]
            counter.metric("Tests en échec", "erreur" if counts[-1] is None else counts[-1],
                           delta=None if len(counts) < 2 or None in counts[-2:] else counts[-1] - counts[-2], delta_color="inverse")
            history_box.write(" → ".join("erreur" if c is None else str(c) for c in counts))

    state, journal = run_agent(llm, DATA / "casse.csv", tempfile.mkdtemp(prefix="data_agent_"), max_it, on_update=on_update)
    (st.success if state["status"] == "succes" else st.error)(
        "Tous les tests passent." if state["status"] == "succes" else "Budget d'essais épuisé : voici ce qui reste cassé.")
    totals = journal.totals()
    c1, c2, c3 = st.columns(3)
    c1.metric("Appels au modèle", totals["calls"])
    c2.metric("Jetons", totals["tokens_in"] + totals["tokens_out"])
    c3.metric("Coût estimé", "n/a" if totals["cost_usd"] is None else f"{totals['cost_usd']:.4f} $")
    st.subheader("Rapport")
    components.html(Path(state["report_path"]).read_text(encoding="utf-8"), height=1400, scrolling=True)
    with st.expander("Code retenu"):
        st.code(state["code"], language="python")
