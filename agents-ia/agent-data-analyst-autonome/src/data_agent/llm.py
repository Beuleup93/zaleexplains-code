"""Clients de modèle : Groq et OpenAI (même protocole « chat completions »), plus un modèle scripté pour les tests.

Aucune clé n'est écrite dans le code : elles viennent de l'environnement ou du fichier `.env` (ignoré par git).
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Protocol

PROVIDERS = {
    "groq": {"url": "https://api.groq.com/openai/v1/chat/completions", "key": "GROQ_API_KEY",
             "model_env": "GROQ_MODEL", "default_model": "openai/gpt-oss-120b", "min_interval": 6.5},
    "openai": {"url": "https://api.openai.com/v1/chat/completions", "key": "OPENAI_API_KEY",
               "model_env": "OPENAI_MODEL", "default_model": "gpt-6-luna", "min_interval": 0.0},
}

# Dollars par million de jetons (entrée, sortie). À vérifier sur la page de tarifs du fournisseur : c'est une
# estimation, modifiable avec les variables PRICE_IN_PER_M et PRICE_OUT_PER_M. Groq (offre gratuite) : 0.
PRICES = {"gpt-6-luna": (0.10, 0.50), "gpt-4o-mini": (0.15, 0.60), "gpt-4.1-mini": (0.40, 1.60), "gpt-4.1": (2.00, 8.00), "gpt-4o": (2.50, 10.00)}


@dataclass
class Reply:
    text: str
    tokens_in: int = 0
    tokens_out: int = 0
    seconds: float = 0.0


class LLM(Protocol):
    name: str

    def complete(self, role: str, system: str, user: str) -> Reply: ...

    def cost(self, tokens_in: int, tokens_out: int) -> float | None: ...


def load_env() -> None:
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:  # pragma: no cover
        pass


class ChatLLM:
    """Client « compatible OpenAI » : Groq et OpenAI parlent le même protocole."""

    def __init__(self, provider: str, model: str | None = None, timeout: int = 120):
        if provider not in PROVIDERS:
            raise ValueError(f"fournisseur inconnu : {provider} (choix : {', '.join(PROVIDERS)})")
        load_env()
        cfg = PROVIDERS[provider]
        self.provider, self.cfg, self.timeout = provider, cfg, timeout
        self.api_key = os.environ.get(cfg["key"], "")
        if not self.api_key:
            raise RuntimeError(f"variable {cfg['key']} absente : ajoutez-la au fichier .env (voir .env.example)")
        self.model = model or os.environ.get(cfg["model_env"], cfg["default_model"])
        self.name = f"{provider}:{self.model}"
        self._last = 0.0

    def complete(self, role: str, system: str, user: str) -> Reply:
        body = json.dumps({"model": self.model, "messages": [{"role": "system", "content": system},
                                                              {"role": "user", "content": user}]}).encode()
        for attempt in range(5):
            wait = self.cfg["min_interval"] - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)  # l'offre gratuite de Groq limite le nombre de requêtes par minute
            self._last = time.monotonic()
            request = urllib.request.Request(self.cfg["url"], data=body, headers={
                "Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json", "User-Agent": "data-agent/1.0"})
            started = time.perf_counter()
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    data = json.loads(response.read())
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode("utf-8", "replace")[:300]
                if exc.code in (429, 500, 502, 503) and attempt < 4:
                    time.sleep(8 * (attempt + 1))
                    continue
                raise RuntimeError(f"{self.provider} a répondu HTTP {exc.code} : {detail}") from None
            usage = data.get("usage", {})
            text = data["choices"][0]["message"].get("content") or ""
            return Reply(text, usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0),
                         round(time.perf_counter() - started, 2))
        raise RuntimeError("trop de tentatives")

    def cost(self, tokens_in: int, tokens_out: int) -> float | None:
        if self.provider == "groq":
            return 0.0
        price = PRICES.get(self.model)
        if os.environ.get("PRICE_IN_PER_M") and os.environ.get("PRICE_OUT_PER_M"):
            price = (float(os.environ["PRICE_IN_PER_M"]), float(os.environ["PRICE_OUT_PER_M"]))
        if not price:
            return None
        return round((tokens_in * price[0] + tokens_out * price[1]) / 1_000_000, 6)


class ScriptedLLM:
    """Modèle factice et déterministe : il rejoue des réponses écrites à l'avance, par rôle.

    Il sert à tester le circuit (boucle, arrêt, rapport) sans réseau, sans coût et sans hasard.
    """

    def __init__(self, coder_codes: list[str], name: str = "scripté"):
        self.name = name
        self._codes = list(coder_codes)
        self.calls: list[str] = []
        self.prompts: list[tuple[str, str]] = []

    def complete(self, role: str, system: str, user: str) -> Reply:
        self.calls.append(role)
        self.prompts.append((role, user))
        if role == "coder":
            code = self._codes.pop(0) if len(self._codes) > 1 else self._codes[0]
            return Reply(f"```python\n{code}\n```", 0, 0, 0.0)
        if role == "profiler":
            return Reply(json.dumps({"resume": "Diagnostic scripté.", "problemes": []}, ensure_ascii=False))
        if role == "planner":
            return Reply("1. Corriger les formats.\n2. Normaliser les catégories.\n3. Traiter les valeurs aberrantes et manquantes.")
        return Reply("Résumé scripté.")

    def cost(self, tokens_in: int, tokens_out: int) -> float | None:
        return 0.0


def extract_code(text: str) -> str:
    """Récupère le bloc de code Python d'une réponse (ou, à défaut, tout le texte)."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return (max(blocks, key=len) if blocks else text).strip()


def extract_json(text: str) -> dict:
    match = re.search(r"\{.*\}", text, flags=re.S)
    if not match:
        return {"resume": text.strip()[:600], "problemes": []}
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return {"resume": text.strip()[:600], "problemes": []}
