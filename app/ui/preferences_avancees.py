"""Préférences avancées (section repliable de « Planifier les soutenances »).

Référence générateur activable, saisie en français traduite par qwen2.5:3b (Ollama), VALIDATION HUMAINE
(confirmer, corriger, rejeter). Seules les préférences autorisées sont transmises aux deux méthodes.
Logique et stockage : planif.operations (inchangés) ; ce module ne fait que l'affichage.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from planif import operations
from planif.nlp.fournisseurs import FournisseurRegles
from planif.nlp.schema import DEBUT_CRENEAU
from ui.composants import CATEGORIES_REGLE, aide, badge_saisie, date_lisible, libelle_cible, regle_lisible
from ui.etat import fournisseur_llm

ORDRE_TYPES, ORDRE_FORCES = ["eviter", "souhaiter", "regrouper"], ["faible", "moyenne", "forte"]
LIBELLE_TYPE = {"eviter": "Éviter", "souhaiter": "Souhaiter", "regrouper": "Regrouper"}


def _formulaire_regle(prefixe: str, r: dict, jours: list[str]) -> dict:
    """Champs d'une règle au format du schéma (noms de jours de la session, périodes, heures d'1 h)."""
    libelle_creneau = {i: f"{h}–{int(h[:2]) + 1:02d}{h[2:]}" for i, h in DEBUT_CRENEAU.items()}
    l1 = st.columns([1.2, 1, 1])
    type_ = l1[0].selectbox("Type", ORDRE_TYPES, index=ORDRE_TYPES.index(r["type"]), format_func=LIBELLE_TYPE.get,
                            key=f"{prefixe}_t")
    force = l1[1].selectbox("Priorité", ORDRE_FORCES, index=ORDRE_FORCES.index(r["force"]), key=f"{prefixe}_f")
    dure = l1[2].toggle("Stricte (obligatoire)", value=r["dure"], key=f"{prefixe}_d")
    l2 = st.columns(3)
    js = l2[0].multiselect("Jours", jours, default=[j for j in r["jours"] if j in jours], key=f"{prefixe}_j")
    ps = l2[1].multiselect("Périodes", ["matin", "apres-midi"], default=r["periodes"], key=f"{prefixe}_p")
    cs = l2[2].multiselect("Heures", list(libelle_creneau), default=r["creneaux"], format_func=libelle_creneau.get,
                           key=f"{prefixe}_c")
    return {"type": type_, "dure": dure, "jours": js, "periodes": ps, "creneaux": sorted(cs), "force": force}


def _corrections(taille, graine, inst, prefs_gen, lignes, noms, etat) -> None:
    """Corriger une préférence de référence (confirmation écrite, traçable, annulable ; l'origine est conservée)."""
    with st.expander("Corriger une préférence par défaut"):
        st.caption("La règle d'origine est conservée. La correction devient la règle transmise aux deux méthodes ; "
                   "elle est tracée dans l'Historique et peut être annulée.")
        corrigees = {l["id"] for l in lignes if l["correction"]}
        choix = {l["id"]: f"{noms[l['preference'].enseignant]} — « {l['preference'].texte_source} » "
                          f"({CATEGORIES_REGLE[l['preference'].type].lower()})" for l in lignes if l["id"] not in corrigees}
        if choix:
            pid = st.selectbox("Préférence à corriger", list(choix), format_func=choix.get, key=f"cor_choix_{taille}")
            p = next(x for x in prefs_gen if x.id == pid)
            with st.form(f"corriger_{taille}_{graine}_{pid}"):
                st.caption("Règle d'origine : " + regle_lisible(p, inst))
                regle = _formulaire_regle(f"cor_{pid}", operations.regle_de(p, inst), [j["libelle"] for j in inst.jours])
                motif = st.text_input("Confirmation obtenue (qui, quand, comment)", key=f"cor_motif_{pid}")
                ok = st.form_submit_button("Enregistrer la correction", type="primary", icon=":material/edit:")
            if ok:
                try:
                    operations.corriger_preference(taille, graine, inst, prefs_gen, pid, regle, motif)
                    st.toast("Correction enregistrée : c'est désormais la règle transmise aux deux méthodes.")
                    st.rerun()
                except operations.ValidationRefusee as err:
                    st.error(f"Correction refusée : {err}")
        for c in reversed(etat.get("corrections", [])):
            with st.container(border=True):
                st.markdown(f"**{noms.get(c['enseignant'], c['enseignant'])}** — « {c['phrase']} »")
                st.caption(f"Règle d'origine : {_regle_schema_lisible(c['regle_initiale'])}  \n"
                           f"Correction : {_regle_schema_lisible(c['regle_corrigee'])}  \n"
                           f"Validée le {date_lisible(c['date'])} — {c['confirmation']}")
                if c.get("annulation"):
                    st.caption(f"Annulée le {date_lisible(c['annulation']['date'])} — {c['annulation']['motif']}")
                else:
                    with st.form(f"annuler_cor_{c['id']}", border=False):
                        motif = st.text_input("Motif de l'annulation", key=f"ann_motif_{c['id']}")
                        if st.form_submit_button("Annuler la correction", icon=":material/undo:"):
                            try:
                                operations.annuler_correction(taille, graine, c["id"], motif)
                                st.toast("Correction annulée : la règle d'origine est de nouveau appliquée.")
                                st.rerun()
                            except operations.ValidationRefusee as err:
                                st.error(str(err))


def _regle_schema_lisible(r: dict) -> str:
    nature = "stricte" if r["dure"] else f"souple, priorité {r['force']}"
    return f"{LIBELLE_TYPE[r['type']]} : {libelle_cible(r) if r['type'] != 'regrouper' else 'regroupement'} — {nature}"


def _tableau_regles(regles: list[dict]) -> pd.DataFrame:
    return pd.DataFrame([{"Type": LIBELLE_TYPE[r["type"]], "Stricte": "oui" if r["dure"] else "non",
                          "Quand": libelle_cible(r) if r["type"] != "regrouper" else "sur l'ensemble de ses jours",
                          "Priorité": r["force"]} for r in regles])


EXPLICATION = (
    "<b>Préférence stricte</b> : contrainte obligatoire (par exemple une absence). Elle n'est jamais violée ; "
    "si elle rend la planification impossible, l'application l'explique. "
    "<b>Préférence souple</b> : souhait respecté si possible ; chaque écart coûte des points de pénalité, "
    "selon sa priorité (faible, moyenne, forte). "
    "<b>Regroupement</b> : souhait de siéger sur le moins de jours possible ; il ne vise aucun créneau précis. "
    "Une même phrase peut donner plusieurs règles (par exemple « éviter le mardi matin » et « regrouper »).")


def preferences_initiales(taille: str, graine: int, inst, prefs_gen) -> None:
    """Préférences générées avec les données fictives (utilisées par les deux méthodes et les expériences) :
    consultation, activation / désactivation (confirmation écrite si stricte), corrections tracées."""
    noms = {e.id: e.nom for e in inst.enseignants}
    etat = operations.etat_preferences(taille, graine)
    aide("Générées avec les données. Décochez une ligne pour ne pas la prendre en compte (une préférence "
         "<b>stricte</b> demande une confirmation écrite). « Règle appliquée » est la règle réellement transmise "
         "aux deux méthodes.")
    lignes = operations.preferences_reference_affichees(taille, graine, inst, prefs_gen)
    doublons = operations.doublons_preferences(taille, graine, inst, prefs_gen)
    natures = {"stricte": "Stricte", "souple": "Souple",
               "assouplie": "Assouplie (stricte à l'origine)"}

    def remarque(l) -> str:
        r = []
        if l["regles_dans_la_phrase"] > 1:
            r.append(f"phrase à {l['regles_dans_la_phrase']} règles")
        if l["correction"]:
            c = l["correction"]
            r.append(f"corrigée le {date_lisible(c['date'])} ({c['confirmation']})")
        if l["assouplissement"]:
            r.append(f"assouplie le {date_lisible(l['assouplissement']['date'])} "
                     f"({l['assouplissement']['confirmation']})")
        if l["origine"] in doublons:
            r.append("doublon d'une autre règle active")
        return " · ".join(r)
    df = pd.DataFrame([{"Active": l["active"], "ID": l["id"], "Enseignant": noms[l["preference"].enseignant],
                        "Phrase d'origine": l["preference"].texte_source,
                        "Catégorie": CATEGORIES_REGLE[l["effective"].type],
                        "Règle appliquée": regle_lisible(l["effective"], inst),
                        "Nature": natures[l["nature"]], "Remarque": remarque(l)} for l in lignes])
    ss = st.session_state
    version = ss.setdefault(f"gen_version_{taille}_{graine}", 0)
    attente = ss.get(f"gen_attente_{taille}_{graine}")
    if df.empty:
        st.caption("Aucune préférence par défaut pour ces données.")
    else:
        edite = st.data_editor(df, hide_index=True, width="stretch", key=f"gen_{taille}_{graine}_{version}",
                               disabled=[c for c in df.columns if c != "Active"],
                               column_config={"Active": st.column_config.CheckboxColumn("Active", width="small"),
                                              "ID": None})
        par_id = {l["id"]: l for l in lignes}
        for _, ligne in edite.iterrows():
            l = par_id[ligne["ID"]]
            if bool(ligne["Active"]) != l["active"] and attente is None:
                if l["nature"] == "stricte" and not ligne["Active"]:
                    ss[f"gen_attente_{taille}_{graine}"] = l["id"]     # confirmation requise
                else:
                    operations.definir_generateur_actif(taille, graine, l["id"], bool(ligne["Active"]),
                                                        stricte=l["stricte_a_l_origine"])
                    ss[f"gen_version_{taille}_{graine}"] = version + 1
                st.rerun()
    if attente:
        p = par_id[attente]["preference"]
        with st.form(f"desactiver_{taille}_{graine}", border=True):
            st.warning(f"**{noms[p.enseignant]}** : « {p.texte_source} » est une préférence **stricte**. "
                       "La désactiver supprime une contrainte obligatoire.", icon=":material/warning:")
            motif = st.text_input("Confirmation obtenue (qui, quand, comment)", key=f"desact_motif_{taille}")
            b = st.columns(2)
            ok = b[0].form_submit_button("Confirmer la désactivation", type="primary")
            annuler = b[1].form_submit_button("Annuler")
        if ok or annuler:
            if ok and not motif.strip():
                st.error("Indiquez la confirmation obtenue pour désactiver cette préférence stricte.")
            else:
                if ok:
                    operations.definir_generateur_actif(taille, graine, attente, False, stricte=True,
                                                        confirmation=motif)
                ss[f"gen_attente_{taille}_{graine}"] = None
                ss[f"gen_version_{taille}_{graine}"] = version + 1
                st.rerun()
    if lignes:
        _corrections(taille, graine, inst, prefs_gen, lignes, noms, etat)


def section(taille: str, graine: int, inst, prefs_gen) -> None:
    noms = {e.id: e.nom for e in inst.enseignants}
    etat = operations.etat_preferences(taille, graine)
    aide(EXPLICATION)
    for h in operations.regles_hors_session(taille, graine, inst):
        st.warning(f"**{noms.get(h['enseignant'], h['enseignant'])}** — « {h['phrase']} » : un jour visé n'existe pas "
                   f"dans la session choisie ; la règle n'est pas appliquée (elle reste enregistrée).",
                   icon=":material/event_busy:")
    onglet_gen, onglet_saisie = st.tabs(["Préférences par défaut", "Ajouter une préférence en français"])

    with onglet_gen:
        preferences_initiales(taille, graine, inst, prefs_gen)

    with onglet_saisie:
        f_llm, message = fournisseur_llm()
        choix = st.radio("Traducteur", ["qwen", "regles"], horizontal=True, key="pref_traducteur",
                         format_func=lambda x: {"qwen": "Assistant de traduction (qwen2.5:3b, local)",
                                                "regles": "Règles simples (sans IA)"}[x])
        fournisseur = f_llm if choix == "qwen" else FournisseurRegles()
        if choix == "qwen" and f_llm is None:
            st.error(message, icon=":material/cloud_off:")
        with st.form("nouvelle_preference", clear_on_submit=True):
            a, b = st.columns([1, 2.6])
            enseignant = a.selectbox("Enseignant", list(noms), format_func=lambda e: noms[e])
            phrase = b.text_input("Préférence en français", placeholder="Ex. : Je préfère siéger le matin.", key="pref_phrase")
            envoyer = st.form_submit_button("Traduire", icon=":material/translate:", disabled=fournisseur is None)
        if envoyer:
            if not phrase.strip():
                st.warning("Saisissez une phrase.")
            else:
                with st.spinner("Traduction en cours…"):
                    s = operations.traduire_et_enregistrer(taille, graine, enseignant, phrase.strip(), fournisseur)
                st.toast("À valider ci-dessous." if s["statut"] == "en_attente" else "Phrase non comprise : rien n'est créé.")
                st.rerun()
        aide("Une traduction n'est utilisée qu'après votre validation. Vérifiez surtout le caractère « stricte ».")

        jours = [j["libelle"] for j in inst.jours]
        libelle_creneau = {i: f"{h}–{int(h[:2]) + 1:02d}{h[2:]}" for i, h in DEBUT_CRENEAU.items()}   # tranches d'1 h
        for s in reversed(etat["saisies"]):
            with st.container(border=True):
                h = st.columns([3, 1.2])
                h[0].markdown(f"**{noms.get(s['enseignant'], s['enseignant'])}** — « {s['phrase']} »")
                with h[1]:
                    badge_saisie(s["statut"])
                st.caption(f"{date_lisible(s['date'])} · {s['fournisseur']}"
                           + (f" · {s['decision']}" if s.get("decision") else ""))
                if s["statut"] == "confirmee":
                    st.dataframe(_tableau_regles(s["regles_validees"]), hide_index=True, width="stretch")
                elif s["propositions"]:
                    st.caption("Proposition de l'assistant :")
                    st.dataframe(_tableau_regles(s["propositions"]), hide_index=True, width="stretch")
                else:
                    st.caption(f"Phrase non comprise ({s.get('motif_automatique') or 'rejet'}). "
                               "Vous pouvez saisir la règle vous-même.")
                ouvrir = s["statut"] == "en_attente" or st.toggle("Corriger", key=f"ouvrir_{s['id']}")
                if ouvrir:
                    base = s["regles_validees"] or s["propositions"] or [
                        {"type": "eviter", "dure": False, "jours": [], "periodes": [], "creneaux": [], "force": "moyenne"}]
                    with st.form(f"relecture_{s['id']}"):
                        regles = []
                        for i, r in enumerate(base):
                            l1 = st.columns([1.2, 1, 1])
                            type_ = l1[0].selectbox("Type", ORDRE_TYPES, index=ORDRE_TYPES.index(r["type"]),
                                                    format_func=LIBELLE_TYPE.get, key=f"{s['id']}_t{i}")
                            force = l1[1].selectbox("Priorité", ORDRE_FORCES, index=ORDRE_FORCES.index(r["force"]),
                                                    key=f"{s['id']}_f{i}")
                            dure = l1[2].toggle("Stricte (absence)", value=r["dure"], key=f"{s['id']}_d{i}")
                            l2 = st.columns(3)
                            js = l2[0].multiselect("Jours", jours, default=[j for j in r["jours"] if j in jours],
                                                   key=f"{s['id']}_j{i}")
                            ps = l2[1].multiselect("Périodes", ["matin", "apres-midi"], default=r["periodes"],
                                                   key=f"{s['id']}_p{i}")
                            cs = l2[2].multiselect("Heures", list(libelle_creneau), default=r["creneaux"],
                                                   format_func=libelle_creneau.get, key=f"{s['id']}_c{i}")
                            regles.append({"type": type_, "dure": dure, "jours": js, "periodes": ps,
                                           "creneaux": sorted(cs), "force": force})
                        b1, b2 = st.columns(2)
                        ok = b1.form_submit_button("Confirmer", type="primary", icon=":material/check_circle:")
                        ko = b2.form_submit_button("Rejeter", icon=":material/block:")
                    if ok:
                        try:
                            operations.confirmer_saisie(taille, graine, inst, s["id"], regles)
                            st.toast("Préférence confirmée.")
                            st.rerun()
                        except operations.ValidationRefusee as err:
                            st.error(f"Validation refusée : {err}")
                    if ko:
                        operations.rejeter_saisie(taille, graine, s["id"])
                        st.toast("Préférence rejetée.")
                        st.rerun()
                if s["traduction_brute"] and st.toggle("Données techniques (JSON de l'assistant)",
                                                       key=f"json_{s['id']}"):
                    st.json(s["traduction_brute"], expanded=False)
