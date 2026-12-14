"""Interface de chat pour l'agent analyste de données.

Lancer :  streamlit run streamlit_app.py

Deux modes (menu de gauche) :
  - Démonstration : le modèle scripté répond aux questions proposées, sans clé ni réseau ;
  - Vrai modèle   : Hugging Face, Groq ou Mistral (clé dans le fichier .env), questions libres en français.
Dans les deux cas, ce sont les mêmes outils, les mêmes garde-fous et la même boucle.
"""

from __future__ import annotations

import json
import os
import sys
import time
import uuid
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent / "src"))

from dotenv import load_dotenv  # noqa: E402

from analyst_agent import build_demo_db, run_agent  # noqa: E402
from analyst_agent.agent import TraceEntry  # noqa: E402
from analyst_agent.llm import PROVIDERS, OpenAICompatibleLLM, available_models  # noqa: E402
from analyst_agent.scenarios import SCENARIOS  # noqa: E402
from analyst_agent.tools import DataTools  # noqa: E402

st.set_page_config(page_title="Agent analyste de données", page_icon=":material/query_stats:")
load_dotenv()

DB_PATH = Path(__file__).parent / "data" / "demo.sqlite"
LABELS = {"list_tables": "Liste des tables", "describe_table": "Colonnes d'une table", "run_sql": "Requête SQL"}


@st.cache_resource
def get_tools() -> DataTools:
    if not DB_PATH.exists():
        build_demo_db(DB_PATH)
    return DataTools(DB_PATH)


# ----------------------------------------------------------------------------
# Affichage d'une étape, d'un tableau, d'un graphique
# ----------------------------------------------------------------------------
def step_summary(t: TraceEntry | dict[str, Any]) -> dict[str, Any]:
    """Une étape du journal, mise en forme pour l'affichage (et pour l'historique de la conversation)."""
    d = t.model_dump() if isinstance(t, TraceEntry) else t
    args = d["arguments"]
    label = LABELS.get(d["tool"], d["tool"])
    if d["tool"] == "describe_table" and "table" in args:
        label = f"Colonnes de « {args['table']} »"
    if not d["ok"]:
        label += " : refusée ou en erreur"
    return {"label": label, "ok": d["ok"], "tool": d["tool"], "sql": args.get("sql"), "output": d["output"]}


def draw_step(s: dict[str, Any]) -> None:
    with st.status(s["label"], type="step", state="complete" if s["ok"] else "error"):
        if s["sql"]:
            st.code(s["sql"], language="sql", wrap_lines=True)
        st.caption(("Résultat : " if s["ok"] else "") + s["output"][:240])


def table_of(trace: list[dict[str, Any]]) -> pd.DataFrame | None:
    """Le résultat du dernier SELECT réussi, s'il y en a un à plusieurs lignes ou colonnes."""
    for s in reversed(trace):
        if s["tool"] == "run_sql" and s["ok"]:
            try:
                data = json.loads(s["output"])
            except json.JSONDecodeError:  # sortie tronquée : on n'affiche pas de tableau
                return None
            df = pd.DataFrame(data["rows"], columns=data["columns"])
            return df if len(df) > 1 else None
    return None


def draw_table(df: pd.DataFrame, msg_id: str) -> None:
    first, second = df.columns[0], df.columns[-1]
    if len(df.columns) == 2 and pd.api.types.is_numeric_dtype(df[second]) and 2 <= len(df) <= 12:
        option = {
            "dataset": {"source": df},
            "tooltip": {"trigger": "axis"},
            "grid": {"left": 8, "right": 16, "top": 24, "bottom": 8, "containLabel": True},
            "xAxis": {"type": "category", "axisLabel": {"interval": 0}},
            "yAxis": {"type": "value", "axisLabel": {"formatter": "{value}"}},
            "series": [{"type": "bar", "encode": {"x": first, "y": second}, "label": {"show": True, "position": "top"}}],
        }
        top = df.sort_values(second, ascending=False).iloc[0]
        st.echarts_chart(option, height=280, key=f"chart_{msg_id}",
                         alt=f"Barres de {second} par {first} : « {top[first]} » est en tête avec {top[second]:,.0f}".replace(",", " "))
    st.dataframe(df, hide_index=True, alt=f"Résultat de la requête : {len(df)} lignes, colonnes {', '.join(df.columns)}")


def draw_assistant(msg: dict[str, Any], *, stream: bool = False) -> None:
    if msg.get("steps"):
        label = f"{len(msg['steps'])} étape{'s' if len(msg['steps']) > 1 else ''} en {msg['seconds']} s"
        with st.status(label, type="compact", state="complete"):
            for s in msg["steps"]:
                draw_step(s)
    if stream:
        st.write_stream((w + " " for w in msg["content"].split(" ")), cursor=":primary[▍]")
        time.sleep(0.05)
    else:
        st.markdown(msg["content"])
    if msg.get("table") is not None:
        draw_table(pd.DataFrame(msg["table"]["rows"], columns=msg["table"]["columns"]), msg["id"])


