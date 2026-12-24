"""Consultation d'un planning (composant partagé) : filtres, calendrier, disponibilités, liste détaillée,
sélection d'une soutenance et fenêtres (détails / modification, absence imprévue).

La sélection FIABLE passe par la liste (« Voir / modifier ») ; le clic dans le calendrier (composant v2) ouvre la
même fenêtre lorsqu'il est disponible dans le navigateur.
"""

from __future__ import annotations

import streamlit as st

from planif import modifications
from planif.dates import details_soutenances
from ui.barre import absents_par_jour, date_courte
from ui.composants import tableau_soutenances
from ui.fenetres import fenetre_absence, fenetre_soutenance
from ui.grille import grille, grille_html, libelle_jour

ss = st.session_state


def consulter(plan: dict, inst, modifiable: bool, absence: bool = True) -> None:
    """Affiche le planning ``plan`` (dict de planning enregistré) avec ses outils de consultation."""
    plan_id = plan["id"]
    dates = (plan.get("calendrier") or {}).get("dates")
    details = details_soutenances(inst, plan["planning"], dates)
    noms = {e.id: e.nom for e in inst.enseignants}

    outils = st.columns([1.5, 1.6, 1.8, 2.2, 1.6] if absence else [1.5, 1.6, 1.8, 2.2],
                         vertical_alignment="bottom")
    vue = outils[0].segmented_control("Affichage", ["session", "jour"], key="pl_vue", required=True,
                                      default="session",
                                      format_func={"session": "Toute la session", "jour": "Par jour"}.get)
    jour_ids = [j["id"] for j in inst.jours]
    if ss.get("pl_jour") not in jour_ids:
        ss.pl_jour = jour_ids[0]
    jour = outils[1].selectbox("Date", jour_ids, key="pl_jour", format_func=lambda j: libelle_jour(inst, j, dates),
                               disabled=vue != "jour")
    salles_nom = {r.id: r.nom for r in inst.salles}
    salles = set(outils[2].multiselect("Salles", list(salles_nom), format_func=salles_nom.get, key="pl_salles",
                                       placeholder="Toutes les salles") or salles_nom)
    ens_options = [""] + sorted(noms, key=noms.get)
    if ss.get("pl_ens") not in ens_options:
        ss.pl_ens = ""
    enseignant = outils[3].selectbox("Enseignant", ens_options, key="pl_ens",
                                     format_func=lambda e: "Tous les enseignants" if not e else noms[e]) or None
    if absence and outils[4].button("Déclarer une absence", icon=":material/event_busy:", key="pl_absence",
                                    disabled=not modifiable, width="stretch",
                                    help="Simuler l'absence imprévue d'un enseignant et replanifier."):
        ss.pl_fenetre = ("absence", plan_id)
    recherche = st.text_input("Rechercher", key="pl_recherche",
                              placeholder="Rechercher un étudiant, un sujet, un enseignant ou une salle…",
                              label_visibility="collapsed")

    deplacees = frozenset()
    if plan.get("parent"):
        deplacees = frozenset(c["soutenance"] for c in modifications.changements_entre(plan["parent"], plan_id))
    trouvees = [d for d in details if d["salle_id"] in salles and (vue != "jour" or d["jour"] == jour)
                and (not enseignant or enseignant in {m["id"] for m in d["jury"]})
                and (not recherche or recherche.lower() in " ".join([*d["etudiants"], d["sujet"], d["salle"],
                                                                     *(m["nom"] for m in d["jury"])]).lower())]
    if enseignant or recherche:
        st.caption(f"{len(trouvees)} soutenance(s) correspondent : elles sont mises en évidence dans le calendrier.")

    g, d = st.columns([3.4, 1], gap="medium")
    with g:
        html = grille_html(inst, details, dates, vue=vue, jour=jour, salles=salles, enseignant=enseignant,
                           recherche=recherche, deplacees=deplacees,
                           choisie=(ss.get("pl_fenetre") or (None, None, None))[-1])
        clic = grille(html, cle=f"grille_{plan_id}")
        if clic:
            ss.pl_fenetre = ("soutenance", plan_id, clic)
    with d:
        st.markdown("**Disponibilités**")
        absents = absents_par_jour(inst, dates)
        for j in ([jour] if vue == "jour" else jour_ids):
            st.caption(libelle_jour(inst, j, dates))
            liste = [a for a in absents[j] if not enseignant or a["id"] == enseignant]
            for a in liste:
                st.markdown(f":material/event_busy: **{a['nom']}** — {a['plage']}")
            if not liste:
                st.markdown("Aucun absent." if not enseignant else f"{noms[enseignant]} est disponible.")
            if vue == "jour":
                occupes = {m["id"] for x in details if x["jour"] == j for m in x["jury"]}
                libres = sorted(noms[e] for e in noms if e not in occupes and e not in {a["id"] for a in absents[j]})
                if libres:
                    st.caption("Présents sans soutenance ce jour : " + ", ".join(libres))

    with st.expander(f"Liste détaillée et sélection d'une soutenance ({len(trouvees)})", icon=":material/list:",
                     expanded=True):
        df = tableau_soutenances(inst, {**plan["planning"], "affectations": [
            a for a in plan["planning"]["affectations"] if a["soutenance"] in {x["soutenance"] for x in trouvees}]},
            dates)
        if not df.empty:
            df = df.drop(columns=["Soutenance", "Intitulé"])
        st.dataframe(df, hide_index=True, width="stretch", height=min(42 + 35 * max(len(df), 1), 360))
        c = st.columns([3, 1.2, 1.4], vertical_alignment="bottom")
        par_id = {x["soutenance"]: x for x in trouvees}
        choix = c[0].selectbox("Soutenance", list(par_id), key="pl_choix",
                               format_func=lambda s: f"{', '.join(par_id[s]['etudiants'])} — "
                                                     f"{date_courte(par_id[s]['date'])} {par_id[s]['debut']} · "
                                                     f"{par_id[s]['salle']}") if par_id else None
        if c[1].button("Voir / modifier", icon=":material/edit:", key="pl_ouvrir", disabled=not par_id):
            ss.pl_fenetre = ("soutenance", plan_id, choix)
        c[2].download_button("Exporter (CSV)", df.to_csv(index=False, sep=";").encode("utf-8-sig"),
                             file_name="planning_soutenances.csv", mime="text/csv", icon=":material/download:",
                             key="pl_csv")

    ouvrir_fenetres(plan_id, details)


def ouvrir_fenetres(plan_id: str, details: list[dict]) -> None:
    """Fenêtres pilotées par l'état de session (restent ouvertes jusqu'à fermeture ou enregistrement)."""
    fenetre = ss.get("pl_fenetre")
    if fenetre and fenetre[1] == plan_id:
        if fenetre[0] == "soutenance" and fenetre[2] in {x["soutenance"] for x in details}:
            fenetre_soutenance(plan_id, fenetre[2])
        elif fenetre[0] == "absence":
            fenetre_absence(plan_id)
    elif fenetre:
        ss.pop("pl_fenetre", None)
