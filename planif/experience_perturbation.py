"""Expérience de robustesse (F8, A4) : perturbation + replanification, plusieurs tailles et graines.

    python -m planif.experience_perturbation --tailles petite moyenne grande --graines 42 123 2026

Réutilise planif.scenario_perturbation (aucune logique nouvelle de replanification).
Un scénario impossible (planning initial non valide) ou une perturbation qui rend
l'instance irréalisable est CONSERVÉ comme ligne de résultat, avec sa cause.
Résultats : results/experiences/<run_id>.json et .csv (jamais écrasés).
"""

from __future__ import annotations

import argparse
import csv
import io
import sys
from datetime import datetime
from pathlib import Path

from planif.evaluation import info_git, nouveau_run_id, versions
from planif.generateur import TAILLES
from planif.modele import ecrire_json
from planif.pipeline import RACINE
from planif.scenario_perturbation import ScenarioImpossible, executer_scenario
from planif.solveur_cpsat import LIMITE_DETERMINISTE, POIDS_STABILITE
from planif.synthese import agreger

COLONNES = ["taille", "graine", "graine_perturbation", "methode", "statut_experience", "cause_echec",
            "enseignant", "jour", "portee", "instance_perturbee_realisable", "mode_replanification",
            "valide_initial", "valide_apres", "violations_dures_apres", "nb_impactees", "nb_deplacees",
            "nb_deplacees_hors_impactees", "nb_changements_salle_seule", "affectations_sur_indisponibilite",
            "score_Z_initial", "score_Z_apres", "taux_souples_initial", "taux_souples_apres",
            "temps_initial_s", "temps_replanification_s", "messages_initial", "messages_replanification",
            "statut_solveur_initial", "statut_solveur_apres", "instance_sha256", "trace_initiale", "trace_apres"]
MESURES = ["valide_apres", "nb_deplacees", "nb_deplacees_hors_impactees", "temps_replanification_s",
           "messages_replanification", "score_Z_initial", "score_Z_apres", "taux_souples_apres"]


def lignes_scenario(s: dict, taille: str, graine: int) -> list[dict]:
    p = s["perturbation"]
    realisable = s["apres"]["cpsat"]["planning"]["mesures"]["statut_solveur"] != "INFEASIBLE"
    lignes = []
    for methode in ("cpsat", "contract_net"):
        i, a = s["initial"]["approches"][methode], s["apres"][methode]
        v0, v1 = i["verification"], a["verification"]
        m0, m1 = i["planning"]["mesures"], a["planning"]["mesures"]
        rp = m1["replanification"]
        lignes.append({
            "taille": taille, "graine": graine, "graine_perturbation": p["graine"], "methode": methode,
            "statut_experience": "ok", "cause_echec": None,
            "enseignant": p["enseignant"], "jour": p["jour"], "portee": p["portee"],
            "instance_perturbee_realisable": realisable, "mode_replanification": rp["mode"],
            "valide_initial": v0["valide"], "valide_apres": v1["valide"],
            "violations_dures_apres": v1["nb_violations_dures"],
            "nb_impactees": rp["nb_impactees"], "nb_deplacees": rp["nb_deplacees"],
            "nb_deplacees_hors_impactees": rp["nb_deplacees_hors_impactees"],
            "nb_changements_salle_seule": rp["nb_changements_salle_seule"],
            "affectations_sur_indisponibilite": rp["affectations_sur_indisponibilite"],
            "score_Z_initial": v0["score_Z"] if v0["valide"] else None,
            "score_Z_apres": v1["score_Z"] if v1["valide"] else None,
            "taux_souples_initial": v0["preferences_souples"]["taux"],
            "taux_souples_apres": v1["preferences_souples"]["taux"] if v1["valide"] else None,
            "temps_initial_s": m0["temps_s"], "temps_replanification_s": m1["temps_s"],
            "messages_initial": m0.get("messages"), "messages_replanification": m1.get("messages"),
            "statut_solveur_initial": m0.get("statut_solveur"), "statut_solveur_apres": m1.get("statut_solveur"),
            "instance_sha256": s["initial"]["empreintes"]["instance_sha256"],
            "trace_initiale": i["run_id"], "trace_apres": Path(a["trace"]).stem})
    return lignes


