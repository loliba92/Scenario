#!/usr/bin/env python3
"""« La météo de l'actu » en vidéo verticale de 30 secondes (Reel Instagram et Facebook) : une actualité par carte pleine.

Mêmes chiffres et mêmes titres que les images météo (generate_meteo_pub.contenu). Aucun modèle, aucun coût : une page HTML est
photographiée image par image par Chromium, puis assemblée par ffmpeg avec la musique de Scénario. Les changements d'image et
les battements tombent sur le rythme du morceau (128 battements par minute).

Usage : python3 scripts/social/generate_meteo_reel.py <dossier de sortie>    → reel.mp4, reel.json (texte et date), planche.jpg
"""
import copy
import datetime as dt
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
import charte  # noqa: E402
import climat  # noqa: E402
import climat_page  # noqa: E402
import generate_meteo_pub as g  # noqa: E402
import reseaux  # noqa: E402
from _chromium import chromium_launch_kwargs  # noqa: E402
from typo_fr import fr  # noqa: E402

FPS = 30
TEMPS = 60 / 128                  # un battement de la musique, en secondes
MUSIQUE = ROOT / "assets" / "social" / "musique-reel.mp3"      # morceau choisi par le propriétaire (29 décembre 2026)
PHRASE, FIN, MORCEAU = 12, 6, 62    # en battements : trois mesures par nouvelle (5,6 s, pour lire sans effort : propriétaire, 30 décembre 2026), puis l'accord final
OUVRE, BOUM, REPRISE = 4, 8, 48    # le téléphone s'agrandit ; le « boum » le mieux isolé du morceau ; la mesure d'où l'on reprend le rythme quand la vidéo est plus longue


def titre(t: dict, it: dict) -> str:
    """Titre court ; une accusation garde sa source (« selon … » du titre complet)."""
    m = re.search(r", selon .+$", it.get("titre_fr") or "")
    return t["titre"] + (m.group(0) if m and "selon" not in t["titre"] else "")


CARTES = 5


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
    gardees.sort(key=lambda xt: ordre.index(xt[0]["nom"]) if xt[0]["nom"] in ordre else len(ordre))
    forte = max(gardees, key=lambda xt: (items[xt[1]["id"]].get("note") or 0, float(items[xt[1]["id"]].get("score") or 0)), default=None)
    return sorted(gardees, key=lambda xt: xt is not forte)          # la nouvelle la plus forte ouvre la vidéo : 82 % des gens partaient sur l'écran d'orage (30 décembre 2026)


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


def carte(x: dict, t: dict, it: dict, jour: str = "") -> str:
    """Une nouvelle, présentée comme sur le site : la photo, l'étiquette ocre, le temps qu'il fait, le titre, puis la date et « Scénario » en bas."""
    rang = g.rang_du_temps(climat.note_montree(it, t["sens"]) * 10)          # le temps de CETTE nouvelle, avec le mot de la légende
    tt = titre(t, it)
    return (f'<section><div class="w"><div class="photo" data-mini="740" data-res="54"><div class="ph"><img src="{t["photo"]}" data-foyer="{",".join(map(str, charte.foyer(t["photo"])))}"></div></div><div class="fil"><i></i></div>'
            f'<div class="corps"><p class="tag a"><b>{charte.e(reseaux.a.nom_domaine(it))}</b>{charte.temps(rang)}</p>'
            f'<h3 class="a2">{charte.titre(tt)}</h3><p class="res a3">{charte.titre(charte.resume(it.get("en_clair") or ""))}</p></div>{charte.signature(jour)}</div></section>')


# Les couleurs, les polices et les éléments communs viennent de charte.py (le style de Scénario, docs/charte-visuelle.md) ; ici, seulement la place de chaque chose.
STYLE = charte.BASE + """body{width:1080px;height:1920px}section{position:absolute;inset:0;overflow:hidden;background:var(--papier)}.w{position:absolute;left:0;right:0;top:0;height:1920px;display:flex;flex-direction:column}
.ph{position:absolute;inset:0;transform-origin:50% 38%}.fil{height:12px}.corps{padding:36px 72px 0;gap:22px}.tag{font-size:40px}.tps svg{width:62px;height:62px}.res{font-size:58px}.pied{margin:34px 0 0;padding:0 72px 130px;height:226px;border:0;background:var(--encre);color:#fff;font-size:32px}.pied strong{font-size:64px;color:#fff}.pied b{color:#e0a040}
h3{font:800 112px/1 Archivo;font-stretch:78%;letter-spacing:-1px;word-spacing:.05em;text-wrap:balance}
#ouv{position:absolute;left:72px;top:222px}#ouv p{font:700 38px Archivo;color:var(--ocre)}h1{font-size:132px;line-height:1;font-stretch:76%;letter-spacing:-2px;margin-top:10px;white-space:nowrap}
#doigt{position:absolute;left:560px;top:1500px;width:0;height:0}#doigt::after{content:"";position:absolute;inset:-46px;width:92px;height:92px;border-radius:50%;background:rgba(184,120,26,.34);border:5px solid var(--trait)}
.c~.pied{margin-top:0}.c{flex:1;padding:300px 72px 0}.c .l{font:700 40px Archivo;color:var(--ocre)}.c h2{font:800 124px/1 Archivo;font-stretch:78%;letter-spacing:-2px;margin-top:12px}
.deg{display:flex;align-items:center;gap:44px;font:800 330px/1 Archivo;letter-spacing:-14px;margin:40px 0 30px}.deg small{font:700 .3em Archivo;letter-spacing:0;margin-left:14px;color:var(--gris)}.deg svg{width:270px;height:270px}
.s{font:500 48px/1.35 Archivo}.pill{display:inline-block;background:var(--encre);color:#fff;font:700 52px Archivo;padding:22px 40px;margin-top:60px}"""

