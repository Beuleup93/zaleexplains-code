"""Exécution isolée du code généré par le modèle.

Trois protections, dont AUCUNE n'est une barrière de sécurité complète sans conteneur :
  1. une analyse du code avant exécution (imports autorisés, pas d'accès fichier, pas d'exec ni d'eval) ;
  2. un sous-processus séparé : environnement vide (aucune clé d'API), dossier de travail dédié, délai maximal ;
  3. en option, Docker : `SANDBOX=docker` exécute le même script dans un conteneur SANS RÉSEAU, mémoire et CPU limités.
Le fichier source n'est jamais modifié : le résultat est écrit dans un nouveau fichier du dossier de travail.
"""

from __future__ import annotations

import ast
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ALLOWED_IMPORTS = {"pandas", "numpy", "re", "math", "datetime", "difflib", "unicodedata", "string", "collections",
                   "itertools", "statistics", "functools", "typing", "calendar"}
FORBIDDEN_NAMES = {"open", "exec", "eval", "compile", "__import__", "input", "globals", "locals", "vars", "getattr",
                   "setattr", "delattr", "breakpoint", "exit", "quit", "memoryview"}
FORBIDDEN_ATTRS = {"read_csv", "read_excel", "read_json", "read_parquet", "read_pickle", "read_sql", "read_html", "read_table",
                   "read_fwf", "read_clipboard", "to_csv", "to_excel", "to_json", "to_parquet", "to_pickle", "to_sql",
                   "to_html", "to_clipboard", "to_feather", "system", "popen", "eval", "exec", "load", "save", "savetxt",
                   "loadtxt", "genfromtxt", "fromfile", "tofile", "io", "os", "sys"}

RUNNER = '''\
"""Lancé DANS le sandbox : lit input.csv, appelle clean(df) du code généré, écrit cleaned.csv."""
import sys
sys.path.insert(0, ".")  # le mode isolé (-I) retire le dossier courant du chemin d'import
try:
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (1_500_000_000, 1_500_000_000))
    resource.setrlimit(resource.RLIMIT_CPU, (60, 60))
except Exception:
    pass  # Windows : pas de module resource ; le délai du processus parent reste en place
import pandas as pd
import user_code

df = pd.read_csv("input.csv")
before = len(df)
out = user_code.clean(df.copy())
if not isinstance(out, pd.DataFrame):
    raise TypeError("clean(df) doit renvoyer un DataFrame pandas, pas " + type(out).__name__)
out.to_csv("cleaned.csv", index=False)
print(f"lignes : {before} -> {len(out)} ; colonnes : {list(out.columns)}")
'''


def check_code(code: str) -> list[str]:
    """Liste des problèmes détectés avant exécution (vide si le code est acceptable)."""
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return [f"erreur de syntaxe ligne {exc.lineno} : {exc.msg}"]
    problems: list[str] = []
    has_clean = False
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] not in ALLOWED_IMPORTS:
                    problems.append(f"import interdit : {alias.name} (autorisés : {', '.join(sorted(ALLOWED_IMPORTS))})")
        elif isinstance(node, ast.ImportFrom):
            if (node.module or "").split(".")[0] not in ALLOWED_IMPORTS:
                problems.append(f"import interdit : {node.module} (autorisés : {', '.join(sorted(ALLOWED_IMPORTS))})")
        elif isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:
            problems.append(f"nom interdit : {node.id}")
        elif isinstance(node, ast.Attribute):
            if node.attr in FORBIDDEN_ATTRS or (node.attr.startswith("__") and node.attr.endswith("__")):
                problems.append(f"attribut interdit : .{node.attr} (la lecture et l'écriture de fichiers sont gérées par le sandbox)")
        elif isinstance(node, ast.FunctionDef) and node.name == "clean":
            has_clean = True
    if not has_clean:
        problems.append("la fonction `clean(df)` est introuvable : le code doit définir `def clean(df): ... return df`")
    return sorted(set(problems))


def docker_command(workdir: Path, image: str = "data-agent-sandbox") -> list[str]:
    return ["docker", "run", "--rm", "--network", "none", "--memory", "512m", "--cpus", "1", "--pids-limit", "128",
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--read-only", "--tmpfs", "/tmp", "-v", f"{workdir.resolve()}:/work",
            "-w", "/work", image, "python", "-I", "runner.py"]


def run(code: str, input_csv: str | Path, workdir: str | Path, timeout: int = 30, mode: str | None = None) -> dict[str, Any]:
    """Exécute `code` sur `input_csv`. Renvoie toujours un dictionnaire : ok, kind, message, stdout, seconds, output_path."""
    mode = mode or os.environ.get("SANDBOX", "subprocess")
    workdir = Path(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    result: dict[str, Any] = {"ok": False, "kind": "", "message": "", "stdout": "", "seconds": 0.0, "output_path": None}
    problems = check_code(code)
    if problems:
        return {**result, "kind": "code_refuse", "message": "code refusé avant exécution : " + " ; ".join(problems)}
    shutil.copyfile(input_csv, workdir / "input.csv")
    (workdir / "user_code.py").write_text(code, encoding="utf-8")
    (workdir / "runner.py").write_text(RUNNER, encoding="utf-8")
    (workdir / "cleaned.csv").unlink(missing_ok=True)
    cmd = docker_command(workdir) if mode == "docker" else [sys.executable, "-I", "runner.py"]
    env = {k: os.environ[k] for k in ("SYSTEMROOT", "PATH", "TEMP", "TMP") if k in os.environ}  # aucune clé d'API transmise
    env["PYTHONHASHSEED"] = "0"
    started = time.perf_counter()
    try:
        proc = subprocess.run(cmd, cwd=workdir, env=env, capture_output=True, text=True, encoding="utf-8", timeout=timeout)
    except subprocess.TimeoutExpired:
        return {**result, "kind": "timeout", "message": f"délai de {timeout} s dépassé", "seconds": round(time.perf_counter() - started, 2)}
    except FileNotFoundError as exc:
        return {**result, "kind": "sandbox_indisponible", "message": f"commande introuvable : {exc}"}
    result["seconds"] = round(time.perf_counter() - started, 2)
    result["stdout"] = proc.stdout[-1500:]
    if proc.returncode != 0:
        tail = proc.stderr.strip().splitlines()[-12:]
        return {**result, "kind": "exception", "message": "\n".join(tail)[-1800:]}
    if not (workdir / "cleaned.csv").exists():
        return {**result, "kind": "sans_sortie", "message": "aucun fichier cleaned.csv produit"}
    return {**result, "ok": True, "kind": "ok", "output_path": str(workdir / "cleaned.csv")}
