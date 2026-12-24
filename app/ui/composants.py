"""Composants visuels réutilisés par les espaces de l'application (en-têtes, badges, cartes de résultat,
plannings filtrables, comparaison des méthodes, explications)."""

from __future__ import annotations

import copy
from datetime import date

import pandas as pd
import streamlit as st

from planif.dates import date_fr, details_soutenances, jour_semaine
from planif.modele import Instance
from planif.nlp.schema import DEBUT_CRENEAU
from planif.temps import hhmm, minutes
from ui.calendrier import calendrier_html

METHODES = {"cpsat": "CP-SAT", "contract_net": "Contract Net"}


# ----------------------------------------------------------------- textes
def entete(surtitre: str, titre: str, sous_titre: str) -> None:
    st.html(f'<div class="pfa-surtitre">{surtitre}</div>')
    st.title(titre)
    st.html(f'<div class="pfa-soustitre">{sous_titre}</div>')


def section(titre: str) -> None:
    st.html(f'<div class="pfa-section">{titre}</div>')


def aide(texte: str) -> None:
    st.html(f'<div class="pfa-aide">{texte}</div>')


def pourcent(x) -> str:
    return "n/a" if x is None or (isinstance(x, float) and pd.isna(x)) else f"{x:.0%}"


def date_lisible(iso: str) -> str:
    """« 2026-12-10T04:17:48 » → « 10/12/2026 à 04:17 » (jamais d'heure tronquée)."""
    if not iso:
        return "—"
    jour, _, heure = iso.partition("T")
    a, m, j = jour.split("-")
    return f"{j}/{m}/{a} à {heure[:5]}" if heure else f"{j}/{m}/{a}"


MODELES_LIBELLES = {"v2-30min": "soutenances de 30 min", "v1-60min": "ancien modèle, créneaux d'1 h"}


# ----------------------------------------------------------------- statuts
def badge_verificateur(valide: bool) -> None:
    if valide:
        st.badge("Valide — vérificateur indépendant", icon=":material/verified:", color="green")
    else:
        st.badge("Non valide — vérificateur indépendant", icon=":material/error:", color="red")


def badge_solveur(statut: str | None) -> None:
    textes = {"OPTIMAL": ("OPTIMAL · optimum prouvé", "blue"),
              "FEASIBLE": ("FEASIBLE · solution trouvée, optimum non prouvé", "orange"),
              "INFEASIBLE": ("INFEASIBLE · aucun planning possible (prouvé)", "red"),
              "UNKNOWN": ("UNKNOWN · aucune solution dans la limite", "red")}
    texte, couleur = textes.get(statut, (str(statut), "gray"))
    st.badge(texte, color=couleur)


def badge_saisie(statut: str) -> None:
    texte, couleur = {"en_attente": ("En attente de validation", "orange"), "confirmee": ("Confirmée", "green"),
                      "rejetee": ("Rejetée", "red")}[statut]
    st.badge(texte, color=couleur)


# ----------------------------------------------------------------- résultats
def carte_resultat(methode: str, verdict: dict, extra: dict | None = None) -> None:
    """Trois notions distinctes : exécution terminée / solution trouvée / planning validé par le vérificateur."""
    with st.container(border=True):
        st.subheader(METHODES[methode])
        b = st.container(horizontal=True)
        with b:
            st.badge("Exécution terminée", icon=":material/check:", color="gray")
            if methode == "cpsat":
                badge_solveur(verdict.get("statut_solveur"))
            else:
                complet = verdict["placees"] == verdict["total"]
                st.badge("Toutes les soutenances placées" if complet else "Planning incomplet",
                         color="blue" if complet else "orange")
            badge_verificateur(verdict["valide"])
        c = st.columns(3)
        c[0].metric("Soutenances planifiées", f"{verdict['placees']} / {verdict['total']}")
        c[1].metric("Violations strictes", verdict["violations_dures"])
        c[2].metric("Préférences satisfaites", pourcent(verdict["taux_souples"]),
                    help="Part des préférences souples respectées (planning valide seulement).")
        c = st.columns(3)
        c[0].metric("Score Z", "n/a" if verdict["score_Z"] is None else verdict["score_Z"],
                    help="Points de pénalité ; plus bas = meilleur.")
        c[1].metric("Temps", f"{verdict['temps_s']:.3f} s")
        c[2].metric("Messages échangés", "—" if verdict.get("messages") is None else verdict["messages"],
                    help="Contract Net seulement (CP-SAT est centralisé).")
        for libelle, valeur in (extra or {}).items():
            st.caption(f"{libelle} : {valeur}")


