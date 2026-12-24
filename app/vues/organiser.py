"""Organiser les soutenances : parcours en 5 étapes (soutenances → dates → disponibilités → préférences →
génération). Les fonctions avancées (préférences en texte libre, corrections, ajustements, paramètres de calcul)
restent disponibles dans des sections repliées ; les détails des méthodes ne sont pas affichés ici."""

import sys
from datetime import date, timedelta
from pathlib import Path

for _p in (Path(__file__).resolve().parents[1], Path(__file__).resolve().parents[2]):  # app/ et racine
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from planif import operations, variantes  # noqa: E402
from planif.dates import (date_fr, dates_session, jours_ouvres, jour_semaine, premier_jour_ouvre,  # noqa: E402
                          prochain_lundi, valider_dates_choisies)
from planif.generateur import TAILLES  # noqa: E402
from ui import preferences_avancees  # noqa: E402
from ui.barre import barre_haut, date_courte, periode  # noqa: E402
from ui.composants import date_lisible, libelle_preference  # noqa: E402
from ui.conflits import assistant_conflits  # noqa: E402
from ui.etat import TAILLES_ORDRE, instance, instance_courante  # noqa: E402

ss = st.session_state
barre_haut("Organiser les soutenances", "Préparez la session en cinq étapes, puis générez le planning.")
taille_c, graine_c = instance_courante()

ETAPES = {1: "Soutenances", 2: "Dates", 3: "Disponibilités", 4: "Préférences", 5: "Générer"}
ss.setdefault("org_etape", 1)


def aller(n: int) -> None:
    ss.org_etape = n


st.segmented_control("Étapes", list(ETAPES), format_func=lambda k: f"{k}. {ETAPES[k]}", key="org_etape",
                     required=True, label_visibility="collapsed")
etape = ss.org_etape

# --------------------------------------------------------------- paramètres communs (toujours calculés)
ss.setdefault("org_taille", taille_c)
taille = ss.org_taille
with st.sidebar.expander("Paramètres avancés", icon=":material/tune:"):
    graine = int(st.number_input("Jeu de données fictives (graine)", min_value=0, value=int(graine_c), step=1,
                                 key="org_graine", help="Même numéro = mêmes enseignants, jurys et indisponibilités."))
    limite = st.slider("Temps de calcul alloué", 1.0, 60.0, 30.0, 1.0, key="org_limite",
                       help="30 convient à 60 soutenances (environ 25 s).")
ss.instance_courante = (taille, graine)
base = TAILLES[taille]["jours"]
if "org_dates" not in ss or ss.get("org_dates_taille") != taille:
    ss.org_dates = jours_ouvres(prochain_lundi(), base)          # proposition modifiable
    ss.org_dates_taille = taille
choisies = tuple(sorted(ss.org_dates))

erreur_dates = None
try:
    choisies = valider_dates_choisies(choisies)
    inst, prefs_gen = instance(taille, graine, choisies)
    aj = operations.ajustements(taille, graine)
    inst = operations.appliquer_ajustements(inst, aj)
    dates = dates_session(inst, choisies)
except ValueError as err:
    erreur_dates = str(err)
    inst, prefs_gen = instance(taille, graine)
    aj = operations.ajustements(taille, graine)
    dates = None
noms = {e.id: e.nom for e in inst.enseignants}
indispos, hors_session = operations.indisponibilites_session(taille, graine, inst, dates)


def navigation_etapes(precedent: bool = True, suivant: bool = True) -> None:
    b = st.container(horizontal=True, horizontal_alignment="right")
    if precedent and etape > 1:
        b.button("Précédent", icon=":material/arrow_back:", on_click=aller, args=(etape - 1,), key=f"prec_{etape}")
    if suivant and etape < 5:
        b.button("Suivant", type="primary", icon=":material/arrow_forward:", on_click=aller, args=(etape + 1,),
                 key=f"suiv_{etape}")


