# Rapport final — BROUILLON

> **Statut : brouillon à relire, compléter et valider par l'étudiant.**
> Rédigé le 10/12/2026 à partir des documents et des résultats présents dans le dépôt. Tous les chiffres proviennent de `docs/resultats_experimentaux.md` (généré depuis `results/experiences/`), de `docs/attestation_reproduction.md` ou de tests exécutés ; la source est indiquée à chaque fois.
>
> Légende :
> - **⚠ À COMPLÉTER** : information que seul l'étudiant peut fournir (noms, dates de séances, validations de l'encadrante, captures d'écran).
> - **⚠ À VALIDER** : formulation ou interprétation à confirmer.
> - Rien n'a été inventé : aucune date de séance, aucune validation de l'encadrante, aucune fiche de suivi, aucun résultat.
>
> Longueur visée : 20 à 30 pages une fois mis en page (figures et tableaux compris). ⚠ À COMPLÉTER : mise en page, figures (captures de l'application, graphiques de l'espace scientifique), numérotation.

---

## Page de garde

- Titre : *Planifier 60 soutenances : négociation Contract Net entre agents contre solveur CP-SAT, avec préférences exprimées en texte libre*
- École : EMSI — Projets encadrés S9, 2026/2027 — Filière IA & Data (I3)
- Encadrement : Pr. Lalla Amina Charaf
- Réalisation : ⚠ À COMPLÉTER (nom de l'étudiant ; le projet a été mené seul, d'après la note de cadrage)
- Date de dépôt : ⚠ À COMPLÉTER (échéance du cahier des charges : 3 janvier 2027)

---

## Résumé

Ce projet compare, sur les mêmes données fictives, deux manières de planifier des soutenances de fin d'études : une planification **centralisée** par le solveur de programmation par contraintes OR-Tools CP-SAT, et une planification **décentralisée** par négociation entre agents selon le protocole Contract Net. Les préférences des enseignants, exprimées en texte libre, sont traduites en contraintes vérifiables par un modèle de langage local (qwen2.5:3b via Ollama), sous validation humaine. Un vérificateur indépendant contrôle chaque planning.

Sur 3 tailles d'instances (15, 30 et 60 soutenances) et 3 graines, tous les plannings produits à partir des préférences de référence sont valides. CP-SAT obtient la meilleure qualité (score de pénalité Z plus faible) mais ne prouve pas l'optimum sur la grande taille dans la limite de calcul ; Contract Net est plus rapide de plusieurs ordres de grandeur, au prix d'une qualité moindre et d'un grand nombre de messages. Le LLM atteint 64,1 % de traductions correctes sur 53 phrases annotées, avec une précision de 100 % mais un rappel de 33 % sur les contraintes strictes, ce qui rend la validation humaine indispensable. Après la perte d'une journée par un enseignant, les deux méthodes replanifient en déplaçant peu de soutenances. Les 18 résultats de référence ont été recalculés à l'identique le 10/12/2026.

⚠ À VALIDER : formulation du résumé.

---

## 1. Introduction

### 1.1 Contexte

Planifier des soutenances demande de concilier les disponibilités des enseignants, les salles, les jurys et les préférences de chacun (cahier des charges, §1). Un solveur centralisé le fait bien, mais suppose que toutes les informations soient réunies et formalisées. Une approche multi-agents laisse chaque acteur négocier pour lui-même ; elle s'adapte mieux aux changements, mais sa qualité doit être mesurée.

Les préférences sont souvent exprimées en langage naturel (« pas le vendredi après-midi ») : il faut les traduire en contraintes exploitables, ce qui introduit un risque d'erreur de traduction.

### 1.2 Problématique

Sur les mêmes données fictives, quel compromis entre qualité, temps de calcul et communication offre une négociation décentralisée, par rapport à un solveur centralisé ? (note de cadrage, §1)

### 1.3 Objectifs (cahier des charges, §2)

1. Formaliser les contraintes dures et les préférences.
2. Implémenter un solveur CP-SAT comme référence.
3. Implémenter une négociation entre agents avec le protocole Contract Net.
4. Traduire des préférences en texte libre en contraintes avec un LLM.
5. Comparer la qualité, le temps et le nombre de messages.

### 1.4 Organisation du document

Le chapitre 2 rappelle le cahier des charges et le périmètre ; le chapitre 3 présente la modélisation ; les chapitres 4 à 9 décrivent l'architecture et chaque composant ; le chapitre 10 présente le protocole expérimental et le chapitre 11 les résultats ; le chapitre 12 décrit l'application de gestion ; les chapitres 13 à 15 traitent de la qualité, de la sécurité et des limites.

---

## 2. Cahier des charges et périmètre

