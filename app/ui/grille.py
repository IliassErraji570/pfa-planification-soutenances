"""Calendrier CLIQUABLE du planning (composant Streamlit v2 en ligne : HTML/CSS/JS, aucune dépendance).

Deux vues :
- « session » : une colonne par date, une ligne par créneau de 30 min, des cartes compactes (étudiant, salle) ;
- « jour »    : une colonne par salle pour une date, une carte par cellule (étudiant, jury).
Un clic sur une carte renvoie l'identifiant de la soutenance à Python (``resultat.clic``), qui ouvre la fenêtre
de détails. Les filtres (enseignant, recherche) mettent en évidence les soutenances concernées et atténuent les
autres ; les créneaux où l'enseignant filtré est indisponible sont hachurés. Toutes les données viennent de
``planif.dates.details_soutenances`` (instance + planning) : rien n'est saisi à la main.
"""

from __future__ import annotations

from datetime import date
from html import escape

import streamlit as st

from planif.dates import date_fr, jour_semaine
from planif.modele import Instance

CSS = """
.g { font-family: Inter, 'Segoe UI', Roboto, Arial, sans-serif; font-size: 12.5px; color: #1B2433; }
.g table { width: 100%; border-collapse: separate; border-spacing: 0; background: #fff;
  border: 1px solid #DCE3EC; border-radius: 10px; overflow: hidden; table-layout: fixed; }
.g th { background: #F1F4F8; color: #0B2545; font-weight: 600; padding: 8px 8px; text-align: left;
  border-bottom: 1px solid #DCE3EC; font-size: 12.5px; }
.g th.h, .g td.h { width: 64px; }
.g td { vertical-align: top; padding: 3px 4px; border-top: 1px solid #EEF2F6; height: 30px; }
.g td.h { color: #5B6B7F; font-weight: 600; white-space: nowrap; background: #FAFBFC; font-size: 11.5px; }
.g tr.pause td { background: #F5F7FA; color: #8A97A8; font-size: 10.5px; height: 14px; padding: 2px 8px;
  letter-spacing: .08em; text-transform: uppercase; }
.g td.indispo { background: repeating-linear-gradient(45deg, #F6F7F9, #F6F7F9 6px, #E4E7EC 6px, #E4E7EC 12px); }
.g .carte { display: block; width: 100%; text-align: left; margin: 0 0 3px 0; padding: 4px 6px; cursor: pointer;
  border-radius: 6px; background: #EEF4FB; border: 1px solid #D3E0EF; border-left: 3px solid #1565C0;
  font: inherit; color: inherit; line-height: 1.25; }
.g .carte:hover { background: #E1ECF8; border-color: #9DBBE0; }
.g .carte:focus-visible { outline: 2px solid #1565C0; outline-offset: 1px; }
.g .carte b { color: #0B2545; font-weight: 600; }
.g .carte .s { color: #5B6B7F; font-size: 11px; }
.g .carte.vu { background: #FFF4E0; border-color: #F2C27B; border-left-color: #E08600; }
.g .carte.att { opacity: .32; }
.g .carte.sel { box-shadow: 0 0 0 2px #1565C0; }
.g .leg { color: #5B6B7F; font-size: 11.5px; margin-top: 6px; }
.g .leg i { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin: 0 4px 0 12px;
  vertical-align: middle; }
"""

JS = """
export default function(component) {
  const { data, setTriggerValue, parentElement } = component;
  let racine = parentElement.querySelector('.racine');
  if (!racine) { racine = document.createElement('div'); racine.className = 'racine'; parentElement.appendChild(racine); }
  racine.innerHTML = data;
  racine.querySelectorAll('button.carte').forEach((b) => {
    b.onclick = () => setTriggerValue('clic', b.getAttribute('data-id'));
  });
}
"""

_COMPOSANT = None


def _composant():
    global _COMPOSANT
    if _COMPOSANT is None:
        _COMPOSANT = st.components.v2.component("pfa_grille_soutenances", css=CSS, js=JS)
    return _COMPOSANT


def libelle_jour(inst: Instance, jour: str, dates: dict | None, court: bool = False) -> str:
    iso = (dates or {}).get(jour)
    if iso:
        d = date.fromisoformat(iso)
        return f"{jour_semaine(d)[:3]}. {d:%d/%m}" if court else f"{jour_semaine(d)} {date_fr(d)}"
    return next(j["libelle"] for j in inst.jours if j["id"] == jour).capitalize()


def correspond(d: dict, enseignant: str | None, recherche: str) -> bool:
    if enseignant and enseignant not in {m["id"] for m in d["jury"]}:
        return False
    if recherche:
        texte = " ".join([*d["etudiants"], d.get("sujet", ""), d["salle"], *(m["nom"] for m in d["jury"])]).lower()
        return recherche.lower() in texte
    return True


