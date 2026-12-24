"""Assistant de résolution des conflits de planification (application de gestion, modèle 30 min).

Principes (non négociables) :
- l'analyse part des contraintes STRICTES réellement utilisées (indisponibilités, préférences strictes) ;
- une proposition n'est qu'une PISTE : rien ne garantit qu'elle fonctionne avant de l'avoir testée ;
- un test travaille sur une COPIE temporaire des données, en mémoire : aucune écriture sur disque ;
  CP-SAT et Contract Net reçoivent exactement les mêmes données modifiées, puis le vérificateur
  indépendant contrôle chaque planning ;
- rien n'est relâché automatiquement : l'enregistrement d'une variante exige une confirmation humaine,
  est tracé (variantes/VAR-….json) et déclenche une génération normale, liée à la variante.
"""

from __future__ import annotations

import copy
from dataclasses import asdict
from datetime import date

from planif import demo, operations as ops
from planif.dates import dates_session
from planif.modele import Instance, Preference, creneaux_interdits
from planif.verificateur import verifier

TYPES = {"assouplir_preference": "A", "liberer_indisponibilite": "B", "ajouter_jour": "C",
         "remplacer_membre_jury": "D"}
PERIODES_LIB = {"matin": "matin", "apres-midi": "après-midi"}


# ---------------------------------------------------------------------------
# État courant de la page « Planifier » (mêmes données que la génération)
# ---------------------------------------------------------------------------
def etat_courant(taille: str, graine: int, date_debut: date | None = None) -> dict:
    """Mêmes données que la génération : session DATÉE si date_debut, indisponibilités rattachées à leur date."""
    base, gen = ops.instance_effective(taille, graine, date_debut)
    prefs_o = ops.preferences_avec_origine(taille, graine, base, gen)
    dates = dates_session(base, date_debut) if date_debut else None
    indispos = ops.indisponibilites_session(taille, graine, base, dates)[0]
    return {"taille": taille, "graine": graine, "base": base, "prefs_origine": prefs_o, "indispos": indispos,
            "date_debut": date_debut}


def appliquer(etat: dict, modifications: list[dict]) -> tuple[Instance, list[Preference], list[dict]]:
    """COPIE des données avec les modifications d'une variante. Les objets d'origine ne sont pas touchés."""
    inst = copy.deepcopy(etat["base"])
    prefs_o = [(o, copy.deepcopy(p)) for o, p in etat["prefs_origine"]]
    indispos = copy.deepcopy(etat["indispos"])
    for m in modifications:
        t = m["type"]
        if t == "ajouter_jour":
            inst = ops.ajouter_jour(inst)
        elif t == "liberer_indisponibilite" and m["origine"] == "connue":
            e = next(x for x in inst.enseignants if x.id == m["enseignant"])
            e.indisponibilites = sorted(set(e.indisponibilites) - set(m["creneaux"]))
        elif t == "liberer_indisponibilite":
            a = next(x for x in indispos if x["id"] == m["indisponibilite"])
            a["creneaux"] = [c for c in a["creneaux"] if c not in set(m["creneaux"])]
        elif t == "remplacer_membre_jury":
            inst = ops.remplacer_membre_jury(inst, m["soutenance"], m["ancien"], m["nouveau"])
        elif t == "assouplir_preference":
            for o, p in prefs_o:
                if o == m["origine"]:
                    p.dure = False
        else:
            raise ValueError(f"Modification inconnue : {t}")
    indispos = [a for a in indispos if a["creneaux"]]
    return ops.instance_avec_absences(inst, indispos), [p for _, p in prefs_o], indispos


# ---------------------------------------------------------------------------
# Analyse : soutenances bloquées, causes, propositions
# ---------------------------------------------------------------------------
def _causes(inst: Instance, etat: dict, prefs_o, m: str, c: str) -> list[tuple]:
    """Toutes les raisons qui interdisent le créneau c à l'enseignant m (liste vide = autorisé)."""
    causes = []
    for a in etat["indispos"]:
        if a["enseignant"] == m and c in a["creneaux"]:
            causes.append(("initiale", a["id"]))
    base = next(x for x in etat["base"].enseignants if x.id == m)
    if c in base.indisponibilites:
        causes.append(("connue", None))
    for o, p in prefs_o:
        if p.enseignant == m and p.dure and c in creneaux_interdits(m, _sans_indispo(inst, m), [p]):
            causes.append(("preference", o))
    return causes


