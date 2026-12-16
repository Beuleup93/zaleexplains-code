"""Les outils validés : chaque question courante a UNE fonction, écrite et relue une fois, qui dit ce qu'elle calcule.

Principe : on ne laisse pas un assistant réécrire à chaque fois « combien de doses par patient » avec ses propres
choix (quelles lignes ? quelle population ? quel bras ?). Il appelle l'outil, qui applique toujours les mêmes
définitions, et chaque résultat renvoie la DÉFINITION utilisée pour que l'humain puisse la vérifier.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

POPULATIONS = {"ITT": "ITTFL", "SAF": "SAFFL"}
ARM_VARS = ("TRT01A", "TRT01P")
NOT_TREATED = "(non traité)"


@dataclass
class Data:
    adsl: pd.DataFrame
    adex: pd.DataFrame


def load(folder: str | Path = "donnees") -> Data:
    folder = Path(folder)
    adsl = pd.read_csv(folder / "adsl.csv", parse_dates=["TRTSDT", "TRTEDT"])
    adex = pd.read_csv(folder / "adex.csv", parse_dates=["ADT"])
    return Data(adsl, adex)


def _check(population: str, by: str | None) -> None:
    if population not in POPULATIONS:
        raise ValueError(f"population inconnue : {population!r} (choix : {', '.join(POPULATIONS)})")
    if by is not None and by not in ARM_VARS:
        raise ValueError(f"variable de bras inconnue : {by!r} (choix : {', '.join(ARM_VARS)})")


def _pop(data: Data, population: str) -> pd.DataFrame:
    return data.adsl[data.adsl[POPULATIONS[population]] == "Y"]


def _doses(data: Data) -> pd.DataFrame:
    """Les administrations réellement faites : lignes PARAMCD = DOSE et DOSEFL = Y (ni CUMDOSE, ni doses manquées)."""
    return data.adex[(data.adex["PARAMCD"] == "DOSE") & (data.adex["DOSEFL"] == "Y")]


def _stats(series: pd.Series) -> dict[str, float | int]:
    return {"n": int(series.count()), "mean": round(float(series.mean()), 2), "median": float(series.median()),
            "min": float(series.min()), "max": float(series.max()), "sum": round(float(series.sum()), 2)}


def _by(frame: pd.DataFrame, by: str | None, value: str) -> dict[str, Any]:
    if by is None:
        return {"all": _stats(frame[value])}
    return {str(arm): _stats(g[value]) for arm, g in frame.groupby(by, dropna=False)}


def arms(data: Data, kind: str = "actual", population: str = "SAF") -> dict[str, Any]:
    """Nombre de sujets par bras de traitement (planifié ou reçu)."""
    _check(population, None)
    var = {"planned": "TRT01P", "actual": "TRT01A"}[kind]
    sub = _pop(data, population)
    counts = sub[var].fillna(NOT_TREATED).value_counts().sort_index()
    return {"counts": {k: int(v) for k, v in counts.items()}, "total": int(len(sub)),
            "definition": f"Sujets de la population {population} ({POPULATIONS[population]} = Y), comptés par {var} "
                          f"({'bras planifié' if kind == 'planned' else 'bras reçu'}). Les sujets jamais traités n'ont pas de {var}."}


def arm_mismatch(data: Data) -> dict[str, Any]:
    """Sujets dont le bras reçu diffère du bras planifié (parmi les sujets traités)."""
    treated = data.adsl[data.adsl["TRT01A"].notna()]
    diff = treated[treated["TRT01A"] != treated["TRT01P"]]
    return {"n": int(len(diff)), "subjects": diff["USUBJID"].tolist(),
            "definition": "Sujets traités (TRT01A renseigné) pour lesquels TRT01A est différent de TRT01P."}


def doses(data: Data, population: str = "SAF", by: str | None = "TRT01A") -> dict[str, Any]:
    """Nombre de doses administrées par sujet (statistiques par bras)."""
    _check(population, by)
    per_subject = _doses(data).groupby("USUBJID").size().rename("n_doses")
    sub = _pop(data, population).set_index("USUBJID").join(per_subject)
    sub["n_doses"] = sub["n_doses"].fillna(0)
    sub = sub.reset_index()
    top = sub.sort_values(["n_doses", "USUBJID"], ascending=[False, True]).head(3)
    return {"per_arm": _by(sub, by, "n_doses"), "total_doses": int(sub["n_doses"].sum()),
            "top_subjects": {r.USUBJID: int(r.n_doses) for r in top.itertuples()},
            "distribution": {int(k): int(v) for k, v in sub["n_doses"].value_counts().sort_index().items()},
            "definition": f"Pour chaque sujet de la population {population}, nombre de lignes ADEX avec PARAMCD = DOSE et "
                          f"DOSEFL = Y (doses réellement administrées). Les doses manquées (DOSEFL = N) et les lignes CUMDOSE "
                          f"ne sont pas comptées ; le placebo (AVAL = 0 mg) l'est. Regroupement par {by or 'aucun'}."}


def missed(data: Data, population: str = "SAF") -> dict[str, Any]:
    """Doses manquées : lignes DOSE avec DOSEFL = N."""
    _check(population, None)
    ids = set(_pop(data, population)["USUBJID"])
    rows = data.adex[(data.adex["PARAMCD"] == "DOSE") & (data.adex["DOSEFL"] == "N") & data.adex["USUBJID"].isin(ids)]
    return {"missed_doses": int(len(rows)), "subjects_with_missed": int(rows["USUBJID"].nunique()),
            "definition": f"Lignes ADEX PARAMCD = DOSE et DOSEFL = N, sujets de la population {population}."}


def cumdose(data: Data, population: str = "SAF", by: str | None = "TRT01A") -> dict[str, Any]:
    """Dose cumulée par sujet (somme des doses administrées, en mg)."""
    _check(population, by)
    total = _doses(data).groupby("USUBJID")["AVAL"].sum().rename("cum")
    sub = _pop(data, population).set_index("USUBJID").join(total)
    sub["cum"] = sub["cum"].fillna(0)
    return {"per_arm": _by(sub.reset_index(), by, "cum"),
            "definition": f"Somme de AVAL (mg) des lignes DOSE avec DOSEFL = Y, par sujet de la population {population}. "
                          f"Regroupement par {by or 'aucun'}. (La ligne CUMDOSE contient la même valeur ; on recalcule pour contrôler.)"}


def exposure(data: Data, population: str = "SAF", by: str | None = "TRT01A") -> dict[str, Any]:
    """Durée d'exposition en jours : dernière dose - première dose + 1."""
    _check(population, by)
    sub = _pop(data, population)
    sub = sub[sub["TRTSDT"].notna()].copy()
    sub["duration"] = (sub["TRTEDT"] - sub["TRTSDT"]).dt.days + 1
    return {"per_arm": _by(sub, by, "duration"),
            "definition": f"TRTEDT - TRTSDT + 1 (jours), sujets traités de la population {population}. "
                          f"Regroupement par {by or 'aucun'}."}


