"""Historique : sessions précédentes, absences imprévues (replanification par les deux méthodes), décisions.
Les mesures techniques (temps, messages, pénalités, paramètres) sont dans l'espace scientifique.
Tout est relu sur disque (data/operations/) : rien n'est effacé ni réécrit."""

import sys
from pathlib import Path

for _p in (Path(__file__).resolve().parents[1], Path(__file__).resolve().parents[2]):  # app/ et racine
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from planif import modifications, operations, variantes  # noqa: E402
from planif.dates import details_soutenances  # noqa: E402
from ui.barre import date_courte, periode  # noqa: E402
from ui.composants import date_lisible, explication, pourcent  # noqa: E402
from ui.design import METHODES  # noqa: E402

ss = st.session_state
st.title("Historique")
executions = operations.lister_executions()
retenu = operations.planning_reference()
racine_retenu = operations.chaine_versions(operations.charger_planning(retenu))[0]["execution"] if retenu else None
generations = [e for e in executions if e["type"] == "generation"]


def ouvrir_calendrier(exe: dict, plan_id: str | None = None) -> None:
    ss.pf_execution = exe["id"]
    ss.cal_plan = plan_id or exe["plannings"][operations.planning_propose(exe)]
    ss.pf_aller = 5
    ss.pf_cfg = {**ss.get("pf_cfg", {"limite": 30.0}), "taille": exe["taille"], "graine": exe["graine"]}
    st.switch_page("vues/planification.py")


onglets = st.tabs(["Sessions", "Absences imprévues", "Décisions"])

# =============================================================== sessions
with onglets[0]:
    if not generations:
        st.info("Aucune session pour l'instant : commencez par « Planification ».", icon=":material/info:")
    else:
        st.dataframe(pd.DataFrame([{
            "Date": date_lisible(e["date"]), "Soutenances": e["verdicts"]["cpsat"]["total"],
            "Période": periode((e.get("calendrier") or {}).get("dates")) if e.get("calendrier") else "—",
            "CP-SAT": "valide" if e["verdicts"]["cpsat"]["valide"] else "non valide",
            "Contract Net": "valide" if e["verdicts"]["contract_net"]["valide"] else "non valide",
            "Retenu": "★" if e["id"] == racine_retenu else ""} for e in generations[:50]]),
            hide_index=True, width="stretch", height=min(42 + 35 * min(len(generations), 50), 360))
        par_id = {e["id"]: e for e in generations}
        c = st.columns([4, 1.4], vertical_alignment="bottom")
        choix = c[0].selectbox("Session", list(par_id), key="hx_exe",
                               format_func=lambda i: f"{date_lisible(par_id[i]['date'])} · "
                                                     f"{par_id[i]['verdicts']['cpsat']['total']} soutenances")
        e = par_id[choix]
        if operations.planning_propose(e) and operations.modele_execution(e) == operations.MODELE.nom:
            if c[1].button("Ouvrir le calendrier", type="primary", icon=":material/calendar_month:", key="hx_ouvrir"):
                ouvrir_calendrier(e)
        elif operations.modele_execution(e) != operations.MODELE.nom:
            c[1].caption("Ancien modèle (créneaux d'1 h).")
        else:
            c[1].caption("Aucun planning valide.")
        k = st.columns(2)
        for col, m in zip(k, ("cpsat", "contract_net")):
            v = e["verdicts"][m]
            col.markdown(f"**{METHODES[m]['nom']}** — " + ("valide" if v["valide"] else "non valide")
                         + f" · {v['placees']}/{v['total']} planifiées · préférences : "
                         + (pourcent(v["taux_souples"]) if v["valide"] else "—"))

