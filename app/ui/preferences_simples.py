"""Préférences des enseignants, version simple.

A. Ajouter une demande : enseignant, phrase, « Analyser » (modèle local via Ollama, sinon règles simples),
   interprétation courte contrôlée (planif.nlp.controle_sens), Valider ou Corriger ; en cas d'ambiguïté,
   l'utilisateur choisit entre indisponibilité et préférence.
B. Demandes enregistrées : liste compacte, modifier (nouvelle saisie, l'ancienne reste tracée) ou supprimer.
Deux natures seulement pour l'utilisateur : INDISPONIBILITÉ (stricte) et PRÉFÉRENCE (souhait). Aucun JSON ni
détail interne. La logique (traduction, validation humaine, traçabilité) reste celle de planif.operations.
"""

from __future__ import annotations

import streamlit as st

from planif import operations
from planif.nlp.fournisseurs import FournisseurRegles
from planif.nlp.schema import DEBUT_CRENEAU
from ui.etat import fournisseur_llm

ss = st.session_state
NATURES = {"indispo": "Indisponibilité (obligatoire)", "eviter": "Préférence : éviter",
           "souhaiter": "Préférence : souhaiter", "regrouper": "Préférence : regrouper mes soutenances"}
MOMENTS = {"journee": "Toute la journée", "matin": "Matin", "apres-midi": "Après-midi", "heures": "Heures précises"}
HEURES = {i: f"{h}–{int(h[:2]) + 1:02d}{h[2:]}" for i, h in DEBUT_CRENEAU.items()}


def nature_de(r: dict) -> str:
    if r["type"] == "regrouper":
        return "regrouper"
    if r["dure"]:
        return "indispo"
    return r["type"]


def interpretation(r: dict) -> str:
    """« Indisponible le vendredi après-midi », « Préfère éviter le matin (priorité forte) »…"""
    if r["type"] == "regrouper":
        return "Souhaite regrouper ses soutenances sur le moins de jours possible"
    jours = ", ".join(r["jours"]) if r["jours"] else "tous les jours"
    if r["creneaux"]:
        quand = "de " + ", ".join(HEURES.get(c, str(c)) for c in r["creneaux"])
    elif r["periodes"]:
        quand = " et ".join({"matin": "le matin", "apres-midi": "l'après-midi"}[p] for p in r["periodes"])
    else:
        quand = "toute la journée"
    if r["dure"]:
        return f"Indisponible : {jours}, {quand}"
    verbe = "Préfère éviter" if r["type"] == "eviter" else "Souhaite"
    return f"{verbe} : {jours}, {quand} (priorité {r['force']})"


def formulaire_regle(prefixe: str, jours_session: list[str], base: dict | None = None) -> dict:
    """Formulaire simple, sans combinaison incompatible (période OU heures, jamais les deux)."""
    base = base or {"type": "eviter", "dure": True, "jours": [], "periodes": [], "creneaux": [], "force": "forte"}
    c = st.columns([1.6, 1.6, 1.3])
    nature = c[0].selectbox("Type", list(NATURES), index=list(NATURES).index(nature_de(base)),
                            format_func=NATURES.get, key=f"{prefixe}_nature")
    if nature == "regrouper":
        return {"type": "regrouper", "dure": False, "jours": [], "periodes": [], "creneaux": [],
                "force": c[2].selectbox("Priorité", ["faible", "moyenne", "forte"], index=1, key=f"{prefixe}_force")}
    jours = c[1].multiselect("Jours (vide = tous)", jours_session,
                             default=[j for j in base["jours"] if j in jours_session], key=f"{prefixe}_jours")
    moment_base = "heures" if base["creneaux"] else (base["periodes"][0] if len(base["periodes"]) == 1 else "journee")
    moment = c[2].selectbox("Moment", list(MOMENTS), index=list(MOMENTS).index(moment_base),
                            format_func=MOMENTS.get, key=f"{prefixe}_moment")
    creneaux = []
    if moment == "heures":
        creneaux = st.multiselect("Heures", list(HEURES), default=[x for x in base["creneaux"] if x in HEURES],
                                  format_func=HEURES.get, key=f"{prefixe}_heures")
    force = "forte"
    if nature != "indispo":
        force = st.segmented_control("Priorité", ["faible", "moyenne", "forte"], default=base.get("force") or "moyenne",
                                     key=f"{prefixe}_force2", required=True)
    return {"type": "eviter" if nature == "indispo" else nature, "dure": nature == "indispo", "jours": jours,
            "periodes": [moment] if moment in ("matin", "apres-midi") else [], "creneaux": sorted(creneaux),
            "force": force}


