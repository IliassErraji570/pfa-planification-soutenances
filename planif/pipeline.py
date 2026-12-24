"""Exécution de bout en bout.

    python -m planif.pipeline --taille petite --graine 42 --approche les_deux

Étapes : générer -> enregistrer -> RECHARGER depuis le disque -> résoudre
(CP-SAT et/ou Contract Net, avec EXACTEMENT les mêmes fichiers) -> vérifier
-> enregistrer planning + trace -> afficher un résumé.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from planif.coherence import verifier_coherence
from planif.evaluation import comparer, ecrire_trace, empreinte_sha256, nouveau_run_id
from planif.generateur import SOURCE_PREFERENCES, TAILLES, generer
from planif.modele import (charger_instance, charger_preferences, ecrire_json, instance_vers_dict,
                           lire_json, preferences_vers_dict)
from planif.nlp.integration import (SOURCE_GOLD, appliquer_phrases_gold, etiquette, fabriquer_fournisseur,
                                    preferences_depuis_texte, slug)
from planif.nlp.traducteur import SEUIL_CONFIANCE
from planif.sma.coordinateur import negocier
from planif.solveur_cpsat import LIMITE_DETERMINISTE, LIMITE_TEMPS_REEL_S, resoudre
from planif.verificateur import verifier

RACINE = Path(__file__).resolve().parent.parent


def executer(taille: str, graine: int, approches: list[str],
             limite_temps_s: float = LIMITE_TEMPS_REEL_S,
             max_tours: int = 5, nb_workers: int = 1, racine: Path = RACINE,
             afficher: bool = True, limite_deterministe: float = LIMITE_DETERMINISTE,
             phase: str | None = None, preferences: str = "reference", fournisseur=None,
             jeu_phrases: str = "generateur", seuil_confiance: float = SEUIL_CONFIANCE) -> dict:
    """preferences = "reference" : préférences JSON de référence (comportement historique) ;
    preferences = "texte"     : préférences TRADUITES depuis le texte des enseignants par
                                `fournisseur` (baseline à règles ou Ollama). Les phrases
                                rejetées ne produisent aucune contrainte.
    jeu_phrases = "generateur" (historique) ou "gold" (phrases du jeu annoté, voir nlp/integration.py).
    Dans tous les cas, chaque planning est AUSSI vérifié contre la référence.
    """
    if preferences not in ("reference", "texte"):
        raise ValueError(f"preferences inconnu : {preferences}")
    if preferences == "texte" and fournisseur is None:
        raise ValueError("preferences='texte' exige un fournisseur de traduction")
    nom = f"{taille}_seed{graine}" + ("_gold" if jeu_phrases == "gold" else "")
    ch_inst = racine / "data" / "instances" / f"{nom}.json"
    ch_ref = racine / "data" / "preferences" / f"{nom}.json"

    # 1. Génération et enregistrement (instance + préférences de RÉFÉRENCE)
    inst, prefs_ref = generer(taille, graine)
    source_ref = SOURCE_PREFERENCES
    if jeu_phrases == "gold":
        inst, prefs_ref = appliquer_phrases_gold(inst, graine)
        inst.meta["nom"] = nom
        inst.meta["coherence"] = verifier_coherence(inst, prefs_ref)
        source_ref = SOURCE_GOLD
    elif jeu_phrases != "generateur":
        raise ValueError(f"jeu_phrases inconnu : {jeu_phrases}")
    ecrire_json(ch_inst, instance_vers_dict(inst))
    ecrire_json(ch_ref, preferences_vers_dict(prefs_ref, nom, source_ref))

    # 2. Rechargement depuis le disque (valide aussi le format JSON)
    inst = charger_instance(ch_inst)
    prefs_ref = charger_preferences(ch_ref, inst)
    traduction = None
    if preferences == "texte":
        # 2 bis. Traduction du texte libre, puis enregistrement et rechargement (validation)
        prefs_trad, traduction = preferences_depuis_texte(inst, fournisseur, seuil_confiance)
        ch_pref = racine / "data" / "preferences" / f"{nom}__texte_{slug(fournisseur)}.json"
        ecrire_json(ch_pref, {**preferences_vers_dict(prefs_trad, nom, f"traduction:{etiquette(fournisseur)}"),
                              "rapport_traduction": traduction})
        prefs = charger_preferences(ch_pref, inst)
    else:
        ch_pref, prefs = ch_ref, prefs_ref
    inst_json, pref_json, ref_json = lire_json(ch_inst), lire_json(ch_pref), lire_json(ch_ref)
    coherence = inst.meta["coherence"]
    # Empreintes des fichiers EXACTEMENT tels qu'ils ont été chargés (C8).
    # Les deux approches lisent les mêmes fichiers : leurs traces portent les mêmes empreintes.
    empreintes = {"instance_fichier": str(ch_inst.relative_to(racine)),
                  "instance_sha256": empreinte_sha256(ch_inst),
                  "preferences_fichier": str(ch_pref.relative_to(racine)),
                  "preferences_sha256": empreinte_sha256(ch_pref),
                  "preferences_reference_fichier": str(ch_ref.relative_to(racine)),
                  "preferences_reference_sha256": empreinte_sha256(ch_ref)}
    nlp = {"source_preferences": preferences, "jeu_phrases": jeu_phrases,
           "fournisseur": etiquette(fournisseur) if traduction else None,
           "est_llm": fournisseur.est_llm if traduction else None,
           "nb_phrases": traduction["nb_phrases"] if traduction else None,
           "nb_phrases_acceptees": traduction["nb_acceptees"] if traduction else None,
           "nb_phrases_rejetees": traduction["nb_rejetees"] if traduction else None,
           "nb_preferences_utilisees": len(prefs), "nb_preferences_reference": len(prefs_ref)}

    resultats, sortie = {}, {"instance": nom, "coherence": coherence, "approches": {},
                             "empreintes": empreintes, "traduction": traduction, "nlp": nlp}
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
        parametres.update({"graine_instance": graine,
                           "source_preferences": pref_json["source"],
                           "llm_modele": fournisseur.modele if traduction and fournisseur.est_llm else None})
        # 4. Vérification indépendante : contre les préférences utilisées ET contre la référence
        rapport = verifier(inst_json, pref_json, planning)
        rapport_ref = rapport if ch_pref == ch_ref else verifier(inst_json, ref_json, planning)
        # 5. Enregistrement (la trace porte la vérification contre la RÉFÉRENCE)
        run_id = nouveau_run_id(approche + ("_texte" if traduction else ""), nom)
        ch_planning = racine / "results" / "plannings" / f"{run_id}.json"
        ecrire_json(ch_planning, {**planning, "verification": rapport, "verification_reference": rapport_ref,
                                  "empreintes": empreintes, "nlp": nlp}, ecraser=False)
        ch_trace = ecrire_trace(racine / "runs", run_id, approche, nom, parametres,
                                planning, rapport_ref, ch_planning.relative_to(racine), empreintes,
                                phase=phase,
                                complements={"nlp": nlp, "verification_preferences_utilisees": {
                                    "valide": rapport["valide"],
                                    "taux_preferences_souples": rapport["preferences_souples"]["taux"],
                                    "score_Z": rapport["score_Z"]}})
        resultats[approche] = (planning, rapport_ref)
        sortie["approches"][approche] = {"planning": planning, "verification": rapport,
                                         "verification_reference": rapport_ref,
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
    tr = sortie.get("traduction")
    if tr:
        print(f"Préférences         : TRADUITES depuis le texte par {tr['fournisseur']}")
        print(f"  Phrases           : {tr['nb_acceptees']} acceptées, {tr['nb_rejetees']} rejetées "
              f"sur {tr['nb_phrases']} -> {tr['nb_preferences']} préférence(s)")
        for rj in tr["rejetees"][:5]:
            print(f"    - rejet {rj['enseignant']} [{rj['motif']}] « {rj['phrase']} »")
        print("  Les résultats ci-dessous sont vérifiés contre les préférences de RÉFÉRENCE.")
    else:
        print(f"Préférences         : référence ({sortie['nlp']['jeu_phrases']})")
    for approche, r in sortie["approches"].items():
        pl, v, m = r["planning"], r["verification_reference"], r["planning"]["mesures"]
        print(f"\n--- {approche} ---")
        if tr:
            vu = r["verification"]
            tu = "n/a" if vu["preferences_souples"]["taux"] is None else f"{vu['preferences_souples']['taux']:.0%}"
            print(f"Vs préf. traduites  : valide {'oui' if vu['valide'] else 'NON'}, souples {tu}, Z {vu['score_Z']}")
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
    ap.add_argument("--preferences", choices=["reference", "texte"], default="reference",
                    help="reference : JSON de référence ; texte : traduction du texte des enseignants")
    ap.add_argument("--fournisseur", choices=["regles", "ollama"], default="regles",
                    help="traducteur si --preferences texte (regles = baseline NON-LLM)")
    ap.add_argument("--modele", default=None, help="modèle Ollama (défaut qwen2.5:3b)")
    ap.add_argument("--jeu-phrases", choices=["generateur", "gold"], default="generateur",
                    help="phrases des enseignants : générateur, ou jeu annoté data/gold")
    a = ap.parse_args(argv)
    approches = ["cpsat", "contract_net"] if a.approche == "les_deux" else [a.approche]
    fournisseur = fabriquer_fournisseur(a.fournisseur, a.modele) if a.preferences == "texte" else None
    executer(a.taille, a.graine, approches, a.limite_temps, a.max_tours, a.workers,
             limite_deterministe=a.limite_deterministe, preferences=a.preferences,
             fournisseur=fournisseur, jeu_phrases=a.jeu_phrases)


if __name__ == "__main__":
    main()
