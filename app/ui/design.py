"""Composants du design commun : en-tête de page, titre d'étape, état vide, présentation des deux méthodes,
résultats comparés. Toutes les pages les utilisent pour garder les mêmes conventions."""

from __future__ import annotations

from html import escape

import pandas as pd
import streamlit as st

from ui.composants import pourcent

# Les deux approches comparées par le PFA : nom, rôle en clair, couleur de badge (identique partout).
METHODES = {
    "cpsat": {"nom": "CP-SAT", "role": "optimisation centralisée", "badge": "blue",
              "explication": "Un solveur reçoit toutes les données et cherche le meilleur planning d'un seul coup."},
    "contract_net": {"nom": "Contract Net", "role": "négociation entre agents", "badge": "violet",
                     "explication": "Chaque enseignant et chaque salle est un agent : un coordinateur lance des "
                                    "appels d'offres, les agents proposent, le meilleur créneau est attribué."},
}


def nom_methode(m: str) -> str:
    return f"{METHODES[m]['nom']} ({METHODES[m]['role']})"


def entete_page(surtitre: str, titre: str, description: str) -> None:
    st.html(f'<div class="pfa-surtitre">{escape(surtitre)}</div>')
    st.title(titre)
    st.html(f'<div class="pfa-soustitre">{description}</div>')


def etape(numero: int, titre: str, consigne: str) -> None:
    st.html(f'<div class="pfa-etape"><span class="num">{numero}</span><span class="tit">{escape(titre)}</span></div>'
            f'<div class="pfa-consigne">{consigne}</div>')


def sous_titre(texte: str) -> None:
    st.html(f'<div class="pfa-section">{escape(texte)}</div>')


def aide(texte: str) -> None:
    st.html(f'<div class="pfa-aide">{texte}</div>')


def etat_vide(message: str, detail: str = "") -> None:
    st.html(f'<div class="pfa-vide"><b>{escape(message)}</b>' + (f"<br>{detail}" if detail else "") + "</div>")


def titre_methode(m: str) -> None:
    st.html(f'<div class="pfa-methode {m}">{METHODES[m]["nom"]}<small>{METHODES[m]["role"]}</small></div>')


def badge_validite(valide: bool) -> None:
    if valide:
        st.badge("Valide (vérificateur indépendant)", icon=":material/verified:", color="green")
    else:
        st.badge("Non valide", icon=":material/error:", color="red")


def resume_methode(m: str, v: dict, deplacees: bool = False) -> None:
    """Carte d'une méthode : validité contrôlée, puis les mesures demandées par le cahier des charges (A2)."""
    with st.container(border=True):
        titre_methode(m)
        badge_validite(v["valide"])
        lignes = [("Soutenances placées", f"{v['placees']} / {v['total']}"),
                  ("Préférences satisfaites", pourcent(v["taux_souples"]) if v["valide"] else "—"),
                  ("Pénalités (plus bas = mieux)", "—" if not v["valide"] or v["score_Z"] is None else v["score_Z"]),
                  ("Temps de calcul", f"{v['temps_s']:.2f} s"),
                  ("Messages échangés", "— (calcul centralisé)" if m == "cpsat" else v.get("messages", "—"))]
        if deplacees:
            lignes.insert(1, ("Soutenances déplacées", v.get("nb_deplacees", "—") if v["valide"] else "—"))
        if m == "cpsat" and v.get("statut_solveur"):
            lignes.append(("Statut du solveur", {"OPTIMAL": "optimum prouvé", "FEASIBLE": "solution trouvée, "
                                                 "optimum non prouvé dans le temps alloué"}.get(
                v["statut_solveur"], v["statut_solveur"])))
        st.html("<table style='width:100%;font-size:0.92rem;border-collapse:collapse'>" + "".join(
            f"<tr><td style='color:#475569;padding:3px 0'>{escape(str(a))}</td>"
            f"<td style='text-align:right;font-weight:600;padding:3px 0'>{escape(str(b))}</td></tr>"
            for a, b in lignes) + "</table>")


def tableau_comparatif(execution: dict) -> pd.DataFrame:
    """Une ligne par mesure, une colonne par méthode (même présentation partout)."""
    replan = execution["type"] == "replanification"
    lignes = {}
    for m in ("cpsat", "contract_net"):
        v = execution["verdicts"][m]
        col = {"Planning valide": "oui" if v["valide"] else "non",
               "Soutenances placées": f"{v['placees']} / {v['total']}",
               "Préférences satisfaites": pourcent(v["taux_souples"]) if v["valide"] else "—",
               "Pénalités (plus bas = mieux)": "—" if not v["valide"] or v["score_Z"] is None else str(v["score_Z"]),
               "Temps de calcul": f"{v['temps_s']:.2f} s",
               "Messages échangés": "—" if m == "cpsat" else str(v.get("messages", "—"))}
        if replan:
            col["Soutenances déplacées"] = str(v.get("nb_deplacees", "—")) if v["valide"] else "—"
        lignes[METHODES[m]["nom"]] = col
    return pd.DataFrame(lignes)
