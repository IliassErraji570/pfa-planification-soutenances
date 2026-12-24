"""Contrôle de SENS d'une traduction, à partir d'indices EXPLICITES de la phrase (application, avant validation
humaine). Il ne remplace pas la validation humaine : il signale, et n'ajuste que ce que la phrase dit sans
ambiguïté, en le montrant à l'utilisateur.

- Dureté : « je suis absent », « je (ne) serai pas là / ici », « pas disponible », « indisponible »… = absence
  (stricte) ; « je préfère », « si possible », « j'aimerais (éviter) »… = souhait (souple). Les deux à la fois,
  ou une absence formulée comme une restriction positive : AMBIGU, l'utilisateur choisit.
- Horaire : « de 14:00 à 15:00 », « de 14h à 16h », « entre 10h et 12h », « 14h-16h » : tranches d'une heure du
  schéma (1 = 08:30 … 6 = 16:00) qui chevauchent la plage ; arrondi signalé si la plage ne tombe pas juste.
- Cohérence : jours cités dans la phrase, matin / après-midi, règles contradictoires entre elles -> BLOQUANT
  (la traduction doit être corrigée : elle n'est jamais acceptée telle quelle).
Les expériences scientifiques n'utilisent pas ce module (planif.nlp.traducteur est inchangé).
"""

from __future__ import annotations

import copy
import re
import unicodedata

from planif.nlp.schema import DEBUT_CRENEAU, JOURS

ABSENCE = [r"\babsente?s?\b", r"\b(?:ne\s+)?(?:serai|serais|suis|sera)\s+pas\s+(?:la|ici|present|presente|disponible)\b",
           r"\bpas\s+(?:la|ici)\b", r"\b(?:ne\s+)?suis\s+pas\s+disponible\b", r"\bpas\s+disponible\b",
           r"\bindisponible\b", r"\b(?:ne\s+)?(?:peux|pourrai|pourrais|pourra)\s+pas\b", r"\ben\s+conge\b",
           r"\ben\s+deplacement\b", r"\ben\s+mission\b", r"\bimpossible\b", r"\bpas\s+present", r"\bempeche"]
SOUPLE = [r"\bprefer", r"\bpreference\b", r"\bsi\s+possible\b", r"\baimerai", r"\bplutot\b", r"\bidealement\b",
          r"\bsouhait", r"\bce\s+serait\s+mieux\b", r"\bsi\s+vous\s+pouvez\b", r"\bsi\s+cela\b", r"\bsi\s+on\s+peut\b"]
_HEURE = r"(\d{1,2})\s*(?:h|:)\s*(\d{2})?"
MATIN, APRES_MIDI = re.compile(r"\bmatin(?:ee|s)?\b"), re.compile(r"\bapres[- ]?midi\b|\baprem\b")


def normaliser(texte: str) -> str:
    t = "".join(c for c in unicodedata.normalize("NFD", texte.lower()) if unicodedata.category(c) != "Mn")
    return t.replace("’", "'")


def _minutes(h: str, m: str | None) -> int:
    return int(h) * 60 + int(m or 0)


def plage_horaire(phrase: str) -> tuple[int, int] | None:
    """(début, fin) en minutes si la phrase donne une plage précise, sinon None."""
    t = normaliser(phrase)
    m = re.search(rf"(?:\bde\s+|\bentre\s+)?{_HEURE}\s*(?:a|et|-)\s*{_HEURE}", t)
    if not m:
        return None
    debut, fin = _minutes(m.group(1), m.group(2)), _minutes(m.group(3), m.group(4))
    return (debut, fin) if fin > debut else None


def tranches(debut: int, fin: int) -> tuple[list[int], bool]:
    """Tranches d'une heure du schéma qui chevauchent [debut, fin[ ; True si la plage tombe juste."""
    bornes = {i: _minutes(*h.split(":")) for i, h in DEBUT_CRENEAU.items()}
    nums = [i for i, d in bornes.items() if d < fin and d + 60 > debut]
    exact = bool(nums) and bornes[nums[0]] == debut and bornes[nums[-1]] + 60 == fin
    return nums, exact


