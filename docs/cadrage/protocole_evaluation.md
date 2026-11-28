# Protocole d'évaluation

Objectif : comparer CP-SAT et Contract Net **sur les mêmes instances**, de manière reproductible. Ce protocole couvre les critères d'acceptation officiels A1 à A4.

---

## 1. Plan d'expérience

| Élément | Valeur | Statut |
|---|---|---|
| Tailles | petite, moyenne, grande | 3 tailles : OFFICIEL (F1). Valeurs : H-5 |
| Instances par taille | 5 graines : 1, 2, 3, 4, 5 | RECOMMANDATION |
| Approches | `cpsat`, `contract_net` | OFFICIEL |
| Préférences | Le même `preferences.json` (traduit une fois par le LLM) pour les deux approches | RECOMMANDATION |
| CP-SAT | Limite de 60 s, `num_workers = 1`, `random_seed` fixé | R-9 |
| Contract Net | `max_tours = 5`. Variation étudiée : 1, 3, 5, 10 | R-4 |
| Répétitions | 3 par couple (instance, approche) pour les temps. On garde la médiane. | RECOMMANDATION |

Résultats présentés sous forme de moyenne ± écart-type par taille et par approche.

## 2. Métriques

| Métrique | Définition | Critère |
|---|---|---|
| **Validité** | Le vérificateur ne relève aucune violation de CD1–CD6 et toutes les soutenances sont placées (H-12) | A1 |
| Violations dures | Nombre de violations par type, pour expliquer un planning non valide | A1 |
| **Taux de préférences satisfaites** | (préférences `eviter` / `souhaiter` avec v(p) = 0, plus enseignants dont le regroupement est satisfait) ÷ (nombre de préférences `eviter` / `souhaiter` + nombre d'enseignants qui siègent dans au moins un jury). Les deux sous-taux sont aussi rapportés séparément. | A2 |
| Score pondéré | Valeur de Z (objectif CP-SAT) recalculée par le vérificateur pour les deux plannings | A2 (complément) |
| **Temps de calcul** | Temps réel mesuré avec `time.perf_counter()`, de la réception de l'instance au planning. Traduction LLM exclue et mesurée à part. | A2, F7 |
| **Nombre de messages** | Messages passés par le bus du SMA, par performatif. CP-SAT : 0 par construction (« non applicable »). | A2, F7 |
| Tours utilisés | Nombre de tours de négociation | Analyse |
| Écart à CP-SAT | (Z_contract_net − Z_cpsat) ÷ Z_cpsat, si CP-SAT est `OPTIMAL` | Analyse |

**Point d'honnêteté pour l'oral.** Le taux de satisfaction est calculé **par le vérificateur**, pas par chaque approche elle-même.

## 3. Traduction des préférences (A3)

| Élément | Définition |
|---|---|
| Jeu de test | ≥ 50 phrases étiquetées à la main (voir §5) |
| Traduction correcte | JSON valide **et** champs `traduisible`, `type`, `dure`, `cible` identiques à l'étiquette de référence (`force` exclue, car trop subjective) |
| Métriques | Taux de traductions correctes (A3), exactitude par champ, taux de JSON invalides |
| Analyse d'erreurs | Classement des erreurs : mauvais jour, mauvaise période, type inversé, hors périmètre mal détecté |
| Paramètres | Modèle et tag, `temperature = 0`, `seed`, version du prompt (tous tracés, N5) |

## 4. Robustesse : perturbation (A4, F8)

1. Planifier l'instance (planning initial validé).
2. Tirer, avec une graine, un enseignant et un jour où il siège (H-11).
3. Rendre ce jour indisponible pour lui.
4. Replanifier avec chaque approche, en partant de son propre planning initial.
5. Mesurer :
   - le **nombre de soutenances déplacées** (créneau ou salle changé) ;
   - le **temps de replanification** ;
   - les messages (pour le SMA) ;
   - la validité et le taux de préférences après replanification.

## 5. Méthode pour les 50 phrases étiquetées

Ces phrases seront rédigées à l'étape suivante (prompt 3 ou ultérieur).

1. **Rédiger un guide d'annotation** d'une page avant d'écrire les phrases. Il fixe les règles d'étiquetage, par exemple : « après-midi » = C4–C6 ; « en fin de semaine » = J4 et J5.
2. **Couvrir 8 catégories** de façon équilibrée (environ 6 phrases chacune) :
   - jour à éviter ;
   - demi-journée à éviter ;
   - heure précise ;
   - période souhaitée ;
   - regroupement ;
   - indisponibilité explicite (dure) ;
   - phrase composée (deux contraintes) ;
   - phrase hors périmètre ou ambiguë (`traduisible = false`).
3. **Varier la forme** : registre poli ou familier, négations, fautes de frappe, synonymes (« vendredi PM », « en fin de journée »).
4. **Étiqueter à la main avant de lancer le LLM**, pour éviter d'être influencé par ses sorties. Stocker les étiquettes dans `data/gold/preferences_gold.json` (même schéma que `modele_donnees.md` §6).
5. **Séparer les exemples** : les quelques exemples donnés dans le prompt du LLM (*few-shot*) ne font **pas** partie des 50 phrases de test.
6. **Relire** les étiquettes après 24 h. Comme le projet est réalisé seul, aucun double annotateur n'est possible. Cette limite sera signalée dans le rapport.

## 6. Traçabilité (N5)

Chaque exécution écrit `runs/<run_id>.json` (format dans `modele_donnees.md` §9) avec :
- date ;
- commit Git ;
- approche ;
- instance et graine ;
- paramètres ;
- modèle LLM ;
- résultats.

Les tableaux du rapport sont **régénérés à partir de ces traces**, jamais recopiés à la main.

## 7. Corrections v0.2 (implémentation du 28/11/2026)

- **Taux de préférences souples** : nombre de préférences `eviter`/`souhaiter` souples avec v(p) = 0, divisé par leur nombre total. Le regroupement n'est **plus** mélangé à ce taux.
- **Regroupement** : rapporté à part. On donne les jours réels par enseignant, le nombre d'enseignants à la borne inférieure et l'écart total à la borne (voir formalisation §7).
- **Préférences dures** : rapportées comme « respectées / total ». Toute violation rend le planning non valide (CD7).
- **Écart relatif** :
  - si le score de référence vaut 0, l'écart relatif n'est pas défini ; on donne l'écart absolu ;
  - si CP-SAT est `FEASIBLE`, on parle d'« écart à la meilleure solution connue », pas d'écart à l'optimum ;
  - un planning non valide n'est pas comparé en qualité.
- **Messages CP-SAT** : notés `null` (non applicable), et non 0.
