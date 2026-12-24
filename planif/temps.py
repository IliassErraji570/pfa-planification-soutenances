"""Modèles temporels : durée des créneaux et plages de travail.

- V1_60MIN : modèle historique des expériences scientifiques (6 créneaux d'1 h par jour). INCHANGÉ.
- V2_30MIN : modèle de l'application de gestion (12 créneaux de 30 min par jour).

Mêmes plages de travail : 08:30–11:30 et 14:00–17:00 (la pause du midi = absence de créneaux).
Un identifiant de créneau (J1-C4) n'a de sens qu'avec le modèle de son instance :
C4 = 14:00 en v1, 10:00 en v2. Toujours interpréter un créneau via ses heures (debut, fin).
"""

from __future__ import annotations

from dataclasses import dataclass

PLAGES = (("08:30", "11:30", "matin"), ("14:00", "17:00", "apres-midi"))


def minutes(h: str) -> int:
    hh, mm = h.split(":")
    return int(hh) * 60 + int(mm)


def hhmm(m: int) -> str:
    return f"{m // 60:02d}:{m % 60:02d}"


@dataclass(frozen=True)
class ModeleTemporel:
    nom: str
    duree_min: int
    plages: tuple[tuple[str, str, str], ...] = PLAGES

    def horaires(self) -> list[tuple[str, str, str]]:
        """(début, fin, période) de chaque créneau d'une journée, dans l'ordre."""
        sortie = []
        for debut, fin, periode in self.plages:
            t = minutes(debut)
            while t + self.duree_min <= minutes(fin):
                sortie.append((hhmm(t), hhmm(t + self.duree_min), periode))
                t += self.duree_min
        return sortie

    def heures_possibles(self) -> list[str]:
        """Heures de début ET de fin possibles pour saisir une indisponibilité (pas = durée d'un créneau)."""
        heures = []
        for debut, fin, _ in self.horaires():
            for h in (debut, fin):
                if h not in heures:
                    heures.append(h)
        return heures


V1_60MIN = ModeleTemporel("v1-60min", 60)
V2_30MIN = ModeleTemporel("v2-30min", 30)
MODELES = {m.nom: m for m in (V1_60MIN, V2_30MIN)}


def modele_de(parametres: dict) -> str:
    """Nom du modèle d'une instance (les instances historiques n'ont pas le champ : v1)."""
    return parametres.get("modele_temporel", V1_60MIN.nom)


def creneaux_chevauchant(creneaux, jour: str, debut: str, fin: str) -> list[str]:
    """Créneaux du jour qui chevauchent [debut, fin[ : c.debut < fin et c.fin > debut.

    Une indisponibilité qui commence ou finit au milieu d'un créneau bloque ce créneau entier.
    """
    d, f = minutes(debut), minutes(fin)
    if f <= d:
        raise ValueError(f"Intervalle vide ou inversé : {debut}–{fin}")
    return [c.id for c in creneaux if c.jour == jour and minutes(c.debut) < f and minutes(c.fin) > d]
