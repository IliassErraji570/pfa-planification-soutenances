"""Planification : session → données → disponibilités et préférences → génération → calendrier.

Les deux méthodes (CP-SAT, Contract Net) reçoivent exactement les mêmes données ; chaque planning est contrôlé par
le vérificateur indépendant. Le calendrier permet de consulter et de modifier (glisser-déposer ou clic), chaque
modification étant vérifiée puis enregistrée comme nouvelle version.
"""

import sys
from datetime import timedelta
from pathlib import Path

for _p in (Path(__file__).resolve().parents[1], Path(__file__).resolve().parents[2]):  # app/ et racine
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from planif import modifications, operations  # noqa: E402
from planif.dates import (dates_session, jours_ouvres, jour_semaine, date_fr, premier_jour_ouvre,  # noqa: E402
                          prochain_lundi, valider_dates_choisies)
from planif.generateur import TAILLES  # noqa: E402
from planif.modele import preferences_depuis_dict  # noqa: E402
from ui import calendrier_edit as cal  # noqa: E402
from ui import preferences_avancees, preferences_simples  # noqa: E402
from ui.barre import date_courte, periode  # noqa: E402
from ui.composants import pourcent, tableau_soutenances  # noqa: E402
from ui.conflits import assistant_conflits  # noqa: E402
from ui.design import METHODES  # noqa: E402
from ui.etat import TAILLES_ORDRE, instance, instance_courante  # noqa: E402

ss = st.session_state
ETAPES = {1: "Session", 2: "Données", 3: "Disponibilités et préférences", 4: "Générer", 5: "Calendrier"}
ss.setdefault("pf_etape", 1)
if ss.get("pf_aller"):                                          # changement d'étape demandé après un calcul
    ss.pf_etape = ss.pop("pf_aller")


def aller(n: int) -> None:
    ss.pf_etape = n


st.title("Planification")
st.segmented_control("Étapes", list(ETAPES), format_func=lambda k: f"{k}. {ETAPES[k]}", key="pf_etape",
                     required=True, label_visibility="collapsed")
num = ss.pf_etape

# --------------------------------------------------------------- contexte commun
taille_c, graine_c = instance_courante()
cfg = ss.setdefault("pf_cfg", {"taille": taille_c, "graine": int(graine_c), "limite": 30.0})
taille, graine, limite = cfg["taille"], cfg["graine"], cfg["limite"]
ss.instance_courante = (taille, graine)
if ss.get("pf_dates_taille") != taille or "pf_dates" not in ss:
    ss.pf_dates = jours_ouvres(prochain_lundi(), TAILLES[taille]["jours"])
    ss.pf_dates_taille = taille
choisies = tuple(sorted(ss.pf_dates))
erreur_dates = None
try:
    choisies = valider_dates_choisies(choisies)
    inst_base, prefs_gen = instance(taille, graine, choisies)
    aj = operations.ajustements(taille, graine)
    inst = operations.appliquer_ajustements(inst_base, aj)
    dates = dates_session(inst, choisies)
except ValueError as err:
    erreur_dates = str(err)
    inst_base, prefs_gen = instance(taille, graine)
    aj = operations.ajustements(taille, graine)
    inst = operations.appliquer_ajustements(inst_base, aj)
    dates = None
noms = {e.id: e.nom for e in inst.enseignants}
indispos, hors_session = operations.indisponibilites_session(taille, graine, inst, dates)
prefs, resume = operations.preferences_autorisees(taille, graine, inst, prefs_gen)


def suivant(libelle: str = "Suivant") -> None:
    b = st.container(horizontal=True, horizontal_alignment="right")
    if num > 1:
        b.button("Précédent", on_click=aller, args=(num - 1,), key=f"pf_prec_{num}")
    if num < 5:
        b.button(libelle, type="primary", icon=":material/arrow_forward:", on_click=aller, args=(num + 1,),
                 key=f"pf_suiv_{num}")


def derniere_version(pid: str) -> str:
    """Version la plus récente issue de ce planning (modifications, replanifications)."""
    while True:
        suite = operations.enfants(pid)
        if not suite:
            return pid
        pid = max(suite, key=lambda p: p["id"].split("-", 1)[1])["id"]


