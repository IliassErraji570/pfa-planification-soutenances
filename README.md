# Planification de soutenances : Contract Net contre CP-SAT

PFA EMSI, filière IA & Data, 2026/2027. Encadrement : Pr. Lalla Amina Charaf.

Ce projet compare deux façons de planifier environ 60 soutenances, sur les mêmes données fictives :
- une **planification centralisée** par le solveur OR-Tools CP-SAT ;
- une **négociation décentralisée** entre agents, avec le protocole Contract Net.

Les préférences des enseignants sont exprimées en texte libre et traduites par un LLM local (qwen2.5:3b via Ollama), avec validation humaine.

- Cahier des charges : `docs/cahier_des_charges.pdf`.
- Cadrage, formalisation et hypothèses : `docs/cadrage/`.
- Résultats expérimentaux (générés depuis les fichiers) : `docs/resultats_experimentaux.md`.
- Attestation de reproduction des résultats de référence : `docs/attestation_reproduction.md`.
- Guide de démonstration : `docs/guide_demonstration.md`.
- Livrables en préparation (brouillon du rapport, script de la vidéo, modèle de fiche) : `docs/livrables/`.

## Installation et lancement (Windows, PowerShell)

Prérequis : Python 3.12. Ollama est facultatif (traduction par LLM).

```powershell
cd C:\chemin\vers\PFA-Planification-Soutenances
powershell -ExecutionPolicy Bypass -File .\installer.ps1            # vérifie et installe ; ne télécharge aucun modèle
powershell -ExecutionPolicy Bypass -File .\installer.ps1 -Lancer    # idem, puis démarre l'application
powershell -ExecutionPolicy Bypass -File .\installer.ps1 -VerifierSeulement   # contrôles seuls, aucune installation
```

Le script `installer.ps1` :
1. vérifie que Python 3.12 est disponible ;
2. réutilise `.venv` s'il est compatible (Python 3.12), sinon le crée ;
3. installe les dépendances figées de `requirements.txt` puis vérifie qu'elles s'importent ;
4. vérifie qu'Ollama répond et que le modèle `qwen2.5:3b` est installé. S'il manque, il affiche la commande `ollama pull qwen2.5:3b` **sans la lancer** ;
5. avec `-Lancer`, démarre l'application sur http://localhost:8501.

