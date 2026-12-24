"""Planifier les soutenances : données → indisponibilités initiales → préférences → génération → résultat."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from planif import operations, variantes  # noqa: E402
from planif.generateur import TAILLES  # noqa: E402
from ui import preferences_avancees  # noqa: E402
from ui.conflits import assistant_conflits  # noqa: E402
from datetime import date  # noqa: E402

from planif.dates import date_fr, dates_session, jour_semaine, premier_jour_ouvre, prochain_lundi  # noqa: E402
from ui.composants import (METHODES_ADMIN, date_lisible, dates_du_planning, entete,  # noqa: E402
                           periode_session, section, vue_planning)
from ui.etat import TAILLES_ORDRE, instance, instance_courante  # noqa: E402

entete("Planification", "Planifier les soutenances",
       "Préparez les données, déclarez les indisponibilités connues, validez les préférences, puis générez.")
ss = st.session_state
taille_c, graine_c = instance_courante()

# =============================================================== 1. données
section("1. Préparer les données")
c = st.columns([1.4, 1.4, 1.6])
taille = c[0].selectbox("Nombre de soutenances", TAILLES_ORDRE, index=TAILLES_ORDRE.index(taille_c),
                        key="plan_taille", format_func=lambda t: f"{TAILLES[t]['soutenances']} soutenances")
date_choisie = c[1].date_input("Premier jour des soutenances", value=prochain_lundi(), key="plan_date",
                               format="DD/MM/YYYY",
                               help="Les jours suivants sont les jours ouvrés suivants (samedi et dimanche sautés).")
date_debut = premier_jour_ouvre(date_choisie)                   # samedi / dimanche → lundi suivant
with st.expander("Paramètres avancés"):
    a = st.columns(2)
    graine = int(a[0].number_input("Graine des données fictives", min_value=0, value=int(graine_c), step=1,
                                   key="plan_graine", help="Même graine = mêmes données."))
    limite = a[1].slider("Temps de calcul alloué à l'optimisation globale", 1.0, 60.0, 30.0, 1.0, key="plan_limite",
                         help="30 = valeur des expériences du PFA (environ 25 s pour 60 soutenances).")
ss.instance_courante = (taille, graine)
inst, prefs_gen = instance(taille, graine, date_debut)          # données DATÉES : noms de jours réels
aj = operations.ajustements(taille, graine)
inst = operations.appliquer_ajustements(inst, aj)               # ajustements validés (copie des données)
noms = {e.id: e.nom for e in inst.enseignants}
try:
    dates = dates_session(inst, date_debut)
    if date_debut != date_choisie:
        c[2].info(f"Vous avez choisi le {jour_semaine(date_choisie).lower()} {date_fr(date_choisie)} : la session "
                  f"commence le {jour_semaine(date_debut).lower()} {date_fr(date_debut)} (prochain jour ouvré).",
                  icon=":material/event:")
    c[2].caption("Session " + periode_session(dates) + f" ({len(dates)} jours ouvrés). Les jours fériés ne sont "
                 "pas exclus automatiquement : tenez-en compte en choisissant la date.")
except ValueError as err:
    dates = None
    c[2].error(str(err))

m = st.columns(4)
m[0].metric("Soutenances", len(inst.soutenances))
m[1].metric("Enseignants", len(inst.enseignants))
m[2].metric("Salles", len(inst.salles))
m[3].metric("Jours", len(inst.jours))
with st.expander("Voir les soutenances, les enseignants et les salles"):
    o = st.tabs(["Soutenances", "Enseignants", "Salles"])
    o[0].dataframe(pd.DataFrame([{"Étudiant": s.etudiant, "Sujet": s.titre, "Encadrant": noms[s.encadrant],
                                  "Jury": ", ".join(noms[x] for x in s.jury)} for s in inst.soutenances]),
                   hide_index=True, width="stretch", height=360)
    cren = {c.id: c for c in inst.creneaux}

    def lisible(ids):
        par = {}
        for i in sorted(ids, key=lambda x: (cren[x].jour, cren[x].index)):
            par.setdefault(cren[i].jour, []).append(cren[i])
        return " ; ".join(f"{cs[0].jour_libelle} {cs[0].debut}–{cs[-1].fin}" for j, cs in par.items()) or "—"

    o[1].dataframe(pd.DataFrame([{"Enseignant": e.nom, "Jurys": sum(e.id in s.jury for s in inst.soutenances),
                                  "Indisponibilités connues": lisible(e.indisponibilites)} for e in inst.enseignants]),
                   hide_index=True, width="stretch", height=360)
    o[2].dataframe(pd.DataFrame([{"Salle": r.nom} for r in inst.salles]), hide_index=True, width="stretch")

# =============================================================== 2. indisponibilités initiales
section("2. Indisponibilités connues avant la génération")
jours = {j["id"]: j["libelle"].capitalize() for j in inst.jours}
if dates:
    jours = {j: f"{lib} {date_fr(date.fromisoformat(dates[j]))}" for j, lib in jours.items()}
heures = operations.MODELE.heures_possibles()
with st.form("indisponibilite", clear_on_submit=False, border=True):
    f = st.columns([2, 1.2, 1, 1, 1.6], vertical_alignment="bottom")
    ens = f[0].selectbox("Enseignant", list(noms), format_func=noms.get, key="ind_ens")
    jour = f[1].selectbox("Jour", list(jours), format_func=jours.get, key="ind_jour")
    debut = f[2].selectbox("Heure de début", heures[:-1], index=0, key="ind_debut")
    fin = f[3].selectbox("Heure de fin", heures[1:], index=len(heures) - 2, key="ind_fin")
    ajouter = f[4].form_submit_button("Ajouter l'indisponibilité", icon=":material/event_busy:", width="stretch")
st.caption("Soutenances de 30 min, de 08:30 à 11:30 et de 14:00 à 17:00. Tout créneau qui chevauche "
           "l'indisponibilité est interdit pour cet enseignant. Une absence qui survient **après** la création "
           "d'un planning se déclare dans « Absences imprévues ».")
if ajouter:
    try:
        operations.ajouter_indisponibilite_initiale(taille, graine, inst, ens, jour, debut=debut, fin=fin,
                                                    date_jour=(dates or {}).get(jour))
        st.toast("Indisponibilité enregistrée : elle sera respectée à la prochaine génération.")
        st.rerun()
    except ValueError as err:
        st.error(f"Indisponibilité non enregistrée : {err}")

# Indisponibilités rattachées à leur DATE : si la date de début change, elles restent sur le même jour réel.
indispos, hors_session = operations.indisponibilites_session(taille, graine, inst, dates)
for a in hors_session:
    jour_hors = (f"{jour_semaine(date.fromisoformat(a['date_jour'])).lower()} "
                 f"{date_fr(date.fromisoformat(a['date_jour']))}") if a.get("date_jour") else a["jour"]
    st.warning(f"Indisponibilité de **{noms.get(a['enseignant'], a['enseignant'])}** le {jour_hors} "
               f"({a.get('debut')}–{a.get('fin')}) : en dehors de la session choisie, elle n'est pas appliquée "
               "(elle reste enregistrée).", icon=":material/event_busy:")
if indispos:
    for a in indispos:
        ligne = st.columns([4, 1], vertical_alignment="center")
        plage = f"{a['debut']}–{a['fin']}" if a.get("debut") else operations.PERIODES[a["periode"]].lower()
        ligne[0].markdown(f":material/event_busy: **{noms[a['enseignant']]}** — {jours[a['jour']]}, {plage} "
                          f"({len(a['creneaux'])} créneau(x) bloqué(s))")
        if ligne[1].button("Supprimer", key=f"suppr_{a['id']}", icon=":material/delete:"):
            operations.supprimer_indisponibilite_initiale(taille, graine, a["id"])
            st.rerun()
else:
    st.caption("Aucune indisponibilité déclarée pour ces données.")

# =============================================================== 3. préférences
section("3. Préférences des enseignants")
prefs, resume = operations.preferences_autorisees(taille, graine, inst, prefs_gen)
st.caption(f"{resume['preferences']} préférence(s) prise(s) en compte"
           + (f" · {resume['saisies_en_attente']} en attente de votre validation" if resume["saisies_en_attente"]
              else "") + ". Seules les préférences validées sont utilisées.")
if st.toggle("Consulter et gérer les préférences", key="plan_prefs_avancees"):
    with st.container(border=True):
        preferences_avancees.section(taille, graine, inst, prefs_gen)
    prefs, resume = operations.preferences_autorisees(taille, graine, inst, prefs_gen)

# Ajustements validés (assistant de résolution des conflits) : consultation et annulation tracée.
ajustements_valides = variantes.lister_ajustements(taille, graine)
if ajustements_valides:
    en_vigueur = sum(a["en_vigueur"] for a in ajustements_valides)
    with st.expander(f"Ajustements validés ({en_vigueur} en vigueur, {len(ajustements_valides) - en_vigueur} annulé(s))"):
        st.caption("Modifications acceptées après test d'une variante. Les annuler ne régénère aucun planning : "
                   "générez à nouveau ensuite si nécessaire.")
        for a in ajustements_valides:
            v = a["variante"]
            with st.container(border=True):
                st.markdown(("" if a["en_vigueur"] else "~~") + " ".join(v["differences"])
                            + ("" if a["en_vigueur"] else "~~"))
                st.caption(f"Validé le {date_lisible(v['date'])} — confirmation : {v['confirmation']}")
                if not a["en_vigueur"]:
                    st.caption(f"Annulé le {date_lisible(a['annulation']['date'])} — "
                               f"{a['annulation']['confirmation']}")
                elif a["blocage"]:
                    st.warning(f"Annulation impossible pour l'instant : {a['blocage']}", icon=":material/lock:")
                else:
                    with st.form(f"annuler_{v['id']}", border=False):
                        motif = st.text_input("Motif et confirmation de l'annulation", key=f"motif_{v['id']}")
                        if st.form_submit_button("Annuler cet ajustement", icon=":material/undo:"):
                            try:
                                variantes.annuler(v["id"], motif)
                                st.toast("Ajustement annulé (tracé). Aucun planning n'a été régénéré.")
                                st.rerun()
                            except ValueError as err:
                                st.error(str(err))

# =============================================================== 4. génération
section("4. Générer le planning")
st.caption(f"{len(inst.soutenances)} soutenances · {len(indispos)} indisponibilité(s) initiale(s) · "
           f"{resume['preferences']} préférence(s). Les deux méthodes (CP-SAT et Contract Net) sont lancées."
           + (f" {resume['saisies_en_attente']} préférence(s) en attente de validation ne seront pas utilisées."
              if resume["saisies_en_attente"] else ""))
sig = operations.signature_generation(taille, graine, prefs, limite, indispos, date_debut if dates else None,
                                      operations.ajustements_effectifs(aj))
deja = operations.execution_existante(sig)
with st.form("generer", border=False):
    relancer = True
    if deja:
        st.info("Un planning a déjà été généré avec ces mêmes données ; il est affiché ci-dessous.",
                icon=":material/info:")
        relancer = st.checkbox("Générer à nouveau")
    lancer = st.form_submit_button("Générer le planning", type="primary", icon=":material/calendar_month:",
                                   disabled=ss.get("calcul_en_cours", False) or dates is None)
if lancer and (relancer or not deja):
    ss.calcul_en_cours = True
    try:
        with st.status("Génération du planning…", expanded=True) as statut:
            exe = operations.creer_execution(taille, graine, prefs, resume, limite, progression=st.write,
                                             indisponibilites_initiales=indispos, date_debut=date_debut)
            if operations.planning_propose(exe):
                statut.update(label="Planning généré avec succès", state="complete", expanded=False)
            else:                                              # jamais « réussi » sans planning valide
                statut.update(label="Impossible de générer un planning valide avec les contraintes actuelles",
                              state="error", expanded=False)
        ss.execution_affichee = exe["id"]
    finally:
        ss.calcul_en_cours = False
elif lancer:
    st.warning("Cochez « Générer à nouveau » pour créer un nouveau planning.")

# =============================================================== 4. résultat
exe_id = ss.get("execution_affichee")
exe = operations.charger_execution(exe_id) if exe_id else deja
if exe and (exe["taille"], exe["graine"]) == (taille, graine):
    section("5. Résultat")
    propose = operations.planning_propose(exe)
    inst_exe = operations.charger_instance(exe["instance_sha"])
    if propose is None:
        st.error("**Impossible de générer un planning valide avec les contraintes actuelles.** Aucun planning "
                 "n'est proposé : un planning non valide ne doit pas être utilisé.", icon=":material/event_busy:")
        assistant_conflits(taille, graine, exe, a_jour=exe.get("signature") == sig,
                           date_debut=date_debut if dates else None, limite=limite)
        with st.expander("Détails techniques"):
            st.caption(f"CP-SAT : {exe['verdicts']['cpsat'].get('statut_solveur') or '—'} · Contract Net : "
                       f"{exe['verdicts']['contract_net']['placees']} / {exe['verdicts']['contract_net']['total']} "
                       "soutenances placées")
            for raison in exe.get("diagnostic") or []:
                st.caption(f"• {raison}")
    else:
        v = exe["verdicts"][propose]
        plan = operations.charger_planning(exe["plannings"][propose])
        with st.container(border=True):
            h = st.columns([3, 2], vertical_alignment="center")
            h[0].success(f"**Planning généré avec succès** — {v['placees']} soutenances planifiées, toutes les "
                         "indisponibilités et contraintes respectées (contrôle indépendant).",
                         icon=":material/verified:")
            h[1].caption(f"Version proposée : {METHODES_ADMIN[propose]} (la meilleure des deux méthodes).")
            if dates_du_planning(plan):
                st.caption("Session " + periode_session(dates_du_planning(plan)) + ".")
            vue_planning(inst_exe, plan["planning"], f"plan_{exe['id']}", dates=dates_du_planning(plan))
        a = st.columns([1.3, 1.3, 2], vertical_alignment="center")
        if operations.planning_reference() == plan["id"]:
            a[0].success("Planning de référence", icon=":material/star:")
        elif a[0].button("Définir comme planning de référence", key=f"ref_{plan['id']}", type="primary",
                         icon=":material/star:"):
            operations.definir_reference(plan["id"])
            st.toast("Planning de référence enregistré.")
            st.rerun()
        if a[1].button("Comparer les méthodes et versions", key=f"voir_{exe['id']}", icon=":material/compare:"):
            ss.plannings_selection = plan["id"]
            st.switch_page("vues/plannings.py")
