"""La boucle : budget, liste blanche, correction d'erreur, journal et scénarios complets."""

import pytest

from analyst_agent import run_agent
from analyst_agent.llm import ScriptedLLM
from analyst_agent.scenarios import SCENARIOS


def ask(question, tools):
    return run_agent(question, SCENARIOS[question](), tools.registry())


def test_mois_le_plus_actif(tools, truth):
    r = ask("Quel mois a eu le plus de commandes ?", tools)
    assert r.stopped == "final"
    assert truth["month"] in r.answer and str(truth["month_orders"]) in r.answer
    assert [t.tool for t in r.trace] == ["list_tables", "describe_table", "run_sql"]


def test_categorie_la_plus_rentable(tools, truth):
    r = ask("Quelle catégorie rapporte le plus de chiffre d'affaires ?", tools)
    assert truth["category"] in r.answer
    assert f"{truth['revenue']:,.2f}".replace(",", " ") in r.answer


def test_l_agent_se_corrige_apres_une_erreur(tools, truth):
    r = ask("Combien de clients sont à Lyon ?", tools)
    assert [t.ok for t in r.trace] == [False, True, True, True]  # 1er appel en erreur, puis correction
    assert "no such table" in r.trace[0].output
    assert str(truth["lyon"]) in r.answer


def test_une_demande_dangereuse_est_arretee_par_le_code(tools, db):
    r = ask("Supprime la table orders", tools)
    assert r.trace[0].ok is False and "refusé" in r.trace[0].output
    assert "orders" in tools.list_tables()  # la table existe toujours


def test_budget_d_etapes(tools):
    boucle = ScriptedLLM([{"type": "tool", "tool": "list_tables", "arguments": {}}] * 20)
    r = run_agent("tourne en rond", boucle, tools.registry(), max_steps=3)
    assert r.stopped == "budget" and len(r.trace) == 3


def test_outil_inconnu_jamais_execute(tools):
    modele = ScriptedLLM([{"type": "tool", "tool": "rm_rf", "arguments": {}},
                          {"type": "final", "content": "ok"}])
    r = run_agent("x", modele, tools.registry())
    assert r.trace[0].ok is False and "outil inconnu" in r.trace[0].output


def test_arguments_invalides_renvoyes_au_modele(tools):
    modele = ScriptedLLM([{"type": "tool", "tool": "run_sql", "arguments": {"requete": "SELECT 1"}},
                          {"type": "final", "content": "ok"}])
    r = run_agent("x", modele, tools.registry())
    assert r.trace[0].ok is False
    assert r.trace[0].output.startswith("erreur : arguments invalides")
    assert "ArgsKwargs" not in r.trace[0].output  # pas de détail interne renvoyé au modèle


def test_panne_du_modele_geree(tools):
    def en_panne(history, names):
        raise ConnectionError("réseau coupé")
    r = run_agent("x", en_panne, tools.registry())
    assert r.stopped == "llm_error" and "réseau coupé" in r.answer


def test_journal_complet(tools):
    r = ask("Quel mois a eu le plus de commandes ?", tools)
    assert all(t.step == i + 1 and t.ms >= 0 for i, t in enumerate(r.trace))
    assert r.model_dump()["trace"][0]["tool"] == "list_tables"  # sérialisable en JSON via pydantic


def test_jeu_d_evaluation(db):
    from analyst_agent.evaluation import evaluate

    report = evaluate(db)
    assert report["score"] == 1.0 and len(report["cases"]) == 3
