# Décisions et hypothèses

Ce document est la **référence unique** des choix du projet. Les autres documents du dossier `docs/cadrage/` renvoient aux identifiants ci-dessous (`O-x`, `H-x`, `R-x`).

Légende des statuts :

- **OFFICIEL** : écrit dans le cahier des charges (`docs/cahier_des_charges.pdf`).
- **HYPOTHÈSE** : valeur provisoire proposée car le cahier ne la précise pas. Elle doit être validée par l'encadrante.
- **RECOMMANDATION** : choix technique conseillé, que l'étudiant peut modifier s'il le justifie.

---

## 1. Exigences officielles retenues (rappel)

| ID | Contenu | Source |
|---|---|---|
| O-1 | Plus grande taille : ~60 soutenances, 20 enseignants, 5 salles, 5 jours. 3 tailles au total. | F1 |
| O-2 | Contraintes dures : pas de double réservation d'enseignant ou de salle, jury complet, encadrant présent. | F2 |
| O-3 | Préférences : créneaux souhaités, regroupement des soutenances d'un même enseignant. | F2 |
| O-4 | Baseline centralisée OR-Tools CP-SAT. | F3 |
| O-5 | Agents enseignants et agents salles, protocole Contract Net (appel d'offres, propositions, attribution). | F4 |
| O-6 | Agent LLM : texte libre vers contraintes vérifiables. | F5 |
| O-7 | Vérificateur indépendant de chaque planning. | F6 |
| O-8 | Comptage des messages et du temps de calcul. | F7 |
| O-9 | Perturbation : un enseignant devient indisponible, les deux approches replanifient. | F8 |
| O-10 | Reproductibilité, secrets exclus, données fictives, coût nul, traçabilité, actions sensibles simulées. | N1–N6 |
| O-11 | Au moins 50 phrases de préférences étiquetées. | A3, livrables |

## 2. Hypothèses à valider avec l'encadrante

| ID | Sujet | Valeur provisoire | Justification |
|---|---|---|---|
| H-1 | Taille du jury | **3 membres**, encadrant inclus | Usage courant. Charge totale : 60 × 3 = 180 participations pour 20 enseignants, soit 9 chacun en moyenne. C'est faisable sur 30 créneaux. |
| H-2 | Composition du jury | **Fixée par le générateur** (le solveur choisit seulement créneau et salle). Composition par le solveur = extension possible. | Le problème reste lisible et le modèle beaucoup plus petit. Contract Net reste naturel : une tâche = placer une soutenance. |
| H-3 | Durée d'un créneau | **1 h** (soutenance + questions + transition) | Une soutenance PFA dure environ 25 à 40 min. Une marge facilite le calcul. |
| H-4 | Créneaux par jour | **6** : 08:30, 09:30, 10:30 (matin) ; 14:00, 15:00, 16:00 (après-midi) | Découpage matin / après-midi utile pour des phrases comme « pas le vendredi après-midi ». |
| H-5 | Les 3 tailles | Petite : 15 soutenances, 8 enseignants, 2 salles, 2 jours. Moyenne : 30, 12, 3, 3. Grande : 60, 20, 5, 5 (officielle). | Capacité salles (salles × créneaux) ≥ 1,6 × le nombre de soutenances : 24/15, 54/30, 150/60. Charge maximale d'un enseignant < créneaux disponibles. |
| H-6 | Encadrement | Chaque soutenance a **1 encadrant**. Répartition équilibrée : environ 3 soutenances par enseignant pour la grande taille. | Le cahier ne précise pas le nombre de soutenances par encadrant. |
| H-7 | Indisponibilités | Chaque enseignant a des indisponibilités fictives générées, traitées comme **contraintes dures**. | Nécessaire pour donner un sens à F8. Les vraies disponibilités sont hors périmètre ; les données sont fictives. |
| H-8 | Statut des préférences en texte libre | **Contraintes souples** (préférences pondérées). Une phrase traduite peut aussi produire une indisponibilité dure si elle est explicite, par exemple « je suis absent jeudi ». | F2 classe les créneaux souhaités dans les préférences. |
| H-9 | Mesure du regroupement | Nombre de **jours de présence** d'un enseignant. Satisfait si ce nombre égale le minimum possible : ⌈charge / 6⌉, borné par ses jours disponibles. | Mesure simple, explicable et calculable par le vérificateur. |
| H-10 | Salles | Salles **identiques**, sans capacité ni équipement. | Le cahier ne cite aucune caractéristique de salle. |
| H-11 | Perturbation | Un enseignant tiré au hasard (graine fixée) devient indisponible **une journée entière** où il a au moins une soutenance. | Scénario réaliste qui oblige à déplacer des soutenances. |
| H-12 | Validité d'un planning | Un planning est déclaré **valide** seulement si toutes les soutenances sont placées et si le vérificateur ne relève aucune violation dure. | Nécessaire pour appliquer A1. |

## 3. Recommandations techniques

| ID | Sujet | Recommandation | Alternatives |
|---|---|---|---|
| R-1 | Langage | Python 3.12 (déjà installé) | — |
| R-2 | Framework multi-agents | **Python pur** (agents = objets, bus de messages synchrone) pour le squelette et le MVP | SPADE (vrais agents XMPP, plus lourd à installer), Mesa (orienté simulation à pas de temps, moins adapté à un protocole de messages) |
| R-3 | Agent coordinateur | **Un coordinateur** joue le rôle de *manager* Contract Net | Voir `architecture_technique.md` §4.2 |
| R-4 | Limite de négociation | **5 tours maximum**, paramètre expérimental | À faire varier : 1, 3, 5, 10 |
| R-5 | LLM | **Ollama local** à privilégier, sous réserve de test (voir §4) | API gratuite (Groq, Gemini, OpenRouter) |
| R-6 | Format des données | **JSON** pour instances, plannings, préférences et résultats | CSV pour les tableaux de résultats exportés |
| R-7 | Installation | **docker compose** (Docker présent sur la machine) + script `run_all` | Script unique avec `venv` |
| R-8 | Validation des données | Dataclasses ou `pydantic` + schéma JSON pour les sorties du LLM | — |
| R-9 | Paramètres CP-SAT | `random_seed` fixé, `num_workers = 1` pour les mesures reproductibles, limite de temps 60 s | Plusieurs workers dans une expérience séparée |
| R-10 | Dépôt | GitHub privé, `.env` dans `.gitignore`, `.env.example` versionné | GitLab |
| R-11 | Organisation | Projet réalisé **seul** : l'étudiant tient tous les rôles. Les commits sont donc tous les siens. | — |

## 4. Choix du LLM : comparaison

Matériel constaté le 28/11/2026 : 23,8 Go de RAM, Intel i5-10500H, **NVIDIA GTX 1650 (4 Go de VRAM)**. Ollama **n'est pas encore installé**.

| Critère | Ollama local | API gratuite |
|---|---|---|
| Coût (N4) | Nul | Nul dans la limite des quotas |
| Secrets (N2) | Aucune clé | Clé à protéger dans `.env` |
| Reproductibilité (N1) | Modèle et version figés, `temperature = 0`, `seed` | Le modèle distant peut changer sans préavis |
| Confidentialité | Données locales | Données envoyées à un tiers (fictives, donc acceptable) |
| Qualité | Correcte pour un modèle de 3 à 8 milliards de paramètres sur une tâche simple | Souvent meilleure |
| Vitesse | Modèle de 3–4 milliards de paramètres : tient dans les 4 Go de VRAM. Modèle de 7–8 milliards (quantifié Q4, ~5 Go) : partiellement sur CPU, plus lent mais utilisable pour 50 phrases | Rapide, mais limites de requêtes |
| Sortie JSON | Paramètre `format` avec schéma JSON | Selon le fournisseur |

**Recommandation provisoire :** installer Ollama, tester un modèle de 3–4 milliards et un de 7–8 milliards sur 10 phrases. Garder une API gratuite comme plan de secours. La décision finale sera prise après ce test.

## 5. Questions à poser à l'encadrante

1. Taille et composition du jury (H-1, H-2). Le jury doit-il être composé par le système ?
2. Durée des soutenances et découpage des créneaux (H-3, H-4).
3. Les deux petites tailles sont-elles libres (H-5) ?
4. Les indisponibilités générées peuvent-elles être des contraintes dures (H-7) ?
5. Définition attendue du « taux de préférences satisfaites » (H-9, `protocole_evaluation.md`).
6. Rattrapage : la note de cadrage, prévue en séance 2, peut-elle être remise en séance 3 ?
7. Projet réalisé seul : le périmètre ou les attentes sont-ils ajustés ?

## 6. Mises à jour v0.2 (implémentation du 28/11/2026)

| ID | Statut | Contenu |
|---|---|---|
| H-9 (révisée) | HYPOTHÈSE | Le regroupement est mesuré par les jours de présence **réels**. La borne ⌈charge/6⌉ et la borne du vérificateur (qui tient compte des disponibilités) sont des bornes inférieures, **pas** le minimum réalisable. On rapporte l'écart à la borne, sans le présenter comme un échec. |
| H-13 | HYPOTHÈSE | En attendant le LLM, le générateur produit les préférences **directement en JSON**, à partir de modèles de phrases. Le texte est conservé dans `texte_source`. Source tracée : `simulation_generateur (LLM non intégré)`. |
| H-14 | HYPOTHÈSE | Les préférences dures issues du texte (« Je suis absent le jeudi matin ») sont des contraintes dures (CD7) pour les deux approches. |
| R-12 | RECOMMANDATION | CP-SAT avec salles agrégées par défaut (H-10). |
| R-13 | RECOMMANDATION | Contract Net : tour = renégociation complète, en traitant d'abord les soutenances en échec (« squeaky wheel »). Confirmation atomique en deux temps : réservation temporaire, puis confirmation ou annulation. |
| R-2 (précisée) | RECOMMANDATION | Docker non fourni pour l'instant : le service Docker n'était pas démarré. L'installation est locale, avec un venv et `requirements.txt` aux versions figées. |

## 7. Mises à jour v0.3 : perturbation et replanification (28/11/2026)

| ID | Statut | Contenu |
|---|---|---|
| H-11 (précisée) | HYPOTHÈSE | Le couple (enseignant, jour) est tiré avec une graine (`--graine-perturbation`, par défaut celle de l'instance). On le choisit parmi les couples où l'enseignant siège ce jour-là dans **les deux** plannings initiaux, sinon dans celui de CP-SAT seulement (champ `portee`). |
| H-15 | HYPOTHÈSE | Une soutenance est « déplacée » si son **créneau** change. Un changement de salle seule est compté à part, car les salles sont identiques (H-10). |
| R-14 | RECOMMANDATION | Replanification CP-SAT : **le problème complet est résolu à nouveau** (ce n'est pas une réparation locale). Chaque soutenance qui quitte son créneau coûte μ = 20 (formalisation §6). Le planning initial sert d'indication de départ (`AddHint`). Une soutenance garde sa salle si elle est libre. Un statut `OPTIMAL` vaut pour l'objectif de replanification, **stabilité comprise**, et non pour l'objectif d'origine. |
| R-15 | RECOMMANDATION | Replanification Contract Net : **réparation locale** d'abord. L'enseignant annonce son indisponibilité (INFORM), le coordinateur libère les soutenances touchées (REJECT-PROPOSAL « liberer »), et seules celles-ci sont renégociées. Si l'une échoue, **repli sur une renégociation complète stabilisée** : les soutenances touchées passent d'abord, et les autres paient le même μ = 20 si elles quittent leur créneau initial. Le mode utilisé est enregistré dans `mode_replanification`. |
| R-16 | RECOMMANDATION | Une perturbation peut rendre l'instance irréalisable : c'est fréquent pour la petite taille, qui n'a que 2 jours. CP-SAT le prouve (INFEASIBLE). Le scénario le signale et ne présente aucun résultat comme valide. |
