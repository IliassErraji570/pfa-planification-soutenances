"""Absences imprévues : un enseignant devient indisponible APRÈS la création d'un planning valide.

Parcours : 1 planning → 2 absence → 3 soutenances affectées → 4 replanification (CP-SAT et Contract Net)
→ 5 soutenances déplacées → 6 comparaison → 7 nouvelle version enregistrée (planning parent intact).
Les indisponibilités connues AVANT la génération se déclarent dans « Planifier les soutenances ».
"""

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from planif import operations  # noqa: E402
from planif.dates import date_fr, details_soutenances  # noqa: E402
from ui.composants import (METHODES_ADMIN, comparaison_methodes, date_lisible, dates_du_planning,  # noqa: E402
                           entete, explication, section, vue_planning)

entete("Planification", "Absences imprévues",
       "Un enseignant devient indisponible alors qu'un planning existe déjà ? Déclarez l'absence : les deux "
       "méthodes proposent une nouvelle version. Le planning d'origine est toujours conservé.")
ss = st.session_state
st.caption("Indisponibilité connue avant la génération ? Déclarez-la plutôt dans « Planifier les soutenances ».")

# --------------------------------------------------------------- 1. planning (valides, modèle actuel)
choix, anciens = {}, 0
reference = operations.planning_reference()
for e in operations.lister_executions():
    if operations.modele_execution(e) != operations.MODELE.nom:     # jamais de mélange 1 h / 30 min
        anciens += 1
        continue
    nature = "Planning" if e["type"] == "generation" else "Replanification"
    for m, plan_id in e["plannings"].items():
        if e["verdicts"][m]["valide"]:
            lettre = "A" if m == "cpsat" else "B"
            choix[plan_id] = (f"{nature} du {date_lisible(e['date'])} · {e['verdicts'][m]['total']} soutenances · "
                              f"version {lettre} ({METHODES_ADMIN[m]})"
                              + (" · ★ planning de référence" if plan_id == reference else ""))
note_anciens = (f"{anciens} ancien(s) enregistrement(s) en créneaux d'1 h ne sont pas proposés ici "
                "(ils restent consultables dans « Plannings » et l'« Historique »).") if anciens else None
if not choix:
    st.info("Aucun planning valide enregistré. Générez d'abord un planning.")
    if note_anciens:
        st.caption(note_anciens)
    st.page_link("vues/planifier.py", label="Planifier les soutenances", icon=":material/calendar_month:")
    st.stop()

section("1. Planning concerné")
explicite = ss.pop("absences_preselection", None)              # planning ouvert depuis « Plannings »
if explicite in choix:
    ss.abs_plan = explicite
if "abs_plan" in ss and ss.abs_plan is not None and ss.abs_plan not in choix:
    del ss.abs_plan
# Par défaut : le planning de référence (choisi par l'administrateur), sinon aucun choix automatique.
defaut = {} if "abs_plan" in ss else {"index": list(choix).index(reference) if reference in choix else None}
plan_id = st.selectbox("Planning concerné", list(choix), format_func=choix.get, key="abs_plan",
                       placeholder="Choisissez un planning…", **defaut)
if note_anciens:
    st.caption(note_anciens)
if plan_id is None:
    st.caption("Aucun planning de référence n'est encore choisi : sélectionnez le planning concerné.")
    st.stop()
parent = operations.charger_planning(plan_id)
inst = operations.charger_instance(parent["instance_sha"])
noms = {e.id: e.nom for e in inst.enseignants}
jours = {j["id"]: j["libelle"].capitalize() for j in inst.jours}
dates_p = dates_du_planning(parent)
if dates_p:
    jours = {j: f"{lib} {date_fr(date.fromisoformat(dates_p[j]))}" for j, lib in jours.items()}

# --------------------------------------------------------------- 2. absence
section("2. Absence imprévue")
heures = operations.MODELE.heures_possibles()
c = st.columns([2, 1.6, 1, 1])
ens = c[0].selectbox("Enseignant absent", list(noms), format_func=noms.get, key="rep_ens")
jour = c[1].selectbox("Jour", list(jours), format_func=jours.get, key="rep_jour")
debut = c[2].selectbox("Heure de début", heures[:-1], index=0, key="rep_debut")
fin = c[3].selectbox("Heure de fin", heures[1:], index=len(heures) - 2, key="rep_fin")
intervalle_ok = debut < fin
if not intervalle_ok:
    st.error("L'heure de fin doit être après l'heure de début.")
