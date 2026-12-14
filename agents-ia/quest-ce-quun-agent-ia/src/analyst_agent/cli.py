"""Ligne de commande : `python -m analyst_agent "ma question"`."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .agent import run_agent
from .db import build_demo_db
from .llm import OpenAICompatibleLLM
from .scenarios import SCENARIOS
from .tools import DataTools


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="analyst_agent", description=__doc__)
    parser.add_argument("question", nargs="?", help="la question à poser")
    parser.add_argument("--live", action="store_true",
                        help="utilise un vrai modèle (Hugging Face, Groq ou Mistral, configuré dans le fichier .env)")
    parser.add_argument("--models", action="store_true",
                        help="liste les modèles utilisables avec votre compte (fournisseur de LLM_PROVIDER)")
    parser.add_argument("--eval", action="store_true", help="lance le jeu d'évaluation (modèle scripté)")
    parser.add_argument("--db", default="data/demo.sqlite", help="chemin de la base de démonstration")
    args = parser.parse_args(argv)

    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")  # accents et « € » sous Windows

    if args.models:
        from .llm import available_models

        try:
            for model_id in available_models():
                print(model_id)
        except (RuntimeError, ValueError) as exc:
            parser.error(str(exc))
        return 0

    if args.eval:
        from .evaluation import evaluate

        db = build_demo_db(Path(args.db)) if not Path(args.db).exists() else Path(args.db)
        report = evaluate(db)
        for c in report["cases"]:
            print(f'{"OK " if c["passed"] else "KO "} {c["goal"]}  ({c["steps"]} étapes)')
        print(f'Score : {report["score"]:.0%}')
        return 0

    if not args.question:
        print("Questions de démonstration (modèle scripté) :")
        for q in SCENARIOS:
            print(f'  python -m analyst_agent "{q}"')
        return 0

    db = build_demo_db(Path(args.db)) if not Path(args.db).exists() else Path(args.db)
    tools = DataTools(db)
    if args.live:
        try:
            model = OpenAICompatibleLLM()
        except (RuntimeError, ValueError) as exc:
            parser.error(f"{exc}  (voir .env.example)")
    elif args.question in SCENARIOS:
        model = SCENARIOS[args.question]()
    else:
        parser.error("hors ligne, seules les questions de démonstration sont connues ; utilisez --live")

    result = run_agent(args.question, model, tools.registry())
    for t in result.trace:
        flag = "ok " if t.ok else "ERR"
        print(f"[{t.step}] {flag} {t.tool}({t.arguments})  {t.ms} ms")
        print(f"      -> {t.output[:140]}")
    print(f"\nRéponse ({result.stopped}) : {result.answer}")
    return 0
