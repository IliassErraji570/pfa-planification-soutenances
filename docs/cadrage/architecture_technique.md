# Architecture technique

Statut : **RECOMMANDATION**, à valider. Les composants viennent des exigences officielles F1–F8. Leur découpage en modules est une proposition.

---

## 1. Vue d'ensemble

```
 texte libre ─► [5. Traducteur LLM] ─► préférences JSON ─┐
                                                          ▼
 [1. Générateur] ─► instance JSON ─► [2. Modèle commun] ─┬─► [3. Solveur CP-SAT] ──┐
                                                          └─► [4. SMA Contract Net] ─┤
                                                                                     ▼
                                                                         planning JSON
                                                                                     ▼
                                    [6. Vérificateur indépendant] ◄──────────────────┘
                                                     │ rapport de violations
                                                     ▼
                                    [7. Évaluation] ─► traces runs/*.json + tableaux
```

## 2. Composants

| # | Composant | Rôle | Entrée → Sortie | Exigence |
|---|---|---|---|---|
| 1 | Générateur | Crée des instances fictives en 3 tailles (H-5), avec une graine fixée | taille, graine → `instance.json` | F1, N1, N3 |
| 2 | Modèle commun | Charge et valide l'instance ; fournit les structures (créneaux, S(e), T_p) | JSON → objets Python | F2 |
| 3 | Solveur CP-SAT | Construit et résout le modèle de `formalisation_contraintes.md` | instance + préférences → planning | F3 |
| 4 | SMA Contract Net | Coordinateur + agents enseignants + agents salles qui négocient | instance + préférences → planning + nombre de messages | F4, F7 |
| 5 | Traducteur LLM | Convertit chaque phrase en préférence JSON validée par schéma | texte → `preferences.json` | F5 |
| 6 | Vérificateur | Recontrôle CD1–CD6 et calcule la satisfaction des préférences | instance + planning → rapport | F6, A1 |
| 7 | Évaluation | Lance les expériences, mesure, enregistre les traces, compare | configuration → traces + tableaux CSV | F7, F8, A2–A4, N5 |

## 3. Règles de conception

- **Indépendance du vérificateur.** Il n'importe **que** le chargement des données (composant 2). Il n'importe jamais le code du solveur ni celui du SMA. Il réécrit ses propres contrôles. Ainsi, une erreur dans le solveur ne peut pas être masquée par la même erreur dans le vérificateur.
- **Mêmes entrées pour les deux approches.** Le solveur et le SMA reçoivent la même instance et le même `preferences.json`. Le temps de traduction par le LLM est mesuré **à part**, car il est commun aux deux approches.
- **Pas d'action réelle** (N6). Aucun courriel ni envoi de calendrier : le planning est un fichier.
- **Simplicité.** Un seul processus Python, sans serveur ni base de données.

## 4. Système multi-agents (Contract Net)

### 4.1 Types d'agents

| Agent | Nombre | Connaît | Rôle |
|---|---|---|---|
| Coordinateur | 1 | Liste des soutenances et jurys | *Manager* : lance les appels d'offres, choisit, attribue |
| Agent salle | \|R\| | Son propre agenda | Propose ses créneaux libres |
| Agent enseignant | \|E\| | Son agenda, ses indisponibilités, **ses préférences privées** | Évalue chaque créneau candidat et renvoie un coût |
| Traducteur LLM | 1 | — | Hors négociation : s'exécute avant, une seule fois |

### 4.2 Pourquoi un coordinateur (R-3)

- Contract Net définit par nature un *manager* qui annonce une tâche, et des *contractants* qui font des offres. Ici, une tâche = placer une soutenance.
- Les **préférences restent privées** : l'enseignant ne révèle qu'un coût, pas ses règles. C'est l'intérêt décentralisé par rapport à CP-SAT, qui doit tout connaître.
- Le comptage des messages (F7) est simple et l'exécution reste déterministe (N1).
- Limite à reconnaître à l'oral : le coordinateur est un point central. Mais il ne décide qu'à partir des offres reçues.

