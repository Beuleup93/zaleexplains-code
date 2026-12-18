"""L'évaluateur du banc d'essai : compare le fichier nettoyé à la VÉRITÉ TERRAIN et au manifeste des défauts injectés.

Il est séparé du validateur à dessein. Le validateur (le produit) applique des règles générales, sans connaître les défauts.
L'évaluateur (le banc d'essai) sait exactement ce qui a été cassé et mesure :
  - le score de récupération : part des défauts correctement corrigés ;
  - la dégradation : cellules saines modifiées ou lignes saines supprimées (doit rester à zéro).
Un nettoyage peut passer le validateur et échouer ici (par exemple des dates lues mois/jour au lieu de jour/mois).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from .validator import read_text_csv

NUMERIC = {"duration_min", "distance_km", "price_eur", "rider_age", "trip_id"}
TOL = {"duration_min": 0.051, "distance_km": 0.0051, "price_eur": 0.0051, "rider_age": 0.0}
VALID = {"rider_age": (14, 90), "distance_km": (0.1, 60), "price_eur": (0.01, 100), "duration_min": (1, 480)}


def _num(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series.str.strip(), errors="coerce")


def _prepare(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["trip_id"] = _num(df["trip_id"]).astype("Int64").astype(str)
    return df


def score(cleaned_path: str | Path, clean_path: str | Path, manifest: dict[str, Any]) -> dict[str, Any]:
    cleaned = _prepare(read_text_csv(cleaned_path))
    truth = _prepare(read_text_csv(clean_path)).set_index("trip_id")
    counts = cleaned["trip_id"].value_counts()
    first = cleaned.drop_duplicates("trip_id").set_index("trip_id")
    present = set(first.index)

    by_type: dict[str, dict[str, int]] = {}
    covered: dict[str, set[str]] = {c: set() for c in truth.columns}
    defect_ids: set[str] = set()

    def ok_value(column: str, tid: str, kind: str) -> bool:
        if tid not in present or column not in first.columns:
            return False
        got = first.at[tid, column]
        if kind == "exact":
            if column in NUMERIC:
                g, e = _num(pd.Series([got])).iloc[0], float(truth.at[tid, column])
                return bool(pd.notna(g) and abs(g - e) <= TOL.get(column, 0.0) + 1e-9)
            return got == truth.at[tid, column]
        g = _num(pd.Series([got])).iloc[0]  # kind == "valid" : l'information est perdue, une valeur plausible suffit
        lo, hi = VALID[column]
        return bool(pd.notna(g) and lo <= g <= hi)

    total = corrected = 0
    for d in manifest["defects"]:
        kind, column = d["type"], d["column"]
        ids = [str(t) for t in d["trip_ids"]]
        defect_ids |= set(ids) if kind != "doublons_exacts" else set()
        if kind != "doublons_exacts":
            covered[column] |= set(ids)
        if kind == "doublons_exacts":
            good = sum(1 for t in ids if counts.get(t, 0) == 1)
        elif kind in ("prix_nuls", "valeurs_manquantes"):
            good = sum(ok_value(column, t, "valid") for t in ids)
        else:
            good = sum(ok_value(column, t, "exact") for t in ids)
        key = f"{kind}:{column}"
        by_type[key] = {"total": len(ids), "corrected": int(good)}
        total += len(ids)
        corrected += int(good)

    # dégradation : lignes saines supprimées, cellules saines modifiées (hors cellules défectueuses)
    healthy_ids = [t for t in truth.index if t not in defect_ids]
    removed = [t for t in healthy_ids if t not in present]
    rows = [t for t in truth.index if t in present]
    sub, tr = first.loc[rows], truth.loc[rows]
    altered = 0
    for column in truth.columns:
        if column == "trip_id" or column not in sub.columns:
            continue
        untouched = ~sub.index.isin(covered[column])
        if column in NUMERIC:
            gap = (_num(sub[column]) - _num(tr[column])).abs()
            bad = ~(gap <= TOL.get(column, 0.0) + 1e-9)
        else:
            bad = sub[column] != tr[column]
        altered += int((bad & untouched).sum())
    return {"defects_total": total, "defects_corrected": corrected, "recovery": round(corrected / total, 4) if total else 1.0,
            "by_type": by_type, "healthy_rows_removed": len(removed), "rows_lost": int(len(set(truth.index) - present)), "healthy_cells_altered": altered,
            "degradation": len(removed) + altered}
