#!/usr/bin/env python3
"""Le Reel du soir, « L'essentiel du jour » : quatre nouvelles en vidéo verticale de quarante secondes, dans le style du film du dimanche.

Mêmes chiffres et mêmes titres que les images météo (generate_meteo_pub.contenu). Aucun modèle n'écrit ici. Le montage, l'encodage et les musiques
(domaine public, assets/social/films/decor.json) sont ceux de film.py.

Usage : python3 scripts/social/generate_meteo_reel.py <dossier de sortie>    → reel.mp4, reel.json (texte et date), planche.jpg
"""
import base64
import copy
import datetime as dt
import io
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from itertools import zip_longest
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts" / "social"), str(ROOT / "scripts" / "edition")]
import charte  # noqa: E402
import climat  # noqa: E402
import climat_page  # noqa: E402
import film  # noqa: E402
import generate_meteo_pub as g  # noqa: E402
import reseaux  # noqa: E402
from typo_fr import fr  # noqa: E402

OUVRE, FIN = 5.2, 5.6             # en secondes : la durée de l'ouverture filmée, puis celle du dernier écran
CARTES = 4                         # propriétaire, 31 décembre 2026 : quatre nouvelles qu'on a le temps de lire, plutôt que cinq


def nouvelles(items: dict, jour: str, chemin: Path | None = None) -> list[tuple[dict, dict]]:
    """Les nouvelles de la météo de ce soir (data/meteo-pub.json), et elles seules : Instagram, Facebook et Threads racontent la même soirée (propriétaire,
    30 décembre 2026). France et monde en alternance, la plus importante de chaque côté d'abord ; la plus forte des deux ouvre la vidéo.
    Retrouvées par leur identifiant : un titre peut être réécrit entre les deux."""
    fiche = json.loads((chemin or reseaux.METEO_JSON).read_text(encoding="utf-8"))
    if fiche["date"] != jour:
        return []
    note = lambda it: -(it.get("note") or 0)
    liste = sorted((items[i] for i in fiche.get("ids", []) if i in items), key=note)
    zones = sorted(([it for it in liste if (it.get("zone") == "france") == france] for france in (True, False)), key=lambda z: note(z[0]) if z else 0)
    return [({"nom": it.get("zone")}, {"id": it["id"], "titre": climat.titre_lisible(it), "sens": it["climat"]["sens"], "source": it.get("image_source") or ""})
            for paire in zip_longest(*zones) for it in paire if it]


def photos(cartes: list, items: dict, prises: set) -> list:
    """Ajoute à chaque carte sa meilleure photo ; une carte sans photo utilisable est retirée. `prises` : une photo ne sert qu'une fois par vidéo."""
    with tempfile.TemporaryDirectory() as d, ThreadPoolExecutor(6) as fils:
        def une(n):
            t = cartes[n][1]
            it = copy.deepcopy(items[t["id"]])
            f = reseaux.meilleure_photo(it, Path(d) / f"{n}.photo", prises=prises)
            if f:
                t["photo"], t["source"] = g._data(f, "image/jpeg"), it.get("image_source") or t["source"]
        list(fils.map(une, range(len(cartes))))
    return [(x, t) for x, t in cartes if t.get("photo")]


STYLE = """.n{position:absolute;left:72px;right:72px;bottom:696px;text-shadow:0 2px 26px rgba(0,0,0,.45);display:flex;flex-direction:column;gap:20px}.n .tag{display:flex;align-items:center;gap:30px;font-size:44px;font-weight:700;color:#f0b557}
.tps{display:flex;align-items:center;gap:12px;font-weight:600;color:#fff}.tps svg{width:58px;height:58px;color:#fff}.n h3{font-size:104px;font-weight:800;font-stretch:78%;letter-spacing:-.01em;line-height:1;text-wrap:balance}.r{position:absolute;left:72px;right:72px;top:1306px;font-size:57px;font-weight:500;line-height:1.24;color:#ececec;text-wrap:pretty}
.m{position:absolute;inset:0;padding:0 72px 200px;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center}.m .l{font-size:46px;font-weight:700;color:#e0a040}.m h3{font-size:104px;font-weight:800;font-stretch:78%;line-height:1;margin-top:16px}
.deg{display:flex;align-items:center;gap:44px;font-size:280px;font-weight:800;line-height:1;letter-spacing:-.04em;margin:44px 0 34px}.deg small{font-size:84px;letter-spacing:0;margin-left:14px;color:#a8a8a8}.deg svg{width:230px;height:230px;color:#fff}
.m .s{font-size:54px;font-weight:500;line-height:1.3}.m .logo{font-size:120px;margin-top:80px}.nb{white-space:nowrap}"""


