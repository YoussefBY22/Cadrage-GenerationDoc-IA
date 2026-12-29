"""Fabrique le carnet Kaggle « parcours chronométré » : python -m eval.kaggle.make_notebook

Le carnet fait tourner l'application entière sur le GPU de Kaggle, sans interface ni ouverture réseau
(mode A du plan) : rapport public → constats → recommandations → feuille de route → TdR → CdC, avec plusieurs
réglages, puis un tableau comparatif. Il appelle `python -m eval.parcours_reel`, la même commande que sur le PC.
"""

from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).with_name("cadrage_parcours_kaggle.ipynb")
OLLAMA = "0.40.17"  # même version que sur le PC

INTRO = """
# Cadrage : générer feuille de route, TdR et CdC sur le GPU de Kaggle, et chronométrer

Ce carnet lance **toute l'application** (sans interface) sur un rapport public et mesure chaque étape. Il compare
plusieurs réglages au PC (GTX 1650, 4 Go). Il n'ouvre **aucun accès réseau entrant** : rien n'est exposé sur Internet.

**Données : uniquement des documents publics** (rapports de la Cour des comptes européenne, CC BY 4.0). Jamais de
document client.

## Avant de commencer (une seule fois)
1. Crée un **jeu de données Kaggle privé** nommé `cadrage-parcours` (Datasets → New Dataset → Private) avec :
   - `cadrage-4b-lora/model.gguf` et `cadrage-4b-base/model.gguf` (depuis `training/output-training/` sur ton PC, 2,5 Go chacun) ;
   - un ou plusieurs **rapports publics en PDF** (par exemple `rapport-special-24-2026-version-abregee.pdf`).
2. Dans ce carnet : **Add Input** → ton jeu de données `cadrage-parcours`.
3. Panneau de droite, **Session options** : Accelerator **GPU T4 x2**, Internet **On**.

## Durée et quota
Environ **1 h à 2 h de GPU** pour les configurations K1 à K3 (estimation : rien n'a encore tourné sur Kaggle).
Le quota (environ 30 h par semaine) s'use **même quand le GPU ne calcule pas** : arrête la session à la fin
(bouton d'arrêt en haut à droite).

## Les configurations
| Nom | Modèle | Réglages | Ce qu'on apprend |
|---|---|---|---|
| K1 | cadrage-4b-lora (comme le PC) | fenêtre 4 096, réglages par défaut | gain de vitesse dû au seul GPU |
| K2 | idem | + Flash Attention + cache KV q8_0 | gain des réglages mémoire |
| K3 | idem | + fenêtre 16 384 jetons | effet d'une fenêtre plus longue (qualité, temps) |
| K4 (option) | qwen3:14b, sans entraînement | Flash Attention + q8_0, fenêtre 8 192 | ce qu'apporte un modèle plus gros |
| K5 | cadrage-8b-lora (notre 8b entraîné) | réglages de K2 | ce qu'apporte notre entraînement en 8b |

Pour K5, ajoute aussi en entrée la sortie du carnet `cadrage-entrainement-8b` (Add Input → Notebook output).
Choisis les configurations à l'étape 4 (`A_LANCER`).

Lance les cellules **une par une, dans l'ordre**. À la fin, télécharge `resultats-parcours.zip` (onglet Output).
"""