EXEMPLES = ("Je suis absent vendredi après-midi.", "Je préfère travailler le matin.",
            "Je souhaite regrouper mes soutenances sur une seule journée.")


def _badge(r: dict) -> str:
    return ":red-badge[Indisponibilité]" if r["dure"] else ":blue-badge[Préférence]"


def _valider(taille, graine, inst, s, regles, message="Demande enregistrée.") -> None:
    try:
        operations.confirmer_saisie(taille, graine, inst, s["id"], regles)
        st.toast(message)
        st.rerun()
    except operations.ValidationRefusee as err:
        st.error(f"Impossible d'enregistrer : {err}")


def section(taille: str, graine: int, inst, prefs_gen, indisponibilites: list[dict] | None = None,
            dates: dict | None = None) -> None:
    """A. Ajouter une demande (phrase -> Analyser -> interprétation -> Valider / Corriger).
    B. Demandes enregistrées (liste compacte : modifier, supprimer)."""
    noms = {e.id: e.nom for e in inst.enseignants}
    jours_session = [j["libelle"] for j in inst.jours]
    f_llm, _ = fournisseur_llm()
    fournisseur = f_llm or FournisseurRegles()

    # =========================================================== A. ajouter une demande
    st.subheader("Ajouter une demande")
    with st.form("pref_analyse", clear_on_submit=True, border=True):
        c = st.columns([1.3, 3, 1], vertical_alignment="bottom")
        enseignant = c[0].selectbox("Enseignant", list(noms), format_func=noms.get, key="ps_ens")
        phrase = c[1].text_input("Demande", placeholder=f"Ex. : {EXEMPLES[0]}", key="ps_phrase")
        analyser = c[2].form_submit_button("Analyser", type="primary", icon=":material/auto_awesome:", width="stretch")
    st.caption("Exemples : " + " · ".join(f"« {e} »" for e in EXEMPLES))
    if analyser:
        if not phrase.strip():
            st.warning("Écrivez une demande.")
        else:
            with st.spinner("Analyse…"):
                s = operations.traduire_et_enregistrer(taille, graine, enseignant, phrase.strip(), fournisseur)
                if s["statut"] == "rejetee" and f_llm is not None:      # second essai : règles simples (tracé)
                    s = operations.traduire_et_enregistrer(taille, graine, enseignant, phrase.strip(),
                                                           FournisseurRegles())
            if s["statut"] == "rejetee":
                ss.ps_message = f"« {s['phrase']} » n'a pas été comprise : reformulez-la."
            st.rerun()
    message = ss.pop("ps_message", None)
    if message:
        st.warning(message, icon=":material/help:")

    etat = operations.etat_preferences(taille, graine)
    for s in reversed([x for x in etat["saisies"] if x["statut"] == "en_attente"]):
        controle = s.get("controle") or {}
        hors = sorted({j for r in s["propositions"] for j in r["jours"] if j not in jours_session})
        with st.container(border=True):
            st.markdown(f"**{noms.get(s['enseignant'], s['enseignant'])}** — « {s['phrase']} »")
            for r in s["propositions"]:
                st.markdown(f"{_badge(r)} {interpretation(r)}")
            for a in controle.get("ajustements", []):
                st.caption(a)
            bloquants = list(controle.get("bloquants", [])) + (
                [f"Le {', '.join(hors)} ne fait pas partie de la session."] if hors else [])
            for b in bloquants:
                st.warning(b, icon=":material/edit:")
            ambigu = controle.get("ambigu") and not bloquants
            b = st.container(horizontal=True)
            if ambigu:
                st.caption("Absence ou simple préférence ? Choisissez :")
                if b.button("C'est une indisponibilité", type="primary", key=f"strict_{s['id']}"):
                    _valider(taille, graine, inst, s, [r if r["type"] == "regrouper" else
                                                       {**r, "dure": True, "force": "forte"}
                                                       for r in s["propositions"]])
                if b.button("C'est une préférence", key=f"souple_{s['id']}"):
                    _valider(taille, graine, inst, s, [{**r, "dure": False} for r in s["propositions"]])
            elif b.button("Valider", type="primary", icon=":material/check:", key=f"val_{s['id']}",
                          disabled=bool(bloquants)):
                _valider(taille, graine, inst, s, s["propositions"])
            corriger = b.toggle("Corriger", key=f"cor_{s['id']}", value=bool(bloquants))
            if b.button("Supprimer", icon=":material/close:", key=f"rej_{s['id']}"):
                operations.rejeter_saisie(taille, graine, s["id"])
                st.rerun()
            if corriger:
                regle = formulaire_regle(f"c_{s['id']}", jours_session,
                                         s["propositions"][0] if s["propositions"] else None)
                st.markdown(f"{_badge(regle)} {interpretation(regle)}")
                if st.button("Enregistrer la correction", type="primary", key=f"valcor_{s['id']}"):
                    _valider(taille, graine, inst, s, [regle], "Demande corrigée et enregistrée.")

    # =========================================================== B. demandes enregistrées
    st.subheader("Demandes enregistrées")
    confirmees = [s for s in etat["saisies"] if s["statut"] == "confirmee"]
    indisponibilites = indisponibilites or []
    if not confirmees and not indisponibilites:
        st.caption("Aucune demande pour l'instant.")
    for s in confirmees:
        l = st.columns([1.3, 4, 1.2, 0.8, 0.8], vertical_alignment="center")
        l[0].write(noms.get(s["enseignant"], s["enseignant"]))
        l[1].markdown(" ; ".join(interpretation(r) for r in s["regles_validees"]), help=f"« {s['phrase']} »")
        l[2].markdown(_badge(s["regles_validees"][0]) if s["regles_validees"] else "")
        if l[3].button("Modifier", type="tertiary", key=f"mod_{s['id']}"):
            ss.ps_modif = s["id"]
        if l[4].button("Supprimer", type="tertiary", key=f"sup_{s['id']}"):
            operations.rejeter_saisie(taille, graine, s["id"], "supprimée par l'utilisateur")
            st.rerun()
        if ss.get("ps_modif") == s["id"]:
            with st.container(border=True):
                regle = formulaire_regle(f"m_{s['id']}", jours_session, s["regles_validees"][0])
                st.markdown(f"{_badge(regle)} {interpretation(regle)}")
                b = st.container(horizontal=True)
                if b.button("Enregistrer", type="primary", key=f"modok_{s['id']}"):
                    try:                                             # l'ancienne demande reste tracée
                        operations.ajouter_preference_manuelle(taille, graine, inst, s["enseignant"], regle,
                                                               s["phrase"])
                        operations.rejeter_saisie(taille, graine, s["id"], "remplacée par une correction")
                        ss.pop("ps_modif", None)
                        st.rerun()
                    except operations.ValidationRefusee as err:
                        st.error(f"Impossible d'enregistrer : {err}")
                if b.button("Annuler", key=f"modko_{s['id']}"):
                    ss.pop("ps_modif", None)
                    st.rerun()
    for a in indisponibilites:
        l = st.columns([1.3, 4, 1.2, 0.8, 0.8], vertical_alignment="center")
        l[0].write(noms.get(a["enseignant"], a["enseignant"]))
        jour = next((j["libelle"] for j in inst.jours if j["id"] == a["jour"]), a["jour"])
        l[1].write(f"Indisponible : {jour}, de {a['debut']} à {a['fin']}")
        l[2].markdown(":red-badge[Indisponibilité]")
        if l[4].button("Supprimer", type="tertiary", key=f"supi_{a['id']}"):
            operations.supprimer_indisponibilite_initiale(taille, graine, a["id"])
            st.rerun()
