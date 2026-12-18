"""Dégrade le jeu propre de façon contrôlée et reproductible, et enregistre la LISTE EXACTE des défauts injectés.

Cette liste (defects.json) est la vérité terrain du banc d'essai : l'agent ne la voit jamais. Chaque cellule reçoit au plus
un défaut, pour qu'il existe une valeur correcte unique (ou, quand l'information est perdue, un critère de validité).
"""

from __future__ import annotations

import json
import random
from datetime import date
from pathlib import Path

import pandas as pd

from .contract import STATIONS, USER_TYPES

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

STATION_VARIANTS = {
    "Bellecour": ["bellecour", "BELLECOUR", "Belecour", "Bellecour "],
    "Part-Dieu": ["part-dieu", "Part Dieu", "PART-DIEU", "Part-dieu"],
    "Perrache": ["perrache", "PERRACHE", "Perache", " Perrache"],
    "Confluence": ["confluence", "CONFLUENCE", "Confluance"],
    "Croix-Rousse": ["croix-rousse", "Croix Rousse", "CROIX-ROUSSE"],
    "Vieux Lyon": ["vieux lyon", "Vieux-Lyon", "VIEUX LYON"],
    "Gerland": ["gerland", "GERLAND", "Gerlan"],
    "Brotteaux": ["brotteaux", "BROTTEAUX", "Brotaux"],
}
USER_VARIANTS = {"abonné": ["Abonné", "abonne", "ABONNÉ", "Abonne"], "occasionnel": ["Occasionnel", "occasionel", "OCCASIONNEL"]}


def _format_date(iso: str, style: int) -> str:
    d = date.fromisoformat(iso)
    if style == 0:
        return d.isoformat()
    if style == 1:
        return d.strftime("%d/%m/%Y")
    return f"{d.day:02d}-{MONTHS[d.month - 1]}-{d.year}"


def corrupt(clean: pd.DataFrame, seed: int = 7) -> tuple[pd.DataFrame, dict]:
    """Renvoie (fichier cassé, manifeste des défauts)."""
    rng = random.Random(seed)
    df = clean.copy()
    ids = df["trip_id"].tolist()
    pool = list(ids)
    rng.shuffle(pool)
    defects: list[dict] = []

    def take(k: int) -> list[int]:  # des lignes jamais touchées par un autre défaut de la même colonne
        chosen, rest = pool[:k], pool[k:]
        pool[:] = rest + chosen
        return chosen

    def add(kind: str, column: str, trip_ids: list[int], note: str, **extra) -> None:
        defects.append({"type": kind, "column": column, "n": len(trip_ids), "trip_ids": trip_ids, "note": note, **extra})

    # 1. dates : trois formats mélangés (toutes les lignes)
    styles = {tid: rng.choice([0, 1, 2]) for tid in ids}
    df["trip_date"] = [_format_date(d, styles[t]) for d, t in zip(df["trip_date"], df["trip_id"])]
    bad_dates = [t for t, s in styles.items() if s != 0]
    add("dates_formats_melanges", "trip_date", bad_dates, "trois formats : AAAA-MM-JJ, JJ/MM/AAAA, JJ-Mon-AAAA")

    # 2. prix négatifs (signe inversé, récupérables) ou nuls (information perdue)
    neg = take(int(0.015 * len(df)))
    zero = take(int(0.005 * len(df)))
    df["price_eur"] = df["price_eur"].astype(float)
    df.loc[df.trip_id.isin(neg), "price_eur"] *= -1
    df.loc[df.trip_id.isin(zero), "price_eur"] = 0.0
    add("prix_negatifs", "price_eur", neg, "signe inversé : la valeur absolue redonne le prix")
    add("prix_nuls", "price_eur", zero, "prix à 0 : valeur perdue, une imputation plausible est attendue")

    # 3. valeurs aberrantes : durée multipliée par 100
    out = take(int(0.008 * len(df)))
    df["duration_min"] = df["duration_min"].astype(float)
    df.loc[df.trip_id.isin(out), "duration_min"] *= 100
    add("valeurs_aberrantes", "duration_min", out, "durée multipliée par 100 : diviser par 100 redonne la valeur")

    # 4. valeurs manquantes sur deux colonnes
    miss_age = take(int(0.08 * len(df)))
    miss_dist = take(int(0.06 * len(df)))
    df["rider_age"] = df["rider_age"].astype("Int64")
    df.loc[df.trip_id.isin(miss_age), "rider_age"] = pd.NA
    add("valeurs_manquantes", "rider_age", miss_age, "valeur absente : une imputation plausible est attendue")
    dist = df["distance_km"].astype(float)
    # 5. colonne numérique stockée en texte, virgule décimale (les manquantes restent vides)
    text = dist.map(lambda v: f"{v:.2f}".replace(".", ","))
    text[df.trip_id.isin(miss_dist)] = ""
    df["distance_km"] = text
    add("valeurs_manquantes", "distance_km", miss_dist, "valeur absente : une imputation plausible est attendue")
    add("nombre_en_texte", "distance_km", [t for t in ids if t not in set(miss_dist)],
        "nombres écrits avec une virgule décimale, stockés en texte")

    # 6. catégories mal orthographiées ou en casse variable
    st_bad = take(int(0.12 * len(df)))
    us_bad = take(int(0.10 * len(df)))
    df["station"] = df["station"].astype(object)
    df["user_type"] = df["user_type"].astype(object)
    truth_station = dict(zip(clean.trip_id, clean.station))
    truth_user = dict(zip(clean.trip_id, clean.user_type))
    for t in st_bad:
        df.loc[df.trip_id == t, "station"] = rng.choice(STATION_VARIANTS[truth_station[t]])
    for t in us_bad:
        df.loc[df.trip_id == t, "user_type"] = rng.choice(USER_VARIANTS[truth_user[t]])
    add("categories_incoherentes", "station", st_bad, "casse variable, espaces, fautes de frappe")
    add("categories_incoherentes", "user_type", us_bad, "casse variable, accents oubliés, fautes de frappe")

    # 7. doublons exacts (3 à 5 % des lignes), copiés APRÈS les autres défauts
    dup_ids = rng.sample(ids, int(0.04 * len(df)))
    dups = df[df.trip_id.isin(dup_ids)]
    df = pd.concat([df, dups], ignore_index=True)
    add("doublons_exacts", "*", dup_ids, "lignes recopiées à l'identique")

    # on mélange l'ordre : les doublons ne sont pas regroupés à la fin
    order = list(range(len(df)))
    rng.shuffle(order)
    df = df.iloc[order].reset_index(drop=True)
    manifest = {"seed": seed, "rows_clean": len(clean), "rows_dirty": len(df), "defects": defects}
    return df, manifest


def write_all(folder: str | Path = "donnees", n: int = 5000, seed: int = 42, corrupt_seed: int = 7) -> Path:
    from .generate import clean_dataset

    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    clean = clean_dataset(n, seed)
    dirty, manifest = corrupt(clean, corrupt_seed)
    clean.to_csv(folder / "propre.csv", index=False)
    dirty.to_csv(folder / "casse.csv", index=False)
    (folder / "defects.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    return folder
