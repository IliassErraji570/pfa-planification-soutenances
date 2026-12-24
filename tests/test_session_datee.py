"""Session datée librement (jours ouvrés réels) et préférences lisibles, corrigeables et traçables (application v2)."""

from dataclasses import asdict
from datetime import date

import pytest

from planif import operations as ops, variantes as va
from planif.dates import dates_session, jour_semaine, jours_ouvres, libelles_session, premier_jour_ouvre
from planif.generateur import generer
from planif.modele import instance_vers_dict
from planif.temps import V2_30MIN

JEUDI = date(2026, 12, 24)


@pytest.fixture(autouse=True)
def stockage_isole(tmp_path, monkeypatch):
    monkeypatch.setenv("PLANIF_OPERATIONS_DIR", str(tmp_path / "operations"))
    return tmp_path / "operations"


# ----------------------------------------------------------------- jours ouvrés
def test_jours_ouvres_a_partir_d_un_jeudi_sautent_le_week_end():
    assert jours_ouvres(JEUDI, 5) == [date(2026, 12, 24), date(2026, 12, 25), date(2026, 12, 28),
                                      date(2026, 12, 29), date(2026, 12, 30)]
    assert libelles_session(JEUDI, 5) == ["jeudi", "vendredi", "lundi", "mardi", "mercredi"]
    assert [jour_semaine(d) for d in jours_ouvres(JEUDI, 5)] == ["Jeudi", "Vendredi", "Lundi", "Mardi", "Mercredi"]


@pytest.mark.parametrize("choisie", [date(2026, 12, 26), date(2026, 12, 27)])      # samedi, dimanche
def test_debut_un_week_end_decale_au_lundi_suivant(choisie):
    assert premier_jour_ouvre(choisie) == date(2026, 12, 28)
    assert jours_ouvres(choisie, 2) == [date(2026, 12, 28), date(2026, 12, 29)]


def test_au_plus_cinq_jours_par_session():
    with pytest.raises(ValueError, match="5 jours"):
        jours_ouvres(JEUDI, 6)


# ----------------------------------------------------------------- données datées
def test_donnees_datees_noms_reels_et_tirage_identique():
    datee, p_datee = ops.instance("grande", 42, JEUDI)
    neutre, p_neutre = ops.instance("grande", 42)
    assert [j["libelle"] for j in datee.jours] == ["jeudi", "vendredi", "lundi", "mardi", "mercredi"]
    assert all(c.jour_libelle == next(j["libelle"] for j in datee.jours if j["id"] == c.jour) for c in datee.creneaux)
    # même tirage : jurys, indisponibilités, cibles des préférences identiques
    assert [s.jury for s in datee.soutenances] == [s.jury for s in neutre.soutenances]
    assert [e.indisponibilites for e in datee.enseignants] == [e.indisponibilites for e in neutre.enseignants]
    assert [(p.type, p.dure, p.cible.jours, p.cible.periodes) for p in p_datee] == \
           [(p.type, p.dure, p.cible.jours, p.cible.periodes) for p in p_neutre]
    # la phrase cite le VRAI jour de la règle
    noms = {j["id"]: j["libelle"] for j in datee.jours}
    for p in p_datee:
        if p.cible.jours:
            assert noms[p.cible.jours[0]] in p.texte_source.lower(), (p.texte_source, p.cible.jours)


def test_session_commencant_un_lundi_identique_aux_donnees_actuelles():
    for taille in ("petite", "moyenne", "grande"):
        a, pa = ops.instance(taille, 42, date(2026, 12, 14))
        b, pb = ops.instance(taille, 42)
        assert instance_vers_dict(a) == instance_vers_dict(b) and [asdict(x) for x in pa] == [asdict(x) for x in pb]
        assert ops.empreinte_instance(a) == ops.empreinte_instance(b)


def test_modele_scientifique_v1_non_datable():
    with pytest.raises(ValueError, match="v1-60min"):
        generer("petite", 42, libelles_jours=["jeudi", "vendredi"])
    with pytest.raises(ValueError, match="invalides"):
        generer("petite", 42, V2_30MIN, libelles_jours=["jeudi", "jeudi"])


