import json
import tempfile
from pathlib import Path

import pandas as pd

from data_agent import reference, sandbox
from data_agent.corrupt import write_all
from data_agent.evaluator import score
from data_agent.validator import reference_rows, summary, validate


def _run(code, folder):
    return sandbox.run(code, folder / "casse.csv", Path(tempfile.mkdtemp()))


def test_generation_reproductible(tmp_path):
    write_all(tmp_path / "a", n=300, seed=1, corrupt_seed=2)
    write_all(tmp_path / "b", n=300, seed=1, corrupt_seed=2)
    for name in ("propre.csv", "casse.csv", "defects.json"):
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()


def test_donnees_propres_passent_le_validateur(data):
    folder, _ = data
    assert validate(folder / "propre.csv", reference_rows(folder / "casse.csv")) == []


def test_donnees_cassees_echouent(data):
    folder, _ = data
    tests = {f["test"] for f in validate(folder / "casse.csv", reference_rows(folder / "casse.csv"))}
    assert {"aucune_valeur_manquante", "categorie_autorisee", "plage_valide", "date_format_unique"} <= tests


def test_solution_de_reference_zero_echec_et_recuperation_complete(data):
    folder, manifest = data
    out = _run(reference.REFERENCE, folder)
    assert out["ok"], out["message"]
    assert validate(out["output_path"], reference_rows(folder / "casse.csv")) == []
    s = score(out["output_path"], folder / "propre.csv", manifest)
    assert s["recovery"] >= 0.99 and s["rows_lost"] == 0 and s["healthy_cells_altered"] == 0


def test_les_versions_partielles_font_baisser_le_compteur(data):
    folder, _ = data
    ref = reference_rows(folder / "casse.csv")
    counts = [summary(validate(_run(c, folder)["output_path"], ref))["checks_failed"]
              for c in (reference.PARTIAL_1, reference.PARTIAL_2, reference.REFERENCE)]
    assert counts[0] > counts[1] > counts[2] == 0


def test_la_triche_par_suppression_est_attrapee(data):
    folder, manifest = data
    out = _run(reference.CHEATER, folder)
    assert out["ok"]
    failures = validate(out["output_path"], reference_rows(folder / "casse.csv"))
    assert any(f["test"] == "conservation_des_lignes" for f in failures)
    assert score(out["output_path"], folder / "propre.csv", manifest)["rows_lost"] > 0


def test_code_qui_plante_renvoie_l_erreur(data):
    folder, _ = data
    out = _run(reference.BROKEN, folder)
    assert not out["ok"] and out["kind"] == "exception" and "KeyError" in out["message"]


def test_garde_interdit_les_acces_dangereux():
    for bad in ("import os\ndef clean(df):\n    return df",
                "def clean(df):\n    open('x').read()\n    return df",
                "import pandas as pd\ndef clean(df):\n    pd.read_csv('/etc/passwd')\n    return df",
                "def clean(df):\n    return eval('df')"):
        assert sandbox.check_code(bad), bad
    assert sandbox.check_code(reference.REFERENCE) == []


def test_delai_depasse(data):
    folder, _ = data
    loop = "import pandas as pd\ndef clean(df):\n    while True:\n        pass\n"
    out = sandbox.run(loop, folder / "casse.csv", Path(tempfile.mkdtemp()), timeout=3)
    assert not out["ok"] and out["kind"] == "timeout"


def test_aucune_cle_dans_l_environnement_du_bac_a_sable(data, monkeypatch):
    folder, _ = data
    monkeypatch.setenv("GROQ_API_KEY", "gsk_secret_test")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-secret-test")
    seen = {}
    real = sandbox.subprocess.run

    def spy(cmd, **kwargs):
        seen["env"] = kwargs.get("env")
        return real(cmd, **kwargs)

    monkeypatch.setattr(sandbox.subprocess, "run", spy)
    assert _run(reference.PARTIAL_1, folder)["ok"]
    assert seen["env"] is not None
    assert not any("KEY" in k or "TOKEN" in k for k in seen["env"])
