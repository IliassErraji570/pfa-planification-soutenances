"""Fenêtres (st.dialog) de la page « Planning et modifications ».

- Soutenance : détails, puis modification (date, heure, salle, membre du jury, échange avec une autre
  soutenance). « Vérifier » contrôle sans rien écrire ; « Enregistrer » exige un motif et une confirmation et
  crée une NOUVELLE version (planif.modifications). Une modification impossible est expliquée en clair.
- Absence imprévue : enseignant, date, journée / matin / après-midi / plage ; aperçu des soutenances touchées ;
  « Replanifier » appelle la replanification existante (operations.replanifier), puis propose la nouvelle version.

Les fenêtres sont pilotées par st.session_state (``pl_fenetre``) : elles restent ouvertes d'une interaction à
l'autre et se ferment par la croix (on_dismiss) ou après enregistrement.
"""

from __future__ import annotations

from html import escape

import pandas as pd
import streamlit as st

from planif import modifications, operations
from planif.dates import details_soutenances
from ui.barre import date_courte
from ui.composants import explication

ss = st.session_state
SANS = "—"


def fermer() -> None:
    for k in ("pl_fenetre", "pl_verif", "pl_rep"):
        ss.pop(k, None)
    for k in [k for k in ss if isinstance(k, str) and k.startswith(("m_", "abs_"))]:
        ss.pop(k, None)                                       # formulaire réinitialisé à la prochaine ouverture


def _tableau_avant_apres(avant: list[dict], apres: list[dict]) -> None:
    ap = {d["soutenance"]: d for d in apres}
    st.dataframe(pd.DataFrame([{"Étudiant": ", ".join(d["etudiants"]), "Avant": modifications.description(d),
                                "Après": modifications.description(ap.get(d["soutenance"]))} for d in avant]),
                 hide_index=True, width="stretch")


def _occupation(inst, plan: dict, creneau: str) -> dict[str, str]:
    """Pour chaque enseignant : disponible / indisponible / déjà dans une soutenance, au créneau donné."""
    occupe = set()
    jury = {s.id: s.jury for s in inst.soutenances}
    for a in plan["planning"]["affectations"]:
        if a["creneau"] == creneau:
            occupe |= set(a.get("jury") or jury[a["soutenance"]])
    return {e.id: ("indisponible" if creneau in e.indisponibilites else
                   "déjà dans une soutenance" if e.id in occupe else "disponible") for e in inst.enseignants}