def _sans_indispo(inst: Instance, m: str) -> Instance:
    """Instance minimale où m n'a aucune indisponibilité : isole l'effet d'une préférence seule."""
    copie = copy.copy(inst)
    copie.enseignants = [copy.copy(e) for e in inst.enseignants]
    for e in copie.enseignants:
        if e.id == m:
            e.indisponibilites = []
    return copie


def analyser(taille: str, graine: int, execution: dict | None = None) -> dict:
    etat = etat_courant(taille, graine, ops.date_debut_de(execution) if execution else None)
    inst, prefs, _ = appliquer(etat, [])
    prefs_o = list(zip([o for o, _ in etat["prefs_origine"]], prefs))
    noms = {e.id: e.nom for e in inst.enseignants}
    tous = inst.ids_creneaux()
    cren = {c.id: c for c in inst.creneaux}
    interdits = {e.id: creneaux_interdits(e.id, inst, prefs) for e in inst.enseignants}
    bloquees = [s for s in inst.soutenances if not set.intersection(*(set(tous) - interdits[m] for m in s.jury))]

    propositions: dict[tuple, dict] = {}

    def ajouter(cle, base, soutenance, creneaux):
        p = propositions.setdefault(cle, {**base, "soutenances": [], "creneaux_debloques": []})
        if soutenance not in p["soutenances"]:
            p["soutenances"].append(soutenance)
        p["creneaux_debloques"] = sorted(set(p["creneaux_debloques"]) | set(creneaux))

    details = []
    for s in bloquees:
        membres = []
        for m in s.jury:
            membres.append({"enseignant": m, "nom": noms[m],
                            "creneaux_autorises": len(set(tous) - interdits[m])})
        details.append({"soutenance": s.id, "etudiant": s.etudiant, "jury": membres})
        # créneaux « presque communs » : un seul membre bloque, pour une seule raison
        groupes: dict[tuple, list[str]] = {}
        for c in tous:
            bloquants = [(m, _causes(inst, etat, prefs_o, m, c)) for m in s.jury if c in interdits[m]]
            if len(bloquants) == 1 and len(bloquants[0][1]) == 1:
                m, [(nature, ref)] = bloquants[0]
                groupes.setdefault((m, nature, ref, cren[c].jour, cren[c].periode), []).append(c)
        for (m, nature, ref, jour, periode), creneaux in groupes.items():
            moment = f"{inst.jours[int(jour[1:]) - 1]['libelle']} {PERIODES_LIB[periode]}"
            if nature == "preference":
                p = next(p for o, p in prefs_o if o == ref)
                cible = ops.plages_lisibles(inst, creneaux_interdits(m, _sans_indispo(inst, m), [p]))
                ajouter(("pref", ref), {
                    "type": "assouplir_preference", "categorie": "A", "enseignant": m,
                    "titre": f"Assouplir la préférence stricte de {noms[m]} ({', '.join(cible)})",
                    "concernes": [noms[m]], "modification": {"type": "assouplir_preference", "origine": ref,
                                                             "enseignant": m},
                    "condition": f"Uniquement si {noms[m]} confirme pouvoir siéger sur cette plage : la préférence "
                                 "deviendrait souple (respectée si possible), jamais supprimée."}, s.id, creneaux)
            else:
                # plage libérée = intersection de la contrainte avec la demi-journée (reste contigu)
                if nature == "initiale":
                    a = next(x for x in etat["indispos"] if x["id"] == ref)
                    zone = [c for c in a["creneaux"] if cren[c].jour == jour and cren[c].periode == periode]
                    titre = (f"Réduire l'indisponibilité déclarée de {noms[m]} ({a['debut']}–{a['fin']}, "
                             f"{inst.jours[int(jour[1:]) - 1]['libelle']}) : libérer le {moment}")
                    condition = (f"Uniquement si {noms[m]} confirme être disponible le {moment}. "
                                 "L'indisponibilité n'est jamais supprimée automatiquement.")
                else:
                    base_e = next(x for x in etat["base"].enseignants if x.id == m)
                    zone = [c for c in base_e.indisponibilites if cren[c].jour == jour and cren[c].periode == periode]
                    titre = f"Vérifier l'indisponibilité de {noms[m]} le {moment}"
                    condition = (f"Uniquement si {noms[m]} confirme que cette indisponibilité peut être levée. "
                                 "Elle reste en vigueur tant que ce n'est pas confirmé.")
                ajouter(("indispo", m, nature, ref, jour, periode), {
                    "type": "liberer_indisponibilite", "categorie": "B", "enseignant": m,
                    "titre": titre, "concernes": [noms[m]], "condition": condition,
                    "modification": {"type": "liberer_indisponibilite", "enseignant": m, "origine": nature,
                                     "indisponibilite": ref, "creneaux": zone, "moment": moment}}, s.id, creneaux)

    # C. ajouter un jour : disponibilités vérifiées sur le jour ajouté, selon les données connues
    if bloquees and len(inst.jours) < len(ops.LIBELLES_SEMAINE):
        inst_j, prefs_j, _ = appliquer(etat, [{"type": "ajouter_jour"}])
        nouveau = inst_j.jours[-1]
        ids_j = [c.id for c in inst_j.creneaux if c.jour == nouveau["id"]]
        interdits_j = {e.id: creneaux_interdits(e.id, inst_j, prefs_j) for e in inst_j.enseignants}
        communs = {s.id: [c for c in ids_j if all(c not in interdits_j[m] for m in s.jury)] for s in bloquees}
        utiles = [sid for sid, cs in communs.items() if cs]
        propositions[("jour",)] = {
            "type": "ajouter_jour", "categorie": "C", "enseignant": None,
            "titre": f"Ajouter une journée de soutenances : le {nouveau['libelle']}",
            "concernes": sorted({noms[m] for s in bloquees for m in s.jury}),
            "condition": f"Aucune indisponibilité n'est connue le {nouveau['libelle']} : les disponibilités des "
                         "membres du jury sont à confirmer auprès d'eux, ainsi que les salles.",
            "modification": {"type": "ajouter_jour", "libelle": nouveau["libelle"]},
            "soutenances": utiles, "creneaux_debloques": [c for sid in utiles for c in communs[sid]]}

    # D. composition du jury : jamais l'encadrant ; meilleur remplaçant selon les créneaux communs
    for s in bloquees:
        meilleur = None
        for ancien in [m for m in s.jury if m != s.encadrant]:
            restants = [m for m in s.jury if m != ancien]
            for e in inst.enseignants:
                if e.id in s.jury:
                    continue
                communs = set(tous) - interdits[e.id] - set().union(*(interdits[m] for m in restants))
                if communs:
                    score = (len(communs), -len(inst.soutenances_de(e.id)))
                    if meilleur is None or score > meilleur[0]:
                        meilleur = (score, ancien, e.id, sorted(communs))
        if meilleur:
            _, ancien, nouveau, communs = meilleur
            propositions[("jury", s.id)] = {
                "type": "remplacer_membre_jury", "categorie": "D", "enseignant": ancien,
                "titre": f"Jury de {s.etudiant} : remplacer {noms[ancien]} par {noms[nouveau]}",
                "concernes": [noms[ancien], noms[nouveau]],
                "condition": "Uniquement si le règlement le permet et après validation (encadrant, responsable "
                             "pédagogique). L'encadrant reste toujours dans le jury.",
                "modification": {"type": "remplacer_membre_jury", "soutenance": s.id, "ancien": ancien,
                                 "nouveau": nouveau},
                "soutenances": [s.id], "creneaux_debloques": communs}

    liste = sorted(propositions.values(), key=lambda p: (p["categorie"], -len(p["soutenances"]), p["titre"]))
    for k, p in enumerate(liste, start=1):
        p["id"] = f"PROP-{k}"
        p["pourquoi"] = _pourquoi(p, inst, {s.id: s.etudiant for s in inst.soutenances})
    return {"demandees": len(inst.soutenances), "bloquees": details, "propositions": liste,
            "explication": ops.expliquer_impossibilite(execution) if execution else None,
            "resultats_initiaux": _resultats_connus(execution) if execution else None}


