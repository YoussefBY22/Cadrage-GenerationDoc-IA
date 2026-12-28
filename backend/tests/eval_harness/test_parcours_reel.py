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
    ok = {s["step"][:2]: s["ok"] for s in res["steps"]}
    assert {"1.", "2.", "3.", "4.", "6.", "7."} <= set(ok)  # 5. (TdR) seulement s'il y a une initiative
    c = res["counts"]
    # même chemin que l'interface : lecture puis nettoyage (bruit, doublons, nature)
    assert c["constats"] > 0 and "nettoyage" in c and c["nettoyage"]["processed"] == c["constats"]
    assert ok["1."] and ok["2."] and ok["3."] and ok["7."]
    if c["constats_actifs"]:
        assert code == 0 and c["initiatives"] > 0, res["steps"]
    else:  # tout écarté par le nettoyage : la feuille de route refuse à juste titre (aucun constat validé)
        assert not ok["4."] and "NO_VALIDATED_FINDINGS" in res["steps"][3]["error"]
    assert (out / "parcours.db").exists() and out.as_posix() in os.environ["STORAGE_URL"]
    assert (out / "parcours.md").read_text(encoding="utf-8").startswith("# Parcours")
