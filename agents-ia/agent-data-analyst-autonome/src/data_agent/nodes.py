"""Les six nœuds du graphe. Quatre utilisent un modèle de langage ; le validateur et le bac à sable sont du code pur."""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path
from typing import Any, TypedDict

from . import sandbox
from .contract import CONTRACT
from .journal import Journal
from .llm import LLM, extract_code, extract_json
from .profiler import profile
from .validator import reference_rows, summary, validate


class State(TypedDict, total=False):
    input_csv: str
    workdir: str
    max_iterations: int
    profile: dict
    diagnostic: dict
    plan: str
    code: str
    iteration: int
    run: dict
    failures: list
    history: list
    final_csv: str
    status: str
    report_path: str
    summary_text: str
    best: dict


CONTRACT_TEXT = json.dumps(CONTRACT, ensure_ascii=False, indent=1)

CODER_SYSTEM = """Tu es un ingénieur data. Tu écris UNE fonction Python `clean(df)` qui reçoit le DataFrame pandas lu avec
pd.read_csv par défaut (donc des dates en texte, des nombres parfois en texte) et renvoie le DataFrame nettoyé.
Règles impératives :
- Réponds avec un seul bloc ```python```, sans explication.
- Imports autorisés : pandas, numpy, re, math, datetime, difflib, unicodedata, string, collections, itertools, statistics, functools, typing, calendar.
- Interdits : open, exec, eval, getattr, os, sys, io, tout read_* / to_*, tout attribut commençant par __.
- Ne supprime JAMAIS une ligne autre qu'un doublon exact : une ligne imparfaite se corrige, elle ne s'efface pas
  (au moins 95 % des lignes uniques doivent rester).
- Une valeur perdue (prix nul, âge manquant, distance manquante) s'estime à partir des autres colonnes ; une valeur
  aberrante s'explique (un facteur 100, un signe inversé) avant d'être corrigée.
- Les dates sont au format AAAA-MM-JJ ; un texte du type 03/04/2024 est jour/mois/année (usage français).
- Le résultat respecte exactement le contrat de données fourni."""


