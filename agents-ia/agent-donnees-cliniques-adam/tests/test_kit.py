import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from adam_kit import evaluation as E
from adam_kit import generate
from adam_kit import tools as T
from adam_kit.questions import QUESTIONS, database

ROOT = Path(__file__).parents[1]


@pytest.fixture(scope="session")
def folder(tmp_path_factory):
    return generate.write(tmp_path_factory.mktemp("donnees"))


@pytest.fixture(scope="session")
def data(folder):
    return T.load(folder)


def test_les_donnees_sont_reproductibles(tmp_path):
    a, b = generate.build(), generate.build()
    pd.testing.assert_frame_equal(a[0], b[0])
    pd.testing.assert_frame_equal(a[1], b[1])


def test_les_donnees_versionnees_sont_celles_du_generateur(folder):
    for name in ("adsl.csv", "adex.csv"):
        assert (ROOT / "donnees" / name).read_text(encoding="utf-8") == (folder / name).read_text(encoding="utf-8")


def test_les_outils_donnent_la_bonne_reponse_aux_21_questions(folder):
    report = E.score(E.reference_answers(folder), folder)
    assert len(QUESTIONS) == 21
    assert report["correct"] == report["total"], [r["id"] for r in report["rows"] if not r["ok"]]


# --- les pièges : chaque raccourci naïf donne une réponse FAUSSE, c'est ce que le jeu de questions détecte ---------------

def test_piege_compter_les_lignes_au_lieu_des_doses(data):
    good = T.doses(data, "SAF", None)["total_doses"]
    assert len(data.adex) > good                                       # CUMDOSE et doses manquées gonflent
    assert len(data.adex[data.adex.PARAMCD == "DOSE"]) > good          # les doses manquées gonflent


def test_piege_filtrer_sur_aval_positif_fait_disparaitre_le_placebo(data):
    naive = data.adex[(data.adex.PARAMCD == "DOSE") & (data.adex.AVAL > 0)]
    assert (naive.TRT01A == "Placebo").sum() == 0
    assert T.doses(data, "SAF", "TRT01A")["per_arm"]["Placebo"]["sum"] > 0


def test_piege_bras_planifie_ou_recu(data):
    planned = T.arms(data, "planned", "SAF")["counts"]
    actual = T.arms(data, "actual", "SAF")["counts"]
    assert planned != actual and T.arm_mismatch(data)["n"] > 0


def test_piege_population_itt_ou_securite(data):
    assert T.arms(data, "planned", "ITT")["total"] > T.arms(data, "planned", "SAF")["total"]


def test_la_ligne_cumdose_est_coherente_avec_la_somme_des_doses(data):
    recorded = data.adex[data.adex.PARAMCD == "CUMDOSE"].set_index("USUBJID")["AVAL"]
    computed = T._doses(data).groupby("USUBJID")["AVAL"].sum()
    pd.testing.assert_series_equal(recorded.sort_index(), computed.sort_index(), check_names=False)


# --- la notation ----------------------------------------------------------------------------------------------------

def test_une_mauvaise_reponse_est_detectee(folder):
    answers = E.reference_answers(folder)
    answers["Q07"] = answers["Q07"] + 40            # l'erreur classique : compter les doses manquées en plus
    answers["Q12"] = None                           # pas de réponse
    report = E.score(answers, folder)
    wrong = {r["id"] for r in report["rows"] if not r["ok"]}
    assert wrong == {"Q07", "Q12"} and report["correct"] == 19


def test_tolerance_numerique_et_forme_des_listes_et_dictionnaires(folder):
    truth = E.truth(database(folder))
    assert E.same("number", truth["Q09"] + 0.001, truth["Q09"])
    assert not E.same("number", truth["Q09"] + 1, truth["Q09"])
    assert E.same("list", list(reversed(truth["Q02"])), truth["Q02"])
    assert E.same("mapping", {k.upper(): v for k, v in truth["Q05"].items()}, truth["Q05"])


# --- l'espace de travail exporté ne contient aucune réponse ------------------------------------------------------------

def test_l_espace_exporte_ne_contient_ni_reponses_ni_code_d_evaluation(folder, tmp_path):
    target = E.export_workspace(tmp_path / "ws", folder)
    files = {p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file()}
    assert "src/adam_kit/questions.py" not in files and "src/adam_kit/evaluation.py" not in files
    assert {"CLAUDE.md", "questions.json", "answers.json", "run.py"} <= files
    blob = " ".join(p.read_text(encoding="utf-8", errors="ignore") for p in target.rglob("*.py")) + (target / "questions.json").read_text(encoding="utf-8")
    assert "expected" not in blob and "def solve" not in blob
    out = subprocess.run([sys.executable, "run.py", "tool", "arms", "--kind", "planned", "--population", "ITT"],
                         cwd=target, capture_output=True, text=True, encoding="utf-8", check=True)
    assert json.loads(out.stdout)["total"] == 90


def test_un_outil_refuse_un_argument_invalide(data):
    with pytest.raises(ValueError):
        T.doses(data, "XYZ")
    with pytest.raises(ValueError):
        T.cumdose(data, "SAF", "ARM")
    with pytest.raises(ValueError):
        T.adsl_stats(data, "ITT", "SEX")  # non numérique