# =============================================================== absences imprévues
with onglets[1]:
    candidats = {}
    for x in executions:
        if operations.modele_execution(x) != operations.MODELE.nom:
            continue
        for meth, pid in x["plannings"].items():
            if x["verdicts"][meth]["valide"]:
                candidats[pid] = (f"{date_lisible(x['date'])} — {METHODES[meth]['nom']} · "
                                  f"{x['verdicts'][meth]['total']} soutenances" + (" · ★ retenu" if pid == retenu else ""))
    if not candidats:
        st.info("Aucun planning valide : générez d'abord un planning.", icon=":material/info:")
    else:
        ordre = ([retenu] if retenu in candidats else []) + [p for p in candidats if p != retenu]
        parent_id = st.selectbox("Planning", ordre, format_func=candidats.get, key="hx_parent")
        parent = operations.charger_planning(parent_id)
        inst = operations.charger_instance(parent["instance_sha"])
        dates = (parent.get("calendrier") or {}).get("dates")
        noms = {x.id: x.nom for x in inst.enseignants}
        periodes = {"journee": "Journée", "matin": "Matin", "apres-midi": "Après-midi", "horaire": "Heures"}
        c = st.columns([2, 1.7, 2.3], vertical_alignment="bottom")
        siegent = [m for a in parent["planning"]["affectations"] for m in (a.get("jury") or [])]
        ordre_ens = sorted(noms, key=lambda e: (e not in siegent, noms[e]))      # d'abord ceux qui siègent
        ens = c[0].selectbox("Enseignant absent", ordre_ens, format_func=noms.get, key="hx_ens")
        jour = c[1].selectbox("Date", [j["id"] for j in inst.jours], key="hx_jour",
                              format_func=lambda j: date_courte((dates or {}).get(j)) if dates else j)
        duree = c[2].segmented_control("Durée", list(periodes), format_func=periodes.get, default="journee",
                                       required=True, key="hx_duree")
        debut = fin = None
        if duree == "horaire":
            heures = operations.MODELE.heures_possibles()
            h = st.columns(4)
            debut = h[0].selectbox("De", heures[:-1], key="hx_debut")
            fin = h[1].selectbox("À", heures[1:], index=len(heures) - 2, key="hx_fin")
        periode_op = "journee" if duree == "horaire" else duree
        touchees = operations.soutenances_touchees(parent, inst, ens, jour, periode_op, debut, fin)
        try:
            creneaux, _, _ = operations.creneaux_absence(inst, jour, None if duree == "horaire" else duree, debut, fin)
            deja = len(operations.creneaux_deja_indisponibles(inst, ens, creneaux)) == len(creneaux)
        except ValueError as err:
            st.error(str(err))
            creneaux, deja = [], True
        details = {d["soutenance"]: d for d in details_soutenances(inst, parent["planning"], dates)}
        if deja and creneaux:
            st.info(f"{noms[ens]} est déjà indisponible sur cette plage.", icon=":material/info:")
        else:
            st.caption(f"{len(touchees)} soutenance(s) concernée(s)" + (" : " + ", ".join(
                ", ".join(details[s]["etudiants"]) for s in touchees) if touchees else ""))
        if st.button("Replanifier", type="primary", icon=":material/sync_alt:", key="hx_lancer", disabled=deja):
            with st.spinner("Replanification (CP-SAT et Contract Net)…"):
                try:
                    rep = operations.replanifier(parent_id, ens, jour, 30.0, periode=periode_op, debut=debut, fin=fin)
                    ss.hx_rep = rep["id"]
                except ValueError as err:
                    st.error(str(err))
        rep_id = ss.get("hx_rep")
        if rep_id:
            rep = operations.charger_execution(rep_id)
            if rep["planning_parent"] == parent_id:
                c = st.columns(2)
                for col, meth in zip(c, ("cpsat", "contract_net")):
                    v = rep["verdicts"][meth]
                    with col.container(border=True):
                        st.markdown(f"**{METHODES[meth]['nom']}**")
                        st.badge("Valide" if v["valide"] else "Non valide", color="green" if v["valide"] else "red")
                        if v["valide"]:
                            st.write(f"{v.get('nb_deplacees', '—')} soutenance(s) déplacée(s) · préférences : "
                                     f"{pourcent(v['taux_souples'])}")
                            enfant = rep["plannings"][meth]
                            if retenu == enfant:
                                st.badge("Planning retenu", color="green", icon=":material/check:")
                            else:
                                b = st.container(horizontal=True)
                                if b.button("Retenir", key=f"hx_ret_{meth}", icon=":material/check:"):
                                    operations.definir_reference(enfant)
                                    st.rerun()
                                if b.button("Voir", key=f"hx_voir_{meth}", icon=":material/calendar_month:"):
                                    racine = operations.charger_execution(
                                        operations.chaine_versions(operations.charger_planning(enfant))[0]["execution"])
                                    ouvrir_calendrier(racine, enfant)
                if not operations.planning_propose(rep):
                    st.error("Aucune nouvelle version valide : le planning reste inchangé.", icon=":material/event_busy:")
                    explication(operations.expliquer_impossibilite(rep))
                else:
                    meth = operations.planning_propose(rep)
                    chg = modifications.changements_entre(parent_id, rep["plannings"][meth])
                    if chg:
                        st.markdown(f"**Soutenances déplacées ({METHODES[meth]['nom']})**")
                        st.dataframe(pd.DataFrame([{"Étudiant": ", ".join((x["avant"] or x["apres"])["etudiants"]),
                                                    "Avant": modifications.description(x["avant"]).split(" · jury")[0],
                                                    "Après": modifications.description(x["apres"]).split(" · jury")[0]}
                                                   for x in chg]), hide_index=True, width="stretch")

# =============================================================== décisions
with onglets[2]:
    journal = variantes.journal_decisions()
    if not journal:
        st.info("Aucune décision enregistrée.", icon=":material/info:")
    else:
        st.dataframe(pd.DataFrame([{"Date": date_lisible(d["date"]), "Décision": d["texte"], "Détail": d["detail"]}
                                   for d in journal]), hide_index=True, width="stretch",
                     height=min(42 + 35 * len(journal), 420))
