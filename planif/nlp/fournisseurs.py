"""Fournisseurs de traduction. Chacun renvoie le TEXTE BRUT de sa réponse ;
le traducteur le valide ensuite de la même façon pour tous.

- FournisseurOllama : vrai LLM local via l'API HTTP d'Ollama (bibliothèque
  standard `urllib`, aucune dépendance, aucune clé API, coût nul : N2, N4).
- FournisseurRegles : traducteur à RÈGLES (expressions régulières).
  Ce n'est PAS un LLM. Il sert de référence (baseline) et permet de faire
  tourner toute la chaîne sans Ollama. Ses résultats ne valent pas pour A3.
- FournisseurFactice : renvoie des réponses écrites à l'avance (tests).
"""

from __future__ import annotations

import json
import re
import unicodedata
import urllib.error
import urllib.request

from planif.nlp.prompt import VERSION_PROMPT, messages
from planif.nlp.schema import DEBUT_CRENEAU, JOURS, SCHEMA_TRADUCTION


class FournisseurIndisponible(RuntimeError):
    """Le service (par exemple Ollama) ne répond pas."""


# ---------------------------------------------------------------------------
class FournisseurOllama:
    est_llm = True

    # Modèle retenu le 29/11/2026 (aucune fausse contrainte dure sur 53 phrases, contre plusieurs
    # pour llama3.2:3b) : voir docs/cadrage/decisions_et_hypotheses.md, R-21.
    def __init__(self, modele: str = "qwen2.5:3b", hote: str = "http://localhost:11434",
                 graine: int = 42, delai_s: float = 120.0, version_prompt: str = VERSION_PROMPT):
        self.nom, self.modele, self.hote = "ollama", modele, hote.rstrip("/")
        self.graine, self.delai_s, self.version_prompt = graine, delai_s, version_prompt

    def parametres(self) -> dict:
        return {"modele": self.modele, "hote": self.hote, "temperature": 0, "seed": self.graine,
                "version_prompt": self.version_prompt}

    def disponible(self) -> bool:
        """True si le serveur répond ET si le modèle demandé est installé."""
        try:
            with urllib.request.urlopen(f"{self.hote}/api/tags", timeout=2) as r:
                modeles = {m["name"] for m in json.load(r).get("models", [])}
        except (OSError, ValueError):
            return False
        return self.modele in modeles

    def generer(self, phrase: str) -> str:
        corps = {
            "model": self.modele,
            "messages": messages(phrase, self.version_prompt),
            "format": SCHEMA_TRADUCTION,        # sortie structurée contrainte par le schéma
            "stream": False,
            "options": {"temperature": 0, "seed": self.graine},
        }
        requete = urllib.request.Request(f"{self.hote}/api/chat", data=json.dumps(corps).encode("utf-8"),
                                         headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(requete, timeout=self.delai_s) as r:
                return json.load(r)["message"]["content"]
        except (urllib.error.URLError, OSError) as err:
            raise FournisseurIndisponible(f"Ollama injoignable sur {self.hote} : {err}") from err


# ---------------------------------------------------------------------------
class FournisseurFactice:
    """Réponses fixées à l'avance : {phrase: texte brut}. Pour les tests uniquement."""
    est_llm = False

    def __init__(self, reponses: dict[str, str], defaut: str = ""):
        self.nom, self.modele = "factice", None
        self.reponses, self.defaut = reponses, defaut

    def parametres(self) -> dict:
        return {}

    def disponible(self) -> bool:
        return True

    def generer(self, phrase: str) -> str:
        return self.reponses.get(phrase, self.defaut)


# ---------------------------------------------------------------------------
def _sans_accents(texte: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texte) if unicodedata.category(c) != "Mn")