def _carte(d: dict, vue: str, filtre_actif: bool, ok: bool, deplacees: frozenset, choisie: str | None) -> str:
    classes = "carte" + (" vu" if d["soutenance"] in deplacees else "") + (" att" if filtre_actif and not ok else "") \
        + (" sel" if d["soutenance"] == choisie else "")
    jury = ", ".join(m["nom"] + (" (enc.)" if m["role"] == "encadrant" else "") for m in d["jury"])
    titre = escape(f"{', '.join(d['etudiants'])} — {d.get('sujet', '')} — {d['debut']}–{d['fin']} — {d['salle']} "
                   f"— jury : {jury}", quote=True)
    second = escape(d["salle"]) if vue == "session" else escape(jury)
    return (f'<button class="{classes}" data-id="{escape(d["soutenance"], quote=True)}" title="{titre}">'
            f'<b>{escape(", ".join(d["etudiants"]))}</b><br><span class="s">{second}</span></button>')


def grille_html(inst: Instance, details: list[dict], dates: dict | None, vue: str = "session",
                jour: str | None = None, salles: set[str] | None = None, enseignant: str | None = None,
                recherche: str = "", deplacees: frozenset = frozenset(), choisie: str | None = None) -> str:
    """HTML de la grille (utilisé par le composant ; testable sans navigateur)."""
    salles = salles or {r.id for r in inst.salles}
    filtre_actif = bool(enseignant or recherche)
    indispo = set()
    if enseignant:
        indispo = set(next(e for e in inst.enseignants if e.id == enseignant).indisponibilites)
    visibles = [d for d in details if d["salle_id"] in salles]
    par_cle: dict[tuple, list[dict]] = {}
    if vue == "jour":
        colonnes = [(r.id, escape(r.nom)) for r in inst.salles if r.id in salles]
        for d in visibles:
            if d["jour"] == jour:
                par_cle.setdefault((d["creneau"], d["salle_id"]), []).append(d)
        jours_vus = [jour]
    else:
        jours_vus = [j["id"] for j in inst.jours]
        colonnes = [(j, escape(libelle_jour(inst, j, dates))) for j in jours_vus]
        for d in visibles:
            par_cle.setdefault((d["creneau"], d["jour"]), []).append(d)
    creneaux_jour = {c.id: c for c in inst.creneaux}
    index = sorted({c.index for c in inst.creneaux})
    modele = {c.index: c for c in inst.creneaux if c.jour == inst.jours[0]["id"]}
    lignes, periode = [], None
    for i in index:
        c0 = modele.get(i)
        if c0 is None:
            continue
        if periode and c0.periode != periode:
            lignes.append(f'<tr class="pause"><td colspan="{len(colonnes) + 1}">Pause</td></tr>')
        periode = c0.periode
        cases = []
        for col, _ in colonnes:
            cid = f"{jour if vue == 'jour' else col}-C{i}"
            if cid not in creneaux_jour:
                cases.append("<td></td>")
                continue
            contenu = "".join(_carte(d, vue, filtre_actif, correspond(d, enseignant, recherche), deplacees, choisie)
                              for d in sorted(par_cle.get((cid, col), []), key=lambda x: x["salle_id"]))
            cases.append(f'<td class="{"indispo" if cid in indispo else ""}">{contenu}</td>')
        lignes.append(f'<tr><td class="h">{escape(c0.debut)}</td>{"".join(cases)}</tr>')
    entete = "".join(f"<th>{t}</th>" for _, t in colonnes)
    legende = ('<div class="leg">Cliquez sur une soutenance pour voir ses détails ou la modifier.'
               + ('<i style="background:#FFF4E0;border:1px solid #F2C27B"></i>déplacée par la dernière version'
                  if deplacees else "")
               + ('<i style="background:repeating-linear-gradient(45deg,#F6F7F9,#F6F7F9 3px,#E4E7EC 3px,#E4E7EC 6px)">'
                  '</i>enseignant indisponible' if indispo else "") + "</div>")
    return (f'<div class="g"><table><thead><tr><th class="h">Heure</th>{entete}</tr></thead>'
            f'<tbody>{"".join(lignes)}</tbody></table>{legende}</div>')


def grille(html: str, cle: str) -> str | None:
    """Affiche la grille et renvoie l'identifiant de la soutenance cliquée (None sans clic)."""
    resultat = _composant()(data=html, key=cle, on_clic_change=lambda: None)
    return getattr(resultat, "clic", None)
