#!/usr/bin/env python3
"""Les trois images « La météo de l'actu » du jour (1080x1350), pour Instagram et Facebook.

1. l'accroche, la photo de la nouvelle qui pèse le plus et les températures (France, Monde, trois domaines) ;
2. ce qui fait la météo : les actualités qui pèsent le plus, inquiétantes et rassurantes, chacune avec la photo
   de son article, créditée (sans photo lisible : la photo du temps) ;
3. la conclusion : Scénario, « Rien n’est écrit à l’avance. La suite, c’est à vous de l’écrire. »

Fabriquées une fois par jour, au passage du soir, dans assets/social/meteo/ ; les 14 derniers jours sont gardés.
Le script ne publie rien lui-même : reseaux.py les ajoute au flux, sauf le dimanche (carrousel de la semaine).

Usage : python3 scripts/social/generate_meteo_pub.py [--refaire]
"""
import base64
import datetime as dt
import html
import json
import re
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
FICHE = ROOT / "data" / "meteo-pub.json"     # la publication du soir, lue par reseaux.py pour l'envoyer aux réseaux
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
    """Les trois pages : même grille (marges de 56 px), même en-tête, même pied, titres alignés à gauche."""
    e = lambda t: html.escape(fr(str(t)))
    # Un titre d'actualité : apostrophes typographiques et mots composés gardés entiers (« États-Unis » ne se coupe pas).
    titre = lambda t: re.sub(r"(\w+(?:-\w+)+)", r'<span style="white-space:nowrap">\1</span>', e(str(t).replace("'", "’")))
    photo, auteur = climat.photo_meteo(c["score"])
    temps, logo = _data(ROOT / photo, "image/jpeg"), _data(ROOT / "assets" / "logo.svg", "image/svg+xml")
    une = next((t for t in c["titres"] if t.get("photo")), None)      # la photo de la nouvelle qui pèse le plus
    fond = une["photo"] if une else temps
    credit = e(f'Photo\u00a0: {une["source"] if une else auteur + " / Pexels"}').replace(" ", "\u00a0")
    legende = f'{titre(une["titre"])} · {credit}' if une else credit
    tete = """<!doctype html><meta charset="utf-8"><link href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,700;9..144,900&family=Inter:wght@500;600;700&display=swap" rel="stylesheet">
<style>*{box-sizing:border-box;margin:0;padding:0}
body{width:1080px;height:1350px;overflow:hidden;position:relative;display:flex;flex-direction:column;padding:44px 56px 0;font-family:Inter,sans-serif;color:#fff;background:#0f1624}
body>*{position:relative;flex:none}.fond{position:absolute;left:0;top:0;width:100%;background-position:center;background-size:cover}
.m{display:flex;align-items:center;height:72px;font:700 46px Fraunces,serif;text-shadow:0 2px 14px rgba(0,0,0,.6)}.m img{width:96px;height:96px;margin:-12px -14px -12px -26px}.m b{color:#ffd36b}
.m .d{margin-left:auto;font:600 30px Inter}
h1{font:900 64px/1.08 Fraunces,serif;letter-spacing:-.5px;text-shadow:0 3px 24px rgba(0,0,0,.55)}h1 em{font-style:normal;color:#ffd36b}
.pied{margin:auto 0 0;height:100px;display:flex;align-items:center;justify-content:space-between;border-top:2px solid rgba(255,255,255,.16);font:600 30px Inter}
.pied b{font:700 36px Fraunces,serif;color:#ffd36b}</style>"""
    marque = f'<div class="m"><img src="{logo}" alt=""><span>Scéna<b>rio</b></span><span class="d">{e(c["jour"])}</span></div>'
    pied = lambda g: f'<div class="pied">{g}<b>lesscenarios.fr</b></div>'

    def grande(x):
        return (f'<div style="flex:1;min-width:0;border-radius:32px;padding:26px 30px 26px;background:{_couleur(x["s"])};box-shadow:0 18px 40px rgba(0,0,0,.35)">'
                f'<div style="font:700 44px Inter">{e(x["nom"])}</div>'
                f'<div style="display:flex;align-items:center;justify-content:space-between;height:200px">'
                f'<span style="font:900 180px/1 Fraunces,serif;letter-spacing:-6px;white-space:nowrap;margin-left:-4px">{x["g"]}°</span>'
                f'<span style="font-size:96px;line-height:1">{x["i"]}</span></div>'
                f'<div data-fit style="font:600 36px Inter;white-space:nowrap;overflow:hidden">{e(x["t"])}</div></div>')

    colonnes = "".join(
        f'<div style="flex:1;min-width:0;padding:22px 26px 20px;{"border-left:2px solid #e3e8ef;" if n else ""}">'
        f'<div data-fit style="font:700 32px Inter;white-space:nowrap;overflow:hidden">{e(x["nom"])}</div>'
        f'<div style="display:flex;align-items:center;gap:14px;margin-top:4px"><span style="font-size:50px">{x["i"]}</span>'
        f'<span style="font:900 80px/1.15 Fraunces,serif;white-space:nowrap;color:{_couleur(x["s"])}">{x["g"]}°</span></div>'
        f'<div data-fit style="font:600 25px Inter;color:#5b6b7d;white-space:nowrap;overflow:hidden">{e(x["t"])}</div></div>'
        for n, x in enumerate(c["tuiles"][2:5]))
    domaines = f'<div style="display:flex;margin-top:20px;background:#fff;color:#16202e;border-radius:32px">{colonnes}</div>' if colonnes else ""
    echelle = (f'<div style="display:flex;align-items:center;gap:20px;margin:24px 0 26px;font:600 24px Inter;color:#b9c4d4;white-space:nowrap">'
               f'<span>−10° inquiétant</span><span style="flex:1;height:10px;border-radius:5px;background:linear-gradient(90deg,{",".join(COULEURS)})"></span>'
               f'<span>rassurant 35°</span></div>')
    # La photo prend toute la place que le reste laisse libre : aucun vide, quel que soit le nombre de domaines.
    un = (tete + f'<div class="fond" style="height:{820 if domaines else 940}px;background-image:linear-gradient(180deg,rgba(8,12,22,.66),rgba(8,12,22,.05) 22%,rgba(8,12,22,.28) 46%,rgba(15,22,36,.8) 68%,#0f1624),url({fond})"></div>'
          + marque
          + f'<div style="margin-top:auto"><p style="font:600 26px/1.35 Inter;color:#fff;text-wrap:balance;text-shadow:0 1px 4px #000,0 0 18px #000">{legende}</p>'
          f'<h1 style="margin:14px 0 0 -6px;font-size:132px;line-height:1.1;letter-spacing:-2px;white-space:nowrap">La météo <em>de l’actu</em></h1>'
          f'<p style="margin:2px 0 30px;font:600 40px Inter">Le monde va-t-il mieux aujourd’hui\u00a0?</p></div>'
          f'<div style="display:flex;gap:20px">{"".join(grande(x) for x in c["tuiles"][:2])}</div>'
          + domaines + echelle
          + f'<div class="pied" style="margin-top:0"><span>L’actu comprise en 1\u00a0seconde</span><b>lesscenarios.fr</b></div>')

    def ligne(t):
        col, fleche = ("#1f63c7", "▼") if t["sens"] == "off" else ("#c93a2e", "▲")
        source = f'<div style="font:500 24px Inter;color:#66758a;margin-top:6px">Photo\u00a0: {e(t["source"])}</div>' if t.get("photo") else ""
        return (f'<div style="display:flex;flex:1;min-height:0;max-height:320px;background:#fff;color:#16202e;border-radius:28px;overflow:hidden">'
                f'<div style="flex:none;width:14px;background:{col}"></div><div style="flex:none;width:240px;background:url({t.get("photo") or temps}) center/cover"></div>'
                f'<div style="flex:1;min-width:0;display:flex;flex-direction:column;justify-content:center;padding:0 24px">'
                f'<div data-fit style="max-height:141px;display:-webkit-box;-webkit-line-clamp:4;-webkit-box-orient:vertical;overflow:hidden;font:700 30px/1.25 Inter;text-wrap:pretty"><span style="color:{col}">{fleche}</span> {titre(t["titre"])}</div>'
                f'{source}</div></div>')

    deux = (tete + f'<div class="fond" style="height:330px;background-image:linear-gradient(180deg,rgba(8,12,22,.6),rgba(15,22,36,.45) 50%,#0f1624),url({temps})"></div>'
            + marque + '<h1 style="margin:30px 0 26px">Ce qui fait la météo aujourd’hui</h1>'
            + f'<div style="flex:1;min-height:0;display:flex;flex-direction:column;justify-content:center;gap:14px;margin-bottom:22px">{"".join(ligne(t) for t in c["titres"])}</div>'
            + pied("<span>La météo change chaque jour</span>"))
    trois = (tete + f'<div class="fond" style="height:100%;background-image:linear-gradient(180deg,rgba(8,12,22,.7),rgba(8,12,22,.42) 30%,rgba(8,12,22,.68) 55%,#0f1624 96%),url({temps})"></div>'
             + marque
             + '<div style="margin-top:auto;padding-bottom:104px"><h1 style="font-size:132px;line-height:1.1;letter-spacing:-2.5px;margin-left:-4px;white-space:nowrap">Rien n’est écrit<br><em>à l’avance.</em></h1>'
             '<p style="margin-top:40px;font:600 44px Inter">La suite, c’est à vous de l’écrire.</p></div>'
             + pied(f'<span style="font:500 24px Inter;color:#b9c4d4">Photo\u00a0: {e(auteur)} / Pexels</span>'))
    return un, deux, trois


