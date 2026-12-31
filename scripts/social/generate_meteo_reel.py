#!/usr/bin/env python3
"""« La météo de l'actu » en vidéo verticale de 33 secondes (Reel Instagram et Facebook) : une actualité par carte pleine.

Mêmes chiffres et mêmes titres que les images météo (generate_meteo_pub.contenu). Aucun modèle, aucun coût : une page HTML est
photographiée image par image par Chromium, puis assemblée par ffmpeg avec la musique de Scénario. Les changements d'image et
les battements tombent sur le rythme du morceau (128 battements par minute).

Usage : python3 scripts/social/generate_meteo_reel.py <dossier de sortie>    → reel.mp4, reel.json (texte et date), planche.jpg
"""
import copy
import datetime as dt
import json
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
PHRASE, FIN, MORCEAU = 16, 6, 62    # en battements : quatre mesures par nouvelle (7,5 s, pour lire sans effort : propriétaire, 31 décembre 2026), puis l'accord final
OUVRE, BOUM, REPRISE = 4, 8, 48    # les bandes noires s'ouvrent ; le « boum » le mieux isolé du morceau ; la mesure d'où l'on reprend le rythme quand la vidéo est plus longue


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


def carte(x: dict, t: dict, it: dict, jour: str = "") -> str:
    """Une nouvelle, présentée comme sur le site : la photo, l'étiquette ocre, le temps qu'il fait, le titre, puis la date et « Scénario » en bas."""
    rang = g.rang_du_temps(climat.note_montree(it, t["sens"]) * 10)          # le temps de CETTE nouvelle, avec le mot de la légende
    return (f'<section><div class="w"><div class="photo" data-mini="740" data-res="54"><div class="ph"><img src="{t["photo"]}" data-foyer="{",".join(map(str, charte.foyer(t["photo"])))}"></div></div><div class="fil"><i></i></div>'
            f'<div class="corps"><p class="tag a"><b>{charte.e(reseaux.a.nom_domaine(it))}</b>{charte.temps(rang)}</p>'
            f'<h3 class="a2">{charte.titre(t["titre"])}</h3><p class="res a3">{charte.titre(charte.resume(it.get("en_clair") or ""))}</p></div>{charte.signature(jour)}</div></section>')


# Les couleurs, les polices et les éléments communs viennent de charte.py (le style de Scénario, docs/charte-visuelle.md) ; ici, seulement la place de chaque chose.
STYLE = charte.BASE + """body{width:1080px;height:1920px;background:#000}section{position:absolute;inset:0;overflow:hidden;background:var(--papier)}.w{position:absolute;left:0;right:0;top:0;height:1920px;display:flex;flex-direction:column}
.ph{position:absolute;inset:0;transform-origin:50% 38%}.fil{height:12px}.corps{padding:36px 72px 0;gap:22px}.tag{font-size:40px}.tps svg{width:62px;height:62px}.res{font-size:58px}.pied{margin:34px 0 0;padding:0 72px 130px;height:226px;border:0;background:var(--encre);color:#fff;font-size:32px}.pied strong{font-size:64px;color:#fff}.pied b{color:#e0a040}
h3{font:800 112px/1 Archivo;font-stretch:78%;letter-spacing:-1px;word-spacing:.05em;text-wrap:balance}
.noir{position:absolute;left:0;right:0;z-index:5;background:#000;color:#fff;display:flex;flex-direction:column;align-items:center;text-align:center}
#haut{top:0;height:500px;justify-content:flex-end;padding-bottom:70px}#haut b{font:700 172px/1 Fraunces;letter-spacing:.01em}#haut em{font-style:normal;color:#e0a040}#haut p{font:500 58px/1 Archivo;letter-spacing:.38em;margin:34px 0 0 .38em}
#bas{bottom:0;height:1000px;padding-top:64px}#bas p{font:700 78px/1.1 Archivo;font-stretch:84%}#bas small{font:500 44px Archivo;color:#d6d6d6;margin-top:20px}
.c~.pied{margin-top:0}.c{flex:1;padding:300px 72px 0}.c .l{font:700 40px Archivo;color:var(--ocre)}.c h2{font:800 124px/1 Archivo;font-stretch:78%;letter-spacing:-2px;margin-top:12px}
.deg{display:flex;align-items:center;gap:44px;font:800 330px/1 Archivo;letter-spacing:-14px;margin:40px 0 30px}.deg small{font:700 .3em Archivo;letter-spacing:0;margin-left:14px;color:var(--gris)}.deg svg{width:270px;height:270px}
.s{font:500 48px/1.35 Archivo}.pill{display:inline-block;background:var(--encre);color:#fff;font:700 52px Archivo;padding:22px 40px;margin-top:60px}"""

