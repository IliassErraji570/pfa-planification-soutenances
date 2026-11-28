"""Scénario de perturbation et de replanification (F8, A4).

    python -m planif.scenario_perturbation --taille petite --graine 42

Étapes :
  1. plannings INITIAUX (CP-SAT et Contract Net) via le pipeline habituel ;
  2. choix reproductible d'un enseignant et d'une journée (graine) ;
  3. instance perturbée : l'enseignant est indisponible toute la journée (CD6) ;
  4. replanification CP-SAT : problème complet à nouveau, avec pénalité de stabilité ;
  5. replanification Contract Net : réparation locale, ou renégociation complète en repli ;
  6. vérification INDÉPENDANTE des deux nouveaux plannings sur l'instance perturbée ;
  7. traces `phase = "apres_perturbation"` reliées à la trace initiale.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from planif.coherence import verifier_coherence
from planif.evaluation import ecrire_trace, empreinte_sha256, nouveau_run_id
from planif.generateur import TAILLES
from planif.modele import charger_instance, charger_preferences, ecrire_json, instance_vers_dict, lire_json
from planif.perturbation import (appliquer_perturbation, choisir_perturbation, mesurer_deplacements,
                                 soutenances_impactees)
from planif.pipeline import RACINE, executer
from planif.sma.coordinateur import replanifier
from planif.solveur_cpsat import LIMITE_DETERMINISTE, LIMITE_TEMPS_REEL_S, POIDS_STABILITE, resoudre
from planif.verificateur import verifier


class ScenarioImpossible(RuntimeError):
    """Levée si un planning initial n'est pas valide : on ne perturbe pas un planning faux."""


def executer_scenario(taille: str, graine: int, graine_perturbation: int | None = None,
                      racine: Path = RACINE, afficher: bool = True,
                      limite_deterministe: float = LIMITE_DETERMINISTE,
                      limite_temps_s: float = LIMITE_TEMPS_REEL_S, max_tours: int = 5,
                      poids_stabilite: int = POIDS_STABILITE) -> dict:
    gp = graine if graine_perturbation is None else graine_perturbation
    racine = Path(racine)

    # 1. Plannings initiaux
    initial = executer(taille, graine, ["cpsat", "contract_net"], limite_temps_s=limite_temps_s,
                       max_tours=max_tours, racine=racine, afficher=False,
                       limite_deterministe=limite_deterministe, phase="initial")
    invalides = [a for a, r in initial["approches"].items() if not r["verification"]["valide"]]
    if invalides:
        raise ScenarioImpossible(f"Planning initial non valide pour : {', '.join(invalides)}. "
                                 "La perturbation n'a de sens que sur un planning initial valide.")
    emp = initial["empreintes"]
    inst = charger_instance(racine / emp["instance_fichier"])
    prefs = charger_preferences(racine / emp["preferences_fichier"], inst)
    pref_json = lire_json(racine / emp["preferences_fichier"])
    plannings_init = {a: r["planning"] for a, r in initial["approches"].items()}

    # 2-3. Perturbation reproductible et instance perturbée
    pert = choisir_perturbation(inst, plannings_init, gp)
    inst_p = appliquer_perturbation(inst, pert)
    ch_inst_p = racine / "data" / "instances" / f"{inst_p.meta['nom']}.json"
    ecrire_json(ch_inst_p, instance_vers_dict(inst_p))
    inst_p = charger_instance(ch_inst_p)          # rechargement = validation du fichier
    inst_p_json = lire_json(ch_inst_p)
    empreintes_p = {**emp, "instance_fichier": str(ch_inst_p.relative_to(racine)),
                    "instance_sha256": empreinte_sha256(ch_inst_p),
                    "instance_source_sha256": emp["instance_sha256"]}

    sortie = {"instance": inst.meta["nom"], "perturbation": pert, "initial": initial, "apres": {},
              "coherence_perturbee": verifier_coherence(inst_p, prefs)}
    for approche, p_init in plannings_init.items():
        # 4-5. Replanification
        if approche == "cpsat":
            planning = resoudre(inst_p, prefs, limite_deterministe=limite_deterministe,
                                limite_temps_s=limite_temps_s, graine=graine,
                                planning_reference=p_init, poids_stabilite=poids_stabilite)
            mode = planning["mesures"]["stabilite"]["mode"]
            parametres = {"random_seed": graine, "num_workers": 1, "limite_deterministe": limite_deterministe,
                          "limite_temps_reel_s": limite_temps_s, "poids_stabilite": poids_stabilite}
        else:
            planning = replanifier(inst_p, prefs, p_init, pert, max_tours=max_tours,
                                   poids_stabilite=poids_stabilite)
            mode = planning["mesures"]["mode_replanification"]
            parametres = {"max_tours": max_tours, "poids_stabilite": poids_stabilite}
        impactees = soutenances_impactees(inst_p, p_init, pert)
        jury_de = {s.id: s.jury for s in inst_p.soutenances}
        sur_indispo = sum(1 for af in planning["affectations"]
                          if af["creneau"] in pert["creneaux"] and pert["enseignant"] in jury_de[af["soutenance"]])
        planning["mesures"]["replanification"] = {
            "mode": mode, "perturbation": pert,
            "affectations_sur_indisponibilite": sur_indispo,
            **mesurer_deplacements(p_init, planning, impactees)}
        parametres.update({"graine_instance": graine, "graine_perturbation": gp, "perturbation": pert})

        # 6. Vérification indépendante sur l'instance PERTURBÉE
        rapport = verifier(inst_p_json, pref_json, planning)

        # 7. Enregistrement
        run_id = nouveau_run_id(f"{approche}_replan", inst.meta["nom"])
        ch_planning = racine / "results" / "plannings" / f"{run_id}.json"
        ecrire_json(ch_planning, {**planning, "verification": rapport, "empreintes": empreintes_p},
                    ecraser=False)
        ch_trace = ecrire_trace(racine / "runs", run_id, approche, inst_p.meta["nom"], parametres,
                                planning, rapport, ch_planning.relative_to(racine), empreintes_p,
                                phase="apres_perturbation",
                                trace_initiale=initial["approches"][approche]["run_id"])
        sortie["apres"][approche] = {"planning": planning, "verification": rapport, "trace": ch_trace}

    if afficher:
        afficher_resume(sortie)
    return sortie


