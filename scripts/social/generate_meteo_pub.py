#!/usr/bin/env python3
"""Les trois images « La météo de l'actu » du jour (1080x1350), pour Instagram et Facebook.

1. l'accroche, la photo de la nouvelle qui pèse le plus et les températures (France, Monde, trois domaines) ;
2. ce qui fait la météo : les actualités qui pèsent le plus, inquiétantes et rassurantes, chacune avec la photo
   de son article, créditée (sans photo lisible : la photo du temps) ;
3. la conclusion : Scénario, « Rien n’est écrit à l’avance. La suite, c’est à vous de l’écrire. »

Fabriquées une fois par jour (au premier passage) dans assets/social/meteo/ ; les 14 derniers jours sont gardés.
Aucune publication : le script ne touche pas au flux des réseaux.

Usage : python3 scripts/social/generate_meteo_pub.py [--refaire]
"""
import base64
import datetime as dt
import html
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT / "scripts" / "edition")]

import climat  # noqa: E402
import climat_page  # noqa: E402
import reseaux  # noqa: E402
from typo_fr import fr  # noqa: E402

DOSSIER = ROOT / "assets" / "social" / "meteo"
JOURS_GARDES = 14
NOMS = {"international": "Monde"}
COULEURS = ["#3f4bb8", "#2f7fd6", "#5b6b7d", "#b8862f", "#d2483c"]     # dans l'ordre des temps : tempête → grand soleil
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]


def _photo_de_presse(donnees: dict, titre: str) -> dict:
    """La photo de l'article de cette actualité et le média à créditer ({} sans photo)."""
    for items in donnees.get("jours", {}).values():
        for it in items:
            if not it.get("doublon_de") and (it.get("titre_fr") or it.get("titre")) == titre and it.get("image"):
                return {"image": reseaux.photo_grande(it["image"]), "source": it.get("image_source") or ""}
    return {}


def telecharger(c: dict, dossier: Path) -> None:
    """Ajoute à chaque titre sa photo prête à intégrer (`photo`) ; une photo illisible ou trop petite est laissée de côté."""
    for n, t in enumerate(c["titres"]):
        f = reseaux.telecharger_photo(t.get("image", ""), dossier / f"{n}.jpg")
        if f:
            t["photo"] = _data(f, "image/jpeg")


def contenu(donnees: dict, histo: dict) -> dict | None:
    """Les chiffres et les titres du jour, les mêmes que sur le site. None s'il manque de la matière."""
    j = donnees["genere_le"]
    general = (histo.get("jours") or {}).get(j)
    domaines = climat_page.donnees_domaines(donnees).get(j) or {}
    if not general or "france" not in domaines or "international" not in domaines:
        return None
    noms = dict(climat_page.DOMAINES_METEO)
    cotes = general.get("cotes") or {}
    d = dt.date.fromisoformat(j)
    return {"jour": f"{JOURS[d.weekday()]} {'1er' if d.day == 1 else d.day} {MOIS[d.month - 1]}", "score": general["score"],
            "tuiles": [{"nom": NOMS.get(c, noms[c]), **{k: domaines[c][k] for k in ("g", "i", "t", "s")}}
                       for c in climat_page.tuiles(domaines) if c in domaines],
            "titres": [{"sens": s, "titre": t, **_photo_de_presse(donnees, t)}
                       for s, n in (("off", 2), ("on", 3)) for t in (cotes.get(s) or [])[:n]]}


def _data(chemin: Path, mime: str) -> str:
    return f"data:{mime};base64,{base64.b64encode(chemin.read_bytes()).decode()}"


def _couleur(score: int) -> str:
    return COULEURS[next(i for i, m in enumerate(climat.METEO) if score < m[0])]


