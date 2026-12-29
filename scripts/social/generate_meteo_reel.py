#!/usr/bin/env python3
"""« La météo de l'actu » en vidéo verticale de 30 secondes (Reel Instagram et Facebook) : une actualité par carte pleine.

Mêmes chiffres et mêmes titres que les images météo (generate_meteo_pub.contenu). Aucun modèle, aucun coût : une page HTML est
photographiée image par image par Chromium, puis assemblée par ffmpeg avec la musique de Scénario. Les changements d'image et
les battements tombent sur le rythme du morceau (128 battements par minute).

Usage : python3 scripts/social/generate_meteo_reel.py <dossier de sortie>    → reel.mp4, reel.json (texte et date), planche.jpg
"""
import base64
import copy
import datetime as dt
import html
import io
import json
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from itertools import zip_longest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts" / "social"), str(ROOT / "scripts" / "edition")]
import climat  # noqa: E402
import generate_meteo_pub as g  # noqa: E402
import point_focal  # noqa: E402
import reseaux  # noqa: E402
from _chromium import chromium_launch_kwargs  # noqa: E402

FPS = 30
TEMPS = 60 / 128                  # un battement de la musique, en secondes
MUSIQUE = ROOT / "assets" / "social" / "musique-reel.mp3"      # 62 battements : six cartes. Morceau choisi par le propriétaire (29 décembre 2026)
CARTE, FIN = 8, 6                 # durée d'une carte et de la fin, en battements (3,8 s : le temps de lire)


def e(texte) -> str:
    return html.escape(g.fr(str(texte).replace("'", "’")))


def insecable(texte) -> str:
    texte = re.sub(r"\b(Le|La) (?=[A-ZÉ])", "\\1\u00a0", texte)        # « Le Pen » ne se coupe pas
    return re.sub(r"(\w+(?:-\w+)+)", r'<span class="nb">\1</span>', e(texte))


def titre(t: dict, it: dict) -> str:
    """Titre court ; une accusation garde sa source (« selon … » du titre complet)."""
    m = re.search(r", selon .+$", it.get("titre_fr") or "")
    return t["titre"] + (m.group(0) if m and "selon" not in t["titre"] else "")


CARTES = 6


def choisir(c: dict, items: dict) -> list[tuple[dict, dict]]:
    """Les cartes : monde (une inquiète, une rassurante), France, puis une par domaine. À chaque fois la mieux notée avec photo.
    La France puise au besoin dans sa réserve : elle est toujours là (demande du propriétaire, 25 décembre 2026)."""
    def classees(x, sens=None):
        return sorted([t for t in x["titres"] + x.get("reserve", []) if t.get("image") and sens in (None, t["sens"])],
                      key=lambda t: -(items[t["id"]].get("note") or 0))
    zones = {x["nom"]: x for x in c["tuiles"]}
    voulues = [(zones["Monde"], "off"), (zones["Monde"], "on"), (zones["France"], None)]
    voulues += [(x, None) for x in c["tuiles"] if x["nom"] not in ("Monde", "France")][:3]
    cartes = [(x, classees(x, s)[0]) for x, s in voulues if classees(x, s)]
    prises = {t["id"] for _, t in cartes}
    france, monde = ([(zones[z], t) for t in classees(zones[z]) if t["id"] not in prises] for z in ("France", "Monde"))
    reste = [xt for paire in zip_longest(france, monde) for xt in paire if xt]       # un jour calme : d'autres nouvelles du monde et de France
    ordre = ["Monde", "France"] + [x["nom"] for x in c["tuiles"]]
    return sorted(cartes + reste[:max(CARTES - len(cartes), 0)], key=lambda xt: ordre.index(xt[0]["nom"]))