def nature_attendue(phrase: str) -> str | None:
    """« stricte », « souple », « ambigue » ou None (aucun indice)."""
    t = normaliser(phrase)
    absence = any(re.search(m, t) for m in ABSENCE)
    souple = any(re.search(m, t) for m in SOUPLE)
    if absence and souple:
        return "ambigue"
    return "stricte" if absence else "souple" if souple else None


def jours_cites(phrase: str) -> set[str]:
    t = normaliser(phrase)
    jours = {j for j in JOURS if re.search(rf"\b{j}s?\b", t)}
    if "fin de semaine" in t or "fin de la semaine" in t:
        jours |= {"jeudi", "vendredi"}
    if "debut de semaine" in t or "debut de la semaine" in t:
        jours |= {"lundi", "mardi"}
    return jours


def incompatibilites(regles: list[dict]) -> list[str]:
    """Règles contradictoires entre elles (le schéma contrôle déjà chaque règle séparément)."""
    erreurs = []
    for i, a in enumerate(regles):
        for b in regles[i + 1:]:
            meme_cible = (sorted(a["jours"]), sorted(a["periodes"]), sorted(a["creneaux"])) == \
                         (sorted(b["jours"]), sorted(b["periodes"]), sorted(b["creneaux"]))
            if meme_cible and {a["type"], b["type"]} == {"eviter", "souhaiter"}:
                erreurs.append("La demande dit à la fois d'éviter et de souhaiter le même moment.")
    return erreurs


def controler(phrase: str, regles: list[dict]) -> dict:
    """Renvoie {"regles", "ajustements", "bloquants", "ambigu"} ; ``regles`` = copie éventuellement ajustée."""
    sortie = copy.deepcopy(regles)
    ajustements, bloquants = [], []
    ciblees = [r for r in sortie if r["type"] != "regrouper"]
    nature = nature_attendue(phrase)
    ambigu = nature == "ambigue"
    for r in ciblees:
        if nature == "stricte" and not r["dure"]:
            if r["type"] == "souhaiter":
                ambigu = True                        # « absent » + règle positive : à trancher par l'humain
            else:
                r.update(dure=True, force="forte")
                ajustements.append("La phrase exprime une absence : interprétée comme indisponibilité.")
        elif nature == "souple" and r["dure"]:
            r["dure"] = False
            ajustements.append("La phrase exprime un souhait : interprétée comme préférence.")
    plage = plage_horaire(phrase)
    if plage and ciblees:
        nums, exact = tranches(*plage)
        if not nums:
            bloquants.append("L'horaire indiqué est en dehors des heures de soutenance (08:30–11:30, 14:00–17:00).")
        for r in ciblees:
            if r["creneaux"] != nums or r["periodes"]:
                r.update(creneaux=nums, periodes=[])
                ajustements.append("Horaire repris de la phrase.")
        if nums and not exact:
            ajustements.append("Horaire arrondi aux tranches d'une heure : vérifiez avant de valider.")
    cites = jours_cites(phrase)
    if cites:
        traduits = {j for r in ciblees for j in r["jours"]}
        if ciblees and traduits != cites:
            bloquants.append(f"Jours différents de la phrase ({', '.join(sorted(cites, key=JOURS.index))}) : "
                             "corrigez la demande.")
    t = normaliser(phrase)
    if not plage:
        matin, aprem = bool(MATIN.search(t)), bool(APRES_MIDI.search(t))
        for r in ciblees:
            if matin and not aprem and "apres-midi" in r["periodes"] or aprem and not matin and "matin" in r["periodes"]:
                bloquants.append("Le moment (matin / après-midi) ne correspond pas à la phrase : corrigez la demande.")
    bloquants += incompatibilites(sortie)
    return {"regles": sortie, "ajustements": list(dict.fromkeys(ajustements)),
            "bloquants": list(dict.fromkeys(bloquants)), "ambigu": ambigu}
