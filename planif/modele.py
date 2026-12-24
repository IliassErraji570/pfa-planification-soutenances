"""Structures de données du projet (voir docs/cadrage/modele_donnees.md).

On utilise de simples dataclasses : pas de dépendance externe, lecture facile.
Ce module ne contient AUCUNE logique de résolution. Il est partagé par le
générateur, le solveur et le système multi-agents. Le vérificateur l'utilise
uniquement pour lire les fichiers JSON (il réimplémente ses propres contrôles).
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

# Valeurs autorisées pour les préférences traduites (modele_donnees.md §6).
TYPES_PREFERENCE = ("eviter", "souhaiter", "regrouper")
FORCES = ("faible", "moyenne", "forte")
PERIODES = ("matin", "apres-midi")

# Poids provisoires (formalisation_contraintes.md §5) : HYPOTHÈSES, pas des exigences.
POIDS_FORCE = {"faible": 2, "moyenne": 5, "forte": 10}
LAMBDA_REGROUPEMENT = 3


class DonneesInvalides(ValueError):
    """Levée quand une instance ou un fichier de préférences est mal formé."""


@dataclass
class Creneau:
    id: str              # ex. "J5-C4"
    jour: str            # ex. "J5"
    jour_libelle: str    # ex. "vendredi"
    index: int           # 1..6 dans la journée
    debut: str           # "14:00"
    fin: str             # "15:00"
    periode: str         # "matin" ou "apres-midi"


@dataclass
class Salle:
    id: str
    nom: str


@dataclass
class Enseignant:
    id: str
    nom: str
    indisponibilites: list[str] = field(default_factory=list)   # contraintes DURES (H-7)
    preferences_texte: list[str] = field(default_factory=list)  # texte libre (F5)


@dataclass
class Soutenance:
    id: str
    titre: str
    etudiant: str
    encadrant: str
    jury: list[str]      # fixé par le générateur (H-2), encadrant inclus


@dataclass
class Cible:
    jours: list[str] = field(default_factory=list)
    periodes: list[str] = field(default_factory=list)
    creneaux: list[str] = field(default_factory=list)


@dataclass
class Preference:
    """Une contrainte atomique issue d'une phrase.

    Une même phrase (texte_source) peut produire PLUSIEURS préférences.
    dure=True  -> vraie contrainte dure, respectée par les deux approches.
    dure=False -> préférence souple, pénalisée dans l'objectif.
    """
    id: str
    enseignant: str
    texte_source: str
    traduisible: bool
    type: str
    dure: bool
    cible: Cible
    force: str
    justification: str = ""


@dataclass
class Instance:
    meta: dict
    parametres: dict
    jours: list[dict]
    creneaux: list[Creneau]
    salles: list[Salle]
    enseignants: list[Enseignant]
    soutenances: list[Soutenance]

    # --- Accès pratiques (pas de logique métier) ---
    def ids_creneaux(self) -> list[str]:
        return [c.id for c in self.creneaux]

    def soutenances_de(self, id_enseignant: str) -> list[Soutenance]:
        """S(e) : soutenances où l'enseignant siège."""
        return [s for s in self.soutenances if id_enseignant in s.jury]


# ---------------------------------------------------------------------------
# Interprétation d'une cible de préférence (règle d'expansion, modele_donnees.md §6)
# ---------------------------------------------------------------------------
def creneaux_cibles(cible: Cible, creneaux: list[Creneau]) -> set[str]:
    """T_p : union des créneaux explicites et des (jours x périodes)."""
    resultat = set(cible.creneaux)
    if cible.jours or cible.periodes:
        for c in creneaux:
            jour_ok = not cible.jours or c.jour in cible.jours
            periode_ok = not cible.periodes or c.periode in cible.periodes
            if jour_ok and periode_ok:
                resultat.add(c.id)
    return resultat


# ---------------------------------------------------------------------------
# Lecture / écriture JSON
# ---------------------------------------------------------------------------
def instance_vers_dict(inst: Instance) -> dict:
    return asdict(inst)