# Le téléphone montre la première nouvelle, un doigt le touche, il s'agrandit jusqu'à remplir l'écran ; ensuite, une nouvelle par page.
SCRIPT = """const S=[...document.querySelectorAll('section')],Q=x=>document.getElementById(x);
const z=x=>Math.max(0,Math.min(1,x)),o=x=>1-Math.pow(1-z(x),3),boum=x=>{x=z(x)-1;return 1+5*x*x*x+4*x*x};      // dépasse la taille finale, puis revient : l'image saute vers nous
function E(s,q,t,d){s.querySelectorAll(q).forEach(e=>{const p=o((t-d)/.18);e.style.opacity=p;e.style.transform=`translateY(${(1-p)*60}px)`})}
function R(t){const n=T.length-1,u0=boum((t-B*O)/(B*1.1)),k=.74+.26*u0,b=t/B+1e-6,coup=Math.pow(1-b%1,2)*(b%P<1||b>=O&&b<O+1?.2:.12);      // la photo saute à chaque kick, plus fort quand l'image change

Q('ouv').style.opacity=1-z(u0*2.5);const d=(t-B*2.6)/(B*1.5);Q('doigt').style.opacity=Math.max(0,Math.sin(Math.PI*z(d)));Q('doigt').style.transform=`scale(${.7+.7*o(d)})`;
S.forEach((s,i)=>{const u=t-T[i];s.style.visibility=u<-1e-6||t>T[i+1]+.3?'hidden':'visible';if(u<-1e-6)return;
if(i)s.style.transform=`translateX(${(1-o(u/.16))*1080}px)`;else{s.style.transformOrigin='0 0';s.style.transform=`translate(${u0>1?(1-k)*540:(1-u0)*140.4}px,${u0>1?(1-k)*960:(1-u0)*566}px) scale(${k})`;s.style.borderRadius=Math.max(0,1-u0)*70+'px';s.style.boxShadow=`0 0 0 ${15*Math.max(0,1-u0)}px #121212,0 40px 90px rgba(0,0,0,${.35*Math.max(0,1-u0)})`}
s.querySelectorAll('.ph').forEach(e=>{e.style.transform=`scale(${1.02+u*.018+coup})`});s.querySelectorAll('.fil i').forEach(e=>{e.style.width=100*t/T[n]+'%'});const w=i?u:9;      // le texte arrive avec le boum
E(s,'.a',w,-.04);E(s,'.a2',w,-.02);E(s,'.a3',w,.06)})}"""


def reperes(n_cartes: int) -> list[float]:
    """Le début de chaque écran, en secondes, puis la fin de la vidéo."""
    t = [0.0]
    for battements in [PHRASE] * n_cartes + [FIN]:
        t.append(round(t[-1] + battements * TEMPS, 2))
    return t


def page(c: dict, cartes: list, items: dict, temps: list[float]) -> str:
    monde = next(x for x in c["tuiles"] if x["nom"] == "Monde")
    _, dessin, mot, _ = climat.METEO[g.rang_du_temps(monde["s"])]
    ouverture = f'<div id="ouv"><p>{charte.e(c["jour"]).capitalize()}</p><h1>L’essentiel du jour<br>en {round(temps[-1] / 5) * 5} secondes</h1></div>'
    fin = (f'<section><div class="w"><div class="c"><p class="l a">La météo de l’actu</p><h2 class="a">Le monde aujourd’hui{chr(160)}: {mot.lower()}</h2>'
           f'<div class="deg a"><span>{monde["g"]}<small>/10</small></span>{climat_page.dessin_temps(dessin)}</div>'
           '<p class="s a2">Sous 5, les nouvelles inquiètent.<br>Au-dessus, elles rassurent.</p><p class="pill a2">lesscenarios.fr</p></div><div class="fil"><i></i></div>' + charte.signature(c["jour"]) + '</div></section>')
    return (f'<!doctype html><meta charset="utf-8"><style>{charte.polices()}{STYLE}</style>{ouverture}'
            f'{"".join(carte(x, t, items[t["id"]], c["jour"]) for x, t in cartes)}{fin}<div id="doigt"></div><script>const T={json.dumps(temps)},B={TEMPS},P={PHRASE},O={OUVRE};{SCRIPT}</script>')


