"""Deux « modèles » interchangeables : un modèle scripté (hors ligne) et un vrai modèle (réseau).

La boucle de l'agent ne sait pas lequel elle utilise : elle appelle simplement `call_llm(history, tools)`.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from typing import Any, Callable

from dotenv import load_dotenv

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


# Les trois fournisseurs utilisés ici ont une offre gratuite et exposent une API compatible « chat completions » avec appel d'outils.
# Pour chacun : l'adresse de l'API, la variable de la clé, la variable du modèle et le modèle par défaut.
PROVIDERS = {
    "huggingface": {"base_url": "https://router.huggingface.co/v1", "key_env": "HUGGINGFACEHUB_API_TOKEN",
                    "model_env": "HUGGINGFACE_MODEL", "default_model": "deepseek-ai/DeepSeek-R1"},
    "groq": {"base_url": "https://api.groq.com/openai/v1", "key_env": "GROQ_API_KEY",
             "model_env": "GROQ_MODEL", "default_model": "openai/gpt-oss-120b"},
    "mistral": {"base_url": "https://api.mistral.ai/v1", "key_env": "MISTRAL_API_KEY",
                "model_env": "MISTRAL_MODEL", "default_model": "mistral-large-latest"},
}

# Certains modèles « raisonneurs » (DeepSeek-R1…) écrivent leur réflexion entre <think> et </think> : on la retire.
THINK = re.compile(r"<think>.*?</think>", re.DOTALL)


def available_models(provider: str | None = None, api_key: str | None = None) -> list[str]:
    """Les identifiants de modèles que VOTRE compte peut utiliser chez ce fournisseur (requête GET, lecture seule).

    Les offres changent vite et certains modèles sont réservés à des comptes payants : cette liste évite de deviner.
    """
    load_dotenv()
    provider = provider or os.environ.get("LLM_PROVIDER", "huggingface")
    if provider not in PROVIDERS:
        raise ValueError(f"fournisseur inconnu : {provider!r} (choix : {', '.join(PROVIDERS)})")
    conf = PROVIDERS[provider]
    key = api_key or os.environ.get(conf["key_env"], "")
    if not key:
        raise RuntimeError(f"clé absente : renseignez {conf['key_env']} dans le fichier .env")
    request = urllib.request.Request(
        f"{conf['base_url']}/models",
        headers={"Authorization": f"Bearer {key}", "User-Agent": "analyst-agent/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            data = json.load(response)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"{provider} a répondu HTTP {exc.code} à la demande de liste des modèles") from exc
    return sorted(m["id"] for m in data.get("data", []))


class OpenAICompatibleLLM:
    """Un vrai modèle (Hugging Face, Groq ou Mistral), via une API « chat completions » avec appel d'outils.

    Configuration dans un fichier `.env` (jamais versionné, voir `.env.example`) :
      LLM_PROVIDER = huggingface | groq | mistral
      HUGGINGFACEHUB_API_TOKEN, GROQ_API_KEY ou MISTRAL_API_KEY = votre clé
      HUGGINGFACE_MODEL, GROQ_MODEL ou MISTRAL_MODEL = identifiant du modèle (facultatif : un défaut existe)
    Le modèle doit gérer l'appel d'outils (function calling).
    """

    def __init__(self, provider: str | None = None, model: str | None = None, api_key: str | None = None):
        load_dotenv()  # lit .env s'il existe ; les variables déjà définies dans l'environnement restent prioritaires
        provider = provider or os.environ.get("LLM_PROVIDER", "huggingface")
        if provider not in PROVIDERS:
            raise ValueError(f"fournisseur inconnu : {provider!r} (choix : {', '.join(PROVIDERS)})")
        conf = PROVIDERS[provider]
        self.provider = provider
        self.base_url = conf["base_url"]
        self.api_key = api_key or os.environ.get(conf["key_env"], "")
        self.model = model or os.environ.get(conf["model_env"]) or conf["default_model"]
        if not self.api_key:
            raise RuntimeError(f"clé absente : renseignez {conf['key_env']} dans le fichier .env")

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
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
                # Sans cet en-tête, urllib se présente comme « Python-urllib » et certains fournisseurs
                # protégés par Cloudflare (dont Groq, erreur 1010) refusent la requête.
                "User-Agent": "analyst-agent/1.0",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                message = json.load(response)["choices"][0]["message"]
        except urllib.error.HTTPError as exc:
            # Le corps de la réponse dit POURQUOI (modèle inconnu, outils non gérés, quota…) : on le remonte.
            detail = exc.read().decode("utf-8", "replace") if exc.fp else ""
            if detail.lstrip().lower().startswith(("<html", "<!doctype", "<head")):
                detail = ("la réponse est une page web (HTML) et non celle de l'API : un proxy ou un pare-feu "
                          "d'entreprise bloque sans doute ce fournisseur depuis ce réseau")
            if exc.code == 404 and "model" in detail.lower():
                detail += "  -> Modèle introuvable ou non accessible à votre compte : listez ceux disponibles avec `python run.py --models`."
            detail = detail[:400]
            raise RuntimeError(f"{self.provider} a répondu HTTP {exc.code} pour le modèle « {self.model} » : {detail}") from exc
        calls = message.get("tool_calls") or []
        if calls:  # on traite un appel d'outil à la fois, pour garder la boucle lisible
            fn = calls[0]["function"]
            return {"type": "tool", "tool": fn["name"], "arguments": json.loads(fn["arguments"] or "{}")}
        return {"type": "final", "content": THINK.sub("", message.get("content") or "").strip()}
