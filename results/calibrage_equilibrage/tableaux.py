"""Tableaux du calibrage (par graine et moyennes) à partir du JSON brut, sans recalcul.
Usage : python results/calibrage_equilibrage/tableaux.py results/calibrage_equilibrage/calibrage.json"""
import json, sys, statistics as st
d = json.load(open(sys.argv[1], encoding="utf-8"))
g_ = lambda t, g, b, m: next(y for y in d if (y["taille"], y["graine"], y["beta"], y["methode"]) == (t, g, b, m))
print("| Taille | Graine | β | CP-SAT répartition | Écart | Z | Préf. | Statut | CN répartition | Écart | Z | Préf. | Messages |")
print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
for t in ("petite", "moyenne", "grande"):
    for g in (42, 123, 2026):
        for b in (0, 1, 2, 5):
            c, n = g_(t, g, b, "cpsat"), g_(t, g, b, "contract_net")
            print(f"| {t} | {g} | {b} | {'/'.join(map(str, c['repartition']))} | {c['ecart_total']} | {c['score_Z']} | "
                  f"{c['taux_souples']*100:.0f} % | {c['statut']} | {'/'.join(map(str, n['repartition']))} | "
                  f"{n['ecart_total']} | {n['score_Z']} | {n['taux_souples']*100:.0f} % | {n['messages']} |")
print()
print("| Taille | β | Écart CP | Z CP | Préf. CP | Écart CN | Z CN | Préf. CN |")
print("|---|---|---|---|---|---|---|---|")
for t in ("petite", "moyenne", "grande"):
    for b in (0, 1, 2, 5):
        r = []
        for m in ("cpsat", "contract_net"):
            L = [x for x in d if (x["taille"], x["beta"], x["methode"]) == (t, b, m)]
            r += [f"{st.mean(x['ecart_total'] for x in L):.1f}", f"{st.mean(x['score_Z'] for x in L):.1f}",
                  f"{st.mean(x['taux_souples'] for x in L)*100:.0f} %"]
        print(f"| {t} | {b} | " + " | ".join(r) + " |")
print("valides:", sum(x["valide"] for x in d), "/", len(d))
