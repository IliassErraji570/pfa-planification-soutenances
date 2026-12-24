"""Plannings : retrouver chaque planning, ses versions (replanifications), comparer CP-SAT et Contract Net,
choisir le planning de référence. Les fichiers de planning ne sont jamais modifiés."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from planif import operations  # noqa: E402
from planif.modele import preferences_depuis_dict  # noqa: E402
from ui.composants import (METHODES_ADMIN, MODELES_LIBELLES, comparaison_methodes, date_lisible,  # noqa: E402
                           dates_du_planning, entete, libelle_preference, libelle_version, periode_session,
                           section, vue_planning)

entete("Suivi", "Plannings", "Tous les plannings générés, leurs versions successives et le planning de référence.")
ss = st.session_state
generations = operations.lister_executions("generation")
if not generations:
    st.info("Aucun planning généré pour l'instant.", icon=":material/info:")
    st.page_link("vues/planifier.py", label="Planifier les soutenances", icon=":material/calendar_month:")
    st.stop()

reference = operations.planning_reference()


def racine_execution(plan_id: str) -> str:
    """Génération d'origine d'un planning (premier élément de sa famille de versions)."""
    return operations.famille(plan_id)[0]["execution"]


# --------------------------------------------------------------- 1. choix du planning
demande = ss.pop("plannings_selection", None)                   # ouverture depuis une autre page
cible = demande or reference
gen_ids = [e["id"] for e in generations]
if demande or ss.get("pl_generation") not in gen_ids:
    ss.pl_generation = racine_execution(cible) if cible else gen_ids[0]
    ss.pop("pl_version", None)
racine_reference = racine_execution(reference) if reference else None


def libelle_generation(gid: str) -> str:
    e = next(x for x in generations if x["id"] == gid)
    morceaux = [f"Planning du {date_lisible(e['date'])}", f"{e['verdicts']['cpsat']['total']} soutenances"]
    session = periode_session((e.get("calendrier") or {}).get("dates"))
    if session:
        morceaux.append(f"soutenances {session}")
    if operations.modele_execution(e) != operations.MODELE.nom:
        morceaux.append("ancien modèle 1 h")
    if not operations.planning_propose(e):
        morceaux.append("aucun planning valide")
    if racine_reference == gid:
        morceaux.append("★ contient la référence")
    return " · ".join(morceaux)


section("Planning")
gid = st.selectbox("Planning", gen_ids, format_func=libelle_generation, key="pl_generation",
                   label_visibility="collapsed")
generation = next(x for x in generations if x["id"] == gid)
versions = operations.famille(generation["plannings"]["cpsat"])
par_id = {p["id"]: p for p in versions}
if demande in par_id:
    ss.pl_version = demande
elif ss.get("pl_version") not in par_id:
    propose = operations.planning_propose(generation)
    ss.pl_version = (reference if reference in par_id
                     else generation["plannings"][propose] if propose else generation["plannings"]["cpsat"])

# --------------------------------------------------------------- 2. version
section("Version")
vid = st.selectbox("Version", list(par_id), format_func=lambda i: libelle_version(par_id[i], reference),
                   key="pl_version", label_visibility="collapsed")
plan = par_id[vid]
execution = operations.charger_execution(plan["execution"])
inst = operations.charger_instance(plan["instance_sha"])
v = plan["indicateurs"]
valide = plan["verification"]["valide"]
modele = operations.modele_execution(execution)

with st.container(border=True):
    b = st.container(horizontal=True)
    with b:
        st.badge("Valide" if valide else "Non valide", color="green" if valide else "red",
                 icon=":material/verified:" if valide else ":material/error:")
        if vid == reference:
            st.badge("Planning de référence", color="orange", icon=":material/star:")
        st.badge("30 min" if modele == "v2-30min" else "1 h (ancien)", color="blue" if modele == "v2-30min"
                 else "gray")
    infos = [MODELES_LIBELLES.get(modele, modele), f"{v['placees']} / {v['total']} soutenances planifiées",
             f"méthode : {METHODES_ADMIN[plan['methode']]}"]
    if plan.get("replanification"):
        infos.append(f"{plan['replanification']['nb_deplacees']} soutenance(s) déplacée(s) par rapport à la "
                     "version précédente")
    st.caption(" · ".join(infos))
    if dates_du_planning(plan):
        st.caption("Session " + periode_session(dates_du_planning(plan)) + ".")
    a = st.columns([1.5, 1.5, 2], vertical_alignment="center")
    utilisable = valide and modele == operations.MODELE.nom
    if utilisable and vid != reference:
        if a[0].button("Définir comme planning de référence", key=f"ref_{vid}", type="primary",
                       icon=":material/star:"):
            operations.definir_reference(vid)
            st.toast("Planning de référence enregistré.")
            st.rerun()
    if utilisable and a[1].button("Déclarer une absence imprévue", key=f"abs_{vid}", icon=":material/event_busy:"):
        ss.absences_preselection = vid
        st.switch_page("vues/absences.py")

if valide:
    vue_planning(inst, plan["planning"], f"pl_{vid}",
                 deplacees=frozenset((plan.get("replanification") or {}).get("deplacees", [])),
                 dates=dates_du_planning(plan))
else:
    st.error("Cette version n'est pas valide : elle ne doit pas être utilisée.", icon=":material/error:")
    with st.expander("Afficher cette version non valide (analyse seulement)"):
        vue_planning(inst, plan["planning"], f"pl_{vid}", dates=dates_du_planning(plan))

# --------------------------------------------------------------- 3. comparaison
section("Comparer CP-SAT et Contract Net")
st.caption("Pour " + ("la génération" if execution["type"] == "generation" else "la replanification")
           + f" du {date_lisible(execution['date'])} : mêmes données pour les deux méthodes.")
comparaison_methodes(execution, operations.planning_propose(execution))

# --------------------------------------------------------------- 4. versions
section("Versions de ce planning")
st.dataframe(pd.DataFrame([{
    "Version": libelle_version(p, reference), "Date": date_lisible(p["date"]),
    "Valide": "oui" if p["verification"]["valide"] else "non",
    "Déplacées": str((p.get("replanification") or {}).get("nb_deplacees", "—")),
    "Issue de": libelle_version(par_id[p["parent"]]) if p.get("parent") in par_id else "—"} for p in versions]),
    hide_index=True, width="stretch")

with st.expander("Détails de traçabilité"):
    noms = {x.id: x.nom for x in inst.enseignants}
    st.dataframe(pd.DataFrame({"": ["Exécution", "Planning", "Planning d'origine", "Données", "Code"],
                               "Valeur": [execution["id"], plan["id"], plan.get("parent") or "—",
                                          f"{execution['taille']}, graine {execution['graine']} "
                                          f"({execution['instance_sha']})", str(execution.get("commit", "—"))]}),
                 hide_index=True, width="stretch")
    if execution["preferences"]:
        prefs = preferences_depuis_dict({"preferences": execution["preferences"]}, inst)
        st.dataframe(pd.DataFrame([{"Enseignant": noms[p.enseignant], "Stricte": "oui" if p.dure else "non",
                                    "Quand": libelle_preference(p, inst), "Origine": p.texte_source} for p in prefs]),
                     hide_index=True, width="stretch")