def texte(c: dict, cartes: list, items: dict) -> str:
    """Le texte sous la vidéo : la règle en une phrase, les actualités montrées et l'origine des photos."""
    zones = {x["nom"]: x for x in c["tuiles"]}
    lignes = "\n".join(f"• {titre(t, items[t['id']])}" for _, t in cartes)
    sources = ", ".join(dict.fromkeys(t["source"] for _, t in cartes))
    return fr(f"La météo de l'actu, {c['jour']} : {zones['Monde']['g']}/10 dans le monde, {zones['France']['g']}/10 en France\n\n"
                f"{c['raison']}\n\n{g.REGLE}\n\n{lignes}\n\nPhotos : {sources}").replace("'", "’")


def bande_son(n_cartes: int, sortie: Path) -> None:
    """Le morceau depuis son début, puis son accord final sur le dernier écran ; et son propre « boum » (BOUM, isolé)
    à chaque changement d'image, plus court et plus léger sur les autres temps : chaque zoom de la photo s'entend (propriétaire, 30 décembre 2026)."""
    import numpy as np
    lire = ["ffmpeg", "-loglevel", "error", "-i", str(MUSIQUE)]
    brut = lambda *filtre: np.frombuffer(subprocess.run(lire + [*filtre, "-ac", "2", "-ar", "48000", "-f", "f32le", "-"], capture_output=True, check=True).stdout, "f4").reshape(-1, 2)
    piste, grave = brut(), brut("-af", "lowpass=f=220")
    ici = lambda temps: round(temps * TEMPS * 48000)
    corps, lien = n_cartes * PHRASE, 960              # toujours un nombre entier de mesures ; 20 ms de fondu à chaque jonction
    morceau, pente = piste[:ici(min(corps, REPRISE))].copy(), np.linspace(0, 1, lien)[:, None]
    for debut, bout in [(2 * REPRISE - corps, REPRISE)] * (corps > REPRISE) + [(MORCEAU - FIN, MORCEAU)]:
        morceau[-lien:] = morceau[-lien:] * (1 - pente) + piste[ici(debut) - lien:ici(debut)] * pente
        morceau = np.concatenate([morceau, piste[ici(debut):ici(bout)]])
    calme = np.interp(np.arange(len(morceau)), [ici(1), ici(2), ici(7.8), ici(8)], [1, 2.2, 2.2, 1])[:, None]      # l'introduction est très douce : on la monte
    morceau *= calme
    coup = grave[ici(BOUM) - 480:ici(BOUM + 1.7)].copy()              # 10 ms avant le temps : l'attaque entière
    coup *= (np.linspace(1, 0, len(coup)) ** 1.5)[:, None] * .75 / np.abs(coup).max()
    bref = coup[:ici(.9)] * (np.linspace(1, 0, ici(.9)) ** 1.5)[:, None] * .6
    for temps in range(corps + 1):
        a, c = max(0, ici(temps) - 480), coup if temps % PHRASE == 0 or temps == OUVRE else bref
        morceau[a:a + len(c)] += c[:len(morceau) - a]
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "f32le", "-ar", "48000", "-ac", "2", "-i", "-", "-af", "alimiter=limit=0.89:level=false", str(sortie)],
                   input=(morceau * 1.15).astype("f4").tobytes(), check=True)


def _images(lot: tuple) -> None:
    from playwright.sync_api import sync_playwright
    dossier, depart, total = lot
    with sync_playwright() as p:
        nav = p.chromium.launch(**chromium_launch_kwargs())
        vue = nav.new_page(viewport={"width": 1080, "height": 1920})
        vue.goto((dossier / "page.html").as_uri())
        vue.evaluate("document.fonts.ready.then(()=>true)")
        vue.evaluate(charte.AJUSTER)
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
        bande_son(len(cartes), dossier / "son.wav")
        ff = ["ffmpeg", "-y", "-loglevel", "error"]
        subprocess.run(ff + ["-framerate", str(FPS), "-i", str(dossier / "%04d.jpg"), "-i", str(dossier / "son.wav"), "-t", str(temps[-1]),
                             "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p", "-ar", "48000", "-c:a", "aac",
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
