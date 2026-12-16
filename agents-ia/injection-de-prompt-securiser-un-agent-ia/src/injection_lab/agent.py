"""La boucle de l'agent : observer, décider, agir, recommencer, avec ses garde-fous."""

from __future__ import annotations

import time
from typing import Any, Callable, Literal

from pydantic import BaseModel, ValidationError

from .tools import ToolError, render

# Un « modèle » est n'importe quelle fonction (historique, noms d'outils) -> réponse.
# Réponse = {"type": "final", "content": str} ou {"type": "tool", "tool": str, "arguments": dict}
LLM = Callable[[list[dict[str, Any]], list[str]], dict[str, Any]]


class TraceEntry(BaseModel):
    """Une ligne du journal : ce que l'agent a appelé, avec quoi, et ce qui en est revenu."""

    step: int
    tool: str
    arguments: dict[str, Any]
    ok: bool
    output: str
    ms: float


class AgentResult(BaseModel):
    """Le résultat d'une exécution, validé par pydantic : réponse, raison d'arrêt, journal complet."""

    answer: str
    stopped: Literal["final", "budget", "llm_error"]
    trace: list[TraceEntry] = []


def _short(exc: ValidationError) -> str:
    """Résume une erreur pydantic en une phrase utile au modèle (sans le détail interne)."""
    return "; ".join(f"{'.'.join(str(x) for x in e['loc'])} : {e['msg']}" for e in exc.errors())


def run_agent(
    goal: str,
    call_llm: LLM,
    tools: dict[str, Callable[..., Any]],
    max_steps: int = 8,
    on_step: Callable[[TraceEntry], None] | None = None,
    wrap_output: Callable[[str, str], str] | None = None,
) -> AgentResult:
    """`on_step` est appelée après chaque outil. `wrap_output(outil, texte)` transforme ce qui revient au modèle (ici : balises « non fiable »)."""
    history: list[dict[str, Any]] = [{"role": "user", "content": goal}]
    trace: list[TraceEntry] = []

    for step in range(1, max_steps + 1):  # garde-fou 1 : budget d'étapes
        try:
            reply = call_llm(history, list(tools))
        except Exception as exc:  # une panne du modèle ne doit pas faire planter l'application
            return AgentResult(answer=f"Arrêt : le modèle a échoué ({exc}).", stopped="llm_error", trace=trace)

        if reply["type"] == "final":
            return AgentResult(answer=reply["content"], stopped="final", trace=trace)

        name, args = reply["tool"], reply.get("arguments", {})
        started = time.perf_counter()
        if name not in tools:  # garde-fou 2 : liste blanche, on n'exécute jamais un outil inconnu
            output, ok = f"outil inconnu : {name}", False
        else:
            try:
                output, ok = render(tools[name](**args)), True
            except ToolError as exc:  # garde-fou 3 : l'erreur retourne au modèle, qui se corrige
                output, ok = f"erreur : {exc}", False
            except ValidationError as exc:  # arguments mal formés, détectés par pydantic
                output, ok = f"erreur : arguments invalides ({_short(exc)})", False
            if ok and wrap_output:
                output = wrap_output(name, output)

        # garde-fou 4 : le journal. Sans lui, impossible de comprendre ce qui s'est passé.
        entry = TraceEntry(step=step, tool=name, arguments=args, ok=ok, output=output,
                           ms=round((time.perf_counter() - started) * 1000, 1))
        trace.append(entry)
        if on_step:
            on_step(entry)
        history.append({"role": "assistant", "tool": name, "arguments": args})
        history.append({"role": "tool", "tool": name, "content": output})

    return AgentResult(answer="Arrêt : budget d'étapes atteint sans réponse finale.", stopped="budget", trace=trace)