@st.dialog("Soutenance", width="large", on_dismiss=fermer)
def fenetre_soutenance(plan_id: str, sid: str) -> None:
    plan = operations.charger_planning(plan_id)
    inst = operations.charger_instance(plan["instance_sha"])
    dates = (plan.get("calendrier") or {}).get("dates")
    details = {d["soutenance"]: d for d in details_soutenances(inst, plan["planning"], dates)}
    d = details[sid]
    s = next(x for x in inst.soutenances if x.id == sid)
    noms = {e.id: e.nom for e in inst.enseignants}

    st.html(f'<div style="font-size:1.25rem;font-weight:700;color:#0F172A">{escape(", ".join(d["etudiants"]))}</div>')
    st.markdown(f"**Sujet** : {d['sujet']}  \n**Encadrant** : {d['encadrant']}  \n"
                f"**Jury** : " + ", ".join(m["nom"] + (" (encadrant)" if m["role"] == "encadrant" else "")
                                          for m in d["jury"])
                + f"  \n**Date** : {date_courte(d['date']) if d['date'] else d['jour_semaine']}, "
                  f"{d['debut']}–{d['fin']}  \n**Salle** : {d['salle']}")
    if not plan["verification"]["valide"]:
        st.warning("Cette version n'est pas valide : elle ne peut pas être modifiée.", icon=":material/lock:")
        return

    st.divider()
    st.markdown("**Modifier cette soutenance**")
    occ = _occupation(inst, plan, d["creneau"])
    jours = [j["id"] for j in inst.jours]
    index = sorted({c.index for c in inst.creneaux})
    heure = {c.index: f"{c.debut}–{c.fin}" for c in inst.creneaux if c.jour == inst.jours[0]["id"]}
    actuel = next(c for c in inst.creneaux if c.id == d["creneau"])
    salles = {r.id: r.nom for r in inst.salles}
    autres = [x for x in details.values() if x["soutenance"] != sid]
    with st.form(f"modif_{sid}", border=False):
        c = st.columns(3)
        jour = c[0].selectbox("Date", jours, index=jours.index(actuel.jour), key=f"m_jour_{sid}",
                              format_func=lambda j: date_courte((dates or {}).get(j)) if dates else j)
        idx = c[1].selectbox("Horaire", index, index=index.index(actuel.index), key=f"m_heure_{sid}",
                             format_func=heure.get)
        salle = c[2].selectbox("Salle", list(salles), index=list(salles).index(d["salle_id"]), key=f"m_salle_{sid}",
                               format_func=salles.get)
        remplacements = {}
        membres = [m for m in s.jury if m != s.encadrant]
        st.caption(f"L'encadrant ({noms[s.encadrant]}) fait partie du dossier de l'étudiant : il reste dans le jury. "
                   "La disponibilité indiquée concerne l'horaire actuel.")
        cj = st.columns(max(len(membres), 1))
        for k, m in enumerate(membres):
            options = [SANS] + [e.id for e in inst.enseignants if e.id not in s.jury]
            remplacements[m] = cj[k].selectbox(
                f"Remplacer {noms[m]} par", options, key=f"m_jury_{sid}_{m}",
                format_func=lambda e: "Ne pas remplacer" if e == SANS else f"{noms[e]} ({occ[e]})")
        avec = st.selectbox("Ou échanger date, heure et salle avec", [SANS] + [x["soutenance"] for x in autres],
                            key=f"m_avec_{sid}",
                            format_func=lambda x: "Aucun échange" if x == SANS else
                            f"{', '.join(details[x]['etudiants'])} — {date_courte(details[x]['date'])} "
                            f"{details[x]['debut']} · {details[x]['salle']}")
        motif = st.text_input("Motif de la modification", key=f"m_motif_{sid}",
                              placeholder="Ex. : demande de l'étudiant, salle indisponible…")
        confirme = st.checkbox("Je confirme cette modification", key=f"m_conf_{sid}")
        b = st.columns([1, 1.4, 2])
        verifier = b[0].form_submit_button("Vérifier", icon=":material/fact_check:")
        enregistrer = b[1].form_submit_button("Enregistrer la modification", type="primary", icon=":material/save:")

    changements = []
    cible = f"{jour}-C{idx}"
    deplace = cible != d["creneau"] or salle != d["salle_id"]
    if avec != SANS:
        changements.append({"type": "echanger", "soutenance": sid, "avec": avec})
    if deplace:
        changements.append({"type": "deplacer", "soutenance": sid, "creneau": cible, "salle": salle})
    changements += [{"type": "remplacer_jury", "soutenance": sid, "ancien": m, "nouveau": n}
                    for m, n in remplacements.items() if n != SANS]
    if (verifier or enregistrer) and avec != SANS and deplace:
        st.error("Choisissez soit un nouvel horaire ou une nouvelle salle, soit un échange, pas les deux.")
        return
    if verifier:
        ss.pl_verif = (sid, changements, modifications.verifier_modification(plan_id, changements))
    if enregistrer:
        if not confirme:
            st.error("Cochez « Je confirme cette modification » pour l'enregistrer.")
        else:
            try:
                mod = modifications.enregistrer_modification(plan_id, changements, motif)
                ss.plan_affiche = mod["plannings"][plan["methode"]]
                ss.pl_message = "Modification enregistrée : une nouvelle version du planning a été créée."
                fermer()
                st.rerun()
            except modifications.ModificationRefusee as err:
                st.error("**Modification impossible.**\n\n" + "\n".join(f"- {r}" for r in err.raisons),
                         icon=":material/block:")
    verif = ss.get("pl_verif")
    if verif and verif[0] == sid and not enregistrer:
        res = verif[2]
        if res["valide"]:
            st.success("Modification possible : toutes les contraintes restent respectées.",
                       icon=":material/check_circle:")
            _tableau_avant_apres(res["avant"], res["apres"])
        else:
            st.error("**Modification impossible.**\n\n" + "\n".join(f"- {r}" for r in res["raisons"]),
                     icon=":material/block:")


PERIODES = {"journee": "Toute la journée", "matin": "Matin", "apres-midi": "Après-midi", "horaire": "Plage horaire"}


