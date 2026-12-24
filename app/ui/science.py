"""Espace scientifique : lecture des résultats HISTORIQUES (results/experiences/) et graphiques.

Tous les chiffres affichés viennent des fichiers de résultats (results/experiences/, runs/)
ou d'une exécution en direct des modules du projet. Aucun chiffre n'est saisi ici.
"""

from __future__ import annotations

import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]       # racine du projet (app/ui/science.py)
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

import altair as alt  # noqa: E402
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from planif import demo  # noqa: E402
from ui.composants import METHODES  # noqa: E402  (mêmes libellés partout)

SOURCES = {"reference": "Référence (JSON)", "texte": "Texte traduit (qwen2.5:3b)"}
JEUX = {"generateur": "Phrases du générateur", "gold": "Phrases du jeu annoté"}
ORDRE_TAILLES = ["petite", "moyenne", "grande"]
COULEURS = alt.Scale(domain=list(METHODES.values()), range=["#2563EB", "#6D28D9"])


@st.cache_data(show_spinner=False)
def resultats() -> dict:
    return demo.charger_resultats()


def manque(cle: str, quoi: str) -> bool:
    """Affiche un message explicite si un fichier de résultats manque. Renvoie True s'il manque."""
    if resultats()[cle] is None:
        st.warning(f"Résultats introuvables : {quoi}. Lancez l'expérience correspondante (voir README) "
                   "puis rechargez la page.")
        return True
    return False


def source_fichier(cle: str) -> None:
    nom = resultats()["fichiers"].get(cle)
    if nom:
        st.caption(f"Source : `{nom}`")


def moyenne_ecart(serie: pd.Series, fmt: str = "{:.1f}", pct: bool = False) -> str:
    s = serie.dropna()
    if s.empty:
        return "n/a"
    f = (lambda v: f"{v:.0%}") if pct else (lambda v: fmt.format(v))
    return f(s.mean()) + (f" ± {f(s.std())}" if len(s) > 1 else "")


def lignes_nlp() -> pd.DataFrame:
    df = pd.DataFrame(resultats()["nlp"]["lignes"])
    df["Méthode"] = df["methode"].map(METHODES)
    df["Préférences"] = df["source_preferences"].map(SOURCES)
    df["Phrases"] = df["jeu_phrases"].map(JEUX)
    df["Taille"] = pd.Categorical(df["taille"], ORDRE_TAILLES, ordered=True)
    return df


def lignes_perturbation() -> pd.DataFrame:
    df = pd.DataFrame(resultats()["perturbation"]["lignes"])
    df["Méthode"] = df["methode"].map(METHODES)
    df["Taille"] = pd.Categorical(df["taille"], ORDRE_TAILLES, ordered=True)
    return df


def agreger_df(df: pd.DataFrame, cles: list[str], mesure: str) -> pd.DataFrame:
    """Moyenne et écart-type par groupe (valeurs absentes exclues, comme planif.synthese)."""
    g = df.groupby(cles, observed=True)[mesure].agg(["mean", "std", "count"]).reset_index()
    return g.rename(columns={"mean": "moyenne", "std": "ecart_type", "count": "n"})


