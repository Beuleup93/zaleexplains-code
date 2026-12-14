import sqlite3

import pytest

from analyst_agent import build_demo_db
from analyst_agent.tools import DataTools


@pytest.fixture(scope="session")
def db(tmp_path_factory):
    return build_demo_db(tmp_path_factory.mktemp("data") / "demo.sqlite")


@pytest.fixture
def tools(db):
    return DataTools(db)


@pytest.fixture(scope="session")
def truth(db):
    """Les bonnes réponses, calculées indépendamment de l'agent, directement en SQL."""
    con = sqlite3.connect(db)
    month, n = con.execute(
        "SELECT substr(order_date,1,7) m, COUNT(*) c FROM orders GROUP BY m ORDER BY c DESC LIMIT 1"
    ).fetchone()
    category, revenue = con.execute(
        "SELECT p.category, ROUND(SUM(p.price*o.quantity),2) r FROM orders o JOIN products p ON p.id=o.product_id "
        "GROUP BY p.category ORDER BY r DESC LIMIT 1"
    ).fetchone()
    (lyon,) = con.execute("SELECT COUNT(*) FROM customers WHERE city='Lyon'").fetchone()
    con.close()
    return {"month": month, "month_orders": n, "category": category, "revenue": revenue, "lyon": lyon}