Installation manuelle équivalente :

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app\app.py
```

Si `pip` échoue avec `CERTIFICATE_VERIFY_FAILED` (pip 24.0 du venv qui n'utilise pas le magasin de certificats Windows), installez avec le pip global (version 25 ou plus) en ciblant le venv :

```powershell
python -m pip --python .\.venv\Scripts\python.exe install -r requirements.txt
```

Le serveur n'écoute que sur ce poste (`.streamlit/config.toml`). Sans Ollama, l'interface le signale et propose la baseline à règles (non-LLM). Docker n'est pas fourni : aucune dépendance ne l'exige.

## Application (3 espaces + espace scientifique)

| Espace | Contenu |
|---|---|
| Tableau de bord | Objectif du projet (CP-SAT contre Contract Net), **guide de première utilisation**, dernière planification (tableau comparatif des deux méthodes), planning retenu et son état revérifié, alertes, accès directs |
| Planification | Parcours guidé en 5 étapes : **1. Instance et données** (15, 30 ou 60 soutenances, dates choisies librement, capacité, enseignants, salles, contraintes expliquées) · **2. Indisponibilités** (contraintes obligatoires) · **3. Préférences** (phrase en français, traduction par qwen2.5:3b via Ollama ou par règles simples, validation et correction humaines, exemples) · **4. Calcul et comparaison** (CP-SAT et Contract Net sur les mêmes données, vérificateur indépendant, préférences satisfaites, pénalités, temps, messages ; « Retenir le planning … » ; assistant de résolution des conflits si aucun planning n'est valide) · **5. Planning retenu** (calendrier cliquable, filtres, recherche, disponibilités, liste détaillée, export CSV, fenêtre de détails et de modification vérifiée) |
| Historique et perturbations | **Exécutions** (liste, paramètres, version du code, résultats comparés, consultation de chaque planning) · **Absence imprévue** (un enseignant devient indisponible ; les deux méthodes replanifient depuis le même planning ; déplacements, temps et messages comparés ; planning de départ intact) · **Décisions et versions** |
| Espace scientifique (séparé, lecture seule) | CP-SAT contre Contract Net (3 tailles × 3 graines), traduction NLP (53 phrases), robustesse et perturbations, paramètres et reproductibilité |

Identité visuelle commune (`.streamlit/config.toml`, `app/ui/theme.py`, `app/ui/design.py`) : fond gris très clair, surfaces blanches, bleu principal, sarcelle pour les validations, orange pour les avertissements, rouge pour les erreurs ; CP-SAT toujours en bleu, Contract Net en violet. La matrice de conformité au cahier des charges est dans `docs/conformite_cahier_des_charges.md`.

Les pages des versions précédentes (`planifier.py`, `plannings.py`, `absences.py`, `organiser.py`, `planning.py`) restent enregistrées mais masquées : leurs liens et les anciens parcours restent valides.

**Modifications manuelles** (`planif/modifications.py`). Règles métier : l'encadrant fait partie du dossier de l'étudiant et reste dans le jury ; le jury garde 3 membres (un membre se remplace, il ne s'ajoute ni ne se retire) ; « changer d'étudiant » se fait par un **échange** de date, d'heure et de salle entre deux soutenances (chaque étudiant garde son sujet, son encadrant et son jury). Chaque modification est contrôlée par le vérificateur indépendant, crée un planning enfant (`parent`) et une exécution `MOD-…` (ancienne et nouvelle valeur, motif), et un événement ; le parent n'est jamais réécrit. Si le planning modifié était le planning utilisé, la nouvelle version le devient (tracé dans `references.json`). L'annulation crée une nouvelle version qui rétablit l'état d'avant ; elle est refusée si d'autres versions ont été créées depuis. Aucune optimisation n'est relancée.

**États du planning de référence (tableau de bord).** Une référence choisie n'est jamais « valide » par principe : elle est revérifiée à chaque affichage.

| État | Signification |
|---|---|
| Valide | Le planning respecte les contraintes actuellement applicables (vérificateur indépendant). |
| À revoir | Le planning était valide sur ses données, mais les données ou contraintes ont changé depuis et il ne les respecte plus (raisons affichées). |
| En attente | Une décision humaine est attendue (nouvelle version replanifiée à confirmer) ou la vérification n'a pas pu être faite. |
| Invalide | Le vérificateur indépendant détecte une violation dans le planning lui-même. |
| Aucun | Aucun planning de référence n'est sélectionné. |

**Résoudre les conflits** (page Planifier, quand aucun planning valide n'existe). Chiffres réellement fournis par les solveurs uniquement. Pour chaque soutenance bloquée, les raisons par membre du jury, puis des pistes : A. assouplir une préférence stricte, B. réduire ou lever une indisponibilité, C. ajouter un jour, D. remplacer un membre du jury (jamais l'encadrant). « Tester cette solution » : copie temporaire en mémoire, CP-SAT et Contract Net sur les mêmes données modifiées, vérificateur indépendant, aucune écriture. « Enregistrer » exige une confirmation écrite et une case cochée : ajustement tracé (`variantes/VAR-….json`, `ajustements/`, assouplissements dans l'état des préférences), puis génération normale liée à la variante. Une annulation crée une trace `variantes/ANN-….json` sans effacer l'ancienne ; elle est bloquée et expliquée si elle rendait l'état incohérent. Les données du générateur ne sont jamais modifiées.

**Deux notions distinctes.** Indisponibilité *initiale* (`ajouter_indisponibilite_initiale`, champ `indisponibilites_initiales`, intégrée à l'instance à la génération) et absence *imprévue* (`replanifier`, champ `perturbation`, `nature: "absence_imprevue"`, ajoutée à l'instance du planning parent). Les deux passent par une union d'ensembles : une indisponibilité n'est jamais appliquée deux fois (testé). Les anciens noms (`ajouter_absence`, dossier `absences/`, champ `absences` des anciens enregistrements) restent lisibles.

**Stockage local des exécutions de l'interface** (`data/operations/`, non versionné) :
- `instances/<empreinte>.json` : une instance stockée une seule fois (indisponibilités comprises) ;
- `absences/<taille>_seed<g>_v2-30min.json` : indisponibilités initiales, par jeu de données ;
- `preferences/<taille>_seed<g>_v2-30min.json` : état de validation des préférences (saisies, désactivations, assouplissements) ;
- `ajustements/<taille>_seed<g>_v2-30min.json` : ajustements validés en vigueur (jours ajoutés, indisponibilités connues levées, jurys) ;
- `executions/EXE-…` (génération), `executions/REP-…` (replanification) et `executions/MOD-…` (modification manuelle ou annulation) ;
- `plannings/PLAN-…` : un planning par méthode, avec `parent` pour les versions replanifiées ;
- `variantes/VAR-…` (ajustement validé), `variantes/ANN-…` (annulation) ; `evenements/EVT-…` (préférence désactivée ou réactivée) ; `references.json` (choix du planning de référence).

Aucun planning, aucune exécution ni aucune trace n'est réécrit. L'interface n'écrit jamais dans `runs/` ni `results/` (résultats scientifiques). Pour isoler un essai, définir `PLANIF_OPERATIONS_DIR`.

**Modèle temporel.** L'application de gestion utilise des **soutenances de 30 minutes** (modèle `v2-30min`) : 12 créneaux par jour, de 08:30 à 11:30 et de 14:00 à 17:00, sans pause obligatoire. Les **expériences scientifiques restent en `v1-60min`** (créneaux d'1 h), à l'identique. Un test vérifie que les instances v1 régénérées ont exactement les empreintes SHA-256 enregistrées dans `results/experiences/`. Les états de travail v2 portent le suffixe `_v2-30min` : les anciens fichiers v1 ne sont jamais relus dans une instance v2.

## État actuel

| Composant | État |
|---|---|
| Générateur de données fictives, 3 tailles, graine fixée | Opérationnel, testé |
| Solveur CP-SAT (CD1–CD7, PS1–PS3) | Opérationnel, testé |
| Vérificateur indépendant | Opérationnel, testé (détecte des plannings falsifiés) |
| Pipeline de bout en bout + traces `runs/` | Opérationnel, testé |
| Contract Net | Opérationnel, mais **simulation séquentielle** sur une machine : pas de vrai parallélisme ni de réseau |
| Traduction des préférences (F5, A3) | **qwen2.5:3b** via Ollama (53 phrases : A3 = 64 %, rappel des contraintes strictes = 33 %). Baseline à règles (non-LLM) disponible. Toute sortie invalide ou ambiguë est rejetée ; validation humaine obligatoire |
| Scénario de perturbation (F8, A4) | CP-SAT : replanification complète avec pénalité de stabilité. Contract Net : réparation locale, ou renégociation complète stabilisée en repli |
| Expériences finales | 90 exécutions (3 tailles × 3 graines) : `results/experiences/`, synthèse dans `docs/resultats_experimentaux.md`. Les 18 résultats de référence ont été recalculés à l'identique le 10/12/2026 (`docs/attestation_reproduction.md`) |
| Application de gestion | Streamlit, 5 espaces administratifs + espace scientifique (`app/`) |
| Installation | Script unique `installer.ps1` (Windows) ; Docker non fourni |

## Exécution des expériences et des tests

```powershell
# Les deux approches sur la petite instance (graine 42)
.\.venv\Scripts\python.exe -m planif.pipeline --taille petite --graine 42

