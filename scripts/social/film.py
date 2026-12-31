#!/usr/bin/env python3
"""Un film pour les réseaux, façon générique de cinéma (propriétaire, 31 décembre 2026) : « Scénario présente », des images entre deux bandes noires
qui s'ouvrent sur le grand thème de la musique, un plan par mesure, deux mots par idée, puis la page présentée et le slogan. Aucun point à la fin des titres.

Usage : python3 scripts/social/film.py assets/social/films/<film>.json <dossier de sortie>    → film.mp4, planche.jpg
La fiche dit tout : musique (son thème et la durée d'une mesure, en secondes), mots, titre, plans (vidéos verticales libres de Pexels ; « mesure » :
le moment, compté depuis le thème). Le film se montre toujours au propriétaire avant d'être publié (« reel-meteo.yml », entrée « dossier »)."""
import json
import subprocess
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts" / "social"), str(ROOT / "scripts" / "edition")]
import charte  # noqa: E402
from _chromium import chromium_launch_kwargs  # noqa: E402

L, H, FPS, FONDU = 1080, 1920, 30, .3
STYLE = """*{margin:0;box-sizing:border-box}body{width:1080px;height:1920px;background:transparent;color:#fff;font-family:Archivo}
.c{position:absolute;left:0;right:0;top:1270px;text-align:center;font-weight:700;font-stretch:88%;font-size:110px;line-height:1.06;white-space:nowrap;letter-spacing:-.01em;text-shadow:0 2px 30px rgba(0,0,0,.65),0 0 4px rgba(0,0,0,.35);padding:0 70px}
.six{font-size:88px}.mid{top:0;height:1920px;display:flex;flex-direction:column;align-items:center;justify-content:center;text-shadow:0 2px 40px rgba(0,0,0,.6)}
.logo{font-family:Fraunces;font-weight:700;font-size:176px;letter-spacing:.01em;line-height:1}.logo em{font-style:normal;color:#e0a040}
i{display:block;width:150px;height:3px;background:#C27C1D;margin:44px 0 40px}
.pres{font-weight:400;font-stretch:112%;font-size:60px;letter-spacing:.4em;padding-left:.4em}
.bas{top:auto;bottom:330px;text-align:left;padding:0 80px}.tag{display:inline-block;background:#C27C1D;color:#fff;font-size:42px;font-weight:700;padding:12px 22px 13px;letter-spacing:0;text-shadow:none}
h1{font-size:196px;line-height:.92;font-weight:800;font-stretch:78%;letter-spacing:-.02em;margin:30px 0 34px}.bas p{font-size:54px;font-weight:500;line-height:1.28;letter-spacing:0;font-stretch:96%}
.s1{font-size:82px;font-weight:700;letter-spacing:-.01em}.s2{font-size:82px;font-weight:500;margin-top:26px;line-height:1.12}.adr{font-size:44px;font-weight:500;letter-spacing:.02em;margin-top:34px}"""
LOGO = '<strong class="logo">Scéna<em>rio</em></strong>'


def cartons(f: dict) -> dict[str, str]:
    """Le texte de chaque écran, posé ensuite sur les images."""
    bloc = lambda contenu, classe="": f'<div class="c {classe}">{contenu}</div>'
    return {"ouv": bloc(LOGO + '<i></i><span class="pres">présente</span>', "mid"), **{f"mot{n}": bloc(m) for n, m in enumerate(f["mots"])},
            "phrase": bloc(f["phrase"], "six"),
            "page": bloc(f'<b class="tag">{f["etiquette"]}</b><h1>{f["titre"]}</h1><p>{f["explication"]}</p>', "bas"),
            "fin": bloc(f'<p class="s1">Rien n’est écrit à l’avance</p><p class="s2">La suite, c’est à vous<br>de l’écrire</p><i></i>{LOGO}<span class="adr">lesscenarios.fr</span>', "mid")}


def photographier(textes: dict, dossier: Path) -> dict:
    from playwright.sync_api import sync_playwright
    images = {}
    with sync_playwright() as p:
        nav = p.chromium.launch(**chromium_launch_kwargs())
        vue = nav.new_page(viewport={"width": L, "height": H})
        for nom, contenu in textes.items():
            vue.set_content(f"<style>{charte.polices()}{STYLE}</style>{contenu}")
            vue.evaluate("document.fonts.ready.then(()=>true)")
            vue.screenshot(path=str(dossier / f"{nom}.png"), omit_background=True)
            k = np.asarray(Image.open(dossier / f"{nom}.png").convert("RGBA")).astype(np.uint16)
            lignes, colonnes = np.where(k[..., 3].any(1))[0], np.where(k[..., 3].any(0))[0]
            if colonnes[0] < 20 or colonnes[-1] > L - 20:
                raise SystemExit(f"Texte trop large pour l'écran : {nom}")
            y0, y1 = lignes[0], lignes[-1] + 1
            images[nom] = (y0, y1, k[y0:y1, :, :3], k[y0:y1, :, 3:])
        nav.close()
    return images


def telecharger(adresse: str, dossier: Path) -> Path:
    fichier = dossier / adresse.rsplit("/", 1)[-1]
    if not fichier.exists():
        r = urllib.request.Request(adresse, headers={"User-Agent": "NewsImageLookup/1.0 (low volume)"})
        fichier.write_bytes(urllib.request.urlopen(r, timeout=120).read())
    return fichier


