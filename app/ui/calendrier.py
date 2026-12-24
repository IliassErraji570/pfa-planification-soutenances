"""Calendrier visuel d'un planning : lignes = créneaux de 30 min, colonnes = jours, une carte par soutenance.

Chaque carte affiche directement : intitulé (« Soutenance — Jeudi 10/12/2026 »), heure de début et de fin,
étudiant(s), TOUS les membres du jury (encadrant marqué) et salle. Le sujet du projet n'est pas affiché.
Toutes les informations proviennent de planif.dates.details_soutenances (instance + planning).
HTML statique (pas de canvas) : rendu net, identique à l'écran et en capture, testable.
"""

from __future__ import annotations

from datetime import date
from html import escape

from planif.dates import date_fr, details_soutenances, jour_semaine
from planif.modele import Instance

_STYLE = """
<style>
  .pfa-cal { width: 100%; overflow-x: auto; }
  .pfa-cal table { width: 100%; border-collapse: separate; border-spacing: 0; font-size: 0.82rem;
    background: #FFFFFF; border: 1px solid #DCE3EC; border-radius: 12px; overflow: hidden; }
  .pfa-cal th { background: #0B2545; color: #FFFFFF; font-weight: 600; padding: 0.55rem 0.6rem; text-align: left; }
  .pfa-cal th.h { width: 96px; }
  .pfa-cal th small { display: block; font-weight: 400; color: #BFD0E6; font-size: 0.74rem; }
  .pfa-cal td { vertical-align: top; padding: 0.45rem 0.5rem; border-top: 1px solid #EDF1F6; min-width: 170px; }
  .pfa-cal td.h { color: #5B6B7F; font-weight: 600; white-space: nowrap; background: #F8FAFC; min-width: 0; }
  .pfa-cal tr.pause td { background: #F5F7FA; color: #8A97A8; font-size: 0.72rem; padding: 0.25rem 0.5rem;
    letter-spacing: 0.08em; text-transform: uppercase; }
  .pfa-cal .vide { color: #B6C1CE; }
  .pfa-cal .carte { display: block; margin: 0 0 0.4rem 0; padding: 0.4rem 0.55rem; border-radius: 8px;
    background: #F3F7FC; border: 1px solid #D6E2F0; border-left: 3px solid #1565C0; line-height: 1.3; }
  .pfa-cal .carte .tit { color: #5B6B7F; font-size: 0.7rem; }
  .pfa-cal .carte .hor { color: #1565C0; font-weight: 600; font-size: 0.74rem; }
  .pfa-cal .carte .etu { color: #0B2545; font-weight: 700; font-size: 0.8rem; }
  .pfa-cal .carte .jur { color: #3D4B5C; font-size: 0.74rem; }
  .pfa-cal .carte .jur em { font-style: normal; color: #5B6B7F; }
  .pfa-cal .carte .sal { color: #0B2545; font-size: 0.74rem; font-weight: 600; margin-top: 0.1rem; }
  .pfa-cal .carte.deplacee { background: #FFF6E8; border-color: #F5C07A; border-left-color: #E08600; }
  .pfa-cal .carte.indispo { background: #FDECEA; border-color: #F1A9A3; border-left-color: #C62828; }
  .pfa-cal .legende { color: #5B6B7F; font-size: 0.76rem; margin-top: 0.4rem; }
  .pfa-cal .legende i { display: inline-block; width: 10px; height: 10px; border-radius: 3px; margin: 0 0.25rem 0 0.8rem;
    vertical-align: middle; }
</style>
"""


def _carte(d: dict, classe: str) -> str:
    jury = ", ".join(escape(m["nom"]) + (" <em>(encadrant)</em>" if m["role"] == "encadrant" else "")
                     for m in d["jury"])
    return (f'<div class="carte{classe}" data-soutenance="{escape(d["soutenance"])}">'
            f'<div class="tit">{escape(d["intitule"])}</div>'
            f'<div class="hor">{escape(d["debut"])}–{escape(d["fin"])}</div>'
            f'<div class="etu">{escape(", ".join(d["etudiants"]))}</div>'
            f'<div class="jur">Jury : {jury}</div>'
            f'<div class="sal">{escape(d["salle"])}</div></div>')


def calendrier_html(inst: Instance, planning: dict, deplacees: frozenset[str] = frozenset(),
                    creneaux_indisponibles: frozenset[str] = frozenset(), dates: dict[str, str] | None = None) -> str:
    """dates : {"J1": "2026-12-14", …} (exécution) ; sans dates, le jour des données est affiché seul."""
    cellules: dict[str, list[dict]] = {}
    for d in details_soutenances(inst, planning, dates):
        cellules.setdefault(d["creneau"], []).append(d)

    def entete_jour(j: dict) -> str:
        iso = (dates or {}).get(j["id"])
        if not iso:
            return f"<th>{escape(j['libelle'].capitalize())}</th>"
        d = date.fromisoformat(iso)
        return f"<th>{jour_semaine(d)} {date_fr(d)}</th>"

    index = sorted({c.index for c in inst.creneaux})
    par_cle = {(c.jour, c.index): c for c in inst.creneaux}
    entete = "".join(entete_jour(j) for j in inst.jours)
    lignes = []
    for i in index:
        exemple = next(c for c in inst.creneaux if c.index == i)
        if i > 1 and exemple.periode != next(c for c in inst.creneaux if c.index == i - 1).periode:
            lignes.append(f'<tr class="pause"><td colspan="{len(inst.jours) + 1}">Pause</td></tr>')
        cases = []
        for j in inst.jours:
            c = par_cle.get((j["id"], i))
            if c is None:
                cases.append('<td class="vide">—</td>')
                continue
            cartes = "".join(_carte(d, (" deplacee" if d["soutenance"] in deplacees else "")
                                    + (" indispo" if c.id in creneaux_indisponibles else ""))
                             for d in cellules.get(c.id, []))
            cases.append(f"<td>{cartes or '<span class=vide>—</span>'}</td>")
        lignes.append(f'<tr><td class="h">{escape(exemple.debut)}–{escape(exemple.fin)}</td>{"".join(cases)}</tr>')
    legende = '<div class="legende"><i style="background:#F3F7FC;border:1px solid #D6E2F0"></i>soutenance'
    if deplacees:
        legende += '<i style="background:#FFF6E8;border:1px solid #F5C07A"></i>déplacée par la replanification'
    if creneaux_indisponibles:
        legende += '<i style="background:#FDECEA;border:1px solid #F1A9A3"></i>journée de la perturbation'
    legende += "</div>"
    return (f'{_STYLE}<div class="pfa-cal"><table><thead><tr><th class="h">Créneau</th>{entete}</tr></thead>'
            f'<tbody>{"".join(lignes)}</tbody></table>{legende}</div>')