@st.dialog("Déclarer une absence", width="large", on_dismiss=fermer)
def fenetre_absence(plan_id: str) -> None:
    plan = operations.charger_planning(plan_id)
    inst = operations.charger_instance(plan["instance_sha"])
    dates = (plan.get("calendrier") or {}).get("dates")
    noms = {e.id: e.nom for e in inst.enseignants}
    rep_id = ss.get("pl_rep")
    if rep_id:
        _resultat_replanification(plan_id, rep_id)
        return
    if not plan["verification"]["valide"]:
        st.warning("Cette version n'est pas valide : partez d'une version valide.", icon=":material/lock:")
        return
    st.caption("Absence survenue après la création du planning. Le planning actuel est conservé ; une nouvelle "
               "version déplacera le moins de soutenances possible.")
    c = st.columns(2)
    ens = c[0].selectbox("Enseignant absent", list(noms), format_func=noms.get, key="abs_ens")
    jour = c[1].selectbox("Date", [j["id"] for j in inst.jours], key="abs_jour",
                          format_func=lambda j: date_courte((dates or {}).get(j)) if dates else j)
    periode = st.segmented_control("Durée", list(PERIODES), format_func=PERIODES.get, default="journee",
                                   required=True, key="abs_periode")
    debut = fin = None
    if periode == "horaire":
        heures = operations.MODELE.heures_possibles()
        h = st.columns(2)
        debut = h[0].selectbox("De", heures[:-1], key="abs_debut")
        fin = h[1].selectbox("À", heures[1:], index=len(heures) - 2, key="abs_fin")
    try:
        creneaux, _, _ = operations.creneaux_absence(inst, jour, None if periode == "horaire" else periode, debut, fin)
    except ValueError as err:
        st.error(str(err))
        return
    touchees = operations.soutenances_touchees(plan, inst, ens, jour, "journee" if periode == "horaire" else periode,
                                               debut, fin)
    deja = operations.creneaux_deja_indisponibles(inst, ens, creneaux)
    details = {d["soutenance"]: d for d in details_soutenances(inst, plan["planning"], dates)}
    if len(deja) == len(creneaux):
        st.info(f"{noms[ens]} est déjà indiqué(e) indisponible sur toute cette plage : le planning en tient déjà "
                "compte, rien à replanifier.", icon=":material/info:")
        return
    if not touchees:
        st.info(f"{noms[ens]} ne siège dans aucune soutenance sur cette plage. Vous pouvez tout de même "
                "l'enregistrer : une nouvelle version identique sera créée et tracée.", icon=":material/info:")
    else:
        st.markdown(f"**{len(touchees)} soutenance(s) concernée(s)** :")
        st.markdown("\n".join(f"- {', '.join(details[s]['etudiants'])} — {details[s]['debut']}, {details[s]['salle']}"
                              for s in touchees))
    if st.button("Replanifier", type="primary", icon=":material/sync_alt:", key="abs_lancer"):
        with st.spinner("Recherche d'une nouvelle version…"):
            try:
                rep = operations.replanifier(plan_id, ens, jour, ss.get("org_limite", 30.0),
                                             periode="journee" if periode == "horaire" else periode,
                                             debut=debut, fin=fin)
            except ValueError as err:
                st.error(str(err))
                return
        ss.pl_rep = rep["id"]
        st.rerun()


def _resultat_replanification(plan_id: str, rep_id: str) -> None:
    rep = operations.charger_execution(rep_id)
    propose = operations.planning_propose(rep)
    pert = rep["perturbation"]
    inst = operations.charger_instance(rep["instance_sha"])
    noms = {e.id: e.nom for e in inst.enseignants}
    dates = (rep.get("calendrier") or {}).get("dates")
    st.markdown(f"Absence de **{noms[pert['enseignant']]}** le {date_courte((dates or {}).get(pert['jour']))}, "
                f"{pert['debut']}–{pert['fin']}.")
    if propose is None:
        st.error("**Aucune nouvelle version valide n'a pu être trouvée.** Le planning actuel reste inchangé.",
                 icon=":material/event_busy:")
        explication(operations.expliquer_impossibilite(rep))
        if st.button("Fermer", key="abs_fermer"):
            fermer()
            st.rerun()
        return
    enfant = rep["plannings"][propose]
    chg = modifications.changements_entre(plan_id, enfant)
    st.success(f"Nouvelle version trouvée : {len(chg)} soutenance(s) déplacée(s), toutes les contraintes "
               "respectées.", icon=":material/check_circle:")
    if chg:
        _tableau_avant_apres([c["avant"] for c in chg if c["avant"]], [c["apres"] for c in chg if c["apres"]])
    b = st.container(horizontal=True)
    if b.button("Utiliser cette version", type="primary", icon=":material/check:", key="abs_utiliser"):
        operations.definir_reference(enfant)
        ss.plan_affiche = enfant
        ss.pl_message = "Absence prise en compte : la nouvelle version est le planning utilisé."
        fermer()
        st.rerun()
    if b.button("Voir sans l'utiliser", key="abs_voir"):
        ss.plan_affiche = enfant
        fermer()
        st.rerun()
