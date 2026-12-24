"""Calendrier modifiable du planning (composant Streamlit v2 en ligne, sans dépendance).

- Vue « jour » : une colonne par salle, une ligne par créneau de 30 min ; la grille occupe la hauteur de l'écran,
  sans défilement horizontal. Vue « période » : une colonne par date (pastilles colorées par salle).
- Glisser-déposer une soutenance sur une case : pendant le glissement, les cases où un membre du jury est
  indisponible ou déjà pris sont en rouge. Le dépôt est VÉRIFIÉ (vérificateur indépendant) puis proposé à la
  confirmation ; une modification impossible est refusée et expliquée.
- Clic sur une soutenance : fenêtre de détails et de déplacement (date, horaire, salle).
- Chaque modification enregistrée crée une nouvelle version (planif.modifications) et peut être annulée.
"""

from __future__ import annotations

import json
from datetime import date
from html import escape

import streamlit as st

from planif import modifications, operations
from planif.dates import date_fr, details_soutenances, jour_semaine

ss = st.session_state
COULEURS_SALLES = ["#2563EB", "#0D9488", "#7C3AED", "#B45309", "#BE185D", "#475569", "#0891B2", "#65A30D"]
MOTIF_CALENDRIER = "Modification depuis le calendrier"

CSS = """
.cal { font-family: 'Segoe UI', Inter, system-ui, Arial, sans-serif; color: #0F172A; }
.cal { --rh: max(30px, calc((100vh - 335px) / 12)); }
.cal .grille { border: 1px solid #E2E8F0; border-radius: 10px; overflow: hidden; background: #fff; }
.cal table { width: 100%; border-collapse: collapse; table-layout: fixed; }
.cal tbody tr { height: var(--rh); }
.cal thead th { background: #F8FAFC; font-size: 12.5px; font-weight: 600; padding: 7px 6px; text-align: left;
  border-bottom: 1px solid #E2E8F0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.cal thead th .pt { display: inline-block; width: 9px; height: 9px; border-radius: 50%; margin-right: 6px; }
.cal th.h, .cal td.h { width: 54px; }
.cal td { border-top: 1px solid #F1F5F9; border-left: 1px solid #F1F5F9; padding: 2px 3px; vertical-align: top;
  overflow: hidden; height: var(--rh); box-sizing: border-box; }
.cal td.h { color: #64748B; font-size: 11.5px; font-weight: 600; background: #FAFBFC; vertical-align: middle;
  text-align: center; border-left: none; }
.cal tbody tr.pause { height: 8px; }
.cal tr.pause td { height: 8px; padding: 0; background: repeating-linear-gradient(90deg,#F1F5F9,#F1F5F9 6px,#fff 6px,#fff 12px); }
.cal .carte { display: flex; flex-direction: column; justify-content: center; width: 100%;
  height: calc(var(--rh) - 5px); min-height: 24px; box-sizing: border-box; text-align: left; padding: 2px 7px; border-radius: 6px; cursor: pointer;
  border: 1px solid transparent; border-left: 4px solid var(--c); background: var(--f); font: inherit;
  color: inherit; overflow: hidden; }
.cal .carte:hover { filter: brightness(0.97); box-shadow: 0 1px 3px rgba(15,23,42,.12); }
.cal .carte b { font-size: 12.5px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  flex: none; max-width: 60%; }
.cal .carte span { font-size: 11px; color: #475569; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
/* Écrans peu hauts (≤ 900 px) : une seule ligne « étudiant · horaire · sujet ». */
@media (max-height: 900px) { .cal.jour .carte { flex-direction: row; align-items: center; justify-content: flex-start;
  gap: 8px; } }
.cal .carte.vu { border-color: #D97706; border-style: dashed; border-left: 4px solid var(--c); }
.cal .carte.sel { box-shadow: 0 0 0 2px #2563EB; }
.cal .carte.att { opacity: .28; }
.cal .carte.drag { opacity: .45; }
.cal.periode td { display: table-cell; }
.cal.periode .boite { display: flex; flex-wrap: wrap; gap: 2px; max-height: calc(var(--rh) - 4px); overflow: hidden; }
.cal.periode .carte { display: inline-flex; width: auto; height: 16px; min-height: 0; padding: 0 5px; border-left-width: 3px;
  border-radius: 4px; align-items: center; }
.cal.periode .carte { flex: none; }
.cal.periode .carte b { font-size: 10.5px; font-weight: 600; max-width: none; overflow: visible; }
.cal.periode .carte span { display: none; }
.cal td.indispo { background: repeating-linear-gradient(45deg,#F8FAFC,#F8FAFC 5px,#EEF2F7 5px,#EEF2F7 10px); }
.cal.glisse td.cible.interdit { background: #FEE2E2; }
.cal.glisse td.cible.libre { background: #ECFDF5; }
.cal td.cible.survol { outline: 2px solid #2563EB; outline-offset: -2px; }
.cal td.refus { background: #FEE2E2 !important; outline: 2px solid #DC2626; outline-offset: -2px; }
.cal td.propose { background: #ECFDF5 !important; outline: 2px dashed #0D9488; outline-offset: -2px; }
.cal .leg { color: #64748B; font-size: 11.5px; margin-top: 6px; }
.cal .leg i { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin: 0 4px 0 12px;
  vertical-align: middle; }
"""

