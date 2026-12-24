"""Solveur centralisé OR-Tools CP-SAT (F3).

Modèle : docs/cadrage/formalisation_contraintes.md.
  x[s,t,r] = 1 si la soutenance s a lieu au créneau t dans la salle r.
  a[s,t]   = 1 si s a lieu au créneau t (toutes salles confondues).
  g[e,d]   = 1 si l'enseignant e est présent le jour d.

Contraintes dures : CD1 (placée une fois), CD2 (salle), CD3 (enseignant),
CD4/CD5 (jury complet, encadrant : garantis par les données validées),
CD6 (indisponibilités), CD7 (préférences DURES issues du texte).

Objectif : min  Σ ω_p · v(p)  +  Σ_e λ_e · (jours de présence de e)

Remarque : l'objectif interne compte les jours réels. Le score Z comparé entre
approches est recalculé par le VÉRIFICATEUR, pas par ce module.
"""

from __future__ import annotations

import time

from ortools.sat.python import cp_model

from planif.modele import (POIDS_FORCE, Instance, Preference, creneaux_cibles,
                           creneaux_interdits, poids_regroupement)

STATUTS = {
    cp_model.OPTIMAL: "OPTIMAL",        # meilleure solution prouvée
    cp_model.FEASIBLE: "FEASIBLE",      # solution valide, optimalité NON prouvée
    cp_model.INFEASIBLE: "INFEASIBLE",  # aucune solution n'existe (preuve)
    cp_model.UNKNOWN: "UNKNOWN",        # limite de temps atteinte sans solution
    cp_model.MODEL_INVALID: "MODEL_INVALID",
}


LIMITE_DETERMINISTE = 30.0   # unités de « temps déterministe » CP-SAT (≈ 25 s sur la machine de dev)
LIMITE_TEMPS_REEL_S = 120.0  # garde-fou en secondes réelles, normalement jamais atteint
POIDS_STABILITE = 20         # μ : coût d'un déplacement en replanification (HYPOTHÈSE, formalisation §6)