# CP-SAT seul sur la grande instance (limite déterministe 30, reproductible)
.\.venv\Scripts\python.exe -m planif.pipeline --taille grande --graine 42 --approche cpsat --limite-deterministe 30

# Contract Net seul, 5 tours maximum
.\.venv\Scripts\python.exe -m planif.pipeline --taille moyenne --approche contract_net --max-tours 5

# Scénario de perturbation : planning initial, un enseignant perd une journée, replanification des deux approches
.\.venv\Scripts\python.exe -m planif.scenario_perturbation --taille moyenne --graine 42
.\.venv\Scripts\python.exe -m planif.scenario_perturbation --taille petite --graine 42 --graine-perturbation 3

# Pipeline avec préférences TRADUITES depuis le texte des enseignants
# (--jeu-phrases gold : chaque enseignant reçoit une phrase du jeu annoté)
.\.venv\Scripts\python.exe -m planif.pipeline --taille moyenne --preferences texte --fournisseur regles --jeu-phrases gold

# Expérience : {CP-SAT, Contract Net} x {préférences de référence, préférences traduites}, mêmes instances
.\.venv\Scripts\python.exe -m planif.experience_nlp --tailles petite moyenne grande --graines 42 --fournisseur regles

# Expériences finales (résultats : docs/resultats_experimentaux.md, généré depuis results/experiences/)
.\.venv\Scripts\python.exe -m planif.experience_perturbation --tailles petite moyenne grande --graines 42 123 2026
.\.venv\Scripts\python.exe -m planif.experience_nlp --tailles petite moyenne grande --graines 42 123 2026 --fournisseur ollama --modele qwen2.5:3b
.\.venv\Scripts\python.exe -m planif.rapport_resultats --nlp <experience_nlp.json> --perturbation <experience_perturbation.json> --traduction <traduction_ollama.json> <traduction_regles.json>