def ligne_echec(taille, graine, cause) -> list[dict]:
    return [{**{c: None for c in COLONNES}, "taille": taille, "graine": graine, "methode": m,
             "statut_experience": "echec", "cause_echec": cause} for m in ("cpsat", "contract_net")]


def executer_experience(tailles, graines, racine: Path = RACINE, afficher: bool = True,
                        limite_deterministe: float = LIMITE_DETERMINISTE, max_tours: int = 5,
                        poids_stabilite: int = POIDS_STABILITE) -> dict:
    lignes = []
    for taille in tailles:
        for graine in graines:
            try:
                s = executer_scenario(taille, graine, racine=racine, afficher=False,
                                      limite_deterministe=limite_deterministe, max_tours=max_tours,
                                      poids_stabilite=poids_stabilite)
                lignes += lignes_scenario(s, taille, graine)
            except ScenarioImpossible as err:
                lignes += ligne_echec(taille, graine, str(err))
    synthese = agreger([l for l in lignes if l["statut_experience"] == "ok"], ["taille", "methode"], MESURES)
    run_id = nouveau_run_id("experience_perturbation", "-".join(tailles))
    dossier = Path(racine) / "results" / "experiences"
    resultat = {"type": "experience_perturbation", "run_id": run_id,
                "date": datetime.now().isoformat(timespec="microseconds"), **info_git(), "versions": versions(),
                "parametres": {"tailles": list(tailles), "graines": list(graines),
                               "limite_deterministe": limite_deterministe, "max_tours": max_tours,
                               "poids_stabilite": poids_stabilite, "preferences": "reference (generateur)"},
                "lignes": lignes, "synthese": synthese}
    ecrire_json(dossier / f"{run_id}.json", resultat, ecraser=False)
    tampon = io.StringIO()
    w = csv.DictWriter(tampon, fieldnames=COLONNES, lineterminator="\n")
    w.writeheader()
    w.writerows(lignes)
    with open(dossier / f"{run_id}.csv", "x", encoding="utf-8", newline="") as f:
        f.write(tampon.getvalue())
    resultat["chemins"] = [str(dossier / f"{run_id}.json"), str(dossier / f"{run_id}.csv")]
    if afficher:
        for l in lignes:
            print(f"{l['taille']:<8}{l['graine']:<6}{l['methode']:<13}{l['statut_experience']:<6}"
                  f"{str(l['enseignant']):<5}{str(l['jour']):<4}réalisable={l['instance_perturbee_realisable']} "
                  f"valide {l['valide_initial']}->{l['valide_apres']} touchées={l['nb_impactees']} "
                  f"déplacées={l['nb_deplacees']} t={l['temps_replanification_s']} msg={l['messages_replanification']}")
        for c in resultat["chemins"]:
            print(f"Résultats : {c}")
    return resultat


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Expérience de perturbation / replanification.")
    ap.add_argument("--tailles", nargs="+", choices=list(TAILLES), default=list(TAILLES))
    ap.add_argument("--graines", nargs="+", type=int, default=[42, 123, 2026])
    ap.add_argument("--limite-deterministe", type=float, default=LIMITE_DETERMINISTE)
    ap.add_argument("--max-tours", type=int, default=5)
    ap.add_argument("--poids-stabilite", type=int, default=POIDS_STABILITE)
    a = ap.parse_args(argv)
    executer_experience(a.tailles, a.graines, limite_deterministe=a.limite_deterministe,
                        max_tours=a.max_tours, poids_stabilite=a.poids_stabilite)
    return 0


if __name__ == "__main__":
    sys.exit(main())