def resoudre(inst: Instance, prefs: list[Preference],
             limite_deterministe: float = LIMITE_DETERMINISTE,
             limite_temps_s: float = LIMITE_TEMPS_REEL_S,
             graine: int = 0, nb_workers: int = 1, agreger_salles: bool = True,
             planning_reference: dict | None = None,
             poids_stabilite: int = POIDS_STABILITE, poids_equilibrage: int = 0) -> dict:
    """Replanification (F8) : si `planning_reference` est fourni, on résout le
    problème COMPLET à nouveau (toutes les soutenances peuvent bouger), mais
    chaque soutenance qui change de créneau coûte `poids_stabilite`. L'ancien
    planning sert aussi d'indication de départ (AddHint), et chaque soutenance
    garde sa salle d'origine quand elle est libre. Ce n'est PAS une réparation locale.

    Reproductibilité (N1) :
    - `limite_deterministe` arrête la recherche après un « travail » fixé, mesuré
      par CP-SAT indépendamment de la vitesse de la machine. Avec 1 worker et une
      graine fixée, deux exécutions donnent donc le même résultat.
    - `limite_temps_s` est un simple garde-fou en temps réel. S'il se déclenche
      AVANT la limite déterministe, le résultat dépend de la machine : la mesure
      `reproductible` passe alors à False.

    agreger_salles=True (par défaut) : les salles étant identiques (H-10), on ne
    décide que du créneau a[s,t] avec « au plus |R| soutenances par créneau », puis
    on numérote les salles après coup. Cela supprime les solutions symétriques
    (échanger deux salles) et accélère fortement la grande taille.
    agreger_salles=False : modèle littéral x[s,t,r] de la formalisation.
    """
    debut = time.perf_counter()
    m = cp_model.CpModel()
    S = [s.id for s in inst.soutenances]
    T = inst.ids_creneaux()
    R = [r.id for r in inst.salles]
    jour_de = {c.id: c.jour for c in inst.creneaux}
    D = [j["id"] for j in inst.jours]

    # --- Variables de décision ---
    a = {(s, t): m.NewBoolVar(f"a_{s}_{t}") for s in S for t in T}
    x = {}
    if not agreger_salles:
        x = {(s, t, r): m.NewBoolVar(f"x_{s}_{t}_{r}") for s in S for t in T for r in R}
        for s in S:
            for t in T:
                m.Add(a[s, t] == sum(x[s, t, r] for r in R))   # lien a <-> x

    # CD1 : chaque soutenance est placée exactement une fois.
    for s in S:
        m.AddExactlyOne(a[s, t] for t in T)

    # CD2 : une salle accueille au plus une soutenance par créneau.
    for t in T:
        if agreger_salles:
            m.Add(sum(a[s, t] for s in S) <= len(R))           # capacité du créneau
        else:
            for r in R:
                m.AddAtMostOne(x[s, t, r] for s in S)

    # CD3 : un enseignant siège à au plus une soutenance par créneau.
    for e in inst.enseignants:
        siennes = [s.id for s in inst.soutenances_de(e.id)]
        if len(siennes) > 1:
            for t in T:
                m.AddAtMostOne(a[s, t] for s in siennes)

    # CD6 + CD7 : aucun membre du jury sur un créneau interdit
    # (indisponibilité générée OU préférence dure issue du texte).
    interdits = {e.id: creneaux_interdits(e.id, inst, prefs) for e in inst.enseignants}
    for s in inst.soutenances:
        for membre in s.jury:
            for t in interdits[membre]:
                m.Add(a[s.id, t] == 0)

    # --- Préférences souples ---
    termes = []
    for p in prefs:
        if not p.traduisible or p.dure or p.type == "regrouper":
            continue
        cibles = creneaux_cibles(p.cible, inst.creneaux)
        siennes = [s.id for s in inst.soutenances_de(p.enseignant)]
        if p.type == "eviter":      # PS1 : violation = participation DANS T_p
            v = sum(a[s, t] for s in siennes for t in T if t in cibles)
        else:                       # PS2 : violation = participation HORS de T_p
            v = sum(a[s, t] for s in siennes for t in T if t not in cibles)
        termes.append(POIDS_FORCE[p.force] * v)

    # PS3 : regroupement = nombre RÉEL de jours de présence (pas une borne théorique).
    for e in inst.enseignants:
        siennes = [s.id for s in inst.soutenances_de(e.id)]
        if not siennes:
            continue
        lam = poids_regroupement(e.id, prefs)
        g = {}
        for d in D:
            g[d] = m.NewBoolVar(f"g_{e.id}_{d}")
            for s in siennes:
                for t in T:
                    if jour_de[t] == d:
                        m.AddImplication(a[s, t], g[d])   # présent si au moins une soutenance
            termes.append(lam * g[d])
        # Contrainte redondante (n'enlève aucune solution) : on ne peut pas faire
        # plus de |C| soutenances par jour, donc jours >= ceil(charge / |C|).
        # C'est une BORNE qui aide le solveur, pas le minimum réalisable.
        par_jour = inst.parametres["creneaux_par_jour"]
        m.Add(sum(g.values()) >= -(-len(siennes) // par_jour))

    # --- Équilibrage entre les jours (application v2 seulement ; 0 = désactivé, expériences inchangées) ---
    # Cible : N/|D| soutenances par jour, à un près. Écart d'un jour = soutenances au-dessus de ⌈N/|D|⌉ ou
    # en dessous de ⌊N/|D|⌋. Objectif SECONDAIRE : β · Σ_d écart_d (les contraintes dures restent prioritaires).
    if poids_equilibrage > 0 and D:
        bas, haut = len(S) // len(D), -(-len(S) // len(D))
        for d in D:
            n_d = sum(a[s, t] for s in S for t in T if jour_de[t] == d)
            e_d = m.NewIntVar(0, len(S), f"ecart_{d}")
            m.Add(e_d >= n_d - haut)
            m.Add(e_d >= bas - n_d)
            termes.append(poids_equilibrage * e_d)

    # --- Stabilité (replanification seulement) ---
    ref_creneau, ref_salle = {}, {}
    if planning_reference is not None:
        for af in planning_reference["affectations"]:
            if af["soutenance"] in S and af["creneau"] in T:
                ref_creneau[af["soutenance"]] = af["creneau"]
                ref_salle[af["soutenance"]] = af["salle"]
        for s, t0 in ref_creneau.items():
            termes.append(poids_stabilite * (1 - a[s, t0]))   # 1 si s quitte son créneau d'origine
            for t in T:
                m.AddHint(a[s, t], 1 if t == t0 else 0)

    m.Minimize(sum(termes))

    # --- Résolution reproductible (R-9) ---
    solveur = cp_model.CpSolver()
    solveur.parameters.max_deterministic_time = limite_deterministe
    solveur.parameters.max_time_in_seconds = limite_temps_s
    solveur.parameters.num_workers = nb_workers
    solveur.parameters.random_seed = graine
    code = solveur.Solve(m)
    statut = STATUTS.get(code, str(code))
    duree = time.perf_counter() - debut
    temps_det, temps_reel = solveur.deterministic_time, solveur.wall_time
    arret = raison_arret(statut, temps_det, temps_reel, limite_deterministe, limite_temps_s)

    affectations = []
    if code in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        jury_de = {s.id: s.jury for s in inst.soutenances}
        for t in T:
            presentes = [s for s in S if solveur.Value(a[s, t])]
            if agreger_salles:
                # Numérotation après coup (salles identiques). En replanification,
                # une soutenance garde sa salle d'origine si elle est libre.
                salle_de = {}
                for s in presentes:
                    r0 = ref_salle.get(s)
                    if r0 in R and r0 not in salle_de.values():
                        salle_de[s] = r0
                libres = [r for r in R if r not in salle_de.values()]
                for s in presentes:
                    if s not in salle_de:
                        salle_de[s] = libres.pop(0)
            else:
                salle_de = {s: next(r for r in R if solveur.Value(x[s, t, r])) for s in presentes}
            for s in presentes:
                affectations.append({"soutenance": s, "creneau": t, "salle": salle_de[s], "jury": jury_de[s]})
        affectations.sort(key=lambda af: af["soutenance"])
    places = {af["soutenance"] for af in affectations}

    return {
        "instance": inst.meta.get("nom"),
        "approche": "cpsat",
        "statut": "complet" if len(places) == len(S) else "incomplet",
        "affectations": affectations,
        "non_planifiees": [{"soutenance": s, "cause": f"aucune solution CP-SAT (statut {statut})"}
                           for s in S if s not in places],
        "mesures": {
            "temps_s": round(duree, 4),
            "messages": None,            # non applicable : approche centralisée
            "tours": None,
            "statut_solveur": statut,
            "optimalite_prouvee": statut == "OPTIMAL",   # FEASIBLE n'est JAMAIS présenté comme optimal
            "arret": arret,
            "reproductible": nb_workers == 1 and arret in ("preuve", "limite_deterministe"),
            "temps_deterministe": round(temps_det, 4),
            "temps_reel_solveur_s": round(temps_reel, 4),
            "parametres_solveur": {
                "random_seed": graine,
                "num_workers": nb_workers,
                "max_deterministic_time": limite_deterministe,
                "max_time_in_seconds": limite_temps_s,
            },
            "stabilite": ({"poids_stabilite": poids_stabilite, "nb_references": len(ref_creneau),
                           "mode": "replanification_complete_avec_penalite_de_stabilite"}
                          if planning_reference is not None else None),
            # En replanification, l'objectif interne INCLUT le terme de stabilité.
            "objectif_interne": solveur.ObjectiveValue() if affectations else None,
            "borne_objectif": solveur.BestObjectiveBound() if affectations else None,
            "agreger_salles": agreger_salles,
            **({"poids_equilibrage": poids_equilibrage} if poids_equilibrage else {}),
            "nb_variables": len(m.Proto().variables),
            "nb_contraintes": len(m.Proto().constraints),
        },
    }


def raison_arret(statut: str, temps_det: float, temps_reel: float,
                 limite_det: float, limite_reel: float) -> str:
    """Pourquoi la recherche s'est arrêtée.

    - "preuve"              : OPTIMAL ou INFEASIBLE, la recherche est terminée ;
    - "limite_deterministe" : arrêt reproductible (même travail effectué) ;
    - "limite_temps_reel"   : arrêt par le garde-fou, NON reproductible ;
    - "autre"               : cas inattendu (modèle invalide, interruption).
    """
    if statut in ("OPTIMAL", "INFEASIBLE"):
        return "preuve"
    if temps_det >= 0.99 * limite_det:
        return "limite_deterministe"
    if temps_reel >= 0.99 * limite_reel:
        return "limite_temps_reel"
    return "autre"
