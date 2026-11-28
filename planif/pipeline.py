"""Exécution de bout en bout.

    python -m planif.pipeline --taille petite --graine 42 --approche les_deux

Étapes : générer -> enregistrer -> RECHARGER depuis le disque -> résoudre
(CP-SAT et/ou Contract Net, avec EXACTEMENT les mêmes fichiers) -> vérifier
-> enregistrer planning + trace -> afficher un résumé.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from planif.evaluation import comparer, ecrire_trace, empreinte_sha256, nouveau_run_id
from planif.generateur import SOURCE_PREFERENCES, TAILLES, generer
from planif.modele import (charger_instance, charger_preferences, ecrire_json, instance_vers_dict,
                           lire_json, preferences_vers_dict)
from planif.sma.coordinateur import negocier
from planif.solveur_cpsat import LIMITE_DETERMINISTE, LIMITE_TEMPS_REEL_S, resoudre
from planif.verificateur import verifier

RACINE = Path(__file__).resolve().parent.parent


def executer(taille: str, graine: int, approches: list[str],
             limite_temps_s: float = LIMITE_TEMPS_REEL_S,
             max_tours: int = 5, nb_workers: int = 1, racine: Path = RACINE,
             afficher: bool = True, limite_deterministe: float = LIMITE_DETERMINISTE,
             phase: str | None = None) -> dict:
    nom = f"{taille}_seed{graine}"
    ch_inst = racine / "data" / "instances" / f"{nom}.json"
    ch_pref = racine / "data" / "preferences" / f"{nom}.json"

    # 1. Génération et enregistrement
    inst, prefs = generer(taille, graine)
    ecrire_json(ch_inst, instance_vers_dict(inst))
    ecrire_json(ch_pref, preferences_vers_dict(prefs, nom, SOURCE_PREFERENCES))

    # 2. Rechargement depuis le disque (valide aussi le format JSON)
    inst = charger_instance(ch_inst)
    prefs = charger_preferences(ch_pref, inst)
    inst_json, pref_json = lire_json(ch_inst), lire_json(ch_pref)   # entrées du vérificateur
    coherence = inst.meta["coherence"]
    # Empreintes des fichiers EXACTEMENT tels qu'ils ont été chargés (C8).
    # Les deux approches lisent les mêmes fichiers : leurs traces portent les mêmes empreintes.
    empreintes = {"instance_fichier": str(ch_inst.relative_to(racine)),
                  "instance_sha256": empreinte_sha256(ch_inst),
                  "preferences_fichier": str(ch_pref.relative_to(racine)),
                  "preferences_sha256": empreinte_sha256(ch_pref)}

    resultats, sortie = {}, {"instance": nom, "coherence": coherence, "approches": {},
                             "empreintes": empreintes}
    for approche in approches:
        # 3. Résolution
        if approche == "cpsat":
            planning = resoudre(inst, prefs, limite_deterministe=limite_deterministe,
                                limite_temps_s=limite_temps_s, graine=graine, nb_workers=nb_workers)
            parametres = {"random_seed": graine, "num_workers": nb_workers,
                          "limite_deterministe": limite_deterministe,
                          "limite_temps_reel_s": limite_temps_s, "agreger_salles": True}
        else:
            planning = negocier(inst, prefs, max_tours=max_tours)
            parametres = {"max_tours": max_tours}
        parametres.update({"graine_instance": graine, "source_preferences": SOURCE_PREFERENCES,
                           "llm_modele": None})
        # 4. Vérification indépendante
        rapport = verifier(inst_json, pref_json, planning)
        # 5. Enregistrement
        run_id = nouveau_run_id(approche, nom)
        ch_planning = racine / "results" / "plannings" / f"{run_id}.json"
        ecrire_json(ch_planning, {**planning, "verification": rapport, "empreintes": empreintes},
                    ecraser=False)
        ch_trace = ecrire_trace(racine / "runs", run_id, approche, nom, parametres,
                                planning, rapport, ch_planning.relative_to(racine), empreintes,
                                phase=phase)
        resultats[approche] = (planning, rapport)
        sortie["approches"][approche] = {"planning": planning, "verification": rapport,
                                         "trace": ch_trace, "run_id": run_id}
    sortie["comparaison"] = comparer(resultats)
    if afficher:
        afficher_resume(sortie)
    return sortie


def afficher_resume(sortie: dict) -> None:
    coh = sortie["coherence"]
    print(f"\n=== Instance {sortie['instance']} ===")
    print(f"Cohérence des données : {coh['realisabilite']}")
    for p in coh["problemes"]:
        print(f"  [PROBLÈME] {p}")
    for a in coh["avertissements"]:
        print(f"  [avertissement] {a}")
    for approche, r in sortie["approches"].items():
        pl, v, m = r["planning"], r["verification"], r["planning"]["mesures"]
        print(f"\n--- {approche} ---")
        if m.get("statut_solveur"):
            preuve = "optimalité prouvée" if m["optimalite_prouvee"] else "optimalité NON prouvée"
            print(f"Statut solveur      : {m['statut_solveur']} ({preuve}, arrêt : {m['arret']})")
            print(f"Reproductible       : {'oui' if m['reproductible'] else 'NON'} "
                  f"(temps déterministe {m['temps_deterministe']} / "
                  f"{m['parametres_solveur']['max_deterministic_time']})")
        if m.get("tours"):
            print(f"Tours de négociation: {m['tours']} / {m['max_tours']}")
        print(f"Soutenances placées : {v['nb_placees']} / {v['nb_soutenances']} (planning {pl['statut']})")
        print(f"Planning VALIDE     : {'oui' if v['valide'] else 'NON'}")
        print(f"Violations dures    : {v['nb_violations_dures']} {v['violations_par_code'] or ''}")
        for viol in v["violations_dures"][:5]:
            print(f"    - [{viol['code']}] {viol['message']}")
        for np_ in pl["non_planifiees"][:5]:
            print(f"    - non planifiée {np_['soutenance']} : {np_['cause']}")
        ps, pd, rg = v["preferences_souples"], v["preferences_dures"], v["regroupement"]
        taux = "n/a" if ps["taux"] is None else f"{ps['taux']:.0%}"
        print(f"Préférences souples : {ps['satisfaites']}/{ps['total']} satisfaites ({taux})")
        print(f"Préférences dures   : {pd['respectees']}/{pd['total']} respectées")
        print(f"Regroupement        : {rg['enseignants_a_la_borne']}/{rg['nb_enseignants']} enseignants "
              f"à la borne inférieure, écart total {rg['ecart_total']} jour(s)")
        print(f"Score Z (vérif.)    : {v['score_Z']}" + ("" if v["valide"] else "  (non significatif : planning non valide)"))
        print(f"Temps               : {m['temps_s']} s")
        if m.get("messages") is not None:
            print(f"Messages            : {m['messages']} {m['messages_par_performatif']}")
        print(f"Trace               : {r['trace']}")
    comp = sortie.get("comparaison")
    if comp:
        print("\n--- Comparaison ---")
        if not comp["comparable"]:
            print(comp["raison"])
        else:
            rel = "n/a" if comp["ecart_relatif"] is None else f"{comp['ecart_relatif']:+.1%}"
            print(f"Contract Net vs CP-SAT : {comp['nature']} : {comp['ecart_absolu']:+} points ({rel}) "
                  f"{comp['remarque']}")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Pipeline de planification de soutenances.")
    ap.add_argument("--taille", choices=list(TAILLES), default="petite")
    ap.add_argument("--graine", type=int, default=42)
    ap.add_argument("--approche", choices=["cpsat", "contract_net", "les_deux"], default="les_deux")
    ap.add_argument("--limite-deterministe", type=float, default=LIMITE_DETERMINISTE,
                    help="limite CP-SAT en temps déterministe (reproductible)")
    ap.add_argument("--limite-temps", type=float, default=LIMITE_TEMPS_REEL_S,
                    help="garde-fou CP-SAT en secondes réelles (non reproductible s'il se déclenche)")
    ap.add_argument("--workers", type=int, default=1, help="workers CP-SAT (1 = reproductible)")
    ap.add_argument("--max-tours", type=int, default=5, help="tours Contract Net (paramètre expérimental)")
    a = ap.parse_args(argv)
    approches = ["cpsat", "contract_net"] if a.approche == "les_deux" else [a.approche]
    executer(a.taille, a.graine, approches, a.limite_temps, a.max_tours, a.workers,
             limite_deterministe=a.limite_deterministe)


if __name__ == "__main__":
    main()