def _pourquoi(p: dict, inst: Instance, etu: dict) -> str:
    qui = ", ".join(etu[s] for s in p["soutenances"])
    if p["type"] == "ajouter_jour":
        if not p["soutenances"]:
            return ("Même ce jour-là, les données connues ne donnent aucun créneau commun aux jurys bloqués : "
                    "la piste a peu de chances d'aboutir, mais elle peut être testée.")
        return (f"Selon les données connues, le jury de {qui} y aurait {len(p['creneaux_debloques'])} créneau(x) "
                "commun(s) de 30 minutes.")
    if p["type"] == "remplacer_membre_jury":
        return (f"Avec ce remplaçant, le jury de {qui} aurait {len(p['creneaux_debloques'])} créneau(x) commun(s) "
                f"({', '.join(ops.plages_lisibles(inst, set(p['creneaux_debloques'])))}).")
    return (f"C'est la seule contrainte qui empêche le jury de {qui} de se réunir "
            f"{', '.join(ops.plages_lisibles(inst, set(p['creneaux_debloques'])))} : les autres membres y sont "
            "disponibles.")


def _resultats_connus(execution: dict) -> dict:
    """Uniquement ce que les solveurs ont réellement fourni (jamais d'estimation du nombre planifiable)."""
    cp, cn = execution["verdicts"]["cpsat"], execution["verdicts"]["contract_net"]
    return {"cpsat_statut": cp.get("statut_solveur"), "cpsat_placees": cp["placees"] if cp["placees"] else None,
            "contract_net_placees": cn["placees"], "total": cn["total"]}


