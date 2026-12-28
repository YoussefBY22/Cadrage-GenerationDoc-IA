"""Lot 3 : constats propres (bruit écarté, doublons fusionnés réversibles, reformulation sûre) et
recommandations complètes (sous-points, échéance, paragraphes cités)."""

from app.services import finding_clean as fc
from app.services.reco_details import assemble, finding_links, numbers, parse

RAPPORT = [
    ("c1", 40, 40, ("86 Nous avons relevé d'importantes lacunes dans le cadre (points 18 à 26).\n"
                   "87 La Commission a fait appel à des consultants (points 24 et 28 à 32).")),
    ("c2", 42, 42, ("Recommandation n° 1 – Compléter le cadre en place régissant le recours aux consultants\n"
                   "La Commission devrait continuer à développer son cadre. Ce cadre devrait:\n"
                   "a) définir les formes de soutien;\nb) comporter des orientations; 43\n"
                   "Quand? D'ici à décembre 2023.\n"
                   "88 Nous avons constaté que la Commission avait respecté le règlement (points 34 à 36).")),
    ("c3", 43, 43, ("Recommandation n° 2 – Améliorer la surveillance des risques\n"
                   "La Commission devrait analyser les risques.\nQuand? D'ici à juin 2024.")),
]


def test_recommandation_complete():
    full, spans = assemble(RAPPORT)
    d = parse(full, spans)
    r1 = d[1]
    assert r1["title"].startswith("Compléter le cadre")
    assert r1["intro"].startswith("La Commission devrait")
    assert [x["label"] for x in r1["sub_points"]] == ["a", "b"]
    assert r1["sub_points"][1]["text"] == "comporter des orientations"  # numéro de page retiré
    assert r1["deadline"] == "D'ici à décembre 2023"
    assert r1["points"] == [18, 19, 20, 21, 22, 23, 24, 25, 26, 28, 29, 30, 31, 32]
    assert d[2]["points"] == [34, 35, 36] and d[2]["deadline"] == "D'ici à juin 2024"


def test_numeros_de_points():
    assert numbers("24 et 28 à 32") == [24, 28, 29, 30, 31, 32]
    assert numbers("4, 7 and 9-11") == [4, 7, 9, 10, 11]


def test_constat_relie_a_sa_recommandation():
    full, _ = assemble([("c", 1, 1, "17 Contexte.\n\n20 La Commission ne documentait pas ses besoins.")])
    links = finding_links(full, {"f": "La Commission ne documentait pas ses besoins."},
                          [{"id": "R1", "points": [18, 19, 20]}])
    assert links["f"]["paragraph"] == 20 and links["f"]["recommendation_ids"] == ["R1"]


def test_bruit_et_reformulation_par_regle():
    assert fc.noise_reason("Nous avons examiné si la Commission avait mis en place un cadre approprié.")
    assert fc.noise_reason("La figure 6 présente une ventilation des montants contractuels.")
    assert fc.noise_reason("La figure 8 montre que certaines directions générales dépendent de peu de contractants.") is None
    assert fc.rule_rewrite("Nous avons constaté que les DG ne documentaient pas leurs besoins.") == \
        "Il a été constaté que les DG ne documentaient pas leurs besoins."
    assert fc.rule_rewrite("Cela étant, certains prestataires gagnent souvent.") == \
        "Il a été constaté que certains prestataires gagnent souvent."


def test_garde_fou_chiffres():
    assert fc._numbers("22 % de 600,1 millions") == {"22", "600,1"}


def test_regle_ou_condition_n_est_pas_un_manque():
    assert fc.kind_check("probleme", "Si elles considèrent ces risques critiques, elles sont censées les signaler.")[0] == "contexte"
    assert fc.kind_check("probleme", "Nous avons constaté que les DG ne documentaient pas leurs besoins.")[0] == "probleme"
    assert fc.kind_check("probleme", "Cette concentration crée un risque de dépendance excessive.")[0] == "probleme"


def test_numero_de_page_n_est_pas_un_paragraphe():
    from app.services.reco_details import paragraph_at
    texte = "2\n\nSynthèse\nI Chaque année\n\n30 Lorsque les DG"
    assert paragraph_at(texte, 5) is None and paragraph_at(texte, 40) == 30


def test_regle_simple_corrigee_et_fusion_prudente():
    assert fc.rule_rewrite("Par conséquent, nous avons observé un risque de dépendance.") == \
        "Il a été observé un risque de dépendance."
    assert fc.rule_rewrite("11 Au sein de la structure, les DG décident.") == "Il a été constaté qu'au sein de la structure, les DG décident."
    assert "locaux." in fc.rule_rewrite("Les contractants travaillant dans ses locaux14. Elle précise.")
    assert not fc.same_finding(
        "Les lignes directrices donnaient des orientations pour le suivi et l'analyse de la contribution des travaux.",
        "Les lignes directrices donnaient des orientations concernant la planification et la justification du recours.")
    assert fc.same_finding("Seules certaines directions générales procédaient à des évaluations ex post une fois les contrats achevés.",
                           "Seules certaines directions générales procédaient à des évaluations ex post une fois les contrats conclus.")


def test_debut_des_observations():
    from app.services.reco_details import observations_start
    full, spans = assemble(RAPPORT)
    assert observations_start(full, spans) == 18  # plus petit paragraphe cité (points 18 à 26 / 34 à 36)
    seule = [RAPPORT[0], RAPPORT[1]]  # une seule recommandation qui cite des points : on ne devine rien
    full1, spans1 = assemble(seule)
    assert observations_start(full1, spans1) is None


def test_constat_de_l_introduction_ecarte(repo):
    """Un constat pris dans l'introduction (avant les observations) est écarté comme contexte, avec sa raison ;
    un constat des observations reste."""
    from types import SimpleNamespace

    from sqlalchemy import select

    from app.storage import schema as s
    texte = ("04 Le programme disposait d'un budget de 79 milliards d'euros mais n'était pas évalué.\n"
             "05 La Commission n'a pas analysé les besoins des PME.\n"
             "06 Les appels ne visaient pas les technologies proches du marché (points 5 et 6).\n"
             "Recommandation n° 1 – Mieux cibler\nLa Commission devrait cibler.\nQuand? D'ici fin 2027.\n"
             "07 Le suivi ne couvrait pas les résultats (points 7 et 8).\n"
             "Recommandation n° 2 – Mieux suivre\nLa Commission devrait suivre.\nQuand? D'ici fin 2028.")
    from app.llm import FakeProvider
    from app.services import ingestion
    from tests.services.test_generation import USER
    did = repo.create_dossier("D", "Client", "fr", "usr_dev")
    doc = ingestion.ingest(repo, FakeProvider(), did, "rapport.txt", texte.encode(), USER, role="diagnostic")
    with repo.engine.connect() as c:
        cks = c.execute(select(s.chunks.c.id).where(s.chunks.c.dossier_id == did)).scalars().all()
    rows = [SimpleNamespace(id="fa", quote="Le programme disposait d'un budget de 79 milliards d'euros mais "
                            "n'était pas évalué.", text="", source_ids=cks),
            SimpleNamespace(id="fb", quote="La Commission n'a pas analysé les besoins des PME.", text="",
                            source_ids=cks)]
    assert doc and cks
    out = fc.before_observations(repo.engine, did, rows)
    assert out == [("fa", 4, 5)]
