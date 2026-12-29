# 25 — Mesurer l'application : temps, qualité, matériel

Ce document répond à trois questions avec des **mesures**, pas des estimations :
1. Combien de temps faut-il pour passer d'un rapport d'audit à une feuille de route, des TdR et un cahier des charges ?
2. Ce que produit l'application est-il juste ? Comment le vérifier sans tout relire à la main ?
3. Que change un matériel plus puissant ou un modèle plus gros ?

Toutes les données utilisées sont **publiques** : rapports spéciaux de la Cour des comptes européenne, sous licence
CC BY 4.0. Aucun document client.

---

## 1. Les outils de mesure (dans `backend/eval/`)

| Outil | Ce qu'il fait |
|---|---|
| **Parcours chronométré** (`eval.parcours_reel`) | Fait tout le parcours sans interface, par le même chemin que l'interface : import → constats (lecture puis nettoyage) → recommandations → feuille de route → TdR → CdC. Chronomètre chaque étape. Travaille dans une base temporaire, jamais dans celle de l'utilisateur. |
| **Correcteur** (`eval.noter`) | Compare la sortie à une **grille de réponses** rédigée à la main. Il note sans modèle : recommandations (trouvée, titre, sous-points, échéance), axes et initiatives, part des constats attendus retrouvés (par numéro de paragraphe), constats pris à tort dans la méthode ou le contexte. |
| **Note rapide des recommandations** (`eval.noter_recos`) | La seule détection des recommandations, en quelques secondes, sur plusieurs rapports. |
| **Carnet Kaggle** (`eval/kaggle/`) | Le même parcours sur un GPU de Kaggle (2 × T4, 16 Go chacun), avec plusieurs réglages, puis un tableau comparatif. Aucune ouverture réseau. |

**Jeu de référence** (`eval/jeu_or/`) : 5 grilles.
- Une grille complète pour la version abrégée de test du rapport 24/2026 : 4 recommandations, 30 constats attendus, points positifs, phrases à écarter.
- Quatre grilles de recommandations pour des rapports complets jamais utilisés à l'entraînement : 10/2025, 20/2025, 05/2026 et 18/2026, soit 17 recommandations.

## 2. Détection des recommandations (règles, sans modèle)

| Rapport | Gabarit | Note |
|---|---|---|
| 24/2026 abrégé | titre à la ligne, sans tiret ; échéance « premier trimestre » | 100 % |
| 10/2025 | « Recommandation n° 1 – » ; échéances sans date | 100 % |
| 20/2025 | « (voir points … et encadré …) » | 100 % |
| 05/2026 | échéances « au quatrième trimestre » | 100 % |
| 18/2026 | sous-points à puces non lettrées | 100 % |

Note sur 4 critères : trouvée, titre exact, nombre de sous-points, échéance.

**Ce que ces rapports ont révélé, puis fait corriger** :
- le gabarit 2026 sans tiret n'était pas reconnu (0 recommandation) ;
- une introduction en « Pour… » ou « En ce qui concerne… » collait les sous-points au titre ;
- « premier trimestre 2028 » était lu comme décembre ;
- « encadré 1 » était compté comme le paragraphe 1.

**Limite** : les titres des grilles ont été relus sur le texte brut, mais leur première version vient de l'outil. Les
sous-points et les échéances ont été vérifiés à la main.

## 3. Temps du parcours complet : PC contre GPU de Kaggle

Rapport de test : 24/2026 abrégé (39 pages, 112 paragraphes). Modèle : `cadrage-4b-lora` (4 milliards de paramètres,
4 bits). Une exécution par réglage.

| Réglage | Matériel | Durée totale | Constats attendus retrouvés |
|---|---|---|---|
| Réglages actuels | PC, GTX 1650 (4 Go) | 17,9 min | 21 / 30 |
| Flash Attention + cache KV 8 bits | PC | 17,7 min | 19 / 30 |
| Comme le PC | Kaggle, 1 × T4 | 5,1 min | 18 / 30 |
| Flash Attention + cache KV 8 bits | Kaggle, 1 × T4 | **3,2 min** | 19 / 30 |
| + fenêtre de 16 384 jetons | Kaggle, 1 × T4 | 2,9 min | 19 / 30 |
| Modèle `qwen3:14b` **non entraîné** | Kaggle, 2 × T4 | 14,5 min | **26 / 30** |

Dans les 6 cas : 4 recommandations, 4 axes et 10 initiatives, conformes à la grille.

**Lecture** :
- Le temps vient surtout de la **lecture des constats** (environ 55 %) et de la **rédaction des sections** (environ 40 %). Depuis que la feuille de route se construit à partir des recommandations, elle prend **20 secondes** au lieu d'environ 20 minutes.
- Un GPU de 16 Go va **4 à 6 fois plus vite** avec la même qualité.
- **Un modèle plus gros** retrouve nettement plus de constats : 87 % contre 60 à 70 %. Il rédige aussi davantage de sections du CdC (4 sur 5 au lieu de 1). En contrepartie, il est plus lent et garde plus de phrases de contexte. C'est l'argument chiffré pour un serveur client avec un GPU de 16 à 24 Go, et pour un prochain entraînement sur un modèle de 8 milliards de paramètres.
- Avec une seule exécution par réglage, un écart de 1 à 3 constats peut venir du hasard. Il faut 3 exécutions pour décider d'un réglage.

## 4. Mesure par le chemin de l'interface (lecture + nettoyage)