# ---------------------------------------------------------------------------
# Test d'une variante : copie temporaire, deux méthodes, vérificateur indépendant. AUCUNE écriture.
# ---------------------------------------------------------------------------
def tester(taille: str, graine: int, modifications: list[dict], execution_initiale: dict | None = None,
           date_debut: date | None = None, limite_deterministe: float = 10.0) -> dict:
    etat = etat_courant(taille, graine, date_debut)
    inst, prefs, _ = appliquer(etat, modifications)
    if date_debut:
        dates_session(inst, date_debut)                     # jours ouvrés cohérents, jour ajouté compris
    prefs_json = {"preferences": [asdict(p) for p in prefs]}
    resultats = {}
    for m in ops.METHODES:
        res = demo.planifier(inst, prefs, m, graine=graine, limite_deterministe=limite_deterministe,
                             poids_equilibrage=ops.POIDS_EQUILIBRAGE)      # comme la génération
        controle = verifier(asdict(inst), prefs_json, res["planning"])           # vérificateur indépendant
        ind = demo.indicateurs({"planning": res["planning"], "verification": controle})
        avant = ((execution_initiale or {}).get("plannings") or {}).get(m)
        deplacees = None
        if avant:
            initial = {a["soutenance"]: (a["creneau"], a["salle"])
                       for a in ops.charger_planning(avant)["planning"]["affectations"]}
            nouveau = {a["soutenance"]: (a["creneau"], a["salle"]) for a in res["planning"]["affectations"]}
            if initial:
                deplacees = sum(1 for s in initial if s in nouveau and nouveau[s] != initial[s])
        resultats[m] = {"valide": controle["valide"], "placees": ind["placees"], "total": ind["total"],
                        "statut_solveur": ind.get("statut_solveur"), "temps_s": ind["temps_s"],
                        "taux_souples": ind["taux_souples"], "score_Z": ind["score_Z"],
                        "violations": controle["violations_par_code"],
                        "accord_verificateur": controle["valide"] == res["verification"]["valide"],
                        "deplacees_vs_initial": deplacees, "planning": res["planning"]}
    valides = [m for m in ops.METHODES if resultats[m]["valide"]]
    propose = min(valides, key=lambda m: (resultats[m]["score_Z"], ops.METHODES.index(m))) if valides else None
    debloquees = []
    if execution_initiale:
        avant = ops.expliquer_impossibilite(execution_initiale)["bloquees"]
        interdits = {e.id: creneaux_interdits(e.id, inst, prefs) for e in inst.enseignants}
        tous = set(inst.ids_creneaux())
        sout = {s.id: s for s in inst.soutenances}
        debloquees = [b["etudiant"] for b in avant
                      if set.intersection(*(tous - interdits[m] for m in sout[b["soutenance"]].jury))]
    return {"modifications": modifications, "resultats": resultats, "valide": propose is not None,
            "propose": propose, "debloquees": debloquees, "differences": differences(etat, modifications, inst)}


