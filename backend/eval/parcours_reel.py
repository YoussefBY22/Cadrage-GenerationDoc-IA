"""Parcours complet sans interface, chronométré étape par étape : rapport(s) → documents.

    python -m eval.parcours_reel --pdf rapport.pdf [--pdf autre.pdf] --out resultats/ [--label pc-gtx1650]

Même chemin que l'utilisateur (l'API de l'application, appelée en interne) :
import → constats → validation automatique → recommandations → feuille de route → TdR → CdC → exports.

- **Base temporaire** créée dans `--out` : la base de l'utilisateur (`data/app.db`) n'est jamais ouverte.
- Le modèle vient de l'environnement (LLM_PROVIDER, OLLAMA_*), comme pour le serveur. `--fake` : sans GPU.
- La validation des constats est **automatique** ici : elle sert à mesurer, pas à remplacer le consultant.
- Sortie : `parcours.json` (temps par étape, compteurs, machine, réglages), `parcours.md` (résumé lisible),
  les documents exportés (docx) et un export JSON de chaque livrable pour la comparaison avec le jeu d'or.

Prévu pour tourner aussi sur Kaggle (données publiques uniquement) : même commande, autre GPU.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path


def _gpu() -> str | None:
    if not shutil.which("nvidia-smi"):
        return None
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
                             check=False, capture_output=True, text=True, timeout=10).stdout.strip()
        return out or None
    except (OSError, subprocess.SubprocessError):
        return None


def _env(out: Path, fake: bool) -> None:
    """Réglages AVANT le premier `get_settings()` : base et fichiers dans le dossier de sortie."""
    db = out / "parcours.db"
    if db.exists():
        db.unlink()
    os.environ["STORAGE_URL"] = f"sqlite+pysqlite:///{db.as_posix()}"
    os.environ["UPLOAD_DIR"] = str(out / "uploads")
    os.environ["AUTH_MODE"] = "dev"
    os.environ.setdefault("LOG_LEVEL", "WARNING")
    if fake:
        os.environ["LLM_PROVIDER"] = "fake"


class Chrono:
    def __init__(self) -> None:
        self.steps: list[dict] = []

    def run(self, name: str, fn, **info):
        t0 = time.perf_counter()
        print(f"[{datetime.now():%H:%M:%S}] {name}…", flush=True)
        try:
            result = fn()
            ok, err = True, None
        except Exception as exc:  # noqa: BLE001 — une étape qui échoue n'arrête pas la mesure des suivantes
            result, ok, err = None, False, f"{type(exc).__name__}: {exc}"
        sec = round(time.perf_counter() - t0, 1)
        self.steps.append({"step": name, "seconds": sec, "ok": ok, "error": err, **info})
        print(f"    {'ok' if ok else 'ÉCHEC'} en {sec} s" + (f" — {err}" if err else ""), flush=True)
        return result


def _check(r, *codes):
    if r.status_code not in (codes or (200, 201)):
        raise RuntimeError(f"{r.request.method} {r.request.url.path} → {r.status_code} {r.text[:300]}")
    return r


def parcours(pdfs: list[Path], out: Path, label: str, mode: str, fake: bool) -> dict:
    from fastapi.testclient import TestClient

    from app import __version__
    from app.config import get_settings
    from app.generation.template_loader import load_template
    from app.llm import FakeProvider
    from app.main import create_app

    settings = get_settings()
    provider = None
    if fake:
        from tests.services.test_generation_fakes import honest
        def handler(prompt, schema):  # faux modèle : nomme aussi les axes (regroupement par le sens)
            if schema.__name__ == "LLMAxisName":
                return {"name": "Axe de test"}
            if schema.__name__ == "LLMRewrite":  # nettoyage : reformulation et nature
                q = prompt.split("PHRASE DU RAPPORT : « ", 1)[-1].split(" »", 1)[0]
                return {"nature": "probleme", "texte": "Il a été constaté que " + q[:1].lower() + q[1:]}
            return honest(prompt, schema)
        provider = FakeProvider(handler=handler)
    ch = Chrono()
    counts: dict = {}
    exports: list[str] = []
    with TestClient(create_app(provider)) as api:
        A = "/api/v1"
        did = _check(api.post(f"{A}/dossiers", json={"name": f"Parcours {label}", "client_name": "Test public"})
                     ).json()["id"]

        def ingest():
            for p in pdfs:
                _check(api.post(f"{A}/dossiers/{did}/documents", files={"file": (p.name, p.read_bytes())},
                                data={"role": "diagnostic"}), 201)  # rapport d'audit
        ch.run("1. import et indexation", ingest, documents=len(pdfs))

        def findings():
            # même chemin que l'interface : tâche de fond = lecture PUIS nettoyage (bruit, doublons, nature)
            job = _check(api.post(f"{A}/dossiers/{did}/jobs", json={"kind": "findings"}), 202).json()
            while job["status"] == "running":
                time.sleep(2)
                job = _check(api.get(f"{A}/jobs/{job['id']}")).json()
            if job["status"] != "done":
                raise RuntimeError(f"tâche {job['status']} : {job.get('error')}")
            counts["nettoyage"] = {k: v for k, v in (job["result"] or {}).get("clean", {}).items()}
            items = _check(api.get(f"{A}/dossiers/{did}/findings")).json()
            actifs = [f for f in items if f.get("status", "active") == "active"]
            counts["constats"] = len(items)
            counts["constats_actifs"] = len(actifs)
            counts["natures"] = {k: sum(1 for f in actifs if f.get("kind") == k) for k in ("probleme", "positif", "contexte")}
            for f in actifs:  # le consultant valide ce qui reste ; ici, validation automatique (mesure)
                _check(api.patch(f"{A}/findings/{f['id']}", json={"validated": True}))
            return job
        ch.run("2. constats (lecture + nettoyage, comme l'interface)", findings)

        def recos():
            r = _check(api.post(f"{A}/dossiers/{did}/recommendations:extract")).json()
            ov = _check(api.get(f"{A}/dossiers/{did}/recommendations")).json()
            items = [x for rep in ov["reports"] for x in rep["recommendations"]]
            counts["recommandations"] = len(items)
            counts["controle_recommandations"] = [rep["check"]["status"] for rep in ov["reports"]]
            counts["recommandations_detail"] = [
                {"n": x.get("number"), "titre": x.get("title") or "",
                 "sous_points": len(x.get("sub_points") or []), "echeance": x.get("deadline")} for x in items]
            counts["alertes_recommandations"] = r.get("alerts")
            return r
        ch.run("3. recommandations (règles)", recos)

        road = ch.run("4. feuille de route", lambda: _check(
            api.post(f"{A}/dossiers/{did}/roadmap:generate", json={"mode": mode})).json(), mode=mode)
        ini = None
        if road:
            items = road["roadmap"]["items"]
            counts["initiatives"] = len(items)
            counts["axes"] = len({(i.get("initiative") or {}).get("axis") for i in items} - {None})
            waves = [i.get("wave") for i in items if i.get("wave") is not None]
            counts["vagues"] = {f"vague {w}": waves.count(w) for w in sorted(set(waves))}
            ini = items[0]["initiative"]["id"] if items else None

        def deliverable(kind: str):
            body = {"type": kind, "initiative_id": ini} if kind == "tor" else {"type": kind}
            did_ = _check(api.post(f"{A}/dossiers/{did}/deliverables", json=body), 201).json()["deliverable_id"]
            stats = {"ok": 0, "refus": 0, "decision": 0}
            for spec in load_template(kind, "fr").sections:
                r = api.post(f"{A}/deliverables/{did_}/sections/{spec.key}:generate")
                st = (r.json().get("status") if r.status_code == 200 else None) or "erreur"
                stats["ok" if st == "ok" else "decision" if "decision" in st else "refus"] += 1
            counts[kind] = stats
            return did_
        tor = ch.run("5. TdR (première initiative)", lambda: deliverable("tor")) if ini else None
        cdc = ch.run("6. cahier des charges", lambda: deliverable("cdc"))

        def export_all():
            cs = api.get(f"{A}/dossiers/{did}/findings")
            if cs.status_code == 200:  # constats avec leur paragraphe du rapport : notés contre le jeu d'or
                (out / "constats.json").write_text(json.dumps(cs.json(), ensure_ascii=False, indent=1),
                                                   encoding="utf-8")
                exports.append("constats.json")
            for name, d in (("feuille-de-route", road and road.get("deliverable_id")), ("tdr", tor), ("cdc", cdc)):
                if not d:
                    continue
                full = api.get(f"{A}/deliverables/{d}")
                if full.status_code == 200:
                    (out / f"{name}.json").write_text(json.dumps(full.json(), ensure_ascii=False, indent=1),
                                                      encoding="utf-8")
                    exports.append(f"{name}.json")
            # pas d'export Word : l'application n'exporte qu'un livrable approuvé par un humain (voulu)
        ch.run("7. sauvegarde des livrables (JSON)", export_all)

    total = round(sum(s["seconds"] for s in ch.steps), 1)
    return {
        "label": label, "date": datetime.now(UTC).isoformat(timespec="seconds"), "version": __version__,
        "machine": {"os": platform.platform(), "python": sys.version.split()[0], "gpu": _gpu()},
        "model": {"provider": settings.llm_provider, "generation": settings.ollama_generation_model,
                  "proposal": settings.ollama_proposal_model, "embedding": settings.ollama_embedding_model,
                  "num_ctx": settings.ollama_num_ctx, "num_gpu": settings.ollama_num_gpu,
                  "ollama_env": {k: v for k, v in os.environ.items() if k.startswith("OLLAMA_")
                                 and k in ("OLLAMA_FLASH_ATTENTION", "OLLAMA_KV_CACHE_TYPE", "OLLAMA_NUM_PARALLEL")}},
        "documents": [p.name for p in pdfs], "roadmap_mode": mode,
        "steps": ch.steps, "total_seconds": total, "counts": counts, "exports": exports,
    }


def _markdown(res: dict) -> str:
    L = [f"# Parcours « {res['label']} » — {res['date']}", "",
         f"- Machine : {res['machine']['gpu'] or 'pas de GPU NVIDIA détecté'} · {res['machine']['os']}",
         (f"- Modèle : {res['model']['provider']} {res['model']['generation'] or ''} "
          f"(fenêtre {res['model']['num_ctx'] or 'défaut'}) · "
          f"{res['model']['ollama_env'] or 'réglages Ollama par défaut'}"),
         f"- Documents : {', '.join(res['documents'])} · feuille de route : mode {res['roadmap_mode']}", "",
         "| Étape | Durée | Résultat |", "|---|---|---|"]
    for s in res["steps"]:
        m, sec = divmod(int(s["seconds"]), 60)
        L.append(f"| {s['step']} | {m} min {sec:02d} s | {'ok' if s['ok'] else 'échec : ' + (s['error'] or '')[:80]} |")
    m, sec = divmod(int(res["total_seconds"]), 60)
    L += [f"| **Total** | **{m} min {sec:02d} s** | |", "", "## Compteurs", "", "```json",
          json.dumps(res["counts"], ensure_ascii=False, indent=1), "```", "", "Exports : " + ", ".join(res["exports"])]
    return "\n".join(L) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--pdf", action="append", required=True, type=Path)
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--label", default=platform.node() or "machine")
    ap.add_argument("--mode", choices=("auto", "recommendations", "meaning"), default="auto")
    ap.add_argument("--fake", action="store_true", help="faux modèle déterministe (sans GPU)")
    a = ap.parse_args(argv)
    for p in a.pdf:
        if not p.is_file():
            ap.error(f"fichier introuvable : {p}")
    out = a.out or Path(tempfile.mkdtemp(prefix="parcours-"))
    out.mkdir(parents=True, exist_ok=True)
    _env(out, a.fake)
    res = parcours(a.pdf, out, a.label, a.mode, a.fake)
    (out / "parcours.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "parcours.md").write_text(_markdown(res), encoding="utf-8")
    print(f"\nRésultats : {out}")
    return 0 if all(s["ok"] for s in res["steps"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
