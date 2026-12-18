"""Journal d'exécution : une ligne par étape, avec durée, jetons et coût estimé."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any


class Journal:
    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []
        self._t0 = time.perf_counter()

    def add(self, node: str, message: str, **extra: Any) -> dict[str, Any]:
        event = {"t": round(time.perf_counter() - self._t0, 2), "node": node, "message": message, **extra}
        self.events.append(event)
        return event

    def totals(self) -> dict[str, Any]:
        tin = sum(e.get("tokens_in", 0) for e in self.events)
        tout = sum(e.get("tokens_out", 0) for e in self.events)
        costs = [e["cost_usd"] for e in self.events if e.get("cost_usd") is not None]
        return {"tokens_in": tin, "tokens_out": tout, "calls": sum(1 for e in self.events if "tokens_in" in e),
                "cost_usd": round(sum(costs), 6) if costs else None,
                "seconds": round(time.perf_counter() - self._t0, 1)}

    def save(self, folder: str | Path) -> Path:
        path = Path(folder) / "journal.json"
        path.write_text(json.dumps({"events": self.events, "totals": self.totals()}, ensure_ascii=False, indent=2), encoding="utf-8")
        return path