def pages(c: dict) -> tuple[str, str, str]:
    e = lambda t: html.escape(fr(str(t)))
    photo, auteur = climat.photo_meteo(c["score"])
    temps, logo = _data(ROOT / photo, "image/jpeg"), _data(ROOT / "assets" / "logo.svg", "image/svg+xml")
    une = next((t for t in c["titres"] if t.get("photo")), None)      # la photo de la nouvelle qui pèse le plus
    fond = une["photo"] if une else temps
    legende = f'{une["titre"]} · Photo : {une["source"]}' if une else f"Photo : {auteur} / Pexels"
    tete = """<!doctype html><meta charset="utf-8"><link href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,700;9..144,900&family=Inter:wght@600;700&display=swap" rel="stylesheet">
<style>*{box-sizing:border-box;margin:0;padding:0}body{width:1080px;height:1350px;overflow:hidden;position:relative;font-family:Inter,sans-serif;color:#16202e;background:linear-gradient(180deg,#eef6ff,#fff6e3)}
.m{display:flex;align-items:center;gap:14px;font:700 44px Fraunces,serif}.m img{width:58px;height:58px}.m b{color:#d9a94a}.m span{margin-left:auto;font:600 28px Inter}
.haut{position:relative;height:650px;padding:56px 64px;color:#fff;background:center/cover}.haut::before{content:"";position:absolute;inset:0;background:linear-gradient(180deg,rgba(8,12,22,.55),rgba(8,12,22,.25) 45%,rgba(8,12,22,.85))}.haut>*{position:relative}
h1{font:900 80px/1.05 Fraunces,serif;letter-spacing:-1px;text-shadow:0 3px 24px rgba(0,0,0,.5)}.t{background:#fff;border-radius:34px;box-shadow:0 16px 44px rgba(20,40,80,.2)}
.pied{position:absolute;left:64px;right:64px;bottom:42px;display:flex;justify-content:space-between;background:#16202e;color:#fff;border-radius:28px;padding:28px 36px;font:700 34px Inter}.pied b{color:#f2c25b}</style>"""
    marque = f'<div class="m"><img src="{logo}">Scéna<b style="margin-left:-14px">rio</b><span>{e(c["jour"])}</span></div>'
    pied = lambda t: f'<div class="pied"><span>{e(t)}</span><b>lesscenarios.fr</b></div>'

    def grande(x):
        col = _couleur(x["s"])
        return (f'<div class="t" style="flex:1;text-align:center;padding:26px 20px 24px;border-bottom:14px solid {col}"><div style="font:700 40px Inter">{e(x["nom"])}</div>'
                f'<div style="display:flex;align-items:center;justify-content:center;gap:18px"><span style="font-size:92px">{x["i"]}</span>'
                f'<span style="font:900 150px/1.1 Fraunces,serif;color:{col}">{x["g"]}°</span></div><div style="font:600 32px Inter;color:#5b6b7d">{e(x["t"])}</div></div>')

    petites = "".join(f'<div class="t" style="flex:1;text-align:center;padding:20px 12px 18px;border-bottom:10px solid {_couleur(x["s"])}"><div style="font:700 30px Inter">{e(x["nom"])}</div>'
                      f'<div style="display:flex;align-items:center;justify-content:center;gap:12px"><span style="font-size:52px">{x["i"]}</span>'
                      f'<span style="font:900 72px/1.25 Fraunces,serif;color:{_couleur(x["s"])}">{x["g"]}°</span></div></div>' for x in c["tuiles"][2:5])
    un = (tete + f'<div class="haut" style="height:640px;background-image:url({fond})">{marque}'
          f'<div style="text-align:center;margin-top:74px"><h1 style="font-size:92px;white-space:nowrap">La météo <span style="color:#ffd36b">de l’actu</span></h1>'
          f'<p style="margin-top:14px;font:600 34px Inter;text-shadow:0 2px 12px #000">Le monde va-t-il mieux aujourd’hui\u00a0?</p></div>'
          f'<p style="position:absolute;left:48px;right:48px;bottom:104px;text-align:center;font:600 23px/1.3 Inter;text-shadow:0 2px 12px #000">{e(legende)}</p></div>'
          f'<div style="position:relative;margin:-76px 48px 0"><div style="display:flex;gap:24px">{"".join(grande(x) for x in c["tuiles"][:2])}</div>'
          f'<div style="display:flex;gap:24px;margin-top:24px">{petites}</div>'
          f'<p style="margin-top:28px;text-align:center;font:600 25px Inter;color:#5b6b7d">de −10° (inquiétant) à 35° (rassurant)</p></div>'
          + pied("L’actu comprise en 1 seconde"))
    lignes = "".join(
        f'<div class="t" style="display:flex;align-items:center;gap:24px;height:170px;margin-bottom:12px;overflow:hidden;border-left:14px solid {"#1f63c7" if t["sens"] == "off" else "#d2483c"}">'
        + (f'<div style="flex:none;width:240px;height:170px;background:url({t["photo"]}) center/cover"></div>' if t.get("photo")
           else f'<div style="flex:none;width:240px;height:170px;background:url({temps}) center/cover"></div>')
        + f'<div style="padding-right:22px"><div style="font:700 30px/1.25 Inter;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden">'
        f'<span style="color:{"#1f63c7" if t["sens"] == "off" else "#d2483c"}">{"▼" if t["sens"] == "off" else "▲"}</span> {e(t["titre"])}</div>'
        + (f'<div style="font:600 20px Inter;color:#8592a3;margin-top:8px">Photo : {e(t["source"])}</div>' if t.get("photo") else "")
        + '</div></div>' for t in c["titres"])
    deux = (tete + f'<div class="haut" style="height:246px;background-image:url({temps})">{marque}<h1 style="margin-top:34px;font-size:56px">Ce qui fait la météo aujourd’hui</h1></div>'
            f'<div style="padding:24px 48px 0">{lignes}</div>' + pied("La météo change chaque jour"))
    trois = (tete + f'<div style="position:absolute;inset:0;background:url({temps}) center/cover"></div><div style="position:absolute;inset:0;background:rgba(8,12,22,.74)"></div>'
             f'<div style="position:relative;height:100%;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;color:#fff;padding:0 90px">'
             f'<h1 style="font-size:92px;line-height:1.12">Rien n’est écrit<br><span style="color:#ffd36b">à l’avance.</span></h1>'
             f'<p style="font:600 40px/1.4 Inter;color:#fff;margin-top:44px">La suite, c’est à vous de l’écrire.</p></div>'
             f'<div style="position:absolute;bottom:90px;width:100%;display:flex;flex-direction:column;align-items:center;gap:14px;color:#fff">'
             f'<img src="{logo}" style="width:84px;height:84px"><div style="font:700 36px Fraunces,serif">lesscenarios.fr</div>'
             f'<div style="font:600 19px Inter;color:#8592a3">Photo : {e(auteur)} / Pexels</div></div>')
    return un, deux, trois