st.caption("La replanification part des données de ce planning. Une indisponibilité initiale ajoutée dans "
           "« Planifier » après sa création n'y figure pas : elle n'est prise en compte qu'en générant à nouveau.")

# --------------------------------------------------------------- 3. soutenances affectées
section("3. Soutenances affectées")
touchees = operations.soutenances_touchees(parent, inst, ens, jour, debut=debut, fin=fin) if intervalle_ok else []
deja_couverte = False
if intervalle_ok:
    creneaux_abs, _, _ = operations.creneaux_absence(inst, jour, debut=debut, fin=fin)
    deja = operations.creneaux_deja_indisponibles(inst, ens, creneaux_abs)
    deja_couverte = len(deja) == len(creneaux_abs)
    st.info(f"**{noms[ens]}** absent(e) **{jours[jour].lower()} de {debut} à {fin}**.", icon=":material/event_busy:")
    if deja_couverte:
        st.warning("Cette absence est déjà prise en compte dans ce planning (indisponibilité déjà connue) : "
                   "aucune replanification n'est nécessaire.", icon=":material/info:")
    elif deja:
        st.caption(f"{len(deja)} des {len(creneaux_abs)} créneaux étaient déjà indisponibles ; seuls les autres "
                   "sont ajoutés (une indisponibilité n'est jamais appliquée deux fois).")
    if touchees:
        par_id = {d["soutenance"]: d for d in details_soutenances(inst, parent["planning"], dates_p)}
        st.dataframe(pd.DataFrame([{"Étudiant": ", ".join(par_id[s]["etudiants"]), "Intitulé": par_id[s]["intitule"],
                                    "Horaire": f"{par_id[s]['debut']}–{par_id[s]['fin']}",
                                    "Salle": par_id[s]["salle"]} for s in touchees]),
                     hide_index=True, width="stretch")
    elif not deja_couverte:
        st.caption("Cet enseignant ne siège pas pendant cette période : aucune soutenance à déplacer.")

# --------------------------------------------------------------- 4. replanification
section("4. Replanifier")
with st.expander("Paramètres avancés"):
    limite = st.slider("Temps de calcul alloué à l'optimisation globale", 1.0, 60.0, 30.0, 1.0, key="rep_limite")
existants = [e for e in operations.lister_executions("replanification")
             if e["planning_parent"] == plan_id and e["perturbation"]["enseignant"] == ens
             and e["perturbation"]["jour"] == jour
             and (e["perturbation"].get("debut"), e["perturbation"].get("fin")) == (debut, fin)]
with st.form("replanifier", border=False):
    relancer = True
    if existants:
        st.info("Cette absence a déjà été traitée pour ce planning ; le résultat est affiché ci-dessous.",
                icon=":material/info:")
        relancer = st.checkbox("Replanifier à nouveau")
    lancer = st.form_submit_button("Replanifier", type="primary", icon=":material/sync_alt:",
                                   disabled=ss.get("calcul_en_cours", False) or not intervalle_ok or deja_couverte)
if lancer and (relancer or not existants):
    ss.calcul_en_cours = True
    try:
        with st.status("Replanification avec CP-SAT et Contract Net…", expanded=True) as statut:
            rep = operations.replanifier(plan_id, ens, jour, limite, progression=st.write, debut=debut, fin=fin)
            if operations.planning_propose(rep):
                statut.update(label="Replanification réussie : nouvelle version enregistrée", state="complete",
                              expanded=False)
            else:                                              # jamais « réussi » sans planning valide
                statut.update(label="Impossible de replanifier avec cette absence", state="error", expanded=False)
        ss.replanification_affichee = rep["id"]
    finally:
        ss.calcul_en_cours = False
elif lancer:
    st.warning("Cochez « Replanifier à nouveau » pour créer une nouvelle version.")

