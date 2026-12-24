"""Planning et modifications : calendrier cliquable, filtres, recherche, disponibilités, fenêtre de modification,
déclaration d'une absence imprévue (replanification existante), versions du planning."""

import sys
from pathlib import Path

for _p in (Path(__file__).resolve().parents[1], Path(__file__).resolve().parents[2]):  # app/ et racine
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from planif import modifications, operations  # noqa: E402
from planif.dates import details_soutenances  # noqa: E402
from ui.barre import barre_haut, periode  # noqa: E402
from ui.composants import comparaison_methodes, date_lisible  # noqa: E402
from ui.consultation import consulter  # noqa: E402

ss = st.session_state
etat = barre_haut("Planning et modifications")
ref = etat["reference"]

# --------------------------------------------------------------- version affichée
demande = ss.pop("plannings_selection", None)                   # ouverture depuis une autre page
if demande:
    ss.plan_affiche = demande
plan_id = ss.get("plan_affiche") or ref
if not plan_id and etat["derniere_generation"] and operations.planning_propose(etat["derniere_generation"]):
    d0 = etat["derniere_generation"]
    plan_id = d0["plannings"][operations.planning_propose(d0)]
if plan_id and not (operations._sous("plannings") / f"{plan_id}.json").exists():
    plan_id = ref
if not plan_id:
    st.info("Aucun planning à afficher. Commencez par organiser les soutenances.", icon=":material/info:")
    st.page_link("vues/organiser.py", label="Organiser les soutenances", icon=":material/edit_calendar:")
    st.stop()

plan = operations.charger_planning(plan_id)
inst = operations.charger_instance(plan["instance_sha"])
dates = (plan.get("calendrier") or {}).get("dates")
details = details_soutenances(inst, plan["planning"], dates)
noms = {e.id: e.nom for e in inst.enseignants}
modifiable = plan["verification"]["valide"] and operations.modele_execution(
    operations.charger_execution(plan["execution"])) == operations.MODELE.nom


def nature(p: dict) -> str:
    if p.get("modification"):
        m = p["modification"]
        return ("Annulation d'une modification" if m["nature"] == "annulation" else "Modification manuelle") \
            + (f" — {m['motif']}" if m.get("motif") else "")
    if p.get("perturbation"):
        pert = p["perturbation"]
        return f"Absence de {noms.get(pert['enseignant'], pert['enseignant'])} prise en compte"
    return "Version générée"


message = ss.pop("pl_message", None)
if message:
    st.success(message, icon=":material/check_circle:")

with st.container(border=True):
    ligne = st.columns([3, 1.6], vertical_alignment="center")
    ligne[0].markdown(f"**Soutenances {periode(dates)}** · {len(details)} soutenances · version du "
                      f"{date_lisible(plan['date'])} ({nature(plan).lower()})")
    with ligne[1]:
        b = st.container(horizontal=True, horizontal_alignment="right")
        if plan_id == ref:
            b.badge("Planning utilisé", color="green", icon=":material/check:")
        elif plan["verification"]["valide"]:
            if b.button("Utiliser cette version", type="primary", icon=":material/check:", key="pl_utiliser"):
                operations.definir_reference(plan_id)
                ss.pl_message = "Cette version est maintenant le planning utilisé."
                st.rerun()
        else:
            b.badge("Version non valide", color="red", icon=":material/error:")
    if not plan["verification"]["valide"]:
        st.error("Cette version ne respecte pas toutes les contraintes : elle ne doit pas être utilisée.",
                 icon=":material/error:")
    elif plan_id != ref and ref:
        st.caption("Vous consultez une version qui n'est pas le planning utilisé.")

# --------------------------------------------------------------- consultation (composant partagé)
consulter(plan, inst, modifiable)

# --------------------------------------------------------------- versions
chaine = operations.chaine_versions(plan)
suivantes = operations.enfants(plan_id)
with st.expander(f"Versions de ce planning ({len(chaine) + len(suivantes)})", icon=":material/history:"):
    lignes = [(p, "affichée" if p["id"] == plan_id else "précédente") for p in chaine] + \
             [(p, "plus récente") for p in suivantes]
    st.dataframe(pd.DataFrame([{"Version du": date_lisible(p["date"]), "Origine": nature(p), "Position": pos,
                                "Utilisée": "oui" if p["id"] == ref else "",
                                "Valide": "oui" if p["verification"]["valide"] else "non"} for p, pos in lignes]),
                 hide_index=True, width="stretch")
    autres = {p["id"]: f"{date_lisible(p['date'])} — {nature(p)}" for p, _ in lignes if p["id"] != plan_id}
    if autres:
        c = st.columns([3, 1.2], vertical_alignment="bottom")
        cible = c[0].selectbox("Afficher une autre version", list(autres), format_func=autres.get, key="pl_autre")
        if c[1].button("Afficher", key="pl_afficher"):
            ss.plan_affiche = cible
            st.rerun()
    if plan.get("parent"):
        chg = modifications.changements_entre(plan["parent"], plan_id)
        st.markdown(f"**Changements par rapport à la version précédente** ({len(chg)})")
        if chg:
            st.dataframe(pd.DataFrame([{"Étudiant": ", ".join((x["avant"] or x["apres"])["etudiants"]),
                                        "Avant": modifications.description(x["avant"]),
                                        "Après": modifications.description(x["apres"])} for x in chg]),
                         hide_index=True, width="stretch")
    exe = operations.charger_execution(plan["execution"])
    if exe["type"] == "modification" and exe["nature"] == "modification" and not modifications.est_annulee(exe["id"]):
        with st.form("pl_annuler_modif", border=False):
            motif = st.text_input("Motif de l'annulation", key="pl_motif_annulation")
            if st.form_submit_button("Annuler cette modification", icon=":material/undo:"):
                try:
                    ann = modifications.annuler_modification(exe["id"], motif)
                    ss.plan_affiche = ann["plannings"][plan["methode"]]
                    ss.pl_message = "Modification annulée : une nouvelle version rétablit l'état précédent."
                    st.rerun()
                except modifications.ModificationRefusee as err:
                    st.error(" ".join(err.raisons))

# --------------------------------------------------------------- détails techniques (repliés)
with st.expander("Détails techniques", icon=":material/code:"):
    racine = operations.charger_execution(chaine[0]["execution"])
    st.caption("Deux méthodes de calcul sont lancées à chaque génération ; la meilleure version valide est "
               "proposée. Comparaison :")
    comparaison_methodes(racine)
    st.caption(f"Version {plan_id} · exécution {plan['execution']} · données {plan['instance_sha']} · "
               f"méthode {plan['methode']}")
