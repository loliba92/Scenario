#!/usr/bin/env python3
"""Carrousel Instagram de la semaine : « On rembobine, les 8 actus de la semaine ».

Une couverture, NB cartes et une image de fin (1080 × 1350, JPEG), plus `carrousel.json` que Make lit le dimanche pour publier
le carrousel (module « Create a carousel post » : 10 images au plus, d'où NB = 8).

Choix des NB : les actualités des 7 derniers jours, de la plus à la moins importante (même classement que la page), Majeures et
Importantes seulement, avec peu de répétitions (MAX_SUITES suites, MAX_PAR_THEME cartes d'un même thème, MAX_PAR_DOMAINE d'un domaine).

Usage : python3 scripts/edition/carrousel.py [--force]   (sans --force, ne fait rien hors du dimanche soir, heure de Paris)
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import shutil
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "social"))
import actualite as a  # noqa: E402
import climat  # noqa: E402
from typo_fr import fr  # noqa: E402

ROOT = a.ROOT
PARIS = ZoneInfo("Europe/Paris")
SITE = "https://lesscenarios.fr/"
DOSSIER = ROOT / "assets" / "social" / "carrousel"
SORTIE_JSON = ROOT / "carrousel.json"
NB = 8                             # Instagram (via Make) : 10 images au plus = couverture + NB + fin
MAX_SUITES, MAX_PAR_THEME, MAX_PAR_DOMAINE = 3, 2, 4
JOUR_DE_PUBLICATION = 6            # dimanche (lundi = 0)
HEURE_MIN = 17                     # passage du soir (18 h) : Make publie ensuite, à 19 h 37
LEGENDE = f"On rembobine\u00a0: les {NB} actus de la semaine, une carte à la fois. 👉 Lien en bio pour tout lire sur lesscenarios.fr"
IMPORTANCE = {3: "Majeure", 2: "Importante"}
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]

LOGO = ('<svg viewBox="0 0 120 120" xmlns="http://www.w3.org/2000/svg" fill="none" stroke-width="4.6" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M57,96 L57,70 Q57,65 60,63" stroke="#b8862f"/><path d="M63,96 L63,70 Q63,65 60,63" stroke="#b8862f"/><path d="M60,63 L60,55" stroke="#b8862f"/>'
        '<path d="M60,55 L60,31" stroke="#4d7396"/><path d="M55.8,38.9 L60,31 L64.2,38.9" stroke="#4d7396"/><path d="M60,63 L53.4,56.9" stroke="#b8862f"/>'
        '<path d="M53.4,56.9 L34,39" stroke="#3f8a62"/><path d="M36.97,47.5 L34,39 L42.69,41.3" stroke="#3f8a62"/><path d="M60,63 L66.6,56.9" stroke="#b8862f"/>'
        '<path d="M66.6,56.9 L86,39" stroke="#b5503a"/><path d="M83.03,47.5 L86,39 L77.31,41.3" stroke="#b5503a"/></svg>')
CSS = """<link href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,700;9..144,900&family=Inter:wght@600;700;800;900&display=swap" rel="stylesheet"><style>
*{box-sizing:border-box;margin:0;padding:0}
html,body{width:1080px;height:1350px}
body{position:relative;overflow:hidden;font-family:"Inter",sans-serif;color:#1d1710;background:radial-gradient(900px 700px at 50% 95%,rgba(224,170,76,.5),rgba(224,170,76,0) 70%),linear-gradient(180deg,#fdf7e9 0%,#f7e6c2 100%)}
body.sombre{background:#0e0c09;color:#f4ead6}
.marque{display:flex;align-items:center;gap:12px}.marque svg{width:54px;height:54px}.marque .mot{font-family:"Fraunces",serif;font-weight:700;font-size:40px}.marque .mot span{color:#b8862f}
h1{font-family:"Fraunces",serif;font-weight:900;letter-spacing:-.02em;line-height:1.02}h1 em{font-style:normal;color:#b8862f;white-space:nowrap}
.gold{background:#c4872a;color:#fff;font-weight:900;border-radius:999px;display:inline-block}
.mono{font-family:ui-monospace,Menlo,monospace;font-weight:700;letter-spacing:.12em;text-transform:uppercase}
</style>"""


def e(s) -> str:
    return html.escape(str(s or ""), quote=True)


def agrandir(u: str) -> str:
    """Même règle que le lecteur On rembobine : la photo du média en grand plutôt que sa vignette."""
    u = re.sub(r"(ichef\.bbci\.co\.uk/ace/standard/)\d+(/)", r"\g<1>976\g<2>", u or "")
    return re.sub(r"(img\.lemde\.fr/(?:[^/]+/){7})644/322/\d+(/)", r"\g<1>1288/644/80\g<2>", u)


def date_courte(iso: str) -> str:
    try:
        d = dt.date.fromisoformat(iso[:10])
    except ValueError:
        return ""
    return f"{d.day}{'er' if d.day == 1 else ''} {MOIS[d.month - 1]}"


def periode(aujourdhui: dt.date) -> str:
    debut = aujourdhui - dt.timedelta(days=a.JOURS_SEMAINE - 1)
    if debut.month == aujourdhui.month:
        return f"du {debut.day} au {aujourdhui.day} {MOIS[aujourdhui.month - 1]}"
    return f"du {debut.day} {MOIS[debut.month - 1]} au {aujourdhui.day} {MOIS[aujourdhui.month - 1]}"


def choisir(donnees: dict) -> list[dict]:
    """Les NB actualités du carrousel, dans l'ordre d'importance de la page."""
    rangs = a._rangs_suite(donnees)
    suites, themes_vus, domaines = 0, {}, {}
    out = []
    for it in a.la_semaine(donnees):
        if a.niveau_importance(it) < 2 or len(out) >= NB:
            continue
        suite = a.est_suite(it, rangs)
        th, dom = it.get("theme") or "", it.get("domaine") or ""
        if (suite and suites >= MAX_SUITES) or (th and themes_vus.get(th, 0) >= MAX_PAR_THEME) or domaines.get(dom, 0) >= MAX_PAR_DOMAINE:
            continue
        suites += suite
        if th:
            themes_vus[th] = themes_vus.get(th, 0) + 1
        domaines[dom] = domaines.get(dom, 0) + 1
        out.append({**it, "_suite": suite})
    return out


def fiche(it: dict) -> dict:
    vus, uniques = set(), []
    for l in it.get("liens") or []:
        if l.get("source") and l["source"] not in vus:
            vus.add(l["source"])
            uniques.append(l)
    source = a.lien_principal(uniques)["source"] if uniques else ", ".join((it.get("medias") or [])[:2])
    return {"titre": it.get("titre_fr") or it["titre"], "domaine": a.DOMAINES.get(it.get("domaine"), ""), "importance": IMPORTANCE.get(a.niveau_importance(it), ""),
            "suite": bool(it.get("_suite")), "date": date_courte(it.get("date") or ""), "source": source, "photo": agrandir(it.get("image") or ""),
            "credit": it.get("image_source") or "", "risque": climat.position_risque(it)}


def page_couverture(aujourdhui: dt.date) -> str:
    return (f'<!doctype html><html><head><meta charset="utf-8">{CSS}</head><body>'
            f'<div class="marque" style="position:absolute;top:110px;left:0;right:0;justify-content:center">{LOGO}<div class="mot">Scéna<span>rio</span></div></div>'
            '<h1 style="position:absolute;top:250px;left:60px;right:60px;text-align:center;font-size:170px;line-height:1">On <em>rembobine</em></h1>'
            '<div style="position:absolute;top:690px;left:90px;right:90px;text-align:center;font-weight:800;font-size:56px;line-height:1.3;color:#3a2f21;text-wrap:balance">'
            f'{fr(f"Les {NB} actus de la semaine")}<br><span style="font-weight:700;color:#8a6a2e">{fr(periode(aujourdhui))}</span></div>'
            f'<div style="position:absolute;top:1030px;left:0;right:0;text-align:center"><div class="gold" style="font-size:46px;padding:26px 54px">{fr("Glissez pour lire")} →</div></div>'
            "</body></html>")


def page_fin() -> str:
    return (f'<!doctype html><html><head><meta charset="utf-8">{CSS}</head><body>'
            f'<div class="marque" style="position:absolute;top:110px;left:0;right:0;justify-content:center">{LOGO}<div class="mot">Scéna<span>rio</span></div></div>'
            f'<h1 style="position:absolute;top:250px;left:60px;right:60px;text-align:center;font-size:124px;line-height:1.04">{fr("Voilà,")}<br>{fr("vous savez")} <em>tout.</em></h1>'
            '<div style="position:absolute;top:620px;left:90px;right:90px;text-align:center;font-weight:800;font-size:54px;line-height:1.35;color:#3a2f21;text-wrap:balance">'
            f'{fr("Rien n’est écrit à l’avance.")}<br><span style="color:#8a6a2e">{fr("La suite, c’est à vous de l’écrire.")}</span></div>'
            f'<div style="position:absolute;top:1030px;left:0;right:0;text-align:center"><div class="gold" style="font-size:50px;padding:28px 58px">{fr("Lien en bio")} →</div></div>'
            "</body></html>")


def page_carte(k: int, f: dict) -> str:
    pill = lambda t, plein: (f'<span class="mono" style="display:inline-block;font-size:26px;padding:9px 20px;border-radius:999px;'
                             f'{"background:#d9a441;color:#1d1710" if plein else "border:2px solid #d9a441;color:#d9a441"}">{e(t)}</span>')
    photo = (f'<img src="{e(f["photo"])}" referrerpolicy="no-referrer" onerror="this.remove()" '
             'style="position:absolute;left:0;top:0;width:1080px;height:760px;object-fit:cover;object-position:50% 40%">') if f["photo"] else ""
    credit = (f'<div class="mono" style="position:absolute;right:40px;top:715px;font-size:20px;font-weight:400;letter-spacing:.06em;text-transform:none;'
              f'color:rgba(244,234,214,.6)">{fr("Photo : " + e(f["credit"]))}</div>') if f["photo"] and f["credit"] else ""
    barre = ""
    if f["risque"] is not None:
        barre = ('<div class="mono" style="position:absolute;left:64px;right:64px;bottom:60px;display:flex;align-items:center;gap:22px;font-size:24px">'
                 '<span style="color:#6f8fd8">Risk off</span><span style="position:relative;flex:1;height:8px;border-radius:4px;'
                 'background:linear-gradient(90deg,#3d6fe0,#9b5fb0,#e0484f)">'
                 f'<i style="position:absolute;top:50%;left:{f["risque"]}%;width:30px;height:30px;margin:-15px 0 0 -15px;border-radius:50%;'
                 'background:#fff;box-shadow:0 2px 10px rgba(0,0,0,.6)"></i></span><span style="color:#e0484f">Risk on</span></div>')
    pied = " · ".join(x for x in (f["date"], f["source"]) if x)
    return (f'<!doctype html><html><head><meta charset="utf-8">{CSS}</head><body class="sombre">{photo}'
            '<div style="position:absolute;inset:0;background:linear-gradient(180deg,rgba(14,12,9,.92) 0px,rgba(14,12,9,.6) 110px,rgba(14,12,9,0) 220px,'
            'rgba(14,12,9,0) 420px,rgba(14,12,9,.92) 700px,#0e0c09 780px)"></div>'
            f'{credit}<div style="position:absolute;left:56px;right:56px;top:40px;display:flex;align-items:center;justify-content:space-between">'
            f'<div class="marque" style="gap:10px"><div style="width:48px;height:48px">{LOGO}</div><div class="mot" style="color:#f4ead6">Scéna<span style="color:#d9a441">rio</span></div></div>'
            f'<div style="font-family:Fraunces,serif;font-weight:900;font-size:60px;color:#d9a441;line-height:1">{k + 1}'
            f'<span style="font-size:38px;color:#f4ead6;opacity:.7"> / {NB}</span></div></div>'
            '<div style="position:absolute;left:64px;right:64px;bottom:150px">'
            '<div style="display:flex;align-items:center;gap:16px;flex-wrap:wrap;margin-bottom:26px">'
            f'{pill(f["domaine"], True)}<span class="mono" style="font-size:26px;color:#d9a441">{e(f["importance"])}</span>{pill("Suite", False) if f["suite"] else ""}</div>'
            '<h1 style="font-weight:700;font-size:66px;line-height:1.12;letter-spacing:-.01em;color:#fbf5e8;text-wrap:balance">'
            f'{fr(e(f["titre"]))}</h1><div style="margin-top:26px;font-size:30px;font-weight:600;color:rgba(244,234,214,.72)">{fr(e(pied))}</div></div>'
            f"{barre}</body></html>")


def rendre(pages: list[tuple[str, str]], dossier: Path) -> None:
    from playwright.sync_api import sync_playwright
    from _chromium import chromium_launch_kwargs
    dossier.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        nav = p.chromium.launch(**chromium_launch_kwargs())
        for nom, contenu in pages:
            pg = nav.new_page(viewport={"width": 1080, "height": 1350})
            pg.set_content(contenu, wait_until="networkidle")
            pg.wait_for_timeout(800)
            pg.screenshot(path=str(dossier / nom), type="jpeg", quality=90)
            pg.close()
        nav.close()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="fabriquer même hors du dimanche")
    args = ap.parse_args(argv)
    maintenant = dt.datetime.now(PARIS)
    if not args.force and (maintenant.weekday() != JOUR_DE_PUBLICATION or maintenant.hour < HEURE_MIN):
        print("Carrousel : hors du dimanche soir, rien à faire.")
        return 0
    donnees = json.loads((ROOT / "data" / "actualite.json").read_text(encoding="utf-8"))
    choix = choisir(donnees)
    if len(choix) < NB:
        print(f"Carrousel : seulement {len(choix)} actualités retenues, pas de carrousel cette semaine.")
        return 0
    jour = maintenant.date()
    dossier = DOSSIER / jour.isoformat()
    if dossier.exists():
        shutil.rmtree(dossier)
    pages = [("00-couverture.jpg", page_couverture(jour))] + [(f"{k + 1:02d}-actu.jpg", page_carte(k, fiche(it))) for k, it in enumerate(choix)] \
        + [(f"{NB + 1:02d}-fin.jpg", page_fin())]
    rendre(pages, dossier)
    for ancien in DOSSIER.iterdir():            # on ne garde que les 4 dernières semaines
        if ancien.is_dir() and ancien.name < (jour - dt.timedelta(days=28)).isoformat():
            shutil.rmtree(ancien)
    url = f"{SITE}assets/social/carrousel/{jour.isoformat()}/"
    SORTIE_JSON.write_text(json.dumps({
        "date": jour.isoformat(), "legende": LEGENDE,
        "titres": [fiche(it)["titre"] for it in choix],
        "files": [{"media_type": "IMAGE", "image_url": url + nom} for nom, _ in pages],
        "photos": [{"url": url + nom, "type": "url"} for nom, _ in pages],          # même liste au format de Facebook
    }, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Carrousel du {jour.isoformat()} : {len(pages)} images.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
