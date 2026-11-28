"""Pipeline de bout en bout, dans un dossier temporaire."""

from planif.modele import lire_json
from planif.pipeline import executer


def test_pipeline_bout_en_bout(tmp_path):
    sortie = executer("petite", 5, ["cpsat", "contract_net"], limite_temps_s=30,
                      racine=tmp_path, afficher=False)
    assert (tmp_path / "data" / "instances" / "petite_seed5.json").exists()
    assert (tmp_path / "data" / "preferences" / "petite_seed5.json").exists()
    for approche in ("cpsat", "contract_net"):
        r = sortie["approches"][approche]
        trace = lire_json(r["trace"])
        assert trace["approche"] == approche and trace["instance"] == "petite_seed5"
        for cle in ("date", "commit", "parametres", "versions", "resultats"):
            assert cle in trace
        assert (tmp_path / trace["planning"]).exists()
    assert sortie["approches"]["cpsat"]["verification"]["valide"]
    assert sortie["comparaison"] is not None
