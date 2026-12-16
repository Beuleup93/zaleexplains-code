"""Le jeu de questions-réponses : 21 questions, chacune avec sa BONNE réponse calculée par une autre voie que les outils.

Deux calculs indépendants pour chaque question :
  - `expected` : la vérité, calculée en SQL (SQLite) et en Python pur à partir des fichiers CSV ;
  - `solve`    : la réponse obtenue en appelant les outils validés (adam_kit.tools, qui utilise pandas).
Les tests vérifient que les deux concordent : si un outil se trompait, un test casserait. Ensuite, le même jeu sert à
mesurer un assistant : on lui pose les questions et on compare ses réponses à `expected` (voir evaluation.py).
"""

from __future__ import annotations

import sqlite3
import statistics
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import pandas as pd

from . import tools as T


def database(folder: str | Path = "donnees") -> sqlite3.Connection:
    """Les deux fichiers chargés dans une base SQLite en mémoire : de quoi calculer les vérités en SQL."""
    folder = Path(folder)
    con = sqlite3.connect(":memory:")
    pd.read_csv(folder / "adsl.csv").to_sql("adsl", con, index=False)
    pd.read_csv(folder / "adex.csv").to_sql("adex", con, index=False)
    return con


def q(con: sqlite3.Connection, sql: str) -> list[tuple]:
    return con.execute(sql).fetchall()


def per_subject_doses(con: sqlite3.Connection, arm: str | None = None) -> list[int]:
    where = f"AND a.TRT01A = '{arm}'" if arm else ""
    rows = q(con, f"""SELECT s.USUBJID, COUNT(e.USUBJID) FROM adsl s
                      LEFT JOIN adex e ON e.USUBJID = s.USUBJID AND e.PARAMCD = 'DOSE' AND e.DOSEFL = 'Y'
                      JOIN adsl a ON a.USUBJID = s.USUBJID
                      WHERE s.SAFFL = 'Y' {where} GROUP BY s.USUBJID""")
    return [r[1] for r in rows]


def per_subject_cum(con: sqlite3.Connection, arm: str) -> list[float]:
    return [r[0] for r in q(con, f"""SELECT SUM(e.AVAL) FROM adex e JOIN adsl s ON s.USUBJID = e.USUBJID
                                     WHERE e.PARAMCD = 'DOSE' AND e.DOSEFL = 'Y' AND s.SAFFL = 'Y' AND s.TRT01A = '{arm}'
                                     GROUP BY e.USUBJID""")]


def reduction_count(con: sqlite3.Connection) -> int:
    seq: dict[str, list[float]] = {}
    for uid, aval in q(con, "SELECT USUBJID, AVAL FROM adex WHERE PARAMCD='DOSE' AND DOSEFL='Y' ORDER BY USUBJID, ADT"):
        seq.setdefault(uid, []).append(aval)
    return sum(any(b < a for a, b in zip(v, v[1:])) for v in seq.values())


@dataclass(frozen=True)
class Question:
    id: str
    text: str
    pitfall: str
    kind: str  # number | list | mapping
    expected: Callable[[sqlite3.Connection], Any]
    solve: Callable[[T.Data], Any]


def _stat(d: dict[str, Any], arm: str, key: str) -> float:
    return d["per_arm"][arm][key]