Les mesures du § 3 appelaient la lecture brute des constats. Or l'interface fait plus : une tâche de fond lit **puis
nettoie** les constats. Le nettoyage écarte la méthode, les légendes et les cellules de tableau, fusionne les
doublons, reformule et classe chaque constat (problème, point positif ou contexte). Le parcours chronométré suit
désormais ce chemin. Mesures du 28/12/2026 sur Kaggle (1 × T4), modèle `cadrage-4b-lora`, reformulation par
`cadrage-4b-base` :

| | 24/2026 abrégé | 24/2026 abrégé + FA/q8 | 18/2026 complet | 18/2026 complet + FA/q8 |
|---|---|---|---|---|
| Durée totale | 7,0 min | 6,7 min | 7,6 min | 7,5 min |
| Recommandations (note sur 4 critères) | 100 % | 100 % | 100 % | 100 % |
| Axes / initiatives (attendus) | 4 / 10 (4 / 10) | 4 / 10 | 4 / 6 (4 / 6) | 4 / 6 |
| Constats gardés | 41 | 53 | 49 | ≈ 48 |
| … dont points positifs étiquetés « positif » | 7 | 7 | 7 | 7 |
| Constats attendus retrouvés | 17 / 30 (57 %) | 19 / 30 (63 %) | non annoté | non annoté |
| Constats pris dans le contexte | 6 (§ 2, 5, 6, 98) | 6 | — | — |
| TdR rédigées / refusées (sur 6) | 2 / 4 | 1 / 5 | 3 / 3 | 3 / 3 |
| CdC rédigées / refusées (sur 5) | 1 / 4 | 1 / 4 | 0 / 5 | 0 / 5 |

**Lecture** :
- Le **nettoyage** ramène la liste de 60-65 à 41-53 constats et met à part les points positifs (7 par rapport). Il reste
  quelques phrases d'introduction prises pour des constats (§ 2, 5, 6) : prochaine règle à écrire.
- Sur ce chemin, **Flash Attention + cache 8 bits** ne change presque rien en durée (−0,1 à −0,3 min), car la
  reformulation et la rédaction dominent. Le réglage n'est donc **pas activé par défaut** : le gain ne justifie pas
  le risque de réponses différentes.
- Sur un T4, un rapport complet de 65 pages passe en **moins de 8 minutes** du PDF au CdC. Sur le PC de démonstration,
  ce serait environ 3 à 4 fois plus long.
- Le **CdC reste presque vide** sur un rapport d'audit seul, comme attendu (§ 6).

## 5. Règle « introduction » et modèle 8b entraîné (29/12/2026)

Même rapport (24/2026 abrégé), même chemin que l'interface, Kaggle 1 × T4 avec Flash Attention + cache 8 bits, code
`main` au commit 2497922 (règle qui écarte les constats placés avant les observations). Une seule exécution chacun.

| | 4b entraîné (K2) | **8b entraîné (K5)** |
|---|---|---|
| Durée totale | 7,0 min | 12,6 min |
| … dont lecture + nettoyage des constats | 4,8 min | 10,2 min |
| Recommandations / axes / initiatives | 100 % · 4 / 10 | 100 % · 4 / 10 |
| Constats gardés | 30 (+ 26 écartés) | 43 (+ 35 écartés) |
| **Constats attendus retrouvés** | 16 / 30 (53 %) | **20 / 30 (67 %)** |
| … R1 / R2 / R3 / R4 | 10/17, 1/4, 5/5, 0/4 | 11/17, 3/4, 5/5, 1/4 |
| Constats pris dans la méthode ou le contexte | **1** (§ 98) | 4 (§ 27, 31, 61, 66) |
| Points positifs présentés comme problèmes | 1 | 0 |
| TdR rédigées / refusées (sur 6) | 2 / 4 | 1 / 5 |
| CdC rédigées / refusées (sur 5) | 1 / 4 | 2 / 3 |

**Lecture** :
- La **règle « introduction »** fait son effet : le 4b ne prend plus que 1 constat de contexte (6 le 28/12). Elle
  écarte aussi quelques vrais constats : couverture 53 % contre 57-63 % avant, à confirmer sur plusieurs exécutions.
- Le **8b entraîné retrouve plus de constats** (67 %), surtout pour R2 et R4, les points faibles du 4b. Il reste
  sous le 14b non entraîné (87 %, § 3), mais avec moins de bruit (4 contre 13).
- Il est **1,8 fois plus lent** et demande environ 6 Go de mémoire graphique : impossible sur le PC de démonstration
  (4 Go), possible sur un serveur à 16 Go. Le 4b reste le modèle par défaut.
- Test hors parcours (205 exemples jamais vus) : le 8b entraîné refuse à bon escient 31 / 31 fois, n'écrit aucune phrase
  bloquante, mais ne détecte pas mieux les conflits que le 4b (9 / 24 contre 11 / 24).

## 6. Limites honnêtes

- Le jeu de référence est encore petit : **un seul** rapport a des constats annotés.
- Les annotations sont faites par une seule personne ; il n'y a pas de double relecture.
- La qualité des TdR et du CdC est jugée par le nombre de sections rédigées ou refusées, pas par la justesse de chaque phrase. Le vérificateur de l'application contrôle les citations et les chiffres, mais pas le fond.
- Un cahier des charges issu d'un rapport d'audit reste pauvre par nature : le rapport ne décrit pas un système à construire.