### 2.1 Exigences

| Exigence | Contenu (cahier des charges) |
|---|---|
| F1 | Générateur de données fictives en 3 tailles ; la plus grande compte environ 60 soutenances, 20 enseignants, 5 salles et 5 jours |
| F2 | Contraintes dures : pas de double réservation d'enseignant ou de salle, jury complet, encadrant présent. Préférences : créneaux souhaités, regroupement des soutenances d'un même enseignant |
| F3 | Baseline centralisée avec OR-Tools CP-SAT |
| F4 | Agents enseignants et agents salles qui négocient avec Contract Net : appel d'offres, propositions, attribution |
| F5 | Agent LLM qui traduit des préférences en texte libre en contraintes vérifiables |
| F6 | Vérificateur indépendant qui contrôle chaque planning produit |
| F7 | Comptage des messages échangés et du temps de calcul |
| F8 | Scénario de perturbation : un enseignant devient indisponible, et les deux approches replanifient |
| N1 | Reproductibilité : installation par docker compose ou script unique, versions figées, graines fixées |
| N2 | Aucune clé d'API ni mot de passe dans le dépôt ; `.env` exclu |
| N3 | Données publiques ou fictives uniquement |
| N4 | Coût nul (modèles locaux) |
| N5 | Chaque exécution d'évaluation est enregistrée (date, version du code, modèle, paramètres) |
| N6 | Toute action à effet réel est simulée ou soumise à validation humaine |
| A1 | Toutes les contraintes dures respectées dans chaque planning déclaré valide, selon le vérificateur indépendant |
| A2 | Pour chaque taille : taux de préférences satisfaites, temps de calcul et nombre de messages, face à CP-SAT |
| A3 | Taux de préférences correctement traduites, sur au moins 50 phrases étiquetées |
| A4 | Scénario de perturbation : nombre de soutenances déplacées et temps de replanification, pour les deux approches |

### 2.2 Périmètre

Inclus : données fictives en 3 tailles, solveur, système multi-agents, vérificateur indépendant, agent de traduction. Hors périmètre : vraies disponibilités, intégration au système d'information de l'école, **interface graphique avancée**.

**Écart assumé.** Le projet comporte une application de gestion Streamlit assez complète (chapitre 12). Elle n'est pas exigée par le cahier des charges ; elle sert à la démonstration et à illustrer l'usage administratif. Les critères d'acceptation A1 à A4 sont évalués par la chaîne expérimentale (`planif/`), indépendamment de cette application. ⚠ À VALIDER : justification de cet écart auprès de l'encadrante.

### 2.3 Organisation

D'après la note de cadrage (§7), le projet a été réalisé **seul** alors que le sujet était prévu pour une équipe ; l'étudiant a assuré tous les rôles. ⚠ À COMPLÉTER : déroulé réel des séances, jalons atteints, retours de l'encadrante (seule la fiche de la séance 3 est présente : `docs/avancement_seance3.md`).

---

## 3. Modélisation

La formalisation complète est dans `docs/cadrage/formalisation_contraintes.md` ; les hypothèses dans `docs/cadrage/decisions_et_hypotheses.md`.

### 3.1 Hypothèses principales

| ID | Hypothèse |
|---|---|
| H-1, H-2 | Jury de 3 membres, fixé à la génération, encadrant inclus |
| H-3, H-4 | Expériences : créneaux d'1 h, 6 par jour. Application de gestion : créneaux de 30 min, 12 par jour (08:30–11:30, 14:00–17:00) |
| H-7 | Indisponibilités fictives traitées comme contraintes dures |
| H-10 | Salles identiques |
| H-11 | Perturbation : un enseignant perd une journée entière |

⚠ À COMPLÉTER : ces hypothèses ont-elles été validées par l'encadrante ? (la fiche de la séance 3 les mentionne comme « à faire valider »).

### 3.2 Ensembles et variables

Soutenances S, enseignants E, salles R, jours D, créneaux de la semaine T. Chaque soutenance s a un encadrant enc(s) et un jury J(s) de taille K = 3 avec enc(s) ∈ J(s). Variables : a(s,t) ∈ {0,1} vaut 1 si s a lieu au créneau t ; g(e,d) ∈ {0,1} vaut 1 si l'enseignant e est présent le jour d.

### 3.3 Contraintes dures