QUESTIONS: list[Question] = [
    Question("Q01", "Combien de sujets contient ADSL ?", "Aucun piège : question de contrôle.", "number",
             lambda c: q(c, "SELECT COUNT(*) FROM adsl")[0][0],
             lambda d: sum(T.arms(d, "planned", "ITT")["counts"].values())),
    Question("Q02", "Quels sont les bras de traitement planifiés ?", "Planifié (TRT01P), pas reçu (TRT01A).", "list",
             lambda c: sorted(r[0] for r in q(c, "SELECT DISTINCT TRT01P FROM adsl")),
             lambda d: sorted(T.arms(d, "planned", "ITT")["counts"])),
    Question("Q03", "Combien de sujets par bras planifié (population en intention de traiter) ?",
             "Population ITT, bras planifié.", "mapping",
             lambda c: dict(q(c, "SELECT TRT01P, COUNT(*) FROM adsl WHERE ITTFL='Y' GROUP BY TRT01P")),
             lambda d: T.arms(d, "planned", "ITT")["counts"]),
    Question("Q04", "Combien de sujets dans la population de sécurité ?",
             "Des sujets randomisés n'ont jamais reçu de dose : ils ne sont pas dans la population de sécurité.", "number",
             lambda c: q(c, "SELECT COUNT(*) FROM adsl WHERE SAFFL='Y'")[0][0],
             lambda d: T.arms(d, "actual", "SAF")["total"]),
    Question("Q05", "Combien de sujets par bras de traitement reçu, dans la population de sécurité ?",
             "Bras REÇU (TRT01A), qui diffère du planifié pour quelques sujets.", "mapping",
             lambda c: dict(q(c, "SELECT TRT01A, COUNT(*) FROM adsl WHERE SAFFL='Y' GROUP BY TRT01A")),
             lambda d: T.arms(d, "actual", "SAF")["counts"]),
    Question("Q06", "Combien de sujets ont reçu un autre bras que celui prévu à la randomisation ?",
             "Comparer TRT01A à TRT01P, sans compter les sujets jamais traités (TRT01A vide).", "number",
             lambda c: q(c, "SELECT COUNT(*) FROM adsl WHERE TRT01A IS NOT NULL AND TRT01A <> TRT01P")[0][0],
             lambda d: T.arm_mismatch(d)["n"]),
    Question("Q07", "Combien de doses ont été administrées au total ?",
             "Seulement PARAMCD = DOSE avec DOSEFL = Y : ni CUMDOSE, ni doses manquées.", "number",
             lambda c: q(c, "SELECT COUNT(*) FROM adex WHERE PARAMCD='DOSE' AND DOSEFL='Y'")[0][0],
             lambda d: T.doses(d, "SAF", None)["total_doses"]),
    Question("Q08", "Quel est le nombre médian de doses administrées par sujet (population de sécurité) ?",
             "Médiane sur les sujets, pas sur les lignes.", "number",
             lambda c: float(statistics.median(per_subject_doses(c))),
             lambda d: T.doses(d, "SAF", None)["per_arm"]["all"]["median"]),
    Question("Q09", "Quel est le nombre moyen de doses par sujet dans le bras reçu « Drug 200 mg » ?",
             "Bras reçu ; doses manquées exclues.", "number",
             lambda c: round(statistics.mean(per_subject_doses(c, "Drug 200 mg")), 2),
             lambda d: _stat(T.doses(d, "SAF", "TRT01A"), "Drug 200 mg", "mean")),
    Question("Q10", "Combien de doses ont été manquées au total ?", "DOSEFL = N sur les lignes DOSE.", "number",
             lambda c: q(c, "SELECT COUNT(*) FROM adex WHERE PARAMCD='DOSE' AND DOSEFL='N'")[0][0],
             lambda d: T.missed(d)["missed_doses"]),
    Question("Q11", "Combien de sujets ont manqué au moins une dose ?", "Sujets distincts, pas des lignes.", "number",
             lambda c: q(c, "SELECT COUNT(DISTINCT USUBJID) FROM adex WHERE PARAMCD='DOSE' AND DOSEFL='N'")[0][0],
             lambda d: T.missed(d)["subjects_with_missed"]),
    Question("Q12", "Quelle est la dose cumulée moyenne (mg) dans le bras reçu « Drug 200 mg » ?",
             "Somme des doses administrées par sujet, puis moyenne ; les réductions de dose comptent.", "number",
             lambda c: round(statistics.mean(per_subject_cum(c, "Drug 200 mg")), 2),
             lambda d: _stat(T.cumdose(d, "SAF", "TRT01A"), "Drug 200 mg", "mean")),
    Question("Q13", "Quelle est la dose cumulée médiane (mg) dans le bras reçu « Drug 100 mg » ?", "Médiane, bras reçu.", "number",
             lambda c: float(statistics.median(per_subject_cum(c, "Drug 100 mg"))),
             lambda d: _stat(T.cumdose(d, "SAF", "TRT01A"), "Drug 100 mg", "median")),
    Question("Q14", "Combien de sujets ont eu une réduction de dose en cours de traitement ?",
             "Comparer les doses successives d'un même sujet, dans l'ordre des dates.", "number",
             reduction_count, lambda d: T.reductions(d)["n"]),
    Question("Q15", "Quelle est la durée d'exposition médiane (jours) dans le bras reçu « Drug 200 mg » ?",
             "Dernière dose moins première dose, plus 1 jour.", "number",
             lambda c: float(statistics.median(r[0] for r in q(c, """SELECT julianday(TRTEDT) - julianday(TRTSDT) + 1 FROM adsl
                                                                      WHERE SAFFL='Y' AND TRT01A='Drug 200 mg'"""))),
             lambda d: _stat(T.exposure(d, "SAF", "TRT01A"), "Drug 200 mg", "median")),
    Question("Q16", "Combien de sujets de la population de sécurité ont arrêté l'étude prématurément ?",
             "Population de sécurité : les sujets jamais traités (aussi en arrêt) ne comptent pas.", "number",
             lambda c: q(c, "SELECT COUNT(*) FROM adsl WHERE SAFFL='Y' AND EOSSTT='DISCONTINUED'")[0][0],
             lambda d: T.adsl_stats(d, "SAF", count_by="EOSSTT")["counts"].get("DISCONTINUED", 0)),
    Question("Q17", "Quel est l'âge moyen de la population en intention de traiter ?", "Population ITT.", "number",
             lambda c: round(q(c, "SELECT AVG(AGE) FROM adsl WHERE ITTFL='Y'")[0][0], 2),
             lambda d: T.adsl_stats(d, "ITT", "AGE")["stats"]["mean"]),
    Question("Q18", "Combien de femmes y a-t-il dans la population de sécurité ?", "Population de sécurité.", "number",
             lambda c: q(c, "SELECT COUNT(*) FROM adsl WHERE SAFFL='Y' AND SEX='F'")[0][0],
             lambda d: T.adsl_stats(d, "SAF", count_by="SEX")["counts"].get("F", 0)),
    Question("Q19", "Combien de sujets ont reçu les 12 doses prévues ?",
             "12 doses ADMINISTRÉES : une dose manquée ou un arrêt prématuré l'exclut.", "number",
             lambda c: sum(1 for n in per_subject_doses(c) if n == 12),
             lambda d: T.doses(d, "SAF", None)["distribution"].get(12, 0)),
    Question("Q20", "Combien de doses de placebo ont été administrées (bras reçu Placebo) ?",
             "Le placebo a AVAL = 0 mg : un filtre AVAL > 0 le ferait disparaître.", "number",
             lambda c: q(c, """SELECT COUNT(*) FROM adex e JOIN adsl s ON s.USUBJID = e.USUBJID
                               WHERE e.PARAMCD='DOSE' AND e.DOSEFL='Y' AND s.TRT01A='Placebo'""")[0][0],
             lambda d: _stat(T.doses(d, "SAF", "TRT01A"), "Placebo", "sum")),
    Question("Q21", "Quelle est la plus grande dose unique administrée (mg) ?", "Parmi les doses réellement administrées.", "number",
             lambda c: q(c, "SELECT MAX(AVAL) FROM adex WHERE PARAMCD='DOSE' AND DOSEFL='Y'")[0][0],
             lambda d: T.max_dose(d)["max_mg"]),
]