def build_nodes(llm: LLM, journal: Journal, timeout: int = 30):
    def call(node: str, role: str, system: str, user: str) -> str:
        reply = llm.complete(role, system, user)
        journal.add(node, f"appel au modèle ({llm.name})", tokens_in=reply.tokens_in, tokens_out=reply.tokens_out,
                    cost_usd=llm.cost(reply.tokens_in, reply.tokens_out), seconds=reply.seconds)
        return reply.text

    def profiler(state: State) -> State:
        facts = profile(state["input_csv"])
        text = call("profiler", "profiler",
                    "Tu analyses un fichier CSV pour préparer son nettoyage. Réponds en JSON : "
                    '{"resume": "...", "problemes": [{"colonne": "...", "symptome": "...", "hypothese": "..."}]}.',
                    f"Contrat de données :\n{CONTRACT_TEXT}\n\nMesures sur le fichier :\n{json.dumps(facts, ensure_ascii=False)}")
        diagnostic = extract_json(text)
        journal.add("profiler", f"{facts['lignes']} lignes, {len(diagnostic.get('problemes', []))} problème(s) décrit(s)")
        return {"profile": facts, "diagnostic": diagnostic, "iteration": 0, "history": []}

    def planner(state: State) -> State:
        plan = call("planner", "planner",
                    "Tu planifies le nettoyage d'un fichier. Donne un plan numéroté, court, une étape par problème, "
                    "avec pour chaque étape la règle de correction (pas de code).",
                    f"Contrat :\n{CONTRACT_TEXT}\n\nDiagnostic :\n{json.dumps(state['diagnostic'], ensure_ascii=False)}\n\n"
                    f"Mesures :\n{json.dumps(state['profile'], ensure_ascii=False)}")
        journal.add("planner", "plan établi")
        return {"plan": plan}

    def coder(state: State) -> State:
        i = state["iteration"] + 1
        parts = [f"Contrat :\n{CONTRACT_TEXT}", f"Mesures sur le fichier :\n{json.dumps(state['profile'], ensure_ascii=False)}",
                 f"Plan :\n{state['plan']}"]
        best = state.get("best")
        if best:
            # on repart de la MEILLEURE version, pas de la dernière : un essai raté ne doit pas faire perdre le terrain gagné
            parts.append(f"Ta meilleure version jusqu'ici (essai {best['iteration']}, {best['checks']} test(s) en échec) :\n```python\n{best['code']}\n```")
            parts.append("Il reste ces échecs à corriger sans casser le reste :\n" + json.dumps(best["failures"], ensure_ascii=False))
            if state["iteration"] > best["iteration"]:
                run = state["run"]
                what = (f"a échoué à l'exécution ({run.get('kind')}) : {run.get('message')}" if not run.get("ok")
                        else f"était moins bon ({state['history'][-1]['checks_failed']} test(s) en échec)")
                parts.append(f"Ton essai suivant (essai {state['iteration']}) {what}. Ne répète pas cette erreur.")
        elif state.get("code"):
            run = state["run"]
            parts.append(f"Ton code précédent :\n```python\n{state['code']}\n```")
            parts.append(f"Il a échoué à l'exécution ({run.get('kind')}) :\n{run.get('message')}")
        text = call("coder", "coder", CODER_SYSTEM, "\n\n".join(parts))
        code = extract_code(text)
        journal.add("coder", f"tentative {i} : {len(code.splitlines())} lignes de code")
        return {"code": code, "iteration": i}

    def sandbox_node(state: State) -> State:
        work = Path(state["workdir"]) / f"iter{state['iteration']}"
        run = sandbox.run(state["code"], state["input_csv"], work, timeout=timeout)
        journal.add("sandbox", "exécution réussie" if run["ok"] else f"échec : {run['kind']}", seconds=run["seconds"],
                    **({"error": run["message"][-400:]} if not run["ok"] else {}))
        return {"run": run}

    def validator(state: State) -> State:
        run, history = state["run"], list(state["history"])
        if not run["ok"]:
            failures: list = []
            history.append({"iteration": state["iteration"], "checks_failed": None, "rows_affected": None, "error": run["kind"]})
            journal.add("validateur", f"tentative {state['iteration']} : code non exécutable ({run['kind']})")
            return {"failures": failures, "history": history, "status": "continue"}
        failures = validate(run["output_path"], reference_rows(state["input_csv"]))
        s = summary(failures)
        history.append({"iteration": state["iteration"], **s, "error": None})
        journal.add("validateur", f"tentative {state['iteration']} : {s['checks_failed']} test(s) en échec", failures=failures, **s)
        best = state.get("best")
        if best is None or s["checks_failed"] < best["checks"]:
            best = {"iteration": state["iteration"], "checks": s["checks_failed"], "code": state["code"], "failures": failures,
                    "output_path": run["output_path"]}
        if not failures:
            return {"failures": failures, "history": history, "status": "succes", "final_csv": run["output_path"], "best": best}
        return {"failures": failures, "history": history, "status": "continue", "best": best}

    def reporter(state: State) -> State:
        from .report import build_report
        status = state["status"] if state["status"] == "succes" else "echec"
        extra: dict[str, Any] = {}
        best = state.get("best")
        if status == "echec" and best:  # on présente la meilleure version obtenue, pas la dernière
            extra = {"code": best["code"], "failures": best["failures"], "run": {"ok": True, "output_path": best["output_path"]}}
            state = {**state, **extra}
        text = call("reporter", "reporter",
                    "Tu rédiges, en français et en 5 phrases maximum, le résumé d'un nettoyage de données pour un lecteur non "
                    "technique. Appuie-toi UNIQUEMENT sur les chiffres fournis ; si le statut est « echec », dis-le franchement "
                    "et liste ce qui reste cassé. Dans l'historique, « checks_failed » est le nombre de règles encore non respectées et « rows_affected » le nombre de lignes qui violent encore une règle : ce ne sont PAS des lignes modifiées.",
                    json.dumps({"statut": status, "historique": state["history"], "echecs_restants": state["failures"],
                                "plan": state["plan"]}, ensure_ascii=False))
        path = build_report(state, status, text, journal, llm)
        journal.add("reporter", f"rapport écrit : {path.name}")
        return {"status": status, "report_path": str(path), "summary_text": text, **extra}

    return {"profiler": profiler, "planner": planner, "coder": coder, "sandbox": sandbox_node, "validateur": validator, "reporter": reporter}