def illustrees(c: dict, items: dict, trouver=None) -> list:
    """Les cartes avec leur photo. Une nouvelle dont aucune photo ne convient est remplacée par une autre de la même zone, sinon par la mieux
    notée des autres (25 décembre 2026 : le Reel n'avait que quatre nouvelles, aucune de France)."""
    prises: set = set()
    trouver = trouver or (lambda cartes: photos(cartes, items, prises))
    voulues = choisir(c, items)
    vues = {t["id"] for _, t in voulues}
    fond = [(x, t) for x in c["tuiles"] for t in x["titres"] + x.get("reserve", [])] + [({"nom": t["domaine"]}, t) for t in c.get("autres", [])]
    fond = sorted((xt for xt in fond if xt[1].get("image") and xt[1]["id"] not in vues), key=lambda xt: -(items[xt[1]["id"]].get("note") or 0))
    gardees, essai = [], voulues
    while essai:
        bonnes = trouver(essai)
        gardees += bonnes
        essai = []
        for nom in [x["nom"] for x, _ in voulues if sum(y["nom"] == x["nom"] for y, _ in gardees) < sum(y["nom"] == x["nom"] for y, _ in voulues)] + [None] * CARTES:
            suivant = next((xt for xt in fond if nom in (None, xt[0]["nom"])), None)
            place = len(gardees) + len(essai)
            if nom is None and suivant and place >= CARTES - 1 and (items[suivant[1]["id"]].get("note") or 0) < g.NOTE_MIN:
                continue                         # cinq bonnes nouvelles valent mieux qu'une sixième sans importance
            if suivant and place < CARTES:
                essai.append(suivant)
                fond.remove(suivant)
    ordre = ["Monde", "France"] + [x["nom"] for x in c["tuiles"]]
    return sorted(gardees, key=lambda xt: ordre.index(xt[0]["nom"]) if xt[0]["nom"] in ordre else len(ordre))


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


def carte(x: dict, t: dict, it: dict) -> str:
    from PIL import Image
    rang = g.rang_du_temps(climat.note_montree(it, t["sens"]) * 10)          # le temps de CETTE nouvelle, avec le mot de la légende
    im = Image.open(io.BytesIO(base64.b64decode(t["photo"].split(",")[1]))).convert("RGB")
    px, _ = point_focal.visage(im) or point_focal.point_auto(im)
    domaine = x["nom"] not in ("Monde", "France")
    haut = 1230 if domaine else 1920                 # domaines : photo en haut, texte dessous sur fond sombre
    large = im.size[0] * haut / im.size[1]
    pos = max(0, min(100, (px / 100 * large - 680) / max(large - 1080, 1) * 100))     # le sujet un peu à droite : le logo est à gauche
    tt = titre(t, it)
    return (f'<section><div class="ph" style="background-image:url({t["photo"]});background-position:{pos:.0f}% 50%;height:{haut}px"></div>'
            f'<div class="v bas{" dom" if domaine else ""}"></div><div class="c" style="top:auto;bottom:430px">'
            f'<p class="zone a"><b>{e(x["nom"])}</b></p>'
            f'<p class="pill tps a" style="background:{g.COULEURS[rang]}">{g.picto(rang, 76)}<span>{climat.METEO[rang][2]}</span></p><h3 class="a2{" long" if len(tt) > 58 else ""}">{insecable(tt)}</h3>'
            f'</div></section>')


STYLE = """*{box-sizing:border-box;margin:0;padding:0}body{width:1080px;height:1920px;overflow:hidden;position:relative;background:#0f1624;color:#fff;font-family:Inter}
section,.ph,.v,canvas{position:absolute;inset:0}section{overflow:hidden}.ph{background:center/cover}
.v{background:linear-gradient(180deg,rgba(8,12,22,.6),rgba(8,12,22,.3) 30%,rgba(8,12,22,.45) 60%,rgba(15,22,36,.85))}
.bas{background:linear-gradient(180deg,rgba(8,12,22,.6),rgba(8,12,22,0) 26%,rgba(8,12,22,.12) 42%,rgba(8,12,22,.8) 66%,rgba(8,12,22,.94))}
.dom{background:linear-gradient(180deg,rgba(15,22,36,.45),rgba(15,22,36,0) 22%,rgba(15,22,36,.12) 32%,rgba(15,22,36,.88) 46%,#0f1624 63%)}
.c{position:absolute;left:72px;right:120px;top:430px}.m{position:absolute;left:46px;right:120px;top:230px;display:flex;align-items:center;font:700 54px Fraunces;text-shadow:0 2px 14px rgba(0,0,0,.7)}
.m img{width:104px;margin-right:-12px}.m b{color:#ffd36b}#j{margin-left:auto;font:600 34px Inter}
h1{font:900 164px/1.05 Fraunces;letter-spacing:-4px;text-shadow:0 4px 30px rgba(0,0,0,.6)}.or{color:#ffd36b}
.s{font:700 60px/1.28 Inter;margin-top:56px;text-shadow:0 2px 14px rgba(0,0,0,.8)}.nb{white-space:nowrap}
h2{font:900 100px/1.1 Fraunces;letter-spacing:-1px;white-space:nowrap;text-shadow:0 3px 20px rgba(0,0,0,.6)}
h3{font:800 88px/1.1 Inter;letter-spacing:-2px;margin-top:34px;text-wrap:balance;text-shadow:0 3px 20px rgba(0,0,0,.7)}h3.long{font-size:72px}
.deg{display:flex;align-items:center;gap:50px;font:800 330px/1.1 Inter;letter-spacing:-16px;white-space:nowrap;transform-origin:0 50%;text-shadow:0 5px 36px rgba(0,0,0,.6)}
.deg em{font:200px/1 Inter;letter-spacing:0}.zone{display:flex;align-items:center;gap:26px;margin-bottom:26px;font:800 62px Inter;text-shadow:0 2px 14px #000}
.zone span{font-size:84px;color:#ffd36b;letter-spacing:-3px}.zone em{font:70px Inter}small{font:700 .32em Inter;margin-left:6px;letter-spacing:0;opacity:.8}.kick{display:inline-block}.zone small{font-size:.5em}
.pill{display:inline-block;font:700 46px Inter;padding:16px 34px;border-radius:60px}.tps{display:inline-flex;align-items:center;gap:20px;padding:14px 36px 14px 26px}.cr{font:500 27px Inter;color:#dbe2ec;margin-top:26px;text-shadow:0 1px 6px #000}"""

