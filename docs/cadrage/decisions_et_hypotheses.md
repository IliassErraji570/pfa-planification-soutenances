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

## 8. Mises à jour v0.4 : traduction des préférences (28/11/2026)

| ID | Statut | Contenu |
|---|---|---|
| H-16 | HYPOTHÈSE | Conventions d'annotation (heures vers créneaux, « fin de semaine », dureté seulement pour une impossibilité explicite, une préférence par proposition) : `docs/guide_annotation.md`. |
| H-17 | HYPOTHÈSE | Seuil de confiance de 0,6 : en dessous, la phrase est rejetée. La confiance est auto-évaluée par le traducteur, donc c'est un indicateur faible. |
| H-18 | HYPOTHÈSE | Le LLM produit des **noms de jours** et des **index de créneaux** (1 à 6). La conversion vers `J1…J5` et `J?-C?` dépend de l'instance. Un jour absent de l'instance entraîne le rejet de la phrase (`jour_hors_instance`). |
| R-5 (précisée) | RECOMMANDATION | Fournisseur Ollama prévu (`llama3.2:3b` par défaut, `qwen2.5:3b` à comparer). Appel par `urllib`, sans dépendance ni clé API ; `temperature = 0`, `seed` fixée, sortie contrainte par le schéma JSON (`format`). **Pas encore installé.** *Dépassée : Ollama est installé et le modèle retenu est qwen2.5:3b (R-21).* |
| R-17 | RECOMMANDATION | Baseline **à règles, non-LLM**, pour faire tourner la chaîne sans Ollama. Ses scores sont optimistes (même auteur que les annotations) et **ne mesurent pas A3**. |
| H-3 / H-4 (v2) | HYPOTHÈSE | Application de gestion (10/12/2026) : soutenances de **30 min**, 12 créneaux par jour (08:30–11:30, 14:00–17:00), sans pause obligatoire. Les expériences scientifiques restent en créneaux d'1 h (`v1-60min`), à l'identique. |
| R-36 | RECOMMANDATION | Interface finale (23/12/2026), remplace R-35 pour la navigation : 3 espaces (Tableau de bord, Planification en 5 étapes, Historique et perturbations) et l'espace scientifique séparé. La comparaison CP-SAT / Contract Net redevient visible au cœur du parcours (sujet du PFA), avec une explication en clair de chaque méthode ; la graine et le temps de calcul restent dans « Options avancées ». Nouvelle identité visuelle commune (palette, en-têtes, étapes, états vides, cartes de méthode). Matrice de conformité : `docs/conformite_cahier_des_charges.md`. Parcours vérifié dans un vrai navigateur (Edge, 1366 × 768), dont le clic sur une soutenance du calendrier. |
| R-35 | RECOMMANDATION | Interface simplifiée (23/12/2026) : 4 pages administratives (Tableau de bord, Organiser les soutenances, Planning et modifications, Historique) et l'espace scientifique sous un séparateur. Les détails des méthodes (CP-SAT, Contract Net, scores, empreintes) ne figurent que dans des sections « Détails techniques » repliées et dans l'espace scientifique (testé). Calendrier cliquable par un composant Streamlit v2 en ligne (aucune dépendance) ; la même fenêtre s'ouvre depuis la liste, chemin testable sans navigateur. Les anciennes pages restent masquées, pas supprimées. |
| R-34 | RECOMMANDATION | Modifications manuelles (23/12/2026) : déplacement (date, horaire, salle), remplacement d'un membre du jury (jamais l'encadrant, jury de 3), échange de deux soutenances (à la place d'un « changement d'étudiant », qui ferait hériter d'un autre dossier). Vérificateur indépendant sur tout le planning avant enregistrement, refus expliqué en clair, motif et confirmation obligatoires, nouvelle version tracée, annulation par une nouvelle version. Les jurys modifiés sont pris en compte dans les contraintes actuelles du planning utilisé. |
| R-33 | RECOMMANDATION | Dates choisies librement (23/12/2026) : au plus 5 dates, non consécutives possibles, un jour de chaque nom (les préférences visent un nom de jour), ni samedi ni dimanche ; jours fériés non exclus (signalé). Le tirage du générateur reste celui de la taille ; dates en plus : jours ajoutés sans indisponibilité connue ; dates en moins : derniers jours retirés avec leurs indisponibilités et les cibles de préférences correspondantes. L'exécution enregistre `calendrier.dates_choisies` ; les anciennes sessions (date de début) et les exécutions sans dates restent lues comme avant. |
| R-32 | RECOMMANDATION | Préférences de l'application (11/12/2026) : chaque préférence affiche sa phrase d'origine **et** la règle appliquée (stricte = contrainte dure, souple = coût). Une phrase qui contient plusieurs règles et les doublons sont signalés. Une préférence générée peut être **corrigée** avec une confirmation écrite. La correction (`COR`) garde la règle initiale, la règle corrigée, le motif et l'origine. Elle est transmise à l'identique aux deux solveurs et reste **annulable**. L'historique retrace la création, la correction et l'annulation. |
| R-31 | RECOMMANDATION | Équilibrage entre les jours (11/12/2026), **application v2 seulement** : terme secondaire β·Σ écart(jour), avec la cible [⌊N/|D|⌋, ⌈N/|D|⌉]. La même définition sert dans CP-SAT et dans Contract Net. Contract Net ajoute au coût d'une offre la variation réelle de pénalité. Le score Z du vérificateur et les expériences v1 (β = 0) ne changent pas. Calibrage de β ∈ {0, 1, 2, 5} sur 3 tailles × 3 graines (72 plannings, tous valides), archivé dans `results/calibrage_equilibrage/`. Une constante β = 5, introduite dans le code avant toute décision, n'a jamais valu validation. **β = 5 a été explicitement validé par l'utilisateur le 11/12/2026, après analyse du calibrage**, pour l'application administrative v2 uniquement : c'est la seule valeur qui équilibre aussi Contract Net. Compromis accepté sur le regroupement des enseignants et sur certaines préférences, à condition que toutes les contraintes dures restent respectées. Pour 60 soutenances, l'écart moyen passe de 60 à 4,7 avec CP-SAT et de 73 à 20 avec Contract Net. Contrepartie : Z plus élevé (≈ 180 contre 106 avec CP-SAT, 171 contre 77 avec Contract Net), car l'équilibre s'oppose au regroupement des enseignants. β est le même en génération, en replanification et dans l'assistant ; il est enregistré dans `parametres.poids_equilibrage`, dans la signature et dans les mesures de chaque planning (CP-SAT et Contract Net, si β > 0). Toute la hausse de Z vient du regroupement : par exemple, pour 60 soutenances, le nombre de jours de présence des enseignants au-delà du minimum passe de 16 à 25 à environ 46. Les exécutions antérieures n'ont pas ce champ, ce qui équivaut à β = 0. |
| R-30 | RECOMMANDATION | Sessions datées (11/12/2026) : la date de début est libre. Une date de week-end est décalée au jour ouvré suivant, et l'interface affiche les deux dates. Seuls le samedi et le dimanche sont sautés : les jours fériés **ne sont pas exclus automatiquement**, l'interface le signale. Une session compte au plus 5 jours ouvrés. Les jours portent leur vrai nom, et les absences sont rattachées à une date réelle ; une absence hors de la session est signalée et non appliquée. Le modèle v1 garde ses jours historiques. |
| R-29 | RECOMMANDATION | Traçabilité du code (10/12/2026) : chaque nouvelle trace enregistre `versions.code_sha256`, empreinte SHA-256 déterministe de `planif/**/*.py`, `app/**/*.py`, `requirements.txt` et `pyproject.toml` (ni `.venv`, ni caches, ni données, ni résultats), calculée sans Git. Elle complète le commit, qui ne suffit pas quand l'arbre de travail n'est pas commité. Les traces antérieures ne sont pas réécrites ; elles citent `d039f20` (amendé en `6787b2c`) avec « modifications non commitées : True ». Les 18 résultats de référence ont été recalculés à l'identique : `docs/attestation_reproduction.md`. |
| R-28 | RECOMMANDATION | Ajustements validés (10/12/2026) : consultables dans « Planifier » et **annulables** avec confirmation. Une annulation crée une nouvelle trace (`variantes/ANN-…`) sans effacer la variante (`VAR-…`) ; elle est **bloquée et expliquée** si elle rendait l'état incohérent (jour ajouté non le plus récent ou portant des indisponibilités, indisponibilité modifiée depuis, jury modifié de nouveau, trace ancienne sans les effets exacts). Aucune régénération automatique. Désactiver une préférence **stricte** exige une confirmation écrite, tracée (`evenements/EVT-…`). Le tableau des préférences affiche l'état réellement transmis aux solveurs (stricte, souple, assouplie). |
| R-27 | RECOMMANDATION | État du planning de référence (10/12/2026) : revérifié à chaque affichage par le vérificateur indépendant, sur ses propres données puis sur les contraintes actuellement applicables (indisponibilités initiales et préférences validées actuelles, ajustements en vigueur, absences imprévues de sa chaîne de versions). États : Valide, À revoir (ne respecte plus les contraintes actuelles), En attente (décision humaine attendue ou vérification impossible), Invalide (violation sur ses propres données), Aucun (aucune référence). Une référence choisie n'est jamais « valide » par principe. Alertes limitées aux données de la référence. |
| R-26 | RECOMMANDATION | Architecture de l'application (10/12/2026) : 5 espaces administratifs (Tableau de bord, Planifier les soutenances, Plannings, Absences imprévues, Historique) et l'espace scientifique séparé. **Indisponibilités initiales** (avant génération, page Planifier) distinctes des **absences imprévues** (après création d'un planning, replanification). Planning de référence choisi **manuellement** (journal `references.json`) ; une replanification valide ne devient référence qu'après confirmation. Assistant de résolution des conflits : pistes testées sur copie temporaire, enregistrement avec confirmation humaine. Remplace R-23 et R-24 pour l'organisation de l'interface. |
| R-25 | RECOMMANDATION | Modèle temporel dans `planif/temps.py`. Indisponibilité horaire : tout créneau qui **chevauche** [début, fin[ est interdit (CD6), pour les deux méthodes et pour le vérificateur. Traduction : les numéros 1–6 du schéma (grille d'1 h, jeu gold inchangé) sont convertis **par horaire** ; la précision reste donc à l'heure. Générateur v2 : marge de faisabilité exprimée en temps, ce qui donne les mêmes indisponibilités et préférences qu'en v1. Les états de travail v2 sont suffixés `_v2-30min`. |
| R-24 | REMPLACÉE (par R-26) | Interface simplifiée pour un administrateur (10/12/2026) : 4 pages (Tableau de bord, Planifier, Absences et replanification, Historique) et un espace scientifique séparé. Les **absences** (journée, matin ou après-midi) sont des indisponibilités strictes (CD6), stockées par jeu de données dans `data/operations/absences/`. Le **planning affiché** est le planning valide de meilleur score Z parmi les deux méthodes (CP-SAT à égalité), sinon « Aucun planning valide trouvé ». La référence d'une replanification reste choisie manuellement. |
| R-23 | REMPLACÉE (par R-26) | Interface à 7 pages (10/12/2026). Les exécutions de l'interface sont stockées dans `data/operations/` (non versionné), séparées des résultats scientifiques. Génération : CP-SAT **et** Contract Net sur la même instance et les mêmes préférences. Préférences : la référence générateur est activable ; toute phrase traduite par le LLM reste **en attente** jusqu'à une validation humaine (confirmer, corriger ou rejeter). Replanification : la référence est choisie **manuellement**, la même perturbation est appliquée aux deux méthodes, et chacune produit une version enfant (`parent`) ; le parent n'est jamais modifié. |
| R-22 | RECOMMANDATION | Interface Streamlit (`app/`) : les chiffres viennent des fichiers de résultats ou d'une exécution en direct des modules existants, en mémoire ou dans un dossier temporaire. Constat du 29/11/2026 : qwen2.5:3b n'est **pas totalement déterministe** malgré `temperature = 0` et `seed = 42`. Deux appels sur la même phrase composée ont donné des sorties différentes, dont une qui avait perdu la contrainte dure. |
| R-21 | RECOMMANDATION | Modèle retenu : **qwen2.5:3b** (prompt 1.1, `temperature = 0`, `seed = 42`). Sur 14 phrases, il est plus exact que llama3.2:3b (71 % contre 57 %) et ne produit **aucune fausse contrainte dure** (llama : 2 sur 3). Sur les 53 phrases : A3 = 64,1 %, précision des contraintes dures = 100 %, mais rappel = 33 %. Il oublie la plupart des impossibilités, et inverse G38. **Les contraintes dures traduites doivent être validées par un humain** (N6). |
| R-20 | RECOMMANDATION | Prompt 1.1 : période **ou** créneaux (jamais les deux), force ≠ dureté, aucun jour inventé ou remplacé. Garde-fou dans le code : une phrase qui cite samedi, dimanche, le week-end ou un jour férié est rejetée (`jour_hors_calendrier`), même si le LLM l'a « traduite ». Le schéma limité à lundi-vendredi poussait `llama3.2:3b` à remplacer samedi par vendredi. |
| R-19 | RECOMMANDATION | Avec `--preferences texte`, chaque planning est vérifié contre les préférences traduites **et** contre la **référence**. Les traces et l'expérience rapportent la vérification contre la référence. Un traducteur qui oublie des préférences ne gagne donc pas de satisfaction. |
| H-19 | HYPOTHÈSE | Jeu de phrases « gold » : une phrase du jeu annoté par enseignant (graine). Une phrase à contrainte dure est écartée pour un enseignant si elle lui laisse moins que sa charge + 3 créneaux (même marge que H-7). Le jeu annoté n'est jamais modifié. |
| R-18 | RECOMMANDATION | Toute sortie invalide, ambiguë ou peu sûre est **rejetée**, jamais réparée. Motifs : `json_invalide`, `schema_invalide`, `non_traduisible`, `confiance_insuffisante`, `fournisseur_indisponible`, `jour_hors_instance`. |
