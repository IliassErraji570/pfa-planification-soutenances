"""Modifications MANUELLES d'un planning (application administrative v2).

Principes (jamais de modification silencieuse) :
- une modification part d'un planning existant (le parent) et produit une NOUVELLE version (planning enfant,
  ``parent`` renseigné) ; le parent et les anciennes versions ne sont jamais réécrits ;
- elle est contrôlée AVANT enregistrement par le vérificateur indépendant, sur tout le planning et sur les
  données de la version (indisponibilités, absences imprévues, jurys, préférences strictes) ; une modification
  invalide est refusée avec une explication en langage simple ;
- l'enregistrement exige un motif ; l'ancienne et la nouvelle valeur sont conservées ; un événement est tracé ;
- l'annulation crée encore une nouvelle version qui rétablit l'état d'avant (rien n'est effacé).

Changements possibles (règles métier validées) :
- ``deplacer``        : nouvelle date et heure (créneau) et/ou nouvelle salle ;
- ``remplacer_jury``  : remplacer un membre du jury (jamais l'encadrant ; le jury garde 3 membres) ;
- ``echanger``        : échanger date, heure et salle avec une autre soutenance (chaque étudiant garde son
  sujet, son encadrant et son jury).
Les moteurs CP-SAT et Contract Net ne sont pas sollicités : aucune optimisation n'est relancée.
"""

from __future__ import annotations

import copy
from dataclasses import asdict

from planif import demo
from planif import operations as ops
from planif.dates import details_soutenances
from planif.evaluation import info_git, versions
from planif.modele import Instance, ecrire_json
from planif.verificateur import verifier

TYPES = ("deplacer", "remplacer_jury", "echanger")


class ModificationRefusee(ValueError):
    """Modification impossible : la liste ``raisons`` explique pourquoi, en langage simple."""

    def __init__(self, raisons: list[str]):
        super().__init__(" ".join(raisons))
        self.raisons = raisons


# ---------------------------------------------------------------------------
# Lecture du contexte d'un planning
# ---------------------------------------------------------------------------
def contexte(plan_id: str) -> dict:
    plan = ops.charger_planning(plan_id)
    execution = ops.charger_execution(plan["execution"])
    inst = ops.charger_instance(plan["instance_sha"])
    return {"plan": plan, "execution": execution, "inst": inst, "preferences": execution["preferences"],
            "dates": (plan.get("calendrier") or {}).get("dates")}


def _noms(inst: Instance) -> dict:
    return {e.id: e.nom for e in inst.enseignants}


def _horaire(inst: Instance, creneau: str, dates: dict | None) -> str:
    from datetime import date
    from planif.dates import date_fr, jour_semaine
    c = next(x for x in inst.creneaux if x.id == creneau)
    iso = (dates or {}).get(c.jour)
    jour = f"{jour_semaine(date.fromisoformat(iso))} {date_fr(date.fromisoformat(iso))}" if iso \
        else c.jour_libelle.capitalize()
    return f"{jour} {c.debut}–{c.fin}"


