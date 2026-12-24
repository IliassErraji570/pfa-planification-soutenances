"""Décomposition du score Z (préférences / regroupement) pour β = 0 et β = 5, en mémoire, sans écriture.
Lancer depuis la racine du projet : python results/calibrage_equilibrage/decomposition_z.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
import statistics as st
from planif import demo
from planif.generateur import generer
from planif.modele import POIDS_FORCE
from planif.temps import V2_30MIN
for t in ("petite", "moyenne", "grande"):
    for m in ("cpsat", "contract_net"):
        lig = {}
        for b in (0, 5):
            zp, zr, jr = [], [], []
            for g in (42, 123, 2026):
                inst, prefs = generer(t, g, V2_30MIN)
                force = {p.id: p.force for p in prefs}
                v = demo.planifier(inst, prefs, m, graine=g, limite_deterministe=30.0, poids_equilibrage=b)["verification"]
                p_ = sum(POIDS_FORCE[force[d["id"]]] * d["violations"] for d in v["preferences_souples"]["detail"])
                zp.append(p_); zr.append(v["score_Z"] - p_); jr.append(v["regroupement"]["ecart_total"])
            lig[b] = (st.mean(zp), st.mean(zr), st.mean(jr))
        print(f"{t} {m}: b0 Zpref={lig[0][0]:.1f} Zregr={lig[0][1]:.1f} jours_en_trop={lig[0][2]:.1f} | "
              f"b5 Zpref={lig[5][0]:.1f} Zregr={lig[5][1]:.1f} jours_en_trop={lig[5][2]:.1f}")
