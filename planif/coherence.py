"""Contrôle de cohérence d'une instance : conditions NÉCESSAIRES de réalisabilité.

Important pour l'oral : ces tests peuvent prouver qu'une instance est
IRRÉALISABLE (si une condition échoue), mais jamais qu'elle est réalisable.
Seul le solveur CP-SAT peut prouver la réalisabilité (statut OPTIMAL/FEASIBLE)
ou l'irréalisabilité complète (statut INFEASIBLE).
"""

from __future__ import annotations

from planif.modele import Instance, Preference, creneaux_interdits


def verifier_coherence(inst: Instance, prefs: list[Preference]) -> dict:
    problemes: list[str] = []
    avertissements: list[str] = []
    tous = set(inst.ids_creneaux())

    # Condition 1 : assez de couples (créneau, salle) pour toutes les soutenances.
    capacite = len(inst.salles) * len(tous)
    if len(inst.soutenances) > capacite:
        problemes.append(
            f"Capacité insuffisante : {len(inst.soutenances)} soutenances pour "
            f"{capacite} couples (créneau, salle).")

    # Condition 2 : chaque enseignant a assez de créneaux autorisés pour sa charge.
    autorises = {e.id: tous - creneaux_interdits(e.id, inst, prefs) for e in inst.enseignants}
    for e in inst.enseignants:
        charge = len(inst.soutenances_de(e.id))
        libres = len(autorises[e.id])
        if charge > libres:
            problemes.append(
                f"Enseignant {e.id} : {charge} soutenances mais seulement {libres} créneaux autorisés.")
        elif charge and libres - charge <= 1:
            avertissements.append(
                f"Enseignant {e.id} : situation tendue ({charge} soutenances, {libres} créneaux autorisés).")

    # Condition 3 : chaque jury a au moins un créneau commun autorisé.
    for s in inst.soutenances:
        communs = set.intersection(*(autorises[m] for m in s.jury)) if s.jury else set()
        if not communs:
            problemes.append(f"Soutenance {s.id} : aucun créneau commun autorisé pour le jury {s.jury}.")

    return {
        "conditions_necessaires_ok": not problemes,
        "problemes": problemes,
        "avertissements": avertissements,
        "realisabilite": ("irréalisable (condition nécessaire violée)" if problemes
                          else "non prouvée : à confirmer par CP-SAT"),
    }