def barres(df: pd.DataFrame, mesure: str, titre: str, axe: str, log: bool = False,
           pct: bool = False, colonne: str | None = None) -> alt.Chart:
    """Barres groupées par taille et méthode, avec barre d'erreur (± écart-type entre graines).

    Rendu SVG (et non canvas, défaut de Vega) avec une description textuelle : évite
    l'affichage parasite du mot « canvas » quand le canvas n'est pas rendu.
    """
    cles = ["Taille", "Méthode"] + ([colonne] if colonne else [])
    a = agreger_df(df, cles, mesure).dropna(subset=["moyenne"])
    a["bas"] = (a["moyenne"] - a["ecart_type"].fillna(0)).clip(lower=1e-4 if log else None)
    a["haut"] = a["moyenne"] + a["ecart_type"].fillna(0)
    a["Taille"] = a["Taille"].astype(str)
    echelle = alt.Scale(type="log") if log else alt.Scale(zero=True)
    format_y = ".0%" if pct else ("~s" if log else ",.2~f")
    base = alt.Chart(a).encode(
        x=alt.X("Taille:N", sort=ORDRE_TAILLES, title=None),
        xOffset=alt.XOffset("Méthode:N"),
        color=alt.Color("Méthode:N", scale=COULEURS, legend=alt.Legend(orient="bottom", title=None)))
    tooltip = ["Taille", "Méthode", alt.Tooltip("moyenne:Q", format=".3f"),
               alt.Tooltip("ecart_type:Q", format=".3f", title="écart-type"), "n"] + ([colonne] if colonne else [])
    graphe = (base.mark_bar().encode(y=alt.Y("moyenne:Q", title=axe, scale=echelle, axis=alt.Axis(format=format_y)),
                                     tooltip=tooltip)
              + base.mark_rule(color="#333").encode(y="bas:Q", y2="haut:Q"))
    if colonne:
        graphe = graphe.facet(column=alt.Column(f"{colonne}:N", title=None))
    return graphe.properties(title=titre, description=titre,
                             usermeta={"embedOptions": {"renderer": "svg"}})


# ---------------------------------------------------------------------------
# Graphiques en barres HTML (sans canvas ni JavaScript) : rendu net, identique à l'écran et en capture.
# ---------------------------------------------------------------------------
COULEUR_METHODE = {"cpsat": "#2563EB", "contract_net": "#6D28D9"}


def moyennes(df: pd.DataFrame, mesure: str) -> pd.DataFrame:
    """Moyenne et écart-type par taille et méthode (valeurs absentes exclues)."""
    return agreger_df(df, ["taille", "methode"], mesure)


def barres_html(df: pd.DataFrame, mesure: str, titre: str, fmt=lambda v: f"{v:.1f}", note: str = "",
                methodes: tuple = ("cpsat", "contract_net")) -> str:
    """Barres horizontales groupées par taille (une barre par méthode), valeur moyenne ± écart-type."""
    from html import escape
    a = moyennes(df, mesure)
    a = a[a["methode"].isin(methodes)].dropna(subset=["moyenne"])
    vmax = float(a["moyenne"].max()) if not a.empty else 1.0
    lignes = []
    for taille in ORDRE_TAILLES:
        bloc = a[a["taille"] == taille]
        if bloc.empty:
            continue
        lignes.append(f'<div style="font-size:12px;color:#475569;margin:8px 0 3px">{taille.capitalize()}</div>')
        for m in methodes:
            l = bloc[bloc["methode"] == m]
            if l.empty:
                continue
            v, e = float(l["moyenne"].iloc[0]), l["ecart_type"].iloc[0]
            largeur = max(1.5, 100 * v / vmax) if vmax else 0
            texte = fmt(v) + (f" ± {fmt(float(e))}" if pd.notna(e) and len(df) > 1 and float(e) > 0 else "")
            lignes.append(
                f'<div style="display:flex;align-items:center;gap:8px;margin:2px 0">'
                f'<span style="width:86px;font-size:12px;color:{COULEUR_METHODE[m]};font-weight:600">'
                f'{escape(METHODES[m])}</span>'
                f'<span style="flex:1;background:#F1F5F9;border-radius:4px;height:14px">'
                f'<span style="display:block;width:{largeur:.1f}%;height:14px;border-radius:4px;'
                f'background:{COULEUR_METHODE[m]}"></span></span>'
                f'<span style="width:110px;font-size:12px;text-align:right;font-variant-numeric:tabular-nums">'
                f'{escape(texte)}</span></div>')
    pied = f'<div style="font-size:11.5px;color:#64748B;margin-top:6px">{escape(note)}</div>' if note else ""
    return (f'<div style="border:1px solid #E2E8F0;border-radius:10px;background:#fff;padding:12px 14px">'
            f'<div style="font-weight:600;font-size:14px;margin-bottom:2px">{escape(titre)}</div>'
            + "".join(lignes) + pied + "</div>")


