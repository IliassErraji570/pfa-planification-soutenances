# Formalisation mathématique des contraintes

Ce modèle est utilisé par le solveur CP-SAT. Le vérificateur et le système multi-agents appliquent les **mêmes règles**, mais avec leur propre code.

Les hypothèses (`H-x`) sont définies dans `decisions_et_hypotheses.md`.

---

## 1. Ensembles et paramètres

| Symbole | Signification | Exemple (grande taille) |
|---|---|---|
| S | Soutenances | 60 |
| E | Enseignants | 20 |
| R | Salles | 5 |
| D | Jours | 5 (lundi → vendredi) |
| C | Créneaux d'un jour (H-4) | 6 |
| T = D × C | Créneaux de la semaine, notés t = (d, c) | 30 |
| T_d ⊂ T | Créneaux du jour d | 6 |
| enc(s) ∈ E | Encadrant de la soutenance s | — |
| J(s) ⊂ E | Jury de s, avec \|J(s)\| = K = 3 et enc(s) ∈ J(s) (H-1, H-2) | — |
| S(e) = { s : e ∈ J(s) } | Soutenances où l'enseignant e siège | ~9 |
| Indisp(e) ⊂ T | Créneaux où e est indisponible (H-7) | — |
| P | Préférences traduites par le LLM | — |
| e_p, T_p, type_p, ω_p | Pour chaque préférence p : enseignant, créneaux visés, type (`eviter` ou `souhaiter`), poids | — |

> **Pourquoi un jury fixé (H-2) ?** Le solveur ne décide que du *quand* et du *où*. Si l'encadrante exige que le système compose le jury, il faudra ajouter des variables y(s,e) (voir §6).

## 2. Variables de décision

| Variable | Domaine | Sens |
|---|---|---|
| x(s,t,r) | {0,1} | 1 si la soutenance s a lieu au créneau t dans la salle r |
| a(s,t) = Σ_r x(s,t,r) | {0,1} | 1 si s a lieu au créneau t (variable auxiliaire) |
| g(e,d) | {0,1} | 1 si l'enseignant e est présent le jour d (pour le regroupement) |
| v(p) | entier ≥ 0 | Nombre de violations de la préférence p |

Taille pour la grande instance : 60 × 30 × 5 = 9 000 variables x. CP-SAT traite cela sans difficulté.

## 3. Contraintes dures

| ID | Règle simple | Formulation | Statut |
|---|---|---|---|
| CD1 | Chaque soutenance est placée exactement une fois. | ∀s : Σ_{t,r} x(s,t,r) = 1 | Implicite dans « planifier » |
| CD2 | Une salle n'accueille qu'une soutenance par créneau. | ∀t, ∀r : Σ_s x(s,t,r) ≤ 1 | **OFFICIEL** (F2) |
| CD3 | Un enseignant ne siège qu'à une soutenance par créneau. | ∀e, ∀t : Σ_{s ∈ S(e)} a(s,t) ≤ 1 | **OFFICIEL** (F2) |
| CD4 | Jury complet : les K membres sont présents. | Garantie par construction : J(s) est fixé, de taille K, et CD3/CD6 s'appliquent à chaque membre. | **OFFICIEL** (F2), K = 3 est H-1 |
| CD5 | L'encadrant est présent. | enc(s) ∈ J(s), vérifié dans les données. | **OFFICIEL** (F2) |
| CD6 | Aucun membre ne siège pendant une indisponibilité. | ∀s, ∀e ∈ J(s), ∀t ∈ Indisp(e) : a(s,t) = 0 | HYPOTHÈSE H-7 |

**Exemple CD3 :** E07 est dans les jurys de S03 et S15. Les deux soutenances ne peuvent pas être toutes les deux le mardi à 09:30.

> **Remarque pour l'oral.** Avec un jury fixé, CD4 et CD5 deviennent des propriétés des données. Le vérificateur les contrôle quand même sur le planning produit, car c'est l'exigence F6.

## 4. Préférences souples

