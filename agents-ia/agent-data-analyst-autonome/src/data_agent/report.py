"""Rapport HTML autonome (graphiques intégrés en base64) : ce qui a été trouvé, corrigé, et ce qui reste cassé."""

from __future__ import annotations

import base64
import html
import io
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

BLUE, RED, GREY = "#2563eb", "#dc2626", "#6b7280"


def figure_bytes(fig) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=130)
    plt.close(fig)
    return buf.getvalue()


def _png(fig) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110)
    plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode()


def counter_fig(history: list[dict], first: int | None):
    labels = ["départ"] + [f"essai {h['iteration']}" for h in history]
    values = [first] + [h["checks_failed"] for h in history]
    fig, ax = plt.subplots(figsize=(7, 4))
    xs = range(len(values))
    ax.plot([x for x, v in zip(xs, values) if v is not None], [v for v in values if v is not None], color=BLUE, marker="o")
    for x, v in zip(xs, values):
        if v is None:
            ax.annotate("erreur", (x, 0), color=RED, ha="center", va="bottom")
        else:
            ax.annotate(str(v), (x, v), textcoords="offset points", xytext=(0, 7), ha="center")
    ax.set_xticks(list(xs), labels)
    ax.set_ylabel("tests en échec")
    ax.set_ylim(bottom=0)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    return fig


def distribution_fig(before: pd.DataFrame, after: pd.DataFrame | None):
    fig, axes = plt.subplots(1, 2, figsize=(7, 4))
    for ax, col, title in zip(axes, ["price_eur", "duration_min"], ["Prix (€)", "Durée (min)"]):
        b = pd.to_numeric(before[col], errors="coerce").dropna()
        a = pd.to_numeric(after[col], errors="coerce").dropna() if after is not None and col in after else None
        lo = b.quantile(0.005)
        hi = (a.quantile(0.999) if a is not None and len(a) else b.quantile(0.995))
        bins = np.linspace(lo, hi, 41)  # mêmes classes pour « avant » et « après » : les hauteurs sont comparables
        ax.hist(b.clip(lo, hi), bins=bins, color=RED, alpha=0.5, label="avant")
        if a is not None:
            ax.hist(a.clip(lo, hi), bins=bins, color=BLUE, alpha=0.6, label="après")
        ax.set_title(title)
        ax.legend()
        ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    return fig


def initial_checks(path) -> int:
    from .validator import reference_rows, summary, validate
    return summary(validate(path, reference_rows(path)))["checks_failed"]


def build_report(state: dict, status: str, summary_text: str, journal, llm) -> Path:
    before = pd.read_csv(state["input_csv"])
    last = state.get("run", {}).get("output_path")
    after = pd.read_csv(last) if last and Path(last).exists() else None
    history = state["history"]
    first = initial_checks(state["input_csv"])
    totals = journal.totals()
    ok = status == "succes"
    badge = f'<span class="b {"ok" if ok else "ko"}">{"SUCCÈS : tous les tests passent" if ok else "ÉCHEC : le budget d’essais est épuisé"}</span>'
    rows = "".join(
        f"<tr><td>{h['iteration']}</td><td>{'erreur : ' + html.escape(str(h['error'])) if h['error'] else h['checks_failed']}</td>"
        f"<td>{'' if h['error'] else h['rows_affected']}</td></tr>" for h in history)
    remaining = "".join(f"<li><b>{html.escape(f['test'])}</b> sur <code>{html.escape(f['column'])}</code> : {f['n_rows']} ligne(s), "
                        f"ex. {html.escape(', '.join(f['examples']))}</li>" for f in state.get("failures", []))
    cost = "n/a" if totals["cost_usd"] is None else f"{totals['cost_usd']:.4f} $"
    page = f"""<!doctype html><html lang="fr"><meta charset="utf-8"><title>Rapport de nettoyage</title>
<style>html{{background:#fff;color-scheme:light}}body{{background:#fff;font:15px/1.5 system-ui,sans-serif;max-width:860px;margin:2rem auto;padding:0 1rem;color:#111827}}
.b{{padding:.3rem .7rem;border-radius:.4rem;font-weight:600;color:#fff}}.ok{{background:#16a34a}}.ko{{background:#dc2626}}
table{{border-collapse:collapse}}td,th{{border:1px solid #d1d5db;padding:.3rem .7rem}}pre{{background:#f3f4f6;padding:1rem;overflow:auto;font-size:13px}}
img{{max-width:100%}}</style>
<h1>Rapport de nettoyage</h1>{badge}
<p>Modèle : <code>{html.escape(llm.name)}</code> · {state['iteration']} essai(s) sur {state['max_iterations']} maximum.</p>
<h2>Résumé</h2><p>{html.escape(summary_text)}</p>
<h2>Évolution des échecs de validation</h2>
<img alt="Tests en échec à chaque essai" src="data:image/png;base64,{_png(counter_fig(history, first))}">
<table><tr><th>Essai</th><th>Tests en échec</th><th>Lignes concernées</th></tr>{rows}</table>
{'<h2>Ce qui reste cassé</h2><ul>' + remaining + '</ul>' if remaining else ''}
<h2>Avant / après</h2><img alt="Distributions avant et après" src="data:image/png;base64,{_png(distribution_fig(before, after))}">
<h2>Coût</h2><p>{totals['calls']} appel(s) au modèle · {totals['tokens_in']} jetons en entrée, {totals['tokens_out']} en sortie · coût estimé {cost} · {totals['seconds']} s.</p>
<h2>Code retenu</h2><pre>{html.escape(state['code'])}</pre></html>"""
    path = Path(state["workdir"]) / "rapport.html"
    path.write_text(page, encoding="utf-8")
    return path
