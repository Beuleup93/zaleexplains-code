"""Base de démonstration : une petite boutique en ligne, générée avec une graine fixe.

Rien de réel ici : les mêmes données sortent à chaque exécution, ce qui rend
les tests et les exemples de l'article reproductibles.
"""

from __future__ import annotations

import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

PRODUCTS = [
    # (nom, catégorie, prix en euros)
    ("Clavier mécanique", "Informatique", 89.0),
    ("Souris sans fil", "Informatique", 29.0),
    ("Écran 27 pouces", "Informatique", 249.0),
    ("Casque audio", "Audio", 129.0),
    ("Enceinte portable", "Audio", 59.0),
    ("Bouilloire", "Maison", 35.0),
    ("Lampe de bureau", "Maison", 42.0),
    ("Sac à dos", "Mobilité", 65.0),
]
CITIES = ["Lyon", "Paris", "Nantes", "Lille", "Marseille", "Toulouse"]

SCHEMA = """
CREATE TABLE customers (id INTEGER PRIMARY KEY, city TEXT NOT NULL);
CREATE TABLE products  (id INTEGER PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL, price REAL NOT NULL);
CREATE TABLE orders    (id INTEGER PRIMARY KEY, order_date TEXT NOT NULL,
                        customer_id INTEGER NOT NULL REFERENCES customers(id),
                        product_id  INTEGER NOT NULL REFERENCES products(id),
                        quantity INTEGER NOT NULL);
"""


def build_demo_db(path: str | Path, seed: int = 7, n_orders: int = 1500) -> Path:
    """Crée (ou recrée) la base SQLite de démonstration et renvoie son chemin."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    rng = random.Random(seed)

    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    con.executemany("INSERT INTO customers VALUES (?, ?)", [(i + 1, rng.choice(CITIES)) for i in range(200)])
    con.executemany(
        "INSERT INTO products VALUES (?, ?, ?, ?)",
        [(i + 1, name, cat, price) for i, (name, cat, price) in enumerate(PRODUCTS)],
    )
    start = date(2025, 1, 1)
    rows = []
    for i in range(n_orders):
        day = start + timedelta(days=rng.randrange(365))
        # Plus de commandes en fin d'année (comme une vraie boutique)
        if day.month < 10 and rng.random() < day.month / 14:
            day = start + timedelta(days=rng.randrange(273, 365))
        rows.append((i + 1, day.isoformat(), rng.randint(1, 200), rng.randint(1, len(PRODUCTS)), rng.choice([1, 1, 1, 2, 3])))
    con.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?)", rows)
    con.commit()
    con.close()
    return path
