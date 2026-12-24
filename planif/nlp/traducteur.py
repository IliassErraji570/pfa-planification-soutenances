"""Traducteur : texte libre -> traduction JSON validée -> préférences du modèle.

Chaîne de décision pour UNE phrase (jamais de « réparation » silencieuse) :
  1. le fournisseur renvoie un texte brut ;
  2. JSON illisible                    -> rejet "json_invalide" ;
  3. JSON non conforme au schéma       -> rejet "schema_invalide" ;
  4. traduisible = false               -> rejet "non_traduisible" (ambiguë / hors périmètre) ;
  5. la phrase cite un jour hors calendrier (samedi, dimanche, week-end, férié)
                                       -> rejet "jour_hors_calendrier" : le schéma n'autorise que
     lundi..vendredi, un LLM contraint peut donc REMPLACER le jour (observé : samedi -> vendredi) ;
  6. confiance < seuil                 -> rejet "confiance_insuffisante" ;
  7. sinon                             -> "acceptee".
Une phrase rejetée ne produit AUCUNE contrainte.
"""

from __future__ import annotations

import json
import re
import time
import unicodedata
from dataclasses import dataclass, field

from planif.modele import Cible, Instance, Preference, valider_preferences
from planif.nlp.fournisseurs import FournisseurIndisponible
from planif.nlp.schema import DEBUT_CRENEAU, valider_traduction
from planif.temps import creneaux_chevauchant, hhmm, minutes

SEUIL_CONFIANCE = 0.6   # HYPOTHÈSE : en dessous, la phrase est rejetée
HORS_CALENDRIER = re.compile(r"\b(samedis?|dimanches?|week-?ends?|feries?)\b")


def jours_hors_calendrier(phrase: str) -> list[str]:
    """Mentions de jours qui n'existent pas dans le calendrier (lundi à vendredi)."""
    t = "".join(c for c in unicodedata.normalize("NFD", phrase.lower()) if unicodedata.category(c) != "Mn")
    return HORS_CALENDRIER.findall(t)


@dataclass
class ResultatTraduction:
    phrase: str
    statut: str                         # "acceptee" ou "rejetee"
    motif: str = ""                     # json_invalide, schema_invalide, non_traduisible, ...
    details: list[str] = field(default_factory=list)
    traduction: dict | None = None      # présente seulement si le JSON est conforme au schéma
    brut: str = ""
    duree_s: float = 0.0

    @property
    def acceptee(self) -> bool:
        return self.statut == "acceptee"


class Traducteur:
    def __init__(self, fournisseur, seuil_confiance: float = SEUIL_CONFIANCE):
        self.fournisseur = fournisseur
        self.seuil = seuil_confiance

    def traduire(self, phrase: str) -> ResultatTraduction:
        debut = time.perf_counter()

        def fin(statut, motif="", details=(), traduction=None, brut=""):
            return ResultatTraduction(phrase, statut, motif, list(details), traduction, brut,
                                      round(time.perf_counter() - debut, 4))
        try:
            brut = self.fournisseur.generer(phrase)
        except FournisseurIndisponible as err:
            return fin("rejetee", "fournisseur_indisponible", [str(err)])
        try:
            donnees = json.loads(brut)
        except (json.JSONDecodeError, TypeError) as err:
            return fin("rejetee", "json_invalide", [str(err)], brut=str(brut))
        erreurs = valider_traduction(donnees)
        if erreurs:
            return fin("rejetee", "schema_invalide", erreurs, brut=brut)
        if not donnees["traduisible"]:
            return fin("rejetee", "non_traduisible", [donnees["raison_rejet"]], donnees, brut)
        hors = jours_hors_calendrier(phrase)
        if hors:
            return fin("rejetee", "jour_hors_calendrier",
                       [f"la phrase cite {sorted(set(hors))} : hors calendrier lundi-vendredi ; "
                        f"traduction acceptée par le fournisseur refusée (jour possiblement remplacé)"],
                       donnees, brut)
        if donnees["confiance"] < self.seuil:
            return fin("rejetee", "confiance_insuffisante",
                       [f"confiance {donnees['confiance']} < seuil {self.seuil}"], donnees, brut)
        return fin("acceptee", traduction=donnees, brut=brut)


# ---------------------------------------------------------------------------
# Conversion vers le modèle de données du projet (modele.Preference)
# ---------------------------------------------------------------------------
class JourHorsInstance(ValueError):
    """La phrase vise un jour qui n'existe pas dans l'instance (ex. vendredi en taille petite)."""


def vers_preferences(resultat: ResultatTraduction, id_enseignant: str, inst: Instance,
                     prochain_id: int = 1) -> list[Preference]:
    """Préférences du modèle pour une phrase ACCEPTÉE. Lève JourHorsInstance si besoin."""
    if not resultat.acceptee:
        return []
    id_jour = {j["libelle"]: j["id"] for j in inst.jours}
    prefs = []
    for k, p in enumerate(resultat.traduction["preferences"]):
        absents = [j for j in p["jours"] if j not in id_jour]
        if absents:
            raise JourHorsInstance(f"jour(s) {absents} absent(s) de l'instance {inst.meta.get('nom')}")
        jours = [id_jour[j] for j in p["jours"]]
        if p["creneaux"]:
            # Les numéros 1..6 du schéma désignent des HEURES (grille d'1 h, DEBUT_CRENEAU), pas des
            # identifiants d'instance : conversion par chevauchement horaire. v1 : résultat identique ;
            # v2 (30 min) : le numéro 4 (14:00–15:00) donne les créneaux de 14:00 et 14:30.
            cible = Cible(creneaux=sorted(
                cid for d in (jours or list(id_jour.values())) for i in p["creneaux"]
                for cid in creneaux_chevauchant(inst.creneaux, d, DEBUT_CRENEAU[i],
                                                hhmm(minutes(DEBUT_CRENEAU[i]) + 60))))
        else:
            cible = Cible(jours=jours, periodes=list(p["periodes"]))
        prefs.append(Preference(
            id=f"P{prochain_id + k:03d}", enseignant=id_enseignant, texte_source=resultat.phrase,
            traduisible=True, type=p["type"], dure=p["dure"], cible=cible, force=p["force"],
            justification=f"extrait : « {p['extrait']} »"))
    valider_preferences(prefs, inst)      # contrôle final par les règles du modèle
    return prefs


def traduire_instance(inst: Instance, traducteur: Traducteur) -> tuple[list[Preference], list[dict]]:
    """Traduit toutes les phrases `preferences_texte` des enseignants.

    Renvoie (préférences acceptées, rejets). Les rejets sont listés, jamais convertis.
    """
    prefs, rejets = [], []
    for e in inst.enseignants:
        for phrase in e.preferences_texte:
            r = traducteur.traduire(phrase)
            try:
                nouvelles = vers_preferences(r, e.id, inst, prochain_id=len(prefs) + 1)
            except JourHorsInstance as err:
                rejets.append({"enseignant": e.id, "phrase": phrase, "motif": "jour_hors_instance",
                               "details": [str(err)]})
                continue
            if r.acceptee:
                prefs.extend(nouvelles)
            else:
                rejets.append({"enseignant": e.id, "phrase": phrase, "motif": r.motif, "details": r.details})
    return prefs, rejets
