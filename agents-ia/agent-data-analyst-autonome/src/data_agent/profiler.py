"""Profil déterministe d'un CSV : des faits mesurés, sans interprétation (l'interprétation est le travail du modèle)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pandas as pd

from .validator import MISSING, read_text_csv

SHAPES = {"AAAA-MM-JJ": r"\d{4}-\d{2}-\d{2}", "JJ/MM/AAAA": r"\d{2}/\d{2}/\d{4}", "JJ-Mois-AAAA": r"\d{2}-[A-Za-z]{3}-\d{4}"}


def profile(path: str | Path, max_values: int = 25) -> dict[str, Any]:
    df = read_text_csv(path)
    out: dict[str, Any] = {"lignes": int(len(df)), "doublons_exacts": int(df.duplicated().sum()), "colonnes": {}}
    for name in df.columns:
        s = df[name]
        info: dict[str, Any] = {"manquants": int(s.str.strip().str.lower().isin(MISSING).sum()), "distincts": int(s.nunique())}
        num = pd.to_numeric(s.str.replace(",", ".", regex=False), errors="coerce")
        if num.notna().mean() > 0.8:
            info["texte_avec_virgule_decimale"] = int(s.str.contains(",", regex=False).sum())
            info["min"], info["max"] = float(num.min()), float(num.max())
            info["mediane"] = float(num.median())
            info["negatifs"], info["zeros"] = int((num < 0).sum()), int((num == 0).sum())
            q1, q3 = num.quantile([0.25, 0.75])
            info["au_dessus_de_5x_la_mediane"] = int((num > 5 * num.median()).sum()) if num.median() > 0 else 0
        else:
            shapes = {label: int(s.str.fullmatch(rx).sum()) for label, rx in SHAPES.items()}
            if sum(shapes.values()) > 0.8 * len(s):
                info["formats_de_date"] = {k: v for k, v in shapes.items() if v}
            elif s.nunique() <= max_values * 2:
                info["valeurs"] = {str(k): int(v) for k, v in s.value_counts().head(max_values * 2).items()}
        out["colonnes"][name] = info
    return out