| ID | Règle | Formulation |
|---|---|---|
| CD1 | Chaque soutenance est placée exactement une fois | ∀s : Σ_t a(s,t) = 1 |
| CD2 | Une salle accueille au plus une soutenance par créneau | ∀t : Σ_s a(s,t) ≤ \|R\| (salles agrégées, H-10) |
| CD3 | Un enseignant siège à au plus une soutenance par créneau | ∀e, ∀t : Σ_{s ∈ S(e)} a(s,t) ≤ 1 |
| CD4 | Jury complet | Garanti par les données (J(s) fixé, de taille K) ; contrôlé par le vérificateur |
| CD5 | Encadrant présent | enc(s) ∈ J(s), dans les données ; contrôlé par le vérificateur |
| CD6 | Aucun membre ne siège pendant une indisponibilité | ∀s, ∀e ∈ J(s), ∀t ∈ Indisp(e) : a(s,t) = 0 |
| CD7 | Préférence **stricte** issue du texte | `eviter` : a(s,t) = 0 pour t ∈ T_p ; `souhaiter` : a(s,t) = 0 pour t ∉ T_p |

### 3.4 Préférences souples et objectif

- PS1 (éviter) : v(p) = nombre de participations de e_p dans T_p.
- PS2 (souhaiter) : v(p) = nombre de participations hors de T_p.
- PS3 (regroupement) : nombre de jours de présence réels de chaque enseignant.

Objectif : minimiser Z = Σ_p ω_p · v(p) + Σ_e λ_e · (jours de présence), avec ω = 10 / 5 / 2 selon la force (forte / moyenne / faible) et λ = 3 (hypothèses expérimentales). Le score Z **comparé entre méthodes est recalculé par le vérificateur**, à partir des jours réels moins une borne inférieure ; il diffère de l'objectif interne de CP-SAT d'une constante.

### 3.5 Deux modèles temporels

| Modèle | Utilisation | Créneaux |
|---|---|---|
| `v1-60min` | Toutes les expériences scientifiques (A2, A3, A4) | 6 par jour (1 h) |
| `v2-30min` | Application de gestion | 12 par jour (30 min) |

Les deux modèles coexistent sans se mélanger : le générateur produit, par défaut, exactement les mêmes instances v1 qu'à l'époque des expériences (empreintes SHA-256 identiques, testé), et les états de travail de l'application sont suffixés `_v2-30min`. **Les résultats des deux modèles ne doivent pas être comparés directement** (voir §12.4).

---

## 4. Architecture

Le code est organisé en deux parties (README, « Organisation du code ») :

- `planif/` : la logique (modèle de données, générateur, solveur, système multi-agents, traduction, vérificateur, évaluation, perturbation, expériences, application) ;
- `app/` : l'application Streamlit.

Principes :
1. **Mêmes entrées pour les deux méthodes** : instance et préférences identiques, planning au même format JSON.
2. **Vérificateur indépendant** : il travaille sur le JSON brut et n'importe aucune logique de résolution (seulement des constantes de poids).
3. **Traçabilité** : chaque exécution d'expérience écrit une trace `runs/<run_id>.json` qui n'est jamais écrasée.
4. **Séparation** des résultats scientifiques (`results/`, `runs/`) et des exécutions de l'application (`data/operations/`).

⚠ À COMPLÉTER : schéma d'architecture (figure).

---

## 5. Génération des données (F1)

Le générateur (`planif/generateur.py`) est déterministe pour une graine donnée.

| Taille | Soutenances | Enseignants | Salles | Jours |
|---|---|---|---|---|
| petite | 15 | 8 | 2 | 2 |
| moyenne | 30 | 12 | 3 | 3 |
| grande | 60 | 20 | 5 | 5 |

Il produit des jurys équilibrés de 3 membres (encadrant inclus), des indisponibilités par demi-journée, des préférences souples, strictes et composées, et contrôle des conditions **nécessaires** de réalisabilité (`planif/coherence.py`), qui ne prouvent jamais la réalisabilité : seul CP-SAT le peut. Les données sont entièrement fictives (« Étudiant 001 », « Enseignant 01 »), conformément à N3.

---

## 6. Solveur centralisé CP-SAT (F3)

Implémentation : `planif/solveur_cpsat.py`.

- **Salles agrégées** (H-10) : le solveur décide du créneau de chaque soutenance avec au plus |R| soutenances par créneau, puis numérote les salles. Cela supprime les solutions symétriques. Le modèle littéral x(s,t,r) reste disponible ; les tests vérifient que les deux modèles donnent le même optimum.
- **Contrainte redondante** : chaque enseignant est présent au moins ⌈charge / |C|⌉ jours ; elle n'enlève aucune solution.
- **Statuts** : OPTIMAL (optimum prouvé), FEASIBLE (solution valide, optimalité non prouvée), INFEASIBLE (aucune solution, prouvé), UNKNOWN (aucune solution trouvée dans la limite). FEASIBLE n'est jamais présenté comme optimal.
- **Reproductibilité** : limite en *temps déterministe* (30 unités dans les expériences), 1 worker, graine fixée. Un garde-fou en temps réel (120 s) marque le résultat comme non reproductible s'il se déclenche.
- **Replanification** : le problème complet est résolu à nouveau, avec une pénalité μ = 20 par soutenance déplacée et l'ancien planning comme point de départ (`AddHint`).

