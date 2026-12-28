"""Variantes de gabarit des recommandations (règles, sans modèle).

Gabarit 2026 de la Cour des comptes européenne : « Recommandation n° 1 » puis le titre à la ligne, sans tiret,
une introduction « Pour le programme… » / « En ce qui concerne… », une échéance « premier trimestre 2028 ».
Avant ce correctif, aucune recommandation n'était relevée sur ce gabarit.
"""

from datetime import date

import pytest

from app.services.projet import detecter
from app.services.reco_details import assemble, parse
from app.services.roadmap_recos import parse_deadline

TITRE_1 = "Promouvoir le transfert de technologie et soutenir les activités de diffusion"
CORPS_1 = ("Pour le programme Horizon Europe de la période 2028-2034, la Commission devrait: "
           "a) élaborer les programmes de travail en tenant compte des besoins du marché; "
           "b) mieux tenir compte des besoins de financement; "
           "c) encourager les bénéficiaires à exploiter leurs résultats. "
           "Quand? D'ici au premier trimestre 2028.")


def _texte(sep: str, intro: str = "Pour le programme Horizon Europe") -> str:
    corps = CORPS_1.replace("Pour le programme Horizon Europe", intro)
    return ("Les mesures n'ont pas été évaluées (points 50 à 60).\n\n"
            f"Recommandation n° 1{sep}{TITRE_1} {corps}")


def _parse(texte: str) -> dict:
    full, spans = assemble([("c1", 7, 7, texte)])
    return parse(full, spans)


@pytest.mark.parametrize("sep", [" – ", " - ", " — ", ": ", "\n", " "])
def test_titre_avec_ou_sans_separateur(sep):
    titres, cites = detecter([("c1", 7, _texte(sep))])
    assert [t["number"] for t in titres] == [1]
    assert titres[0]["title"] == TITRE_1
    assert cites == [1]


@pytest.mark.parametrize("intro", ["Pour le programme Horizon Europe", "En ce qui concerne le programme Horizon Europe",
                                   "Dans le programme Horizon Europe", "La Commission, pour le programme"])
def test_introduction_et_sous_points(intro):
    d = _parse(_texte("\n", intro))[1]
    assert d["title"] == TITRE_1
    assert d["intro"].startswith(intro)
    assert [s["label"] for s in d["sub_points"]] == ["a", "b", "c"]
    assert d["deadline"] == "D'ici au premier trimestre 2028"
    assert d["points"] == list(range(50, 61))


def test_recommandation_sans_sous_point():
    texte = ("Recommandation n° 3\nRestructurer le système de suivi des programmes-cadres Horizon "
             "Pour le programme Horizon Europe, la Commission devrait restructurer son système de suivi. "
             "Quand? D'ici fin 2027.")
    d = _parse(texte)[3]
    assert d["title"] == "Restructurer le système de suivi des programmes-cadres Horizon"
    assert d["sub_points"] is None
    assert d["deadline"] == "D'ici fin 2027"


@pytest.mark.parametrize("texte", [
    "comme le demandait la recommandation n° 3 Horizon devait être suivi",   # mention, minuscule
    "Recommandation n° 2 (voir annexe)",                                      # pas de titre
    "Recommandations 1 à 4 Commission",                                       # plage citée
])
def test_mentions_qui_ne_sont_pas_des_titres(texte):
    titres, _ = detecter([("c1", 1, texte)])
    assert titres == []


@pytest.mark.parametrize("texte, attendu", [
    ("D'ici au premier trimestre 2028", date(2028, 3, 31)),
    ("D'ici au deuxième trimestre 2027", date(2027, 6, 30)),
    ("T3 2027", date(2027, 9, 30)),
    ("By Q1 2028", date(2028, 3, 31)),
    ("by the first quarter of 2028", date(2028, 3, 31)),
    ("D'ici au premier semestre 2027", date(2027, 6, 30)),
    ("D'ici à la mi-2027", date(2027, 6, 30)),
    ("D'ici fin 2027", date(2027, 12, 31)),
    ("D'ici à décembre 2023", date(2023, 12, 31)),
    ("D'ici à mars 2026", date(2026, 3, 31)),
    ("Immédiatement", None),
])
def test_echeances(texte, attendu):
    assert parse_deadline(texte) == attendu


@pytest.mark.parametrize("expr, attendu", [
    ("35 et encadré 1", [35]),                      # rapport spécial 20/2025
    ("42 à 45 et encadré 2", [42, 43, 44, 45]),
    ("12 à 14 et figure 3", [12, 13, 14]),
    ("24 et 28 à 32", [24, 28, 29, 30, 31, 32]),
    ("4, 7 and 9-11", [4, 7, 9, 10, 11]),
    ("50 et annexe II", [50]),
])
def test_points_sans_encadres_ni_figures(expr, attendu):
    from app.services.reco_details import numbers
    assert numbers(expr) == attendu
