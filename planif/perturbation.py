"""Perturbation (F8, A4) : un enseignant devient indisponible une journée entière.

Hypothèse H-11 (docs/cadrage/decisions_et_hypotheses.md) : l'enseignant est tiré
au hasard avec une graine, parmi les journées où il siège réellement.

Ce module ne résout rien : il CHOISIT la perturbation, construit l'instance
perturbée et MESURE les déplacements entre deux plannings.
"""

from __future__ import annotations

import copy
import random

from planif.modele import Instance


def _presences(inst: Instance, planning: dict) -> set[tuple[str, str]]:
    """Couples (enseignant, jour) où l'enseignant siège dans le planning."""
    jour_de = {c.id: c.jour for c in inst.creneaux}
    jury_de = {s.id: s.jury for s in inst.soutenances}
    return {(m, jour_de[af["creneau"]])
            for af in planning["affectations"] for m in jury_de[af["soutenance"]]}


def choisir_perturbation(inst: Instance, plannings: dict[str, dict], graine: int) -> dict:
    """Choisit (enseignant, jour) de façon reproductible.

    Pour une comparaison équitable, on tire de préférence un couple où
    l'enseignant siège ce jour-là dans TOUS les plannings initiaux. Sinon, on
    se rabat sur le premier planning fourni, et on le signale.
    """
    ensembles = [_presences(inst, p) for p in plannings.values()]
    communs = set.intersection(*ensembles)
    if communs:
        candidats, portee = sorted(communs), "toutes_les_approches"
    else:
        candidats, portee = sorted(ensembles[0]), f"seulement_{next(iter(plannings))}"
    if not candidats:
        raise ValueError("Aucun enseignant ne siège dans le planning initial : perturbation impossible.")
    enseignant, jour = random.Random(graine).choice(candidats)
    creneaux = [c.id for c in inst.creneaux if c.jour == jour]
    return {"enseignant": enseignant, "jour": jour, "creneaux": creneaux,
            "graine": graine, "portee": portee, "nb_candidats": len(candidats)}


def appliquer_perturbation(inst: Instance, perturbation: dict) -> Instance:
    """Copie de l'instance où l'enseignant est indisponible toute la journée (CD6).

    L'instance d'origine n'est pas modifiée.
    """
    nouvelle = copy.deepcopy(inst)
    ens = next(e for e in nouvelle.enseignants if e.id == perturbation["enseignant"])
    ens.indisponibilites = sorted(set(ens.indisponibilites) | set(perturbation["creneaux"]))
    nouvelle.meta["nom"] = f"{inst.meta['nom']}_pert_{perturbation['enseignant']}_{perturbation['jour']}"
    nouvelle.meta["perturbation"] = {k: perturbation[k] for k in ("enseignant", "jour", "creneaux", "graine")}
    nouvelle.meta["instance_source"] = inst.meta["nom"]
    return nouvelle


def soutenances_impactees(inst: Instance, planning: dict, perturbation: dict) -> list[str]:
    """Soutenances du planning initial dont le jury contient l'enseignant le jour perturbé."""
    jury_de = {s.id: s.jury for s in inst.soutenances}
    interdits = set(perturbation["creneaux"])
    return sorted(af["soutenance"] for af in planning["affectations"]
                  if af["creneau"] in interdits and perturbation["enseignant"] in jury_de[af["soutenance"]])


def mesurer_deplacements(initial: dict, final: dict, impactees: list[str]) -> dict:
    """Compare deux plannings.

    - « déplacée » : le CRÉNEAU a changé (métrique principale, A4) ;
    - « changement de salle » : même créneau, autre salle (compté à part, car les
      salles sont identiques par hypothèse H-10).
    """
    avant = {a["soutenance"]: (a["creneau"], a["salle"]) for a in initial["affectations"]}
    apres = {a["soutenance"]: (a["creneau"], a["salle"]) for a in final["affectations"]}
    deplacees = sorted(s for s in avant if s in apres and apres[s][0] != avant[s][0])
    salle = sorted(s for s in avant if s in apres and apres[s][0] == avant[s][0] and apres[s][1] != avant[s][1])
    return {
        "nb_impactees": len(impactees),
        "impactees": impactees,
        "nb_deplacees": len(deplacees),
        "deplacees": deplacees,
        "nb_deplacees_hors_impactees": len(set(deplacees) - set(impactees)),
        "nb_changements_salle_seule": len(salle),
        "nb_perdues": len(set(avant) - set(apres)),   # placées avant, non placées après
    }