---

## 7. Négociation Contract Net (F4, F7)

Implémentation : `planif/sma/` (agents, messages, coordinateur).

- **Agents** : un agent par salle et un agent par enseignant, chacun avec son agenda (réservations confirmées et temporaires). Les préférences des enseignants restent **privées** : l'agent ne communique qu'un coût par créneau, calculé avec les mêmes poids que CP-SAT.
- **Protocole, pour chaque soutenance** :
  1. appel d'offres (CFP) aux salles, qui répondent PROPOSE (créneaux libres) ou REFUSE ;
  2. appel d'offres aux 3 membres du jury, qui répondent PROPOSE (coût par créneau) ou REFUSE ;
  3. choix du créneau et de la salle de coût total minimal ;
  4. ACCEPT-PROPOSAL à la salle et au jury, qui répondent INFORM (réservation temporaire) ou FAILURE ;
  5. si tous acceptent, INFORM « confirmer » ; sinon REJECT-PROPOSAL « annuler » (rien n'est gardé à moitié), puis option suivante ;
  6. REJECT-PROPOSAL aux salles non retenues.
- **Tours** : les soutenances en échec passent en tête au tour suivant (au plus 5 tours, parade du cahier des charges contre la non-convergence).
- **Comptage (F7)** : le bus est le seul moyen de communication ; il compte chaque message et chaque réponse, par performatif.
- **Replanification** : réparation locale (seules les soutenances touchées sont renégociées) ; en cas d'échec, renégociation complète stabilisée avec la même pénalité μ que CP-SAT.

**Limite importante.** Il s'agit d'une **simulation séquentielle et synchrone** dans un seul processus : pas de parallélisme ni de réseau, et un coordinateur central joue le rôle de manager. Ce choix (« implémentation Python ») est autorisé par le cahier des charges (§6) ; il doit être justifié. ⚠ À VALIDER : justification retenue (simplicité, mesure exacte des messages, reproductibilité).

**Observation sur les messages.** Sans conflit, le nombre de messages par soutenance est constant : 1 920 messages pour 60 soutenances (32 par soutenance avec 5 salles) et 780 pour 30 soutenances (26 par soutenance avec 3 salles), d'après les résultats recalculés (`docs/attestation_reproduction.md`). Le nombre de messages reflète donc d'abord la structure du protocole, puis le nombre de conflits à résoudre.

---

## 8. Traduction des préférences par un LLM (F5, N4, N6)

Implémentation : `planif/nlp/`.

- **Modèle** : qwen2.5:3b, local, via Ollama (coût nul, aucune clé d'API). Il a été choisi le 29/11/2026 face à llama3.2:3b : sur un sous-ensemble de 14 phrases, 71 % de traductions exactes contre 57 %, et aucune fausse contrainte dure (décision R-21). ⚠ À VALIDER : ce choix a été fait sur un sous-ensemble du même jeu de phrases que l'évaluation finale, ce qui introduit un léger biais de sélection, à mentionner.
- **Sortie structurée** : un schéma JSON strict est imposé à Ollama (`format`) et revérifié par un validateur écrit à la main (`planif/nlp/schema.py`).
- **Rejets explicites** (jamais de réparation silencieuse) : JSON illisible, JSON non conforme, phrase non traduisible (ambiguë ou hors périmètre), jour hors calendrier (samedi, dimanche, férié), confiance inférieure à 0,6. Une phrase rejetée ne produit aucune contrainte.
- **Validation humaine (N6)** : dans l'application, toute traduction reste **en attente** jusqu'à ce qu'un humain la confirme, la corrige ou la rejette ; seules les préférences confirmées sont transmises aux méthodes.
- **Baseline à règles** : un traducteur par expressions régulières (non-LLM) permet de faire tourner la chaîne sans Ollama ; ses scores ne mesurent pas A3 (même auteur que les annotations).
- **Jeu annoté (A3)** : 53 phrases (`data/gold/preferences_gold.json`) en 8 catégories : jour à éviter (6), demi-journée à éviter (6), heure précise (7), période souhaitée (6), regroupement (6), indisponibilité explicite (7), phrase composée (7), ambiguë ou hors périmètre (8). Règles d'annotation : `docs/guide_annotation.md`. Les exemples du prompt ne font pas partie du jeu de test (testé, et aucune phrase du jeu n'apparaît mot pour mot dans le prompt).

---

## 9. Vérificateur indépendant (F6, A1)

Implémentation : `planif/verificateur.py`.

Il réécrit ses propres contrôles à partir du JSON (références, CD1 à CD7, déclaration « complet »), calcule le taux de préférences souples satisfaites, le respect des préférences strictes, le regroupement par rapport à une borne inférieure et le score Z. Un planning est déclaré **valide** seulement si toutes les soutenances sont placées exactement une fois et si aucune contrainte dure n'est violée.

Les tests montrent qu'il détecte des plannings fabriqués artificiellement invalides (par exemple une soutenance placée sur une indisponibilité, ou deux soutenances dans la même salle au même créneau). Limite : il vérifie un planning **par rapport à l'instance fournie** ; une instance mal construite en amont ne serait pas détectée.

---

## 10. Protocole expérimental

### 10.1 Plan réalisé

| Élément | Prévu (protocole, 28/11/2026) | Réalisé (fichiers de résultats) |
|---|---|---|
| Tailles | petite, moyenne, grande | petite, moyenne, grande |
| Graines | 5 (1 à 5) | **3** (42, 123, 2026) |
| Limite CP-SAT | 60 s, 1 worker | **30 unités de temps déterministe**, 1 worker (≈ 25 s sur la machine de développement ; reproductible) |
| Contract Net | 5 tours | 5 tours |
| Répétitions | 3 par couple, médiane des temps | **1 exécution** par combinaison (72 lignes = 3 tailles × 3 graines × 2 jeux de phrases × 2 méthodes × 2 sources de préférences) |
| Préférences | mêmes préférences pour les deux méthodes | oui : préférences de **référence** (JSON du générateur) et préférences **traduites** par le LLM |

Ces écarts au protocole initial sont à signaler honnêtement : avec 3 graines et une exécution par combinaison, les écarts-types sont indicatifs, pas des intervalles de confiance. ⚠ À VALIDER : raisons des écarts (temps de calcul, choix de la limite déterministe pour la reproductibilité).

### 10.2 Métriques

- Validité et violations dures (vérificateur) — A1.
- Taux de préférences souples satisfaites, temps de calcul, nombre de messages — A2.
- Exactitude de traduction (A3) : une traduction est correcte si le JSON est valide et si `traduisible`, `type`, `dure` et la cible sont identiques à l'annotation (la force est exclue).
- Soutenances déplacées et temps de replanification — A4.

### 10.3 Traçabilité

90 exécutions (72 pour la comparaison et la traduction, 18 pour la perturbation) sont enregistrées dans `results/experiences/` et `runs/`, avec la date, le commit, les versions, les paramètres et les empreintes SHA-256 des données. Le document `docs/resultats_experimentaux.md` est **généré** à partir de ces fichiers (jamais recopié à la main). Provenance : commit `d039f20`, avec des modifications non commitées au moment des expériences (voir §11.5).

---

## 11. Résultats

Source de toutes les valeurs de ce chapitre : `docs/resultats_experimentaux.md`. Moyenne ± écart-type sur 3 graines ; Z seulement sur les plannings valides.

### 11.1 Comparaison CP-SAT / Contract Net avec les préférences de référence (A1, A2)

| Taille | Méthode | Valides | Préférences souples satisfaites | Z | Temps (s) | Messages | Statut CP-SAT |
|---|---|---|---|---|---|---|---|
| petite | Contract Net | 3/3 | 11 % ± 19 % | 66,3 ± 31,8 | 0,002 ± 0,001 | 688 ± 345 | — |
| petite | CP-SAT | 3/3 | 28 % ± 25 % | 57,3 ± 40,3 | 0,025 ± 0,007 | n/a | OPTIMAL ×3 |
| moyenne | Contract Net | 3/3 | 43 % ± 23 % | 64,0 ± 16,1 | 0,003 ± 0,001 | 1 038 ± 446 | — |
| moyenne | CP-SAT | 3/3 | 55 % ± 14 % | 36,3 ± 13,2 | 3,600 ± 2,069 | n/a | OPTIMAL ×3 |
| grande | Contract Net | 3/3 | 61 % ± 12 % | 68,3 ± 8,4 | 0,009 ± 0,001 | 1 920 ± 0 | — |
| grande | CP-SAT | 3/3 | 86 % ± 7 % | 48,0 ± 16,4 | 27,368 ± 2,281 | n/a | FEASIBLE ×3 |

(Jeu « générateur », préférences de référence.)

**Lecture.**
- A1 : tous ces plannings sont valides selon le vérificateur indépendant.
- Qualité : CP-SAT obtient un Z plus faible et un taux de préférences satisfaites plus élevé, pour chaque taille.
- Temps : Contract Net est plus rapide de plusieurs ordres de grandeur (de l'ordre de la milliseconde, contre environ 27 s pour CP-SAT sur la grande taille).
- Sur la grande taille, CP-SAT s'arrête en **FEASIBLE** : l'écart avec Contract Net est un écart à la meilleure solution connue, pas à l'optimum.
- Messages : Contract Net échange de quelques centaines à 1 920 messages ; CP-SAT, centralisé, n'en échange pas (« non applicable »).

⚠ À COMPLÉTER : graphiques (espace scientifique de l'application : satisfaction, Z, temps en échelle logarithmique, messages).

### 11.2 Préférences traduites par le LLM

| Taille | Jeu | Méthode | Préférences | Valides | Souples satisfaites | Dures respectées |
|---|---|---|---|---|---|---|
| moyenne | gold | CP-SAT | référence | 3/3 | 40 % ± 6 % | 6/6 |
| moyenne | gold | CP-SAT | texte | 2/3 | 19 % ± 22 % | 5/6 |
| grande | gold | CP-SAT | référence | 3/3 | 69 % ± 7 % | 10/10 |
| grande | gold | CP-SAT | texte | 2/3 | 49 % ± 11 % | 9/10 |

(Extrait ; tableau complet dans `docs/resultats_experimentaux.md` §2.)

**4 plannings non valides sur 72**, tous en mode « texte » sur le jeu gold, graine 123 (moyenne et grande, pour les deux méthodes) : chacun a 1 violation dure. Interprétation : une contrainte stricte de la référence a été **manquée par la traduction** ; le planificateur ne pouvait pas la connaître. Le vérificateur l'a détectée, ce qui illustre son rôle.

Point de lecture : en mode « texte », le solveur optimise avec les forces traduites, mais la satisfaction et Z sont mesurés avec la référence ; un taux plus élevé en mode texte ne signifie donc pas une meilleure traduction.

### 11.3 Traduction des préférences (A3)

| Métrique | qwen2.5:3b (LLM, 53 phrases) | Baseline à règles (NON-LLM) |
|---|---|---|
| Taux A3 global | **64,1 %** | 88,7 % |
| Traductions exactes | 64,4 % | 86,7 % |
| Exactitude du type | 82,2 % | 91,1 % |
| Exactitude de la cible | 75,6 % | 88,9 % |
| Exactitude de la dureté | 68,9 % | 88,9 % |
| Précision des contraintes dures | 100,0 % | 90,9 % |
| **Rappel des contraintes dures** | **33,3 %** | 83,3 % |
| Faux rejets | 8,9 % | 2,2 % |
| Rejet des phrases ambiguës | 62,5 % | 100,0 % |
| JSON valide | 88,7 % | 100,0 % |
| Temps moyen par phrase | 3,997 s | n/a |

**Lecture.** Quand le LLM annonce une contrainte stricte, il a raison (précision 100 %), mais il en oublie deux sur trois (rappel 33 %). Le JSON n'est valide que dans 88,7 % des cas malgré le schéma imposé. La baseline à règles obtient de meilleurs scores, mais elle a été écrite par l'auteur des annotations : son score est optimiste et **ne mesure pas A3**. Conclusion : la traduction par LLM est utilisable **seulement avec une validation humaine** systématique, ce que l'application impose. Par ailleurs, le modèle n'est pas totalement déterministe malgré une température nulle et une graine fixée (constat R-22).

⚠ À COMPLÉTER : analyse d'erreurs par catégorie (exemples de traductions correctes et erronées, visibles dans l'espace scientifique).

### 11.4 Robustesse : perturbation et replanification (A4)

Scénario : un enseignant perd une journée entière (H-11) ; μ = 20.

| Taille | Méthode | Instance perturbée réalisable | Valides après | Déplacées | dont non touchées | Temps de replanification (s) | Messages |
|---|---|---|---|---|---|---|---|
| petite | Contract Net | 1/3 | 1/3 | 3,0 (1/3) | 1,0 (1/3) | 0,004 ± 0,002 | 1 403 ± 582 |
| petite | CP-SAT | 1/3 | 1/3 | 1,0 (1/3) | 0,0 (1/3) | 0,015 ± 0,005 | n/a |
| moyenne | Contract Net | 3/3 | 3/3 | 6,7 ± 4,5 | 4,3 ± 3,8 | 0,006 ± 0,005 | 1 632 ± 1 361 |
| moyenne | CP-SAT | 3/3 | 3/3 | 5,3 ± 0,6 | 2,3 ± 1,5 | 0,053 ± 0,005 | n/a |
| grande | Contract Net | 3/3 | 3/3 | 2,7 ± 1,5 | 0,0 ± 0,0 | 0,001 ± 0,000 | 97 ± 55 |
| grande | CP-SAT | 3/3 | 3/3 | 4,0 ± 1,0 | 0,0 ± 0,0 | 0,260 ± 0,012 | n/a |

**Lecture.**
- Deux perturbations rendent la petite instance **irréalisable**, ce que CP-SAT prouve (petite, graine 42 : E07 perd le J2 ; graine 2026 : E01 perd le J2). Avec seulement 2 jours, perdre une journée est rédhibitoire.
- Les deux méthodes replanifient en déplaçant peu de soutenances. Contract Net déplace parfois des soutenances non touchées (moyenne : 4,3 en moyenne), lorsque la réparation locale échoue et qu'il bascule vers la renégociation complète stabilisée (5 fois sur 9).
- Contract Net replanifie plus vite ; CP-SAT reste sous la seconde.

### 11.5 Reproductibilité

Le 10/12/2026, les 18 résultats de référence (3 tailles × 3 graines × 2 méthodes) ont été recalculés en mémoire et sont **identiques** aux valeurs enregistrées sur 7 champs (validité, Z, messages, statut CP-SAT, taux de préférences satisfaites, violations et préférences strictes respectées), y compris le statut FEASIBLE de la grande taille (`docs/attestation_reproduction.md`). Limites : la partie LLM n'est pas recalculée (non déterministe) ; le commit cité par les résultats (`d039f20`) a été amendé et l'arbre de travail n'était pas commité, si bien que la version exacte du code de l'époque n'est pas identifiable par Git. Depuis, chaque nouvelle trace enregistre une empreinte SHA-256 du code (décision R-29).

---

## 12. Application de gestion

### 12.1 Objectif

L'application (Streamlit) montre comment un responsable administratif utiliserait les méthodes, sans connaître l'optimisation ni l'IA. Elle n'est pas exigée par le cahier des charges (§2.2).

### 12.2 Espaces

| Espace | Rôle |
|---|---|
| Tableau de bord | État réel du planning de référence (Valide, À revoir, En attente, Invalide, Aucun), revérifié à chaque affichage par le vérificateur ; dates ; soutenances déplacées ; alertes |
| Planifier les soutenances | Données, indisponibilités initiales, préférences (traduction et validation humaine), génération par les deux méthodes, résultat ou explication, assistant de résolution des conflits, ajustements validés |
| Plannings | Versions, calendrier et liste filtrables par jour et par salle, export CSV, comparaison des méthodes, choix manuel de la référence |
| Absences imprévues | Replanification depuis un planning valide, sans modifier le planning d'origine |
| Historique | Générations, replanifications et décisions humaines tracées |
| Évaluation scientifique | Résultats historiques en lecture seule |

### 12.3 Garde-fous

- Un planning non valide n'est jamais présenté comme utilisable.
- Aucune contrainte stricte n'est relâchée automatiquement : l'assistant de résolution des conflits teste des pistes sur une copie temporaire (CP-SAT, Contract Net et vérificateur sur les mêmes données modifiées) ; l'enregistrement exige une confirmation écrite ; une annulation crée une nouvelle trace et n'est possible que si l'état reste cohérent.
- La référence est choisie par l'administrateur ; une nouvelle version replanifiée ne la remplace qu'après confirmation.

### 12.4 Modèle 30 minutes et comparabilité

L'application utilise des créneaux de 30 minutes ; les expériences, des créneaux de 60 minutes. Exemple observé lors des tests de l'application : pour 60 soutenances en créneaux de 30 minutes, CP-SAT s'arrête en FEASIBLE avec un Z supérieur à celui de Contract Net (respectivement 129 et 70 pour la graine 42 lors d'un essai du 10/12/2026), alors que les expériences à 60 minutes donnent l'avantage à CP-SAT. Le nombre de créneaux double et la limite de calcul reste la même : les deux situations ne sont pas comparables. ⚠ À VALIDER : présenter ou non cet exemple (il ne fait pas partie des expériences tracées).

⚠ À COMPLÉTER : captures d'écran des espaces.

---

## 13. Qualité et tests

- Suite `pytest` : au 10/12/2026, **260 tests** ; 256 réussis sans Ollama et les 4 tests avec le vrai LLM réussis. ⚠ À METTRE À JOUR au dépôt (relancer la suite et reporter le résultat).
- Types de tests :
  - tests unitaires et d'intégration des modules scientifiques (générateur, solveur, SMA, vérificateur, traduction, perturbation, traçabilité) ;
  - tests avec le vrai LLM (marqués `ollama`, ignorés si le service est absent) ;
  - tests fonctionnels de l'application **sans navigateur** (`streamlit.testing`), qui vérifient textes, boutons et données enregistrées, mais pas le rendu visuel.
- Reproductibilité : `docs/attestation_reproduction.md`.
- Installation : script unique `installer.ps1` (Windows) ; versions figées dans `requirements.txt`.

⚠ À COMPLÉTER : vérification visuelle dans un vrai navigateur (non réalisée automatiquement).

---

## 14. Sécurité, éthique et gouvernance

- **Données (N3)** : entièrement fictives ; aucune donnée personnelle réelle.
- **Secrets (N2)** : aucun secret n'est nécessaire ; `.env` est exclu du dépôt ; aucun secret trouvé lors de l'audit.
- **Coût et souveraineté (N4)** : LLM local (Ollama), aucune donnée envoyée à un service externe.
- **Validation humaine (N6)** : traductions en attente jusqu'à confirmation ; désactivation d'une préférence stricte avec confirmation écrite tracée ; ajustements et annulations tracés.
- **Risque d'automatisation** : un LLM peut produire un JSON valide mais sémantiquement faux (exemple observé : une contrainte stricte traduite en contrainte souple sur une plage différente). L'interface rend la relecture obligatoire.
- **Équité** : ⚠ À COMPLÉTER (par exemple : répartition de la charge entre enseignants, transparence des choix pour les étudiants).

---

## 15. Limites

1. Contract Net est une **simulation séquentielle** sur une machine, pas un système distribué.
2. CP-SAT ne prouve pas l'optimum sur la grande taille dans la limite de calcul (FEASIBLE).
3. Le LLM oublie la plupart des contraintes strictes (rappel 33 %) et n'est pas totalement déterministe.
4. **3 graines** seulement, une exécution par combinaison ; un seul annotateur pour les 53 phrases ; modèle LLM choisi sur un sous-ensemble du jeu d'évaluation.
5. Perturbation limitée à la perte d'une **journée entière**.
6. Hypothèses (jury de 3, créneaux, tailles) non validées formellement par l'encadrante. ⚠ À COMPLÉTER si elles l'ont été.
7. Provenance des résultats historiques : commit amendé, arbre non commité.
8. L'application dépasse le périmètre demandé ; ses résultats (30 min) ne sont pas comparables aux expériences (60 min).

---

## 16. Perspectives

- Exécuter le SMA de manière réellement concurrente (processus ou machines distinctes) et mesurer l'effet sur la qualité et les messages.
- Augmenter le nombre de graines et ajouter des répétitions.
- Faire annoter le jeu de phrases par un second annotateur et mesurer l'accord inter-annotateurs.
- Évaluer d'autres perturbations (absences de quelques heures, indisponibilité de salle).
- Laisser CP-SAT composer les jurys (variables y(s,e), formalisation §6).

---

## 17. Conclusion

⚠ À COMPLÉTER par l'étudiant. Éléments vérifiés disponibles : les exigences fonctionnelles F1 à F8 sont implémentées et testées ; les critères A1 à A4 sont mesurés sur 90 exécutions tracées ; les résultats de référence sont reproductibles ; CP-SAT domine en qualité, Contract Net en rapidité ; la traduction par LLM n'est fiable qu'avec validation humaine.

---

## Annexe A — Correspondance exigences / preuves

| Exigence | Preuve principale |
|---|---|
| F1 | `planif/generateur.py`, `data/instances/`, `tests/test_donnees.py` |
| F2 | `planif/solveur_cpsat.py`, `docs/cadrage/formalisation_contraintes.md` |
| F3 | `planif/solveur_cpsat.py`, `tests/test_solveur.py` |
| F4 | `planif/sma/`, `tests/test_sma.py` |
| F5 | `planif/nlp/`, `tests/test_traduction.py`, `tests/test_ollama.py` |
| F6 | `planif/verificateur.py`, `tests/test_verificateur.py` |
| F7 | `planif/sma/messages.py`, mesures `temps_s` et `messages` des traces |
| F8 | `planif/scenario_perturbation.py`, `planif/experience_perturbation.py`, `tests/test_perturbation.py` |
| A1–A4 | `docs/resultats_experimentaux.md`, `results/experiences/` |
| N1 | `requirements.txt`, `installer.ps1`, `docs/attestation_reproduction.md` |
| N5 | `runs/`, `planif/evaluation.py` |

## Annexe B — Commandes

Voir le README (installation, expériences, tests) et `docs/guide_demonstration.md` (démonstration).

## Annexe C — Suivi du projet

⚠ À COMPLÉTER : fiches d'avancement réellement déposées (modèle : `docs/livrables/modele_fiche_avancement.md`), jalons et retours de l'encadrante. Ne pas reconstituer après coup des fiches présentées comme déposées.