def test_dates_session_controle_la_coherence_des_noms_de_jours():
    datee, _ = ops.instance("moyenne", 42, JEUDI)
    assert dates_session(datee, JEUDI) == {"J1": "2026-12-24", "J2": "2026-12-25", "J3": "2026-12-28"}
    neutre, _ = ops.instance("moyenne", 42)                                 # lundi, mardi, mercredi
    with pytest.raises(ValueError, match="pas datées"):
        dates_session(neutre, JEUDI)


def test_jour_ajoute_est_le_jour_ouvre_suivant():
    datee, _ = ops.instance("moyenne", 42, JEUDI)                           # jeudi, vendredi, lundi
    plus = ops.ajouter_jour(datee)
    assert plus.jours[-1]["libelle"] == "mardi"
    assert dates_session(plus, JEUDI)["J4"] == "2026-12-29"


# ----------------------------------------------------------------- génération datée de bout en bout
def test_generation_datee_jeudi_coherente():
    inst, gen = ops.instance("grande", 42, JEUDI)
    prefs, resume = ops.preferences_autorisees("grande", 42, inst, gen)
    e = ops.creer_execution("grande", 42, prefs, resume, limite_deterministe=3, date_debut=JEUDI)
    assert e["calendrier"]["dates"] == {"J1": "2026-12-24", "J2": "2026-12-25", "J3": "2026-12-28",
                                        "J4": "2026-12-29", "J5": "2026-12-30"}
    for m in ("cpsat", "contract_net"):
        plan = ops.charger_planning(e["plannings"][m])
        inst_p = ops.charger_instance(plan["instance_sha"])
        noms = {j["id"]: j["libelle"] for j in inst_p.jours}
        for d in plan["soutenances"]:
            assert d["jour_semaine"] == jour_semaine(date.fromisoformat(d["date"]))
            assert d["jour_semaine"].lower() == noms[d["jour"]]                # données = calendrier réel
    ops.definir_reference(e["plannings"]["contract_net"])
    assert ops.etat_tableau_de_bord()["etat"] in ("valide", "en_attente")
    assert ops.verifier_reference(e["plannings"]["contract_net"])["contraintes_actuelles"]


def test_indisponibilite_attachee_a_sa_date_reelle():
    inst, _ = ops.instance("grande", 42, JEUDI)
    dates = dates_session(inst, JEUDI)
    a = ops.ajouter_indisponibilite_initiale("grande", 42, inst, "E03", "J2", debut="10:00", fin="11:30",
                                             date_jour=dates["J2"])          # vendredi 25/12
    assert a["date_jour"] == "2026-12-25"
    lundi = date(2026, 12, 21)                                               # 21, 22, 23, 24, 25
    inst_l, _ = ops.instance("grande", 42, lundi)
    actives, hors = ops.indisponibilites_session("grande", 42, inst_l, dates_session(inst_l, lundi))
    assert [(x["jour"], x["debut"]) for x in actives] == [("J5", "10:00")] and hors == []
    assert actives[0]["creneaux"] == ["J5-C4", "J5-C5", "J5-C6"]
    apres, _ = ops.instance("grande", 42, date(2026, 12, 28))                # 28 → 1er janvier
    actives, hors = ops.indisponibilites_session("grande", 42, apres, dates_session(apres, date(2026, 12, 28)))
    assert actives == [] and [x["id"] for x in hors] == [a["id"]]
    assert len(ops.lister_indisponibilites_initiales("grande", 42)) == 1    # jamais supprimée


def test_preference_en_francais_suit_le_vrai_jour():
    from planif.nlp.fournisseurs import FournisseurRegles
    inst, gen = ops.instance("grande", 42, JEUDI)
    s = ops.traduire_et_enregistrer("grande", 42, "E01", "Je ne peux pas le mercredi.", FournisseurRegles())
    ops.confirmer_saisie("grande", 42, inst, s["id"], s["propositions"])
    for debut, attendu in ((JEUDI, "J5"), (date(2026, 12, 14), "J3")):     # mercredi 30/12 ; mercredi 16/12
        i, g = ops.instance("grande", 42, debut)
        p = [x for o, x in ops.preferences_avec_origine("grande", 42, i, g) if o.startswith("sai:")]
        assert p and p[0].cible.jours == [attendu], (debut, p[0].cible.jours)