JS = """
export default function(component) {
  const { data, setTriggerValue, parentElement } = component;
  let r = parentElement.querySelector('.racine');
  if (!r) { r = document.createElement('div'); r.className = 'racine'; parentElement.appendChild(r); }
  r.innerHTML = data;
  const cal = r.querySelector('.cal');
  const cellules = [...r.querySelectorAll('td.cible')];
  r.querySelectorAll('.carte').forEach((b) => {
    b.onclick = () => setTriggerValue('clic', b.dataset.id);
    if (b.dataset.edit !== '1') return;
    b.draggable = true;
    b.ondragstart = (e) => {
      e.dataTransfer.setData('text/plain', b.dataset.id);
      e.dataTransfer.effectAllowed = 'move';
      const bloque = new Set((b.dataset.bloque || '').split(' '));
      cellules.forEach((td) => {
        const occupee = td.querySelector('.carte') && !td.contains(b);
        td.classList.toggle('interdit', bloque.has(td.dataset.creneau) || (occupee && td.dataset.salle !== ''));
        td.classList.toggle('libre', !bloque.has(td.dataset.creneau) && !occupee);
      });
      b.classList.add('drag'); cal.classList.add('glisse');
    };
    b.ondragend = () => { b.classList.remove('drag'); cal.classList.remove('glisse'); };
  });
  cellules.forEach((td) => {
    td.ondragover = (e) => { e.preventDefault(); td.classList.add('survol'); };
    td.ondragleave = () => td.classList.remove('survol');
    td.ondrop = (e) => {
      e.preventDefault(); td.classList.remove('survol'); cal.classList.remove('glisse');
      const id = e.dataTransfer.getData('text/plain');
      if (id) setTriggerValue('deposer', JSON.stringify({ id, creneau: td.dataset.creneau, salle: td.dataset.salle }));
    };
  });
}
"""

_COMPOSANT = None


def _composant():
    global _COMPOSANT
    if _COMPOSANT is None:
        _COMPOSANT = st.components.v2.component("pfa_calendrier_modifiable", css=CSS, js=JS)
    return _COMPOSANT


def couleurs(inst) -> dict[str, tuple[str, str]]:
    """Couleur (trait, fond clair) de chaque salle, stable."""
    sortie = {}
    for i, r in enumerate(inst.salles):
        c = COULEURS_SALLES[i % len(COULEURS_SALLES)]
        sortie[r.id] = (c, c + "14")
    return sortie


def libelle_date(iso: str | None, libelle: str, court: bool = False) -> str:
    if not iso:
        return libelle.capitalize()
    d = date.fromisoformat(iso)
    return f"{jour_semaine(d)[:3]}. {d:%d/%m}" if court else f"{jour_semaine(d)} {date_fr(d)}"


def creneaux_bloques(inst, planning: dict, preferences: list | None = None) -> dict[str, set[str]]:
    """Pour chaque soutenance : créneaux où un membre de son jury est indisponible (indisponibilité ou préférence
    obligatoire) ou siège déjà ailleurs. Même règles que le vérificateur (CD3, CD6, CD7)."""
    from planif.modele import creneaux_interdits
    jury = {s.id: (s.jury if s.encadrant in s.jury else [s.encadrant, *s.jury]) for s in inst.soutenances}
    indispo = {e.id: set(creneaux_interdits(e.id, inst, preferences or [])) | set(e.indisponibilites)
               for e in inst.enseignants}
    occupe: dict[str, set[str]] = {}
    for a in planning["affectations"]:
        for m in a.get("jury") or jury[a["soutenance"]]:
            occupe.setdefault(m, set()).add((a["creneau"], a["soutenance"]))
    sortie = {}
    for a in planning["affectations"]:
        sid = a["soutenance"]
        b = set()
        for m in a.get("jury") or jury[sid]:
            b |= indispo.get(m, set())
            b |= {t for t, autre in occupe.get(m, set()) if autre != sid}
        sortie[sid] = b
    return sortie


