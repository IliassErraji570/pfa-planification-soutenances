"""Schéma JSON strict de la sortie du traducteur, et validateur écrit à la main.

Format (une phrase -> une « traduction ») :
{
  "traduisible": true,
  "confiance": 0.9,                       # 0..1, auto-évaluée par le traducteur
  "raison_rejet": "",                     # obligatoire et non vide si traduisible = false
  "preferences": [                        # vide si traduisible = false ; >= 1 sinon
    {"type": "eviter", "dure": false,
     "jours": ["vendredi"], "periodes": ["apres-midi"], "creneaux": [],
     "force": "moyenne", "extrait": "pas le vendredi après-midi"}
  ]
}
- jours     : noms de jours ouvrés (l'instance les convertit ensuite en J1..J5) ;
- periodes  : "matin" (C1-C3) / "apres-midi" (C4-C6) ;
- creneaux  : index 1..6 dans la journée (1 = 08:30, 4 = 14:00, 6 = 16:00) ;
- extrait   : passage de la phrase source qui justifie la préférence.

On n'utilise pas la bibliothèque `jsonschema` (dépendance évitée) : le même
schéma est transmis à Ollama (`format`), et `valider_traduction` le contrôle ici.
"""

from __future__ import annotations

JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi")
PERIODES = ("matin", "apres-midi")
TYPES = ("eviter", "souhaiter", "regrouper")
FORCES = ("faible", "moyenne", "forte")
INDEX_CRENEAUX = (1, 2, 3, 4, 5, 6)
# Heure de début de chaque index (H-3, H-4), utile au guide d'annotation et aux règles.
DEBUT_CRENEAU = {1: "08:30", 2: "09:30", 3: "10:30", 4: "14:00", 5: "15:00", 6: "16:00"}
PERIODE_DE = {1: "matin", 2: "matin", 3: "matin", 4: "apres-midi", 5: "apres-midi", 6: "apres-midi"}

_SCHEMA_PREFERENCE = {
    "type": "object",
    "additionalProperties": False,
    "required": ["type", "dure", "jours", "periodes", "creneaux", "force", "extrait"],
    "properties": {
        "type": {"type": "string", "enum": list(TYPES)},
        "dure": {"type": "boolean"},
        "jours": {"type": "array", "items": {"type": "string", "enum": list(JOURS)}},
        "periodes": {"type": "array", "items": {"type": "string", "enum": list(PERIODES)}},
        "creneaux": {"type": "array", "items": {"type": "integer", "minimum": 1, "maximum": 6}},
        "force": {"type": "string", "enum": list(FORCES)},
        "extrait": {"type": "string"},
    },
}

SCHEMA_TRADUCTION = {
    "type": "object",
    "additionalProperties": False,
    "required": ["traduisible", "confiance", "raison_rejet", "preferences"],
    "properties": {
        "traduisible": {"type": "boolean"},
        "confiance": {"type": "number", "minimum": 0, "maximum": 1},
        "raison_rejet": {"type": "string"},
        "preferences": {"type": "array", "items": _SCHEMA_PREFERENCE},
    },
}


def _liste(valeur, autorises, nom, erreurs, prefixe):
    if not isinstance(valeur, list):
        erreurs.append(f"{prefixe}{nom} doit être une liste")
        return
    for v in valeur:
        if isinstance(v, bool) or v not in autorises:
            erreurs.append(f"{prefixe}{nom} : valeur non autorisée {v!r}")
    if len(set(map(str, valeur))) != len(valeur):
        erreurs.append(f"{prefixe}{nom} : doublons")


