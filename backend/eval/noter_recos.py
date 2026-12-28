"""Note la seule détection des recommandations (règles, sans modèle, quelques secondes par rapport).

    python -m eval.noter_recos --pdf rapport.pdf --or eval/jeu_or/sr-2026-18.json [--pdf … --or …]

Même code que l'application (lecture du PDF, découpage, `projet.detecter`, `reco_details.parse`) ; même
notation que `eval.noter` : trouvée, titre exact, nombre de sous-points, échéance. Utile pour vérifier une règle
sur plusieurs gabarits avant de lancer un parcours complet.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.ingest import parse as read_document
from app.retrieval.chunking import chunk_document
from app.services.projet import detecter
from app.services.reco_details import assemble, parse
from app.services.roadmap_recos import parse_deadline
from eval.noter import _norm


def noter_pdf(pdf: Path, gold: dict) -> dict:
    doc = read_document(pdf.name, pdf.read_bytes())
    chunks = chunk_document(doc, document_id="d", dossier_id="x")
    titres, cites = detecter([(c.id, c.page_start, c.text) for c in chunks])
    full, spans = assemble([(c.id, c.page_start, c.page_end, c.text) for c in chunks])
    det = parse(full, spans)
    found = {t["number"]: t for t in titres}
    rows = []
    for g in gold["recommandations"]:
        d, t = det.get(g["n"]), found.get(g["n"])
        fin = parse_deadline(d["deadline"]) if d else None
        rows.append({"n": g["n"], "trouvee": bool(t), "titre_exact": bool(t) and _norm(t["title"]) == _norm(g["titre"]),
                     "sous_points": len((d or {}).get("sub_points") or []), "sous_points_attendus": g["sous_points"],
                     "echeance_ok": bool(d) and ((fin.isoformat() if fin else None) == g["echeance"])})
    score = sum(x["trouvee"] + x["titre_exact"] + (x["sous_points"] == x["sous_points_attendus"]) + x["echeance_ok"]
                for x in rows) / (4 * len(rows))
    return {"rapport": gold["id"], "score": round(score, 3), "detail": rows,
            "numeros_en_trop": sorted(set(found) - {g["n"] for g in gold["recommandations"]}), "cites": cites}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--pdf", action="append", required=True, type=Path)
    ap.add_argument("--or", dest="gold", action="append", required=True, type=Path)
    a = ap.parse_args(argv)
    if len(a.pdf) != len(a.gold):
        ap.error("autant de --pdf que de --or")
    total = []
    for pdf, gpath in zip(a.pdf, a.gold, strict=True):
        n = noter_pdf(pdf, json.loads(gpath.read_text(encoding="utf-8")))
        total.append(n["score"])
        fautes = [f"R{x['n']}: " + ", ".join(k for k, ok in (("absente", not x["trouvee"]), ("titre", not x["titre_exact"]),
                  ("sous-points", x["sous_points"] != x["sous_points_attendus"]), ("échéance", not x["echeance_ok"])) if ok)
                  for x in n["detail"] if not (x["trouvee"] and x["titre_exact"] and x["echeance_ok"]
                                                and x["sous_points"] == x["sous_points_attendus"])]
        print(f"{n['rapport']:<22} {n['score'] * 100:5.1f} %  {'; '.join(fautes) or 'tout juste'}"
              + (f"  (numéros en trop : {n['numeros_en_trop']})" if n["numeros_en_trop"] else ""))
    print(f"{'moyenne':<22} {sum(total) / len(total) * 100:5.1f} %")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