# =============================================================== 1. soutenances
if etape == 1:
    st.subheader("Nombre de soutenances")
    st.selectbox("Nombre de soutenances à organiser", TAILLES_ORDRE, key="org_taille",
                 format_func=lambda t: f"{TAILLES[t]['soutenances']} soutenances")
    cfg = TAILLES[ss.org_taille]
    st.write(f"{cfg['soutenances']} soutenances · {cfg['enseignants']} enseignants · {cfg['salles']} salles · "
             f"{cfg['jours']} dates proposées par défaut.")
    with st.expander("Voir les soutenances, les enseignants et les salles"):
        o = st.tabs(["Soutenances", "Enseignants", "Salles"])
        o[0].dataframe(pd.DataFrame([{"Étudiant": s.etudiant, "Sujet": s.titre, "Encadrant": noms[s.encadrant],
                                      "Jury": ", ".join(noms[x] for x in s.jury)} for s in inst.soutenances]),
                       hide_index=True, width="stretch", height=320)
        o[1].dataframe(pd.DataFrame([{"Enseignant": e.nom, "Soutenances (jury)": sum(e.id in s.jury
                                                                                     for s in inst.soutenances)}
                                     for e in inst.enseignants]), hide_index=True, width="stretch", height=320)
        o[2].dataframe(pd.DataFrame([{"Salle": r.nom} for r in inst.salles]), hide_index=True, width="stretch")
    navigation_etapes()

# =============================================================== 2. dates
elif etape == 2:
    st.subheader("Dates des soutenances")
    st.caption("Ajoutez ou retirez librement des dates (jusqu'à 5, non consécutives possibles, un jour de chaque nom). "
               "Les samedis et dimanches ne sont pas proposés. Les jours fériés ne sont pas exclus "
               "automatiquement : vérifiez-les.")
    g, d = st.columns([1, 1.4], gap="large")
    with g:
        with st.form("ajout_date", border=True):
            jour = st.date_input("Date à ajouter", value=premier_jour_ouvre(max(choisies) + timedelta(days=1))
                                 if choisies else prochain_lundi(), format="DD/MM/YYYY", key="org_date_ajout")
            if st.form_submit_button("Ajouter cette date", icon=":material/add:"):
                try:
                    ss.org_dates = list(valider_dates_choisies(list(choisies) + [jour]))
                    st.rerun()
                except ValueError as err:
                    st.error(str(err))
    with d:
        st.markdown(f"**Dates retenues** ({len(choisies)})")
        for x in choisies:
            ligne = st.columns([4, 1], vertical_alignment="center")
            ligne[0].write(f"{jour_semaine(x)} {date_fr(x)}")
            if ligne[1].button("Retirer", key=f"retirer_{x.isoformat()}", icon=":material/close:",
                               disabled=len(choisies) <= 1):
                ss.org_dates = [y for y in choisies if y != x]
                st.rerun()
    if erreur_dates:
        st.error(erreur_dates)
    else:
        cap = operations.capacite_session(inst, dates, indispos)
        st.markdown("**Capacité par date**")
        st.dataframe(pd.DataFrame([{
            "Date": date_courte(x["date"]), "Places (créneaux × salles)": x["places"],
            "Enseignants absents toute la journée": ", ".join(x["journee_complete"]) or "—",
            "Absents une partie de la journée": len(x["absents"]) - len(x["journee_complete"])}
            for x in cap["par_jour"]]), hide_index=True, width="stretch")
        if cap["suffisant"]:
            st.success(f"{cap['places']} places pour {cap['soutenances']} soutenances : les dates choisies "
                       "suffisent a priori (la génération le confirmera).", icon=":material/check_circle:")
        else:
            st.warning("Dates insuffisantes :\n\n" + "\n".join(f"- {p}" for p in cap["problemes"]),
                       icon=":material/warning:")
        if len(inst.jours) > len(choisies):
            st.info(f"Un jour validé auparavant s'ajoute à ces dates : {date_courte(dates[inst.jours[-1]['id']])}.",
                    icon=":material/info:")
    navigation_etapes()

