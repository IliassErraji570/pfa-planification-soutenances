"""Bloc « Résoudre les conflits » de la page Planifier (aucun planning valide).

Affiche uniquement des chiffres réellement fournis par les solveurs ; chaque piste se teste sur une COPIE
temporaire des données (planif.variantes.tester, aucune écriture). L'enregistrement exige une confirmation
humaine explicite, puis lance une génération normale, tracée et liée à la variante.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from planif import operations, variantes
from ui.composants import METHODES, explication, pourcent, section

CATEGORIES = {"A": "Préférences des enseignants", "B": "Indisponibilités", "C": "Période de planification",
              "D": "Composition du jury"}


def _chiffres(exe: dict, analyse: dict) -> None:
    r = analyse["resultats_initiaux"]
    c = st.columns(3)
    c[0].metric("Soutenances demandées", analyse["demandees"])
    c[1].metric("Soutenances bloquées", len(analyse["bloquees"]),
                help="Aucun moment où tous les membres du jury sont disponibles.")
    if r["cpsat_statut"] == "INFEASIBLE":
        c[2].metric("Planifiables ensemble", "aucune solution complète",
                    help="CP-SAT a prouvé qu'aucun planning ne respecte toutes les contraintes obligatoires. "
                         "Le nombre maximal de soutenances planifiables n'est pas calculé.")
    else:
        c[2].metric("Planifiables ensemble", "inconnu",
                    help="CP-SAT n'a pas trouvé de solution dans le temps imparti : le nombre planifiable "
                         "n'est pas connu.")
    st.caption(f"Contract Net a placé {r['contract_net_placees']} soutenance(s) sur {r['total']} dans une solution "
               "partielle, non utilisable. Ce chiffre n'est pas le maximum possible.")


def _resultat_test(test: dict) -> None:
    if test["valide"]:
        st.success("**Solution valide trouvée avec cette variante** (vérification indépendante).",
                   icon=":material/verified:")
    else:
        st.error("**Toujours aucune solution valide avec cette variante.** Les données d'origine sont inchangées.",
                 icon=":material/block:")
    lignes = {"Planning valide (vérificateur indépendant)": [], "Soutenances planifiées": [],
              "Résultat du solveur": [], "Déplacées par rapport au résultat initial": [], "Temps de calcul": []}
    for m in ("cpsat", "contract_net"):
        r = test["resultats"][m]
        lignes["Planning valide (vérificateur indépendant)"].append("oui" if r["valide"] else "non")
        lignes["Soutenances planifiées"].append(f"{r['placees']} / {r['total']}")
        lignes["Résultat du solveur"].append(r["statut_solveur"] or ("complet" if r["placees"] == r["total"]
                                                                       else "incomplet"))
        lignes["Déplacées par rapport au résultat initial"].append(
            "non applicable" if r["deplacees_vs_initial"] is None else str(r["deplacees_vs_initial"]))
        lignes["Temps de calcul"].append(f"{r['temps_s']:.2f} s")
    st.dataframe(pd.DataFrame(lignes, index=[f"{METHODES[m]}" for m in ("cpsat", "contract_net")]).T,
                 width="stretch")
    st.markdown("**Différences avec le scénario initial**")
    st.markdown("\n".join(f"- {d}" for d in test["differences"]))
    if test["debloquees"]:
        st.caption("Soutenance(s) qui retrouvent au moins un créneau commun : " + ", ".join(test["debloquees"]) + ".")
    with st.expander("Détails techniques du test"):
        for m in ("cpsat", "contract_net"):
            r = test["resultats"][m]
            st.caption(f"{METHODES[m]} : violations {r['violations'] or 'aucune'} · préférences respectées "
                       f"{pourcent(r['taux_souples'])} · score Z {r['score_Z']} · accord avec le contrôle interne : "
                       f"{'oui' if r['accord_verificateur'] else 'NON'}")
        st.caption("Test réalisé sur une copie temporaire : aucune donnée enregistrée n'a été modifiée.")


def assistant_conflits(taille: str, graine: int, exe: dict, a_jour: bool, date_debut, limite: float) -> None:
    ss = st.session_state
    section("Résoudre les conflits")
    if not a_jour:
        explication(operations.expliquer_impossibilite(exe))
        st.info("Les données ont changé depuis cette génération : générez à nouveau pour analyser les conflits "
                "actuels.", icon=":material/info:")
        return
    analyse = variantes.analyser(taille, graine, exe)
    _chiffres(exe, analyse)
    st.markdown("**Soutenances qui posent problème et raisons précises**")
    explication(analyse["explication"])

    section("Comment résoudre ce problème ?")
    if not analyse["propositions"]:
        st.caption("Aucune piste simple n'a été identifiée automatiquement (combinaison de contraintes). "
                   "Réduisez des indisponibilités ou revoyez des préférences strictes, puis générez à nouveau.")
        return
    st.caption("Ce sont des pistes, pas des garanties : chacune se teste sur une copie temporaire des données. "
               "Rien n'est modifié sans votre confirmation explicite.")
    tests = ss.setdefault("variantes_tests", {})
    for p in analyse["propositions"]:
        cle = f"{exe['id']}::{p['id']}::{p['titre']}"
        with st.container(border=True):
            st.caption(CATEGORIES[p["categorie"]])
            st.markdown(f"**{p['titre']}**")
            st.markdown(f"*Pourquoi cela pourrait fonctionner :* {p['pourquoi']}")
            st.caption(f"Personnes concernées : {', '.join(p['concernes'])}. {p['condition']}")
            if cle not in tests:
                if st.button("Tester cette solution", key=f"tester_{p['id']}", icon=":material/science:"):
                    with st.spinner("Test de la variante : CP-SAT, Contract Net, vérification indépendante…"):
                        tests[cle] = variantes.tester(taille, graine, [p["modification"]], exe, date_debut,
                                                      min(limite, 10.0))
                    st.rerun()
                continue
            test = tests[cle]
            _resultat_test(test)
            b = st.columns([1.2, 3])
            if b[0].button("Abandonner cette variante", key=f"abandon_{p['id']}", icon=":material/close:"):
                del tests[cle]
                st.rerun()
            if test["valide"]:
                with b[1].form(f"enregistrer_{p['id']}", border=False):
                    confirmation = st.text_input("Confirmation obtenue (qui, quand, comment)", key=f"conf_{p['id']}",
                                                 placeholder="Ex. : accord de l'Enseignant 01 par courriel le 11/12")
                    accord = st.checkbox("Je confirme cette modification et souhaite l'enregistrer",
                                         key=f"accord_{p['id']}")
                    ok = st.form_submit_button("Enregistrer la variante et générer le planning", type="primary",
                                               icon=":material/save:")
                if ok:
                    if not (accord and confirmation.strip()):
                        st.warning("Indiquez la confirmation obtenue et cochez la case pour enregistrer.")
                    else:
                        with st.spinner("Enregistrement de la variante et génération du planning…"):
                            r = variantes.enregistrer(taille, graine, [p["modification"]], confirmation, test, exe,
                                                      date_debut, limite)
                        ss.variantes_tests = {}
                        ss.execution_affichee = r["execution"]["id"]
                        st.toast(f"Variante {r['variante']['id']} enregistrée.")
                        st.rerun()
