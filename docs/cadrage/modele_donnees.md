# Modèle de données (JSON)

Toutes les données sont **fictives** (N3). Les noms sont générés (« Enseignant 07 »). Aucun nom réel n'est utilisé.

Conventions :

- identifiants courts et stables : `S012`, `E07`, `R2`, `J2-C4` ;
- jours numérotés `J1` à `J5`, avec un libellé (`lundi` … `vendredi`) ;
- un fichier JSON par instance, un fichier par planning produit.

---

## 1. Créneau

```json
{ "id": "J5-C4", "jour": "J5", "jour_libelle": "vendredi", "index": 4,
  "debut": "14:00", "fin": "15:00", "periode": "apres-midi" }
```

6 créneaux par jour : C1–C3 le matin, C4–C6 l'après-midi (H-3, H-4).

## 2. Salle

```json
{ "id": "R2", "nom": "Salle 2" }
```

Les salles sont identiques (H-10). Le champ `nom` est seulement descriptif.

## 3. Enseignant

```json
{
  "id": "E07",
  "nom": "Enseignant 07",
  "indisponibilites": ["J2-C1", "J2-C2", "J2-C3"],
  "preferences_texte": ["Pas le vendredi après-midi, s'il vous plaît.",
                        "Je préfère regrouper mes soutenances."]
}
```

- `indisponibilites` : contraintes dures (H-7).
- `preferences_texte` : texte libre qui sera traduit par le LLM (F5).

## 4. Soutenance (avec son jury)

```json
{
  "id": "S012",
  "titre": "Détection d'anomalies sur données IoT (fictif)",
  "etudiant": "Étudiant 012",
  "encadrant": "E07",
  "jury": ["E07", "E03", "E15"]
}
```

Le jury est fixé par le générateur (H-2). Il compte K = 3 membres (H-1) et contient toujours l'encadrant (CD5).

## 5. Jury (vue dérivée)

Le jury fait partie de la soutenance. Le vérificateur et les rapports utilisent cette vue dérivée :

```json
{ "soutenance": "S012", "encadrant": "E07", "membres": ["E07", "E03", "E15"], "taille": 3 }
```

## 6. Préférence traduite par le LLM

Exemple de traduction de « Pas le vendredi après-midi, s'il vous plaît. » par E07 :

```json
{
  "id": "P014",
  "enseignant": "E07",
  "texte_source": "Pas le vendredi après-midi, s'il vous plaît.",
  "traduisible": true,
  "type": "eviter",
  "dure": false,
  "cible": { "jours": ["J5"], "periodes": ["apres-midi"], "creneaux": [] },
  "force": "moyenne",
  "justification": "Refus poli d'une demi-journée précise."
}
```

| Champ | Valeurs autorisées |
|---|---|
| `type` | `eviter`, `souhaiter`, `regrouper` |
| `dure` | `true` seulement pour une indisponibilité explicite, par exemple « absent jeudi » (H-8) |
| `cible.jours` | `J1` … `J5` |
| `cible.periodes` | `matin`, `apres-midi` |
| `cible.creneaux` | identifiants de créneaux (`J3-C2`…) |
| `force` | `faible`, `moyenne`, `forte` (vers ω_p) |
| `traduisible` | `false` si la phrase est hors périmètre ; les autres champs sont alors ignorés |

Règle d'expansion : l'ensemble T_p (voir `formalisation_contraintes.md`) est l'union de :
- `creneaux` ;
- tous les créneaux des `jours` × `periodes`. Si `periodes` est vide : tous les créneaux des jours. Si `jours` est vide : la période sur tous les jours.

La sortie du LLM est **validée par un schéma JSON**. Une sortie invalide compte comme une erreur de traduction (A3).

## 7. Instance complète

```json
{
  "meta": { "nom": "grande_seed42", "taille": "grande", "graine": 42,
            "version_generateur": "0.1.0", "date": "2026-11-29" },
  "parametres": { "taille_jury": 3, "duree_creneau_min": 60 },
  "jours": [ { "id": "J1", "libelle": "lundi" } ],
  "creneaux": [ ],
  "salles": [ ],
  "enseignants": [ ],
  "soutenances": [ ]
}
```

## 8. Planning produit (sortie des deux approches)

```json
{
  "instance": "grande_seed42",
  "approche": "cpsat",
  "statut": "complet",
  "affectations": [ { "soutenance": "S012", "creneau": "J2-C4", "salle": "R2" } ],
  "non_planifiees": [],
  "mesures": { "temps_s": 3.41, "messages": 0, "tours": null, "statut_solveur": "OPTIMAL" }
}
```

`approche` vaut `cpsat` ou `contract_net`. `statut` vaut `complet` ou `incomplet`.

## 9. Trace d'exécution (N5)

```json
{
  "run_id": "2026-12-10T14-03-22_cpsat_grande_seed42",
  "date": "2026-12-10T14:03:22",
  "commit": "a1b2c3d",
  "approche": "cpsat",
  "instance": "grande_seed42",
  "parametres": { "time_limit_s": 60, "num_workers": 1, "random_seed": 42,
                  "max_tours": null, "llm_modele": "<nom:tag>", "temperature": 0 },
  "resultats": { "valide": true, "violations_dures": 0,
                 "taux_preferences": 0.87, "temps_s": 3.41, "messages": 0 }
}
```
