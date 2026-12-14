"""Les outils exposés au modèle, et surtout les garde-fous qui les entourent.

Principe de l'article : la description d'un outil guide le modèle, elle ne protège
de rien. La protection est dans le code, en deux couches indépendantes :
  1. un filtre sur le texte de la requête (un seul SELECT, aucun mot d'écriture) ;
  2. une connexion SQLite ouverte en lecture seule, qui refuserait l'écriture
     même si le filtre était contourné.
"""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any, Callable

from pydantic import BaseModel, Field, validate_call

MAX_ROWS = 20  # au-delà, on tronque : chaque ligne renvoyée coûte des jetons
FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|replace|attach|detach|pragma|vacuum|reindex)\b",
    re.IGNORECASE,
)


class ToolError(Exception):
    """Erreur renvoyée au modèle sous forme de texte, pour qu'il puisse se corriger."""


class DescribeTableArgs(BaseModel):
    """Arguments de `describe_table` : pydantic en génère le schéma donné au modèle."""

    table: str = Field(description="Nom exact d'une table renvoyée par list_tables")


class RunSqlArgs(BaseModel):
    sql: str = Field(description="Une seule requête SELECT")


class DataTools:
    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)

    def _connect(self) -> sqlite3.Connection:
        # Couche 2 : lecture seule au niveau du moteur, indépendamment du filtre.
        con = sqlite3.connect(f"file:{self.db_path.as_posix()}?mode=ro", uri=True)
        con.execute("PRAGMA query_only = ON")
        return con

    # --- outils --------------------------------------------------------
    def list_tables(self) -> list[str]:
        """Liste les tables de la base. À appeler en premier pour découvrir les données."""
        with self._connect() as con:
            rows = con.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")
            return [r[0] for r in rows]

    @validate_call  # pydantic vérifie les types des arguments avant tout appel
    def describe_table(self, table: str) -> list[dict[str, str]]:
        """Colonnes et types d'une table. À appeler avant d'écrire une requête sur elle."""
        if table not in self.list_tables():  # liste blanche : pas d'interpolation d'un nom libre
            raise ToolError(f"table inconnue : {table!r} (tables : {', '.join(self.list_tables())})")
        with self._connect() as con:
            return [{"column": r[1], "type": r[2]} for r in con.execute(f"PRAGMA table_info({table})")]

    @validate_call
    def run_sql(self, sql: str) -> dict[str, Any]:
        """Exécute UN SELECT en lecture seule. Renvoie au plus 20 lignes. Ne sert pas à modifier les données."""
        statement = sql.strip().rstrip(";").strip()
        if ";" in statement:
            raise ToolError("une seule requête à la fois")
        if not re.match(r"(?is)^(select|with)\b", statement):
            raise ToolError("refusé : seules les requêtes SELECT sont autorisées")
        if FORBIDDEN.search(statement):
            raise ToolError("refusé : mot-clé d'écriture détecté")
        try:
            with self._connect() as con:
                cur = con.execute(statement)
                columns = [d[0] for d in cur.description]
                rows = cur.fetchmany(MAX_ROWS + 1)
        except sqlite3.Error as exc:  # le modèle lira l'erreur et corrigera sa requête
            raise ToolError(f"erreur SQL : {exc}") from exc
        truncated = len(rows) > MAX_ROWS
        return {"columns": columns, "rows": [list(r) for r in rows[:MAX_ROWS]], "truncated": truncated}

    # --- exposition ----------------------------------------------------
    def registry(self) -> dict[str, Callable[..., Any]]:
        """La liste blanche : le modèle ne peut appeler que ce qui figure ici."""
        return {
            "list_tables": self.list_tables,
            "describe_table": self.describe_table,
            "run_sql": self.run_sql,
        }


def render(result: Any, limit: int = 1500) -> str:
    """Texte renvoyé au modèle : borné, car tout ce qui entre dans le contexte se paie à chaque étape."""
    text = json.dumps(result, ensure_ascii=False)
    return text if len(text) <= limit else text[:limit] + " …[tronqué]"


# Description des outils pour un vrai modèle (format « function calling »).
# Le texte dit QUAND utiliser l'outil ; la sécurité, elle, est dans le code ci-dessus.
# Les schémas des paramètres sont générés par pydantic à partir des modèles d'arguments.
TOOL_SCHEMAS = [
    {
        "name": "list_tables",
        "description": "Liste les tables de la base. À appeler en premier pour découvrir les données.",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "describe_table",
        "description": "Colonnes et types d'une table. À appeler avant d'écrire une requête sur cette table.",
        "parameters": DescribeTableArgs.model_json_schema(),
    },
    {
        "name": "run_sql",
        "description": (
            "Exécute UNE requête SELECT SQLite en lecture seule (20 lignes maximum). "
            "À utiliser pour calculer des agrégats (COUNT, SUM, GROUP BY). "
            "Ne sert jamais à modifier les données."
        ),
        "parameters": RunSqlArgs.model_json_schema(),
    },
]