# =============================================================== 1. session
if num == 1:
    g, d = st.columns([1, 1.25], gap="large")
    with g:
        st.subheader("Nombre de soutenances")
        choix = st.radio("Taille", TAILLES_ORDRE, index=TAILLES_ORDRE.index(taille), key="pf_taille_w",
                         label_visibility="collapsed",
                         format_func=lambda t: f"{TAILLES[t]['soutenances']} soutenances")
        if choix != taille:
            cfg["taille"] = choix
            st.rerun()
        with st.expander("Options avancées", icon=":material/tune:"):
            n = st.number_input("Jeu de données fictives (graine aléatoire)", min_value=0, value=graine, step=1,
                                key="pf_graine_w")
            lim = st.slider("Temps de calcul maximal (CP-SAT)", 1.0, 60.0, float(limite), 1.0, key="pf_limite_w")
            if int(n) != graine or lim != limite:
                cfg["graine"], cfg["limite"] = int(n), lim
                st.rerun()
    with d:
        st.subheader("Dates")
        lignes = st.container(horizontal=True)
        for x in choisies:
            if lignes.button(f"{jour_semaine(x)[:3]}. {date_fr(x)}", key=f"pf_retirer_{x.isoformat()}",
                             icon=":material/close:", disabled=len(choisies) <= 1, help="Retirer"):
                ss.pf_dates = [y for y in choisies if y != x]
                st.rerun()
        with st.form("pf_ajout_date", border=False):
            c = st.columns([2, 1.2], vertical_alignment="bottom")
            jour = c[0].date_input("Ajouter une date", value=premier_jour_ouvre(max(choisies) + timedelta(days=1)),
                                   format="DD/MM/YYYY", key="pf_date_ajout")
            if c[1].form_submit_button("Ajouter", icon=":material/add:", width="stretch"):
                try:
                    ss.pf_dates = list(valider_dates_choisies(list(choisies) + [jour]))
                    st.rerun()
                except ValueError as err:
                    st.error(str(err))
        if erreur_dates:
            st.error(erreur_dates)
        else:
            cap = operations.capacite_session(inst, dates, indispos)
            if cap["suffisant"]:
                st.success(f"{cap['places']} places pour {cap['soutenances']} soutenances.", icon=":material/check_circle:")
            else:
                st.warning(" ".join(cap["problemes"][:2]), icon=":material/warning:")
        st.caption("Du lundi au vendredi, 5 dates au plus. Jours fériés non exclus automatiquement.")
    suivant()