### 4.3 Déroulement pour une soutenance s

Les messages suivent les performatifs FIPA.

| Étape | Message | Contenu |
|---|---|---|
| 1. Appel d'offres salles | `CFP` (coordinateur → toutes les salles) | « Accueillir s, 1 créneau » |
| 2. Propositions salles | `PROPOSE` / `REFUSE` | Liste des créneaux libres (t, r) |
| 3. Appel d'offres jury | `CFP` (coordinateur → les 3 membres de J(s)) | Créneaux candidats (union des propositions des salles) |
| 4. Propositions jury | `PROPOSE` / `REFUSE` | Pour chaque créneau : coût, ou « impossible » si le membre est occupé ou indisponible |
| 5. Attribution | `ACCEPT-PROPOSAL` à la salle et aux 3 membres retenus ; `REJECT-PROPOSAL` aux autres | Créneau t\* et salle r\* qui minimisent la somme des coûts |
| 6. Confirmation | `INFORM` (fait) ou `FAILURE` | Chaque agent réserve t\* dans son agenda |

**Coût d'un créneau pour un enseignant** : il reprend les termes de l'objectif CP-SAT, mais vus localement :
- ω_p si le créneau viole une de ses préférences ;
- λ si le créneau l'oblige à venir un jour où il n'est pas encore présent (regroupement).

On réutilise les mêmes poids pour que la comparaison soit équitable.

**Ordre de traitement** : on commence par les soutenances les plus contraintes, celles qui ont le moins de créneaux communs libres pour leur jury. C'est une heuristique classique, et elle est paramétrable.

### 4.4 Conflits, échecs et limite de tours

- **Conflit** : une confirmation reçoit `FAILURE`, par exemple si l'agenda a changé. Le coordinateur annule les réservations partielles de s et la remet dans la file.
- **Aucun créneau possible** (tous les membres ou toutes les salles refusent) : s reste « non planifiée » pour ce tour.
- **Tour** = un passage sur toutes les soutenances non planifiées. Au tour suivant, le coordinateur tente une **réparation** : il libère *une* soutenance déjà placée qui bloque un membre du jury, puis renégocie les deux.
- **Limite** : **5 tours maximum** (R-4, paramètre expérimental). Au-delà, le planning est `incomplet` et donc non valide (H-12). On rapporte la qualité atteinte, comme prévu dans la section « Risques » du cahier.

### 4.5 Perturbation (F8)

- Le coordinateur reçoit l'événement « E07 indisponible le jour J3 » (H-11).
- Il annule seulement les soutenances concernées (jurys contenant E07, le jour J3).
- Il les renégocie, avec une pénalité de déplacement pour les autres.
- Il compte séparément les messages et le temps de replanification.

## 5. Arborescence proposée

```
src/planif/
  data/        generateur.py, schemas.py, chargement.py      (1, 2)
  solveur/     cpsat.py                                       (3)
  sma/         bus.py, agents.py, coordinateur.py             (4)
  nlp/         traducteur.py, prompt.txt, schema_pref.json    (5)
  verif/       verificateur.py                                (6)
  eval/        experiences.py, metriques.py, traces.py        (7)
data/instances/   data/preferences/   data/gold/   runs/   results/
tests/   docker-compose.yml   Dockerfile   .env.example   README.md
```

## 6. Technologies envisagées

| Besoin | Outil | Statut |
|---|---|---|
| Solveur | OR-Tools CP-SAT | Proposé par le cahier |
| SMA | Python pur (R-2) | Recommandation |
| LLM | Ollama local, API gratuite en secours (R-5) | À décider après test |
| Validation | `pydantic` / `jsonschema` | Recommandation |
| Tests | `pytest` | Recommandation |
| Reproductibilité | Docker Compose, `requirements.txt` aux versions figées | N1 |
