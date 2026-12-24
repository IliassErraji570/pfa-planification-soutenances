"""Consignes et exemples (few-shot) envoyés au LLM.

Les exemples ci-dessous ne font PAS partie du jeu de test
data/gold/preferences_gold.json (vérifié par un test), pour ne pas fausser A3.
Version tracée dans les résultats d'évaluation : VERSION_PROMPT.
"""

from __future__ import annotations

import json

# 1.1 : période/créneau exclusifs, force ≠ dureté, jours hors calendrier (expériences du 29/11/2026).
# 1.2 : absences exprimées par une négation (« je serai pas ici »), souhaits explicites, plages horaires
#       « de 14:00 à 15:00 » ; doute sur la dureté -> confiance basse plutôt qu'invention.
VERSION_PROMPT = "1.2"

CONSIGNES_1_1 = """Tu traduis la préférence d'un enseignant pour la planification de soutenances.
Réponds UNIQUEMENT par un objet JSON conforme au schéma fourni, sans texte autour.

Calendrier : du lundi au vendredi UNIQUEMENT. Créneaux d'une heure, numérotés dans la journée :
1 = 08:30, 2 = 09:30, 3 = 10:30 (matin) ; 4 = 14:00, 5 = 15:00, 6 = 16:00 (après-midi).

Règle 1 - période OU créneaux, jamais les deux :
- La phrase dit « matin » ou « après-midi » sans heure : periodes = ["matin"] ou ["apres-midi"]
  et creneaux = [] (liste vide, OBLIGATOIRE).
- La phrase donne une heure (10h, 14h, « fin de journée ») : creneaux = [...] et periodes = [] (OBLIGATOIRE).
  « avant 10h » = [1, 2] ; « après 15h » = [5, 6] ; « à 14h » = [4] ; « en fin de journée » = [6].
- Ne mets JAMAIS periodes et creneaux remplis en même temps.

Règle 2 - force et dureté sont deux choses différentes :
- dure = true UNIQUEMENT si l'enseignant NE PEUT PAS être présent : absent, indisponible, en congé,
  en déplacement, cours obligatoire, « je ne peux pas », « je dois partir », ou restriction
  « seulement / uniquement / ne ... que ».
- « absolument », « vraiment », « surtout », « impératif » rendent la préférence plus FORTE
  (force = "forte") mais elle reste SOUPLE : dure = false.
- force : "forte" (absolument, vraiment, surtout), "faible" (si possible, idéalement, de préférence),
  sinon "moyenne".

Règle 3 - ne jamais inventer ni remplacer un jour :
- Les seuls jours possibles sont lundi, mardi, mercredi, jeudi, vendredi.
- Si la phrase cite samedi, dimanche, le week-end, une date, un jour férié ou un jour relatif
  (« la semaine prochaine », « demain ») : traduisible = false, preferences = [].
- Ne remplace JAMAIS un jour par un autre. Un jour ne figure dans "jours" que s'il est écrit dans la
  phrase, ou déduit de « fin de semaine » (jeudi, vendredi) / « début de semaine » (lundi, mardi).

Autres règles :
- type "eviter" : l'enseignant ne veut pas ou ne peut pas siéger sur la cible.
- type "souhaiter" : l'enseignant veut siéger sur la cible (ou seulement sur elle).
- type "regrouper" : regrouper ses soutenances sur peu de jours ; jours, periodes, creneaux vides ; dure = false.
- Une phrase peut contenir plusieurs préférences : une entrée par préférence.
- extrait : recopie le passage de la phrase qui justifie la préférence.
- Si la phrase est vague, conditionnelle, ou parle d'autre chose que des jours et horaires
  (salle, collègue, sujet) : traduisible = false, preferences = [], raison_rejet explique pourquoi.
  Ne devine jamais.
- confiance : ta certitude entre 0 et 1."""

EXEMPLES_1_1 = [
    ("Évitez le lundi matin si possible.",
     {"traduisible": True, "confiance": 0.9, "raison_rejet": "", "preferences": [
         {"type": "eviter", "dure": False, "jours": ["lundi"], "periodes": ["matin"], "creneaux": [],
          "force": "faible", "extrait": "Évitez le lundi matin si possible"}]}),
    ("Je suis en congé le mercredi.",
     {"traduisible": True, "confiance": 0.95, "raison_rejet": "", "preferences": [
         {"type": "eviter", "dure": True, "jours": ["mercredi"], "periodes": [], "creneaux": [],
          "force": "forte", "extrait": "en congé le mercredi"}]}),
    ("J'aimerais passer à 15h le jeudi, et regrouper le reste.",
     {"traduisible": True, "confiance": 0.85, "raison_rejet": "", "preferences": [
         {"type": "souhaiter", "dure": False, "jours": ["jeudi"], "periodes": [], "creneaux": [5],
          "force": "moyenne", "extrait": "passer à 15h le jeudi"},
         {"type": "regrouper", "dure": False, "jours": [], "periodes": [], "creneaux": [],
          "force": "moyenne", "extrait": "regrouper le reste"}]}),
    ("Je verrai en fonction de mon emploi du temps.",
     {"traduisible": False, "confiance": 0.9, "raison_rejet": "Aucune contrainte de jour ou d'horaire exploitable.",
      "preferences": []}),
    # Règle 1 : une période seule -> creneaux vide.
    ("Je préfère être convoqué le mercredi après-midi.",
     {"traduisible": True, "confiance": 0.9, "raison_rejet": "", "preferences": [
         {"type": "souhaiter", "dure": False, "jours": ["mercredi"], "periodes": ["apres-midi"], "creneaux": [],
          "force": "moyenne", "extrait": "le mercredi après-midi"}]}),
    # Règle 1 : une heure -> periodes vide.
    ("Pas avant 11h le vendredi.",
     {"traduisible": True, "confiance": 0.9, "raison_rejet": "", "preferences": [
         {"type": "eviter", "dure": False, "jours": ["vendredi"], "periodes": [], "creneaux": [1, 2, 3],
          "force": "moyenne", "extrait": "Pas avant 11h le vendredi"}]}),
    # Règle 2 : « surtout » = force forte, mais préférence souple.
    ("Surtout pas le mardi matin.",
     {"traduisible": True, "confiance": 0.9, "raison_rejet": "", "preferences": [
         {"type": "eviter", "dure": False, "jours": ["mardi"], "periodes": ["matin"], "creneaux": [],
          "force": "forte", "extrait": "Surtout pas le mardi matin"}]}),
    # Règle 3 : jour hors calendrier -> rejet, jamais de remplacement.
    ("Je peux venir le dimanche.",
     {"traduisible": False, "confiance": 0.95,
      "raison_rejet": "Le dimanche n'existe pas dans le calendrier (lundi à vendredi).", "preferences": []}),
]