def calendrier_html(inst, planning: dict, dates: dict | None, vue: str = "jour", jour: str | None = None,
                    enseignant: str | None = None, recherche: str = "", deplacees: frozenset = frozenset(),
                    choisie: str | None = None, modifiable: bool = True, refus: tuple | None = None,
                    propose: tuple | None = None, preferences: list | None = None) -> str:
    """HTML de la grille (testable sans navigateur). ``preferences`` : objets Preference du planning."""
    details = details_soutenances(inst, planning, dates)
    col = couleurs(inst)
    bloques = creneaux_bloques(inst, planning, preferences) if modifiable else {}
    indispo = set(next(e for e in inst.enseignants if e.id == enseignant).indisponibilites) if enseignant else set()
    filtre = bool(enseignant or recherche)

    def visible(d):
        if enseignant and enseignant not in {m["id"] for m in d["jury"]}:
            return False
        texte = " ".join([*d["etudiants"], d.get("sujet", ""), d["salle"], *(m["nom"] for m in d["jury"])]).lower()
        return not recherche or recherche.lower() in texte

    def court(nom: str) -> str:
        dernier = nom.split()[-1] if nom.split() else nom
        return dernier if dernier.isdigit() else nom[:12]

    def carte(d, compacte=False):
        trait, fond = col[d["salle_id"]]
        classes = "carte" + (" vu" if d["soutenance"] in deplacees else "") + (" sel" if d["soutenance"] == choisie else "") \
            + (" att" if filtre and not visible(d) else "")
        jury = ", ".join(m["nom"] + (" (encadrant)" if m["role"] == "encadrant" else "") for m in d["jury"])
        titre = escape(f"{', '.join(d['etudiants'])} — {d.get('sujet', '')} — {d['debut']}–{d['fin']} — "
                       f"{d['salle']} — jury : {jury}", quote=True)
        bloque = " ".join(sorted(bloques.get(d["soutenance"], ())))
        ligne2 = (escape(d["salle"]) if compacte else f"{escape(d['debut'])}–{escape(d['fin'])} · "
                  f"{escape(d.get('sujet', ''))}")
        return (f'<button class="{classes}" style="--c:{trait};--f:{fond}" data-id="{escape(d["soutenance"], quote=True)}" '
                f'data-edit="{1 if modifiable else 0}" data-bloque="{bloque}" title="{titre}">'
                f'<b>{escape(court(d["etudiants"][0]) if compacte else ", ".join(d["etudiants"]))}</b>'
                f'<span>{ligne2}</span></button>')

    modele = sorted((c for c in inst.creneaux if c.jour == inst.jours[0]["id"]), key=lambda c: c.index)
    lignes, periode = [], None
    if vue == "jour":
        jour = jour or inst.jours[0]["id"]
        par_case = {(d["creneau"], d["salle_id"]): d for d in details if d["jour"] == jour}
        entete = "".join(f'<th><span class="pt" style="background:{col[r.id][0]}"></span>{escape(r.nom)}</th>'
                         for r in inst.salles)
        for c0 in modele:
            if periode and c0.periode != periode:
                lignes.append(f'<tr class="pause"><td colspan="{len(inst.salles) + 1}"></td></tr>')
            periode = c0.periode
            cid = f"{jour}-C{c0.index}"
            cases = []
            for r in inst.salles:
                d = par_case.get((cid, r.id))
                classes = ["cible"] + (["indispo"] if cid in indispo else []) \
                    + (["refus"] if refus == (cid, r.id) else []) + (["propose"] if propose == (cid, r.id) else [])
                cases.append(f'<td class="{" ".join(classes)}" data-creneau="{cid}" data-salle="{r.id}">'
                             f'{carte(d) if d else ""}</td>')
            lignes.append(f'<tr><td class="h">{escape(c0.debut)}</td>{"".join(cases)}</tr>')
        classe_vue = "jour"
    else:
        par_case: dict = {}
        for d in details:
            par_case.setdefault((d["creneau"], d["jour"]), []).append(d)
        entete = "".join(f"<th>{escape(libelle_date((dates or {}).get(j['id']), j['libelle'], court=True))}</th>"
                         for j in inst.jours)
        for c0 in modele:
            if periode and c0.periode != periode:
                lignes.append(f'<tr class="pause"><td colspan="{len(inst.jours) + 1}"></td></tr>')
            periode = c0.periode
            cases = []
            for j in inst.jours:
                cid = f"{j['id']}-C{c0.index}"
                contenu = '<div class="boite">' + "".join(carte(d, compacte=True) for d in sorted(
                    par_case.get((cid, j["id"]), []), key=lambda x: x["salle_id"])) + "</div>"
                cases.append(f'<td class="cible{" indispo" if cid in indispo else ""}" data-creneau="{cid}" '
                             f'data-salle="">{contenu}</td>')
            lignes.append(f'<tr><td class="h">{escape(c0.debut)}</td>{"".join(cases)}</tr>')
        classe_vue = "periode"
    legende = ('<div class="leg">' + ("Glissez une soutenance vers une autre case, ou cliquez dessus pour la "
                                      "modifier." if modifiable else "Cliquez sur une soutenance pour ses détails.")
               + ('<i style="border:1px dashed #D97706"></i>déplacée' if deplacees else "")
               + ('<i style="background:#EEF2F7"></i>enseignant indisponible' if indispo else "") + "</div>")
    return (f'<div class="cal {classe_vue}"><div class="grille"><table><thead><tr><th class="h"></th>{entete}</tr>'
            f'</thead><tbody>{"".join(lignes)}</tbody></table></div>{legende}</div>')