def test_regle_sur_un_jour_hors_session_signalee_et_non_transmise():
    from planif.nlp.fournisseurs import FournisseurRegles
    lundi, _ = ops.instance("moyenne", 42, date(2026, 12, 14))               # lundi, mardi, mercredi
    s = ops.traduire_et_enregistrer("moyenne", 42, "E01", "Je ne peux pas le mercredi.", FournisseurRegles())
    ops.confirmer_saisie("moyenne", 42, lundi, s["id"], s["propositions"])
    jeudi, g = ops.instance("moyenne", 42, JEUDI)                            # jeudi, vendredi, lundi
    assert not [o for o, _ in ops.preferences_avec_origine("moyenne", 42, jeudi, g) if o.startswith("sai:")]
    hors = ops.regles_hors_session("moyenne", 42, jeudi)
    assert [h["phrase"] for h in hors] == ["Je ne peux pas le mercredi."]
    assert ops.etat_preferences("moyenne", 42)["saisies"][0]["statut"] == "confirmee"   # conservée


def test_assistant_conflits_parle_des_vrais_jours():
    """Même conflit que l'exemple de l'Étudiant 001, mais session commençant un jeudi : J1 = jeudi."""
    inst, gen = ops.instance("moyenne", 42, JEUDI)                           # jeudi, vendredi, lundi
    prefs, resume = ops.preferences_autorisees("moyenne", 42, inst, gen)
    ops.ajouter_indisponibilite_initiale("moyenne", 42, inst, "E01", "J1", debut="08:30", fin="11:30",
                                         date_jour="2026-12-24")
    actives, _ = ops.indisponibilites_session("moyenne", 42, inst, dates_session(inst, JEUDI))
    e = ops.creer_execution("moyenne", 42, prefs, resume, limite_deterministe=5, indisponibilites_initiales=actives,
                            date_debut=JEUDI)
    assert ops.planning_propose(e) is None
    titres = [p["titre"] for p in va.analyser("moyenne", 42, e)["propositions"]]
    assert any("libérer le jeudi matin" in x for x in titres), titres
    assert not any("lundi matin" in x and "E01" in x for x in titres)
    expl = " ".join(r for b in va.analyser("moyenne", 42, e)["explication"]["bloquees"] for j in b["jury"]
                    for r in j["raisons"])
    assert "jeudi matin (indisponibilité déclarée)" in expl


# ----------------------------------------------------------------- préférences lisibles et corrigeables
def test_phrase_composee_deux_regles_et_pas_de_doublon():
    inst, gen = ops.instance("grande", 42)
    lignes = ops.preferences_reference_affichees("grande", 42, inst, gen)
    composees = [l for l in lignes if l["regles_dans_la_phrase"] == 2]
    assert composees and {l["preference"].type for l in composees} == {"eviter", "regrouper"}
    assert ops.doublons_preferences("grande", 42, inst, gen) == {}


def test_doublon_detecte_entre_reference_et_saisie():
    inst, gen = ops.instance("grande", 42)
    p = next(x for x in gen if x.type == "eviter" and not x.dure and x.cible.periodes)
    regle = ops.regle_de(p, inst)
    from planif.nlp.fournisseurs import FournisseurFactice
    import json
    brut = json.dumps({"traduisible": True, "confiance": 0.9, "raison_rejet": "",
                       "preferences": [{**regle, "extrait": "x"}]})
    s = ops.traduire_et_enregistrer("grande", 42, p.enseignant, "phrase répétée", FournisseurFactice({}, defaut=brut))
    ops.confirmer_saisie("grande", 42, inst, s["id"], [regle])
    d = ops.doublons_preferences("grande", 42, inst, gen)
    assert d[f"gen:{p.id}"] == [f"sai:{s['id']}:1"]


