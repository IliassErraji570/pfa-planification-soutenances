# Note de cadrage

**Projet :** Planifier 60 soutenances : négociation Contract Net entre agents contre solveur CP-SAT, avec préférences exprimées en texte libre
**Filière :** IA & Data, 5e année, EMSI · **Encadrement :** Pr. Lalla Amina Charaf · **Période :** 9 nov. 2026 – 7 janv. 2027
**Réalisation :** projet mené **seul** (sujet prévu pour une équipe) · **Version :** 0.1 du 28/11/2026, à valider

> Légende : [OFF] = exigence du cahier des charges ; [HYP] = hypothèse à valider ; [REC] = recommandation. Détails dans `decisions_et_hypotheses.md`.

## 1. Contexte et problématique

Planifier des soutenances, c'est concilier des enseignants, des salles, des jurys et des préférences personnelles.

Un solveur centralisé trouve de bonnes solutions, mais il doit connaître toutes les informations sous une forme formalisée. Une approche multi-agents laisse chaque acteur négocier pour lui-même et s'adapte mieux aux changements, mais sa qualité doit être mesurée.

Les préférences sont souvent exprimées en langage naturel (« pas le vendredi après-midi »). Il faut donc les traduire en contraintes exploitables.

**Problématique :** sur les mêmes données fictives, quel compromis entre qualité, temps de calcul et communication offre une négociation décentralisée, par rapport à un solveur centralisé optimal ?

## 2. Objectifs [OFF]

**Objectif général :** comparer une planification décentralisée par négociation entre agents et une planification centralisée par solveur.

**Objectifs spécifiques :**
1. Formaliser les contraintes dures et les préférences.
2. Implémenter un solveur CP-SAT de référence.
3. Implémenter une négociation Contract Net.
4. Traduire des préférences en texte libre avec un LLM.
5. Comparer la qualité, le temps et le nombre de messages.

## 3. Périmètre

**Inclus [OFF] :**
- données fictives en 3 tailles (la plus grande : ~60 soutenances, 20 enseignants, 5 salles, 5 jours) ;
- solveur ;
- système multi-agents ;
- vérificateur indépendant ;
- agent de traduction ;
- scénario de perturbation.

**Exclus [OFF] :** vraies disponibilités, intégration au système d'information de l'école, interface graphique avancée.

**Hypothèses principales [HYP] :**
- jury de 3 membres, fixé à la génération, encadrant inclus ;
- créneaux d'1 h, 6 par jour ;
- indisponibilités fictives traitées comme contraintes dures.

## 4. Les deux approches

| | CP-SAT (centralisée) | Contract Net (décentralisée) |
|---|---|---|
| Principe | Un modèle mathématique unique résolu de façon optimale ou quasi optimale | Un coordinateur lance des appels d'offres ; salles et enseignants répondent par des offres |
| Information | Le solveur connaît tout | Chaque enseignant garde ses préférences privées et ne révèle qu'un coût |
| Atout attendu | Qualité maximale, référence | Souplesse, adaptation locale aux changements |
| Faiblesse attendue | Tout recalculer ; tout centraliser | Solution sous-optimale, beaucoup de messages, risque de non-convergence |

## 5. Architecture générale [REC]

Sept composants Python dans un même dépôt :

1. générateur ;
2. modèle de données commun ;
3. solveur CP-SAT ;
4. système multi-agents Contract Net (1 coordinateur, agents salles, agents enseignants) ;
5. traducteur LLM vers JSON validé ;
6. vérificateur indépendant ;
7. module d'évaluation.

Les deux approches reçoivent les mêmes entrées et produisent un planning au même format JSON. Le vérificateur recontrôle chaque planning sans réutiliser le code des approches.

Détails : `architecture_technique.md`.

## 6. Protocole d'évaluation

| Mesure | Critère |
|---|---|
| Respect des contraintes dures selon le vérificateur | A1 [OFF] |
| Taux de préférences satisfaites, temps de calcul, nombre de messages, par taille, face à CP-SAT | A2 [OFF] |
| Taux de préférences correctement traduites, sur ≥ 50 phrases étiquetées | A3 [OFF] |
| Soutenances déplacées et temps de replanification après l'indisponibilité d'un enseignant | A4 [OFF] |

[REC] : 5 instances par taille, graines fixées, chaque exécution tracée (date, commit, modèle, paramètres).

Détails : `protocole_evaluation.md`.

## 7. Organisation du travail

L'étudiant réalise seul le projet. Il assure tous les rôles : modélisation, développement, expérimentation, rédaction et suivi. Le travail rattrape le retard pris sur les séances 1 et 2.

| Échéance [OFF] | Objectif |
|---|---|
| Séance 3 (30 nov.–5 déc.) | Cadrage + squelette de bout en bout : générateur → solveur → vérificateur |
| Séance 4 (7–12 déc.) — Jalon 2 | MVP : CP-SAT et négociation fonctionnels sur la petite taille |
| Séance 5 (14–19 déc.) | Baseline revue, traduction LLM, premiers résultats |
| Séance 6 (21–26 déc.) — Jalon 3 | Comparaison sur les 3 tailles + perturbation |
| Séance 7 (28 déc.–2 janv.) | Répétition chronométrée |
| 3 janv. 2027 | Dépôt : code, rapport, supports, vidéo de secours |
| 4–7 janv. 2027 | Soutenance |

Une fiche d'avancement est déposée la veille de chaque séance [OFF].

## 8. Technologies envisagées

| Besoin | Choix |
|---|---|
| Langage | Python 3.12 |
| Solveur | OR-Tools CP-SAT [OFF, proposé] |
| SMA | Python pur [REC] (alternative : SPADE) |
| LLM | Ollama local, en cours d'évaluation sur GTX 1650 4 Go ; API gratuite en secours [REC] |
| Données | JSON |
| Reproductibilité | Docker Compose, graines fixées, versions figées [OFF N1] |
| Secrets | `.env` exclu du dépôt [OFF N2] |
| Tests | `pytest` |

## 9. Risques et parades

| Risque | Parade | Source |
|---|---|---|
| Négociation non convergente sur la grande taille | Limite de tours (5), qualité atteinte rapportée | [OFF] |
| Mauvaise traduction du LLM | Validation par schéma JSON, analyse des erreurs | [OFF] |
| Charge de travail d'un projet d'équipe réalisée seul | Périmètre minimal d'abord, extensions ensuite | [REC] |
| Retard initial | Cadrage et squelette regroupés pour la séance 3 | [REC] |
