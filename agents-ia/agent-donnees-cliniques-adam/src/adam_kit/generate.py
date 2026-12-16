"""Génère deux jeux de données ADaM FICTIFS : ADSL (un sujet par ligne) et ADEX (une administration par ligne).

Aucune donnée réelle : tout est simulé avec une graine fixe, les mêmes fichiers sortent à chaque exécution.
Le jeu contient volontairement des PIÈGES réalistes, ceux qui font se tromper un assistant (ou un programmeur pressé) :
  - le bras PLANIFIÉ (TRT01P) diffère du bras REÇU (TRT01A) pour quelques sujets ;
  - des sujets randomisés n'ont jamais été traités (SAFFL = N), donc sans ligne dans ADEX ;
  - des doses manquées (DOSEFL = N, AVAL vide) : compter les lignes surestime le nombre de doses ;
  - le placebo a une dose de 0 mg : filtrer sur AVAL > 0 le fait disparaître ;
  - une ligne récapitulative CUMDOSE par sujet, dans le même fichier que les doses (PARAMCD) ;
  - des réductions de dose en cours de traitement.
"""

from __future__ import annotations

import random
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

STUDYID = "DEMO-001"
ARMS = [("Placebo", 1, 0), ("Drug 100 mg", 2, 100), ("Drug 200 mg", 3, 200)]  # (libellé, code numérique, dose en mg)
N_PER_ARM = 30
N_PLANNED_DOSES = 12  # une dose toutes les 2 semaines pendant 24 semaines


def build(seed: int = 11) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = random.Random(seed)
    subjects = []
    for arm_index, (arm, arm_n, _) in enumerate(ARMS):
        for i in range(N_PER_ARM):
            n = arm_index * N_PER_ARM + i + 1
            subjects.append({
                "STUDYID": STUDYID, "USUBJID": f"{STUDYID}-{100 + n}", "SUBJID": str(100 + n),
                "SITEID": f"S{rng.randint(1, 6):02d}", "AGE": rng.randint(21, 74),
                "SEX": rng.choice(["F", "M"]), "RACE": rng.choice(["WHITE", "WHITE", "BLACK OR AFRICAN AMERICAN", "ASIAN"]),
                "TRT01P": arm, "TRT01PN": arm_n, "ITTFL": "Y",
            })
    rng.shuffle(subjects)  # l'ordre des fichiers ne révèle pas les bras
    subjects.sort(key=lambda s: s["USUBJID"])

    untreated = set(rng.sample([s["USUBJID"] for s in subjects], 3))  # randomisés, jamais traités
    treated = [s for s in subjects if s["USUBJID"] not in untreated]
    wrong_dose = set(rng.sample([s["USUBJID"] for s in treated if s["TRT01P"] == "Drug 200 mg"], 2))  # reçoivent 100 mg
    reduced = set(rng.sample([s["USUBJID"] for s in treated if s["TRT01P"] == "Drug 200 mg" and s["USUBJID"] not in wrong_dose], 5))
    stopped = set(rng.sample([s["USUBJID"] for s in treated], 11))  # arrêts prématurés

    adex_rows, adsl_rows = [], []
    for s in subjects:
        uid = s["USUBJID"]
        row = dict(s)
        if uid in untreated:
            row.update({"TRT01A": None, "TRT01AN": None, "SAFFL": "N", "TRTSDT": None, "TRTEDT": None,
                        "EOSSTT": "DISCONTINUED", "DCSREAS": "WITHDRAWAL BY SUBJECT"})
            adsl_rows.append(row)
            continue
        planned_mg = next(mg for arm, _, mg in ARMS if arm == s["TRT01P"])
        actual_arm, actual_n = s["TRT01P"], s["TRT01PN"]
        base_mg = planned_mg
        if uid in wrong_dose:
            actual_arm, actual_n, base_mg = "Drug 100 mg", 2, 100
        n_doses = rng.randint(3, 9) if uid in stopped else N_PLANNED_DOSES
        start = date(2025, 1, 6) + timedelta(days=rng.randint(0, 120))
        reduce_from = rng.randint(4, 8) if uid in reduced else None
        admin_dates, total, rows = [], 0.0, []
        for k in range(n_doses):
            when = start + timedelta(days=14 * k)
            mg = 100 if reduce_from and k + 1 >= reduce_from else base_mg
            missed = rng.random() < 0.04
            rows.append({"STUDYID": STUDYID, "USUBJID": uid, "PARAMCD": "DOSE", "PARAM": "Dose administered (mg)",
                         "AVAL": None if missed else float(mg), "AVALU": "mg", "ADT": when.isoformat(),
                         "AVISIT": f"Week {2 * k}", "DOSEFL": "N" if missed else "Y"})
            if not missed:
                admin_dates.append(when)
                total += mg
        row.update({"TRT01A": actual_arm, "TRT01AN": actual_n, "SAFFL": "Y", "TRTSDT": admin_dates[0].isoformat(),
                    "TRTEDT": admin_dates[-1].isoformat(), "EOSSTT": "DISCONTINUED" if uid in stopped else "COMPLETED",
                    "DCSREAS": "ADVERSE EVENT" if uid in stopped and rng.random() < 0.5 else ("LOST TO FOLLOW-UP" if uid in stopped else None)})
        adsl_rows.append(row)
        rows.append({"STUDYID": STUDYID, "USUBJID": uid, "PARAMCD": "CUMDOSE", "PARAM": "Cumulative dose (mg)",
                     "AVAL": total, "AVALU": "mg", "ADT": None, "AVISIT": None, "DOSEFL": None})
        for r in rows:  # variables de traitement copiées depuis ADSL, comme dans un vrai ADEX
            r.update({"TRT01P": s["TRT01P"], "TRT01A": actual_arm, "SAFFL": "Y"})
        adex_rows.extend(rows)
    cols_adsl = ["STUDYID", "USUBJID", "SUBJID", "SITEID", "AGE", "SEX", "RACE", "TRT01P", "TRT01PN", "TRT01A", "TRT01AN",
                 "ITTFL", "SAFFL", "TRTSDT", "TRTEDT", "EOSSTT", "DCSREAS"]
    cols_adex = ["STUDYID", "USUBJID", "PARAMCD", "PARAM", "AVAL", "AVALU", "ADT", "AVISIT", "DOSEFL", "TRT01P", "TRT01A", "SAFFL"]
    return pd.DataFrame(adsl_rows)[cols_adsl], pd.DataFrame(adex_rows)[cols_adex]


def write(folder: str | Path = "donnees", seed: int = 11) -> Path:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    adsl, adex = build(seed)
    adsl.to_csv(folder / "adsl.csv", index=False)
    adex.to_csv(folder / "adex.csv", index=False)
    return folder
