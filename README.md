# BlogCode

Le code complet des articles du blog [ZaleExplains](https://beuleup93.github.io).
Chaque projet est **autonome** : il se lit, se lance et se teste seul, sans rien partager avec les autres.

## Les projets

| Thématique | Article | Dossier | Ce que vous y trouverez |
| --- | --- | --- | --- |
| Agents IA | [Qu'est-ce qu'un agent IA ?](https://beuleup93.github.io/articles/quest-ce-quun-agent-ia/) | [`agents-ia/quest-ce-quun-agent-ia`](agents-ia/quest-ce-quun-agent-ia) | Un agent analyste de données : boucle, outils, garde-fous, évaluation, notebook pas à pas |

D'autres projets seront ajoutés au fil des articles.

## Organisation

```
BlogCode/
└─ <thématique>/            même nom que sur le blog
   └─ <article>/            même nom que dans l'adresse de l'article
      ├─ README.md          ce que fait le projet, comment le lancer, par où commencer la lecture
      ├─ notebooks/         l'exécution pas à pas, commentée en français
      ├─ requirements.txt   dépendances aux versions figées
      ├─ .env.example       modèle de configuration (le vrai .env n'est jamais versionné)
      ├─ src/               le code
      └─ tests/             les tests : ils servent aussi de guide de lecture
```

## Principes

- **Reproductible** : données de démonstration générées avec une graine fixe, versions figées.
- **Sans secret** : aucune clé ni donnée réelle dans le dépôt. Les clés vont dans un fichier `.env` local, exclu de git.
- **Un notebook par projet** : pour exécuter et comprendre pas à pas, en français.
- **Testé** : chaque projet a ses tests, lancés avec `pytest`.

## Licence

[MIT](LICENSE) : vous pouvez réutiliser et adapter ce code librement, en conservant la mention de l'auteur.
Les textes et graphiques du blog, eux, restent tous droits réservés.