def main(fiche: Path, sortie: Path) -> int:
    f = json.loads(fiche.read_text(encoding="utf-8"))
    travail = sortie / "travail"
    travail.mkdir(parents=True, exist_ok=True)
    mesure = lambda n: f["theme"] + n * f["mesure"]
    with ThreadPoolExecutor(6) as fils:
        videos = list(fils.map(lambda p: telecharger(p["video"], travail), f["plans"]))
    debuts = [p["seconde"] if "seconde" in p else mesure(p["mesure"]) for p in f["plans"]]
    m = 2 * len(f["mots"])                        # deux mesures par mot, quatre pour la phrase, quatre pour la page
    fin = mesure(m + 8) + 7
    textes = [("ouv", .5, 3.6, .7)] + [(f"mot{n}", mesure(2 * n) + (.1 if n else .35), mesure(2 * n + 2) - .15, .3) for n in range(len(f["mots"]))]
    textes += [("phrase", mesure(m) + .1, mesure(m + 4) - .2, .4), ("page", mesure(m + 4) + .35, mesure(m + 8) - .2, .5), ("fin", mesure(m + 8) + .3, fin - .5, .8)]
    images = photographier(cartons(f), travail)
    plans = [(v, p, int(t * FPS), int((debuts[i + 1] + FONDU if i + 1 < len(debuts) else fin) * FPS)) for i, (v, p, t) in enumerate(zip(videos, f["plans"], debuts))]
    voile = (np.clip(1 - np.abs(np.arange(H) - 1330) / 520, 0, 1) ** 1.2 * .42)[:, None, None].astype(np.float32)      # derrière les mots seulement
    doux = lambda x: max(0, min(1, x)) ** 2 * (3 - 2 * max(0, min(1, x)))

    def ouvrir(video, p, n):
        lent = "minterpolate=fps=30:mi_mode=blend," if p["vitesse"] < .5 else ""
        filtre = (f"setpts=(PTS-STARTPTS)/{p['vitesse']},{lent}fps={FPS},scale={L}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={L}:{H},"
                  "eq=contrast=1.05:saturation=1.06,vignette=PI/5.5")
        return subprocess.Popen(["ffmpeg", "-v", "0", "-ss", str(p["debut"]), "-i", str(video), "-an", "-vf", filtre, "-frames:v", str(n + 3), "-pix_fmt", "rgb24",
                                 "-f", "rawvideo", "-"], stdout=subprocess.PIPE, bufsize=L * H * 3)

    film = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{L}x{H}", "-r", str(FPS), "-i", "-",
                             "-i", str(fiche.parent / f["musique"]), "-t", str(fin), "-af",
                             "afade=t=in:d=0.8,acompressor=threshold=-26dB:ratio=2:attack=80:release=900:makeup=4,loudnorm=I=-15:TP=-1.5:LRA=14,"
                             f"afade=t=out:st={fin - 3.2}:d=3.2", "-ar", "48000", "-c:a", "aac", "-b:a", "192k", "-c:v", "libx264", "-preset", "medium", "-crf", "19",
                             "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(sortie / "film.mp4")], stdin=subprocess.PIPE)
    lecteurs, derniere = {}, {}
    for n in range(int(fin * FPS)):
        t, im = n / FPS, np.zeros((H, L, 3), np.uint8)
        for i, (video, p, a, z) in enumerate(plans):
            if not a <= n < z:
                if n >= z and i in lecteurs:
                    lecteurs.pop(i).kill()
                continue
            if i not in lecteurs:
                lecteurs[i] = ouvrir(video, p, z - a)
            brut = lecteurs[i].stdout.read(L * H * 3)
            if len(brut) == L * H * 3:
                derniere[i] = np.frombuffer(brut, np.uint8).reshape(H, L, 3)
            elif i not in derniere:
                raise SystemExit(f"Plan illisible : {video.name}")
            elif n % 15 == 0:
                print(f"Plan trop court : {video.name}, à {t:.1f} s")
            part = doux((n - a) / ((FONDU if i else 1.1) * FPS))
            im = derniere[i].copy() if part >= 1 else (im * (1 - part) + derniere[i] * part).astype(np.uint8)
        bande = int(560 * (1 - doux((t - f["theme"] + .25) / 1.5)))      # les bandes noires s'ouvrent sur le thème
        if bande:
            im[:bande] = 0
            im[H - bande:] = 0
        for nom, a, z, fondu in textes:
            if a <= t < z:
                part = int(256 * doux(min((t - a) / fondu, (z - t) / fondu)))
                y0, y1, couleur, alpha = images[nom]
                if nom != "ouv":
                    im = (im * (1 - {"page": .30, "fin": .42}.get(nom, voile) * part / 256)).astype(np.uint8)
                alpha = alpha * part // 256
                im[y0:y1] = ((im[y0:y1].astype(np.uint16) * (255 - alpha) + couleur * alpha) // 255).astype(np.uint8)
        if fin - t < .6:
            im = (im * doux((fin - t) / .6)).astype(np.uint8)
        film.stdin.write(im.tobytes())
    film.stdin.close()
    if film.wait():
        return 1
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(sortie / "film.mp4"), "-vf", f"fps={27 / fin},scale=210:-1,tile=9x3", "-frames:v", "1", str(sortie / "planche.jpg")], check=True)
    print(f"Film : {fin:.1f} secondes.")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()))