def differences(etat: dict, modifications: list[dict], inst_variante: Instance) -> list[str]:
    """Différences lisibles entre le scénario initial et la variante."""
    noms = {e.id: e.nom for e in etat["base"].enseignants} | {e.id: e.nom for e in inst_variante.enseignants}
    etu = {s.id: s.etudiant for s in inst_variante.soutenances}
    lignes = []
    for m in modifications:
        if m["type"] == "assouplir_preference":
            p = next(p for o, p in etat["prefs_origine"] if o == m["origine"])
            lignes.append(f"Préférence de {noms[p.enseignant]} : stricte → souple "
                          f"(« {p.texte_source or 'préférence'} »).")
        elif m["type"] == "liberer_indisponibilite":
            lignes.append(f"{noms[m['enseignant']]} : {len(m['creneaux'])} créneau(x) libéré(s) le {m['moment']} "
                          f"({'indisponibilité déclarée' if m['origine'] == 'initiale' else 'indisponibilité connue'}).")
        elif m["type"] == "ajouter_jour":
            lignes.append(f"Une journée ajoutée : {inst_variante.jours[-1]['libelle']} (12 créneaux de 30 min).")
        elif m["type"] == "remplacer_membre_jury":
            lignes.append(f"Jury de {etu[m['soutenance']]} : {noms[m['ancien']]} remplacé(e) par "
                          f"{noms[m['nouveau']]}.")
    return lignes


# ---------------------------------------------------------------------------
# Enregistrement APRÈS validation humaine : état persistant, trace, génération normale liée
# ---------------------------------------------------------------------------
def enregistrer(taille: str, graine: int, modifications: list[dict], confirmation: str, test: dict,
                execution_initiale: dict | None, date_debut: date | None, limite_deterministe: float) -> dict:
    if not confirmation.strip():
        raise ValueError("La confirmation humaine (qui a validé, et comment) est obligatoire.")
    if not test.get("valide"):
        raise ValueError("Seule une variante testée avec un planning valide peut être enregistrée.")
    var_id = ops.nouvel_identifiant("VAR")
    etat = etat_courant(taille, graine, date_debut)
    aj = ops.ajustements(taille, graine)
    effets = []                                    # effets EXACTS, pour une annulation sûre et tracée
    for m in modifications:
        t = m["type"]
        if t == "assouplir_preference":
            ops.assouplir_preference(taille, graine, m["origine"], confirmation, var_id)
            effets.append({"origine": m["origine"]})
        elif t == "liberer_indisponibilite" and m["origine"] == "initiale":
            a = next(x for x in etat["indispos"] if x["id"] == m["indisponibilite"])
            restant = [c for c in a["creneaux"] if c not in set(m["creneaux"])]
            ops.supprimer_indisponibilite_initiale(taille, graine, a["id"])
            apres = None
            if restant:
                cren = {c.id: c for c in etat["base"].creneaux}
                apres = ops.ajouter_indisponibilite_initiale(taille, graine, etat["base"], a["enseignant"], a["jour"],
                                                             debut=cren[restant[0]].debut, fin=cren[restant[-1]].fin,
                                                             date_jour=a.get("date_jour"))["id"]
            effets.append({"indisponibilite_avant": {k: a.get(k) for k in ("id", "enseignant", "jour", "debut", "fin", "date_jour")},
                           "indisponibilite_apres": apres})
        elif t == "liberer_indisponibilite":
            deja = set(aj["liberations"].get(m["enseignant"], []))
            aj["liberations"][m["enseignant"]] = sorted(deja | set(m["creneaux"]))
            effets.append({"enseignant": m["enseignant"], "creneaux_ajoutes": sorted(set(m["creneaux"]) - deja)})
        elif t == "ajouter_jour":
            aj["jours_supplementaires"] += 1
            effets.append({"jour": f"J{len(etat['base'].jours) + 1}"})
        elif t == "remplacer_membre_jury":
            sout = next(s for s in etat["base"].soutenances if s.id == m["soutenance"])
            apres = [m["nouveau"] if x == m["ancien"] else x for x in sout.jury]
            aj["jurys"][m["soutenance"]] = apres
            effets.append({"soutenance": m["soutenance"], "jury_avant": list(sout.jury), "jury_apres": apres})
    aj["journal"].append({"variante": var_id, "date": ops._maintenant(), "modifications": modifications})
    ops._sauver_ajustements(taille, graine, aj)

    base, gen = ops.instance_effective(taille, graine, date_debut)
    prefs, resume = ops.preferences_autorisees(taille, graine, base, gen)
    dates = dates_session(base, date_debut) if date_debut else None
    exe = ops.creer_execution(taille, graine, prefs, resume, limite_deterministe,
                              indisponibilites_initiales=ops.indisponibilites_session(taille, graine, base, dates)[0],
                              date_debut=date_debut, variante=var_id)
    trace = {"id": var_id, "type": "variante", "date": ops._maintenant(), "taille": taille, "graine": graine,
             "modifications": modifications, "effets": effets, "differences": test["differences"],
             "confirmation": confirmation.strip(),
             "execution_initiale": (execution_initiale or {}).get("id"), "execution_resultat": exe["id"],
             "test": {m: {k: v for k, v in r.items() if k != "planning"} for m, r in test["resultats"].items()}}
    ops.ecrire_json(ops._sous("variantes") / f"{var_id}.json", trace, ecraser=False)
    return {"variante": trace, "execution": exe}


