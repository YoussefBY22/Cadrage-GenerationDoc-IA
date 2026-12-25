# Évaluation : banc de test (harness), parcours chronométré, jeu d'or

| Outil | Commande | Ce qu'il fait |
|---|---|---|
| Banc synthétique | `python -m eval.harness.run --config eval/configs/sim.yaml` | corpus généré, mesures de recherche, citations, refus, attaques (docs/08) |
| **Parcours chronométré** | `python -m eval.parcours_reel --pdf rapport.pdf --out resultats/ --label "PC"` | toute l'application sans interface, temps par étape, livrables en JSON |
| **Note contre le jeu d'or** | `python -m eval.noter --resultats resultats/ --or eval/jeu_or/eca-24-2026-abrege.json` | recommandations, axes, couverture des constats, bruit, TdR et CdC |
| **Carnet Kaggle** | `python -m eval.kaggle.make_notebook` | (re)fabrique `eval/kaggle/cadrage_parcours_kaggle.ipynb` |

## Parcours chronométré
- Le modèle vient de l'environnement, comme pour le serveur (`LLM_PROVIDER=ollama`, `OLLAMA_*`). `--fake` : faux
  modèle, sans GPU (sert aux tests).
- **Base temporaire** dans le dossier de sortie : la base de l'utilisateur n'est jamais ouverte.
- Les constats sont **validés automatiquement** : c'est une mesure, pas un remplacement du consultant.
- Pas d'export Word : l'application n'exporte qu'un livrable approuvé par un humain.
- Sortie : `parcours.json` et `parcours.md` (temps, compteurs, machine, réglages), `constats.json`, et un JSON par livrable.

## Jeu d'or (`eval/jeu_or/`)
Une grille JSON par rapport public :
- recommandations (n°, titre, sous-points, échéance, paragraphes cités) ;
- nombre d'axes et d'initiatives attendus ;
- constats attendus avec leurs numéros de paragraphe ;
- points positifs ;
- paragraphes de méthode et de contexte à écarter.

Les constats sont comparés par **numéro de paragraphe** (champ `paragraph` de l'API), sans modèle juge.
Pour ajouter un rapport : rédige sa grille sur le même modèle, à partir du PDF, puis note les sorties.
**Données publiques uniquement.**

## Sur Kaggle
Le carnet lance le même parcours sur un GPU T4 avec plusieurs réglages :
- K1 : comme le PC ;
- K2 : avec Flash Attention et le cache KV q8_0 ;
- K3 : avec une fenêtre de 16 384 jetons ;
- K4 : avec qwen3:14b.

Il produit ensuite un tableau comparatif. Aucune ouverture réseau : tout tourne dans la session, puis on télécharge `resultats-parcours.zip`.
