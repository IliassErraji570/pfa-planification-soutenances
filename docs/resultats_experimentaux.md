# Résultats expérimentaux

Document **généré** par `python -m planif.rapport_resultats` à partir des fichiers listés en fin de document. Ne pas modifier les chiffres à la main.

**Points de lecture** (valables quels que soient les chiffres) :
- Un statut CP-SAT `FEASIBLE` signifie « optimalité non prouvée » : l'écart avec Contract Net n'est alors pas un écart à l'optimum.
- En mode `texte`, le solveur optimise avec les forces **traduites**, mais la satisfaction et Z sont mesurés avec la **référence**. Un taux supérieur à celui du mode `reference` ne signifie donc pas une meilleure traduction : les poids ne sont pas les mêmes.
- Un planning `texte` non valide signifie qu'une contrainte dure de la référence a été **manquée par la traduction** (le planificateur ne pouvait pas la connaître).
- Une graine par ligne de base, 3 graines : les écarts-types sont indicatifs, pas des intervalles de confiance.

## 1. Traduction des préférences (A3)

La baseline à règles n'est **pas** un LLM ; son score est optimiste (même auteur que les annotations).

| Métrique | qwen2.5:3b (LLM, 53 phrases) | baseline-regles-v1 (NON-LLM, 53 phrases) |
|---|---|---|
| taux_A3_global | 64.1% | 88.7% |
| traductions_exactes | 64.4% | 86.7% |
| exactitude_type | 82.2% | 91.1% |
| exactitude_cible | 75.6% | 88.9% |
| exactitude_durete | 68.9% | 88.9% |
| precision_contraintes_dures | 100.0% | 90.9% |
| rappel_contraintes_dures | 33.3% | 83.3% |
| faux_rejets | 8.9% | 2.2% |
| taux_rejet_ambigues | 62.5% | 100.0% |
| taux_json_valide | 88.7% | 100.0% |
| temps moyen / phrase (s) | 3.997 | n/a |

## 2. CP-SAT contre Contract Net, préférences de référence contre traduites (A2)

Traducteur : **ollama:qwen2.5:3b (LLM)**. Graines : [42, 123, 2026]. Validité et satisfaction mesurées contre la **référence**. Moyenne ± écart-type sur les graines ; Z seulement sur les plannings valides (entre parenthèses : mesures / total).