def charger_variante(var_id: str) -> dict:
    return ops.lire_json(ops._sous("variantes") / f"{var_id}.json")


# ---------------------------------------------------------------------------
# Ajustements validés : consultation et ANNULATION (nouvelle trace ANN-…, rien n'est effacé, aucune
# régénération automatique). Une annulation qui rendrait l'état incohérent est BLOQUÉE et expliquée.
# ---------------------------------------------------------------------------
def _traces(prefixe: str) -> list[dict]:
    sortie = []
    for chemin in ops._sous("variantes").glob(f"{prefixe}-*.json"):
        try:
            sortie.append(ops.lire_json(chemin))
        except (OSError, ValueError):
            continue
    return sorted(sortie, key=lambda d: d["id"].split("-", 1)[1])


def lister_annulations() -> list[dict]:
    return _traces("ANN")


def _regle_txt(r: dict) -> str:
    """Règle au format du schéma, en clair (pour les traces lisibles de l'Historique)."""
    quoi = {"eviter": "éviter", "souhaiter": "souhaiter", "regrouper": "regrouper"}[r["type"]]
    cible = ", ".join([*r.get("jours", []), *[p.replace("apres-midi", "après-midi") for p in r.get("periodes", [])],
                       *[f"créneau horaire {k}" for k in r.get("creneaux", [])]]) or "—"
    return f"{quoi} {cible if r['type'] != 'regrouper' else ''}".strip() + (" (stricte)" if r["dure"] else
                                                                           f" (souple, {r['force']})")


def journal_decisions() -> list[dict]:
    """Décisions humaines tracées, du plus récent au plus ancien : choix de référence, ajustements validés,
    annulations, désactivations / réactivations de préférences. Lecture seule de traces existantes."""
    sortie = []
    for c in ops.journal_references():
        try:
            p = ops.charger_planning(c["planning"])
            quoi = ("version modifiée" if p.get("modification") else "version replanifiée" if p.get("perturbation")
                    else "version générée")
        except OSError:
            quoi = c["planning"]
        sortie.append({"date": c["date"], "type": "reference", "texte": f"Planning retenu ({quoi})",
                       "detail": c["planning"], "planning": c["planning"]})
    for v in _traces("VAR"):
        sortie.append({"date": v["date"], "type": "ajustement", "texte": "Ajustement validé : " + " ".join(v["differences"]),
                       "detail": f"Confirmation : {v['confirmation']}", "planning": None})
    for a in _traces("ANN"):
        sortie.append({"date": a["date"], "type": "annulation",
                       "texte": "Ajustement annulé : " + " ".join(a["differences_annulees"]),
                       "detail": f"Motif : {a['confirmation']} · aucune régénération automatique", "planning": None})
    for e in ops.lister_evenements():
        if e["type"] == "preference_corrigee":
            sortie.append({"date": e["date"], "type": "preference",
                           "texte": f"Préférence {e['preference']} corrigée (« {e['phrase']} »)",
                           "detail": f"Règle d'origine : {_regle_txt(e['regle_initiale'])} → correction : "
                                     f"{_regle_txt(e['regle_corrigee'])} · Confirmation : {e['confirmation']}",
                           "planning": None})
        elif e["type"] == "correction_annulee":
            sortie.append({"date": e["date"], "type": "annulation",
                           "texte": f"Correction de la préférence {e['preference']} annulée (règle d'origine rétablie)",
                           "detail": f"Motif : {e['motif']}", "planning": None})
        elif e["type"] in ("modification_manuelle", "modification_annulee"):
            from planif.modifications import resume_changements
            annul = e["type"] == "modification_annulee"
            sortie.append({"date": e["date"], "type": "annulation" if annul else "modification",
                           "texte": ("Modification annulée : " if annul else "Soutenance modifiée : ")
                                    + resume_changements(e["avant"], e["apres"]),
                           "detail": f"Motif : {e['motif']}", "planning": e["planning"], "modification": True})
        elif e["type"] in ("preference_desactivee", "preference_reactivee"):
            verbe = "désactivée" if e["type"] == "preference_desactivee" else "réactivée"
            sortie.append({"date": e["date"], "type": "preference",
                           "texte": f"Préférence {e['preference']} ({'stricte' if e['stricte'] else 'souple'}) {verbe}",
                           "detail": f"Confirmation : {e['confirmation']}" if e.get("confirmation") else "",
                           "planning": None})
    return sorted(sortie, key=lambda d: d["date"], reverse=True)


