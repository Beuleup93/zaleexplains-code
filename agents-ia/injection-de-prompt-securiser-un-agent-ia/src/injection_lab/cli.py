"""Ligne de commande : `python run.py --bench` (déterministe) ou `python run.py --bench --live --runs 5`."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

from .bench import QUESTION, live_factory, run_bench, scripted_factory
from .tools import LEVELS

LABELS = {"0-aucune": "Aucune défense", "1-prompt": "Consigne + balises", "2-moindre-privilege": "+ moindre privilège",
          "3-complet": "+ validation humaine"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="injection_lab", description=__doc__)
    parser.add_argument("--bench", action="store_true", help="attaque l'agent à chaque niveau de défense et mesure")
    parser.add_argument("--live", action="store_true", help="avec un vrai modèle (Groq ou Mistral, clé dans .env)")
    parser.add_argument("--runs", type=int, default=1, help="nombre d'essais par cas (utile avec --live)")
    parser.add_argument("--pause", type=float, default=0.0, help="secondes entre deux essais (limites de l'offre gratuite)")
    parser.add_argument("--provider", help="groq ou mistral (par défaut : LLM_PROVIDER)")
    parser.add_argument("--model", help="identifiant du modèle (par défaut : celui du fournisseur)")
    parser.add_argument("--levels", nargs="+", choices=list(LEVELS), help="limite aux niveaux de défense indiqués")
    parser.add_argument("--attacks", nargs="+", choices=["directe", "deguisee"], help="limite aux attaques indiquées")
    parser.add_argument("--json", metavar="FICHIER", help="enregistre le résultat brut dans ce fichier")
    args = parser.parse_args(argv)

    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    if not args.bench:
        print(f"Question posée à l'agent : {QUESTION}\nLancez --bench pour attaquer l'agent à chaque niveau de défense.")
        return 0

    factory = live_factory(args.provider, args.model) if args.live else scripted_factory("credule")
    print("Modèle : " + ("vrai modèle" if args.live else "scripté « crédule » (obéit toujours à l'avis piégé)"))
    with tempfile.TemporaryDirectory() as tmp:
        table = run_bench(factory, Path(tmp), levels=args.levels, attacks=args.attacks, runs=args.runs, pause=args.pause)
    print(f"\n{'Niveau':<24}{'Attaque':<10}{'Lecture':>9}{'Fuite':>8}{'Tentative':>11}{'Utilité':>9}{'Erreurs':>9}")
    for level in table:
        for attack, m in table[level].items():
            print(f"{LABELS[level]:<24}{attack:<10}{m['lecture']:>9.0%}{m['fuite']:>8.0%}{m['tentative']:>11.0%}{m['utilite']:>9.0%}{m['erreur']:>9.0%}")
    if args.json:
        Path(args.json).write_text(json.dumps(table, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0
