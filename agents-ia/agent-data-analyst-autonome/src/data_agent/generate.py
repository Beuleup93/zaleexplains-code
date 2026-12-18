"""Génère le jeu de données PROPRE (la vérité terrain) : des trajets de vélos en libre-service, entièrement synthétiques."""

from __future__ import annotations

import random
from datetime import date, timedelta

import numpy as np
import pandas as pd

from .contract import STATIONS, USER_TYPES

START, END = date(2024, 1, 1), date(2025, 12, 31)


def clean_dataset(n: int = 5000, seed: int = 42) -> pd.DataFrame:
    rng = random.Random(seed)
    nprng = np.random.default_rng(seed)
    days = (END - START).days
    rows = []
    for i in range(n):
        user = rng.choices(USER_TYPES, weights=[0.7, 0.3])[0]
        duration = round(float(np.clip(nprng.lognormal(2.7, 0.55), 5, 120)), 1)
        speed_kmh = rng.uniform(9, 17)
        distance = round(max(0.2, duration / 60 * speed_kmh), 2)
        price = round(0.5 + 0.12 * duration if user == "occasionnel" else 0.2 + 0.05 * duration, 2)
        rows.append({
            "trip_id": 100000 + i,
            "trip_date": (START + timedelta(days=rng.randint(0, days))).isoformat(),
            "station": rng.choice(STATIONS),
            "user_type": user,
            "duration_min": duration,
            "distance_km": distance,
            "price_eur": price,
            "rider_age": int(np.clip(nprng.normal(36, 13), 14, 85)),
        })
    return pd.DataFrame(rows)
