# Publication LinkedIn : l'agent qui nettoie un CSV (à publier après la mise en ligne de l'article)

Vidéo principale : `agent-data-demo.mp4` (1 min 05, sans son, piste audio silencieuse incluse). Seconde vidéo possible en commentaire ou dans un second post : `agent-data-explication.mp4` (1 min 15).

À publier **après** la mise en ligne de l'article, pour que le lien du commentaire fonctionne.

## Texte du post (version recommandée)

J'avoue, ces temps-ci je suis vraiment à fond sur l'IA agentique. Elle me fascine : un programme qui décide de ses étapes, essaie, se trompe et se corrige tout seul.

Alors cette fois-ci, j'ai voulu confier à un agent une vraie corvée de data : nettoyer un fichier plein d'erreurs. Dates en trois formats, prix négatifs, doublons, catégories mal écrites.

Il écrit du code, le fait tourner dans un bac à sable, et recommence tant qu'un validateur trouve des règles cassées. Ici : 10 règles cassées, puis 0.

Mais "tout est vert" ne veut pas dire "tout est juste". Sur ce run, le score n'est que de 96,9 %, et l'agent a supprimé 100 lignes que le validateur tolérait.

J'ai mesuré 10 runs avec deux modèles (Groq et OpenAI) :
- 9 runs sur 10 et 10 sur 10 terminés sans règle cassée
- pourtant 4 de ces runs "verts" laissaient plus de 10 % d'erreurs, surtout des dates lues à l'envers

Leçon : le contrôleur qui juge le travail ne doit pas être le modèle, et un seul indicateur ne suffit pas. Il en faut un qui vérifie les règles, et un autre qui connaît la bonne réponse.

Le circuit, le code et les mesures sont dans l'article, lien en commentaire.

#IA #AgentsIA #DataQuality #Python

## Autres accroches possibles (à la place du premier paragraphe)

- "J'avoue, ces temps-ci je suis à fond sur les agents IA. Plus j'en construis, plus je vois ce qui les rend fiables, et ce n'est pas le modèle."
- "Ces temps-ci, je passe mes soirées sur l'IA agentique. Cette semaine : un agent qui répare un fichier cassé, et ce que ça m'a appris sur la confiance qu'on peut lui faire."

## Variante courte

Un agent IA nettoie un fichier cassé : 10 règles de qualité violées, puis 0.

Sauf que "tout est vert" ne veut pas dire "tout est juste" : 4 runs sur 20 passaient toutes les règles en laissant plus de 10 % d'erreurs.

Détail et mesures dans l'article, lien en commentaire.

#IA #AgentsIA #DataQuality

## Premier commentaire

L'article, avec le circuit LangGraph, le code et les mesures sur 10 runs par modèle : [LIEN DE L'ARTICLE À AJOUTER]

## Avant de publier

- Remplacer le lien du commentaire par l'adresse réelle de l'article, une fois l'article publié.
- Les chiffres du texte viennent de `resultats/bench-groq.json` et `resultats/bench-luna.json` : 20 runs au total, dont 19 à zéro règle cassée et 4 de ceux-là avec plus de 10 % d'erreurs restantes. Les 96,9 % et les 100 lignes supprimées sont ceux du run montré dans la vidéo.
- Ne pas écrire que l'un des deux modèles est meilleur : l'écart de récupération moyenne (94,0 % contre 95,7 %) est dans le bruit sur 10 runs.
- Dire que les données sont synthétiques si on vous le demande : le fichier est fabriqué, aucune donnée réelle n'est en jeu.
- Pas d'emoji, pas de lien dans le texte principal.
- Après publication, passer l'adresse de l'article dans le Post Inspector de LinkedIn si l'aperçu n'apparaît pas.