# Évaluation de la traduction sur le jeu annoté (data/gold/preferences_gold.json)
.\.venv\Scripts\python.exe -m planif.nlp.evaluation_traduction --fournisseur regles
.\.venv\Scripts\python.exe -m planif.nlp.evaluation_traduction --fournisseur ollama --modele qwen2.5:3b --dossier results/experiences

# Tests (les tests Ollama sont ignorés si le service est absent)
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pytest -q -m "not ollama"      # sans LLM, environ 3 minutes
```

Options du pipeline :

| Option | Valeurs | Défaut |
|---|---|---|
| `--taille` | `petite`, `moyenne`, `grande` | `petite` |
| `--graine` | entier | `42` |
| `--approche` | `cpsat`, `contract_net`, `les_deux` | `les_deux` |
| `--limite-deterministe` | « temps déterministe » CP-SAT : arrêt reproductible, indépendant de la machine | `30` (≈ 25 s sur la machine de développement) |
| `--limite-temps` | garde-fou en secondes réelles. S'il se déclenche, le résultat est marqué `reproductible: false`. | `120` |
| `--workers` | nombre de threads CP-SAT ; seul 1 est garanti reproductible | `1` |
| `--max-tours` | nombre de tours Contract Net | `5` |

Fichiers produits :

| Dossier | Contenu |
|---|---|
| `data/instances/<taille>_seed<graine>.json` | Instance générée |
| `data/preferences/<taille>_seed<graine>.json` | Préférences, identiques pour les deux approches |
| `results/plannings/<run_id>.json` | Planning et rapport du vérificateur |
| `runs/<run_id>.json` | Trace N5 : date, commit, versions (dont l'empreinte du code), paramètres, empreintes SHA-256 de l'instance et des préférences, résultats |

**Traçabilité de la version du code.** Chaque nouvelle trace (expériences, exécutions de l'application) enregistre, dans `versions.code_sha256`, une empreinte SHA-256 déterministe du code (`planif/**/*.py`, `app/**/*.py`, `requirements.txt`, `pyproject.toml` ; ni `.venv`, ni caches, ni données, ni résultats). Elle identifie le code même lorsque des modifications ne sont pas commitées. Les traces antérieures ne sont pas réécrites : elles citent le commit `d039f20` (amendé depuis en `6787b2c`) avec « modifications non commitées : True » (voir `docs/attestation_reproduction.md`).

Champs de trace propres au scénario de perturbation :
- `phase` : `"initial"` ou `"apres_perturbation"`, `null` pour une exécution simple ;
- `trace_initiale` : run_id de la trace initiale correspondante ;
- `empreintes.instance_source_sha256` : empreinte de l'instance avant perturbation ;
- `resultats.replanification` : mode, soutenances touchées et déplacées, affectations sur l'indisponibilité.

Format de `run_id` : `AAAA-MM-JJTHH-MM-SS-microsecondes_<6 hex aléatoires>_<approche>_<instance>`. Une trace ou un planning existant n'est jamais écrasé.

Les traces créées avant le 28/11/2026 à 20 h 40 n'ont pas de champ `version_trace` : ce sont des traces de version 1, sans empreintes, limitées en temps réel. `planif.evaluation.lire_trace` les lit et met les champs absents à `None`.

## Installer Ollama (traduction par un vrai LLM)

Installé sur la machine de développement (Ollama 0.40.19). La carte GTX 1650 a 4 Go de mémoire vidéo : un modèle d'environ 3 milliards de paramètres y tient entièrement. Comptez environ 4 s par phrase, et 15 s pour le premier appel (chargement du modèle).

```powershell
winget install Ollama.Ollama          # ou l'installateur de https://ollama.com/download
ollama --version
ollama pull qwen2.5:3b                # modèle retenu (R-21) ; llama3.2:3b a été comparé puis écarté
ollama list                           # le modèle doit apparaître
# Le service écoute sur http://localhost:11434

