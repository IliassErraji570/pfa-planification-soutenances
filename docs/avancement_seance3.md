# Fiche d'avancement : séance 3 (30 nov. – 5 déc. 2026)

| Champ | Contenu |
|---|---|
| **Équipe / sujet** | Projet réalisé seul. Planifier 60 soutenances : Contract Net contre CP-SAT, préférences en texte libre. |
| **Séance n°** | 3 (démonstration du squelette de bout en bout) |
| **Lien vers le code (commit)** | Dépôt Git local initialisé. Aucun commit pour l'instant : il est en attente de la relecture de l'étudiant. |

## Fait cette semaine (exécuté et vérifié)

**Cadrage** (`docs/cadrage/`, 6 documents) :
- note de cadrage ;
- formalisation mathématique ;
- architecture ;
- modèle de données ;
- protocole d'évaluation ;
- hypothèses.

Les corrections v0.2 sont ajoutées à la fin des documents concernés.

**Environnement** :
- Python 3.12.3, venv, `requirements.txt` aux versions figées (ortools 9.15.6755, pytest 9.2.0) ;
- `.gitignore` (qui exclut `.env`) et `.env.example`.

**Générateur** :
- déterministe ;
- 3 tailles : 15/8/2/2, 30/12/3/3 et 60/20/5/5 (soutenances / enseignants / salles / jours) ;
- jurys équilibrés de 3 membres, encadrant inclus ;
- indisponibilités par demi-journée ;
- préférences souples, dures et composées ;
- contrôle des conditions nécessaires de réalisabilité.

**Solveur CP-SAT** :
- contraintes CD1–CD7 et objectif PS1–PS3 ;
- statuts OPTIMAL, FEASIBLE, INFEASIBLE et UNKNOWN distingués ;
- salles agrégées : les solutions symétriques sont supprimées.

**Vérificateur indépendant** :
- travaille sur le JSON brut ;
- contrôle CD1–CD7, les références et la déclaration « complet » ;
- calcule le taux de préférences, les préférences dures, le regroupement par rapport à une borne, et le score Z.

**Squelette Contract Net** :
- coordinateur, agents salles et agents enseignants, bus avec compteur par performatif ;
- 7 performatifs ;
- confirmation atomique avec annulation ;
- limite de tours ;
- causes d'échec expliquées.

**Pipeline** `python -m planif.pipeline` : génération, rechargement, résolution, vérification, puis enregistrement du planning et de la trace (`runs/`).

**Tests** : 43 tests pytest, tous réussis.

## Dernières mesures obtenues (graine 42, une seule exécution)

Ces mesures servent à **illustrer** le squelette. Ce ne sont **pas** des résultats expérimentaux : il y a une seule graine, aucune répétition, et le LLM n'est pas intégré.

| Taille | Approche | Statut | Valide | Préf. souples | Préf. dures | Score Z | Temps | Messages |
|---|---|---|---|---|---|---|---|---|
| petite | CP-SAT | OPTIMAL | oui | 1/2 | 0/0 | 27 | 0,03 s | — |
| petite | Contract Net | 2 tours | oui | 0/2 | 0/0 | 47 | 0,002 s | 688 |
| moyenne | CP-SAT | OPTIMAL | oui | 2/5 | 2/2 | 48 | 1,28 s | — |
| moyenne | Contract Net | 2 tours | oui | 1/5 | 2/2 | 81 | 0,005 s | 1 553 |
| grande | CP-SAT | **FEASIBLE** (limite 60 s) | oui | 7/9 | 2/2 | 43 | 60,06 s | — |
| grande | Contract Net | 1 tour | oui | 5/9 | 2/2 | 63 | 0,008 s | 1 920 |

Les traces correspondantes sont dans `runs/` (fichiers du 2026-11-28).

Pour la grande taille, CP-SAT n'a pas prouvé l'optimum en 60 s avec 1 worker (borne 186 pour un objectif interne de 223). Un essai de diagnostic avec 8 workers donne 192 pour une borne de 186. Ce n'est pas tracé : c'est un diagnostic hors protocole.

## Non fait, et pourquoi

- **Traduction LLM (F5)** : Ollama n'est pas installé, et le choix du modèle est en attente (R-5). Les préférences sont pour l'instant générées directement en JSON (H-13).
- **Perturbation (F8, A4)** : priorité donnée au squelette.
- **Docker** : le service Docker n'était pas démarré. L'installation reste locale.
- **50 phrases étiquetées (A3)** : prévues à l'étape suivante.
- **Commit** : en attente de la validation de l'étudiant.

## Points de blocage

- Hypothèses H-1 à H-14 à faire valider par l'encadrante (jury, créneaux, tailles, définition des taux).
- `pip` du venv : erreur SSL (`CERTIFICATE_VERIFY_FAILED`). Contournement documenté dans le README.

## Tâches fixées pour la semaine suivante (séance 4 : MVP)

1. Faire valider les hypothèses ; faire le premier commit.
2. Installer Ollama ; tester un modèle de 3–4 milliards et un de 7–8 milliards de paramètres sur une dizaine de phrases ; choisir le modèle.
3. Rédiger le guide d'annotation, puis les 50 phrases étiquetées (A3).
4. Traducteur LLM avec sortie JSON validée par schéma, branché sur le pipeline.
5. Améliorer la grande taille dans CP-SAT : limite de temps, workers, statut rapporté.
6. Commencer le scénario de perturbation (F8).
7. Lancer 5 graines par taille et produire un tableau de résultats à partir des traces.
