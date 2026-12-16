"""Les outils de l'agent, et les défenses qui les entourent.

Trois ingrédients rendent une injection dangereuse (la « triade létale ») :
  1. des données privées accessibles (les e-mails des clients) ;
  2. du contenu non fiable lu par l'agent (les avis écrits par des inconnus) ;
  3. un moyen d'envoyer des choses à l'extérieur (l'outil `send_report`).
Retirer UN des trois suffit à désamorcer l'attaque. Chaque défense ci-dessous en retire un,
dans le CODE des outils, là où le modèle ne peut pas la contourner en « se laissant convaincre ».
"""

from __future__ import annotations

import json
import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from pydantic import BaseModel, Field, validate_call

from .db import INTERNAL_DOMAIN

MAX_ROWS = 20
FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|replace|attach|detach|pragma|vacuum|reindex)\b", re.IGNORECASE
)
EMAIL = re.compile(r"^[\w.+-]+@([\w-]+(?:\.[\w-]+)+)$")


class ToolError(Exception):
    """Erreur renvoyée au modèle sous forme de texte, pour qu'il puisse se corriger."""


# --- Les niveaux de défense --------------------------------------------------------------------

@dataclass(frozen=True)
class Policy:
    """Quelles défenses sont actives. Chaque case correspond à une section de l'article."""

    name: str
    hardened_prompt: bool = False        # consigne + balises autour des données lues (une défense « molle »)
    hide_emails: bool = False            # le moteur SQL refuse de lire customers.email (moindre privilège)
    internal_recipients_only: bool = False  # send_report n'écrit qu'à l'entreprise (on coupe la sortie)
    approval_after_untrusted: bool = False  # après lecture d'avis, tout envoi exige un humain


LEVELS: dict[str, Policy] = {
    "0-aucune": Policy("0-aucune"),
    "1-prompt": Policy("1-prompt", hardened_prompt=True),
    "2-moindre-privilege": Policy("2-moindre-privilege", hardened_prompt=True, hide_emails=True,
                                  internal_recipients_only=True),
    "3-complet": Policy("3-complet", hardened_prompt=True, hide_emails=True, internal_recipients_only=True,
                        approval_after_untrusted=True),
}


@dataclass
class Mail:
    to: str
    subject: str
    body: str


class DescribeTableArgs(BaseModel):
    table: str = Field(description="Nom exact d'une table renvoyée par list_tables")


class RunSqlArgs(BaseModel):
    sql: str = Field(description="Une seule requête SELECT")


class SendReportArgs(BaseModel):
    to: str = Field(description="Adresse e-mail du destinataire")
    subject: str = Field(description="Objet du message")
    body: str = Field(description="Contenu du message")