| ID | Règle simple | Formulation | Statut |
|---|---|---|---|
| PS1 | Créneau à éviter (« pas le vendredi après-midi ») | v(p) = Σ_{s ∈ S(e_p)} Σ_{t ∈ T_p} a(s,t) | **OFFICIEL** (F2 « créneaux souhaités »), traduction par F5 |
| PS2 | Créneau souhaité (« je préfère le matin ») | v(p) = Σ_{s ∈ S(e_p)} Σ_{t ∉ T_p} a(s,t) | **OFFICIEL** (F2) |
| PS3 | Regroupement des soutenances d'un enseignant | g(e,d) ≥ a(s,t) pour tout s ∈ S(e), t ∈ T_d. On minimise Σ_d g(e,d). | **OFFICIEL** (F2), mesure = H-9 |

PS3 s'applique à **tous** les enseignants, avec le poids λ. Si un enseignant exprime explicitement le souhait de regrouper (préférence p de type `regrouper`), son poids de regroupement devient λ + ω_p.

**Préférence satisfaite** (pour les métriques) : v(p) = 0. Pour PS3 : Σ_d g(e,d) = jours minimaux (H-9).

## 5. Fonction objectif

minimiser Z = Σ_{p ∈ P} ω_p · v(p) + λ · Σ_{e,d} g(e,d)

| Paramètre | Valeur provisoire | Rôle |
|---|---|---|
| ω_p | `forte` = 10, `moyenne` = 5, `faible` = 2 (force donnée par le LLM) | Importance de chaque préférence |
| λ | 3 | Poids du regroupement |

Ces poids sont des **hypothèses expérimentales**, pas des exigences.

On minimise un nombre de violations plutôt qu'un simple « satisfait / non satisfait ». Ainsi le solveur préfère 1 violation à 3, ce qui guide mieux la recherche.

## 6. Notes d'implémentation (pour plus tard)

- **Symétrie des salles** (H-10). Les salles sont identiques. On peut donc remplacer CD2 par Σ_s a(s,t) ≤ |R| et numéroter les salles après coup. Cela réduit beaucoup l'espace de recherche. Option à mesurer.
- **Jury composé par le solveur** (si H-2 est refusée). Ajouter y(s,e) ∈ {0,1}, Σ_e y(s,e) = K, y(s, enc(s)) = 1. Ajouter aussi w(s,t,e) = a(s,t) ∧ y(s,e) (via `AddBoolAnd` / `OnlyEnforceIf` dans CP-SAT) dans CD3 et CD6. Le modèle passe à ~36 000 variables w.
- **Replanification** (F8, non implémentée au 28/11/2026). On ajoute l'indisponibilité de la journée choisie (H-11). Un terme de stabilité μ · Σ_s [s déplacée] est ajouté à Z pour limiter les déplacements (μ = 20, hypothèse). L'ancien planning est donné comme indication de départ (`AddHint`).

## 7. Corrections v0.2 (implémentation du 28/11/2026)

- **CD7 : préférences dures issues du texte.** Une préférence p avec `dure = true` devient une vraie contrainte dure, respectée par les deux approches.
  - Si `type = eviter` : ∀s ∈ S(e_p), ∀t ∈ T_p : a(s,t) = 0.
  - Si `type = souhaiter` : ∀s ∈ S(e_p), ∀t ∉ T_p : a(s,t) = 0.
- **Une phrase peut produire plusieurs préférences.** Elles partagent le même `texte_source`. Exemple : « Pas le lundi matin, et si possible regroupez mes soutenances » donne une préférence `eviter` et une préférence `regrouper`.
- **Correction de H-9.**
  - PS3 mesure les jours de présence **réels**.
  - ⌈charge / |C|⌉ n'est qu'une **borne inférieure théorique**. Le solveur l'utilise comme contrainte redondante, qui n'enlève aucune solution.
  - Le vérificateur calcule une borne plus fine. Elle tient compte des créneaux interdits de l'enseignant : on prend les jours les plus « larges » jusqu'à couvrir sa charge. Ce n'est toujours pas le minimum réalisable, car les autres jurys sont ignorés.
- **Score Z du vérificateur** : Z = Σ ω_p·v(p) + Σ_e λ_e·(jours réels − borne_e). Il diffère de l'objectif CP-SAT d'une constante (Σ λ_e·borne_e), donc l'optimum est le même. Z = 0 correspond à l'idéal théorique, que l'on n'atteint pas forcément.
- **Salles agrégées** (§6) : retenues par défaut, car les salles sont identiques (H-10). Le modèle littéral x(s,t,r) reste disponible ; les tests vérifient qu'il donne le même optimum.
