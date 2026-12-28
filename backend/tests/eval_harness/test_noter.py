"""Notation d'une sortie du parcours contre une grille du jeu d'or (calcul pur)."""

import json

from eval import noter

GOLD = {"id": "mini", "recommandations": [
    {"n": 1, "titre": "Promouvoir le transfert", "sous_points": 2, "echeance": "2028-03-31", "points": [[1, 3]]},
    {"n": 2, "titre": "Suivre", "sous_points": 0, "echeance": "2027-12-31", "points": [[4, 5]]}],
    "feuille_de_route": {"axes": 2, "initiatives": 3},
    "constats_attendus": [{"reco": 1, "paragraphes": [2], "resume": "a"},
                          {"reco": 1, "paragraphes": [3], "resume": "b"},
                          {"reco": 2, "paragraphes": [5], "resume": "c"}],
    "positifs": [6], "a_ecarter": {"methode": [1], "contexte": [4]}}


def test_noter(tmp_path):
    run = {"label": "t", "date": "2026-12-25", "total_seconds": 120, "steps": [{"step": "1.", "ok": True}],
           "counts": {"recommandations_detail": [
               {"n": 1, "titre": "Promouvoir le  transfert.", "sous_points": 2, "echeance": "D'ici au premier trimestre 2028"},
               {"n": 2, "titre": "Autre titre", "sous_points": 1, "echeance": "D'ici fin 2027"}],
               "axes": 2, "initiatives": 3, "tor": {"ok": 1}, "cdc": None}}
    constats = [{"paragraph": 2, "status": "active"}, {"paragraph": 5, "status": "discarded"},
                {"paragraph": 1, "status": "active"}, {"paragraph": 6, "status": "active"},
                {"paragraph": None, "status": "active"}]
    (tmp_path / "parcours.json").write_text(json.dumps(run), encoding="utf-8")
    (tmp_path / "constats.json").write_text(json.dumps(constats), encoding="utf-8")
    n = noter.noter(tmp_path, GOLD)
    d = {x["n"]: x for x in n["recommandations"]["detail"]}
    assert d[1]["titre_exact"] and d[1]["echeance_ok"] and d[1]["sous_points"] == 2
    assert not d[2]["titre_exact"] and d[2]["echeance_ok"]
    assert n["recommandations"]["score"] == 6 / 8
    k = n["constats"]
    assert k["couverts"] == 1 and k["actifs"] == 4  # le constat écarté (§ 5) ne compte pas
    assert k["bruit_methode_contexte"] == 1 and k["positifs_gardes_comme_constats"] == 1 and k["sans_paragraphe"] == 1
    assert k["par_recommandation"] == {"1": "1/2", "2": "0/1"}
    assert "Couverture" not in noter.markdown(n) and "couverture 33 %" in noter.markdown(n)


def test_grilles_reelles_coherentes():
    from pathlib import Path
    grilles = sorted(Path("eval/jeu_or").glob("*.json"))
    assert len(grilles) >= 5
    for f in grilles:
        g = json.loads(f.read_text(encoding="utf-8"))
        ns = [r["n"] for r in g["recommandations"]]
        assert ns == list(range(1, len(ns) + 1)), f.name
        assert all(r["titre"] and r["sous_points"] >= 0 for r in g["recommandations"]), f.name
        fdr = g["feuille_de_route"]
        assert fdr["axes"] == len(ns), f.name
        assert fdr["initiatives"] == sum(max(1, r["sous_points"]) for r in g["recommandations"]), f.name
        ecart = set(g["a_ecarter"]["methode"]) | set(g["a_ecarter"]["contexte"])
        assert not ecart & {p for c in g["constats_attendus"] for p in c["paragraphes"]}, f.name


def test_echeance_sans_date(tmp_path):
    gold = {**GOLD, "recommandations": [{**GOLD["recommandations"][0], "echeance": None}], "constats_attendus": []}
    run = {"label": "t", "date": "d", "total_seconds": 1, "steps": [], "counts": {"recommandations_detail": [
        {"n": 1, "titre": "Promouvoir le transfert", "sous_points": 2, "echeance": "Pour toute révision à venir"}]}}
    (tmp_path / "parcours.json").write_text(json.dumps(run), encoding="utf-8")
    n = noter.noter(tmp_path, gold)
    assert n["recommandations"]["score"] == 1.0 and n["constats"]["couverture"] is None
    assert "non notée" in noter.markdown(n)