def test_correction_tracee_transmise_et_annulable():
    inst, gen = ops.instance("grande", 42)
    p = next(x for x in gen if x.type == "eviter" and not x.dure)
    initiale = ops.regle_de(p, inst)
    corrigee = {**initiale, "dure": True, "periodes": ["apres-midi"]}
    with pytest.raises(ops.ValidationRefusee, match="confirmation"):
        ops.corriger_preference("grande", 42, inst, gen, p.id, corrigee, " ")
    c = ops.corriger_preference("grande", 42, inst, gen, p.id, corrigee, "Accord de l'enseignant (courriel)")
    assert c["regle_initiale"] == initiale and c["regle_corrigee"] == {k: corrigee[k] for k in ops.CHAMPS_REGLE}
    prefs, _ = ops.preferences_autorisees("grande", 42, inst, gen)
    eff = next(x for o, x in ops.preferences_avec_origine("grande", 42, inst, gen) if o == f"gen:{p.id}")
    assert eff.dure and eff.cible.periodes == ["apres-midi"] and eff.texte_source == p.texte_source
    assert sum(x.dure for x in prefs) == sum(x.dure for x in gen) + 1        # transmise aux deux méthodes
    l = next(x for x in ops.preferences_reference_affichees("grande", 42, inst, gen) if x["id"] == p.id)
    assert l["correction"]["id"] == c["id"] and l["nature"] == "stricte" and l["preference"].dure is False
    with pytest.raises(ops.ValidationRefusee, match="déjà en vigueur"):
        ops.corriger_preference("grande", 42, inst, gen, p.id, corrigee, "encore")
    ops.annuler_correction("grande", 42, c["id"], "Erreur de saisie")
    eff = next(x for o, x in ops.preferences_avec_origine("grande", 42, inst, gen) if o == f"gen:{p.id}")
    assert not eff.dure and eff.cible.periodes == p.cible.periodes          # règle d'origine rétablie
    etat = ops.etat_preferences("grande", 42)
    assert etat["corrections"][0]["annulation"]["motif"] == "Erreur de saisie"   # rien d'effacé
    types = [d["texte"] for d in va.journal_decisions()]
    assert any("corrigée" in t for t in types) and any("Correction de la préférence" in t for t in types)
    # retrouver la valeur initiale, la correction, sa confirmation et son annulation
    evts = {e["type"]: e for e in ops.lister_evenements()}
    assert evts["preference_corrigee"]["regle_initiale"] == initiale
    assert evts["preference_corrigee"]["confirmation"].startswith("Accord")
    assert evts["correction_annulee"]["motif"] == "Erreur de saisie"


def test_les_deux_methodes_recoivent_la_regle_corrigee():
    inst, gen = ops.instance("moyenne", 42)
    p = next(x for x in gen if x.type == "eviter" and not x.dure)
    ops.corriger_preference("moyenne", 42, inst, gen, p.id, {**ops.regle_de(p, inst), "dure": True}, "Accord")
    prefs, resume = ops.preferences_autorisees("moyenne", 42, inst, gen)
    e = ops.creer_execution("moyenne", 42, prefs, resume, limite_deterministe=5)
    for m in ("cpsat", "contract_net"):                                     # même liste pour les deux
        assert e["preferences"] == [asdict(x) for x in prefs]
    assert sum(x["dure"] for x in e["preferences"]) == sum(x.dure for x in gen) + 1


def test_regroupement_affiche_sans_tiret():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
    from ui.composants import libelle_preference, regle_lisible
    inst, gen = ops.instance("grande", 42, JEUDI)
    r = next(x for x in gen if x.type == "regrouper")
    assert libelle_preference(r, inst) == "sur l'ensemble de ses jours de soutenance"
    assert regle_lisible(r, inst).startswith("Regrouper ses soutenances") and "—" in regle_lisible(r, inst)
    e = next(x for x in gen if x.type == "eviter" and x.cible.jours)
    noms = {j["id"]: j["libelle"] for j in inst.jours}
    assert noms[e.cible.jours[0]] in libelle_preference(e, inst)
