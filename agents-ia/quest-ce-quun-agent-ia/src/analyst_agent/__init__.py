"""Agent analyste de données : une boucle d'agent complète, sans framework."""

from .agent import AgentResult, run_agent
from .db import build_demo_db

__all__ = ["AgentResult", "run_agent", "build_demo_db"]
