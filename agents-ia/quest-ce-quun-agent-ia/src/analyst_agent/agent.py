"""La boucle de l'agent : observer, décider, agir, recommencer, avec ses garde-fous."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable

from .tools import ToolError, render

# Un « modèle » est n'importe quelle fonction (historique, noms d'outils) -> réponse.
# Réponse = {"type": "final", "content": str} ou {"type": "tool", "tool": str, "arguments": dict}
LLM = Callable[[list[dict[str, Any]], list[str]], dict[str, Any]]


@dataclass
class AgentResult:
    answer: str
    stopped: str  # "final" | "budget" | "llm_error"
    trace: list[dict[str, Any]] = field(default_factory=list)  # le journal de chaque appel


def run_agent(goal: str, call_llm: LLM, tools: dict[str, Callable[..., Any]], max_steps: int = 8) -> AgentResult:
    history: list[dict[str, Any]] = [{"role": "user", "content": goal}]
    trace: list[dict[str, Any]] = []

    for step in range(1, max_steps + 1):  # garde-fou 1 : budget d'étapes
        try:
            reply = call_llm(history, list(tools))
        except Exception as exc:  # une panne du modèle ne doit pas faire planter l'application
            return AgentResult(f"Arrêt : le modèle a échoué ({exc}).", "llm_error", trace)

        if reply["type"] == "final":
            return AgentResult(reply["content"], "final", trace)

        name, args = reply["tool"], reply.get("arguments", {})
        started = time.perf_counter()
        if name not in tools:  # garde-fou 2 : liste blanche, on n'exécute jamais un outil inconnu
            output, ok = f"outil inconnu : {name}", False
        else:
            try:
                output, ok = render(tools[name](**args)), True
            except (ToolError, TypeError) as exc:  # garde-fou 3 : l'erreur retourne au modèle, qui se corrige
                output, ok = f"erreur : {exc}", False

        # garde-fou 4 : le journal. Sans lui, impossible de comprendre ce qui s'est passé.
        trace.append({"step": step, "tool": name, "arguments": args, "ok": ok,
                      "output": output, "ms": round((time.perf_counter() - started) * 1000, 1)})
        history.append({"role": "assistant", "tool": name, "arguments": args})
        history.append({"role": "tool", "tool": name, "content": output})

    return AgentResult("Arrêt : budget d'étapes atteint sans réponse finale.", "budget", trace)