# =============================================================== 3. disponibilités
elif etape == 3:
    st.subheader("Indisponibilités des enseignants")
    st.caption("Indisponibilités connues avant la génération : elles seront toujours respectées. Une absence qui "
               "survient après se déclare dans « Planning et modifications ».")
    if dates is None:
        st.error("Choisissez d'abord des dates valides (étape 2).")
    else:
        jours = {j["id"]: date_courte(dates[j["id"]]) for j in inst.jours}
        heures = operations.MODELE.heures_possibles()
        with st.form("indisponibilite", border=True):
            f = st.columns([2, 1.6, 1, 1, 1.6], vertical_alignment="bottom")
            ens = f[0].selectbox("Enseignant", list(noms), format_func=noms.get, key="org_ind_ens")
            jour = f[1].selectbox("Date", list(jours), format_func=jours.get, key="org_ind_jour")
            debut = f[2].selectbox("De", heures[:-1], index=0, key="org_ind_debut")
            fin = f[3].selectbox("À", heures[1:], index=len(heures) - 2, key="org_ind_fin")
            if f[4].form_submit_button("Ajouter", icon=":material/event_busy:", width="stretch"):
                try:
                    operations.ajouter_indisponibilite_initiale(taille, graine, inst, ens, jour, debut=debut, fin=fin,
                                                                date_jour=dates.get(jour))
                    st.toast("Indisponibilité enregistrée.")
                    st.rerun()
                except ValueError as err:
                    st.error(f"Indisponibilité non enregistrée : {err}")
        for a in hors_session:
            st.warning(f"{noms.get(a['enseignant'], a['enseignant'])} : indisponibilité du "
                       f"{date_courte(a.get('date_jour')) if a.get('date_jour') else a['jour']} en dehors des dates "
                       "choisies, non appliquée (elle reste enregistrée).", icon=":material/event_busy:")
        if not indispos:
            st.caption("Aucune indisponibilité déclarée.")
        for a in indispos:
            ligne = st.columns([5, 1], vertical_alignment="center")
            ligne[0].markdown(f":material/event_busy: **{noms[a['enseignant']]}** — {jours[a['jour']]}, "
                              f"{a['debut']}–{a['fin']}")
            if ligne[1].button("Supprimer", key=f"org_suppr_{a['id']}", icon=":material/delete:"):
                operations.supprimer_indisponibilite_initiale(taille, graine, a["id"])
                st.rerun()
    navigation_etapes()

# =============================================================== 4. préférences
elif etape == 4:
    st.subheader("Préférences des enseignants")
    prefs, resume = operations.preferences_autorisees(taille, graine, inst, prefs_gen)
    st.write(f"{resume['preferences']} préférence(s) validée(s) prise(s) en compte"
             + (f" · **{resume['saisies_en_attente']} en attente** de votre validation (non utilisées)"
                if resume["saisies_en_attente"] else "") + ".")
    st.dataframe(pd.DataFrame([{"Enseignant": noms.get(p.enseignant, p.enseignant),
                                "Préférence": libelle_preference(p, inst),
                                "Nature": "Obligatoire" if p.dure else "Souhait"} for p in prefs]),
                 hide_index=True, width="stretch", height=min(40 + 35 * max(len(prefs), 1), 320))
    with st.expander("Gérer les préférences (avancé) : saisie en texte libre, validation, corrections",
                     icon=":material/rule:"):
        preferences_avancees.section(taille, graine, inst, prefs_gen)
    ajustements_valides = variantes.lister_ajustements(taille, graine)
    if ajustements_valides:
        en_vigueur = sum(a["en_vigueur"] for a in ajustements_valides)
        with st.expander(f"Ajustements validés ({en_vigueur} en vigueur)", icon=":material/tune:"):
            for a in ajustements_valides:
                v = a["variante"]
                st.markdown(("" if a["en_vigueur"] else "~~") + " ".join(v["differences"])
                            + ("" if a["en_vigueur"] else "~~"))
                st.caption(f"Validé le {date_lisible(v['date'])} — confirmation : {v['confirmation']}")
                if a["en_vigueur"] and not a["blocage"]:
                    with st.form(f"org_annuler_{v['id']}", border=False):
                        motif = st.text_input("Motif de l'annulation", key=f"org_motif_{v['id']}")
                        if st.form_submit_button("Annuler cet ajustement", icon=":material/undo:"):
                            try:
                                variantes.annuler(v["id"], motif)
                                st.rerun()
                            except ValueError as err:
                                st.error(str(err))
                elif a["blocage"]:
                    st.caption(f"Annulation impossible pour l'instant : {a['blocage']}")
    navigation_etapes()