| Taille | Phrases | Méthode | Préférences | n | Valides | Souples satisfaites | Dures respectées | Z | Temps (s) | Messages | Acceptées / rejetées | Statut CP-SAT |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| grande | generateur | contract_net | reference | 3 | 3/3 | 61 % ± 12 % | 5/5 | 68.3 ± 8.4 | 0.009 ± 0.001 | 1920 ± 0 | — | — |
| grande | generateur | contract_net | texte | 3 | 3/3 | 77 % ± 23 % | 5/5 | 82.7 ± 19.4 | 0.008 ± 0.000 | 1920 ± 0 | 13.7 ± 1.2 / 0.3 ± 0.6 | — |
| grande | generateur | cpsat | reference | 3 | 3/3 | 86 % ± 7 % | 5/5 | 48.0 ± 16.4 | 27.368 ± 2.281 | n/a | — | FEASIBLE ×3 |
| grande | generateur | cpsat | texte | 3 | 3/3 | 94 % ± 6 % | 5/5 | 49.3 ± 14.7 | 28.042 ± 4.011 | n/a | 13.7 ± 1.2 / 0.3 ± 0.6 | FEASIBLE ×3 |
| grande | gold | contract_net | reference | 3 | 3/3 | 49 % ± 2 % | 10/10 | 177.0 ± 14.7 | 0.008 ± 0.000 | 1920 ± 0 | — | — |
| grande | gold | contract_net | texte | 3 | 2/3 | 43 % ± 9 % | 9/10 | 174.5 ± 21.9 (2/3) | 0.009 ± 0.001 | 1920 ± 0 | 15.3 ± 1.5 / 4.7 ± 1.5 | — |
| grande | gold | cpsat | reference | 3 | 3/3 | 69 % ± 7 % | 10/10 | 122.7 ± 40.1 | 26.631 ± 4.041 | n/a | — | FEASIBLE ×3 |
| grande | gold | cpsat | texte | 3 | 2/3 | 49 % ± 11 % | 9/10 | 145.5 ± 46.0 (2/3) | 32.007 ± 3.888 | n/a | 15.3 ± 1.5 / 4.7 ± 1.5 | FEASIBLE ×3 |
| moyenne | generateur | contract_net | reference | 3 | 3/3 | 43 % ± 23 % | 3/3 | 64.0 ± 16.1 | 0.003 ± 0.001 | 1038 ± 446 | — | — |
| moyenne | generateur | contract_net | texte | 3 | 3/3 | 28 % ± 19 % | 3/3 | 80.3 ± 15.5 | 0.005 ± 0.004 | 1563 ± 1359 | 7.7 ± 0.6 / 0.3 ± 0.6 | — |
| moyenne | generateur | cpsat | reference | 3 | 3/3 | 55 % ± 14 % | 3/3 | 36.3 ± 13.2 | 3.600 ± 2.069 | n/a | — | OPTIMAL ×3 |
| moyenne | generateur | cpsat | texte | 3 | 3/3 | 49 % ± 32 % | 3/3 | 46.7 ± 23.5 | 6.297 ± 2.997 | n/a | 7.7 ± 0.6 / 0.3 ± 0.6 | OPTIMAL ×3 |
| moyenne | gold | contract_net | reference | 3 | 3/3 | 14 % ± 25 % | 6/6 | 111.7 ± 26.6 | 0.003 ± 0.001 | 1041 ± 453 | — | — |
| moyenne | gold | contract_net | texte | 3 | 2/3 | 19 % ± 22 % | 5/6 | 103.5 ± 31.8 (2/3) | 0.003 ± 0.001 | 1041 ± 453 | 9.0 ± 0.0 / 3.0 ± 0.0 | — |
| moyenne | gold | cpsat | reference | 3 | 3/3 | 40 % ± 6 % | 6/6 | 65.7 ± 14.5 | 5.153 ± 4.304 | n/a | — | OPTIMAL ×3 |
| moyenne | gold | cpsat | texte | 3 | 2/3 | 19 % ± 22 % | 5/6 | 65.5 ± 10.6 (2/3) | 5.871 ± 4.233 | n/a | 9.0 ± 0.0 / 3.0 ± 0.0 | OPTIMAL ×3 |
| petite | generateur | contract_net | reference | 3 | 3/3 | 11 % ± 19 % | 1/1 | 66.3 ± 31.8 | 0.002 ± 0.001 | 688 ± 345 | — | — |
| petite | generateur | contract_net | texte | 3 | 3/3 | 0 % ± 0 % | 1/1 | 73.3 ± 37.3 | 0.002 ± 0.002 | 917 ± 716 | 4.7 ± 0.6 / 0.3 ± 0.6 | — |
| petite | generateur | cpsat | reference | 3 | 3/3 | 28 % ± 25 % | 1/1 | 57.3 ± 40.3 | 0.025 ± 0.007 | n/a | — | OPTIMAL ×3 |
| petite | generateur | cpsat | texte | 3 | 3/3 | 28 % ± 25 % | 1/1 | 61.3 ± 40.5 | 0.030 ± 0.019 | n/a | 4.7 ± 0.6 / 0.3 ± 0.6 | OPTIMAL ×3 |
| petite | gold | contract_net | reference | 3 | 3/3 | 22 % ± 19 % | 0/0 | 59.7 ± 8.1 | 0.002 ± 0.001 | 687 ± 342 | — | — |
| petite | gold | contract_net | texte | 3 | 3/3 | 32 % ± 3 % | 0/0 | 66.3 ± 12.1 | 0.002 ± 0.000 | 802 ± 197 | 5.7 ± 1.2 / 2.3 ± 1.2 | — |
| petite | gold | cpsat | reference | 3 | 3/3 | 53 % ± 27 % | 0/0 | 45.0 ± 13.1 | 0.040 ± 0.020 | n/a | — | OPTIMAL ×3 |
| petite | gold | cpsat | texte | 3 | 3/3 | 27 % ± 11 % | 0/0 | 52.7 ± 6.8 | 0.053 ± 0.029 | n/a | 5.7 ± 1.2 / 2.3 ± 1.2 | OPTIMAL ×3 |