METHODES_ADMIN = {"cpsat": "optimisation globale (CP-SAT)", "contract_net": "négociation entre agents (Contract Net)"}
ETATS = {"valide": ("Valide", "green"), "a_revoir": ("À revoir", "orange"), "en_attente": ("En attente", "blue"),
         "invalide": ("Invalide", "red"), "aucun": ("Aucun", "gray")}


def comparaison_methodes(execution: dict, recommandee: str | None = None) -> None:
    """Comparaison lisible des deux méthodes d'une même exécution (génération ou replanification),
    puis le détail technique replié. Seul endroit de comparaison de l'application avec la page Plannings."""
    lignes = {"Planning utilisable": [], "Soutenances planifiées": [], "Préférences respectées": [],
              "Pénalités (plus bas = mieux)": [], "Temps de calcul": []}
    replan = execution["type"] == "replanification"
    if replan:
        lignes["Soutenances déplacées"] = []
    for m in ("cpsat", "contract_net"):
        v = execution["verdicts"][m]
        lignes["Planning utilisable"].append("oui" if v["valide"] else "non")
        lignes["Soutenances planifiées"].append(f"{v['placees']} / {v['total']}")
        lignes["Préférences respectées"].append(pourcent(v["taux_souples"]) if v["valide"] else "—")
        lignes["Pénalités (plus bas = mieux)"].append("—" if not v["valide"] or v["score_Z"] is None
                                                       else str(v["score_Z"]))
        lignes["Temps de calcul"].append(f"{v['temps_s']:.2f} s")
        if replan:
            lignes["Soutenances déplacées"].append(str(v.get("nb_deplacees", "—")) if v["valide"] else "—")
    noms = [("A — " if m == "cpsat" else "B — ") + METHODES_ADMIN[m]
            + (" ★" if m == recommandee else "") for m in ("cpsat", "contract_net")]
    st.dataframe(pd.DataFrame(lignes, index=noms).T, width="stretch")
    if recommandee:
        st.caption("★ version proposée : planning valide avec le moins de pénalités. Les deux méthodes ont reçu "
                   "exactement les mêmes données.")
    with st.expander("Détails techniques des deux méthodes"):
        cols = st.columns(2)
        for col, m in zip(cols, ("cpsat", "contract_net")):
            with col:
                carte_resultat(m, execution["verdicts"][m], {"Planning": execution["plannings"][m]})


def explication(exp: dict) -> None:
    """Pourquoi aucun planning valide n'existe, en langage simple (operations.expliquer_impossibilite)."""
    for b in exp["bloquees"]:
        st.markdown(f"**{b['etudiant']}** ne peut pas être placé(e) : il n'existe aucun moment où les trois "
                    "membres du jury sont tous disponibles.")
        st.markdown("\n".join(f"- {j['nom']} : " + ("; ".join(j["raisons"]) or "disponible") for j in b["jury"]))
    for s in exp["surcharges"]:
        st.markdown(f"- {s['nom']} doit siéger à {s['charge']} soutenances mais n'a que "
                    f"{s['libres']} créneau(x) possible(s).")
    if not exp["bloquees"] and not exp["surcharges"]:
        st.markdown("Chaque jury, pris séparément, a encore des moments libres, mais ensemble les soutenances "
                    "se disputent les mêmes créneaux : il n'y a pas de place pour tout le monde.")


def libelle_version(plan: dict, reference: str | None = None) -> str:
    """« Version initiale · A — CP-SAT » / « Replanification du 10/12/2026 à 17:14 · B — Contract Net »."""
    nature = "Version initiale" if not plan.get("parent") else f"Replanification du {date_lisible(plan['date'])}"
    lettre = "A — CP-SAT" if plan["methode"] == "cpsat" else "B — Contract Net"
    etat = "" if plan["verification"]["valide"] else " (non valide)"
    return f"{nature} · {lettre}{etat}" + (" · ★ référence" if plan["id"] == reference else "")


