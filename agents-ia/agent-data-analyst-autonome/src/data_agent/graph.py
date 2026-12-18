"""Le graphe LangGraph : profiler → planner → coder → sandbox → validateur → (coder | reporter)."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from langgraph.graph import END, START, StateGraph

from .journal import Journal
from .llm import LLM
from .nodes import State, build_nodes


def route_after_validation(state: State) -> str:
    """Le point de décision de la boucle : tout est vert ou budget épuisé → rapport ; sinon on réessaie."""
    if state["status"] == "succes" or state["iteration"] >= state["max_iterations"]:
        return "reporter"
    return "coder"


def build_graph(llm: LLM, journal: Journal, timeout: int = 30):
    nodes = build_nodes(llm, journal, timeout)
    g = StateGraph(State)
    for name, fn in nodes.items():
        g.add_node(name, fn)
    g.add_edge(START, "profiler")
    g.add_edge("profiler", "planner")
    g.add_edge("planner", "coder")
    g.add_edge("coder", "sandbox")
    g.add_edge("sandbox", "validateur")
    g.add_conditional_edges("validateur", route_after_validation, {"coder": "coder", "reporter": "reporter"})
    g.add_edge("reporter", END)
    return g.compile()


def initial_state(input_csv: str | Path, workdir: str | Path | None = None, max_iterations: int = 5) -> State:
    workdir = Path(workdir) if workdir else Path(tempfile.mkdtemp(prefix="data_agent_"))
    workdir.mkdir(parents=True, exist_ok=True)
    return {"input_csv": str(input_csv), "workdir": str(workdir), "max_iterations": max_iterations}


def run_agent(llm: LLM, input_csv: str | Path, workdir: str | Path | None = None, max_iterations: int = 5,
              timeout: int = 30, on_update=None) -> tuple[State, Journal]:
    """Lance l'agent de bout en bout. `on_update(node, update, journal)` permet d'afficher la progression en direct."""
    journal = Journal()
    app = build_graph(llm, journal, timeout)
    state: dict = dict(initial_state(input_csv, workdir, max_iterations))
    for chunk in app.stream(state, stream_mode="updates"):
        for node, update in chunk.items():
            state.update(update)
            if on_update:
                on_update(node, update, journal)
    if state.get("workdir"):
        journal.save(state["workdir"])
    return state, journal