def fabriquer(contenus: tuple[str, ...], jour: str) -> list[Path]:
    from playwright.sync_api import sync_playwright
    from _chromium import chromium_launch_kwargs
    DOSSIER.mkdir(parents=True, exist_ok=True)
    sorties = [DOSSIER / f"{jour}-{n}.jpg" for n in range(1, len(contenus) + 1)]
    with sync_playwright() as p:
        navigateur = p.chromium.launch(**chromium_launch_kwargs())
        page = navigateur.new_page(viewport={"width": 1080, "height": 1350})
        for contenu_page, sortie in zip(contenus, sorties):
            page.set_content(contenu_page, wait_until="load")
            page.evaluate("document.fonts.ready.then(() => true)")
            page.screenshot(path=str(sortie), type="jpeg", quality=90)
        navigateur.close()
    return sorties


def main(argv: list[str]) -> int:
    donnees = json.loads((ROOT / "data" / "actualite.json").read_text(encoding="utf-8"))
    jour = donnees["genere_le"]
    if "--refaire" not in argv and (DOSSIER / f"{jour}-1.jpg").exists():
        print("Images météo du jour déjà faites.")
        return 0
    c = contenu(donnees, climat.charger())
    if not c or len(c["tuiles"]) < 2:
        print("Images météo : pas assez de matière aujourd'hui.")
        return 0
    with tempfile.TemporaryDirectory() as tmp:
        telecharger(c, Path(tmp))
        print(f"Photos de presse : {sum(1 for t in c['titres'] if t.get('photo'))} sur {len(c['titres'])}")
        faites = fabriquer(pages(c), jour)
    limite = (dt.date.fromisoformat(jour) - dt.timedelta(days=JOURS_GARDES)).isoformat()
    for f in DOSSIER.glob("*.jpg"):
        if f.name[:10] < limite:
            f.unlink()
    print("Images météo :", ", ".join(str(f.relative_to(ROOT)) for f in faites))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
