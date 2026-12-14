# Agent analyste de données

Code de l'article [Qu'est-ce qu'un agent IA ?](https://beuleup93.github.io/articles/quest-ce-quun-agent-ia/).

Un agent qui répond à des questions en français sur une petite base de données (une boutique en ligne),
en explorant lui-même le schéma puis en écrivant des requêtes SQL. **Aucun framework** : la boucle tient
en une cinquantaine de lignes, pour que chaque mécanisme soit visible.

## Lancer le projet

Python 3.10 ou plus. Les dépendances sont peu nombreuses (`pydantic`, `python-dotenv`), versions figées dans `requirements.txt`.

```bash
python -m venv .venv
# Windows : .venv\Scripts\activate      macOS / Linux : source .venv/bin/activate
pip install -r requirements.txt

python run.py                                       # liste les questions de démonstration
python run.py "Quel mois a eu le plus de commandes ?"
python run.py --eval                                # le jeu d'évaluation
pytest                                              # les 33 tests
streamlit run streamlit_app.py                      # l'interface de chat
```

## L'interface de chat

```bash
streamlit run streamlit_app.py
```

Une application de chat dans le navigateur : on pose une question en français, on voit l'agent travailler **étape par étape** (outil appelé, requête SQL, résultat), puis la réponse, un graphique et le tableau.

- **Démonstration** (par défaut) : le modèle scripté répond aux questions proposées, sans clé ni réseau.
- **Vrai modèle** : choisissez Hugging Face, Groq ou Mistral dans le menu de gauche (clé dans `.env`) et posez **n'importe quelle question**. Chaque question envoie une ou plusieurs requêtes au fournisseur choisi, dans la limite de son offre gratuite.

L'interface réutilise exactement la même boucle, les mêmes outils et les mêmes garde-fous que la ligne de commande (`run_agent` avec le rappel `on_step`).

## Le notebook : l'exécution pas à pas

[`notebooks/01_agent_pas_a_pas.ipynb`](notebooks/01_agent_pas_a_pas.ipynb) déroule tout le projet **une brique à la fois**, avec des explications en français avant chaque cellule : la base, les outils, les garde-fous, la boucle déroulée à la main, les trois scénarios, l'évaluation, puis le branchement sur un vrai modèle. C'est le meilleur point de départ pour comprendre.

Ouvrez-le dans VS Code (extension Jupyter) ou avec `jupyter lab`, choisissez l'environnement `.venv` comme noyau, puis exécutez les cellules dans l'ordre. Les sorties enregistrées permettent aussi de le lire sans rien exécuter.

## Le « modèle » est scripté par défaut

Sans clé ni réseau, un **modèle scripté** rejoue un scénario écrit à l'avance. Il ne comprend rien :
il sert à exécuter, pour de vrai, la boucle, les outils et les garde-fous, avec le même résultat à chaque fois.
Ce qui est réel : la base, les requêtes SQL, les refus, le journal et les mesures.

