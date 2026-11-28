"""Vérificateur INDÉPENDANT des plannings (F6, A1).

Règle d'indépendance : ce module travaille directement sur les dictionnaires
JSON (instance, préférences, planning). Il n'importe NI le solveur, NI le SMA,
NI les fonctions d'interprétation de modele.py. Il réécrit ses propres
contrôles. Seules les CONSTANTES de poids (paramètres d'évaluation) sont
importées, pour que le score Z soit calculé avec les mêmes poids partout.

Un planning est déclaré VALIDE seulement si (H-12) :
  - toutes les soutenances sont placées exactement une fois ;
  - aucune contrainte dure n'est violée (CD1 à CD7).
"""

from __future__ import annotations

from collections import defaultdict

from planif.modele import LAMBDA_REGROUPEMENT, POIDS_FORCE


def _cibles(cible: dict, creneaux: list[dict]) -> set[str]:
    """Réécriture indépendante de la règle d'expansion (modele_donnees.md §6)."""
    res = set(cible.get("creneaux", []))
    jours, periodes = cible.get("jours", []), cible.get("periodes", [])
    if jours or periodes:
        for c in creneaux:
            if (not jours or c["jour"] in jours) and (not periodes or c["periode"] in periodes):
                res.add(c["id"])
    return res


def verifier(instance: dict, preferences: dict, planning: dict) -> dict:
    creneaux = instance["creneaux"]
    ids_creneaux = {c["id"] for c in creneaux}
    jour_de = {c["id"]: c["jour"] for c in creneaux}
    ids_salles = {r["id"] for r in instance["salles"]}
    ens = {e["id"]: e for e in instance["enseignants"]}
    sout = {s["id"]: s for s in instance["soutenances"]}
    k = instance["parametres"]["taille_jury"]
    prefs = [p for p in preferences["preferences"] if p["traduisible"]]
    violations: list[dict] = []

    def viol(code, message, **details):
        violations.append({"code": code, "message": message, **details})

    # ---------- Références et CD1 (placée exactement une fois) ----------
    occurrences = defaultdict(list)
    for af in planning.get("affectations", []):
        s, t, r = af.get("soutenance"), af.get("creneau"), af.get("salle")
        if s not in sout or t not in ids_creneaux or r not in ids_salles:
            viol("REF", f"Affectation avec identifiant inconnu : {af}")
            continue
        occurrences[s].append(af)
    for s, afs in occurrences.items():
        if len(afs) > 1:
            viol("CD1", f"{s} placée {len(afs)} fois", soutenance=s)
    non_placees = sorted(set(sout) - set(occurrences))
    complet = not non_placees
    if planning.get("statut") == "complet" and not complet:
        viol("DECLARATION", f"Planning déclaré complet mais {len(non_placees)} soutenance(s) non placée(s)")

    # Une seule affectation retenue par soutenance pour la suite des contrôles.
    placement = {s: afs[0] for s, afs in occurrences.items()}

    # ---------- CD4 / CD5 : jury complet, encadrant présent ----------
    jury_de = {}
    for s, af in placement.items():
        jury_ref = sout[s]["jury"]
        jury = af.get("jury", jury_ref)
        jury_de[s] = jury
        if sorted(jury) != sorted(jury_ref):
            viol("CD4", f"{s} : jury du planning {jury} différent du jury prévu {jury_ref}", soutenance=s)
        if len(set(jury)) != k or len(jury) != k or any(m not in ens for m in jury):
            viol("CD4", f"{s} : jury incomplet ou invalide {jury} (taille attendue {k})", soutenance=s)
        if sout[s]["encadrant"] not in jury:
            viol("CD5", f"{s} : encadrant {sout[s]['encadrant']} absent du jury", soutenance=s)

    # ---------- CD2 : conflits de salle ----------
    par_salle = defaultdict(list)
    for s, af in placement.items():
        par_salle[af["creneau"], af["salle"]].append(s)
    for (t, r), liste in par_salle.items():
        if len(liste) > 1:
            viol("CD2", f"Salle {r} au créneau {t} : {sorted(liste)}", creneau=t, salle=r)

    # ---------- CD3 : conflits d'enseignant ----------
    agenda = defaultdict(list)          # (enseignant, créneau) -> soutenances
    for s, af in placement.items():
        for m in jury_de[s]:
            agenda[m, af["creneau"]].append(s)
    for (m, t), liste in agenda.items():
        if len(liste) > 1:
            viol("CD3", f"{m} au créneau {t} dans {sorted(liste)}", enseignant=m, creneau=t)

    # ---------- CD6 : indisponibilités générées ----------
    for (m, t), liste in agenda.items():
        if m in ens and t in ens[m]["indisponibilites"]:
            viol("CD6", f"{m} indisponible au créneau {t} mais siège dans {sorted(liste)}",
                 enseignant=m, creneau=t)

    # ---------- CD7 et préférences souples ----------
    creneaux_de = defaultdict(list)     # enseignant -> créneaux où il siège
    for (m, t), liste in agenda.items():
        creneaux_de[m].extend([t] * len(liste))
    detail_souples, dures_ok, dures_total, z = [], 0, 0, 0
    for p in prefs:
        if p["type"] == "regrouper":
            continue
        cibles = _cibles(p["cible"], creneaux)
        siens = creneaux_de[p["enseignant"]]
        if p["type"] == "eviter":
            nb = sum(1 for t in siens if t in cibles)
        else:  # souhaiter
            nb = sum(1 for t in siens if t not in cibles)
        if p["dure"]:
            dures_total += 1
            if nb:
                viol("CD7", f"Préférence dure {p['id']} de {p['enseignant']} violée {nb} fois "
                            f"(« {p['texte_source']} »)", preference=p["id"])
            else:
                dures_ok += 1
        else:
            z += POIDS_FORCE[p["force"]] * nb
            detail_souples.append({"id": p["id"], "enseignant": p["enseignant"], "type": p["type"],
                                   "violations": nb, "satisfaite": nb == 0})

    # ---------- PS3 : regroupement mesuré sur les jours RÉELS ----------
    regroupement = []
    for e_id, e in ens.items():
        charge = sum(1 for s in sout.values() if e_id in s["jury"])
        if charge == 0:
            continue
        jours_reels = len({jour_de[t] for t in creneaux_de[e_id]})
        borne = _borne_jours(e, charge, prefs, creneaux)
        lam = LAMBDA_REGROUPEMENT + sum(POIDS_FORCE[p["force"]] for p in prefs
                                        if p["enseignant"] == e_id and p["type"] == "regrouper")
        if borne is not None:
            z += lam * (jours_reels - borne)
        regroupement.append({"enseignant": e_id, "charge": charge, "jours_reels": jours_reels,
                             "borne_inferieure": borne,
                             "ecart_a_la_borne": None if borne is None else jours_reels - borne})

    nb_satisfaites = sum(1 for d in detail_souples if d["satisfaite"])
    par_code = defaultdict(int)
    for v in violations:
        par_code[v["code"]] += 1

    return {
        "valide": complet and not violations,
        "complet": complet,
        "nb_soutenances": len(sout),
        "nb_placees": len(placement),
        "non_placees": non_placees,
        "nb_violations_dures": len(violations),
        "violations_par_code": dict(par_code),
        "violations_dures": violations,
        "preferences_souples": {
            "total": len(detail_souples), "satisfaites": nb_satisfaites,
            "taux": round(nb_satisfaites / len(detail_souples), 4) if detail_souples else None,
            "detail": detail_souples},
        "preferences_dures": {"total": dures_total, "respectees": dures_ok},
        "regroupement": {
            "enseignants_a_la_borne": sum(1 for g in regroupement if g["ecart_a_la_borne"] == 0),
            "nb_enseignants": len(regroupement),
            "ecart_total": sum(g["ecart_a_la_borne"] or 0 for g in regroupement),
            "detail": regroupement},
        # Score Z = Σ ω·violations souples + Σ λ_e·(jours réels - borne). Z = 0 : idéal théorique.
        # Calculé seulement sur la partie placée : n'a de sens que si le planning est valide.
        "score_Z": z,
        "phrases_non_traduisibles": sum(1 for p in preferences["preferences"] if not p["traduisible"]),
    }


def _borne_jours(e: dict, charge: int, prefs: list[dict], creneaux: list[dict]) -> int | None:
    """Borne INFÉRIEURE du nombre de jours de présence (pas le minimum réalisable).

    On compte, pour chaque jour, les créneaux autorisés pour l'enseignant
    (hors indisponibilités et préférences dures), puis on prend les jours les
    plus « larges » jusqu'à couvrir sa charge. Les autres enseignants et les
    salles sont ignorés : le minimum réel peut donc être supérieur.
    """
    interdits = set(e["indisponibilites"])
    tous = {c["id"] for c in creneaux}
    for p in prefs:
        if p["enseignant"] == e["id"] and p["dure"]:
            cibles = _cibles(p["cible"], creneaux)
            interdits |= cibles if p["type"] == "eviter" else tous - cibles
    par_jour = defaultdict(int)
    for c in creneaux:
        if c["id"] not in interdits:
            par_jour[c["jour"]] += 1
    cumul = 0
    for i, capacite in enumerate(sorted(par_jour.values(), reverse=True), start=1):
        cumul += capacite
        if cumul >= charge:
            return i
    return None  # charge impossible à couvrir : instance irréalisable pour cet enseignant
