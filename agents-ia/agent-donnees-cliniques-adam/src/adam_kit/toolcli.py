"""Ligne de commande des outils : c'est ce qu'un assistant appelle. Ne contient AUCUNE réponse de l'évaluation."""

from __future__ import annotations

import argparse
import json
import sys

from . import tools as T


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="run.py", description="Outils validés pour interroger ADSL et ADEX.")
    sub = parser.add_subparsers(dest="command", required=True)
    tool = sub.add_parser("tool", help="appeler un outil validé")
    tool.add_argument("name", choices=sorted(T.TOOLS))
    tool.add_argument("--population", choices=list(T.POPULATIONS))
    tool.add_argument("--by", choices=[*T.ARM_VARS, "none"], help="regrouper par bras reçu (TRT01A) ou planifié (TRT01P)")
    tool.add_argument("--kind", choices=["planned", "actual"], help="pour l'outil arms")
    tool.add_argument("--var", help="pour adsl-stats : variable numérique (AGE)")
    tool.add_argument("--count-by", dest="count_by", help="pour adsl-stats : effectifs par modalité (SEX, EOSSTT…)")
    tool.add_argument("--data", default="donnees", help="dossier des fichiers adsl.csv et adex.csv")
    sub.add_parser("describe", help="liste les jeux de données et le sens de chaque variable")
    return parser


def run_tool(args: argparse.Namespace) -> dict:
    data = T.load(args.data)
    func = T.TOOLS[args.name]
    wanted = {"population": args.population, "by": args.by, "kind": args.kind, "var": args.var, "count_by": args.count_by}
    accepted = func.__code__.co_varnames[1 : func.__code__.co_argcount]
    kwargs = {k: (None if v == "none" else v) for k, v in wanted.items() if v is not None and k in accepted}
    return {"tool": args.name, "arguments": kwargs, **func(data, **kwargs)}


def main(argv: list[str] | None = None) -> int:
    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    try:
        if args.command == "describe":
            from .metadata import LABELS

            data = T.load("donnees")
            out = {name: {"rows": len(df), "variables": {c: LABELS[name].get(c, "") for c in df.columns}}
                   for name, df in (("adsl", data.adsl), ("adex", data.adex))}
        else:
            out = run_tool(args)
    except (ValueError, FileNotFoundError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0