# --------------------------------------------------------------- 5–7. résultat
rep_id = ss.get("replanification_affichee")
rep = operations.charger_execution(rep_id) if rep_id else (existants[0] if existants else None)
if rep and rep["planning_parent"] == plan_id and (rep["perturbation"]["enseignant"], rep["perturbation"]["jour"],
                                                  rep["perturbation"].get("debut"),
                                                  rep["perturbation"].get("fin")) == (ens, jour, debut, fin):
    propose = operations.planning_propose(rep)
    section("5. Soutenances déplacées")
    if propose is None:
        st.error("**Impossible de replanifier avec cette absence.** Aucun nouveau planning ne respecte toutes les "
                 "contraintes obligatoires. Le planning d'origine reste inchangé.", icon=":material/event_busy:")
        explication(operations.expliquer_impossibilite(rep))
        st.caption("Pistes : choisir une absence plus courte ou un autre jour ; si une préférence stricte est en "
                   "cause, la revoir avec l'enseignant (page « Planifier les soutenances »), puis régénérer. "
                   "L'application ne relâche jamais seule une contrainte obligatoire.")
        with st.expander("Détails techniques"):
            st.caption("CP-SAT : " + str(rep["verdicts"]["cpsat"].get("statut_solveur") or "—")
                       + f" · Contract Net : {rep['verdicts']['contract_net']['placees']} / "
                       f"{rep['verdicts']['contract_net']['total']} soutenances placées")
            for raison in rep.get("diagnostic") or []:
                st.caption(f"• {raison}")
    else:
        enfant = operations.charger_planning(rep["plannings"][propose])
        inst_e = operations.charger_instance(enfant["instance_sha"])
        v = rep["verdicts"][propose]
        dates_e = dates_du_planning(enfant)
        deplacees = enfant["replanification"]["deplacees"]
        st.success(f"**Nouveau planning valide** — {v['nb_deplacees']} soutenance(s) déplacée(s), "
                   "absence respectée (contrôle indépendant).", icon=":material/verified:")
        if deplacees:
            # Même identité (S0xx) avant/après ; date, heures et intitulé recalculés depuis le NOUVEAU créneau.
            avant = {d["soutenance"]: d for d in details_soutenances(inst, parent["planning"], dates_p)}
            apres = {d["soutenance"]: d for d in details_soutenances(inst_e, enfant["planning"], dates_e)}

            def moment(d):
                jour_d = f"{d['jour_semaine']} {date_fr(date.fromisoformat(d['date']))}" if d["date"] \
                    else d["jour_semaine"]
                return f"{jour_d} {d['debut']}–{d['fin']}"
            st.dataframe(pd.DataFrame([{"Étudiant": ", ".join(apres[s]["etudiants"]),
                                        "Ancien créneau": moment(avant[s]), "Nouveau créneau": moment(apres[s]),
                                        "Nouvel intitulé": apres[s]["intitule"], "Salle": apres[s]["salle"]}
                                       for s in deplacees]),
                         hide_index=True, width="stretch")
        else:
            st.caption("Aucune soutenance n'a eu besoin d'être déplacée.")
        with st.container(border=True):
            st.caption(f"Nouvelle version proposée : {METHODES_ADMIN[propose]}.")
            vue_planning(inst_e, enfant["planning"], f"rep_{enfant['id']}", deplacees=frozenset(deplacees),
                         dates=dates_e)

    section("6. Comparer les résultats")
    comparaison_methodes(rep, propose)

    section("7. Nouvelle version")
    st.caption("Les deux nouvelles versions sont enregistrées dans « Plannings » ; le planning d'origine n'est "
               "pas modifié.")
    if propose:
        enfant_id = rep["plannings"][propose]
        b = st.columns([1.4, 1.4, 2], vertical_alignment="center")
        if operations.planning_reference() == enfant_id:
            b[0].success("Planning de référence", icon=":material/star:")
        elif b[0].button("Définir comme planning de référence", key=f"ref_{enfant_id}", type="primary",
                         icon=":material/star:"):
            operations.definir_reference(enfant_id)
            st.toast("Nouvelle version définie comme planning de référence.")
            st.rerun()
        if b[1].button("Voir toutes les versions", key=f"versions_{rep['id']}", icon=":material/account_tree:"):
            ss.plannings_selection = enfant_id
            st.switch_page("vues/plannings.py")
