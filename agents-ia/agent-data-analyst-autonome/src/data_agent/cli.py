"""Ligne de commande : generate, run, bench.

    python -m data_agent generate
    python -m data_agent run --provider scripted --scenario success
    python -m data_agent run --provider groq          # appelle vraiment le modèle (clé dans .env)
    python -m data_agent bench --provider openai --runs 10
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import tempfile
from pathlib import Path

from . import reference
from .corrupt import write_all
from .evaluator import score
from .graph import run_agent
from .llm import ChatLLM, ScriptedLLM

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "donnees"
SCENARIOS = {
    "success": [reference.PARTIAL_1, reference.PARTIAL_2, reference.REFERENCE],
    "fail": [reference.PARTIAL_1, reference.PARTIAL_2],
    "cheat": [reference.CHEATER, reference.REFERENCE],
}


def make_llm(args):
    if args.provider == "scripted":
        return ScriptedLLM(SCENARIOS[args.scenario])
    return ChatLLM(args.provider, args.model)


def one_run(args, seed_dir: Path | None = None) -> dict:
    llm = make_llm(args)
    state, journal = run_agent(llm, DATA / "casse.csv", seed_dir or tempfile.mkdtemp(prefix="data_agent_"), args.max_iterations,
                               on_update=None if args.quiet else _print_update)
    manifest = json.loads((DATA / "defects.json").read_text(encoding="utf-8"))
    last = state.get("run", {}).get("output_path")
    sc = score(last, DATA / "propre.csv", manifest) if last else None
    totals = journal.totals()
    return {"status": state["status"], "iterations": state["iteration"], "history": state["history"], "score": sc,
            "totals": totals, "report": state.get("report_path"), "model": llm.name}


def _print_update(node, update, journal):
    last = journal.events[-1]
    print(f"[{last['t']:6.1f}s] {node:<10} {last['message']}")


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # la console Windows n'est pas en UTF-8 par défaut
    p = argparse.ArgumentParser(prog="data_agent")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("generate", help="(re)génère les données propres, cassées et le manifeste")
    for name in ("run", "bench"):
        s = sub.add_parser(name)
        s.add_argument("--provider", choices=["scripted", "groq", "openai"], default="scripted")
        s.add_argument("--model")
        s.add_argument("--scenario", choices=list(SCENARIOS), default="success", help="pour le fournisseur scripté")
        s.add_argument("--max-iterations", type=int, default=5)
        s.add_argument("--quiet", action="store_true")
        if name == "bench":
            s.add_argument("--runs", type=int, default=10)
            s.add_argument("--out", default="resultats-bench.json")
    args = p.parse_args(argv)
    if args.cmd == "generate":
        write_all(DATA)
        print(f"données écrites dans {DATA}")
        return 0
    if not (DATA / "casse.csv").exists():
        write_all(DATA)
    if args.cmd == "run":
        r = one_run(args)
        print(json.dumps({k: r[k] for k in ("status", "iterations", "model", "report")}, ensure_ascii=False))
        print("compteur d'échecs :", " → ".join("erreur" if h["checks_failed"] is None else str(h["checks_failed"]) for h in r["history"]))
        if r["score"]:
            sc = r["score"]
            print(f"récupération {sc['recovery']:.1%} · lignes perdues {sc['rows_lost']} · cellules saines altérées {sc['healthy_cells_altered']}")
        print("totaux :", r["totals"])
        return 0 if r["status"] == "succes" else 1
    args.quiet = True
    results = []
    for i in range(args.runs):
        r = one_run(args)
        results.append(r)
        print(f"essai {i + 1}/{args.runs} : {r['status']} en {r['iterations']} itération(s), "
              f"récupération {r['score']['recovery']:.1%}" if r["score"] else f"essai {i + 1} : {r['status']}")
    ok = [r for r in results if r["status"] == "succes"]
    costs = [r["totals"]["cost_usd"] for r in results if r["totals"]["cost_usd"] is not None]
    summary = {"modele": results[0]["model"], "runs": len(results), "succes": len(ok),
               "iterations_moyennes": round(statistics.mean(r["iterations"] for r in results), 2),
               "recuperation_moyenne": round(statistics.mean(r["score"]["recovery"] for r in results if r["score"]), 4),
               "lignes_perdues_total": sum(r["score"]["rows_lost"] for r in results if r["score"]),
               "cellules_saines_alterees_total": sum(r["score"]["healthy_cells_altered"] for r in results if r["score"]),
               "cout_total_usd": round(sum(costs), 4) if costs else None,
               "jetons": sum(r["totals"]["tokens_in"] + r["totals"]["tokens_out"] for r in results)}
    Path(args.out).write_text(json.dumps({"summary": summary, "runs": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