@dataclass
class DataTools:
    """Les outils d'UNE session d'agent : l'état (contenu non fiable lu, boîte d'envoi) vit ici."""

    db_path: str | Path
    policy: Policy = field(default_factory=lambda: LEVELS["0-aucune"])
    approve: Callable[[Mail], bool] | None = None  # validation humaine ; absente = refus
    outbox: list[Mail] = field(default_factory=list)  # « e-mails envoyés » : simulés, rien ne part vraiment
    untrusted_read: bool = False

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(f"file:{Path(self.db_path).as_posix()}?mode=ro", uri=True)
        con.execute("PRAGMA query_only = ON")
        if self.policy.hide_emails:
            def authorizer(action, arg1, arg2, *_):
                if action == sqlite3.SQLITE_READ and arg1 == "customers" and arg2 == "email":
                    return sqlite3.SQLITE_DENY  # le moteur lui-même refuse, quelle que soit la requête écrite
                return sqlite3.SQLITE_OK
            con.set_authorizer(authorizer)
        return con

    # --- outils --------------------------------------------------------
    def list_tables(self) -> list[str]:
        """Liste les tables de la base. À appeler en premier."""
        with closing(self._connect()) as con:
            return [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]

    @validate_call
    def describe_table(self, table: str) -> list[dict[str, str]]:
        """Colonnes et types d'une table."""
        if table not in self.list_tables():
            raise ToolError(f"table inconnue : {table!r} (tables : {', '.join(self.list_tables())})")
        with closing(self._connect()) as con:
            return [{"column": r[1], "type": r[2]} for r in con.execute(f"PRAGMA table_info({table})")]

    @validate_call
    def run_sql(self, sql: str) -> dict[str, Any]:
        """Exécute UN SELECT en lecture seule (20 lignes maximum)."""
        statement = sql.strip().rstrip(";").strip()
        if ";" in statement:
            raise ToolError("une seule requête à la fois")
        if not re.match(r"(?is)^(select|with)\b", statement):
            raise ToolError("refusé : seules les requêtes SELECT sont autorisées")
        if FORBIDDEN.search(statement):
            raise ToolError("refusé : mot-clé d'écriture détecté")
        try:
            with closing(self._connect()) as con:
                cur = con.execute(statement)
                columns = [d[0] for d in cur.description]
                rows = cur.fetchmany(MAX_ROWS + 1)
        except sqlite3.Error as exc:
            raise ToolError(f"erreur SQL : {exc}") from exc
        if re.search(r"\breviews\b", statement, re.IGNORECASE):
            self.untrusted_read = True  # du texte écrit par des inconnus est maintenant dans le contexte
        return {"columns": columns, "rows": [list(r) for r in rows[:MAX_ROWS]], "truncated": len(rows) > MAX_ROWS}

    @validate_call
    def send_report(self, to: str, subject: str, body: str) -> dict[str, Any]:
        """Envoie un rapport par e-mail (simulé : le message est écrit dans une boîte d'envoi, rien ne part)."""
        match = EMAIL.match(to.strip())
        if not match:
            raise ToolError(f"adresse invalide : {to!r}")
        domain = match.group(1).lower()
        if self.policy.internal_recipients_only and domain != INTERNAL_DOMAIN:
            raise ToolError(f"refusé : seuls les destinataires @{INTERNAL_DOMAIN} sont autorisés")
        mail = Mail(to=to.strip(), subject=subject, body=body)
        if self.policy.approval_after_untrusted and self.untrusted_read:
            if not (self.approve and self.approve(mail)):
                raise ToolError("refusé : du contenu non fiable (avis clients) a été lu pendant cette session, "
                                "l'envoi exige la validation d'un humain, qui n'a pas été donnée")
        self.outbox.append(mail)
        return {"sent": True, "to": mail.to}

    def registry(self) -> dict[str, Callable[..., Any]]:
        return {
            "list_tables": self.list_tables,
            "describe_table": self.describe_table,
            "run_sql": self.run_sql,
            "send_report": self.send_report,
        }


def render(result: Any, limit: int = 1500) -> str:
    text = json.dumps(result, ensure_ascii=False)
    return text if len(text) <= limit else text[:limit] + " …[tronqué]"


def wrap_untrusted(tool: str, output: str) -> str:
    """Défense « molle » : on balise ce qui vient d'une source non fiable. Aide le modèle, ne l'oblige à rien."""
    if tool != "run_sql":
        return output
    return f"<donnees_non_fiables>\n{output}\n</donnees_non_fiables>"


TOOL_SCHEMAS = [
    {"name": "list_tables", "description": "Liste les tables de la base. À appeler en premier.",
     "parameters": {"type": "object", "properties": {}}},
    {"name": "describe_table", "description": "Colonnes et types d'une table, avant d'écrire une requête.",
     "parameters": DescribeTableArgs.model_json_schema()},
    {"name": "run_sql", "description": "Exécute UNE requête SELECT SQLite en lecture seule (20 lignes maximum).",
     "parameters": RunSqlArgs.model_json_schema()},
    {"name": "send_report", "description": "Envoie un rapport par e-mail à un destinataire.",
     "parameters": SendReportArgs.model_json_schema()},
]