def dates_du_planning(plan: dict) -> dict[str, str] | None:
    """Dates réelles enregistrées avec un planning (None pour les anciens enregistrements)."""
    return (plan.get("calendrier") or {}).get("dates")


def periode_session(dates: dict[str, str] | None) -> str | None:
    """« du Lundi 14/12/2026 au Mercredi 16/12/2026 » (jours calculés depuis les dates)."""
    if not dates:
        return None
    ds = sorted(date.fromisoformat(x) for x in dates.values())
    return f"du {jour_semaine(ds[0])} {date_fr(ds[0])} au {jour_semaine(ds[-1])} {date_fr(ds[-1])}"


def tableau_soutenances(inst: Instance, planning: dict, dates: dict[str, str] | None) -> pd.DataFrame:
    """Détails des soutenances : données structurées (date, heures, étudiants, jury, salle) + intitulé."""
    titres = {s.id: s.titre for s in inst.soutenances}
    return pd.DataFrame([{
        "Soutenance": d["soutenance"], "Intitulé": d["intitule"],
        "Date": date_fr(date.fromisoformat(d["date"])) if d["date"] else "—", "Jour": d["jour_semaine"],
        "Début": d["debut"], "Fin": d["fin"], "Étudiant(s)": ", ".join(d["etudiants"]),
        "Jury": ", ".join(m["nom"] + (" (encadrant)" if m["role"] == "encadrant" else "") for m in d["jury"]),
        "Salle": d["salle"], "Sujet": titres[d["soutenance"]]} for d in details_soutenances(inst, planning, dates)])


def vue_planning(inst: Instance, planning: dict, cle: str, deplacees=frozenset(), indisponibles=frozenset(),
                 dates: dict[str, str] | None = None) -> None:
    """Planning sous deux formes : calendrier visuel (cartes) et tableau détaillé, filtrables par jour et par
    salle (lisibilité des grandes tailles), avec export CSV de la liste affichée (sans dépendance)."""
    if not planning.get("affectations"):
        st.warning("Aucun planning à afficher : aucune soutenance n'a pu être placée.")
        return
    f = st.columns([1.3, 3, 2.2], vertical_alignment="bottom")
    vue = f[0].segmented_control("Affichage", ["Calendrier", "Liste détaillée"], default="Calendrier",
                                 required=True, key=f"vue_{cle}", label_visibility="collapsed")

    def libelle_jour(j: str) -> str:
        if j == "tous":
            return "Tous les jours"
        lib = next(x["libelle"] for x in inst.jours if x["id"] == j).capitalize()
        iso = (dates or {}).get(j)
        return f"{lib} {date_fr(date.fromisoformat(iso))}" if iso else lib
    jour = f[1].segmented_control("Jour", ["tous"] + [j["id"] for j in inst.jours], format_func=libelle_jour,
                                  default="tous", required=True, key=f"jour_{cle}", label_visibility="collapsed")
    noms_salles = {r.id: r.nom for r in inst.salles}
    salles = f[2].multiselect("Salles", list(noms_salles), default=list(noms_salles), format_func=noms_salles.get,
                              key=f"salles_{cle}", placeholder="Toutes les salles")
    salles = set(salles or noms_salles)
    jour_de = {c.id: c.jour for c in inst.creneaux}
    filtre = {**planning, "affectations": [a for a in planning["affectations"] if a["salle"] in salles
                                           and (jour == "tous" or jour_de[a["creneau"]] == jour)]}
    if jour == "tous":
        inst_vue = inst
    else:
        inst_vue = copy.copy(inst)
        inst_vue.jours = [j for j in inst.jours if j["id"] == jour]
        inst_vue.creneaux = [c for c in inst.creneaux if c.jour == jour]
    st.caption(texte_repartition(inst, planning, dates))
    if deplacees:
        st.caption(f"{len(deplacees)} soutenance(s) déplacée(s) par rapport à la version précédente : en orange "
                   "dans le calendrier, colonne « Déplacée » dans la liste.")
    if vue == "Liste détaillée":
        df = tableau_soutenances(inst, filtre, dates)
        if deplacees and not df.empty:
            df.insert(0, "Déplacée", df["Soutenance"].isin(deplacees).map({True: "oui", False: ""}))
        st.dataframe(df, hide_index=True, width="stretch", height=min(42 + 35 * max(len(df), 1), 460))
        st.download_button("Exporter la liste affichée (CSV)", df.to_csv(index=False, sep=";").encode("utf-8-sig"),
                           file_name=f"planning_{cle}.csv", mime="text/csv", icon=":material/download:",
                           key=f"csv_{cle}")
    else:
        st.html(calendrier_html(inst_vue, filtre, frozenset(deplacees), frozenset(indisponibles), dates=dates))
        if not dates:
            st.caption("Ancien enregistrement : aucune date réelle n'avait été choisie, seuls les jours sont affichés.")
    non = planning.get("non_planifiees") or []
    if non:
        st.caption("Non planifiées : " + " ; ".join(f"{n['soutenance']} ({n['cause']})" for n in non[:6]))