def ecrans(c: dict, cartes: list, items: dict) -> dict:
    """Les textes, sur fond transparent : l'ouverture, chaque nouvelle (domaine et temps qu'il fait, titre, une phrase), puis la météo de l'actu."""
    monde = next(x for x in c["tuiles"] if x["nom"] == "Monde")
    _, dessin, mot, _ = climat.METEO[g.rang_du_temps(monde["s"])]
    textes = {"ouv": f'<div class="mid haut">{film.LOGO}<i></i><span class="pres">présente</span></div>',
              "titre": f'<div class="titre"><small>{charte.e(c["jour"]).capitalize()}</small>L’essentiel<br>du jour</div>',
              "fin": f'<div class="m"><p class="l">La météo de l’actu</p><h3>Le monde aujourd’hui{chr(160)}: {mot.lower()}</h3><div class="deg"><span>{monde["g"]}<small>/10</small></span>{climat_page.dessin_temps(dessin)}</div>'
                     f'<p class="s">Sous 5, les nouvelles inquiètent<br>Au-dessus, elles rassurent</p>{film.LOGO}<span class="adr">lesscenarios.fr</span></div>'}
    for n, (_, t) in enumerate(cartes):
        it = items[t["id"]]
        rang = g.rang_du_temps(climat.note_montree(it, t["sens"]) * 10)          # le temps de CETTE nouvelle, avec le mot de la légende
        resume = charte.titre(charte.resume(it.get("en_clair") or ""))
        textes[f"n{n}"] = f'<div class="n"><p class="tag"><b>{charte.e(reseaux.a.nom_domaine(it))}</b>{charte.temps(rang)}</p><h3>{charte.titre(t["titre"])}</h3></div>' + (f'<p class="r">{resume}</p>' if resume else "")
    return textes


def reperes(musique: dict, n_cartes: int = CARTES) -> tuple[float, list[float]]:
    """D'où part la musique, et le début de chaque nouvelle puis de la fin, puis la fin de la vidéo : chaque changement tombe sur une note, comme dans le film."""
    depuis, notes = musique["coupes"][0] - OUVRE, musique["coupes"][:2 * n_cartes + 1:2]
    return depuis, [round(t - depuis, 2) for t in notes] + [round(notes[-1] - depuis + FIN, 2)]


def monter(c: dict, cartes: list, items: dict, musique: dict, plan: dict, sortie: Path) -> list[float]:
    """Comme le film du dimanche (propriétaire, 1er janvier 2027 : « notre style actuel est un peu trop agressif ») : un beau plan filmé dans une
    fente de cinéma, les bandes noires s'ouvrent sur l'élan de la musique, puis chaque photo avance lentement, son titre écrit dedans. Ni battement, ni saut, ni défilement."""
    n = len(cartes)
    depuis, t_ = reperes(musique, n)
    images = film.photographier(ecrans(c, cartes, items), sortie, STYLE)
    vues = [np.asarray(Image.open(io.BytesIO(base64.b64decode(t["photo"].split(",")[1]))).convert("RGB")) for _, t in cartes]
    foyers = [charte.foyer(t["photo"]) for _, t in cartes]
    elan = musique["ouverture"] - depuis          # le moment où les bandes noires s'ouvrent
    moments = [("ouv", .1, elan - .75, .35), ("titre", elan - .6, OUVRE - .05, .45), ("fin", t_[n] + .3, t_[-1], .6)] + [(f"n{i}", t_[i] + .25, t_[i + 1] - .02, .35) for i in range(n)]
    vue = np.zeros((film.H, film.L, 3), np.uint8)
    decor = film.ouvrir(film.telecharger(plan["video"], sortie), plan, int(OUVRE * film.FPS) + 3)
    video = film.encoder(musique, t_[-1], sortie / "reel.mp4", depuis, niveau=-19)          # une musique discrète, qui accompagne la lecture
    for k in range(int(t_[-1] * film.FPS)):
        t = k / film.FPS
        im = np.zeros((film.H, film.L, 3), np.uint8)
        i = sum(t >= x for x in t_[:-1]) - 1
        if i < 0:
            brut = decor.stdout.read(im.size)
            vue = np.frombuffer(brut, np.uint8).reshape(im.shape) if len(brut) == im.size else vue
            haut, bas = film.fente(t, elan)
            im = film.fenetre(vue, plan["y"], haut, bas, 1 + .05 * t / OUVRE)
            film.ombrer(im, int(images["titre"][0]), .45)
        elif i < n:
            u = t - t_[i]
            im[:film.PHOTO] = film.cadrer(vues[i], foyers[i], u / (t_[i + 1] - t_[i]), 1 if i % 2 else -1)
            o = film.doux(u / .6) if i else 1          # chaque photo s'ouvre comme un regard
            im = film.fenetre(im, film.PHOTO * .38 / film.H * 100, int(film.PHOTO * .25 * (1 - o)), int(film.PHOTO * (.62 + .38 * o)))
            film.ombrer(im, int(images[f"n{i}"][0]))
        video.stdin.write(film.ecrire_sur(im, moments, images, t).tobytes())
    decor.kill()
    video.stdin.close()
    if video.wait():
        raise SystemExit("Le montage du Reel a échoué.")
    return t_