def afficher(html: str, cle: str):
    """Affiche le calendrier ; renvoie (soutenance cliquée, dépôt {id, creneau, salle}) ou (None, None)."""
    r = _composant()(data=html, key=cle, on_clic_change=lambda: None, on_deposer_change=lambda: None)
    depot = getattr(r, "deposer", None)
    return getattr(r, "clic", None), (json.loads(depot) if depot else None)


# --------------------------------------------------------------- modifications (vérifiées, puis confirmées)
def proposer(plan_id: str, sid: str, creneau: str, salle: str | None) -> None:
    """Dépôt ou déplacement demandé : vérification indépendante, puis proposition (ou refus expliqué)."""
    plan = operations.charger_planning(plan_id)
    actuel = next(a for a in plan["planning"]["affectations"] if a["soutenance"] == sid)
    salle = salle or actuel["salle"]
    if (creneau, salle) == (actuel["creneau"], actuel["salle"]):
        return
    ch = [{"type": "deplacer", "soutenance": sid, "creneau": creneau, "salle": salle}]
    res = modifications.verifier_modification(plan_id, ch)
    ss.cal_proposition = {"plan": plan_id, "changements": ch, "valide": res["valide"], "raisons": res["raisons"],
                          "avant": res["avant"], "apres": res["apres"], "case": (creneau, salle)}


def barre_proposition(plan_id: str) -> None:
    """Bandeau sous le calendrier : modification proposée (confirmer / annuler) ou refusée (raisons)."""
    p = ss.get("cal_proposition")
    if not p or p["plan"] != plan_id:
        return
    if not p["valide"]:
        st.error("**Déplacement impossible** — " + " ".join(p["raisons"]), icon=":material/block:")
        if st.button("Fermer", key="cal_fermer_refus"):
            ss.pop("cal_proposition", None)
            st.rerun()
        return
    avant, apres = p["avant"][0], p["apres"][0]
    with st.container(border=True):
        st.markdown(f"**{', '.join(avant['etudiants'])}** : {modifications.description(avant).split(' · jury')[0]} "
                    f"→ **{modifications.description(apres).split(' · jury')[0]}**")
        st.caption("Vérifié : aucune contrainte obligatoire n'est violée.")
        b = st.container(horizontal=True)
        if b.button("Confirmer le déplacement", type="primary", icon=":material/check:", key="cal_confirmer"):
            try:
                mod = modifications.enregistrer_modification(plan_id, p["changements"], MOTIF_CALENDRIER)
                ss.cal_plan = mod["plannings"][next(iter(mod["plannings"]))]
                ss.cal_derniere_modif = mod["id"]
                ss.pop("cal_proposition", None)
                st.toast("Modification enregistrée.")
                st.rerun()
            except modifications.ModificationRefusee as err:
                st.error(" ".join(err.raisons))
        if b.button("Annuler", key="cal_annuler_prop"):
            ss.pop("cal_proposition", None)
            st.rerun()


