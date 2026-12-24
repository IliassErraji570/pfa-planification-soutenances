# Calibrage du poids d'équilibrage β (application administrative v2)

Archive du calibrage qui a servi à choisir le poids d'équilibrage entre les jours. Ces fichiers sont
des copies à l'identique du calcul du 11/12/2026, 01:42 : rien n'a été recalculé pour l'archive.
L'empreinte SHA-256 de `calibrage.json` commence par `d7e04cc29660f0f95b0c`.

## Décision

**β = 5, explicitement validé par l'utilisateur le 11/12/2026** après analyse de ces résultats, pour
**l'application administrative v2 uniquement** (`planif/operations.py`, `POIDS_EQUILIBRAGE`).

Le même poids s'applique à CP-SAT et à Contract Net, en génération, en replanification et dans
l'assistant de résolution des conflits. Les expériences scientifiques v1 restent à β = 0 (valeur par
défaut des solveurs) et ne changent pas.

Le compromis est accepté : le regroupement des enseignants est moins bon, et certaines préférences
sont moins satisfaites. Les contraintes dures restent toujours respectées. Voir R-31 dans
`docs/cadrage/decisions_et_hypotheses.md`.

## Protocole

- Données : générateur v2 (30 min, 12 créneaux par jour), tailles petite (15), moyenne (30) et
  grande (60), graines 42, 123 et 2026.
- β ∈ {0, 1, 2, 5}. Le même β et les mêmes données sont donnés aux deux méthodes.
- CP-SAT : limite déterministe 30, 1 worker, graine = graine des données.
- Contrôle de chaque planning par le vérificateur indépendant. Le score Z **n'inclut pas**
  l'équilibrage : il n'a pas été modifié.
- Cible par jour : [⌊N/|D|⌋, ⌈N/|D|⌉]. L'écart d'un jour vaut max(0, n − haut) + max(0, bas − n) ;
  l'écart total est la somme sur les jours.
- Calcul en mémoire, sans aucune écriture dans `data/` ni dans les anciens résultats.

## Fichiers

| Fichier | Contenu |
|---|---|
| `calibrage.json` | 72 lignes brutes : taille, graine, β, méthode, répartition par jour, cible, écart, validité, taux de préférences souples, Z, statut CP-SAT, messages Contract Net, temps |
| `calibrage.log` | Sortie console du calcul |
| `calibrage.py` | Script exact utilisé (non modifié) |
| `tableaux.py` | Produit les tableaux ci-dessous à partir du JSON, sans recalcul |
| `decomposition_z.py` | Décomposition de Z en part préférences et part regroupement (β = 0 et 5), recalculée en mémoire |

Reproduction, depuis la racine du projet :

```
.venv\Scripts\python.exe results/calibrage_equilibrage/calibrage.py <sortie.json>
.venv\Scripts\python.exe results/calibrage_equilibrage/tableaux.py results/calibrage_equilibrage/calibrage.json
.venv\Scripts\python.exe results/calibrage_equilibrage/decomposition_z.py
```

`calibrage.py` écrit seulement le fichier passé en argument. Ne pas lui donner `calibrage.json` :
cela écraserait l'archive.

## Résultats : moyennes sur les 3 graines

Les 72 plannings sont valides, sans aucune violation de contrainte dure.

| Taille | β | Écart CP-SAT | Z CP-SAT | Préf. CP-SAT | Écart CN | Z CN | Préf. CN |
|---|---|---|---|---|---|---|---|
| petite | 0 | 10.0 | 41.0 | 28 % | 6.0 | 52.3 | 28 % |
| petite | 1 | 5.3 | 43.0 | 44 % | 4.7 | 53.3 | 28 % |
| petite | 2 | 0.0 | 52.3 | 28 % | 4.0 | 53.3 | 28 % |
| petite | 5 | 0.0 | 52.3 | 44 % | 2.0 | 56.7 | 17 % |
| moyenne | 0 | 20.0 | 54.0 | 73 % | 14.7 | 75.0 | 58 % |
| moyenne | 1 | 8.0 | 57.0 | 73 % | 14.0 | 74.3 | 58 % |
| moyenne | 2 | 0.7 | 65.3 | 73 % | 12.0 | 75.3 | 58 % |
| moyenne | 5 | 0.0 | 67.0 | 67 % | 5.3 | 84.0 | 60 % |
| grande | 0 | 60.0 | 106.3 | 77 % | 73.3 | 76.7 | 82 % |
| grande | 1 | 24.7 | 150.7 | 81 % | 72.7 | 77.3 | 82 % |
| grande | 2 | 17.3 | 177.7 | 64 % | 64.7 | 78.7 | 87 % |
| grande | 5 | 4.7 | 179.7 | 81 % | 20.0 | 171.3 | 73 % |

- Le statut CP-SAT est OPTIMAL pour les petite et moyenne tailles. Il est FEASIBLE pour la grande :
  la limite de temps est atteinte, et certaines valeurs sont donc instables.
- Le nombre de messages Contract Net ne dépend pas de β : 345, 780 et 1920 selon la taille.
- Le détail par graine (répartition par jour, statut, messages) s'obtient avec `tableaux.py`.

## Coût en qualité de β = 5 par rapport à β = 0

Z additionne deux pénalités : les préférences non respectées, pondérées par leur force, et
λ × les jours de présence de chaque enseignant au-delà du minimum nécessaire (regroupement).
Moyennes sur les 3 graines (`decomposition_z.py`) :

| Taille, méthode | Z préférences β=0 → 5 | Z regroupement β=0 → 5 | Jours en trop β=0 → 5 |
|---|---|---|---|
| petite, CP-SAT | 28.0 → 26.3 | 13.0 → 26.0 | 3.3 → 6.7 |
| petite, CN | 28.0 → 29.7 | 24.3 → 27.0 | 6.3 → 7.0 |
| moyenne, CP-SAT | 12.0 → 11.3 | 42.0 → 55.7 | 12.0 → 16.7 |
| moyenne, CN | 26.7 → 19.0 | 48.3 → 65.0 | 14.3 → 19.3 |
| grande, CP-SAT | 11.3 → 8.7 | 95.0 → 171.0 | 24.7 → 45.3 |
| grande, CN | 14.0 → 11.0 | 62.7 → 160.3 | 16.3 → 46.0 |

Toute la hausse de Z vient du regroupement : répartir les soutenances sur tous les jours oblige les
enseignants à venir plus souvent. Le taux de préférences satisfaites varie peu en moyenne. Il baisse
toutefois pour Contract Net sur la grande taille (82 % → 73 %) et sur la petite (28 % → 17 %).

## Pourquoi β = 5

- β = 2 suffit à CP-SAT, mais laisse Contract Net déséquilibré : écart moyen de 64,7 pour 60
  soutenances.
- β = 5 est la seule valeur testée qui équilibre aussi Contract Net : pour 60 soutenances, l'écart
  passe de 73,3 à 20,0 avec Contract Net et de 60,0 à 4,7 avec CP-SAT.