# ---------------------------------------------------------------------------
# Application des changements (sur des COPIES)
# ---------------------------------------------------------------------------
def _appliquer(inst: Instance, planning: dict, changements: list[dict]) -> tuple[Instance, dict, dict]:
    """Renvoie (instance, planning, jurys_modifiés) ; ValueError si un changement est incohérent."""
    if not changements:
        raise ModificationRefusee(["Aucun changement n'a été demandé."])
    inst2 = copy.deepcopy(inst)
    plan2 = copy.deepcopy(planning)
    par_s = {a["soutenance"]: a for a in plan2["affectations"]}
    creneaux = {c.id for c in inst.creneaux}
    salles = {r.id for r in inst.salles}
    jurys = {}
    for ch in changements:
        t = ch.get("type")
        sid = ch.get("soutenance")
        if t not in TYPES:
            raise ModificationRefusee([f"Type de modification inconnu : {t}."])
        if sid not in par_s:
            raise ModificationRefusee(["Cette soutenance n'est pas placée dans ce planning."])
        if t == "deplacer":
            cible_c, cible_s = ch.get("creneau", par_s[sid]["creneau"]), ch.get("salle", par_s[sid]["salle"])
            if cible_c not in creneaux:
                raise ModificationRefusee(["L'horaire choisi ne fait pas partie de la session."])
            if cible_s not in salles:
                raise ModificationRefusee(["La salle choisie n'existe pas."])
            par_s[sid]["creneau"], par_s[sid]["salle"] = cible_c, cible_s
        elif t == "echanger":
            autre = ch.get("avec")
            if autre not in par_s or autre == sid:
                raise ModificationRefusee(["Choisissez une autre soutenance placée pour l'échange."])
            a, b = par_s[sid], par_s[autre]
            (a["creneau"], a["salle"]), (b["creneau"], b["salle"]) = (b["creneau"], b["salle"]), \
                (a["creneau"], a["salle"])
        else:
            s = next(x for x in inst2.soutenances if x.id == sid)
            ancien, nouveau = ch.get("ancien"), ch.get("nouveau")
            if ancien == s.encadrant:
                raise ModificationRefusee(["L'encadrant fait partie du dossier de l'étudiant : il reste dans "
                                           "le jury et ne peut pas être remplacé."])
            if ancien not in s.jury:
                raise ModificationRefusee(["Ce membre ne fait pas partie du jury de cette soutenance."])
            if nouveau in s.jury:
                raise ModificationRefusee(["Ce membre fait déjà partie du jury de cette soutenance."])
            if nouveau not in {e.id for e in inst2.enseignants}:
                raise ModificationRefusee(["Enseignant inconnu."])
            s.jury = [nouveau if m == ancien else m for m in s.jury]
            jurys[sid] = list(s.jury)
            if "jury" in par_s[sid]:                              # le planning recopie le jury de chaque soutenance
                par_s[sid]["jury"] = [nouveau if m == ancien else m for m in par_s[sid]["jury"]]
    plan2["affectations"] = sorted(par_s.values(), key=lambda a: a["soutenance"])
    if plan2["affectations"] == sorted(planning["affectations"], key=lambda a: a["soutenance"]) and not jurys:
        raise ModificationRefusee(["La modification ne change rien au planning."])
    return inst2, plan2, jurys


def _explications(inst: Instance, prefs: list[dict], verif: dict, dates: dict | None) -> list[str]:
    """Violations du vérificateur traduites en phrases compréhensibles (sans code technique)."""
    noms = _noms(inst)
    salles = {r.id: r.nom for r in inst.salles}
    etudiant = {s.id: s.etudiant for s in inst.soutenances}
    texte_pref = {p["id"]: p for p in prefs}
    sortie = []
    for v in verif["violations_dures"]:
        code, quand = v["code"], (_horaire(inst, v["creneau"], dates) if v.get("creneau") else "")
        if code == "CD2":
            sortie.append(f"La salle {salles.get(v['salle'], v['salle'])} est déjà occupée le {quand}.")
        elif code == "CD3":
            sortie.append(f"{noms.get(v['enseignant'], v['enseignant'])} siégerait dans deux soutenances en même "
                          f"temps le {quand}.")
        elif code == "CD6":
            sortie.append(f"{noms.get(v['enseignant'], v['enseignant'])} est indisponible le {quand}.")
        elif code == "CD5":
            sortie.append(f"L'encadrant de {etudiant.get(v.get('soutenance'), '')} doit faire partie du jury.")
        elif code == "CD4":
            sortie.append(f"Le jury de {etudiant.get(v.get('soutenance'), '')} doit compter 3 membres différents.")
        elif code == "CD7":
            p = texte_pref.get(v.get("preference"), {})
            sortie.append(f"{noms.get(p.get('enseignant'), 'Un enseignant')} a une contrainte obligatoire non "
                          f"respectée : « {p.get('texte_source', '')} ».")
        elif code == "CD1":
            sortie.append(f"{etudiant.get(v.get('soutenance'), '')} serait placé(e) plusieurs fois.")
        else:
            sortie.append("Le planning obtenu n'est pas cohérent (soutenance non placée ou donnée inconnue).")
    return list(dict.fromkeys(sortie))                        # sans doublon, ordre conservé