def chiffres_html(elements: list[tuple[str, str]]) -> str:
    """Rangée de chiffres clés (libellé, valeur), sobre."""
    from html import escape
    cases = "".join(f'<div style="flex:1;min-width:120px;border:1px solid #E2E8F0;border-radius:10px;background:#fff;'
                    f'padding:10px 12px"><div style="font-size:12px;color:#64748B">{escape(l)}</div>'
                    f'<div style="font-size:20px;font-weight:650;color:#0F172A">{escape(v)}</div></div>'
                    for l, v in elements)
    return f'<div style="display:flex;gap:10px;flex-wrap:wrap">{cases}</div>'


# ---------------------------------------------------------------------------
# Traces d'exécution historiques (runs/<run_id>.json) : métriques enregistrées par planif.evaluation mais
# absentes des fichiers d'expérience (écart de regroupement, optimum prouvé, tours, messages par type).
# Lecture seule.
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner=False)
def traces_runs(run_ids: tuple[str, ...]) -> dict[str, dict]:
    import json
    sortie = {}
    for rid in run_ids:
        f = RACINE / "runs" / f"{rid}.json"
        if f.exists():
            try:
                sortie[rid] = json.loads(f.read_text(encoding="utf-8"))["resultats"]
            except (OSError, ValueError, KeyError):
                continue
    return sortie


def tableau_metriques_html(groupes: list[tuple[str, list[tuple[str, str, dict]]]]) -> str:
    """groupes = [(nom du groupe, [(métrique, définition, {(taille, méthode): texte})])].
    Colonnes : Petite / Moyenne / Grande, chacune CP-SAT | Contract Net."""
    from html import escape
    td = "padding:5px 8px;border-top:1px solid #F1F5F9;font-size:12.5px;text-align:center;" \
         "font-variant-numeric:tabular-nums"
    tete = ('<tr><th style="text-align:left;padding:6px 8px;font-size:12px;color:#64748B;font-weight:600">Métrique</th>'
            + "".join(f'<th colspan="2" style="padding:6px 8px;font-size:12px;color:#0F172A">{t.capitalize()}</th>'
                      for t in ORDRE_TAILLES) + "</tr><tr><th></th>"
            + "".join(f'<th style="padding:2px 8px;font-size:11px;color:{COULEUR_METHODE[m]}">{escape(METHODES[m])}</th>'
                      for _ in ORDRE_TAILLES for m in ("cpsat", "contract_net")) + "</tr>")
    corps = []
    for groupe, lignes in groupes:
        corps.append(f'<tr><td colspan="7" style="padding:10px 8px 4px;font-weight:700;font-size:12.5px;'
                     f'color:#2563EB;text-transform:uppercase;letter-spacing:.04em">{escape(groupe)}</td></tr>')
        for nom, definition, valeurs in lignes:
            cellules = "".join(f'<td style="{td}">{escape(valeurs.get((t, m), "—"))}</td>'
                               for t in ORDRE_TAILLES for m in ("cpsat", "contract_net"))
            corps.append(f'<tr><td style="padding:5px 8px;border-top:1px solid #F1F5F9;text-align:left">'
                         f'<div style="font-size:12.5px;font-weight:600">{escape(nom)}</div>'
                         f'<div style="font-size:11.5px;color:#64748B">{escape(definition)}</div></td>{cellules}</tr>')
    return (f'<div style="border:1px solid #E2E8F0;border-radius:10px;background:#fff;overflow:hidden">'
            f'<table style="width:100%;border-collapse:collapse;table-layout:fixed">'
            f'<colgroup><col style="width:34%">' + '<col style="width:11%">' * 6 + '</colgroup>'
            f'<thead style="background:#F8FAFC">{tete}</thead><tbody>{"".join(corps)}</tbody></table></div>')