# ----------------------------------------------------------------------------
# Barre latérale : choix du modèle et aperçu de la base
# ----------------------------------------------------------------------------
if "messages" not in st.session_state:
    st.session_state.messages = []


def new_conversation() -> None:
    st.session_state.messages = []
    st.session_state.conv_id = uuid.uuid4().hex  # nouvelle clé : la suggestion précédente n'est plus sélectionnée


with st.sidebar:
    st.header("Modèle")
    mode = st.segmented_control("Mode", ["Démonstration", "Vrai modèle"], default="Démonstration",
                                label_visibility="collapsed", key="mode") or "Démonstration"
    provider = None
    if mode == "Démonstration":
        st.caption("Un modèle scripté rejoue un scénario : aucune clé, aucun réseau. Choisissez une question proposée.")
    else:
        provider = st.selectbox("Fournisseur", list(PROVIDERS), key="provider")
        conf = PROVIDERS[provider]
        st.caption(f"Modèle : `{os.environ.get(conf['model_env']) or conf['default_model']}`")
        if os.environ.get(conf["key_env"]):
            st.success(f"Clé {conf['key_env']} détectée", icon=":material/key:")
        else:
            st.warning(f"Clé {conf['key_env']} absente du fichier .env", icon=":material/key_off:")

    if mode == "Vrai modèle":
        if st.button("Modèles de mon compte", icon=":material/list:", width="stretch",
                     help="Interroge le fournisseur choisi (une requête, lecture seule)"):
            try:
                st.session_state.models = (provider, available_models(provider))
            except (RuntimeError, ValueError) as exc:
                st.session_state.models = (provider, [f"Erreur : {exc}"])
        shown = st.session_state.get("models")
        if shown and shown[0] == provider:
            st.code("\n".join(shown[1]), language=None)
            st.caption("Copiez un identifiant dans le fichier .env (GROQ_MODEL, MISTRAL_MODEL ou HUGGINGFACE_MODEL).")

    st.button("Nouvelle conversation", icon=":material/edit_square:", width="stretch", on_click=new_conversation)

    with st.expander("La base de données"):
        tools_preview = get_tools()
        for table in tools_preview.list_tables():
            cols = ", ".join(c["column"] for c in tools_preview.describe_table(table))
            st.markdown(f"**{table}**  \n{cols}")
        st.caption("Accès en lecture seule : l'agent ne peut rien modifier.")

# ----------------------------------------------------------------------------
# Conversation
# ----------------------------------------------------------------------------
st.title("Agent analyste de données")
st.caption("Posez une question en français sur les ventes d'une boutique en ligne. L'agent explore la base, "
           "écrit ses requêtes SQL et montre chaque étape.")

prompt = st.chat_input("Posez une question sur les ventes de la boutique")

if not st.session_state.messages:
    suggestions = st.empty()
    picked = suggestions.pills("Essayez :", list(SCENARIOS), label_visibility="collapsed",
                               key=f"suggestion_{st.session_state.get('conv_id', 'start')}")
    if picked:
        prompt = picked
    if prompt:
        suggestions.empty()

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        if msg["role"] == "assistant":
            draw_assistant(msg)
        else:
            st.markdown(msg["content"])

if prompt:
    st.session_state.messages.append({"id": uuid.uuid4().hex, "role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        reply: dict[str, Any] = {"id": uuid.uuid4().hex, "role": "assistant", "content": "", "steps": [], "seconds": 0}
        model = None
        if mode == "Démonstration":
            if prompt in SCENARIOS:
                model = SCENARIOS[prompt]()
            else:
                reply["content"] = ("En mode démonstration, je ne connais que les questions proposées au démarrage. "
                                    "Pour poser une question libre, choisissez **Vrai modèle** dans le menu de gauche.")
        else:
            try:
                model = OpenAICompatibleLLM(provider=provider)
            except (RuntimeError, ValueError) as exc:
                reply["content"] = f"Le vrai modèle n'est pas configuré : {exc}. Voir `.env.example`."

        if model is None:
            st.markdown(reply["content"])
        else:
            started = time.perf_counter()
            with st.status(":shimmer[Réflexion]", type="compact") as status:
                def show(entry: TraceEntry) -> None:
                    summary = step_summary(entry)
                    reply["steps"].append(summary)
                    draw_step(summary)

                result = run_agent(prompt, model, get_tools().registry(), max_steps=8, on_step=show)
                reply["seconds"] = round(time.perf_counter() - started, 1)
                n = len(reply["steps"])
                status.update(label=f"{n} étape{'s' if n > 1 else ''} en {reply['seconds']} s", state="complete")

            reply["content"] = result.answer
            df = table_of(reply["steps"])
            if df is not None:
                reply["table"] = {"columns": list(df.columns), "rows": df.values.tolist()}
            st.write_stream((w + " " for w in result.answer.split(" ")), cursor=":primary[▍]")
            if df is not None:
                draw_table(df, reply["id"])

    st.session_state.messages.append(reply)