CELLS = [
    ("md", INTRO),
    ("code", '''
#@title Étape 1 : vérifier le GPU, Internet et les fichiers d'entrée (1 min)
import json, os, shutil, subprocess, sys, time, urllib.request
from pathlib import Path

def sh(commande):
    r = subprocess.run(["bash", "-c", "set -o pipefail; " + commande], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"Échec : {commande}\\n{(r.stderr or r.stdout)[-1500:]}")
    return r.stdout

if subprocess.run("nvidia-smi", shell=True, capture_output=True).returncode:
    raise RuntimeError("Pas de GPU : Session options → Accelerator → GPU T4 x2, puis relance.")
print("GPU :", sh("nvidia-smi --query-gpu=name,memory.total --format=csv,noheader").strip().replace("\\n", " | "))
try:
    urllib.request.urlopen("https://github.com", timeout=15)
except OSError:
    raise RuntimeError("Pas d'Internet : Session options → Internet → On (compte vérifié par téléphone).")

# Tous les modèles trouvés dans les entrées : jeu cadrage-parcours (4b) et, si ajoutée, la sortie du carnet
# d'entraînement 8b (Add Input → Notebook output → cadrage-entrainement-8b).
MODELES = {p.parent.name: p for p in sorted(Path("/kaggle/input").glob("**/cadrage-*-*/model.gguf"))}
if not MODELES:
    raise RuntimeError("Aucun modèle : Add Input → cadrage-parcours (avec cadrage-4b-lora/model.gguf).")
PDFS = sorted(Path("/kaggle/input").glob("**/*.pdf"))
if not PDFS:
    raise RuntimeError("Aucun PDF dans les entrées : ajoute au moins un rapport public au jeu de données.")
print("Modèles :", {n: str(p) for n, p in MODELES.items()})
print("Rapports :", [p.name for p in PDFS])
TMP = Path("/kaggle/temp"); TMP.mkdir(exist_ok=True)
RES = Path("/kaggle/working/resultats-parcours"); RES.mkdir(parents=True, exist_ok=True)
os.environ["OLLAMA_MODELS"] = str(TMP / "ollama")
'''),
    ("code", '''
#@title Étape 2 : récupérer le code et l'installer en Python 3.12 (3 à 5 min)
REPO = TMP / "cadrage"
if not REPO.exists():
    sh(f"git clone -q --depth 1 https://github.com/YoussefBY22/Cadrage-GenerationDoc-IA.git {REPO}")
COMMIT = sh(f"git -C {REPO} rev-parse HEAD").strip()
print("Code : commit", COMMIT[:12])
sh(f"{sys.executable} -m pip install -q uv")
VENV = TMP / "venv"
if not VENV.exists():
    sh(f"cd {REPO}/backend && uv venv -q -p 3.12 {VENV} && uv pip install -q -p {VENV} -r requirements.lock reportlab")
PY = str(VENV / "bin" / "python")
print(sh(f"{PY} --version").strip(), "prêt")
'''),
    ("code", f'''
#@title Étape 3 : installer Ollama et importer les modèles (5 à 10 min)
OLLAMA = "{OLLAMA}"
if not shutil.which("ollama"):
    sh("apt-get update -qq && apt-get install -y -qq zstd")  # liste des paquets de Kaggle parfois périmée
    sh(f"curl -fsSL https://ollama.com/install.sh | OLLAMA_VERSION={{OLLAMA}} sh")
SERVEUR = None

def ollama_pret():
    try:
        urllib.request.urlopen("http://127.0.0.1:11434/api/version", timeout=2)
        return True
    except OSError:
        return False

def demarrer(**reglages):
    """(Re)démarre Ollama avec les réglages donnés (ils ne se changent qu'au démarrage du serveur)."""
    global SERVEUR
    if SERVEUR:
        SERVEUR.terminate(); SERVEUR.wait(30)
    sh("pkill -f '[o]llama serve' || true"); time.sleep(2)
    env = {{k: v for k, v in os.environ.items() if not k.startswith("OLLAMA_") or k == "OLLAMA_MODELS"}}
    env.update({{k: str(v) for k, v in reglages.items()}})
    SERVEUR = subprocess.Popen(["ollama", "serve"], env=env, stdout=open(TMP / "ollama.log", "a"),
                               stderr=subprocess.STDOUT, start_new_session=True)
    for _ in range(60):
        if ollama_pret():
            return
        time.sleep(1)
    raise RuntimeError("Ollama ne démarre pas : voir /kaggle/temp/ollama.log")

demarrer()
for nom, gguf in MODELES.items():
    taille = nom.split("-")[1]  # cadrage-8b-lora → 8b : gabarit propre à chaque taille
    modelfile = (REPO / f"training/ollama/qwen3-{{taille}}.Modelfile").read_text(encoding="utf-8")
    mf = TMP / f"{{nom}}.Modelfile"
    mf.write_text(f"FROM {{gguf}}\\n" + "\\n".join(l for l in modelfile.splitlines() if not l.startswith("FROM")),
                  encoding="utf-8")
    sh(f"ollama create {{nom}} -f {{mf}}")
sh("ollama pull bge-m3")
print(sh("ollama list"))
'''),
    ("code", '''
#@title Étape 4 : fonction de mesure (instantané)
A_LANCER = ["K2", "K5"]  # à lancer : K2 = 4b entraîné, K5 = 8b entraîné (K1, K3, K4 : voir le tableau)
BASE_ENV = {"LLM_PROVIDER": "ollama", "OLLAMA_EMBEDDING_MODEL": "bge-m3", "OLLAMA_THINK": "false",
            "LLM_TIMEOUT_SECONDS": "900", "OLLAMA_BASE_URL": "http://127.0.0.1:11434", "PYTHONIOENCODING": "utf-8"}

def proposition(modele):
    """Le modèle de base de même taille rédige les propositions (comme dans l'application), sinon le même."""
    base = modele.replace("-lora", "-base")
    return base if base in MODELES else modele

def mesurer(nom, modele="cadrage-4b-lora", serveur=None, client=None):
    """Une configuration : Ollama redémarré avec `serveur`, puis le parcours complet sur chaque PDF."""
    if nom.split("-")[0] not in A_LANCER:
        print("non demandé, ignoré :", nom); return
    demarrer(**(serveur or {}))
    env = {**os.environ, **BASE_ENV, "OLLAMA_GENERATION_MODEL": modele,
           "OLLAMA_PROPOSAL_MODEL": proposition(modele),
           **{k: str(v) for k, v in (serveur or {}).items()}, **{k: str(v) for k, v in (client or {}).items()}}
    for pdf in PDFS:
        out = RES / nom / pdf.stem
        print(f"\\n=== {nom} · {pdf.name} ===", flush=True)
        r = subprocess.run([PY, "-m", "eval.parcours_reel", "--pdf", str(pdf), "--out", str(out),
                            "--label", f"Kaggle {nom}"], cwd=REPO / "backend", env=env, text=True,
                           capture_output=True)
        print("\\n".join(l for l in r.stdout.splitlines() if not l.startswith('{"ts"'))[-2500:])
        if r.returncode:
            print("ERREURS :", r.stderr[-1500:])
        (out / "commit.txt").write_text(COMMIT)
print("prêt")
'''),
    ("code", '''
#@title K1 : même modèle et mêmes réglages que le PC (20 à 40 min)
mesurer("K1-comme-le-pc", serveur={"CUDA_VISIBLE_DEVICES": "0"})
'''),
    ("code", '''
#@title K2 : + Flash Attention + cache KV q8_0 (20 à 40 min)
mesurer("K2-flash-attention-kv-q8",
        serveur={"CUDA_VISIBLE_DEVICES": "0", "OLLAMA_FLASH_ATTENTION": "1", "OLLAMA_KV_CACHE_TYPE": "q8_0"})
'''),
    ("code", '''
#@title K3 : + fenêtre de 16 384 jetons (20 à 40 min)
mesurer("K3-fenetre-16k",
        serveur={"CUDA_VISIBLE_DEVICES": "0", "OLLAMA_FLASH_ATTENTION": "1", "OLLAMA_KV_CACHE_TYPE": "q8_0"},
        client={"OLLAMA_NUM_CTX": "16384"})
'''),
    ("code", '''
#@title K4 (option) : modèle plus gros, qwen3:14b sans entraînement (30 à 60 min, 9 Go à télécharger)
if "K4" in A_LANCER:
    demarrer()
    sh("ollama pull qwen3:14b")
mesurer("K4-qwen3-14b", modele="qwen3:14b",
        serveur={"OLLAMA_FLASH_ATTENTION": "1", "OLLAMA_KV_CACHE_TYPE": "q8_0"},   # les deux T4
        client={"OLLAMA_NUM_CTX": "8192"})
'''),
    ("code", '''
#@title K5 : notre modèle 8b entraîné (cadrage-8b-lora), réglages de K2 (20 à 40 min)
mesurer("K5-cadrage-8b-lora", modele="cadrage-8b-lora",
        serveur={"CUDA_VISIBLE_DEVICES": "0", "OLLAMA_FLASH_ATTENTION": "1", "OLLAMA_KV_CACHE_TYPE": "q8_0"})
'''),
    ("code", '''
#@title Résumé : tableau comparatif et archive à télécharger (1 min)
import zipfile
lignes = ["| Configuration | Rapport | " + " | ".join(f"Étape {i}" for i in range(1, 8)) + " | Total | Constats | Initiatives | TdR ok/refus | CdC ok/refus |",
          "|" + "---|" * 13]
for f in sorted(RES.glob("*/*/parcours.json")):
    r = json.loads(f.read_text(encoding="utf-8"))
    t = [f"{s['seconds'] / 60:.1f} min" + ("" if s["ok"] else " ✗") for s in r["steps"]]
    c = r["counts"]
    ok = lambda k: f"{c.get(k, {}).get('ok', '–')}/{c.get(k, {}).get('refus', '–')}"
    lignes.append(f"| {f.parent.parent.name} | {f.parent.name} | " + " | ".join(t + [""] * (7 - len(t)))
                  + f" | **{r['total_seconds'] / 60:.1f} min** | {c.get('constats', '–')} | {c.get('initiatives', '–')}"
                  + f" | {ok('tor')} | {ok('cdc')} |")
tableau = "\\n".join(lignes)
(RES / "comparaison.md").write_text(tableau + "\\n", encoding="utf-8")
print(tableau)
with zipfile.ZipFile("/kaggle/working/resultats-parcours.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for p in RES.rglob("*"):
        if p.is_file() and p.suffix != ".db" and "uploads" not in p.parts:
            z.write(p, p.relative_to(RES.parent))
print("\\nÀ télécharger : onglet Output → resultats-parcours.zip. Pense à ARRÊTER la session (le quota s'use sinon).")
'''),
]


def build() -> dict:
    cells = []
    for kind, text in CELLS:
        src = text.strip("\n").splitlines(True)
        if kind == "md":
            cells.append({"cell_type": "markdown", "metadata": {}, "source": src})
        else:
            cells.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": src})
    return {"cells": cells, "nbformat": 4, "nbformat_minor": 5,
            "metadata": {"kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"},
                         "language_info": {"name": "python"},
                         "kaggle": {"accelerator": "nvidiaTeslaT4", "isInternetEnabled": True,
                                    "language": "python", "sourceType": "notebook"}}}


def main() -> None:
    with OUT.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(build(), f, ensure_ascii=False, indent=1)
        f.write("\n")
    print("écrit :", OUT)


if __name__ == "__main__":
    main()