.\.venv\Scripts\python.exe -m pytest -m ollama -v -rs
.\.venv\Scripts\python.exe -m planif.nlp.evaluation_traduction --fournisseur ollama --modele qwen2.5:3b --dossier results/experiences
$env:PLANIF_OLLAMA_MODELE = "llama3.2:3b"; .\.venv\Scripts\python.exe -m pytest -m ollama -v   # autre modèle
```

## Organisation du code

```
planif/
  modele.py         Structures de données (dataclasses), lecture/écriture JSON, validation,
                    règle d'expansion des cibles, créneaux interdits (CD6 + CD7)
  generateur.py     Générateur déterministe (3 tailles, jurys équilibrés, indisponibilités, préférences)
  coherence.py      Conditions NÉCESSAIRES de réalisabilité (ne prouvent jamais la réalisabilité)
  solveur_cpsat.py  Modèle CP-SAT : variables a[s,t], CD1–CD7, objectif PS1–PS3, statuts
  verificateur.py   Vérificateur indépendant : travaille sur le JSON brut, n'importe aucune logique de résolution
  evaluation.py     Traces N5 (dont l'empreinte du code), écart relatif prudent (référence nulle, OPTIMAL ou FEASIBLE)
  pipeline.py       Script de bout en bout
  perturbation.py   Choix reproductible de la perturbation, instance perturbée, mesure des déplacements
  scenario_perturbation.py  Scénario F8 : initial, perturbation, replanification, vérification, traces
  nlp/
    schema.py       Schéma JSON strict de la traduction + validateur (sans dépendance)
    prompt.py       Consignes et exemples few-shot (hors jeu de test)
    fournisseurs.py Ollama (vrai LLM, urllib), Règles (baseline NON-LLM), Factice (tests)
    traducteur.py   Validation, rejet propre, conversion vers modele.Preference
    evaluation_traduction.py  Évaluation A3 reproductible et tracée
    integration.py  Choix du fournisseur, traduction d'une instance (rapport accepté/rejeté), jeu de phrases « gold »
  experience_nlp.py Comparaison référence / texte traduit pour les deux méthodes (results/experiences/)
  experience_perturbation.py  Perturbation + replanification, plusieurs tailles et graines
  synthese.py       Moyenne / écart-type par groupe (valeurs absentes exclues, jamais mises à 0)
  rapport_resultats.py        Génère docs/resultats_experimentaux.md à partir des fichiers de résultats
  demo.py           Pour l'application : planifier + vérifier une méthode, fournisseur de traduction, lecture des résultats
  sma/
    messages.py     Performatifs FIPA, Message, Bus (compteur par performatif)
    agents.py       AgentSalle, AgentEnseignant (agenda, réservation temporaire, coût local)
    coordinateur.py Manager Contract Net (CFP, attribution, confirmation atomique, tours)
  operations.py     Application : stockage local, historique, versions, préférences validées, état revérifié
                    de la référence, événements tracés
  variantes.py      Assistant « Résoudre les conflits » : pistes, test sur copie temporaire, enregistrement
                    et annulation validés, journal des décisions
  dates.py          Dates réelles (session commençant un lundi), intitulés « Soutenance — Jeudi 10/12/2026 »
  temps.py          Modèles temporels (v1-60min des expériences, v2-30min de l'application), chevauchements
app/
  app.py            Point d'entrée Streamlit (5 espaces administratifs + espace scientifique)
  vues/             accueil, planifier, plannings, absences, historique, evaluation
  ui/               theme, composants, calendrier (HTML), conflits, etat, preferences_avancees,
                    science (résultats scientifiques)
  assets/logo.svg   Logo de la barre latérale
.streamlit/config.toml  Thème, serveur sur localhost uniquement, pas de détails d'erreur affichés
installer.ps1       Installation et vérifications (Windows), lancement facultatif
tests/              Tests pytest (dont 4 tests Ollama, ignorés sans service ; test_interface_admin.py : l'interface)
data/gold/          53 phrases annotées (A3) ; règles dans docs/guide_annotation.md
docs/cadrage/       Note de cadrage, formalisation, architecture, données, protocole, hypothèses
docs/livrables/     Brouillon du rapport final, script de la vidéo de secours, modèle de fiche d'avancement
```

## Choix techniques à connaître

- **Hypothèses provisoires** : jury de 3, créneaux d'une heure dans les expériences (30 minutes dans l'application), tailles 15/30/60, etc. Ce ne sont pas des exigences officielles. La liste complète est dans `docs/cadrage/decisions_et_hypotheses.md`.
- **Salles agrégées** dans CP-SAT. Les salles sont identiques (hypothèse H-10). Le solveur décide donc seulement du créneau, avec au plus |R| soutenances par créneau. Les salles sont numérotées ensuite. Le modèle littéral `x[s,t,r]` reste disponible avec `agreger_salles=False`, et les tests vérifient que les deux modèles donnent le même optimum.
- **Score Z** : calculé par le vérificateur. Z = Σ ω·violations souples + Σ λ_e·(jours réels − borne inférieure). La borne est une borne théorique, pas le minimum réalisable.
- **Reproductibilité** : graine du générateur et du solveur fixée, `num_workers=1` par défaut, limite en temps déterministe.
