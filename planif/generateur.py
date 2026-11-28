"""Générateur déterministe d'instances fictives (F1).

Même (taille, graine) => exactement le même fichier JSON (N1).
Toutes les données sont fictives (N3) : « Enseignant 07 », « Étudiant 012 ».

Hypothèses utilisées (docs/cadrage/decisions_et_hypotheses.md) :
H-1 jury de 3 · H-2 jury fixé ici · H-3/H-4 créneaux d'1 h, 6 par jour ·
H-5 tailles · H-6 un encadrant par soutenance · H-7 indisponibilités dures.

LIMITE ASSUMÉE : le LLM n'est PAS intégré. Les préférences sont produites
directement sous forme JSON à partir de modèles de phrases ; le texte libre
correspondant est conservé dans `texte_source` pour les tests futurs du LLM.
"""

from __future__ import annotations

import random

from planif import __version__
from planif.coherence import verifier_coherence
from planif.modele import (Cible, Creneau, Enseignant, Instance, Preference, Salle,
                           Soutenance, creneaux_interdits)

# H-5 (sauf « grande », officielle : F1)
TAILLES = {
    "petite":  {"soutenances": 15, "enseignants": 8,  "salles": 2, "jours": 2},
    "moyenne": {"soutenances": 30, "enseignants": 12, "salles": 3, "jours": 3},
    "grande":  {"soutenances": 60, "enseignants": 20, "salles": 5, "jours": 5},
}
TAILLE_JURY = 3                                     # H-1
LIBELLES_JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi"]
HORAIRES = [                                        # H-3, H-4
    ("08:30", "09:30", "matin"), ("09:30", "10:30", "matin"), ("10:30", "11:30", "matin"),
    ("14:00", "15:00", "apres-midi"), ("15:00", "16:00", "apres-midi"), ("16:00", "17:00", "apres-midi"),
]
MARGE = 3            # créneaux libres minimum au-delà de la charge (pour rester réalisable)
PART_AVEC_PREFERENCE = 0.7  # proportion d'enseignants ayant une phrase de préférence

SOURCE_PREFERENCES = "simulation_generateur (LLM non intégré)"


def generer(taille: str, graine: int) -> tuple[Instance, list[Preference]]:
    if taille not in TAILLES:
        raise ValueError(f"Taille inconnue : {taille}. Choix : {list(TAILLES)}")
    cfg = TAILLES[taille]
    rng = random.Random(graine)  # générateur local : aucune dépendance à l'état global

    jours = [{"id": f"J{i + 1}", "libelle": LIBELLES_JOURS[i]} for i in range(cfg["jours"])]
    creneaux = [
        Creneau(id=f"{j['id']}-C{k + 1}", jour=j["id"], jour_libelle=j["libelle"], index=k + 1,
                debut=deb, fin=fin, periode=per)
        for j in jours for k, (deb, fin, per) in enumerate(HORAIRES)
    ]
    salles = [Salle(id=f"R{i + 1}", nom=f"Salle {i + 1}") for i in range(cfg["salles"])]
    enseignants = [Enseignant(id=f"E{i + 1:02d}", nom=f"Enseignant {i + 1:02d}")
                   for i in range(cfg["enseignants"])]
    ids_e = [e.id for e in enseignants]

    # --- Soutenances, encadrants et jurys équilibrés (H-2, H-6) ---
    ordre = ids_e[:]
    rng.shuffle(ordre)
    charge = {e: 0 for e in ids_e}
    soutenances = []
    for i in range(cfg["soutenances"]):
        encadrant = ordre[i % len(ordre)]
        # Les autres membres : les enseignants les moins chargés (départage aléatoire).
        autres = sorted((e for e in ids_e if e != encadrant),
                        key=lambda e: (charge[e], rng.random()))[:TAILLE_JURY - 1]
        jury = [encadrant] + autres
        for m in jury:
            charge[m] += 1
        soutenances.append(Soutenance(
            id=f"S{i + 1:03d}", titre=f"Projet fictif n°{i + 1:03d}",
            etudiant=f"Étudiant {i + 1:03d}", encadrant=encadrant, jury=jury))

    inst = Instance(
        meta={"nom": f"{taille}_seed{graine}", "taille": taille, "graine": graine,
              "version_generateur": __version__},
        parametres={"taille_jury": TAILLE_JURY, "duree_creneau_min": 60,
                    "creneaux_par_jour": len(HORAIRES)},
        jours=jours, creneaux=creneaux, salles=salles,
        enseignants=enseignants, soutenances=soutenances)

    # --- Indisponibilités fictives par demi-journée (H-7) ---
    demi_journees = [(j["id"], p) for j in jours for p in ("matin", "apres-midi")]
    for e in enseignants:
        for _ in range(rng.choice([0, 1, 1, 2])):
            jour, per = rng.choice(demi_journees)
            bloc = [c.id for c in creneaux if c.jour == jour and c.periode == per]
            libres = len(creneaux) - len(set(e.indisponibilites) | set(bloc))
            if libres >= charge[e.id] + MARGE:        # on garde l'instance réalisable
                e.indisponibilites = sorted(set(e.indisponibilites) | set(bloc))

    prefs = _generer_preferences(inst, rng, charge)
    inst.meta["coherence"] = verifier_coherence(inst, prefs)
    return inst, prefs


