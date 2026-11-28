# Planification de soutenances : Contract Net contre CP-SAT

PFA EMSI, filière IA & Data, 2026/2027. Encadrement : Pr. Lalla Amina Charaf. Projet réalisé seul.

Ce projet compare deux façons de planifier environ 60 soutenances, sur les mêmes données fictives :
- une **planification centralisée** par le solveur OR-Tools CP-SAT ;
- une **négociation décentralisée** entre agents, avec le protocole Contract Net.

Les préférences des enseignants sont exprimées en texte libre.

- Cahier des charges : `docs/cahier_des_charges.pdf`.
- Cadrage, formalisation et hypothèses : `docs/cadrage/`.

## État actuel (squelette de la séance 3)

| Composant | État |
|---|---|
| Générateur de données fictives, 3 tailles, graine fixée | Opérationnel, testé |
| Solveur CP-SAT (CD1–CD7, PS1–PS3) | Opérationnel, testé |
| Vérificateur indépendant | Opérationnel, testé |
| Pipeline de bout en bout + traces `runs/` | Opérationnel, testé |
| Contract Net | **Squelette simplifié** : séquentiel, synchrone, réparation par réordonnancement |
| Traduction des préférences par LLM | **Non intégrée**. Le générateur produit directement les préférences en JSON. |
| Scénario de perturbation (F8, A4) | Opérationnel, testé. CP-SAT : **replanification complète** avec pénalité de stabilité. Contract Net : réparation locale, ou **renégociation complète stabilisée** en repli. |
| Docker | Non fourni : le service Docker n'était pas démarré sur la machine de développement |

## Installation (Windows, PowerShell)

Prérequis : Python 3.12 et Git.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Si `pip` échoue avec `CERTIFICATE_VERIFY_FAILED`, c'est que le pip 24.0 du venv n'utilise pas le magasin de certificats Windows. Dans ce cas, installez avec le pip global (version 25 ou plus) en ciblant le venv :

```powershell
python -m pip --python .\.venv\Scripts\python.exe install -r requirements.txt
```

Sous Linux ou macOS : `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`, puis remplacez `.\.venv\Scripts\python.exe` par `.venv/bin/python` dans les commandes ci-dessous.

## Exécution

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

# Tests
.\.venv\Scripts\python.exe -m pytest -q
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
| `runs/<run_id>.json` | Trace N5 : date, commit, versions, paramètres, empreintes SHA-256 de l'instance et des préférences, résultats |

Champs de trace propres au scénario de perturbation :
- `phase` : `"initial"` ou `"apres_perturbation"`, `null` pour une exécution simple ;
- `trace_initiale` : run_id de la trace initiale correspondante ;
- `empreintes.instance_source_sha256` : empreinte de l'instance avant perturbation ;
- `resultats.replanification` : mode, soutenances touchées et déplacées, affectations sur l'indisponibilité.

Format de `run_id` : `AAAA-MM-JJTHH-MM-SS-microsecondes_<6 hex aléatoires>_<approche>_<instance>`. Une trace ou un planning existant n'est jamais écrasé.

Les traces créées avant le 28/11/2026 à 20 h 40 n'ont pas de champ `version_trace` : ce sont des traces de version 1, sans empreintes, limitées en temps réel. `planif.evaluation.lire_trace` les lit et met les champs absents à `None`.

## Organisation du code

```
planif/
  modele.py         Structures de données (dataclasses), lecture/écriture JSON, validation,
                    règle d'expansion des cibles, créneaux interdits (CD6 + CD7)
  generateur.py     Générateur déterministe (3 tailles, jurys équilibrés, indisponibilités, préférences)
  coherence.py      Conditions NÉCESSAIRES de réalisabilité (ne prouvent jamais la réalisabilité)
  solveur_cpsat.py  Modèle CP-SAT : variables a[s,t], CD1–CD7, objectif PS1–PS3, statuts
  verificateur.py   Vérificateur indépendant : travaille sur le JSON brut, n'importe aucune logique de résolution
  evaluation.py     Traces N5, écart relatif prudent (référence nulle, OPTIMAL ou FEASIBLE)
  pipeline.py       Script de bout en bout
  perturbation.py   Choix reproductible de la perturbation, instance perturbée, mesure des déplacements
  scenario_perturbation.py  Scénario F8 : initial, perturbation, replanification, vérification, traces
  sma/
    messages.py     Performatifs FIPA, Message, Bus (compteur par performatif)
    agents.py       AgentSalle, AgentEnseignant (agenda, réservation temporaire, coût local)
    coordinateur.py Manager Contract Net (CFP, attribution, confirmation atomique, tours)
tests/              73 tests pytest
docs/cadrage/       Note de cadrage, formalisation, architecture, données, protocole, hypothèses
```

## Choix techniques à connaître

- **Hypothèses provisoires** : jury de 3, créneaux d'une heure, 6 par jour, tailles 15/30/60, etc. Ce ne sont pas des exigences officielles. La liste complète est dans `docs/cadrage/decisions_et_hypotheses.md`.
- **Salles agrégées** dans CP-SAT. Les salles sont identiques (hypothèse H-10). Le solveur décide donc seulement du créneau, avec au plus |R| soutenances par créneau. Les salles sont numérotées ensuite. Le modèle littéral `x[s,t,r]` reste disponible avec `agreger_salles=False`, et les tests vérifient que les deux modèles donnent le même optimum.
- **Score Z** : calculé par le vérificateur. Z = Σ ω·violations souples + Σ λ_e·(jours réels − borne inférieure). La borne est une borne théorique, pas le minimum réalisable.
- **Reproductibilité** : graine du générateur et du solveur fixée, `num_workers=1` par défaut.
