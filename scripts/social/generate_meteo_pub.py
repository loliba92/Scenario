#!/usr/bin/env python3
"""Les deux images « La météo de l'actualité » du jour (1080x1350), pour Instagram et Facebook.

1. l'accroche, la photo du temps du jour et les températures (France, Monde, trois domaines) ;
2. ce qui fait la météo : les actualités qui pèsent le plus, inquiétantes et rassurantes.

Fabriquées une fois par jour (au premier passage) dans assets/social/meteo/ ; les 14 derniers jours sont gardés.
Aucune publication : le script ne touche pas au flux des réseaux.

Usage : python3 scripts/social/generate_meteo_pub.py [--refaire]
"""
import base64
import datetime as dt
import html
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT / "scripts" / "edition")]

import climat  # noqa: E402
import climat_page  # noqa: E402
from typo_fr import fr  # noqa: E402

DOSSIER = ROOT / "assets" / "social" / "meteo"
JOURS_GARDES = 14
NOMS = {"international": "Monde"}
COULEURS = ["#3f4bb8", "#2f7fd6", "#5b6b7d", "#b8862f", "#d2483c"]     # dans l'ordre des temps : tempête → grand soleil
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]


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
            "titres": [("off", t) for t in (cotes.get("off") or [])[:2]] + [("on", t) for t in (cotes.get("on") or [])[:3]]}


def _data(chemin: Path, mime: str) -> str:
    return f"data:{mime};base64,{base64.b64encode(chemin.read_bytes()).decode()}"


def _couleur(score: int) -> str:
    return COULEURS[next(i for i, m in enumerate(climat.METEO) if score < m[0])]


def pages(c: dict) -> tuple[str, str]:
    e = lambda t: html.escape(fr(str(t)))
    photo, auteur = climat.photo_meteo(c["score"])
    fond, logo = _data(ROOT / photo, "image/jpeg"), _data(ROOT / "assets" / "logo.svg", "image/svg+xml")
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
        return (f'<div class="t" style="flex:1;padding:28px 34px;border-top:12px solid {col}"><div style="font:700 40px Inter">{e(x["nom"])}</div>'
                f'<div style="display:flex;align-items:center;gap:14px;margin:4px 0"><span style="font-size:100px">{x["i"]}</span>'
                f'<span style="font:900 160px/1 Fraunces,serif;color:{col}">{x["g"]}°</span></div><div style="font:600 32px Inter;color:#5b6b7d">{e(x["t"])}</div></div>')

    petites = "".join(f'<div class="t" style="flex:1;padding:20px 24px"><div style="font:700 29px Inter">{e(x["nom"])}</div><div style="display:flex;align-items:center;gap:8px">'
                      f'<span style="font-size:54px">{x["i"]}</span><span style="font:900 76px/1.2 Fraunces,serif;color:{_couleur(x["s"])}">{x["g"]}°</span></div></div>' for x in c["tuiles"][2:5])
    un = (tete + f'<div class="haut" style="background-image:url({fond})">{marque}<h1 style="margin-top:130px">Vous suivez la météo.<br><span style="color:#ffd36b">Et celle de l’actualité\u00a0?</span></h1></div>'
          f'<div style="position:relative;margin:-90px 64px 0"><div style="display:flex;gap:28px">{"".join(grande(x) for x in c["tuiles"][:2])}</div>'
          f'<div style="display:flex;gap:28px;margin-top:26px">{petites}</div></div>'
          f'<p style="position:absolute;bottom:170px;width:100%;text-align:center;font:600 25px Inter;color:#5b6b7d">de −10° (inquiétant) à 35° (rassurant) · photo {e(auteur)} / Pexels</p>'
          + pied("L’actu comprise en 1 seconde"))
    lignes = "".join(
        f'<div class="t" style="display:flex;align-items:center;gap:26px;padding:24px 28px;margin-bottom:18px"><span style="flex:none;width:72px;height:72px;border-radius:20px;font-size:36px;display:flex;align-items:center;justify-content:center;'
        f'background:{"#e6f0fd" if s == "off" else "#fdeae7"};color:{"#1f63c7" if s == "off" else "#d2483c"}">{"▼" if s == "off" else "▲"}</span>'
        f'<span style="font:700 34px/1.28 Inter;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden">{e(t)}</span></div>' for s, t in c["titres"])
    deux = (tete + f'<div class="haut" style="height:330px;background-image:url({fond})">{marque}<h1 style="margin-top:52px;font-size:58px">Ce qui fait la météo aujourd’hui</h1></div>'
            f'<div style="padding:34px 64px 0">{lignes}</div>' + pied("La météo change chaque jour"))
    return un, deux


def fabriquer(un: str, deux: str, jour: str) -> list[Path]:
    from playwright.sync_api import sync_playwright
    from _chromium import chromium_launch_kwargs
    DOSSIER.mkdir(parents=True, exist_ok=True)
    sorties = [DOSSIER / f"{jour}-1.jpg", DOSSIER / f"{jour}-2.jpg"]
    with sync_playwright() as p:
        navigateur = p.chromium.launch(**chromium_launch_kwargs())
        page = navigateur.new_page(viewport={"width": 1080, "height": 1350})
        for contenu_page, sortie in zip((un, deux), sorties):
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
    faites = fabriquer(*pages(c), jour)
    limite = (dt.date.fromisoformat(jour) - dt.timedelta(days=JOURS_GARDES)).isoformat()
    for f in DOSSIER.glob("*.jpg"):
        if f.name[:10] < limite:
            f.unlink()
    print("Images météo :", ", ".join(str(f.relative_to(ROOT)) for f in faites))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