def verifier_modification(plan_id: str, changements: list[dict]) -> dict:
    """Contrôle COMPLET sans rien écrire : {"valide", "raisons", "avant", "apres", ...}."""
    ctx = contexte(plan_id)
    if not ctx["plan"]["verification"]["valide"]:
        raise ModificationRefusee(["Cette version n'est pas valide : elle ne peut pas être modifiée. "
                                   "Partez d'une version valide."])
    try:
        inst2, plan2, jurys = _appliquer(ctx["inst"], ctx["plan"]["planning"], changements)
    except ModificationRefusee as err:
        return {"valide": False, "raisons": err.raisons, "avant": [], "apres": []}
    verif = verifier(asdict(inst2), {"preferences": ctx["preferences"]}, plan2)
    touchees = sorted({ch["soutenance"] for ch in changements} | {ch["avec"] for ch in changements
                                                                   if ch.get("type") == "echanger"})
    av = {d["soutenance"]: d for d in details_soutenances(ctx["inst"], ctx["plan"]["planning"], ctx["dates"])}
    ap = {d["soutenance"]: d for d in details_soutenances(inst2, plan2, ctx["dates"])}
    return {"valide": verif["valide"], "raisons": _explications(inst2, ctx["preferences"], verif, ctx["dates"]),
            "verification": verif, "instance": inst2, "planning": plan2, "jurys": jurys, "touchees": touchees,
            "avant": [av[s] for s in touchees], "apres": [ap[s] for s in touchees], "contexte": ctx}


# ---------------------------------------------------------------------------
# Enregistrement et annulation (nouvelles versions, jamais d'écrasement)
# ---------------------------------------------------------------------------
def _enregistrer_version(ctx: dict, inst2: Instance, plan2: dict, verif: dict, jurys: dict, nature: str,
                         changements: list[dict], motif: str, avant: list, apres: list,
                         annule: str | None = None) -> dict:
    parent = ctx["plan"]
    sha = ops.stocker_instance(inst2)
    mod_id = ops.nouvel_identifiant("MOD")
    plan_id = ops.nouvel_identifiant("PLAN")
    ind = demo.indicateurs({"planning": plan2, "verification": verif})
    calendrier = parent.get("calendrier")
    ecrire_json(ops._sous("plannings") / f"{plan_id}.json", {
        "id": plan_id, "type": "planning", "execution": mod_id, "methode": parent["methode"],
        "parent": parent["id"], "perturbation": None, "date": ops._maintenant(), "taille": parent["taille"],
        "graine": parent["graine"], "instance_sha": sha, "planning": plan2, "verification": verif,
        "indicateurs": ind, "calendrier": calendrier, "jurys_modifies": jurys,
        "modification": {"nature": nature, "changements": changements, "motif": motif, "avant": avant,
                         "apres": apres, "annule": annule},
        "soutenances": details_soutenances(inst2, plan2, calendrier and calendrier["dates"])}, ecraser=False)
    execution = {
        "id": mod_id, "type": "modification", "nature": nature, "date": ops._maintenant(), **info_git(),
        "versions": versions(), "taille": parent["taille"], "graine": parent["graine"],
        "modele_temporel": inst2.parametres.get("modele_temporel"), "calendrier": calendrier,
        "instance_sha": sha, "instance_source_sha": parent["instance_sha"], "planning_parent": parent["id"],
        "methode_parent": parent["methode"], "execution_parent": parent["execution"],
        "changements": changements, "motif": motif, "avant": avant, "apres": apres, "annule": annule,
        "preferences": ctx["preferences"], "plannings": {parent["methode"]: plan_id},
        "verdicts": {parent["methode"]: ops._verdict(ind)}}
    ecrire_json(ops._sous("executions") / f"{mod_id}.json", execution, ecraser=False)
    ops.enregistrer_evenement("modification_manuelle" if nature == "modification" else "modification_annulee",
                              parent["taille"], parent["graine"],
                              {"modification": mod_id, "planning_parent": parent["id"], "planning": plan_id,
                               "motif": motif, "avant": avant, "apres": apres, "annule": annule})
    if ops.planning_reference() == parent["id"]:              # la version utilisée suit la modification
        ops.definir_reference(plan_id)
    return execution