def instance_depuis_dict(d: dict) -> Instance:
    try:
        inst = Instance(
            meta=d["meta"],
            parametres=d["parametres"],
            jours=d["jours"],
            creneaux=[Creneau(**c) for c in d["creneaux"]],
            salles=[Salle(**s) for s in d["salles"]],
            enseignants=[Enseignant(**e) for e in d["enseignants"]],
            soutenances=[Soutenance(**s) for s in d["soutenances"]],
        )
    except (KeyError, TypeError) as err:
        raise DonneesInvalides(f"Structure d'instance invalide : {err}") from err
    valider_instance(inst)
    return inst


def preferences_depuis_dict(d: dict, inst: Instance) -> list[Preference]:
    try:
        prefs = [
            Preference(**{**p, "cible": Cible(**p["cible"])})
            for p in d["preferences"]
        ]
    except (KeyError, TypeError) as err:
        raise DonneesInvalides(f"Structure de préférences invalide : {err}") from err
    valider_preferences(prefs, inst)
    return prefs


def preferences_vers_dict(prefs: list[Preference], nom_instance: str, source: str) -> dict:
    return {"instance": nom_instance, "source": source,
            "preferences": [asdict(p) for p in prefs]}


def ecrire_json(chemin: Path, contenu: dict, ecraser: bool = True) -> None:
    """ecraser=False : lève FileExistsError plutôt que d'écraser (traces, plannings)."""
    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    texte = json.dumps(contenu, ensure_ascii=False, indent=2)
    if ecraser:
        chemin.write_text(texte, encoding="utf-8")
    else:
        with open(chemin, "x", encoding="utf-8") as f:   # "x" : création exclusive
            f.write(texte)


def lire_json(chemin: Path) -> dict:
    return json.loads(Path(chemin).read_text(encoding="utf-8"))


def charger_instance(chemin: Path) -> Instance:
    return instance_depuis_dict(lire_json(chemin))


def charger_preferences(chemin: Path, inst: Instance) -> list[Preference]:
    return preferences_depuis_dict(lire_json(chemin), inst)


# ---------------------------------------------------------------------------
# Validation STRUCTURELLE (données bien formées). La réalisabilité est
# traitée à part dans coherence.py.
# ---------------------------------------------------------------------------
def _doublons(ids: list[str]) -> set[str]:
    vus, doubles = set(), set()
    for i in ids:
        (doubles if i in vus else vus).add(i)
    return doubles


def _controle_horaires(inst: Instance) -> list[str]:
    """Créneaux d'un même jour sans chevauchement, et de la durée déclarée (duree_creneau_min).

    Garantit que deux soutenances ne se chevauchent que si elles occupent le MÊME créneau,
    cas interdit par CD2 / CD3. Ignoré si les heures sont absentes (instances de test minimales).
    """
    def mn(h: str) -> int:
        return int(h[:2]) * 60 + int(h[3:5])

    erreurs, duree = [], inst.parametres.get("duree_creneau_min")
    par_jour: dict[str, list] = {}
    for c in inst.creneaux:
        if not (c.debut and c.fin):
            continue
        if mn(c.fin) <= mn(c.debut):
            erreurs.append(f"Créneau {c.id} : fin avant le début")
        elif duree and mn(c.fin) - mn(c.debut) != duree:
            erreurs.append(f"Créneau {c.id} : durée différente de {duree} min")
        par_jour.setdefault(c.jour, []).append(c)
    for jour, cs in par_jour.items():
        cs = sorted(cs, key=lambda c: mn(c.debut))
        for a, b in zip(cs, cs[1:]):
            if mn(b.debut) < mn(a.fin):
                erreurs.append(f"Créneaux {a.id} et {b.id} se chevauchent ({jour})")
    return erreurs


