"""Dates réelles des soutenances (application de gestion) et intitulés « Soutenance — Jeudi 10/12/2026 ».

L'administrateur choisit librement le premier jour. La session compte autant de jours OUVRÉS que les données
(2, 3 ou 5) : samedi et dimanche sont sautés (jamais les jours fériés, non gérés). J1, J2… sont nommés d'après
le VRAI jour de la semaine de leur date (ex. jeudi 24/12/2026 → jeudi, vendredi, lundi, mardi, mercredi), et
l'on contrôle que ces noms coïncident avec ceux des données. Le jour de la semaine est toujours calculé à partir
de la date, jamais déduit d'une position. Une session compte au plus 5 jours : chaque nom de jour y est unique.
"""

from __future__ import annotations

from datetime import date, timedelta

from planif.modele import Instance

JOURS_SEMAINE = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"]


def jour_semaine(d: date) -> str:
    """Calculé depuis la date réelle (calendrier grégorien)."""
    return JOURS_SEMAINE[d.weekday()]


def date_fr(d: date) -> str:
    return f"{d:%d/%m/%Y}"


def intitule(d: date) -> str:
    return f"Soutenance — {jour_semaine(d)} {date_fr(d)}"


def prochain_lundi(aujourdhui: date | None = None) -> date:
    j = aujourdhui or date.today()
    return j + timedelta(days=(7 - j.weekday()) % 7)


def premier_jour_ouvre(d: date) -> date:
    """La date elle-même si c'est un jour ouvré, sinon le lundi suivant (seuls samedi et dimanche sont sautés)."""
    return d + timedelta(days={5: 2, 6: 1}.get(d.weekday(), 0))


def jours_ouvres(date_debut: date, n: int) -> list[date]:
    """n jours ouvrés consécutifs à partir de date_debut (décalée au prochain jour ouvré si besoin)."""
    if n > 5:
        raise ValueError("Une session compte au plus 5 jours (un nom de jour de la semaine par jour).")
    jours, d = [], premier_jour_ouvre(date_debut)
    while len(jours) < n:
        if d.weekday() < 5:
            jours.append(d)
        d += timedelta(days=1)
    return jours


def libelles_session(date_debut: date, n: int) -> list[str]:
    """Noms des jours (« jeudi », « vendredi », « lundi »…) des n jours ouvrés de la session."""
    return [jour_semaine(d).lower() for d in jours_ouvres(date_debut, n)]


MAX_JOURS_SESSION = 5


def valider_dates_choisies(dates) -> tuple[date, ...]:
    """Dates choisies librement par l'administrateur (non consécutives possibles), triées.

    Règles : au moins une date, au plus 5 ; ni samedi ni dimanche ; pas deux fois la même date ; pas deux fois
    le même jour de la semaine (les préférences visent un nom de jour : « le lundi » doit désigner un seul jour).
    Les jours fériés ne sont pas exclus (non gérés) : c'est à l'administrateur d'en tenir compte."""
    liste = sorted(dates)
    if not liste:
        raise ValueError("Choisissez au moins une date de soutenance.")
    if len(set(liste)) != len(liste):
        raise ValueError("Une même date a été choisie deux fois.")
    if len(liste) > MAX_JOURS_SESSION:
        raise ValueError(f"Une session compte au plus {MAX_JOURS_SESSION} dates.")
    week_end = [d for d in liste if d.weekday() >= 5]
    if week_end:
        raise ValueError(f"Le {jour_semaine(week_end[0]).lower()} {date_fr(week_end[0])} tombe un week-end : "
                         "les soutenances ont lieu du lundi au vendredi.")
    noms = [jour_semaine(d) for d in liste]
    doublon = next((n for n in noms if noms.count(n) > 1), None)
    if doublon:
        raise ValueError(f"Deux dates tombent un {doublon.lower()} : une session compte au plus un jour de chaque "
                         "nom (les préférences des enseignants visent un jour de la semaine).")
    return tuple(liste)


def est_dates_choisies(session) -> bool:
    """Une session est soit une date de début (jours ouvrés consécutifs), soit un tuple de dates choisies."""
    return isinstance(session, (tuple, list))


