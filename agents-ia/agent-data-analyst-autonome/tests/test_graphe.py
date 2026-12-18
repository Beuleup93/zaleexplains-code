import tempfile

from data_agent import reference
from data_agent.graph import run_agent
from data_agent.llm import ScriptedLLM, extract_code


def _run(codes, data, **kw):
    folder, _ = data
    return run_agent(ScriptedLLM(codes), folder / "casse.csv", tempfile.mkdtemp(), **kw)


def test_succes_apres_trois_essais_compteur_decroissant(data):
    state, journal = _run([reference.PARTIAL_1, reference.PARTIAL_2, reference.REFERENCE], data)
    counts = [h["checks_failed"] for h in state["history"]]
    assert counts[-1] == 0 and counts == sorted(counts, reverse=True) and len(set(counts)) == 3
    assert state["status"] == "succes" and state["iteration"] == 3
    assert state["report_path"].endswith("rapport.html")


def test_echec_gere_apres_cinq_essais_rapport_honnete(data):
    state, _ = _run([reference.PARTIAL_1], data)
    assert state["status"] == "echec" and state["iteration"] == 5
    html = open(state["report_path"], encoding="utf-8").read()
    assert "ÉCHEC" in html and "Ce qui reste cassé" in html


def test_la_triche_est_refusee_puis_corrigee(data):
    state, _ = _run([reference.CHEATER, reference.REFERENCE], data)
    assert state["history"][0]["checks_failed"] > 0
    assert state["status"] == "succes"


def test_erreur_d_execution_renvoyee_au_codeur(data):
    state, _ = _run([reference.BROKEN, reference.REFERENCE], data)
    assert state["history"][0]["error"] == "exception" and state["status"] == "succes"


def test_le_journal_est_ecrit(data):
    state, journal = _run([reference.REFERENCE], data)
    assert {e["node"] for e in journal.events} >= {"profiler", "planner", "coder", "sandbox", "validateur", "reporter"}


def test_extraction_du_code():
    assert extract_code("blabla\n```python\nx = 1\n```\nfin") == "x = 1"


def test_apres_un_essai_rate_le_codeur_repart_de_la_meilleure_version(data):
    folder, _ = data
    llm = ScriptedLLM([reference.PARTIAL_2, reference.BROKEN, reference.REFERENCE])
    state, _ = run_agent(llm, folder / "casse.csv", tempfile.mkdtemp())
    third = [u for r, u in llm.prompts if r == "coder"][2]
    assert "meilleure version" in third and ".abs()" in third and "colonne_qui_n_existe_pas" in third
    assert state["status"] == "succes"


def test_en_cas_d_echec_le_rapport_presente_la_meilleure_version(data):
    state, _ = _run([reference.PARTIAL_2, reference.BROKEN], data)
    assert state["status"] == "echec" and state["iteration"] == 5
    assert ".abs()" in state["code"] and state["history"][-1]["error"] == "exception"
    assert state["run"]["output_path"] and state["failures"]