def valider_instance(inst: Instance) -> None:
    erreurs = []
    ids_c = [c.id for c in inst.creneaux]
    ids_e = [e.id for e in inst.enseignants]
    ids_r = [r.id for r in inst.salles]
    ids_s = [s.id for s in inst.soutenances]
    for nom, ids in (("créneau", ids_c), ("enseignant", ids_e),
                     ("salle", ids_r), ("soutenance", ids_s)):
        if _doublons(ids):
            erreurs.append(f"Identifiants de {nom} en double : {sorted(_doublons(ids))}")
    ids_jours = {j["id"] for j in inst.jours}
    for c in inst.creneaux:
        if c.jour not in ids_jours:
            erreurs.append(f"Créneau {c.id} : jour inconnu {c.jour}")
        if c.periode not in PERIODES:
            erreurs.append(f"Créneau {c.id} : période inconnue {c.periode}")
    erreurs += _controle_horaires(inst)
    set_c, set_e = set(ids_c), set(ids_e)
    for e in inst.enseignants:
        inconnus = set(e.indisponibilites) - set_c
        if inconnus:
            erreurs.append(f"Enseignant {e.id} : indisponibilités inconnues {sorted(inconnus)}")
    k = inst.parametres.get("taille_jury")
    for s in inst.soutenances:
        if s.encadrant not in set_e:
            erreurs.append(f"Soutenance {s.id} : encadrant inconnu {s.encadrant}")
        if set(s.jury) - set_e:
            erreurs.append(f"Soutenance {s.id} : membres de jury inconnus {sorted(set(s.jury) - set_e)}")
        if len(set(s.jury)) != len(s.jury):
            erreurs.append(f"Soutenance {s.id} : membre de jury en double")
        if k is not None and len(s.jury) != k:
            erreurs.append(f"Soutenance {s.id} : jury de {len(s.jury)} membres au lieu de {k} (CD4)")
        if s.encadrant not in s.jury:
            erreurs.append(f"Soutenance {s.id} : encadrant absent du jury (CD5)")
    if erreurs:
        raise DonneesInvalides("\n".join(erreurs))


def valider_preferences(prefs: list[Preference], inst: Instance) -> None:
    erreurs = []
    ids_e = {e.id for e in inst.enseignants}
    ids_c = set(inst.ids_creneaux())
    ids_j = {j["id"] for j in inst.jours}
    if _doublons([p.id for p in prefs]):
        erreurs.append(f"Préférences en double : {sorted(_doublons([p.id for p in prefs]))}")
    for p in prefs:
        if p.enseignant not in ids_e:
            erreurs.append(f"{p.id} : enseignant inconnu {p.enseignant}")
        if not p.traduisible:
            continue  # phrase hors périmètre : les autres champs sont ignorés
        if p.type not in TYPES_PREFERENCE:
            erreurs.append(f"{p.id} : type inconnu {p.type}")
        if p.force not in FORCES:
            erreurs.append(f"{p.id} : force inconnue {p.force}")
        if p.type == "regrouper" and p.dure:
            erreurs.append(f"{p.id} : un regroupement ne peut pas être une contrainte dure")
        if set(p.cible.jours) - ids_j:
            erreurs.append(f"{p.id} : jours inconnus {sorted(set(p.cible.jours) - ids_j)}")
        if set(p.cible.periodes) - set(PERIODES):
            erreurs.append(f"{p.id} : périodes inconnues")
        if set(p.cible.creneaux) - ids_c:
            erreurs.append(f"{p.id} : créneaux inconnus {sorted(set(p.cible.creneaux) - ids_c)}")
        if p.type in ("eviter", "souhaiter") and not creneaux_cibles(p.cible, inst.creneaux):
            erreurs.append(f"{p.id} : cible vide pour une préférence de type {p.type}")
    if erreurs:
        raise DonneesInvalides("\n".join(erreurs))


# ---------------------------------------------------------------------------
# Créneaux interdits par les contraintes DURES d'un enseignant (CD6 + CD7).
# Utilisé par le solveur, le SMA et le contrôle de cohérence.
# ---------------------------------------------------------------------------
def creneaux_interdits(id_enseignant: str, inst: Instance, prefs: list[Preference]) -> set[str]:
    ens = next(e for e in inst.enseignants if e.id == id_enseignant)
    interdits = set(ens.indisponibilites)                       # CD6
    tous = set(inst.ids_creneaux())
    for p in prefs:
        if p.enseignant != id_enseignant or not p.traduisible or not p.dure:
            continue
        cibles = creneaux_cibles(p.cible, inst.creneaux)
        if p.type == "eviter":
            interdits |= cibles                                  # CD7 : jamais dans T_p
        elif p.type == "souhaiter":
            interdits |= tous - cibles                           # CD7 : seulement dans T_p
    return interdits


def poids_regroupement(id_enseignant: str, prefs: list[Preference]) -> int:
    """λ_e = λ + ω_p pour chaque préférence explicite « regrouper » (formalisation §4)."""
    poids = LAMBDA_REGROUPEMENT
    for p in prefs:
        if p.enseignant == id_enseignant and p.traduisible and p.type == "regrouper":
            poids += POIDS_FORCE[p.force]
    return poids
