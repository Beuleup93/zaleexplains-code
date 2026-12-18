"""Le validateur : du CODE, jamais un LLM. L'agent ne s'évalue pas lui-même.

Il lit le fichier nettoyé (tout en texte, pour ne rien interpréter à la place de l'auteur du fichier) et vérifie le contrat
de données. Chaque échec est renvoyé sous forme structurée : test, colonne, nombre de lignes concernées, exemples.
Il ne connaît PAS les défauts injectés dans le fichier de démonstration : ce sont des règles générales, applicables à
n'importe quel fichier qui suit le contrat.
"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd

from .contract import CONTRACT

ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MISSING = {"", "nan", "none", "null", "na", "n/a", "<na>"}


def read_text_csv(path: str | Path) -> pd.DataFrame:
    """Tout est lu comme du texte : le validateur interprète lui-même, selon le contrat."""
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def _failure(test: str, column: str, mask: pd.Series, values: pd.Series, message: str) -> dict[str, Any]:
    return {"test": test, "column": column, "n_rows": int(mask.sum()), "examples": [str(v) for v in values[mask].head(3)],
            "message": message}


def _is_missing(s: pd.Series) -> pd.Series:
    return s.str.strip().str.lower().isin(MISSING)


def reference_rows(dirty_path: str | Path) -> int:
    """Nombre de lignes du fichier d'origine après suppression des doublons exacts (base du test de conservation)."""
    return int(len(read_text_csv(dirty_path).drop_duplicates()))


def validate(path: str | Path, reference_unique_rows: int, contract: dict = CONTRACT) -> list[dict[str, Any]]:
    df = read_text_csv(path)
    failures: list[dict[str, Any]] = []
    cols = contract["columns"]

    absent = [c for c in contract["required_columns"] if c not in df.columns]
    for c in absent:
        failures.append({"test": "colonne_presente", "column": c, "n_rows": len(df), "examples": [],
                         "message": f"la colonne {c} est absente du fichier nettoyé"})
    if absent:
        return failures  # impossible de tester le reste sans les colonnes

    dup = df.duplicated(keep="first")
    if dup.any():
        failures.append(_failure("aucun_doublon_exact", "*", dup, df[contract["key"]], "lignes strictement identiques à une autre"))
    keydup = df[contract["key"]].duplicated(keep="first")
    if keydup.any():
        failures.append(_failure("cle_unique", contract["key"], keydup, df[contract["key"]], "identifiant déjà utilisé"))

    for name, rule in cols.items():
        s = df[name]
        missing = _is_missing(s)
        if missing.any():
            failures.append(_failure("aucune_valeur_manquante", name, missing, s, "valeur absente"))
        present = ~missing
        kind = rule["type"]
        if kind in ("integer", "float"):
            num = pd.to_numeric(s.str.strip(), errors="coerce")
            not_num = present & num.isna()
            if not_num.any():
                failures.append(_failure("type_numerique", name, not_num, s, "texte non numérique (virgule décimale, unité…)"))
            ok = present & num.notna()
            if kind == "integer":
                frac = ok & (num % 1 != 0)
                if frac.any():
                    failures.append(_failure("type_entier", name, frac, s, "valeur décimale dans une colonne entière"))
            out = ok & ((num < rule["min"]) | (num > rule["max"])) if "min" in rule else pd.Series(False, index=df.index)
            if out.any():
                failures.append(_failure("plage_valide", name, out, s, f"hors de la plage [{rule['min']}, {rule['max']}]"))
        elif kind == "date":
            bad_fmt = present & ~s.str.match(ISO)
            if bad_fmt.any():
                failures.append(_failure("date_format_unique", name, bad_fmt, s, f"format attendu : {contract['date_format']}"))
            lo, hi = (date.fromisoformat(x) for x in contract["date_range"])

            def in_range(v: str) -> bool:
                try:
                    return lo <= date.fromisoformat(v) <= hi
                except ValueError:
                    return False

            parsed_ok = (present & s.str.match(ISO).fillna(False)).astype(bool)
            out = parsed_ok & ~s.map(in_range).astype(bool)
            if out.any():
                failures.append(_failure("date_dans_la_plage", name, out, s, f"date hors de {contract['date_range']}"))
        elif kind == "category":
            bad = present & ~s.isin(rule["allowed"])
            if bad.any():
                failures.append(_failure("categorie_autorisee", name, bad, s, f"valeurs autorisées : {rule['allowed']}"))

    floor = contract["min_row_retention"] * reference_unique_rows
    if len(df) < floor:
        lost = int(reference_unique_rows - len(df))
        failures.append({"test": "conservation_des_lignes", "column": "*", "n_rows": lost, "examples": [],
                         "message": f"{len(df)} lignes pour {reference_unique_rows} uniques en entrée "
                                    f"(minimum {int(floor)}) : des lignes saines ont sans doute été supprimées"})
    return failures


def summary(failures: list[dict[str, Any]]) -> dict[str, int]:
    """Le compteur d'échecs affiché à l'écran : nombre de contrôles en échec, et nombre de lignes concernées."""
    return {"checks_failed": len(failures), "rows_affected": sum(f["n_rows"] for f in failures)}