# Réduit d'un point à la fois un texte trop long pour sa place (nom de domaine, titre d'actualité), sans jamais descendre sous 24 px.
AJUSTER = """() => document.querySelectorAll('[data-fit]').forEach(el => {
  let t = parseFloat(getComputedStyle(el).fontSize);
  while (t > 24 && (el.scrollWidth > el.clientWidth || el.scrollHeight > el.clientHeight + 1)) el.style.fontSize = --t + 'px';
})"""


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
            page.evaluate(AJUSTER)
            page.screenshot(path=str(sortie), type="jpeg", quality=90)
        navigateur.close()
    return sorties


def fiche(c: dict, jour: str) -> dict:
    """Ce que reseaux.py doit savoir pour publier les trois images : la date, le texte et les titres."""
    t = lambda g: f"{g}°".replace("-", "−")
    chiffres = ", ".join(f"{x['nom']} {t(x['g'])}" for x in c["tuiles"][:2])
    return {"date": jour, "titre": f"La météo de l’actu, {c['jour']}",
            "texte": f"{chiffres}. Le monde va-t-il mieux aujourd’hui\u00a0?\n\nRien n’est écrit à l’avance.",
            "titres": [x["titre"] for x in c["titres"]]}


def du_soir(maintenant: dt.datetime) -> bool:
    return reseaux.creneau_de(maintenant) == "soir"


