# Front : page du pipeline

`pipeline.html` montre l'avancement de chaque étape du pipeline (vert : terminée, jaune : en cours, gris : pas commencée) et, pour les étapes qui tournent déjà, une démonstration sur un vrai chapitre : l'animation des sorties et, à côté, le code qui les produit, ligne par ligne.

## Ouvrir la page en local

Depuis le dossier `front/` :

```
python -m http.server 8000
```

puis ouvrir http://localhost:8000/pipeline.html. Il faut passer par ce serveur : ouverte directement en double-cliquant, la page ne peut pas charger les données des démos. Une connexion Internet est nécessaire pour le schéma (Mermaid, chargé depuis un CDN) et les polices.

La page est aussi publiée comme Artifact sur claude.ai, où le schéma est rendu par la plateforme.

## Contenu

| Fichier | Rôle |
|---|---|
| `pipeline.html` | La page : statuts des étapes (tableau `STEPS` dans le script, classes `done` / `wip` / `todo` du schéma) et démonstrations |
| `data/ent_1.json` | Trace du chapitre 1 pour l'Ingestion et les Entités |
| `data/vec_1.json` | Trace du chapitre 1 pour la Vectorisation, plus la carte des 1 193 chapitres |
| `data/code.json` | Extraits du code affichés à côté des animations |

Les traces sont de vraies sorties du pipeline, générées par les scripts de `scripts/front/` et commitées : la page n'a besoin de rien relancer.

## Régénérer les données

Depuis la racine du repo, avec le bronze en local (`data/bronze/chapters.jsonl`) :

| Script | Produit | Branche à utiliser |
|---|---|---|
| `python scripts/front/code_snippets.py` | `data/code.json` | n'importe laquelle (lit le code des autres branches par `git show`) |
| `python scripts/front/ent_trace.py --chapter 1` | `data/ent_1.json` | `extraction/entities` tant qu'elle n'est pas mergée (lance le vrai `extract_entities` sur tout le corpus) |
| `python scripts/front/vec_trace.py --chapter 1` | `data/vec_1.json` | `dataset/vectorisation` tant qu'elle n'est pas mergée (environ 15 min sur CPU) |

Lancés sur une branche qui n'a pas le bon code, les scripts s'arrêtent avec un message qui dit laquelle utiliser.

## Changer le statut d'une étape

Dans `pipeline.html`, modifier :

- `status` de l'étape dans le tableau `STEPS` (`"done"`, `"wip"` ou `"todo"`) ;
- les lignes `class … done` / `wip` / `todo` du schéma Mermaid.

## Limites connues

- « Ouvrir dans VS Code » ouvre le fichier sur vscode.dev, à la ligne surlignée. Pour l'ouvrir dans l'appli, chacun saisit le chemin de son repo dans le champ à côté ; il reste dans son navigateur, rien n'est écrit dans la page. Le fichier doit être sur la branche actuellement checkout.
- Les étapes sans code (Knowledge Graph, État narratif, Fusion, GRU, Classifieur, Évaluation) n'ont pas de démonstration.
