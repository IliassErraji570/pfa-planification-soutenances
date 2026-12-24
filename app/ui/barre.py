"""Éléments communs aux pages administratives : barre supérieure (planning utilisé + état), états en langage
simple, absences par date. Aucune notion technique (méthode, solveur, score) n'apparaît ici."""

from __future__ import annotations

from datetime import date

import streamlit as st

from planif import operations
from planif.dates import date_fr, jour_semaine
from planif.modele import Instance

# État du planning utilisé (= planning de référence), revérifié par le vérificateur indépendant.
ETATS = {
    "valide": ("Valide", "green", ":material/verified:",
               "Le planning respecte toutes les contraintes actuelles."),
    "a_revoir": ("À vérifier", "orange", ":material/warning:",
                 "Des données ont changé depuis : le planning ne les respecte plus. Déclarez l'absence ou "
                 "réorganisez les soutenances."),
    "en_attente": ("Décision attendue", "blue", ":material/hourglass_top:",
                   "Une nouvelle version attend votre confirmation."),
    "invalide": ("Inutilisable", "red", ":material/error:",
                 "Le contrôle indépendant détecte une erreur dans ce planning : ne l'utilisez pas."),
    "aucun": ("Aucun planning retenu", "gray", ":material/event_note:",
              "Aucun planning n'a encore été retenu."),
}


def periode(dates: dict | None) -> str:
    """« du lundi 11/01/2027 au vendredi 15/01/2027 (3 dates) »."""
    if not dates:
        return "dates non définies"
    ds = sorted(date.fromisoformat(x) for x in dates.values())
    if len(ds) == 1:
        return f"le {jour_semaine(ds[0]).lower()} {date_fr(ds[0])}"
    return (f"du {jour_semaine(ds[0]).lower()} {date_fr(ds[0])} au {jour_semaine(ds[-1]).lower()} "
            f"{date_fr(ds[-1])} ({len(ds)} dates)")


def date_courte(iso: str | None) -> str:
    if not iso:
        return "—"
    d = date.fromisoformat(iso)
    return f"{jour_semaine(d)} {date_fr(d)}"


def etat_planning() -> dict:
    """État du planning utilisé, recalculé à chaque affichage (jamais « utilisable » sur parole).
    barre_haut() le renvoie : la page le réutilise au lieu de le recalculer."""
    return operations.etat_tableau_de_bord()


def barre_haut(titre: str, sous_titre: str | None = None) -> dict:
    """Titre de la page + planning utilisé et son état. Renvoie l'état (réutilisable par la page)."""
    etat = etat_planning()
    c = st.columns([3, 2], vertical_alignment="bottom")
    c[0].title(titre)
    libelle, couleur, icone, _ = ETATS[etat["etat"]]
    with c[1]:
        ligne = st.container(horizontal=True, horizontal_alignment="right", vertical_alignment="center")
        if etat["reference"]:
            plan = operations.charger_planning(etat["reference"])
            ligne.caption("Planning retenu : " + periode((plan.get("calendrier") or {}).get("dates")))
        ligne.badge(libelle, color=couleur, icon=icone)
    if sous_titre:
        st.caption(sous_titre)
    return etat


def absents_par_jour(inst: Instance, dates: dict | None) -> dict[str, list[dict]]:
    """{jour: [{"id", "nom", "plage", "complet"}]} : enseignants indisponibles (indisponibilités connues et
    absences imprévues de la version), journée complète ou partie de la journée."""
    sortie = {}
    for j in inst.jours:
        du_jour = [c for c in inst.creneaux if c.jour == j["id"]]
        ids = {c.id for c in du_jour}
        liste = []
        for e in inst.enseignants:
            pris = set(e.indisponibilites) & ids
            if not pris:
                continue
            complet = len(pris) == len(du_jour)
            plages = [p.split(" ", 1)[1] for p in operations.plages_lisibles(inst, pris)]
            liste.append({"id": e.id, "nom": e.nom, "complet": complet,
                          "plage": "toute la journée" if complet else ", ".join(plages)})
        sortie[j["id"]] = sorted(liste, key=lambda x: (not x["complet"], x["nom"]))
    return sortie


def message_simple(texte: str) -> str:
    """Retire les noms de méthodes des messages destinés à l'administration."""
    for terme in ("CP-SAT", "Contract Net", "solveur"):
        texte = texte.replace(terme, "méthode")
    return texte