CONSIGNES_1_2 = CONSIGNES_1_1 + """

Règle 4 - absence ou simple souhait (dureté) :
- dure = true dès que l'enseignant dit qu'il NE SERA PAS LÀ, même sans « ne » (français oral) :
  « je suis absent », « je serai absent », « je ne serai pas là », « je serai pas là », « je serai pas ici »,
  « je ne suis pas disponible », « je suis indisponible », « je ne pourrai pas venir », « pas présent ».
  Dans ce cas type = "eviter", dure = true, force = "forte".
- dure = false pour un souhait : « je préfère », « de préférence », « si possible », « j'aimerais »,
  « j'aimerais éviter », « plutôt », « idéalement », « ce serait mieux ».
- Si la phrase mélange les deux (« si possible je ne serai pas là ») ou si tu hésites : ne choisis pas au hasard,
  mets confiance <= 0.5.

Règle 5 - plages horaires précises :
- « de 14:00 à 15:00 », « de 14h à 15h », « entre 14h et 16h », « 14h-16h » : creneaux = numéros des tranches
  d'une heure qui CHEVAUCHENT la plage (1 = 08:30, 2 = 09:30, 3 = 10:30, 4 = 14:00, 5 = 15:00, 6 = 16:00),
  periodes = [].
  Exemples : de 14:00 à 15:00 = [4] ; de 14h à 16h = [4, 5] ; de 8h30 à 10h30 = [1, 2]."""

EXEMPLES_1_2 = EXEMPLES_1_1 + [
    # Règle 4 : négation orale = absence (dure).
    ("Je serai pas là le mardi de 15h à 16h.",
     {"traduisible": True, "confiance": 0.9, "raison_rejet": "", "preferences": [
         {"type": "eviter", "dure": True, "jours": ["mardi"], "periodes": [], "creneaux": [5],
          "force": "forte", "extrait": "Je serai pas là le mardi de 15h à 16h"}]}),
    ("Je ne suis pas disponible le jeudi matin.",
     {"traduisible": True, "confiance": 0.95, "raison_rejet": "", "preferences": [
         {"type": "eviter", "dure": True, "jours": ["jeudi"], "periodes": ["matin"], "creneaux": [],
          "force": "forte", "extrait": "pas disponible le jeudi matin"}]}),
    # Règle 4 : souhait = souple.
    ("J'aimerais éviter le lundi après-midi.",
     {"traduisible": True, "confiance": 0.9, "raison_rejet": "", "preferences": [
         {"type": "eviter", "dure": False, "jours": ["lundi"], "periodes": ["apres-midi"], "creneaux": [],
          "force": "moyenne", "extrait": "éviter le lundi après-midi"}]}),
    # Règle 5 : plage horaire précise.
    ("Je préfère siéger entre 10h30 et 11h30 le mercredi.",
     {"traduisible": True, "confiance": 0.9, "raison_rejet": "", "preferences": [
         {"type": "souhaiter", "dure": False, "jours": ["mercredi"], "periodes": [], "creneaux": [3],
          "force": "moyenne", "extrait": "entre 10h30 et 11h30 le mercredi"}]}),
]

PROMPTS = {"1.1": (CONSIGNES_1_1, EXEMPLES_1_1), "1.2": (CONSIGNES_1_2, EXEMPLES_1_2)}
CONSIGNES, EXEMPLES = PROMPTS[VERSION_PROMPT]          # version courante (application et nouvelles évaluations)


def messages(phrase: str, version: str = VERSION_PROMPT) -> list[dict]:
    """Messages au format chat (système, exemples, phrase à traduire). ``version`` : "1.1" pour rejouer
    exactement les expériences historiques, "1.2" (défaut) sinon."""
    consignes, exemples = PROMPTS[version]
    msgs = [{"role": "system", "content": consignes}]
    for texte, sortie in exemples:
        msgs.append({"role": "user", "content": texte})
        msgs.append({"role": "assistant", "content": json.dumps(sortie, ensure_ascii=False)})
    msgs.append({"role": "user", "content": phrase})
    return msgs