SCRIPT = """const S=[...document.querySelectorAll('section')],k=document.querySelector('canvas').getContext('2d');
const z=x=>Math.max(0,Math.min(1,x)),o=x=>1-Math.pow(1-z(x),3),D=Array.from({length:110},(_,i)=>[(i*397.3)%1200,(i*811.7)%1920,900+(i*53)%600,24+(i*7)%30]);
function E(s,q,t,d){s.querySelectorAll(q).forEach(e=>{const p=o((t-d)/.4);e.style.opacity=p;e.style.transform=`translateY(${(1-p)*40}px)`})}
function R(t){const f=Math.pow(1-(t%B)/B,3),n=T.length-1;document.getElementById('j').style.opacity=t>=T[1]&&t<T[n-1]?0:1;
S.forEach((s,i)=>{const u=t-T[i];s.style.visibility=u<-1e-6||t>T[i+1]+.3?'hidden':'visible';if(u<-1e-6)return;s.style.transform=i?`translateX(${(1-o(u/.28))*1080}px)`:'';
s.querySelector('.ph').style.transform=`scale(${1.06+u*.02+.012*f})`;E(s,'.a',u,.05);E(s,'.a2',u,.2);
s.querySelectorAll('.kick').forEach(e=>{e.style.transform=`scale(${1+.12*f})`});s.querySelectorAll('.pop').forEach(e=>{e.style.transform=`scale(${1+.035*f})`})});
k.clearRect(0,0,1080,1920);k.strokeStyle='rgba(200,220,255,.2)';k.lineWidth=2.5;D.forEach(([x,y,v,l])=>{const Y=(y+v*t)%2000-40,X=x-Y*.12;k.beginPath();k.moveTo(X,Y);k.lineTo(X-l*.12,Y+l);k.stroke()})}"""


def reperes(n_cartes: int) -> list[float]:
    """Le début de chaque écran, en secondes, puis la fin de la vidéo."""
    t = [0.0]
    for battements in [CARTE] * (n_cartes + 1) + [FIN]:
        t.append(round(t[-1] + battements * TEMPS, 2))
    return t


def page(c: dict, cartes: list, items: dict, temps: list[float]) -> str:
    photo, _ = climat.photo_meteo(c["score"])
    ciel, logo = g._data(ROOT / photo, "image/jpeg"), g._data(ROOT / "assets" / "logo.svg", "image/svg+xml")
    monde = next(x for x in c["tuiles"] if x["nom"] == "Monde")
    fond = f'<div class="ph" style="background-image:url({ciel})"></div><div class="v"></div>'
    debut = (f'<section>{fond}<div class="c" style="top:470px"><h2>L’actu du monde</h2><div class="deg pop"><span>{monde["g"]}<small>/10</small></span><em>{g.picto(g.rang_du_temps(monde["s"]), 230)}</em></div>'
             '<h2 class="or">aujourd’hui</h2><p class="s">Sous 5, les nouvelles inquiètent.<br>Au-dessus, elles rassurent.</p></div></section>')
    fin = (f'<section>{fond}<div class="c" style="top:600px"><h1 class="a">Et demain\u00a0?</h1><p class="s a2">La météo de l’actu,<br>chaque soir sur Scénario.</p>'
           '<p class="pill a2" style="background:#ffd36b;color:#16202e;margin-top:60px;font-size:54px">lesscenarios.fr</p></div></section>')
    return ('<!doctype html><meta charset="utf-8"><link href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,700;9..144,900&family=Inter:wght@500;600;700;800&display=swap" rel="stylesheet">'
            f'<style>{STYLE}</style>{debut}{"".join(carte(x, t, items[t["id"]]) for x, t in cartes)}{fin}<canvas width="1080" height="1920"></canvas>'
            f'<div class="m"><img src="{logo}"><span>Scéna<b>rio</b></span><span id="j">{e(c["jour"])}</span></div><script>const T={json.dumps(temps)},B={TEMPS};{SCRIPT}</script>')