def afficher_resume(sortie: dict) -> None:
    p = sortie["perturbation"]
    print(f"\n=== Scénario de perturbation : {sortie['instance']} ===")
    print(f"Perturbation : {p['enseignant']} indisponible le jour {p['jour']} "
          f"(graine {p['graine']}, {p['nb_candidats']} couples candidats, portée : {p['portee']})")
    coh = sortie["coherence_perturbee"]
    print(f"Instance perturbée       : {coh['realisabilite']}")
    for pb in coh["problemes"]:
        print(f"  [PROBLÈME] {pb}")
    cp = sortie["apres"]["cpsat"]["planning"]["mesures"]["statut_solveur"]
    if cp == "INFEASIBLE":
        print("  CP-SAT PROUVE qu'aucun planning valide n'existe après cette perturbation : "
              "aucune approche ne peut réussir (essayer une autre --graine-perturbation).")
    for approche in ("cpsat", "contract_net"):
        v0 = sortie["initial"]["approches"][approche]["verification"]
        m0 = sortie["initial"]["approches"][approche]["planning"]["mesures"]
        r = sortie["apres"][approche]
        v1, m1 = r["verification"], r["planning"]["mesures"]
        rp = m1["replanification"]
        print(f"\n--- {approche} ---")
        print(f"Mode de replanification  : {rp['mode']}")
        if m1.get("statut_solveur"):
            print(f"Statut solveur           : initial {m0['statut_solveur']} -> après {m1['statut_solveur']}")
        print(f"Valide                   : initial {'oui' if v0['valide'] else 'NON'} -> "
              f"après {'oui' if v1['valide'] else 'NON'} ({v1['nb_violations_dures']} violation(s) dure(s))")
        print(f"Soutenances touchées     : {rp['nb_impactees']} {rp['impactees']}")
        print(f"Soutenances déplacées    : {rp['nb_deplacees']} (dont {rp['nb_deplacees_hors_impactees']} "
              f"non touchées) ; changements de salle seuls : {rp['nb_changements_salle_seule']}")
        print(f"Sur l'indisponibilité    : {rp['affectations_sur_indisponibilite']}")
        z1 = v1["score_Z"] if v1["valide"] else "n/a (planning non valide)"
        print(f"Score Z (vérif.)         : initial {v0['score_Z']} -> après {z1}")
        for np_ in r["planning"]["non_planifiees"][:5]:
            print(f"    - non planifiée {np_['soutenance']} : {np_['cause']}")
        print(f"Temps de replanification : {m1['temps_s']} s (initial : {m0['temps_s']} s)")
        if m1.get("messages") is not None:
            print(f"Messages replanification : {m1['messages']} (initial : {m0['messages']}) "
                  f"{m1['messages_par_performatif']}")
        print(f"Trace                    : {r['trace']}")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Scénario de perturbation et de replanification (F8).")
    ap.add_argument("--taille", choices=list(TAILLES), default="petite")
    ap.add_argument("--graine", type=int, default=42, help="graine de l'instance et du solveur")
    ap.add_argument("--graine-perturbation", type=int, default=None,
                    help="graine du choix de l'enseignant et du jour (défaut : --graine)")
    ap.add_argument("--limite-deterministe", type=float, default=LIMITE_DETERMINISTE)
    ap.add_argument("--limite-temps", type=float, default=LIMITE_TEMPS_REEL_S)
    ap.add_argument("--max-tours", type=int, default=5)
    ap.add_argument("--poids-stabilite", type=int, default=POIDS_STABILITE,
                    help="coût CP-SAT d'un déplacement (hypothèse μ = 20)")
    a = ap.parse_args(argv)
    executer_scenario(a.taille, a.graine, a.graine_perturbation, limite_deterministe=a.limite_deterministe,
                      limite_temps_s=a.limite_temps, max_tours=a.max_tours, poids_stabilite=a.poids_stabilite)


if __name__ == "__main__":
    main()