def main(argv: list[str]) -> int:
    donnees = json.loads((ROOT / "data" / "actualite.json").read_text(encoding="utf-8"))
    jour = donnees["genere_le"]
    if "--refaire" not in argv:
        if not du_soir(reseaux.maintenant()):
            print("Images météo : seulement au passage du soir.")
            return 0
        if FICHE.exists() and json.loads(FICHE.read_text(encoding="utf-8")).get("date") == jour:
            print("Images météo du soir déjà faites.")
            return 0
    c = contenu(donnees, climat.charger())
    if not c or len(c["tuiles"]) < 2:
        print("Images météo : pas assez de matière aujourd'hui.")
        return 0
    with tempfile.TemporaryDirectory() as tmp:
        telecharger(c, Path(tmp))
        print(f"Photos de presse : {sum(1 for t in c['titres'] if t.get('photo'))} sur {len(c['titres'])}")
        faites = fabriquer(pages(c), jour)
    FICHE.write_text(json.dumps(fiche(c, jour), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    limite = (dt.date.fromisoformat(jour) - dt.timedelta(days=JOURS_GARDES)).isoformat()
    for f in DOSSIER.glob("*.jpg"):
        if f.name[:10] < limite:
            f.unlink()
    print("Images météo :", ", ".join(str(f.relative_to(ROOT)) for f in faites))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