def texte(c: dict, cartes: list, items: dict, musique: str) -> str:
    """Le texte sous la vidéo : la règle en une phrase, les actualités montrées et l'origine des photos."""
    zones = {x["nom"]: x for x in c["tuiles"]}
    lignes = "\n".join(f"• {t['titre']}" for _, t in cartes)
    sources = ", ".join(dict.fromkeys(t["source"] for _, t in cartes))
    return fr(f"La météo de l'actu, {c['jour']} : {zones['Monde']['g']}/10 dans le monde, {zones['France']['g']}/10 en France\n\n"
                f"{c['raison']}\n\n{g.REGLE}\n\n{lignes}\n\nMusique : {musique}\nPhotos : {sources}").replace("'", "’")


def plan_du_soir(jour: dt.date, dossier: Path) -> dict:
    """Le plan filmé qui ouvre la vidéo, un par soir à tour de rôle ; s'il ne se télécharge pas, le suivant."""
    plans = film.DECOR["soir"]
    for k in range(len(plans)):
        plan = plans[(jour.toordinal() + k) % len(plans)]
        try:
            film.telecharger(plan["video"], dossier)
            return plan
        except OSError as err:
            print(f"Reel : plan filmé indisponible ({err}).")
    raise SystemExit("Reel : aucun plan filmé disponible.")


def main(sortie: Path) -> int:
    donnees = json.loads((ROOT / "data" / "actualite.json").read_text(encoding="utf-8"))
    c = g.contenu(donnees, json.loads((ROOT / "data" / "climat.json").read_text(encoding="utf-8")))
    if not c:
        print("Reel : pas assez de matière aujourd'hui.")
        return 1
    items = {it["id"]: it for liste in donnees["jours"].values() for it in liste}
    cartes = photos(nouvelles(items, dt.date.fromisoformat(donnees["genere_le"]).isoformat()), items, set())[:CARTES]
    if len(cartes) < CARTES:
        print("Reel : pas assez d'actualités avec une photo.")
        return 1
    sortie = sortie.resolve()
    sortie.mkdir(parents=True, exist_ok=True)
    jour = dt.date.fromisoformat(donnees["genere_le"])
    musique = film.DECOR["musiques"][jour.toordinal() % len(film.DECOR["musiques"])]          # une musique par soir, à tour de rôle
    with tempfile.TemporaryDirectory() as d:
        travail = Path(d)
        plan = plan_du_soir(jour, travail)
        temps = monter(c, cartes, items, musique, plan, travail)
        (sortie / "reel.mp4").write_bytes((travail / "reel.mp4").read_bytes())
    if souci := film.mesurer(sortie / "reel.mp4"):
        print(f"Reel : {souci}.")
        return 1
    # Planche de contrôle : chaque écran juste avant qu'il change.
    vues = "+".join(f"eq(n\\,{round(t * film.FPS) - 15})" for t in temps)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(sortie / "reel.mp4"), "-vf", f"select='{vues}',scale=360:-1,tile=3x2", "-frames:v", "1", str(sortie / "planche.jpg")], check=True)
    (sortie / "reel.json").write_text(json.dumps({"jour": jour.isoformat(), "texte": texte(c, cartes, items, musique["credit"])}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Reel : {len(cartes)} actualités, {temps[-1]} secondes, {musique['credit']}.")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
