"""Carnet Kaggle du parcours chronométré : à jour avec son générateur, cellules de code valides."""

import ast
import json

from eval.kaggle import make_notebook


def test_carnet_a_jour_et_valide():
    attendu = make_notebook.build()
    sur_disque = json.loads(make_notebook.OUT.read_text(encoding="utf-8"))
    assert sur_disque == attendu, "carnet périmé : relancer python -m eval.kaggle.make_notebook"
    codes = ["".join(c["source"]) for c in attendu["cells"] if c["cell_type"] == "code"]
    assert len(codes) >= 8
    for code in codes:
        ast.parse(code)  # erreur de syntaxe = échec
    tout = "\n".join(codes)
    assert "eval.parcours_reel" in tout and "Jamais de" in "".join(attendu["cells"][0]["source"])
    assert "ngrok" not in tout and "cloudflared" not in tout  # mode A : aucune ouverture réseau