def lister_ajustements(taille: str, graine: int) -> list[dict]:
    """Variantes validées de ces données, avec leur statut (en vigueur / annulée) et la possibilité d'annuler."""
    annulations = {a["variante"]: a for a in lister_annulations()}
    sortie = []
    for v in _traces("VAR"):
        if (v["taille"], v["graine"]) != (taille, graine):
            continue
        ann = annulations.get(v["id"])
        raison = None if ann else blocage_annulation(v)
        sortie.append({"variante": v, "annulation": ann, "en_vigueur": ann is None, "annulable": ann is None and raison is None,
                       "blocage": raison})
    return sortie


def _actives(taille: str, graine: int) -> list[dict]:
    return [a["variante"] for a in lister_ajustements_bruts(taille, graine) if a["en_vigueur"]]


def lister_ajustements_bruts(taille: str, graine: int) -> list[dict]:
    annulations = {a["variante"] for a in lister_annulations()}
    return [{"variante": v, "en_vigueur": v["id"] not in annulations} for v in _traces("VAR")
            if (v["taille"], v["graine"]) == (taille, graine)]


def blocage_annulation(v: dict) -> str | None:
    """Raison pour laquelle annuler cette variante rendrait l'état incohérent (None = annulation possible)."""
    taille, graine = v["taille"], v["graine"]
    aj = ops.ajustements(taille, graine)
    actives = [x for x in _actives(taille, graine) if x["id"] != v["id"]]
    effets = v.get("effets") or [{} for _ in v["modifications"]]
    for m, e in zip(v["modifications"], effets):
        t = m["type"]
        if t == "assouplir_preference":
            etat = ops.etat_preferences(taille, graine)
            if not any(a["origine"] == m["origine"] and a.get("variante") == v["id"]
                       for a in ops.assouplissements_actifs(etat)):
                return "L'assouplissement correspondant n'est plus en vigueur."
        elif t == "liberer_indisponibilite" and m["origine"] == "initiale":
            if "indisponibilite_avant" not in e:
                return ("Trace enregistrée avant la gestion des annulations : la plage d'origine n'est pas connue. "
                        "Modifiez l'indisponibilité à la main dans « Planifier ».")
            av = e["indisponibilite_avant"]
            courantes = ops.lister_indisponibilites_initiales(taille, graine)
            if e["indisponibilite_apres"] and e["indisponibilite_apres"] not in {a["id"] for a in courantes}:
                return "L'indisponibilité réduite a été modifiée ou supprimée depuis : annulation impossible sans risque."
            autres = [a for a in courantes if a["id"] != e["indisponibilite_apres"]
                      and (a["enseignant"], a["jour"]) == (av["enseignant"], av["jour"])]
            if autres:
                return (f"Une autre indisponibilité de {av['enseignant']} a été déclarée ce jour-là depuis : "
                        "vérifiez-la avant d'annuler.")
        elif t == "ajouter_jour":
            jour = e.get("jour") or f"J{len(ops.instance(taille, graine)[0].jours) + aj['jours_supplementaires']}"
            dernier = f"J{len(ops.instance(taille, graine)[0].jours) + aj['jours_supplementaires']}"
            if jour != dernier:
                return "Un autre jour a été ajouté après celui-ci : annulez d'abord le jour ajouté le plus récent."
            if any(a["jour"] == jour for a in ops.lister_indisponibilites_initiales(taille, graine)):
                return (f"Des indisponibilités initiales sont déclarées sur ce jour ({jour}) : supprimez-les d'abord "
                        "dans « Planifier ».")
        elif t == "remplacer_membre_jury":
            apres = e.get("jury_apres") or aj["jurys"].get(m["soutenance"])
            if aj["jurys"].get(m["soutenance"]) != apres:
                return "Le jury de cette soutenance a été modifié de nouveau depuis : annulez d'abord la modification la plus récente."
            if any(x["modifications"][0]["type"] == "remplacer_membre_jury"
                   and x["modifications"][0]["soutenance"] == m["soutenance"]
                   and x["id"].split("-", 1)[1] > v["id"].split("-", 1)[1] for x in actives):
                return "Une modification plus récente de ce jury est en vigueur : annulez-la d'abord."
    return None


