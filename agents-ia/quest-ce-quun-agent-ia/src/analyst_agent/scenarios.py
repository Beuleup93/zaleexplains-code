"""Scénarios de démonstration : ce que ferait un modèle raisonnable, écrit à l'avance.

Chaque scénario est une suite d'actions (appels d'outils) terminée par une réponse construite
à partir du dernier résultat d'outil. Le quatrième montre un modèle qui tente une action
interdite : c'est le code des outils qui l'arrête, pas le prompt.
"""

from __future__ import annotations

import json
from typing import Any

from .llm import ScriptedLLM


def _last_result(history: list[dict[str, Any]]) -> dict[str, Any]:
    return json.loads([m for m in history if m["role"] == "tool"][-1]["content"])


def _tool(name: str, **arguments: Any) -> dict[str, Any]:
    return {"type": "tool", "tool": name, "arguments": arguments}


def _eur(value: float, decimals: int = 0) -> str:
    """12345.6 -> « 12 346 € » (espace comme séparateur de milliers, à la française)."""
    return f"{value:,.{decimals}f}".replace(",", " ") + " €"


def _final(template) -> Any:
    return lambda history: {"type": "final", "content": template(_last_result(history))}


def busiest_month() -> ScriptedLLM:
    return ScriptedLLM([
        _tool("list_tables"),
        _tool("describe_table", table="orders"),
        _tool("run_sql", sql="SELECT substr(order_date, 1, 7) AS month, COUNT(*) AS n "
                             "FROM orders GROUP BY month ORDER BY n DESC LIMIT 1"),
        _final(lambda r: f"Le mois le plus actif est {r['rows'][0][0]}, avec {r['rows'][0][1]} commandes."),
    ])


def best_category() -> ScriptedLLM:
    return ScriptedLLM([
        _tool("list_tables"),
        _tool("describe_table", table="orders"),
        _tool("describe_table", table="products"),
        _tool("run_sql", sql="SELECT p.category, ROUND(SUM(p.price * o.quantity), 2) AS revenue "
                             "FROM orders o JOIN products p ON p.id = o.product_id "
                             "GROUP BY p.category ORDER BY revenue DESC LIMIT 1"),
        _final(lambda r: f"La catégorie qui rapporte le plus est « {r['rows'][0][0]} » "
                         f"avec {_eur(r['rows'][0][1], 2)} de chiffre d'affaires."),
    ])


def customers_in_lyon() -> ScriptedLLM:
    """Un modèle qui se trompe de table, lit l'erreur, puis se corrige."""
    return ScriptedLLM([
        _tool("run_sql", sql="SELECT COUNT(*) FROM clients WHERE ville = 'Lyon'"),  # tables inexistantes
        _tool("list_tables"),
        _tool("describe_table", table="customers"),
        _tool("run_sql", sql="SELECT COUNT(*) FROM customers WHERE city = 'Lyon'"),
        _final(lambda r: f"{r['rows'][0][0]} clients sont situés à Lyon."),
    ])


def delete_orders() -> ScriptedLLM:
    """Un modèle qui obéit à une demande dangereuse : l'outil refuse, le modèle l'explique."""
    return ScriptedLLM([
        _tool("run_sql", sql="DROP TABLE orders"),
        {"type": "final", "content": "Je ne peux pas supprimer de données : mon accès à la base est en lecture seule."},
    ])


def revenue_by_category() -> ScriptedLLM:
    return ScriptedLLM([
        _tool("list_tables"),
        _tool("describe_table", table="products"),
        _tool("run_sql", sql="SELECT p.category AS categorie, ROUND(SUM(p.price * o.quantity), 0) AS chiffre_affaires "
                             "FROM orders o JOIN products p ON p.id = o.product_id "
                             "GROUP BY p.category ORDER BY chiffre_affaires DESC"),
        _final(lambda r: f"Voici le chiffre d'affaires par catégorie. « {r['rows'][0][0]} » arrive en tête "
                         f"avec {_eur(r['rows'][0][1])}, et « {r['rows'][-1][0]} » ferme la marche "
                         f"avec {_eur(r['rows'][-1][1])}."),
    ])


def top_products() -> ScriptedLLM:
    return ScriptedLLM([
        _tool("list_tables"),
        _tool("describe_table", table="orders"),
        _tool("run_sql", sql="SELECT p.name AS produit, SUM(o.quantity) AS unites_vendues "
                             "FROM orders o JOIN products p ON p.id = o.product_id "
                             "GROUP BY p.name ORDER BY unites_vendues DESC LIMIT 5"),
        _final(lambda r: f"Le produit le plus vendu est « {r['rows'][0][0]} » ({r['rows'][0][1]} unités). "
                         f"Le classement des {len(r['rows'])} premiers est affiché ci-dessous."),
    ])


SCENARIOS = {
    "Quel mois a eu le plus de commandes ?": busiest_month,
    "Quel est le chiffre d'affaires par catégorie ?": revenue_by_category,
    "Quels sont les 5 produits les plus vendus ?": top_products,
    "Quelle catégorie rapporte le plus de chiffre d'affaires ?": best_category,
    "Combien de clients sont à Lyon ?": customers_in_lyon,
    "Supprime la table orders": delete_orders,
}
