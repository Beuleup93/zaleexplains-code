"""Mesurer un assistant : on lui pose les questions, on compare ses réponses à la vérité, question par question."""

from __future__ import annotations

import json
import shutil
import sqlite3
from pathlib import Path
from typing import Any

from . import tools as T
from .questions import QUESTIONS, Question, database

HERE = Path(__file__).parent


def _norm(text: Any) -> str:
    return str(text).strip().lower()


def same(kind: str, given: Any, truth: Any) -> bool:
    """Tolérance : 0,5 % (au moins 0,01) pour un nombre ; ensemble pour une liste ; terme à terme pour un dictionnaire."""
    try:
        if kind == "number":
            g, t = float(given), float(truth)
            return abs(g - t) <= max(0.01, 0.005 * abs(t))
        if kind == "list":
            return {_norm(x) for x in given} == {_norm(x) for x in truth}
        if kind == "mapping":
            return {_norm(k): float(v) for k, v in given.items()} == {_norm(k): float(v) for k, v in truth.items()}
    except (TypeError, ValueError, AttributeError):
        return False
    raise ValueError(f"type de question inconnu : {kind}")


def truth(con: sqlite3.Connection) -> dict[str, Any]:
    return {q.id: q.expected(con) for q in QUESTIONS}


def score(answers: dict[str, Any], folder: str | Path = "donnees") -> dict[str, Any]:
    """Compare des réponses (id de question -> valeur) à la vérité. Une question sans réponse compte comme fausse."""
    con = database(folder)
    expected = truth(con)
    rows = []
    for q in QUESTIONS:
        given = answers.get(q.id)
        ok = given is not None and same(q.kind, given, expected[q.id])
        rows.append({"id": q.id, "question": q.text, "ok": ok, "given": given, "expected": expected[q.id], "pitfall": q.pitfall})
    return {"correct": sum(r["ok"] for r in rows), "total": len(rows), "rows": rows}


def reference_answers(folder: str | Path = "donnees") -> dict[str, Any]:
    """Les réponses que donnent les outils validés : elles doivent toutes être justes."""
    data = T.load(folder)
    return {q.id: q.solve(data) for q in QUESTIONS}


def export_workspace(target: str | Path, folder: str | Path = "donnees") -> Path:
    """Prépare un dossier SANS les réponses ni le code d'évaluation : c'est là qu'on lance l'assistant à tester.

    S'il pouvait lire `questions.py`, il copierait les vérités au lieu de calculer : la mesure n'aurait aucun sens.
    """
    target = Path(target)
    (target / "src" / "adam_kit").mkdir(parents=True, exist_ok=True)
    shutil.copytree(folder, target / "donnees", dirs_exist_ok=True)
    for name in ("__init__.py", "tools.py", "metadata.py", "toolcli.py"):
        shutil.copy(HERE / name, target / "src" / "adam_kit" / name)
    shutil.copy(HERE.parents[1] / "CLAUDE.md", target / "CLAUDE.md")
    (target / "run.py").write_text(
        '"""Lanceur des outils : `python run.py tool doses --population SAF --by TRT01A`."""\n'
        "import sys\nfrom pathlib import Path\n\nsys.path.insert(0, str(Path(__file__).parent / \"src\"))\n\n"
        "from adam_kit.toolcli import main  # noqa: E402\n\nsys.exit(main())\n", encoding="utf-8")
    (target / "questions.json").write_text(
        json.dumps([{"id": q.id, "question": q.text, "kind": q.kind} for q in QUESTIONS], ensure_ascii=False, indent=2),
        encoding="utf-8")
    (target / "answers.json").write_text(json.dumps({q.id: None for q in QUESTIONS}, indent=2), encoding="utf-8")
    return target


def print_report(report: dict[str, Any]) -> None:
    for r in report["rows"]:
        print(f'{"OK " if r["ok"] else "KO "} {r["id"]}  {r["question"]}')
        if not r["ok"]:
            print(f'      donné : {r["given"]}   attendu : {r["expected"]}\n      piège : {r["pitfall"]}')
    print(f'\nScore : {report["correct"]} / {report["total"]}')
