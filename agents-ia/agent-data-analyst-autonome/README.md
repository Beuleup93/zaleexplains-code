# Agent data analyst autonome

Un agent reçoit un CSV cassé (dates en trois formats, prix négatifs, doublons, catégories incohérentes, valeurs aberrantes ou
manquantes), écrit du code Python pour le nettoyer, l'exécute dans un bac à sable, et **recommence tant qu'un validateur
écrit en code (jamais un modèle) trouve des échecs**, dans la limite de 5 essais. Le résultat est un CSV propre et un rapport
HTML, ou, si l'agent n'y arrive pas, un rapport qui dit franchement ce qui reste cassé.

## Le circuit (LangGraph)

```
profiler → planner → coder → sandbox → validateur ─┬─ échecs et essais restants ─→ coder
                                                   └─ tout vert, ou 5 essais    ─→ reporter
```

| Nœud | Rôle | Modèle ? |
|---|---|---|
| profiler | mesure le fichier (manquants, formats, plages) puis le modèle rédige un diagnostic | oui |
| planner | plan de correction numéroté | oui |
| coder | écrit `clean(df)` ; aux essais suivants il reçoit son code et les échecs précis | oui |
| sandbox | analyse statique du code, puis exécution isolée (sous-processus ou Docker) | non |
| validateur | applique le contrat de données ; renvoie les tests en échec | non |
| reporter | graphiques avant/après, tableau des essais, résumé, coût | oui (résumé) |

Le validateur et le score sont séparés : le validateur ne connaît que le **contrat** (`contract.py`) ; le score
(`evaluator.py`) compare au fichier propre d'origine, que l'agent ne voit jamais.

## Lancer

```bash
python -m venv .venv && .venv/Scripts/pip install -r requirements.txt   # Linux/macOS : .venv/bin/pip
cp .env.example .env                                                     # puis renseigner GROQ_API_KEY et/ou OPENAI_API_KEY
export PYTHONPATH=src
python -m data_agent run --provider scripted --scenario success          # sans réseau ni coût : rejoue du code écrit à la main
python -m data_agent run --provider groq                                 # vrai modèle
python -m data_agent bench --provider openai --runs 10                   # 10 exécutions, synthèse JSON
streamlit run app/streamlit_app.py                                       # interface en direct
pytest                                                                   # 17 tests, sans réseau
```

Les clés ne vivent que dans `.env` (ignoré par git) et ne sont **jamais** transmises au bac à sable.

## Les données

Générées, jamais réelles : 5 000 trajets d'un service de vélos en libre-service. `corrupt.py` injecte, avec une graine fixe,
dix familles de défauts (≈ 10 700 cellules touchées) et écrit un manifeste `defects.json` qui sert uniquement au score.
Certains défauts sont **réversibles** (un signe inversé, un facteur 100) : on exige la valeur exacte. D'autres sont de
l'information perdue (prix nul, âge manquant) : une valeur plausible suffit, et le rapport le dit.

## Garde-fous contre la triche

- Le test `conservation_des_lignes` impose de garder ≥ 95 % des lignes uniques : supprimer ce qui gêne ne passe pas.
- Le score compte les lignes perdues et les cellules saines modifiées.
- Une version « tricheuse » écrite à la main est dans les tests : le validateur l'attrape.

## Bac à sable

Par défaut : analyse du code (imports autorisés, pas d'`open`, `eval`, `os`, `read_*`, `to_*`), sous-processus à
environnement vide, dossier dédié, délai de 30 s. Option Docker (`SANDBOX=docker`) : `--network none`, mémoire et processus
plafonnés, système de fichiers en lecture seule, `docker compose build sandbox` pour l'image. **L'option Docker n'a pas été
exécutée sur la machine de développement (Docker absent) : elle est fournie mais non testée.**

## Résultats mesurés

Dix runs par modèle, même fichier, cinq essais maximum (`resultats/bench-groq.json`, `resultats/bench-luna.json`).

| | Groq `gpt-oss-120b` | OpenAI `gpt-6-luna` |
|---|---|---|
| Runs à 0 règle cassée | 9 / 10 | 10 / 10 |
| Essais (moyenne) | 2,2 | 1,3 |
| Erreurs réparées, moyenne / pire run | 94,0 % / 66,3 % | 95,7 % / 83,8 % |
| Lignes perdues (total) | 90 | 0 |
| Cases saines modifiées (total) | 2 945 | 1 246 |
| Coût estimé (total) | 0 $ | 0,04 $ |

À retenir : « zéro règle cassée » n'est pas « fichier juste ». Quatre runs ont passé toutes les règles avec plus de 10 % d'erreurs
restantes, surtout des dates `JJ/MM/AAAA` mal interprétées. Dans quatre runs, 623 dates déjà correctes ont été inversées.
Le détail et les limites sont dans l'article du blog. Le circuit, lui, est aussi vérifié sans modèle : avec du code écrit à
la main, le compteur passe de 10 à 6, 4, puis 0 ; une version incomplète s'arrête honnêtement après 5 essais ; une version
tricheuse est rejetée.

## Limites

- Données synthétiques : les défauts sont réalistes mais connus de nous.
- Le contrat est supposé donné. Dans la vraie vie, l'écrire est la moitié du travail.
- Un valideur à zéro échec ne prouve pas que les valeurs estimées sont justes, seulement qu'elles sont plausibles.