# =============================================================== 5. générer
else:
    st.subheader("Générer le planning")
    prefs, resume = operations.preferences_autorisees(taille, graine, inst, prefs_gen)
    if dates is None:
        st.error("Choisissez d'abord des dates valides (étape 2).")
        st.stop()
    st.write(f"**{len(inst.soutenances)} soutenances** · {periode(dates)} · {len(indispos)} indisponibilité(s) · "
             f"{resume['preferences']} préférence(s) validée(s).")
    cap = operations.capacite_session(inst, dates, indispos)
    if not cap["suffisant"]:
        st.warning("Les dates semblent insuffisantes : " + " ".join(cap["problemes"][:2]), icon=":material/warning:")
    sig = operations.signature_generation(taille, graine, prefs, limite, indispos, choisies,
                                          operations.ajustements_effectifs(aj))
    deja = operations.execution_existante(sig)
    with st.form("org_generer", border=False):
        relancer = True
        if deja:
            st.info("Un planning a déjà été généré avec exactement ces données : il est affiché ci-dessous.",
                    icon=":material/info:")
            relancer = st.checkbox("Générer à nouveau")
        lancer = st.form_submit_button("Générer le planning", type="primary", icon=":material/calendar_month:",
                                       disabled=ss.get("calcul_en_cours", False))
    if lancer and (relancer or not deja):
        ss.calcul_en_cours = True
        try:
            with st.status("Génération du planning…", expanded=True) as statut:
                statut.write("Recherche du meilleur planning et contrôle indépendant…")
                exe = operations.creer_execution(taille, graine, prefs, resume, limite,
                                                 indisponibilites_initiales=indispos, date_debut=choisies)
                ok = operations.planning_propose(exe)
                statut.update(label="Planning généré" if ok else "Aucun planning valide n'a pu être généré",
                              state="complete" if ok else "error", expanded=False)
            ss.org_execution = exe["id"]
        finally:
            ss.calcul_en_cours = False
    elif lancer:
        st.warning("Cochez « Générer à nouveau » pour créer un nouveau planning.")

    exe_id = ss.get("org_execution")
    exe = operations.charger_execution(exe_id) if exe_id else deja
    if exe and (exe["taille"], exe["graine"]) == (taille, graine):
        propose = operations.planning_propose(exe)
        if propose is None:
            st.error("**Impossible de générer un planning valide avec ces contraintes.** Aucun planning n'est "
                     "proposé. Les pistes ci-dessous expliquent ce qui bloque.", icon=":material/event_busy:")
            assistant_conflits(taille, graine, exe, a_jour=exe.get("signature") == sig, date_debut=choisies,
                               limite=limite)
        else:
            plan = operations.charger_planning(exe["plannings"][propose])
            with st.container(border=True):
                st.success(f"**Planning valide** — {exe['verdicts'][propose]['placees']} soutenances planifiées "
                           f"{periode(plan['calendrier']['dates'] if plan.get('calendrier') else None)}, toutes les "
                           "indisponibilités et contraintes respectées (contrôle indépendant).",
                           icon=":material/verified:")
                b = st.container(horizontal=True)
                if operations.planning_reference() == plan["id"]:
                    b.badge("Planning utilisé", color="green", icon=":material/check:")
                elif b.button("Utiliser ce planning", type="primary", icon=":material/check:", key="org_utiliser"):
                    operations.definir_reference(plan["id"])
                    st.toast("Ce planning est maintenant le planning utilisé.")
                    st.rerun()
                if b.button("Ouvrir le planning", icon=":material/calendar_month:", key="org_ouvrir"):
                    ss.plannings_selection = plan["id"]
                    st.switch_page("vues/planning.py")
    navigation_etapes(suivant=False)