# Comme un film (propriétaire, 31 décembre 2026) : « Scénario présente », la photo de la première nouvelle entre deux bandes noires, qui s'ouvrent sur le
# premier « boum », avant deux secondes. La photo est là dès la première image : c'est elle que les réseaux gardent comme vignette. Ensuite, une nouvelle par page.
SCRIPT = """const S=[...document.querySelectorAll('section')],Q=x=>document.getElementById(x);
const z=x=>Math.max(0,Math.min(1,x)),o=x=>1-Math.pow(1-z(x),3);
function E(s,q,t,d){s.querySelectorAll(q).forEach(e=>{const p=o((t-d)/.18);e.style.opacity=p;e.style.transform=`translateY(${(1-p)*60}px)`})}
function R(t){const n=T.length-1,u0=o((t-B*O+.12)/(B*1.5)),b=t/B+1e-6,f=b%1,kick=Math.floor(b)+(f>.8),vague=(1+Math.cos(Math.PI*(f>.8?(1-f)/.2:f/.8)))/2,coup=vague*(kick%P==0||kick==O?.08:.04);      // la photo respire à chaque kick, un peu plus quand l'image change ; montée douce, jamais un saut : elle scintillait (propriétaire, 30 décembre 2026)

Q('haut').style.transform=`translateY(${-100*u0}%)`;Q('bas').style.transform=`translateY(${101*u0}%)`;Q('bas').style.height=1420-S[0].querySelector('.photo').offsetHeight+'px';
S.forEach((s,i)=>{const u=t-T[i];s.style.visibility=u<-1e-6||t>T[i+1]+.3?'hidden':'visible';if(u<-1e-6)return;
if(i)s.style.transform=`translateX(${(1-o(u/.16))*1080}px)`;else s.style.transform=`translateY(${(1-u0)*500}px)`;
s.querySelectorAll('.ph').forEach(e=>{e.style.transform=`scale(${1.02+u*.0135+coup})`});s.querySelectorAll('.fil i').forEach(e=>{e.style.width=100*t/T[n]+'%'});const w=i?u:9;      // le texte arrive avec le boum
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
    ouverture = ('<div class="noir" id="haut"><b>Scéna<em>rio</em></b><p>présente</p></div>'
                 f'<div class="noir" id="bas"><p>L’essentiel du jour</p><small>{charte.e(c["jour"]).capitalize()}</small></div>')
    fin = (f'<section><div class="w"><div class="c"><p class="l a">La météo de l’actu</p><h2 class="a">Le monde aujourd’hui{chr(160)}: {mot.lower()}</h2>'
           f'<div class="deg a"><span>{monde["g"]}<small>/10</small></span>{climat_page.dessin_temps(dessin)}</div>'
           '<p class="s a2">Sous 5, les nouvelles inquiètent.<br>Au-dessus, elles rassurent.</p><p class="pill a2">lesscenarios.fr</p></div><div class="fil"><i></i></div>' + charte.signature(c["jour"]) + '</div></section>')
    return (f'<!doctype html><meta charset="utf-8"><style>{charte.polices()}{STYLE}</style>'
            f'{"".join(carte(x, t, items[t["id"]], c["jour"]) for x, t in cartes)}{fin}{ouverture}<script>const T={json.dumps(temps)},B={TEMPS},P={PHRASE},O={OUVRE};{SCRIPT}</script>')


def texte(c: dict, cartes: list, items: dict) -> str:
    """Le texte sous la vidéo : la règle en une phrase, les actualités montrées et l'origine des photos."""
    zones = {x["nom"]: x for x in c["tuiles"]}
    lignes = "\n".join(f"• {t['titre']}" for _, t in cartes)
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
    cartes = photos(nouvelles(items, dt.date.fromisoformat(donnees["genere_le"]).isoformat()), items, set())[:CARTES]
    if len(cartes) < CARTES:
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
