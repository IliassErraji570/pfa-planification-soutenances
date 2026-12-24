# Attestation de reproduction des résultats de référence

> **Nature de ce document.** Il s'agit d'une **vérification de reproductibilité**, et non d'une nouvelle expérience scientifique. Aucun résultat historique n'a été modifié, aucune trace n'a été réécrite, aucun fichier n'a été écrit dans `results/`, `runs/` ou `data/`. Les calculs ont été refaits **en mémoire** et comparés aux valeurs enregistrées.

## 1. Ce qui a été vérifié

| Élément | Valeur |
|---|---|
| Date de la vérification | 10/12/2026 (exécutions à 21:23 puis 21:47, sur le code définitif des corrections ; résultats identiques) |
| Fichier historique de référence | `results/experiences/2026-11-29T19-47-08-972159_c592e7_experience_nlp_ollama_petite-moyenne-grande.json` |
| Lignes recalculées | Les **18** lignes « préférences de référence » du jeu « générateur » : 3 tailles (petite, moyenne, grande) × 3 graines (42, 123, 2026) × 2 méthodes (CP-SAT, Contract Net) |
| Champs comparés | `valide`, `score_Z`, `messages`, `statut_solveur`, `taux_preferences_souples`, `violations_dures`, `preferences_dures_respectees` |
| Résultat | **18 lignes sur 18 identiques**, sur les 7 champs |

Une première vérification identique (validité, score Z, messages, statut CP-SAT) avait été faite le même jour, avant les corrections de finalisation ; la seconde, ci-dessus, a été faite **après** ces corrections, ce qui montre qu'elles n'ont pas changé les résultats de référence.

## 2. Conditions de la vérification

| Condition | Valeur |
|---|---|
| Données | Instances régénérées par `planif.generateur.generer(taille, graine)`, modèle temporel historique **v1-60min** (créneaux d'1 h). Les empreintes SHA-256 des 9 instances sont égales à celles du fichier historique (test automatique `tests/test_temps.py::test_instances_v1_identiques_a_celles_des_experiences`). |
| CP-SAT | `limite_deterministe = 30` (valeur du fichier historique), 1 worker, graine du solveur = graine de l'instance |
| Contract Net | Paramètres par défaut du coordinateur (5 tours au maximum), comme dans l'expérience |
| Vérification | Vérificateur indépendant `planif.verificateur.verifier`, via `planif.demo.planifier` |
| Environnement | Windows 11 (10.0.26300), Python 3.12.3, OR-Tools 9.15.6755 |
| Version du code au moment de la vérification | empreinte `versions.code_sha256` = `9ba34bf0f323248e281e899fc3835f18130d3e402c9bfd5cc79d213248420cae` (périmètre : `planif/**/*.py`, `app/**/*.py`, `requirements.txt`, `pyproject.toml`) |
| Durée du recalcul | 99,4 s puis 98,3 s (dont environ 27 s par résolution CP-SAT de la grande taille) |

## 3. Valeurs recalculées (identiques aux valeurs historiques)

| Taille | Graine | Méthode | Valide | Statut CP-SAT | Score Z | Préférences souples satisfaites | Messages |
|---|---|---|---|---|---|---|---|
| petite | 42 | CP-SAT | oui | OPTIMAL | 27 | 50 % | — |
| petite | 42 | Contract Net | oui | — | 47 | 0 % | 688 |
| petite | 123 | CP-SAT | oui | OPTIMAL | 103 | 0 % | — |
| petite | 123 | Contract Net | oui | — | 103 | 0 % | 1 033 |
| petite | 2026 | CP-SAT | oui | OPTIMAL | 42 | 33 % | — |
| petite | 2026 | Contract Net | oui | — | 49 | 33 % | 343 |
| moyenne | 42 | CP-SAT | oui | OPTIMAL | 48 | 40 % | — |
| moyenne | 42 | Contract Net | oui | — | 81 | 20 % | 1 553 |
| moyenne | 123 | CP-SAT | oui | OPTIMAL | 22 | 67 % | — |
| moyenne | 123 | Contract Net | oui | — | 49 | 67 % | 780 |
| moyenne | 2026 | CP-SAT | oui | OPTIMAL | 39 | 57 % | — |
| moyenne | 2026 | Contract Net | oui | — | 62 | 43 % | 780 |
| grande | 42 | CP-SAT | oui | FEASIBLE | 52 | 78 % | — |
| grande | 42 | Contract Net | oui | — | 63 | 56 % | 1 920 |
| grande | 123 | CP-SAT | oui | FEASIBLE | 62 | 92 % | — |
| grande | 123 | Contract Net | oui | — | 78 | 54 % | 1 920 |
| grande | 2026 | CP-SAT | oui | FEASIBLE | 30 | 88 % | — |
| grande | 2026 | Contract Net | oui | — | 64 | 75 % | 1 920 |

(« — » : non applicable. Pourcentages arrondis ; les valeurs exactes sont dans le fichier historique.)

## 4. Limites de cette attestation

- **Périmètre limité.** Seules les 18 lignes « référence / générateur » ont été recalculées. Ne sont **pas** couvertes :
  - les 54 autres lignes de l'expérience (préférences traduites par le LLM et jeu « gold ») : la traduction par qwen2.5:3b n'est **pas totalement déterministe** (constat R-22), les relancer constituerait une nouvelle expérience ;
  - l'évaluation NLP sur les 53 phrases (A3) ;
  - l'expérience de perturbation (A4).
- **Temps de calcul non comparés.** Ils dépendent de la machine et de sa charge ; seuls les résultats (validité, qualité, messages, statuts) sont comparés.
- **Version du code historique.** Les résultats historiques citent le commit `d039f20` (amendé depuis en `6787b2c`) avec « modifications non commitées : True ». Le code exact qui les a produits n'est donc pas identifiable par Git. Cette attestation montre que le **code actuel** (empreinte ci-dessus) reproduit ces résultats, pas que le code est identique à celui de l'époque.
- **Une seule machine.** La reproduction a été faite sur la machine de développement ; la limite en temps déterministe rend CP-SAT indépendant de la vitesse de la machine, mais aucune vérification n'a été faite sur une autre machine.

## 5. Comment refaire cette vérification

Le recalcul ne nécessite aucune écriture. Exemple pour une ligne :

```powershell
.\.venv\Scripts\python.exe -c "from planif import demo; from planif.generateur import generer; i,p = generer('moyenne', 42); print(demo.indicateurs(demo.planifier(i, p, 'cpsat', graine=42, limite_deterministe=30.0)))"
```

Comparer `valide`, `score_Z`, `messages`, `statut_solveur`, `taux_souples` à la ligne correspondante du fichier historique (`jeu_phrases = generateur`, `source_preferences = reference`).
