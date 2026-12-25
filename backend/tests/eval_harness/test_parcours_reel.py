"""Parcours sans interface (eval.parcours_reel) avec le faux modèle : toutes les étapes passent et la base
utilisée est celle du dossier de sortie, jamais data/app.db."""

import json
import os

import pytest

from app.config import get_settings
from eval import parcours_reel
from tests.e2e.test_parcours import generate


@pytest.fixture(autouse=True)
def _env_propre(monkeypatch):
    avant = dict(os.environ)  # le script écrit dans os.environ : tout est remis à la fin
    for k in ("STORAGE_URL", "UPLOAD_DIR", "AUTH_MODE", "LLM_PROVIDER", "LOG_LEVEL"):
        monkeypatch.delenv(k, raising=False)
    get_settings.cache_clear()
    yield
    os.environ.clear()
    os.environ.update(avant)
    get_settings.cache_clear()


def test_parcours_faux_modele(tmp_path, monkeypatch):
    gold = generate(7, tmp_path / "corpus")
    doc = gold.documents[0]
    pdf = tmp_path / "corpus" / next(iter(doc.paths.values()))
    out = tmp_path / "out"
    code = parcours_reel.main(["--fake", "--pdf", str(pdf), "--out", str(out), "--label", "test"])
    res = json.loads((out / "parcours.json").read_text(encoding="utf-8"))
    assert code == 0, res["steps"]
    assert [s["step"][:2] for s in res["steps"]] == ["1.", "2.", "3.", "4.", "5.", "6.", "7."]
    assert res["counts"]["constats"] > 0 and res["counts"]["initiatives"] > 0
    assert (out / "parcours.db").exists() and out.as_posix() in os.environ["STORAGE_URL"]
    assert (out / "parcours.md").read_text(encoding="utf-8").startswith("# Parcours")
