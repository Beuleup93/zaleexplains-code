"""Ligne de commande complète du kit : outils, génération des données, évaluation."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import evaluation as E
from . import generate, toolcli


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in ("tool", "describe"):
        return toolcli.main(argv)
    parser = argparse.ArgumentParser(prog="run.py", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("generate", help="(re)génère les données fictives dans donnees/")
    sub.add_parser("selfcheck", help="vérifie que les outils validés donnent la bonne réponse aux 21 questions")
    ex = sub.add_parser("export-eval", help="prépare un dossier SANS les réponses, où lancer l'assistant à tester")
    ex.add_argument("target", help="dossier à créer (par exemple ../adam-eval)")
    sc = sub.add_parser("score", help="note un fichier de réponses (JSON) contre la vérité")
    sc.add_argument("answers", help="fichier answers.json produit par l'assistant")
    sub.add_parser("tool", help="appeler un outil validé (voir `run.py tool --help`)")
    sub.add_parser("describe", help="liste les jeux de données et le sens des variables")
    args = parser.parse_args(argv)

    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    if args.command == "generate":
        print(f"Données écrites dans {generate.write('donnees')}")
    elif args.command == "selfcheck":
        report = E.score(E.reference_answers())
        E.print_report(report)
        return 0 if report["correct"] == report["total"] else 1
    elif args.command == "export-eval":
        print(f"Dossier prêt : {E.export_workspace(args.target)}")
    elif args.command == "score":
        report = E.score(json.loads(Path(args.answers).read_text(encoding="utf-8")))
        E.print_report(report)
    return 0