def bouton_annuler_derniere() -> None:
    mod_id = ss.get("cal_derniere_modif")
    if not mod_id or modifications.est_annulee(mod_id):
        return
    c = st.container(horizontal=True, vertical_alignment="center")
    c.success("Modification enregistrée (nouvelle version du planning).", icon=":material/check_circle:")
    if c.button("Annuler cette modification", icon=":material/undo:", key="cal_annuler_modif"):
        try:
            ann = modifications.annuler_modification(mod_id, "Annulation depuis le calendrier")
            ss.cal_plan = ann["plannings"][next(iter(ann["plannings"]))]
            ss.pop("cal_derniere_modif", None)
            st.toast("Modification annulée.")
            st.rerun()
        except modifications.ModificationRefusee as err:
            st.error(" ".join(err.raisons))


def fermer() -> None:
    ss.pop("cal_fenetre", None)


@st.dialog("Soutenance", width="large", on_dismiss=fermer)
def fenetre(plan_id: str, sid: str, modifiable: bool) -> None:
    plan = operations.charger_planning(plan_id)
    inst = operations.charger_instance(plan["instance_sha"])
    dates = (plan.get("calendrier") or {}).get("dates")
    d = next(x for x in details_soutenances(inst, plan["planning"], dates) if x["soutenance"] == sid)
    st.html(f'<div style="font-size:1.2rem;font-weight:700">{escape(", ".join(d["etudiants"]))}</div>'
            f'<div style="color:#475569">{escape(d.get("sujet", ""))}</div>')
    c = st.columns(2)
    c[0].markdown(f"**Date** : {libelle_date(d['date'], d['jour_semaine'])}  \n**Horaire** : {d['debut']}–{d['fin']}  \n"
                  f"**Salle** : {d['salle']}")
    c[1].markdown("**Jury** :  \n" + "  \n".join(m["nom"] + (" — encadrant" if m["role"] == "encadrant" else "")
                                                for m in d["jury"]))
    if not modifiable:
        return
    st.divider()
    jours = [j["id"] for j in inst.jours]
    libelles = {j["id"]: j["libelle"] for j in inst.jours}
    heures = {c.index: f"{c.debut}–{c.fin}" for c in inst.creneaux if c.jour == inst.jours[0]["id"]}
    actuel = next(c for c in inst.creneaux if c.id == d["creneau"])
    salles = {r.id: r.nom for r in inst.salles}
    with st.form(f"cal_deplacer_{sid}", border=False):
        f = st.columns(3)
        jour = f[0].selectbox("Date", jours, index=jours.index(actuel.jour), key=f"cal_j_{sid}",
                              format_func=lambda j: libelle_date((dates or {}).get(j), libelles[j]))
        idx = f[1].selectbox("Horaire", list(heures), index=list(heures).index(actuel.index), key=f"cal_h_{sid}",
                             format_func=heures.get)
        salle = f[2].selectbox("Salle", list(salles), index=list(salles).index(d["salle_id"]), key=f"cal_s_{sid}",
                               format_func=salles.get)
        ok = st.form_submit_button("Vérifier et déplacer", type="primary", icon=":material/check:")
    if ok:
        proposer(plan_id, sid, f"{jour}-C{idx}", salle)
        p = ss.get("cal_proposition")
        if p is None:
            st.info("Aucun changement.")
        elif not p["valide"]:
            st.error("**Impossible** — " + " ".join(p["raisons"]), icon=":material/block:")
            ss.pop("cal_proposition", None)
        else:
            try:
                mod = modifications.enregistrer_modification(plan_id, p["changements"], MOTIF_CALENDRIER)
                ss.cal_plan = mod["plannings"][next(iter(mod["plannings"]))]
                ss.cal_derniere_modif = mod["id"]
                ss.pop("cal_proposition", None)
                fermer()
                st.rerun()
            except modifications.ModificationRefusee as err:
                st.error(" ".join(err.raisons))