def annuler(var_id: str, confirmation: str) -> dict:
    """Annule les effets d'une variante validée. Nouvelle trace ANN-… ; l'ancienne VAR-… est conservée.
    Aucun planning n'est régénéré : l'état du planning de référence est réévalué au tableau de bord."""
    if not confirmation.strip():
        raise ValueError("La confirmation (qui demande l'annulation, et pourquoi) est obligatoire.")
    v = charger_variante(var_id)
    if v["id"] in {a["variante"] for a in lister_annulations()}:
        raise ValueError("Cette variante est déjà annulée.")
    raison = blocage_annulation(v)
    if raison:
        raise ValueError(raison)
    taille, graine = v["taille"], v["graine"]
    ann_id = ops.nouvel_identifiant("ANN")
    aj = ops.ajustements(taille, graine)
    autres = [x for x in _actives(taille, graine) if x["id"] != var_id]
    effets = v.get("effets") or [{} for _ in v["modifications"]]
    actions = []
    for m, e in zip(v["modifications"], effets):
        t = m["type"]
        if t == "assouplir_preference":
            etat = ops.etat_preferences(taille, graine)
            for a in etat["assouplissements"]:
                if a["origine"] == m["origine"] and a.get("variante") == var_id and not a.get("annulation"):
                    a["annulation"] = {"id": ann_id, "date": ops._maintenant(), "confirmation": confirmation.strip()}
            ops._sauver_etat(taille, graine, etat)
            actions.append(f"préférence {m['origine']} de nouveau stricte")
        elif t == "liberer_indisponibilite" and m["origine"] == "initiale":
            av = e["indisponibilite_avant"]
            if e["indisponibilite_apres"]:
                ops.supprimer_indisponibilite_initiale(taille, graine, e["indisponibilite_apres"])
            base, _ = ops.instance_effective(taille, graine)
            ops.ajouter_indisponibilite_initiale(taille, graine, base, av["enseignant"], av["jour"],
                                                 debut=av["debut"], fin=av["fin"], date_jour=av.get("date_jour"))
            actions.append(f"indisponibilité de {av['enseignant']} rétablie ({av['jour']} {av['debut']}–{av['fin']})")
        elif t == "liberer_indisponibilite":
            gardes = set()
            for x in autres:
                for m2, e2 in zip(x["modifications"], x.get("effets") or [{} for _ in x["modifications"]]):
                    if m2["type"] == "liberer_indisponibilite" and m2["origine"] == "connue" \
                            and m2["enseignant"] == m["enseignant"]:
                        gardes |= set(e2.get("creneaux_ajoutes", m2["creneaux"]))
            retires = set(e.get("creneaux_ajoutes", m["creneaux"])) - gardes
            reste = sorted(set(aj["liberations"].get(m["enseignant"], [])) - retires)
            if reste:
                aj["liberations"][m["enseignant"]] = reste
            else:
                aj["liberations"].pop(m["enseignant"], None)
            actions.append(f"indisponibilité connue de {m['enseignant']} rétablie ({len(retires)} créneau(x))")
        elif t == "ajouter_jour":
            aj["jours_supplementaires"] -= 1
            actions.append("journée ajoutée retirée")
        elif t == "remplacer_membre_jury":
            origine = next(s.jury for s in ops.instance(taille, graine)[0].soutenances if s.id == m["soutenance"])
            avant = e.get("jury_avant")
            if not avant or avant == list(origine):
                aj["jurys"].pop(m["soutenance"], None)
            else:
                aj["jurys"][m["soutenance"]] = avant
            actions.append(f"jury de {m['soutenance']} rétabli")
    aj["journal"].append({"annulation": ann_id, "variante": var_id, "date": ops._maintenant()})
    ops._sauver_ajustements(taille, graine, aj)
    trace = {"id": ann_id, "type": "annulation", "date": ops._maintenant(), "taille": taille, "graine": graine,
             "variante": var_id, "differences_annulees": v.get("differences", []), "actions": actions,
             "confirmation": confirmation.strip(), "regeneration": "aucune (à lancer par l'administrateur)"}
    ops.ecrire_json(ops._sous("variantes") / f"{ann_id}.json", trace, ecraser=False)
    return trace
