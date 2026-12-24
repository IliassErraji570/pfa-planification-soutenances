"""Agrégation des résultats d'expérience (moyenne, écart-type, min, max) par groupe.

Les valeurs absentes (None : non mesuré, non applicable, planning non valide)
sont EXCLUES du calcul et comptées à part ; elles ne sont jamais remplacées par 0.
"""

from __future__ import annotations

import statistics
from collections import defaultdict


def agreger(lignes: list[dict], cles: list[str], mesures: list[str]) -> list[dict]:
    groupes = defaultdict(list)
    for l in lignes:
        groupes[tuple(l.get(c) for c in cles)].append(l)
    sortie = []
    for valeurs_cles, membres in sorted(groupes.items(), key=lambda kv: tuple(map(str, kv[0]))):
        g = dict(zip(cles, valeurs_cles))
        g["n"] = len(membres)
        for m in mesures:
            vals = [l[m] for l in membres if isinstance(l.get(m), (int, float)) and not isinstance(l.get(m), bool)]
            bools = [l[m] for l in membres if isinstance(l.get(m), bool)]
            if bools and not vals:                      # booléen : nombre de « vrai »
                g[m] = {"vrais": sum(bools), "n": len(bools)}
                continue
            g[m] = {
                "moyenne": round(statistics.fmean(vals), 4) if vals else None,
                "ecart_type": round(statistics.stdev(vals), 4) if len(vals) > 1 else None,
                "min": min(vals) if vals else None, "max": max(vals) if vals else None,
                "n_mesures": len(vals), "n_absents": len(membres) - len(vals),
            }
        sortie.append(g)
    return sortie


def fmt(stat: dict | None, pourcent: bool = False, decimales: int = 2) -> str:
    """Texte « moyenne ± écart-type » (ou « vrais/n » pour un booléen)."""
    if stat is None:
        return "n/a"
    if "vrais" in stat:
        return f"{stat['vrais']}/{stat['n']}"
    if stat["moyenne"] is None:
        return "n/a"

    def v(x):
        return f"{x * 100:.0f} %" if pourcent else f"{x:.{decimales}f}"
    s = v(stat["moyenne"])
    if stat["ecart_type"] is not None:
        s += f" ± {v(stat['ecart_type'])}"
    if stat["n_absents"]:
        s += f" ({stat['n_mesures']}/{stat['n_mesures'] + stat['n_absents']})"
    return s