def reductions(data: Data) -> dict[str, Any]:
    """Sujets dont la dose a diminué en cours de traitement."""
    d = _doses(data).sort_values(["USUBJID", "ADT"])
    out = []
    for uid, g in d.groupby("USUBJID"):
        v = g["AVAL"].tolist()
        if any(b < a for a, b in zip(v, v[1:])):
            out.append(uid)
    return {"n": len(out), "subjects": out,
            "definition": "Sujets pour lesquels une dose administrée est inférieure à la précédente (lignes DOSE, DOSEFL = Y, par date)."}


def max_dose(data: Data) -> dict[str, Any]:
    """Plus grande dose unique administrée."""
    d = _doses(data)
    top = float(d["AVAL"].max())
    return {"max_mg": top, "n_subjects": int(d.loc[d["AVAL"] == top, "USUBJID"].nunique()),
            "definition": "Maximum de AVAL (mg) des lignes DOSE avec DOSEFL = Y."}


def adsl_stats(data: Data, population: str = "ITT", var: str = "AGE", count_by: str | None = None) -> dict[str, Any]:
    """Statistiques sur ADSL : âge (n, moyenne, médiane…) ou effectifs par modalité d'une variable."""
    _check(population, None)
    sub = _pop(data, population)
    if count_by:
        if count_by not in sub.columns:
            raise ValueError(f"variable inconnue : {count_by!r}")
        counts = sub[count_by].fillna("(vide)").value_counts().sort_index()
        return {"counts": {k: int(v) for k, v in counts.items()},
                "definition": f"Effectifs par {count_by}, sujets de la population {population}."}
    if var not in sub.columns or not pd.api.types.is_numeric_dtype(sub[var]):
        raise ValueError(f"variable numérique inconnue : {var!r}")
    return {"stats": _stats(sub[var]), "definition": f"Statistiques de {var}, sujets de la population {population}."}


TOOLS = {"arms": arms, "arm-mismatch": arm_mismatch, "doses": doses, "missed": missed, "cumdose": cumdose,
         "exposure": exposure, "reductions": reductions, "max-dose": max_dose, "adsl-stats": adsl_stats}
