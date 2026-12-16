# Interroger des données cliniques ADaM avec un assistant, de façon contrôlée

Un kit pour poser des questions en français sur des jeux de données ADaM (ici **ADSL** et **ADEX**) à un assistant
comme Claude Code, **sans le laisser deviner les définitions** et en **mesurant ses erreurs**.
Toutes les données sont **fictives** (étude DEMO-001, 90 sujets, graine fixe) : le kit se copie ensuite chez vous,
où vous remplacez les fichiers par ceux d'une étude terminée.

## Les quatre idées

1. **`CLAUDE.md`** : les consignes lues par l'assistant au démarrage. Elles donnent le sens des variables et les
   règles de l'étude (population par défaut, bras planifié ou reçu, ce qu'est « une dose »).
2. **Des outils validés** (`src/adam_kit/tools.py`) : une fonction écrite et relue une fois par question courante.
   L'assistant les appelle au lieu de réécrire chaque calcul, et chaque résultat **renvoie sa définition**.
3. **Des pièges volontaires dans les données** : bras planifié différent du bras reçu, sujets jamais traités,
   doses manquées, placebo à 0 mg, ligne récapitulative `CUMDOSE`, réductions de dose.
4. **Un jeu de 21 questions avec leur vraie réponse**, calculée par une autre voie que les outils (SQL et Python pur),
   pour noter l'assistant question par question.

## Lancer le projet

Python 3.10 ou plus.

```bash
python -m venv .venv
# Windows : .venv\Scripts\activate      macOS / Linux : source .venv/bin/activate
pip install -r requirements.txt

pytest                         # 12 tests : outils, pièges, notation
python run.py selfcheck        # les outils validés répondent juste aux 21 questions
python run.py describe         # jeux de données et sens des variables
python run.py tool doses --population SAF --by TRT01A
python run.py tool arms --kind planned --population ITT
```

Les fichiers `donnees/adsl.csv` et `donnees/adex.csv` sont versionnés ; `python run.py generate` les recrée à l'identique.

## Mesurer un assistant

1. Préparez un dossier **sans les réponses** (l'assistant ne doit pas pouvoir lire le code d'évaluation) :
   ```bash
   python run.py export-eval ../adam-eval
   ```
2. Ouvrez l'assistant **dans ce dossier** (`../adam-eval`) et demandez-lui par exemple :
   « Réponds aux questions de `questions.json` en suivant `CLAUDE.md`, et écris les valeurs dans `answers.json`. »
3. Notez ses réponses :
   ```bash
   python run.py score ../adam-eval/answers.json
   ```
   Pour chaque erreur, le score affiche la valeur donnée, la valeur attendue et **le piège** correspondant.

Variantes utiles : supprimez `CLAUDE.md` pour mesurer l'apport des consignes, ou interdisez les outils pour mesurer
l'apport des fonctions validées. C'est la comparaison qui montre ce qui compte vraiment.

## Ce que ce kit ne fait pas

- Ce n'est **pas un outil validé** pour produire des résultats réglementaires : c'est un outil d'exploration et de contrôle.
- Les données sont **simulées** et simplifiées (ADEX réel : plus de paramètres, de visites, de règles de dérivation).
- Il ne dit rien de **la confidentialité** : avant de brancher une vraie étude, vérifiez avec votre IT et votre
  équipe protection des données quel assistant et quelles données sont autorisés.
