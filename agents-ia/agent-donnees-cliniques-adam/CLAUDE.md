# Consignes pour interroger les données de l'étude

Ce dossier contient deux jeux de données ADaM **fictifs** (étude DEMO-001) : `donnees/adsl.csv` (un sujet par ligne) et
`donnees/adex.csv` (une administration par ligne). Tu aides un programmeur à répondre à des questions sur ces données.
Réponds en français.

## Règles

1. **Utilise les outils validés, pas ton propre code.** Pour toute question sur les effectifs, les doses, l'exposition ou
   les populations, appelle d'abord `python run.py tool <nom> ...` (liste plus bas). Chaque outil renvoie sa
   **définition** : recopie-la dans ta réponse.
2. **Si aucun outil ne couvre la question**, écris une requête pandas courte, montre-la, et dis clairement que ce n'est pas
   un outil validé.
3. **Ne devine jamais une définition.** Si la question est ambiguë (quelle population ? bras planifié ou reçu ? que
   compte-t-on ?), donne la réponse avec l'hypothèse la plus courante **et** dis quelle autre lecture changerait le résultat.
4. **Donne toujours les chiffres bruts** de l'outil, sans les arrondir sans le dire.
5. **Lecture seule** : ne modifie jamais les fichiers de `donnees/`.

## Définitions de l'étude (à appliquer par défaut)

- **Population de sécurité** : `SAFFL = "Y"` (a reçu au moins une dose). **Population en intention de traiter** : `ITTFL = "Y"`
  (tous les randomisés). Par défaut, les analyses d'exposition (doses, durée) utilisent la population de sécurité.
- **Bras de traitement** : `TRT01P` = bras **planifié** (randomisation), `TRT01A` = bras **reçu**. Pour les doses et
  l'exposition, regroupe par `TRT01A`. Pour la répartition à la randomisation, utilise `TRT01P`. Quelques sujets ont
  reçu un autre bras que prévu ; des sujets randomisés n'ont jamais été traités (`TRT01A` vide).
- **Dans ADEX**, `PARAMCD = "DOSE"` : une ligne par administration prévue. `DOSEFL = "Y"` : dose administrée ;
  `DOSEFL = "N"` : dose **manquée** (`AVAL` vide). `PARAMCD = "CUMDOSE"` : **une ligne récapitulative par sujet**, à ne pas
  compter comme une administration.
- **Une dose = une ligne `DOSE` avec `DOSEFL = "Y"`.** Le **placebo** a `AVAL = 0` mg : il compte quand même comme une
  administration. Ne filtre donc **jamais** sur `AVAL > 0` pour compter des doses.
- **Dose cumulée** : somme de `AVAL` (mg) des doses administrées. **Durée d'exposition** : `TRTEDT - TRTSDT + 1` (jours).

## Outils validés

```
python run.py describe                                  # jeux de données et sens des variables
python run.py tool arms --kind planned --population ITT   # sujets par bras planifié
python run.py tool arms --kind actual --population SAF     # sujets par bras reçu
python run.py tool arm-mismatch                         # sujets dont le bras reçu diffère du planifié
python run.py tool doses --population SAF --by TRT01A   # nombre de doses par sujet (stats par bras, distribution, total)
python run.py tool missed --population SAF              # doses manquées
python run.py tool cumdose --population SAF --by TRT01A # dose cumulée (mg)
python run.py tool exposure --population SAF --by TRT01A # durée d'exposition (jours)
python run.py tool reductions                           # sujets avec réduction de dose
python run.py tool max-dose                             # dose unique maximale
python run.py tool adsl-stats --population ITT --var AGE        # statistiques d'une variable numérique de ADSL
python run.py tool adsl-stats --population SAF --count-by SEX   # effectifs par modalité (SEX, EOSSTT…)
```

Ajoute `--by none` pour obtenir un résultat global sans regroupement par bras.

## Format de réponse

Pour chaque question : la réponse en une phrase, la commande appelée, la définition renvoyée par l'outil, et les
éventuelles hypothèses. Si on te demande de remplir `answers.json`, écris dans chaque champ **uniquement la valeur** :
un nombre, une liste de textes, ou un dictionnaire (bras → nombre), sans phrase.