class FournisseurRegles:
    """Baseline NON-LLM à base de règles. Volontairement simple et prudente :
    si elle ne reconnaît aucune cible, elle rejette la phrase."""
    est_llm = False

    AMBIGU = ["je ne sais pas", "peut-etre", "selon", "je verrai", "flexible", "peu importe",
              "n'importe", "semaine prochaine", "samedi", "dimanche", "salle", "jury", "collegue",
              "trop tot", "trop tard", "comme d'habitude", "si besoin", "ca depend", "a voir",
              "reunion pedagogique", "sujet", "pas de contrainte"]
    REGROUPER = ["regroup", "meme journee", "une seule journee", "enchain", "concentr",
                 "le moins de jours", "d'affilee", "a la suite", "en bloc", "meme jour"]
    DUR = ["absent", "indisponible", "pas disponible", "ne peux pas", "ne pourrai pas", "impossible",
           "en conge", "en deplacement", "en mission", "ne serai pas la", "ne suis pas la",
           "obligatoire", "exclu", "hors de question"]
    RESTRICTIF = [r"\bque le\b", r"\bque l'", r"\bqu'a\b", r"\buniquement\b", r"\bseulement\b",
                  r"\bexclusivement\b"]
    NEGATIF = [r"\bpas\b", r"\bevit", r"\bsauf\b", r"\bplutot pas\b", r"\bjamais\b", r"\bni\b",
               r"\bexclu", r"\babsent", r"\bindisponible", r"\bimpossible", r"\bconge\b",
               r"\bdeplacement\b", r"\bmission\b", r"\bobligatoire\b", r"\bpartir\b"]
    FORT = ["absolument", "imperati", "vraiment", "surtout", "a tout prix"]
    FAIBLE = ["si possible", "idealement", "eventuellement", "si vous pouvez", "de preference", "si cela"]

    def __init__(self):
        self.nom, self.modele = "regles", "baseline-regles-v1"

    def parametres(self) -> dict:
        return {"modele": self.modele}

    def disponible(self) -> bool:
        return True

    def generer(self, phrase: str) -> str:
        t = _sans_accents(phrase.lower()).replace("’", "'")
        rejet = next((m for m in self.AMBIGU if m in t), None)
        if rejet:
            return json.dumps({"traduisible": False, "confiance": 0.7, "preferences": [],
                               "raison_rejet": f"formulation vague ou hors périmètre ({rejet})"})
        prefs = [p for clause in self._clauses(t) if (p := self._clause(clause))]
        if not prefs:
            return json.dumps({"traduisible": False, "confiance": 0.6, "preferences": [],
                               "raison_rejet": "aucun jour, période ou horaire reconnu"})
        return json.dumps({"traduisible": True, "confiance": 0.8, "raison_rejet": "", "preferences": prefs},
                          ensure_ascii=False)

    @staticmethod
    def _clauses(t: str) -> list[str]:
        return [c.strip() for c in re.split(r"[;.!]|,\s*(?:et|mais|par contre)\s|\s+mais\s|\s+et\s+(?=j|je|si)", t)
                if c.strip()]

    def _clause(self, c: str) -> dict | None:
        force = ("forte" if any(m in c for m in self.FORT)
                 else "faible" if any(m in c for m in self.FAIBLE) else "moyenne")
        if any(m in c for m in self.REGROUPER):
            return {"type": "regrouper", "dure": False, "jours": [], "periodes": [], "creneaux": [],
                    "force": force, "extrait": c}
        jours = [j for j in JOURS if re.search(rf"\b{j}s?\b", c)]
        if "fin de semaine" in c or "fin de la semaine" in c:
            jours += ["jeudi", "vendredi"]
        if "debut de semaine" in c or "debut de la semaine" in c:
            jours += ["lundi", "mardi"]
        if "milieu de semaine" in c or "milieu de la semaine" in c:
            jours += ["mercredi"]
        creneaux = self._creneaux(c)
        periodes = []
        if not creneaux:
            if re.search(r"\bmatin", c):
                periodes.append("matin")
            if re.search(r"apres-?midi|aprem", c):
                periodes.append("apres-midi")
        if not (jours or periodes or creneaux):
            return None
        restrictif = any(re.search(m, c) for m in self.RESTRICTIF)
        negatif = any(re.search(m, c) for m in self.NEGATIF)
        dure = restrictif or any(m in c for m in self.DUR)
        type_ = "souhaiter" if restrictif or not negatif else "eviter"
        return {"type": type_, "dure": dure, "jours": sorted(set(jours), key=JOURS.index),
                "periodes": periodes, "creneaux": creneaux, "force": "forte" if dure else force,
                "extrait": c}

    @staticmethod
    def _creneaux(c: str) -> list[int]:
        def minutes(h, m):
            return int(h) * 60 + int(m or 0)
        debut = {i: minutes(*h.split(":")) for i, h in DEBUT_CRENEAU.items()}
        if "fin de journee" in c:
            return [6]
        if "debut de matinee" in c:
            return [1]
        if "fin de matinee" in c:
            return [3]
        if "debut d'apres-midi" in c or "debut d'apres midi" in c:
            return [4]
        m = re.search(r"avant (\d{1,2})\s*h\s*(\d{2})?", c)
        if m:
            return [i for i, d in debut.items() if d < minutes(*m.groups())]
        m = re.search(r"(?:apres|a partir de) (\d{1,2})\s*h\s*(\d{2})?", c)
        if m:
            return [i for i, d in debut.items() if d >= minutes(*m.groups())]
        m = re.search(r"partir a (\d{1,2})\s*h\s*(\d{2})?", c)
        if m:   # « je dois partir à 15h » : créneaux qui finissent après cette heure
            return [i for i, d in debut.items() if d + 60 > minutes(*m.groups())]
        m = re.search(r"\ba (\d{1,2})\s*h\s*(\d{2})?", c)
        if m:
            return [i for i, d in debut.items() if d == minutes(*m.groups())]
        return []