def valider_preference_item(p, exiger_extrait: bool = True, prefixe: str = "") -> list[str]:
    """Contrôle d'UNE préférence. Renvoie la liste des erreurs (vide = valide)."""
    erreurs: list[str] = []
    if not isinstance(p, dict):
        return [f"{prefixe}la préférence doit être un objet"]
    attendues = set(_SCHEMA_PREFERENCE["required"]) - (set() if exiger_extrait else {"extrait"})
    manquantes = attendues - set(p)
    inconnues = set(p) - set(_SCHEMA_PREFERENCE["properties"])
    if manquantes:
        erreurs.append(f"{prefixe}champs manquants {sorted(manquantes)}")
    if inconnues:
        erreurs.append(f"{prefixe}champs non autorisés {sorted(inconnues)}")
    if manquantes:
        return erreurs
    if p["type"] not in TYPES:
        erreurs.append(f"{prefixe}type inconnu {p['type']!r}")
    if not isinstance(p["dure"], bool):
        erreurs.append(f"{prefixe}dure doit être un booléen")
    if p["force"] not in FORCES:
        erreurs.append(f"{prefixe}force inconnue {p['force']!r}")
    _liste(p["jours"], JOURS, "jours", erreurs, prefixe)
    _liste(p["periodes"], PERIODES, "periodes", erreurs, prefixe)
    _liste(p["creneaux"], INDEX_CRENEAUX, "creneaux", erreurs, prefixe)
    if "extrait" in p and not isinstance(p["extrait"], str):
        erreurs.append(f"{prefixe}extrait doit être une chaîne")
    if erreurs:
        return erreurs
    # Règles de cohérence (au-delà du schéma JSON pur)
    cible_vide = not (p["jours"] or p["periodes"] or p["creneaux"])
    if p["type"] in ("eviter", "souhaiter") and cible_vide:
        erreurs.append(f"{prefixe}cible vide pour une préférence {p['type']}")
    if p["type"] == "regrouper" and (p["dure"] or not cible_vide):
        erreurs.append(f"{prefixe}un regroupement n'a ni cible ni caractère dur")
    if p["creneaux"] and p["periodes"]:
        erreurs.append(f"{prefixe}créneaux et périodes ne doivent pas être combinés (créneaux plus précis)")
    return erreurs


def valider_traduction(t) -> list[str]:
    """Contrôle complet d'une traduction. Renvoie la liste des erreurs (vide = valide)."""
    if not isinstance(t, dict):
        return ["la traduction doit être un objet JSON"]
    erreurs: list[str] = []
    manquantes = set(SCHEMA_TRADUCTION["required"]) - set(t)
    inconnues = set(t) - set(SCHEMA_TRADUCTION["properties"])
    if manquantes:
        erreurs.append(f"champs manquants {sorted(manquantes)}")
    if inconnues:
        erreurs.append(f"champs non autorisés {sorted(inconnues)}")
    if manquantes:
        return erreurs
    if not isinstance(t["traduisible"], bool):
        erreurs.append("traduisible doit être un booléen")
    c = t["confiance"]
    if isinstance(c, bool) or not isinstance(c, (int, float)) or not 0 <= c <= 1:
        erreurs.append("confiance doit être un nombre entre 0 et 1")
    if not isinstance(t["raison_rejet"], str):
        erreurs.append("raison_rejet doit être une chaîne")
    if not isinstance(t["preferences"], list):
        erreurs.append("preferences doit être une liste")
    if erreurs:
        return erreurs
    if t["traduisible"] and not t["preferences"]:
        erreurs.append("traduisible = true mais aucune préférence")
    if not t["traduisible"]:
        if t["preferences"]:
            erreurs.append("traduisible = false mais des préférences sont fournies")
        if not t["raison_rejet"].strip():
            erreurs.append("traduisible = false sans raison_rejet")
    for i, p in enumerate(t["preferences"]):
        erreurs.extend(valider_preference_item(p, exiger_extrait=True, prefixe=f"preferences[{i}] : "))
    return erreurs


def creneaux_semaine(p: dict) -> frozenset[tuple[str, int]]:
    """Ensemble (jour, index) visé, sur une semaine complète de 5 jours.

    Sert à comparer deux annotations par leur SENS : « matin » et
    « créneaux 1, 2, 3 » désignent les mêmes créneaux.
    """
    jours = p["jours"] or list(JOURS)
    if p["creneaux"]:
        index = p["creneaux"]
    elif p["periodes"]:
        index = [i for i in INDEX_CRENEAUX if PERIODE_DE[i] in p["periodes"]]
    else:
        index = list(INDEX_CRENEAUX)
    if p["type"] == "regrouper":
        return frozenset()
    return frozenset((j, i) for j in jours for i in index)
