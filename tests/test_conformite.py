"""Exigences non fonctionnelles vérifiables automatiquement : N2 (secrets) et N3 (données fictives)."""

import re
from pathlib import Path

from planif.generateur import TAILLES, generer

RACINE = Path(__file__).resolve().parents[1]
MOTIFS_SECRETS = [re.compile(p) for p in (r"sk-[A-Za-z0-9]{20,}", r"(?i)api[_-]?key\s*=\s*['\"][^'\"]{8,}",
                                           r"(?i)password\s*=\s*['\"][^'\"]{4,}", r"AKIA[0-9A-Z]{16}")]


def test_n2_aucun_secret_dans_le_code_et_env_exclu():
    gitignore = (RACINE / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert ".env" in gitignore and "!.env.example" in gitignore
    fichiers = [p for d in ("planif", "app", "tests", "docs") for p in (RACINE / d).rglob("*")
                if p.suffix in {".py", ".md", ".toml", ".json"} and p.is_file()]
    fichiers += [RACINE / "README.md", RACINE / ".env.example", RACINE / ".streamlit" / "config.toml"]
    for f in fichiers:
        texte = f.read_text(encoding="utf-8", errors="ignore")
        for motif in MOTIFS_SECRETS:
            assert not motif.search(texte), f"secret possible dans {f.relative_to(RACINE)}"


def test_n3_donnees_fictives_uniquement():
    for taille in TAILLES:
        inst, _ = generer(taille, 42)
        assert all(re.fullmatch(r"Enseignant \d{2}", e.nom) for e in inst.enseignants)
        assert all(re.fullmatch(r"Étudiant \d{3}", s.etudiant) for s in inst.soutenances)
        assert all(s.titre.startswith("Projet fictif") for s in inst.soutenances)
