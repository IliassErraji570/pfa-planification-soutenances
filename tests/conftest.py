"""Outils communs aux tests : construction de mini-instances écrites à la main."""

from dataclasses import asdict

import pytest

from planif.modele import Cible, Creneau, Enseignant, Instance, Preference, Salle, Soutenance


def construire_instance(soutenances, enseignants, creneaux, nb_salles=1, taille_jury=2):
    """soutenances : [(id, encadrant, jury)] ; enseignants : {id: [indisponibilités]} ;
    creneaux : [(id, jour, periode)]."""
    jours = sorted({j for _, j, _ in creneaux})
    par_jour = max(sum(1 for _, j, _ in creneaux if j == jj) for jj in jours)
    return Instance(
        meta={"nom": "mini", "taille": "test", "graine": 0},
        parametres={"taille_jury": taille_jury, "duree_creneau_min": 60, "creneaux_par_jour": par_jour},
        jours=[{"id": j, "libelle": j} for j in jours],
        creneaux=[Creneau(id=c, jour=j, jour_libelle=j, index=i + 1, debut="", fin="", periode=p)
                  for i, (c, j, p) in enumerate(creneaux)],
        salles=[Salle(id=f"R{i + 1}", nom=f"Salle {i + 1}") for i in range(nb_salles)],
        enseignants=[Enseignant(id=e, nom=e, indisponibilites=list(ind)) for e, ind in enseignants.items()],
        soutenances=[Soutenance(id=s, titre=s, etudiant=s, encadrant=enc, jury=list(j))
                     for s, enc, j in soutenances],
    )


def pref(id_, ens, type_, dure=False, jours=(), periodes=(), creneaux=(), force="moyenne", texte="test"):
    return Preference(id=id_, enseignant=ens, texte_source=texte, traduisible=True, type=type_, dure=dure,
                      cible=Cible(list(jours), list(periodes), list(creneaux)), force=force)


def en_json(inst, prefs):
    """Formes dictionnaire attendues par le vérificateur."""
    return asdict(inst), {"preferences": [asdict(p) for p in prefs]}


@pytest.fixture
def mini_deux_creneaux():
    """1 soutenance, jury {A, B}, deux créneaux le même jour (matin, après-midi)."""
    return construire_instance(
        soutenances=[("S1", "A", ["A", "B"])],
        enseignants={"A": [], "B": []},
        creneaux=[("J1-C1", "J1", "matin"), ("J1-C2", "J1", "apres-midi")],
    )