Plannings non valides : **4** sur 72.
- moyenne / graine 123 / gold / cpsat / texte : 1 violation(s) dure(s), statut OPTIMAL (trace `2026-11-29T19-32-57-059487_aa4bd6_cpsat_texte_moyenne_seed123_gold`)
- moyenne / graine 123 / gold / contract_net / texte : 1 violation(s) dure(s), statut — (trace `2026-11-29T19-32-57-163732_350944_contract_net_texte_moyenne_seed123_gold`)
- grande / graine 123 / gold / cpsat / texte : 1 violation(s) dure(s), statut FEASIBLE (trace `2026-11-29T19-43-06-389118_1fb0fb_cpsat_texte_grande_seed123_gold`)
- grande / graine 123 / gold / contract_net / texte : 1 violation(s) dure(s), statut — (trace `2026-11-29T19-43-06-543636_da2c71_contract_net_texte_grande_seed123_gold`)

Contrôle : pour chaque (taille, graine, jeu), les 4 cas utilisent la même instance : **oui**.

## 3. Robustesse : perturbation et replanification (A4)

Graines : [42, 123, 2026] ; un enseignant perd une journée entière (H-11) ; μ = 20. CP-SAT : replanification complète avec pénalité de stabilité. Contract Net : réparation locale, ou renégociation complète stabilisée en repli. Déplacements et Z : plannings valides après perturbation seulement ; temps et messages : tous les cas.

| Taille | Méthode | n | Instance perturbée réalisable | Valides après | Déplacées | dont non touchées | Temps de replanification (s) | Messages de replanification | Z initial | Z après |
|---|---|---|---|---|---|---|---|---|---|---|
| grande | contract_net | 3 | 3/3 | 3/3 | 2.7 ± 1.5 | 0.0 ± 0.0 | 0.001 ± 0.000 | 97 ± 55 | 68.3 ± 8.4 | 79.0 ± 15.7 |
| grande | cpsat | 3 | 3/3 | 3/3 | 4.0 ± 1.0 | 0.0 ± 0.0 | 0.260 ± 0.012 | n/a | 48.0 ± 16.4 | 70.7 ± 21.5 |
| moyenne | contract_net | 3 | 3/3 | 3/3 | 6.7 ± 4.5 | 4.3 ± 3.8 | 0.006 ± 0.005 | 1632 ± 1361 | 64.0 ± 16.1 | 77.7 ± 20.6 |
| moyenne | cpsat | 3 | 3/3 | 3/3 | 5.3 ± 0.6 | 2.3 ± 1.5 | 0.053 ± 0.005 | n/a | 36.3 ± 13.2 | 57.0 ± 18.1 |
| petite | contract_net | 3 | 1/3 | 1/3 | 3.0 (1/3) | 1.0 (1/3) | 0.004 ± 0.002 | 1403 ± 582 | 66.3 ± 31.8 | 115.0 (1/3) |
| petite | cpsat | 3 | 1/3 | 1/3 | 1.0 (1/3) | 0.0 (1/3) | 0.015 ± 0.005 | n/a | 57.3 ± 40.3 | 115.0 (1/3) |

Modes de replanification utilisés :
- contract_net : `reparation_locale` ×4
- contract_net : `replanification_complete_stabilisee (repli apres echec de la reparation locale)` ×5
- cpsat : `replanification_complete_avec_penalite_de_stabilite` ×9

Scénarios en échec (planning initial non valide) : 0.

Perturbations rendant l'instance irréalisable (prouvé par CP-SAT) : 2.
- petite / graine 42 : E07 indisponible le J2
- petite / graine 2026 : E01 indisponible le J2

## 4. Provenance

| Fichier | SHA-256 (12 premiers caractères) | Commit | Modifs non commitées |
|---|---|---|---|
| `results/experiences/2026-11-29T19-47-08-972159_c592e7_experience_nlp_ollama_petite-moyenne-grande.json` | `98a1a6176fe2` | `d039f20` | True |
| `results/experiences/2026-11-29T19-26-41-556421_023202_experience_perturbation_petite-moyenne-grande.json` | `db5ec76bdfb8` | `d039f20` | True |
| `results/experiences/2026-11-29T19-15-53-770594_9ea4b8_traduction_ollama_gold.json` | `69f594f7bb0a` | `d039f20` | True |
| `runs/2026-11-28T21-20-31-358266_1e98de_traduction_regles_gold.json` | `b7901519cc2d` | `d039f20` | True |