def enregistrer_modification(plan_id: str, changements: list[dict], motif: str) -> dict:
    """Vérifie puis enregistre une NOUVELLE version. Refus (ModificationRefusee) si invalide ou sans motif."""
    if not (motif or "").strip():
        raise ModificationRefusee(["Indiquez le motif de la modification (il est conservé dans l'historique)."])
    res = verifier_modification(plan_id, changements)
    if not res["valide"]:
        raise ModificationRefusee(res["raisons"] or ["Modification impossible."])
    return _enregistrer_version(res["contexte"], res["instance"], res["planning"], res["verification"],
                                res["jurys"], "modification", changements, motif.strip(), res["avant"],
                                res["apres"])


def lister_modifications() -> list[dict]:
    """Modifications et annulations, plus récentes d'abord."""
    return ops.lister_executions("modification")


def est_annulee(mod_id: str) -> bool:
    return any(m.get("annule") == mod_id for m in lister_modifications())


def annuler_modification(mod_id: str, motif: str) -> dict:
    """Nouvelle version qui rétablit la version d'avant la modification (dates, heures, salles, jurys).
    Possible seulement tant qu'aucune autre version n'a été créée à partir de la version modifiée."""
    if not (motif or "").strip():
        raise ModificationRefusee(["Indiquez le motif de l'annulation."])
    mod = ops.charger_execution(mod_id)
    if mod.get("type") != "modification" or mod.get("nature") != "modification":
        raise ModificationRefusee(["Seule une modification manuelle peut être annulée."])
    if est_annulee(mod_id):
        raise ModificationRefusee(["Cette modification a déjà été annulée."])
    modifie = mod["plannings"][mod["methode_parent"]]
    if ops.enfants(modifie):
        raise ModificationRefusee(["D'autres versions ont été créées depuis cette modification : annulez-les "
                                   "d'abord, ou modifiez la dernière version."])
    ctx = contexte(modifie)
    origine = ops.charger_planning(mod["planning_parent"])
    inst_o = ops.charger_instance(origine["instance_sha"])
    jurys = {s.id: list(s.jury) for s in inst_o.soutenances if s.id in ctx["plan"].get("jurys_modifies", {})}
    verif = verifier(asdict(inst_o), {"preferences": ctx["preferences"]}, origine["planning"])
    if not verif["valide"]:
        raise ModificationRefusee(_explications(inst_o, ctx["preferences"], verif, ctx["dates"]))
    return _enregistrer_version(ctx, inst_o, copy.deepcopy(origine["planning"]), verif, jurys, "annulation",
                                [], motif.strip(), mod["apres"], mod["avant"], annule=mod_id)


def description(d: dict | None) -> str:
    """« Lundi 11/01/2027 09:00–09:30 · Salle 2 · jury : A, B, C »."""
    if not d:
        return "non placée"
    jour = d["intitule"].replace("Soutenance — ", "")
    return f"{jour} {d['debut']}–{d['fin']} · {d['salle']} · jury : " + ", ".join(m["nom"] for m in d["jury"])


def resume_changements(avant: list[dict], apres: list[dict]) -> str:
    ap = {d["soutenance"]: d for d in apres}
    morceaux = []
    for d in avant:
        n = ap.get(d["soutenance"])
        morceaux.append(f"{', '.join(d['etudiants'])} ({description(d)} → {description(n)})")
    return " ; ".join(morceaux) or "—"


def changements_entre(parent_id: str, enfant_id: str) -> list[dict]:
    """Soutenances dont la date, l'heure, la salle ou le jury diffèrent entre deux versions (avant / après)."""
    av = {d["soutenance"]: d for d in ops.charger_planning(parent_id).get("soutenances") or []}
    ap = {d["soutenance"]: d for d in ops.charger_planning(enfant_id).get("soutenances") or []}
    cle = lambda d: (d.get("date"), d.get("jour"), d["debut"], d["salle"], [m["id"] for m in d["jury"]])  # noqa
    return [{"soutenance": s, "avant": av.get(s), "apres": ap.get(s)} for s in sorted(set(av) | set(ap))
            if (av.get(s) and cle(av[s])) != (ap.get(s) and cle(ap[s]))]