# =============================================================== 2. données
elif num == 2:
    st.caption(f"{len(inst.soutenances)} soutenances · {len(inst.enseignants)} enseignants · {len(inst.salles)} "
               "salles" + (" · données modifiées" if aj.get("donnees") else " · données fictives générées"))
    donnees = operations.donnees_de(inst)
    nom_ens = {e["id"]: e["nom"] for e in donnees["enseignants"]}
    o = st.tabs(["Soutenances et jurys", "Enseignants", "Salles"])
    with o[1]:
        df_e = st.data_editor(pd.DataFrame([{"id": e["id"], "Nom": e["nom"]} for e in donnees["enseignants"]]),
                              num_rows="dynamic", hide_index=True, width="stretch", key="don_ens",
                              column_config={"id": None, "Nom": st.column_config.TextColumn("Nom", required=True)})
    with o[2]:
        df_s = st.data_editor(pd.DataFrame([{"id": r["id"], "Nom": r["nom"]} for r in donnees["salles"]]),
                              num_rows="dynamic", hide_index=True, width="stretch", key="don_salles",
                              column_config={"id": None, "Nom": st.column_config.TextColumn("Nom", required=True)})
    # Les enseignants saisis (y compris nouveaux) alimentent les listes de jury.
    ens_lignes = [(r["id"] if isinstance(r["id"], str) and r["id"] else None, str(r["Nom"] or "").strip())
                  for _, r in df_e.iterrows() if str(r["Nom"] or "").strip()]
    options = [n for _, n in ens_lignes]
    with o[0]:
        df_sout = pd.DataFrame([{"id": s["id"], "Étudiant": s["etudiant"], "Sujet": s["titre"],
                                 "Encadrant": nom_ens.get(s["encadrant"], ""),
                                 "Membre 2": nom_ens.get(next((m for m in s["jury"] if m != s["encadrant"]), ""), ""),
                                 "Membre 3": nom_ens.get(([m for m in s["jury"] if m != s["encadrant"]] + ["", ""])[1], "")}
                                for s in donnees["soutenances"]])
        sel = st.column_config.SelectboxColumn
        df_sv = st.data_editor(df_sout, num_rows="dynamic", hide_index=True, width="stretch", key="don_sout",
                               height=min(42 + 35 * (len(df_sout) + 1), 420),
                               column_config={"id": None, "Encadrant": sel("Encadrant", options=options, required=True),
                                              "Membre 2": sel("Membre 2", options=options, required=True),
                                              "Membre 3": sel("Membre 3", options=options, required=True)})
    b = st.container(horizontal=True)
    if b.button("Enregistrer les données", type="primary", icon=":material/save:", key="don_enregistrer"):
        def nouvel_id(prefixe, existants, k):
            i = k
            while f"{prefixe}{i:02d}" in existants:
                i += 1
            return f"{prefixe}{i:02d}"
        ens, vus = [], set()
        for eid, nom in ens_lignes:
            eid = eid or nouvel_id("E", vus | {x[0] for x in ens_lignes if x[0]}, len(ens_lignes) + 1)
            vus.add(eid)
            ens.append({"id": eid, "nom": nom})
        par_nom = {e["nom"]: e["id"] for e in ens}
        salles, vus = [], set()
        for _, r in df_s.iterrows():
            if not str(r["Nom"] or "").strip():
                continue
            rid = r["id"] if isinstance(r["id"], str) and r["id"] else nouvel_id("R", vus | set(df_s["id"].dropna()),
                                                                                  len(df_s) + 1)
            vus.add(rid)
            salles.append({"id": rid, "nom": str(r["Nom"]).strip()})
        sout, vus = [], set()
        for _, r in df_sv.iterrows():
            if not str(r["Étudiant"] or "").strip():
                continue
            sid = r["id"] if isinstance(r["id"], str) and r["id"] else None
            if sid is None:
                k = len(df_sv) + 1
                while f"S{k:03d}" in vus or f"S{k:03d}" in set(df_sv["id"].dropna()):
                    k += 1
                sid = f"S{k:03d}"
            vus.add(sid)
            enc = par_nom.get(r["Encadrant"])
            sout.append({"id": sid, "titre": str(r["Sujet"] or "").strip(), "etudiant": str(r["Étudiant"]).strip(),
                         "encadrant": enc, "jury": [x for x in (enc, par_nom.get(r["Membre 2"]),
                                                                par_nom.get(r["Membre 3"])) if x]})
        try:
            operations.enregistrer_donnees(taille, graine, {"salles": salles, "enseignants": ens, "soutenances": sout})
            st.toast("Données enregistrées.")
            st.rerun()
        except operations.ValidationRefusee as err:
            st.error(str(err))
    if aj.get("donnees") and b.button("Revenir aux données générées", icon=":material/restart_alt:", key="don_reset"):
        operations.reinitialiser_donnees(taille, graine)
        st.rerun()
    st.caption("Jury : 3 enseignants différents, encadrant compris. Les indisponibilités se déclarent à l'étape suivante.")
    suivant()

# =============================================================== 3. disponibilités et préférences
elif num == 3:
    for a in hors_session:
        st.warning(f"{noms.get(a['enseignant'], a['enseignant'])} : indisponibilité hors des dates choisies "
                   "(non appliquée).", icon=":material/event_busy:")
    preferences_simples.section(taille, graine, inst, prefs_gen, indispos, dates)
    with st.expander("Préférences initiales", icon=":material/tune:"):
        preferences_avancees.preferences_initiales(taille, graine, inst, prefs_gen)
    suivant()