def _generer_preferences(inst: Instance, rng: random.Random, charge: dict) -> list[Preference]:
    """Produit des phrases en texte libre ET leur traduction attendue.

    Une phrase composée produit plusieurs préférences (même texte_source).
    """
    prefs: list[Preference] = []
    periode_txt = {"matin": "matin", "apres-midi": "après-midi"}

    def ajouter(ens, texte, type_, dure, jours=(), periodes=(), force=None, justif=""):
        prefs.append(Preference(
            id=f"P{len(prefs) + 1:03d}", enseignant=ens.id, texte_source=texte,
            traduisible=True, type=type_, dure=dure,
            cible=Cible(jours=list(jours), periodes=list(periodes)),
            force=force or rng.choice(["faible", "moyenne", "forte"]), justification=justif))

    for ens in inst.enseignants:
        if rng.random() > PART_AVEC_PREFERENCE:
            continue
        jour = rng.choice(inst.jours)
        per = rng.choice(["matin", "apres-midi"])
        jl, pt = jour["libelle"], periode_txt[per]
        modele = rng.choice(["eviter_demi", "eviter_jour", "souhaiter_matin",
                             "souhaiter_aprem", "regrouper", "absent", "composee"])

        if modele == "absent":
            # Contrainte dure : acceptée seulement si l'enseignant garde assez de créneaux.
            essai = Preference("tmp", ens.id, "", True, "eviter", True,
                               Cible(jours=[jour["id"]], periodes=[per]), "forte")
            libres = len(inst.creneaux) - len(creneaux_interdits(ens.id, inst, prefs + [essai]))
            if libres < charge[ens.id] + MARGE:
                modele = "eviter_demi"  # repli sur une préférence souple

        if modele == "eviter_demi":
            texte = f"Pas le {jl} {pt}, s'il vous plaît."
            ajouter(ens, texte, "eviter", False, [jour["id"]], [per], justif="Refus d'une demi-journée.")
        elif modele == "eviter_jour":
            texte = f"J'aimerais éviter le {jl} si possible."
            ajouter(ens, texte, "eviter", False, [jour["id"]], force="faible", justif="Souhait atténué.")
        elif modele == "souhaiter_matin":
            texte = "Je préfère siéger le matin."
            ajouter(ens, texte, "souhaiter", False, periodes=["matin"])
        elif modele == "souhaiter_aprem":
            texte = "L'après-midi m'arrange davantage."
            ajouter(ens, texte, "souhaiter", False, periodes=["apres-midi"])
        elif modele == "regrouper":
            texte = "Je souhaite regrouper mes soutenances sur le moins de jours possible."
            ajouter(ens, texte, "regrouper", False)
        elif modele == "absent":
            texte = f"Je suis absent le {jl} {pt}."
            ajouter(ens, texte, "eviter", True, [jour["id"]], [per], force="forte",
                    justif="Indisponibilité explicite : contrainte dure.")
        else:  # composee : une phrase -> deux préférences
            texte = f"Pas le {jl} matin, et si possible regroupez mes soutenances."
            ajouter(ens, texte, "eviter", False, [jour["id"]], ["matin"], force="moyenne")
            ajouter(ens, texte, "regrouper", False, force="faible")
        ens.preferences_texte.append(texte)
    return prefs