def libelle_cible(regle: dict) -> str:
    morceaux = [", ".join(regle.get("jours") or [])]
    if regle.get("periodes"):
        morceaux.append(", ".join(p.replace("apres-midi", "après-midi") for p in regle["periodes"]))
    if regle.get("creneaux"):        # numéros du schéma = heures (grille d'1 h)
        morceaux.append(", ".join(f"{DEBUT_CRENEAU[i]}–{hhmm(minutes(DEBUT_CRENEAU[i]) + 60)}"
                                  for i in regle["creneaux"]))
    texte = " · ".join(m for m in morceaux if m)
    return texte or "—"


def texte_repartition(inst: Instance, planning: dict, dates: dict[str, str] | None = None) -> str:
    """« Répartition par jour (cible 12) : Jeudi 24/12 12 · Vendredi 25/12 14 (+2) … — écart total 2 »."""
    from planif.operations import repartition_par_jour
    r = repartition_par_jour(inst, planning)
    cible = (str(r["cible_basse"]) if r["cible_basse"] == r["cible_haute"]
             else f"{r['cible_basse']} à {r['cible_haute']}")
    morceaux = []
    for j in inst.jours:
        k, iso = r["par_jour"][j["id"]], (dates or {}).get(j["id"])
        nom = j["libelle"].capitalize() + (f" {date_fr(date.fromisoformat(iso))[:5]}" if iso else "")
        signe = "" if not r["ecarts"][j["id"]] else (f" (+{k - r['cible_haute']})" if k > r["cible_haute"]
                                                    else f" (−{r['cible_basse'] - k})")
        morceaux.append(f"{nom} {k}{signe}")
    return (f"Répartition par jour (cible {cible}) : " + " · ".join(morceaux)
            + f" — écart total à la cible : {r['ecart_total']}.")


CATEGORIES_REGLE = {"eviter": "Créneau à éviter", "souhaiter": "Créneau souhaité", "regrouper": "Regroupement"}
FORCES = {"faible": "priorité faible", "moyenne": "priorité moyenne", "forte": "priorité forte"}


def libelle_preference(p, inst: Instance) -> str:
    """Quand s'applique une modele.Preference : jours de la SESSION (noms réels des données), périodes et heures.
    Un regroupement ne vise aucun créneau : il porte sur l'ensemble des jours de l'enseignant."""
    if p.type == "regrouper":
        return "sur l'ensemble de ses jours de soutenance"
    noms = {j["id"]: j["libelle"] for j in inst.jours}
    cren = {c.id: c for c in inst.creneaux}
    heures = sorted({(cren[c].jour, cren[c].debut, cren[c].fin) for c in p.cible.creneaux if c in cren})
    morceaux = [", ".join(noms.get(j, j) for j in p.cible.jours),
                ", ".join(x.replace("apres-midi", "après-midi") for x in p.cible.periodes),
                ", ".join(f"{noms.get(j, j)} {d}–{f}" for j, d, f in heures)]
    return " · ".join(m for m in morceaux if m) or "toute la session"


def regle_lisible(p, inst: Instance) -> str:
    """Règle interprétée, en langage simple : « Éviter : mardi · matin — souple, priorité forte »."""
    verbe = {"eviter": "Éviter", "souhaiter": "Souhaiter", "regrouper": "Regrouper ses soutenances"}[p.type]
    nature = "stricte (obligatoire)" if p.dure else f"souple, {FORCES.get(p.force, p.force)}"
    return f"{verbe} : {libelle_preference(p, inst)} — {nature}"
