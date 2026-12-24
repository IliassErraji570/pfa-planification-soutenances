"""Tableau de bord : résumé de la session retenue, alertes, accès rapides."""

import sys
from pathlib import Path

for _p in (Path(__file__).resolve().parents[1], Path(__file__).resolve().parents[2]):  # app/ et racine
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import streamlit as st  # noqa: E402

from planif import operations  # noqa: E402
from ui.barre import ETATS, periode  # noqa: E402
from ui.composants import date_lisible  # noqa: E402
from ui.design import METHODES  # noqa: E402

ss = st.session_state
st.title("Tableau de bord")
st.caption("Planification de soutenances : CP-SAT (solveur centralisé) et Contract Net (négociation entre agents), "
           "sur les mêmes données fictives.")

executions = operations.lister_executions()
etat = operations.etat_tableau_de_bord()
ref = etat["reference"]

b = st.container(horizontal=True)
if b.button("Nouvelle planification", type="primary", icon=":material/add_circle:", key="acc_nouvelle"):
    ss.pf_aller = 1
    st.switch_page("vues/planification.py")
if b.button("Ouvrir le calendrier", icon=":material/calendar_month:", key="acc_calendrier", disabled=not ref):
    plan = operations.charger_planning(ref)
    racine = operations.charger_execution(operations.chaine_versions(plan)[0]["execution"])
    ss.pf_execution, ss.cal_plan, ss.pf_aller = racine["id"], ref, 5
    ss.pf_cfg = {**ss.get("pf_cfg", {"limite": 30.0}), "taille": racine["taille"], "graine": racine["graine"]}
    st.switch_page("vues/planification.py")
if b.button("Historique", icon=":material/history:", key="acc_historique", disabled=not executions):
    st.switch_page("vues/historique.py")

if not executions:
    with st.container(border=True):
        st.markdown("**Pour commencer**\n\n1. **Planification** : choisissez la session, les données, les "
                    "disponibilités et les préférences.\n2. **Générer les plannings** : CP-SAT et Contract Net.\n"
                    "3. **Calendrier** : consultez et ajustez les soutenances.")

g, d = st.columns([1.4, 1], gap="large")
with g:
    st.subheader("Session retenue")
    if ref:
        plan = operations.charger_planning(ref)
        inst = operations.charger_instance(plan["instance_sha"])
        libelle, couleur, icone, explication = ETATS[etat["etat"]]
        with st.container(border=True):
            st.badge(libelle, color=couleur, icon=icone)
            st.markdown(f"**{periode((plan.get('calendrier') or {}).get('dates'))}**  \n"
                        f"{len(plan['planning']['affectations'])} soutenances · {len(inst.enseignants)} enseignants · "
                        f"{len(inst.salles)} salles  \nPlanning {METHODES[plan['methode']]['nom']} · version du "
                        f"{date_lisible(plan['date'])}")
            if etat["etat"] != "valide":
                st.caption(explication)
    else:
        st.info("Aucun planning retenu.", icon=":material/info:")
with d:
    st.subheader("Alertes")
    alertes = operations.alertes()
    if not alertes:
        st.caption("Aucune alerte.")
    PAGES = {"planifier": "vues/planification.py", "plannings": "vues/planification.py",
             "absences": "vues/historique.py"}
    for a in alertes:
        getattr(st, {"erreur": "error", "attention": "warning", "info": "info"}[a["niveau"]])(a["texte"])
        st.page_link(PAGES[a["page"]], label="Ouvrir", icon=":material/arrow_forward:")
