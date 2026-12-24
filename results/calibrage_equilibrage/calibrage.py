"""Calibrage EN MÉMOIRE du poids d'équilibrage β (application v2, aucune écriture dans le projet).
Même β et mêmes données pour CP-SAT et Contract Net ; vérificateur indépendant ; limite CP-SAT = 30 (défaut app)."""
import json
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
from planif import demo  # noqa: E402
from planif.generateur import generer  # noqa: E402
from planif.temps import V2_30MIN  # noqa: E402

sortie = []
debut = time.perf_counter()
for taille in ("petite", "moyenne", "grande"):
    for graine in (42, 123, 2026):
        inst, prefs = generer(taille, graine, V2_30MIN)
        jour_de = {c.id: c.jour for c in inst.creneaux}
        n, d = len(inst.soutenances), len(inst.jours)
        bas, haut = n // d, -(-n // d)
        for beta in (0, 1, 2, 5):
            for m in ("cpsat", "contract_net"):
                r = demo.planifier(inst, prefs, m, graine=graine, limite_deterministe=30.0, poids_equilibrage=beta)
                ind = demo.indicateurs(r)
                c = Counter(jour_de[a["creneau"]] for a in r["planning"]["affectations"])
                rep = [c.get(j["id"], 0) for j in inst.jours]
                ecart = sum(max(0, x - haut) + max(0, bas - x) for x in rep)
                sortie.append({"taille": taille, "graine": graine, "beta": beta, "methode": m, "repartition": rep,
                               "cible": [bas, haut], "ecart_total": ecart, "valide": ind["valide"],
                               "taux_souples": ind["taux_souples"], "score_Z": ind["score_Z"],
                               "statut": ind.get("statut_solveur"), "messages": ind["messages"],
                               "temps_s": round(ind["temps_s"], 3)})
                print(taille, graine, beta, m, rep, ecart, ind["valide"], ind["taux_souples"], ind["score_Z"],
                      ind.get("statut_solveur"), ind["messages"], flush=True)
Path(sys.argv[1]).write_text(json.dumps(sortie, ensure_ascii=False, indent=1), encoding="utf-8")
print("durée", round(time.perf_counter() - debut), "s")