def dates_session(inst: Instance, date_debut) -> dict[str, str]:
    """{"J1": "2026-12-24", …} : J1 = premier jour ouvré à partir de date_debut, puis jours ouvrés suivants.
    date_debut peut aussi être un tuple de DATES CHOISIES : J1, J2… suivent l'ordre chronologique ; un jour
    ajouté ensuite (assistant) prend la première date suivante qui porte son nom de jour.
    Refuse des données dont les noms de jours ne correspondent pas aux dates (données non datées pour cette
    session) : « mercredi » des données doit toujours tomber un vrai mercredi."""
    if est_dates_choisies(date_debut):
        return _dates_choisies_session(inst, valider_dates_choisies(date_debut))
    dates = jours_ouvres(date_debut, len(inst.jours))
    for j, d in zip(inst.jours, dates):
        if jour_semaine(d).lower() != j["libelle"].lower():
            raise ValueError(f"Les données ne sont pas datées pour une session commençant le "
                             f"{jour_semaine(dates[0]).lower()} {date_fr(dates[0])} ({j['id']} = {j['libelle']}, "
                             f"date {jour_semaine(d).lower()} {date_fr(d)}).")
    return {j["id"]: d.isoformat() for j, d in zip(inst.jours, dates)}


def _dates_choisies_session(inst: Instance, choisies: tuple[date, ...]) -> dict[str, str]:
    if len(inst.jours) < len(choisies):
        raise ValueError("Les données comptent moins de jours que de dates choisies.")
    dates = list(choisies)
    for j in inst.jours[len(choisies):]:                     # jour ajouté après coup : date suivante de ce nom
        d = dates[-1] + timedelta(days=1)
        while jour_semaine(d).lower() != j["libelle"].lower():
            d += timedelta(days=1)
        dates.append(d)
    for j, d in zip(inst.jours, dates):
        if jour_semaine(d).lower() != j["libelle"].lower():
            raise ValueError(f"Les données ne sont pas datées pour ces dates ({j['id']} = {j['libelle']}, "
                             f"date {jour_semaine(d).lower()} {date_fr(d)}).")
    return {j["id"]: d.isoformat() for j, d in zip(inst.jours, dates)}


def details_soutenances(inst: Instance, planning: dict, dates: dict[str, str] | None) -> list[dict]:
    """Données STRUCTURÉES de chaque soutenance placée, lues dans l'instance et le planning (jamais du texte
    seul) : identité, intitulé, date, jour, heures, étudiants, jury complet (encadrant marqué), salle."""
    sout = {s.id: s for s in inst.soutenances}
    cren = {c.id: c for c in inst.creneaux}
    salles = {r.id: r.nom for r in inst.salles}
    noms = {e.id: e.nom for e in inst.enseignants}
    libelles = {j["id"]: j["libelle"] for j in inst.jours}
    sortie = []
    for a in sorted(planning.get("affectations", []), key=lambda a: (cren[a["creneau"]].jour,
                                                                      cren[a["creneau"]].debut, a["salle"])):
        s, c = sout[a["soutenance"]], cren[a["creneau"]]
        jury = list(s.jury) if s.encadrant in s.jury else [s.encadrant, *s.jury]   # encadrant toujours affiché
        iso = (dates or {}).get(c.jour)
        d = date.fromisoformat(iso) if iso else None
        sortie.append({
            "soutenance": s.id,
            "intitule": intitule(d) if d else f"Soutenance — {libelles[c.jour].capitalize()} (date non définie)",
            "date": iso, "jour_semaine": jour_semaine(d) if d else libelles[c.jour].capitalize(),
            "jour": c.jour, "creneau": c.id, "debut": c.debut, "fin": c.fin,
            "etudiants": [s.etudiant], "sujet": s.titre, "encadrant": noms.get(s.encadrant, s.encadrant),
            "jury": [{"id": m, "nom": noms.get(m, m), "role": "encadrant" if m == s.encadrant else "membre"}
                     for m in jury],
            "salle_id": a["salle"], "salle": salles.get(a["salle"], a["salle"])})
    return sortie
