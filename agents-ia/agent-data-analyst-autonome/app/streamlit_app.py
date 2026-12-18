"""Interface en direct : on regarde l'agent travailler, et le compteur d'échecs descendre."""

import sys
import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st
import json

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from data_agent.cli import DATA, SCENARIOS, make_llm  # noqa: E402
from data_agent.corrupt import write_all  # noqa: E402
from data_agent.evaluator import score  # noqa: E402
from data_agent.graph import run_agent  # noqa: E402
from data_agent.report import counter_fig, distribution_fig, figure_bytes, initial_checks  # noqa: E402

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
start_df = pd.read_csv(DATA / "casse.csv", dtype=str)
st.caption(f"{len(start_df):,} lignes, {start_df.shape[1]} colonnes : faites défiler pour tout voir.".replace(",", " "))
st.dataframe(start_df, height=320, width="stretch")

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
    counter, history_box, log_box = st.empty(), st.empty(), st.empty()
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
    for box in (counter, history_box, log_box):
        box.empty()  # le direct laisse la place au bilan
    st.session_state["result"] = {"state": state, "events": list(journal.events), "totals": journal.totals(), "model": llm.name}

res = st.session_state.get("result")
if res:
    state, totals = res["state"], res["totals"]
    ok = state["status"] == "succes"
    history = state["history"]
    start = initial_checks(DATA / "casse.csv")
    last_ok = [h["checks_failed"] for h in history if h["checks_failed"] is not None]
    end = 0 if ok else (last_ok[-1] if last_ok else start)
    (st.success if ok else st.error)(
        f"**Réussi en {state['iteration']} essai(s).** Les {start} règles cassées au départ sont toutes respectées." if ok else
        f"**Échec après {state['iteration']} essais.** Il reste des règles cassées ou du code qui ne s'exécute pas.")

    last_path = state.get("run", {}).get("output_path")
    sc = None
    if last_path:
        sc = score(last_path, DATA / "propre.csv", json.loads((DATA / "defects.json").read_text(encoding="utf-8")))

    a, b, c, d = st.columns(4)
    a.metric("Règles cassées", f"{start} → {end}", help="Nombre de règles de qualité non respectées, au départ puis à la fin (le validateur).")
    b.metric("Erreurs vraiment réparées", f"{sc['recovery']:.1%}" if sc else "—",
             help="Part des erreurs injectées remises à leur vraie valeur (le score, qui connaît le fichier d'origine).")
    c.metric("Lignes perdues", sc["rows_lost"] if sc else "—", help="Trajets du fichier d'origine absents du résultat.")
    d.metric("Coût", "n/a" if totals["cost_usd"] is None else f"{totals['cost_usd']:.4f} $",
             help=f"{totals['calls']} appels, {totals['tokens_in'] + totals['tokens_out']} jetons, {totals['seconds']} s.")

    tab_res, tab_graph, tab_code, tab_log = st.tabs(["Résumé", "Graphiques", "Code retenu", "Journal"])
    with tab_res:
        st.markdown(state["summary_text"])
        st.markdown("**Essai par essai**")
        st.dataframe(pd.DataFrame([{"Essai": h["iteration"],
                                    "Règles cassées": "code non exécutable" if h["error"] else h["checks_failed"],
                                    "Lignes concernées": None if h["error"] else h["rows_affected"]} for h in history]),
                     hide_index=True, width="stretch")
        if state.get("failures"):
            st.markdown("**Ce qui reste cassé**")
            st.dataframe(pd.DataFrame([{"Règle": f["test"], "Colonne": f["column"], "Lignes": f["n_rows"],
                                        "Exemples": ", ".join(f["examples"])} for f in state["failures"]]),
                         hide_index=True, width="stretch")
        if sc:
            with st.expander("Détail du score par type de défaut"):
                st.dataframe(pd.DataFrame([{"Défaut": k, "Injectées": v["total"], "Réparées": v["corrected"],
                                            "Taux": f"{v['corrected'] / v['total']:.0%}"} for k, v in sc["by_type"].items()]),
                             hide_index=True, width="stretch")
        st.download_button("Télécharger le rapport HTML", Path(state["report_path"]).read_bytes(), "rapport.html", "text/html")
    with tab_graph:
        left, right = st.columns(2)
        left.markdown("**Règles cassées à chaque essai**")
        left.image(figure_bytes(counter_fig(history, start)))
        right.markdown("**Prix et durées, avant et après**")
        after = pd.read_csv(last_path) if last_path else None
        right.image(figure_bytes(distribution_fig(pd.read_csv(DATA / "casse.csv"), after)))
    with tab_code:
        st.code(state["code"], language="python", line_numbers=True)
    with tab_log:
        rows = [{"Temps (s)": e["t"], "Étape": e["node"], "Détail": e["message"], "Jetons": e.get("tokens_in", 0) + e.get("tokens_out", 0) or None,
                 "Erreur": e.get("error", "")} for e in res["events"]]
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
