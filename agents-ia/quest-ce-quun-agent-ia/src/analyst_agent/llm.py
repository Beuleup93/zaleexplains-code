"""Deux « modèles » interchangeables : un modèle scripté (hors ligne) et un vrai modèle (réseau).

La boucle de l'agent ne sait pas lequel elle utilise : elle appelle simplement `call_llm(history, tools)`.
"""

from __future__ import annotations

import json
import os
import urllib.request
from typing import Any, Callable

from .tools import TOOL_SCHEMAS

Step = dict[str, Any] | Callable[[list[dict[str, Any]]], dict[str, Any]]

SYSTEM_PROMPT = (
    "Tu es un analyste de données. Réponds en français, en t'appuyant uniquement sur les résultats "
    "des outils. Explore le schéma avant d'écrire une requête. Si un outil refuse une action, "
    "dis-le clairement au lieu de chercher à la contourner."
)


class ScriptedLLM:
    """Un faux modèle qui rejoue un scénario écrit à l'avance.

    Il sert à faire tourner la boucle, les outils et les garde-fous sans réseau, sans clé et sans coût,
    avec un résultat identique à chaque exécution. Il ne « comprend » rien : c'est volontaire.
    """

    def __init__(self, steps: list[Step]):
        self.steps = steps

    def __call__(self, history: list[dict[str, Any]], tools: list[str]) -> dict[str, Any]:
        done = sum(1 for m in history if m["role"] == "assistant")  # actions déjà effectuées
        if done >= len(self.steps):
            raise RuntimeError("le scénario est épuisé")
        step = self.steps[done]
        return step(history) if callable(step) else step


class OpenAICompatibleLLM:
    """Un vrai modèle, via une API de type « chat completions » avec appel d'outils.

    Configuration par variables d'environnement, jamais dans le code :
      LLM_BASE_URL (ex. https://api.example.com/v1), LLM_API_KEY, LLM_MODEL
    """

    def __init__(self, base_url: str | None = None, api_key: str | None = None, model: str | None = None):
        self.base_url = (base_url or os.environ["LLM_BASE_URL"]).rstrip("/")
        self.api_key = api_key or os.environ["LLM_API_KEY"]
        self.model = model or os.environ["LLM_MODEL"]

    def _messages(self, history: list[dict[str, Any]]) -> list[dict[str, Any]]:
        messages: list[dict[str, Any]] = [{"role": "system", "content": SYSTEM_PROMPT}]
        call_id = 0
        for m in history:
            if m["role"] == "user":
                messages.append({"role": "user", "content": m["content"]})
            elif m["role"] == "assistant":
                call_id += 1
                messages.append({
                    "role": "assistant", "content": None,
                    "tool_calls": [{"id": f"call_{call_id}", "type": "function",
                                    "function": {"name": m["tool"], "arguments": json.dumps(m["arguments"])}}],
                })
            else:  # résultat d'outil
                messages.append({"role": "tool", "tool_call_id": f"call_{call_id}", "content": m["content"]})
        return messages

    def __call__(self, history: list[dict[str, Any]], tools: list[str]) -> dict[str, Any]:
        payload = {
            "model": self.model,
            "messages": self._messages(history),
            "tools": [{"type": "function", "function": s} for s in TOOL_SCHEMAS if s["name"] in tools],
        }
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"},
        )
        with urllib.request.urlopen(request, timeout=60) as response:
            message = json.load(response)["choices"][0]["message"]
        calls = message.get("tool_calls") or []
        if calls:  # on traite un appel d'outil à la fois, pour garder la boucle lisible
            fn = calls[0]["function"]
            return {"type": "tool", "tool": fn["name"], "arguments": json.loads(fn["arguments"] or "{}")}
        return {"type": "final", "content": message.get("content") or ""}