# =============================================================== 4. générer
elif num == 4:
    if dates is None:
        st.error("Dates à corriger (étape 1).")
        st.stop()
    r = st.columns(5)
    for col, (lib, val) in zip(r, (("Période", periode(dates).split(" (")[0]), ("Soutenances", len(inst.soutenances)),
                                   ("Enseignants", len(inst.enseignants)), ("Salles", len(inst.salles)),
                                   ("Préférences validées", resume["preferences"]))):
        col.markdown(f"<div style='color:#64748B;font-size:.8rem'>{lib}</div><div style='font-weight:600'>{val}</div>",
                     unsafe_allow_html=True)
    if resume["saisies_en_attente"]:
        st.caption(f"{resume['saisies_en_attente']} préférence(s) en attente de validation ne seront pas utilisées.")
    cap = operations.capacite_session(inst, dates, indispos)
    if not cap["suffisant"]:
        st.warning(" ".join(cap["problemes"][:2]), icon=":material/warning:")
    sig = operations.signature_generation(taille, graine, prefs, limite, indispos, choisies,
                                          operations.ajustements_effectifs(aj))
    deja = operations.execution_existante(sig)
    if st.button("Générer les plannings", type="primary", icon=":material/play_arrow:", key="pf_generer",
                 disabled=ss.get("calcul_en_cours", False)):
        ss.calcul_en_cours = True
        try:
            with st.spinner("Génération en cours (CP-SAT et Contract Net)…"):
                exe = operations.creer_execution(taille, graine, prefs, resume, limite,
                                                 indisponibilites_initiales=indispos, date_debut=choisies)
            ss.pf_execution = exe["id"]
            ss.pop("cal_plan", None)
            if operations.planning_propose(exe):
                ss.pf_aller = 5
                st.rerun()
        finally:
            ss.calcul_en_cours = False
    exe_id = ss.get("pf_execution")
    exe = operations.charger_execution(exe_id) if exe_id else deja
    if exe and (exe["taille"], exe["graine"]) == (taille, graine):
        c = st.columns(2)
        for col, m in zip(c, ("cpsat", "contract_net")):
            v = exe["verdicts"][m]
            with col.container(border=True):
                st.markdown(f"**{METHODES[m]['nom']}**")
                st.badge("Valide" if v["valide"] else "Non valide", color="green" if v["valide"] else "red",
                         icon=":material/verified:" if v["valide"] else ":material/error:")
                st.write(f"{v['placees']} / {v['total']} soutenances planifiées · préférences satisfaites : "
                         f"{pourcent(v['taux_souples']) if v['valide'] else '—'}")
        if operations.planning_propose(exe):
            st.button("Voir le calendrier", type="primary", icon=":material/calendar_month:", on_click=aller, args=(5,),
                      key="pf_voir_cal")
        else:
            st.error("Aucun planning valide avec ces contraintes.", icon=":material/event_busy:")
            assistant_conflits(taille, graine, exe, a_jour=exe.get("signature") == sig, date_debut=choisies,
                               limite=limite)
    if not exe or (exe["taille"], exe["graine"]) != (taille, graine) or operations.planning_propose(exe):
        suivant("Calendrier")

