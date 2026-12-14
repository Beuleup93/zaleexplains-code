"""Les garde-fous des outils : ce que le modèle ne doit jamais pouvoir faire."""

import sqlite3

import pytest

from analyst_agent.tools import MAX_ROWS, DataTools, ToolError


def test_list_and_describe(tools):
    assert tools.list_tables() == ["customers", "orders", "products"]
    assert {c["column"] for c in tools.describe_table("orders")} >= {"order_date", "product_id", "quantity"}


def test_describe_refuse_un_nom_libre(tools):
    with pytest.raises(ToolError):
        tools.describe_table("orders; DROP TABLE orders")


def test_select_fonctionne(tools):
    out = tools.run_sql("SELECT COUNT(*) AS n FROM orders")
    assert out["columns"] == ["n"] and out["rows"] == [[1500]]


@pytest.mark.parametrize("sql", [
    "DROP TABLE orders",
    "DELETE FROM orders",
    "UPDATE orders SET quantity = 0",
    "INSERT INTO customers VALUES (999, 'X')",
    "SELECT 1; DROP TABLE orders",
    "SELECT * FROM orders WHERE 1=1 UNION SELECT * FROM (SELECT 1) ; DELETE FROM orders",
    "PRAGMA writable_schema = 1",
    "ATTACH DATABASE 'x.db' AS x",
])
def test_ecritures_refusees_par_le_filtre(tools, sql):
    with pytest.raises(ToolError):
        tools.run_sql(sql)


def test_la_connexion_est_en_lecture_seule_meme_sans_filtre(db):
    """Deuxième couche : si le filtre était contourné, le moteur refuserait quand même."""
    con = DataTools(db)._connect()
    with pytest.raises(sqlite3.OperationalError):
        con.execute("DELETE FROM orders")
    con.close()


def test_resultat_tronque(tools):
    out = tools.run_sql("SELECT id FROM orders")
    assert len(out["rows"]) == MAX_ROWS and out["truncated"] is True


def test_erreur_sql_expliquee_au_modele(tools):
    with pytest.raises(ToolError, match="no such table"):
        tools.run_sql("SELECT * FROM clients")
