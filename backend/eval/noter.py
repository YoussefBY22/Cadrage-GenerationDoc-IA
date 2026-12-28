"""Note une sortie de `eval.parcours_reel` contre une grille du jeu d'or (sans modèle, calcul pur).

    python -m eval.noter --resultats <dossier de sortie> --or eval/jeu_or/eca-24-2026-abrege.json

Mesures :
- **recommandations** : trouvées, titre exact, nombre de sous-points, échéance (même date de fin) ;
- **feuille de route** : axes et initiatives attendus ;
- **constats** : *couverture* (part des constats attendus retrouvés : un constat actif rattaché à l'un de leurs
  paragraphes), *bruit* (constats actifs pris dans un paragraphe de méthode ou de contexte, ou dans un point
  positif), constats sans paragraphe ;
- **TdR et CdC** : sections rédigées, refusées, en attente d'une décision.
Sortie : `note.json` et `note.md` dans le dossier de résultats.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.services.roadmap_recos import parse_deadline


def _plage(ranges: list[list[int]]) -> set[int]:
    return {n for a, b in ranges for n in range(a, b + 1)}


def _norm(t: str) -> str:
    return " ".join((t or "").lower().replace("’", "'").split()).rstrip(" .")


def noter(res_dir: Path, gold: dict) -> dict:
    run = json.loads((res_dir / "parcours.json").read_text(encoding="utf-8"))
    c = run["counts"]
    trouvees = {r["n"]: r for r in c.get("recommandations_detail", [])}
    recos = []
    for g in gold["recommandations"]:
        r = trouvees.get(g["n"])
        fin = parse_deadline(r["echeance"]) if r else None
        recos.append({"n": g["n"], "trouvee": bool(r),
                      "titre_exact": bool(r) and _norm(r["titre"]) == _norm(g["titre"]),
                      "sous_points": (r or {}).get("sous_points"), "sous_points_attendus": g["sous_points"],
                      # échéance sans date (« pour toute révision à venir ») : juste si l'outil n'en invente pas
                      "echeance_ok": bool(r) and ((fin.isoformat() if fin else None) == g["echeance"])})
    rec_score = sum(x["trouvee"] + x["titre_exact"] + (x["sous_points"] == x["sous_points_attendus"])
                    + x["echeance_ok"] for x in recos) / (4 * len(recos))

    constats = []
    if (res_dir / "constats.json").exists():
        constats = json.loads((res_dir / "constats.json").read_text(encoding="utf-8"))
    actifs = [f for f in constats if f.get("status", "active") == "active"]
    paras = [f.get("paragraph") for f in actifs]
    couverts = [g for g in gold["constats_attendus"] if any(p in g["paragraphes"] for p in paras)]
    ecarter = set(gold["a_ecarter"]["methode"]) | set(gold["a_ecarter"]["contexte"])
    bruit = [f for f in actifs if f.get("paragraph") in ecarter]
    # un point positif n'est une erreur que s'il est présenté comme un problème (nature « positif » = juste)
    positifs_actifs = [f for f in actifs if f.get("paragraph") in set(gold["positifs"])
                       and f.get("kind") not in ("positif",)]
    natures = {k: sum(1 for f in actifs if f.get("kind") == k) for k in ("probleme", "positif", "contexte")}
    sans_para = [f for f in actifs if f.get("paragraph") is None]
    par_reco = {}
    for g in gold["constats_attendus"]:
        d = par_reco.setdefault(g["reco"], [0, 0])
        d[1] += 1
        d[0] += g in couverts

    fdr = gold.get("feuille_de_route", {})
    note = {
        "label": run["label"], "date": run["date"], "grille": gold["id"],
        "duree_totale_min": round(run["total_seconds"] / 60, 1),
        "etapes_en_echec": [s["step"] for s in run["steps"] if not s["ok"]],
        "recommandations": {"score": round(rec_score, 3), "detail": recos},
        "feuille_de_route": {"axes": c.get("axes"), "axes_attendus": fdr.get("axes"),
                             "initiatives": c.get("initiatives"), "initiatives_attendues": fdr.get("initiatives"),
                             "vagues": c.get("vagues")},
        "constats": {"actifs": len(actifs), "total": len(constats),
                     "couverture": round(len(couverts) / len(gold["constats_attendus"]), 3) if gold["constats_attendus"] else None,
                     "couverts": len(couverts), "attendus": len(gold["constats_attendus"]),
                     "par_recommandation": {str(k): f"{v[0]}/{v[1]}" for k, v in sorted(par_reco.items())},
                     "manques": [f"§ {'-'.join(map(str, g['paragraphes']))} : {g['resume']}"
                                 for g in gold["constats_attendus"] if g not in couverts],
                     "bruit_methode_contexte": len(bruit),
                     "bruit_detail": sorted({f.get('paragraph') for f in bruit}),
                     "positifs_gardes_comme_constats": len(positifs_actifs),
                     "sans_paragraphe": len(sans_para), "natures": natures},
        "tdr": c.get("tor"), "cdc": c.get("cdc"),
    }
    return note


def markdown(n: dict) -> str:
    r, f, k = n["recommandations"], n["feuille_de_route"], n["constats"]
    L = [f"# Note « {n['label']} » contre la grille {n['grille']}", "",
         f"- Durée totale : **{n['duree_totale_min']} min**"
         + (f" · étapes en échec : {', '.join(n['etapes_en_echec'])}" if n["etapes_en_echec"] else ""),
         f"- Recommandations : **{r['score'] * 100:.0f} %** (trouvée, titre exact, sous-points, échéance)",
         (f"- Feuille de route : {f['axes']} axes / {f['axes_attendus']} attendus · "
         f"{f['initiatives']} initiatives / {f['initiatives_attendues']} attendues · vagues {f['vagues']}"),
         (f"- Constats : **couverture {'non notée' if k['couverture'] is None else f'{k["couverture"] * 100:.0f} %'}** ({k['couverts']}/{k['attendus']}) · "
         f"par recommandation {k['par_recommandation']} · {k['actifs']} actifs"),
         (f"- Bruit : {k['bruit_methode_contexte']} constats pris dans la méthode ou le contexte "
         f"{k['bruit_detail']} · {k['positifs_gardes_comme_constats']} points positifs présentés comme problèmes · "
         f"{k['sans_paragraphe']} sans paragraphe · natures {k['natures']}"),
         f"- TdR : {n['tdr']} · CdC : {n['cdc']}", "", "| Reco | Trouvée | Titre exact | Sous-points | Échéance |",
         "|---|---|---|---|---|"]
    for x in r["detail"]:
        oui = lambda b: "oui" if b else "**non**"
        L.append(f"| {x['n']} | {oui(x['trouvee'])} | {oui(x['titre_exact'])} | "
                 f"{x['sous_points']} / {x['sous_points_attendus']} | {oui(x['echeance_ok'])} |")
    if k["manques"]:
        L += ["", "## Constats attendus non retrouvés", ""] + [f"- {m}" for m in k["manques"]]
    return "\n".join(L) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--resultats", type=Path, required=True)
    ap.add_argument("--or", dest="gold", type=Path, required=True)
    a = ap.parse_args(argv)
    note = noter(a.resultats, json.loads(a.gold.read_text(encoding="utf-8")))
    (a.resultats / "note.json").write_text(json.dumps(note, ensure_ascii=False, indent=1), encoding="utf-8")
    md = markdown(note)
    (a.resultats / "note.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
