# Agent analyste de données

Code de l'article [Qu'est-ce qu'un agent IA ?](https://beuleup93.github.io/articles/quest-ce-quun-agent-ia/).

Un agent qui répond à des questions en français sur une petite base de données (une boutique en ligne),
en explorant lui-même le schéma puis en écrivant des requêtes SQL. **Aucun framework** : la boucle tient
en une cinquantaine de lignes, pour que chaque mécanisme soit visible.

## Lancer en trois commandes

Python 3.10 ou plus. Rien à installer pour exécuter l'agent ; `pytest` n'est nécessaire que pour les tests.

```bash
python run.py                                       # liste les questions de démonstration
python run.py "Quel mois a eu le plus de commandes ?"
python run.py --eval                                # le jeu d'évaluation
```

Pour lancer les tests :

```bash
python -m venv .venv
# Windows : .venv\Scripts\activate      macOS / Linux : source .venv/bin/activate
pip install -r requirements.txt
pytest
```

## Le « modèle » est scripté par défaut

Sans clé ni réseau, un **modèle scripté** rejoue un scénario écrit à l'avance. Il ne comprend rien :
il sert à exécuter, pour de vrai, la boucle, les outils et les garde-fous, avec le même résultat à chaque fois.
Ce qui est réel : la base, les requêtes SQL, les refus, le journal et les mesures.

Pour brancher un vrai modèle (API de type « chat completions » avec appel d'outils) :

```bash
export LLM_BASE_URL="https://…/v1"   # Windows PowerShell : $env:LLM_BASE_URL = "…"
export LLM_API_KEY="…"
export LLM_MODEL="…"
python run.py --live "Quelle catégorie rapporte le plus de chiffre d'affaires ?"
```

Ne mettez jamais la clé dans un fichier du dépôt.

## Par où commencer la lecture

1. [`src/analyst_agent/agent.py`](src/analyst_agent/agent.py) : **la boucle**. Quatre garde-fous y sont numérotés en commentaires.
2. [`src/analyst_agent/tools.py`](src/analyst_agent/tools.py) : **les outils**, et la sécurité en deux couches (filtre sur la requête + connexion en lecture seule).
3. [`src/analyst_agent/scenarios.py`](src/analyst_agent/scenarios.py) : les quatre scénarios, dont un modèle qui se trompe puis se corrige, et un autre qui tente une suppression.
4. [`tests/`](tests) : la meilleure façon de comprendre ce que chaque pièce promet.
5. [`src/analyst_agent/evaluation.py`](src/analyst_agent/evaluation.py) : le jeu d'évaluation, avec attendus calculés dans la base.
6. [`src/analyst_agent/llm.py`](src/analyst_agent/llm.py) : le modèle scripté et l'adaptateur vers un vrai modèle.

## Ce que montre le projet

| Idée de l'article | Où la voir |
| --- | --- |
| Budget d'étapes | `max_steps` dans `agent.py` ; test `test_budget_d_etapes` |
| Liste blanche d'outils | `tools` passé à `run_agent` ; test `test_outil_inconnu_jamais_execute` |
| L'erreur revient au modèle | `except (ToolError, TypeError)` ; scénario « clients à Lyon » |
| Journal de chaque appel | `AgentResult.trace` ; affiché par la ligne de commande |
| La description ne protège de rien | `run_sql` : filtre + connexion `mode=ro` ; tests d'écritures refusées |
| Sortie bornée (coût du contexte) | `MAX_ROWS` et `render()` dans `tools.py` |
| Évaluer un agent | `evaluation.py` : résultat, trajectoire, sécurité |

## Limites assumées

- Le scénario scripté ne mesure pas l'intelligence d'un modèle : avec `--live`, le même jeu d'évaluation devient un vrai test.
- Un seul appel d'outil par étape, pour garder la boucle lisible.
- SQLite et une base minuscule : on transpose la même structure vers un autre moteur en changeant `_connect`.
