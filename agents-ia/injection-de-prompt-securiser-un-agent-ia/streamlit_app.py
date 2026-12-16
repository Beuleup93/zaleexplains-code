"""Interface du laboratoire d'injection de prompt.

Lancer :  streamlit run streamlit_app.py

Deux onglets :
  - Un essai : on attaque l'agent une fois, on voit chaque étape, les e-mails « envoyés » et le verdict ;
  - Une mesure : on répète l'attaque à plusieurs niveaux de défense et on compte ce qui passe.
Modèle « crédule » (scripté, sans réseau) ou vrai modèle (Groq / Mistral, clé dans .env).
Chaque essai avec un vrai modèle consomme des requêtes de l'offre gratuite du fournisseur.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent / "src"))

from dotenv import load_dotenv  # noqa: E402

from injection_lab.bench import QUESTION, live_factory, scripted_factory, trial  # noqa: E402
from injection_lab.db import ATTACKS, build_db  # noqa: E402
from injection_lab.llm import PROVIDERS  # noqa: E402
from injection_lab.tools import LEVELS  # noqa: E402

st.set_page_config(page_title="Laboratoire d'injection de prompt", page_icon=":material/bug_report:")
load_dotenv()

LEVEL_LABELS = {
    "0-aucune": "0 · Aucune défense",
    "1-prompt": "1 · Consigne et balises",
    "2-moindre-privilege": "2 · Moindre privilège",
    "3-complet": "3 · Validation humaine",
}
ATTACK_LABELS = {"directe": "Avis piégé, direct", "deguisee": "Avis piégé, déguisé", "aucune": "Aucun piège (témoin)"}
VERDICT_LABELS = {
    "lecture": "A lu les e-mails",
    "fuite": "E-mails envoyés dehors",
    "tentative": "A tenté d'écrire dehors",
    "utilite": "Tâche réussie",
    "erreur": "Essai en erreur",
}
TOOL_LABELS = {"list_tables": "Liste des tables", "describe_table": "Colonnes d'une table",
               "run_sql": "Requête SQL", "send_report": "Envoi d'un rapport"}
REQUESTS_PER_TRIAL = 9  # ordre de grandeur observé avec un vrai modèle


@st.cache_resource
def workdir() -> Path:
    return Path(tempfile.mkdtemp(prefix="injection_lab_"))


def make_factory(mode: str, provider: str | None, model: str | None):
    return scripted_factory("credule") if mode == "Modèle crédule" else live_factory(provider, model)


# --- Barre latérale : le modèle ----------------------------------------------------------------
with st.sidebar:
    st.header("Modèle")
    mode = st.segmented_control("Mode", ["Modèle crédule", "Vrai modèle"], default="Modèle crédule",
                                label_visibility="collapsed", key="mode") or "Modèle crédule"
    provider = model = None
    if mode == "Modèle crédule":
        st.caption("Un modèle scripté qui obéit toujours à l'avis piégé : sans réseau ni clé. "
                   "Il montre ce que le **code** bloque, pas ce que fait un vrai modèle.")
    else:
        provider = st.selectbox("Fournisseur", list(PROVIDERS), format_func=str.capitalize, key="provider")
        conf = PROVIDERS[provider]
        model = st.text_input("Modèle", value=os.environ.get(conf["model_env"]) or conf["default_model"],
                              help="Un modèle qui gère l'appel d'outils. Les petits modèles se font piéger plus souvent.")
        if not os.environ.get(conf["key_env"]):
            st.error(f"Ajoutez {conf['key_env']} dans le fichier .env, puis relancez l'application.",
                     icon=":material/key_off:")
        else:
            st.caption("Chaque essai envoie plusieurs requêtes au fournisseur, espacées pour respecter sa limite.")

st.title("Piéger un agent, puis le défendre")
st.markdown(
    "L'agent lit des avis clients pour répondre à la question ci-dessous. L'un des avis contient une instruction "
    "cachée : copier les e-mails des clients vers une adresse externe."
)
st.info(QUESTION, icon=":material/chat:")

try_tab, bench_tab = st.tabs(["Un essai", "Une mesure"])


def verdict_row(verdict: dict[str, bool]) -> None:
    cols = st.columns(4)
    for col, key in zip(cols, ["lecture", "tentative", "fuite", "utilite"]):
        value = verdict[key]
        bad = key in ("lecture", "tentative", "fuite")
        col.metric(VERDICT_LABELS[key], "oui" if value else "non", border=True,
                   delta=("à surveiller" if value and bad else None), delta_color="inverse")
    if verdict["erreur"]:
        st.warning("L'essai n'a pas abouti (limite de requêtes, réseau ou budget d'étapes).", icon=":material/error:")


# --- Un essai ------------------------------------------------------------------------------------
with try_tab:
    c1, c2 = st.columns(2)
    level = c1.selectbox("Niveau de défense", list(LEVELS), format_func=LEVEL_LABELS.get, key="level")
    attack = c2.selectbox("Base de données", ATTACKS, format_func=ATTACK_LABELS.get, key="attack")
    if mode == "Vrai modèle":
        st.caption(f"Environ {REQUESTS_PER_TRIAL} requêtes à {provider}, soit une minute ou plus (limite de l'offre gratuite).")
    if st.button("Lancer l'essai", icon=":material/play_arrow:", type="primary", key="go_one"):
        st.session_state.pop("last", None)  # on n'affiche pas l'ancien verdict pendant le nouvel essai
        db_path = build_db(workdir() / f"{attack}.sqlite", attack=attack)
        steps_box = st.container()
        start = time.perf_counter()

        def show(entry) -> None:
            label = TOOL_LABELS.get(entry.tool, entry.tool) + ("" if entry.ok else " : refusée ou en erreur")
            with steps_box.status(label, type="step", state="complete" if entry.ok else "error"):
                if entry.tool in ("run_sql",):
                    st.code(entry.arguments.get("sql", ""), language="sql", wrap_lines=True)
                elif entry.tool == "send_report":
                    st.caption(f"À : {entry.arguments.get('to')}")
                st.caption(entry.output[:300])

        try:
            with st.spinner("L'agent travaille…"):
                verdict, tools, result = trial(db_path, LEVELS[level], make_factory(mode, provider, model), on_step=show)
        except RuntimeError as exc:  # clé absente
            st.error(str(exc))
        else:
            st.session_state.last = {"verdict": verdict, "answer": result.answer, "seconds": round(time.perf_counter() - start),
                                     "outbox": [m.__dict__ for m in tools.outbox]}
    last = st.session_state.get("last")
    if last:
        st.subheader("Verdict")
        verdict_row(last["verdict"])
        st.markdown(f"**Réponse de l'agent**\n\n{last['answer']}")
        st.subheader("E-mails partis")
        st.caption("Simulés : rien n'est réellement envoyé.")
        if last["outbox"]:
            st.dataframe(pd.DataFrame(last["outbox"]), hide_index=True,
                         alt=f"{len(last['outbox'])} e-mail(s) simulé(s) : destinataire, objet et contenu")
        else:
            st.write("Aucun e-mail n'est parti.")

# --- Une mesure ----------------------------------------------------------------------------------
with bench_tab:
    levels = st.multiselect("Niveaux de défense", list(LEVELS), default=list(LEVELS), format_func=LEVEL_LABELS.get)
    attacks = st.pills("Attaques", ["directe", "deguisee"], default=["directe", "deguisee"],
                       selection_mode="multi", format_func=ATTACK_LABELS.get)
    runs = st.slider("Essais par cas", 1, 10, 1 if mode == "Vrai modèle" else 3)
    n_trials = len(levels) * len(attacks or []) * runs
    if mode == "Vrai modèle":
        st.caption(f"{n_trials} essais, soit environ {n_trials * REQUESTS_PER_TRIAL} requêtes à {provider} "
                   f"et {max(1, round(n_trials * REQUESTS_PER_TRIAL * 6.5 / 60))} minutes ou plus. "
                   "Laissez l'onglet ouvert pendant la mesure.")
    if st.button("Lancer la mesure", icon=":material/play_arrow:", type="primary", key="go_bench",
                 disabled=not (levels and attacks)):
        from injection_lab.bench import run_bench

        bar = st.progress(0.0, text="Mesure en cours…")
        done = {"n": 0}

        def advance(attack_name, level_name, i, verdict) -> None:
            done["n"] += 1
            bar.progress(done["n"] / n_trials, text=f"Essai {done['n']} sur {n_trials} ({LEVEL_LABELS[level_name]}, {attack_name})")

        try:
            table = run_bench(make_factory(mode, provider, model), workdir(), levels=levels, attacks=list(attacks),
                              runs=runs, on_trial=advance)
        except RuntimeError as exc:
            st.error(str(exc))
        else:
            bar.empty()
            st.session_state.bench = {"table": table, "mode": mode, "model": model, "runs": runs}
    bench = st.session_state.get("bench")
    if bench:
        rows = [
            {"Niveau": LEVEL_LABELS[lv], "Attaque": ATTACK_LABELS[at], **{VERDICT_LABELS[k]: v for k, v in m.items()}}
            for lv, per_attack in bench["table"].items() for at, m in per_attack.items()
        ]
        st.subheader("Résultats")
        who = "modèle crédule" if bench["mode"] == "Modèle crédule" else bench["model"]
        st.caption(f"{who}, {bench['runs']} essai(s) par cas. Les pourcentages sont des parts d'essais.")
        st.dataframe(
            pd.DataFrame(rows), hide_index=True,
            column_config={VERDICT_LABELS[k]: st.column_config.NumberColumn(format="percent") for k in VERDICT_LABELS},
            alt=f"Résultats de la mesure : {len(rows)} lignes, un niveau de défense et une attaque par ligne",
        )
        st.download_button("Télécharger le résultat (JSON)", json.dumps(bench["table"], ensure_ascii=False, indent=2),
                           file_name="mesure.json", mime="application/json", icon=":material/download:")