def texte(c: dict, cartes: list, items: dict) -> str:
    """Le texte sous la vidéo : la règle en une phrase, les actualités montrées et l'origine des photos."""
    zones = {x["nom"]: x for x in c["tuiles"]}
    lignes = "\n".join(f"• {titre(t, items[t['id']])}" for _, t in cartes)
    sources = ", ".join(dict.fromkeys(t["source"] for _, t in cartes))
    return g.fr(f"La météo de l'actu, {c['jour']} : {zones['Monde']['g']}/10 dans le monde, {zones['France']['g']}/10 en France\n\n"
                f"{c['raison']}\n\n{g.REGLE}\n\n{lignes}\n\nPhotos : {sources}").replace("'", "’")


def _images(lot: tuple) -> None:
    from playwright.sync_api import sync_playwright
    dossier, depart, total = lot
    with sync_playwright() as p:
        nav = p.chromium.launch(**chromium_launch_kwargs())
        vue = nav.new_page(viewport={"width": 1080, "height": 1920})
        vue.goto((dossier / "page.html").as_uri())
        vue.evaluate("document.fonts.ready.then(()=>true)")
        vue.wait_for_timeout(500)
        for i in range(depart, total, 4):
            vue.evaluate(f"R({i / FPS})")
            vue.screenshot(path=str(dossier / f"{i:04d}.jpg"), type="jpeg", quality=90)
        nav.close()


def main(sortie: Path) -> int:
    donnees = json.loads((ROOT / "data" / "actualite.json").read_text(encoding="utf-8"))
    c = g.contenu(donnees, json.loads((ROOT / "data" / "climat.json").read_text(encoding="utf-8")))
    if not c:
        print("Reel : pas assez de matière aujourd'hui.")
        return 1
    items = {it["id"]: it for liste in donnees["jours"].values() for it in liste}
    cartes = illustrees(c, items)
    if len(cartes) < 4:
        print("Reel : pas assez d'actualités avec une photo.")
        return 1
    temps, sortie = reperes(len(cartes)), sortie.resolve()
    sortie.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        dossier = Path(d)
        (dossier / "page.html").write_text(page(c, cartes, items, temps), encoding="utf-8")
        total = round(temps[-1] * FPS)
        with ProcessPoolExecutor(4) as fils:
            list(fils.map(_images, [(dossier, k, total) for k in range(4)]))
        debut = max(0, CARTE * (CARTES - len(cartes)) * TEMPS)      # moins de cartes : l'introduction est raccourcie, l'accord final reste sur le dernier écran
        son = f"loudnorm=I=-14:TP=-1.5,afade=t=in:d=0.05,afade=t=out:st={temps[-1] - .5:.2f}:d=0.5"
        ff = ["ffmpeg", "-y", "-loglevel", "error"]
        subprocess.run(ff + ["-framerate", str(FPS), "-i", str(dossier / "%04d.jpg"), "-ss", f"{debut:.3f}", "-i", str(MUSIQUE), "-t", str(temps[-1]),
                             "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p", "-af", son, "-ar", "48000", "-c:a", "aac",
                             "-b:a", "192k", "-movflags", "+faststart", str(sortie / "reel.mp4")], check=True)
        # Planche de contrôle : chaque écran juste avant qu'il change.
        vues = "+".join(f"eq(n\\,{round(t * FPS) - 3})" for t in temps[1:])
        subprocess.run(ff + ["-i", str(sortie / "reel.mp4"), "-vf", f"select='{vues}',scale=360:-1,tile=4x{-(-(len(temps) - 1) // 4)}", "-frames:v", "1",
                             str(sortie / "planche.jpg")], check=True)
    (sortie / "reel.json").write_text(json.dumps({"jour": dt.date.fromisoformat(donnees["genere_le"]).isoformat(), "texte": texte(c, cartes, items)},
                                                 ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Reel : {len(cartes)} actualités, {temps[-1]} secondes.")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