Pour brancher un vrai modèle, **Hugging Face**, **Groq** ou **Mistral** (trois offres gratuites) (API « chat completions » avec appel d'outils) :

1. copiez `.env.example` en `.env` ;
2. renseignez `LLM_PROVIDER` (`huggingface`, `groq` ou `mistral`) et la clé correspondante (`HUGGINGFACEHUB_API_TOKEN`, `GROQ_API_KEY` ou `MISTRAL_API_KEY`) ;
3. **vérifiez quels modèles votre compte peut appeler** (la liste dépend de votre compte et des fournisseurs activés) :
   ```bash
   python run.py --models          # PowerShell : $env:LLM_PROVIDER="huggingface"; python run.py --models
   ```
   puis mettez le modèle choisi dans `HUGGINGFACE_MODEL`, `GROQ_MODEL` ou `MISTRAL_MODEL` (le nom seul : `GROQ_MODEL=openai/gpt-oss-120b`). Sur Hugging Face, activez d'abord au moins un fournisseur sur <https://huggingface.co/settings/inference-providers> ;
4. lancez `python run.py --live "Quelle catégorie rapporte le plus de chiffre d'affaires ?"`.

**Hugging Face** : les « Inference Providers » ne donnent qu'un petit crédit gratuit mensuel. Une fois épuisé, l'API répond **HTTP 402** (« Purchase pre-paid credits… ») : il faut acheter des crédits ou prendre l'abonnement PRO. Pour rester gratuit, utilisez **Groq** ; l'agent fonctionne à l'identique avec les trois fournisseurs.

Les offres gratuites ont des **limites de requêtes** : si vous en atteignez une, l'agent s'arrête proprement (`stopped = "llm_error"`) au lieu de planter ; attendez un peu et relancez. Chaque fournisseur a un **modèle par défaut** (`mistral-large-latest`, `zai-org/GLM-4.6`, `openai/gpt-oss-120b`), modifiable avec `MISTRAL_MODEL`, `HUGGINGFACE_MODEL` ou `GROQ_MODEL`. Le modèle **doit gérer l'appel d'outils** : les modèles « raisonneurs » comme DeepSeek-R1 y sont parfois peu fiables, et un petit modèle (8 milliards de paramètres) se trompe plus souvent sur les enchaînements. **Votre compte n'a pas forcément accès à tous les modèles** (certains sont réservés à des offres payantes) : `python run.py --models` liste ceux que le fournisseur de `LLM_PROVIDER` vous autorise. Comparer les modèles avec `python run.py --eval` est précisément l'intérêt du jeu d'évaluation. Le fichier `.env` n'est jamais versionné ; ne mettez jamais une clé ailleurs. Un vrai modèle est non déterministe : il peut répondre autrement que le scénario, c'est précisément ce que le budget d'étapes, les garde-fous et l'évaluation sont là pour encadrer.

## Par où commencer la lecture

0. [`notebooks/01_agent_pas_a_pas.ipynb`](notebooks/01_agent_pas_a_pas.ipynb) : le tout, pas à pas. Puis [`streamlit_app.py`](streamlit_app.py) pour voir l'agent travailler dans une interface.
1. [`src/analyst_agent/agent.py`](src/analyst_agent/agent.py) : **la boucle**. Quatre garde-fous y sont numérotés en commentaires.
2. [`src/analyst_agent/tools.py`](src/analyst_agent/tools.py) : **les outils**, et la sécurité en deux couches (filtre sur la requête + connexion en lecture seule).
3. [`src/analyst_agent/scenarios.py`](src/analyst_agent/scenarios.py) : les quatre scénarios, dont un modèle qui se trompe puis se corrige, et un autre qui tente une suppression.
4. [`tests/`](tests) : la meilleure façon de comprendre ce que chaque pièce promet.
5. [`src/analyst_agent/evaluation.py`](src/analyst_agent/evaluation.py) : le jeu d'évaluation, avec attendus calculés dans la base.
6. [`src/analyst_agent/llm.py`](src/analyst_agent/llm.py) : le modèle scripté et l'adaptateur vers Hugging Face / Groq / Mistral.

## Ce que montre le projet

| Idée de l'article | Où la voir |
| --- | --- |
| Budget d'étapes | `max_steps` dans `agent.py` ; test `test_budget_d_etapes` |
| Liste blanche d'outils | `tools` passé à `run_agent` ; test `test_outil_inconnu_jamais_execute` |
| L'erreur revient au modèle | `except ToolError / ValidationError` ; scénario « clients à Lyon » |
| Validation avec pydantic | `AgentResult`, `TraceEntry`, `@validate_call` sur les outils, schémas des paramètres générés |
| Journal de chaque appel | `AgentResult.trace` ; affiché par la ligne de commande |
| La description ne protège de rien | `run_sql` : filtre + connexion `mode=ro` ; tests d'écritures refusées |
| Sortie bornée (coût du contexte) | `MAX_ROWS` et `render()` dans `tools.py` |
| Évaluer un agent | `evaluation.py` : résultat, trajectoire, sécurité |

## Limites assumées

- Le scénario scripté ne mesure pas l'intelligence d'un modèle : avec `--live`, le même jeu d'évaluation devient un vrai test.
- Un seul appel d'outil par étape, pour garder la boucle lisible.
- SQLite et une base minuscule : on transpose la même structure vers un autre moteur en changeant `_connect`.