# =============================================================== 5. calendrier
else:
    exe_id = ss.get("pf_execution")
    exe = operations.charger_execution(exe_id) if exe_id else next(
        (e for e in operations.lister_executions("generation") if (e["taille"], e["graine"]) == (taille, graine)), None)
    if not exe or not operations.planning_propose(exe):
        st.info("Aucun planning pour cette session. Générez-le à l'étape 4.", icon=":material/info:")
        st.button("Aller à l'étape 4", on_click=aller, args=(4,), key="pf_vers4")
        st.stop()
    valides = [m for m in ("cpsat", "contract_net") if exe["verdicts"][m]["valide"]]
    courant = ss.get("cal_plan")
    if courant and (operations._sous("plannings") / f"{courant}.json").exists():
        racine_m = operations.charger_planning(courant)["methode"]
    else:
        racine_m = operations.planning_propose(exe)
    barre = st.columns([2.3, 1.9, 2.1, 1.7, 2], vertical_alignment="bottom")
    methode = barre[0].segmented_control("Planning", valides, default=racine_m if racine_m in valides else valides[0],
                                         format_func=lambda m: METHODES[m]["nom"], key="cal_methode", required=True)
    if not courant or operations.charger_planning(courant)["methode"] != methode or \
            operations.chaine_versions(operations.charger_planning(courant))[0]["execution"] != exe["id"]:
        courant = derniere_version(exe["plannings"][methode])
        ss.cal_plan = courant
    plan = operations.charger_planning(courant)
    inst_p = operations.charger_instance(plan["instance_sha"])
    dates_p = (plan.get("calendrier") or {}).get("dates")
    vue = barre[1].segmented_control("Vue", ["jour", "periode"], default="jour", required=True, key="cal_vue",
                                     format_func={"jour": "Par jour", "periode": "Période"}.get)
    jour_ids = [j["id"] for j in inst_p.jours]
    if ss.get("cal_jour") not in jour_ids:
        ss.cal_jour = jour_ids[0]
    jour = barre[2].selectbox("Date", jour_ids, key="cal_jour", disabled=vue != "jour",
                              format_func=lambda j: cal.libelle_date((dates_p or {}).get(j),
                                                                     next(x["libelle"] for x in inst_p.jours if x["id"] == j)))
    noms_p = {e.id: e.nom for e in inst_p.enseignants}
    options = [""] + sorted(noms_p, key=noms_p.get)
    enseignant = barre[3].selectbox("Enseignant", options, key="cal_ens",
                                    format_func=lambda e: "Tous" if not e else noms_p[e]) or None
    recherche = barre[4].text_input("Rechercher", key="cal_recherche", placeholder="Étudiant, sujet, salle…")

    info = st.columns([3, 1.4], vertical_alignment="center")
    v = plan["verification"]
    info[0].markdown((":green-badge[:material/verified: Valide]" if v["valide"] else ":red-badge[Non valide]")
                     + f" &nbsp;{len(plan['planning']['affectations'])} soutenances · {periode(dates_p)}"
                     + (" · version modifiée" if plan.get("modification") else ""))
    with info[1]:
        if operations.planning_reference() == plan["id"]:
            st.badge("Planning retenu", color="green", icon=":material/check:")
        elif v["valide"] and st.button("Retenir ce planning", icon=":material/check:", key="cal_retenir"):
            operations.definir_reference(plan["id"])
            st.toast("Planning retenu.")
            st.rerun()
    cal.bouton_annuler_derniere()
    cal.barre_proposition(plan["id"])                         # au-dessus de la grille : visible sans défiler
    deplacees = frozenset(c["soutenance"] for c in modifications.changements_entre(plan["parent"], plan["id"])) \
        if plan.get("parent") else frozenset()
    prop = ss.get("cal_proposition") if (ss.get("cal_proposition") or {}).get("plan") == plan["id"] else None
    case = tuple(prop["case"]) if prop else None
    html = cal.calendrier_html(inst_p, plan["planning"], dates_p, vue=vue, jour=jour, enseignant=enseignant,
                               recherche=recherche, deplacees=deplacees, modifiable=v["valide"],
                               choisie=(ss.get("cal_fenetre") or (None, None))[1],
                               refus=case if prop and not prop["valide"] else None,
                               propose=case if prop and prop["valide"] else None,
                               preferences=preferences_depuis_dict(
                                   {"preferences": operations.charger_execution(plan["execution"])["preferences"]},
                                   inst_p))
    clic, depot = cal.afficher(html, cle=f"cal_{plan['id']}")
    if depot:
        cal.proposer(plan["id"], depot["id"], depot["creneau"], depot["salle"] or None)
        st.rerun()
    if clic:
        ss.cal_fenetre = (plan["id"], clic)
    with st.expander("Liste des soutenances", icon=":material/list:"):
        df = tableau_soutenances(inst_p, plan["planning"], dates_p).drop(columns=["Soutenance", "Intitulé"])
        st.dataframe(df, hide_index=True, width="stretch", height=320)
        par_id = {d["soutenance"]: d for d in cal.details_soutenances(inst_p, plan["planning"], dates_p)}
        c = st.columns([3, 1.2, 1.3], vertical_alignment="bottom")
        choix = c[0].selectbox("Soutenance", list(par_id), key="cal_choix",
                               format_func=lambda s: f"{', '.join(par_id[s]['etudiants'])} — "
                                                     f"{date_courte(par_id[s]['date'])} {par_id[s]['debut']}")
        if c[1].button("Ouvrir", icon=":material/edit:", key="cal_ouvrir"):
            ss.cal_fenetre = (plan["id"], choix)
        c[2].download_button("Exporter (CSV)", df.to_csv(index=False, sep=";").encode("utf-8-sig"),
                             file_name="planning.csv", mime="text/csv", icon=":material/download:", key="cal_csv")
    f = ss.get("cal_fenetre")
    if f and f[0] == plan["id"] and f[1] in {a["soutenance"] for a in plan["planning"]["affectations"]}:
        cal.fenetre(plan["id"], f[1], v["valide"])
