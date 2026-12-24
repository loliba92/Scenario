#!/usr/bin/env python3
"""Les images « La météo de l'actu » du jour (1080x1350), pour Instagram et Facebook : un carrousel de sept pages au plus.

1. l'accroche, la photo de la nouvelle qui pèse le plus (dans son cadre, sans texte dessus) et les températures (France, Monde, trois domaines) ;
2. une page par zone (France, Monde, puis les trois domaines qui pèsent le plus ce jour-là) : sa température, sa tendance et les
   nouvelles qui la font, inquiétantes et rassurantes. Une nouvelle n'apparaît qu'une fois ; une zone sans nouvelle propre n'a pas de page ;
   puis une page commune « Et aussi » pour les autres domaines (politique, culture, tech, sport…) : quatre nouvelles, toutes illustrées ;
3. la température des sept derniers jours : toute l'actualité, la France, le monde.

Chaque photo vient de la banque de photos libres, sinon de l'article, et son crédit ferme le texte de la publication (sans photo lisible : le titre seul).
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
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT / "scripts" / "edition")]

import banque_photos  # noqa: E402
import climat  # noqa: E402
import climat_page  # noqa: E402
import reseaux  # noqa: E402
from pictos_meteo import picto  # noqa: E402
from typo_fr import fr  # noqa: E402

DOSSIER = ROOT / "assets" / "social" / "meteo"
FICHE = ROOT / "data" / "meteo-pub.json"     # la publication du soir, lue par reseaux.py pour l'envoyer aux réseaux
JOURS_GARDES = 14
NOMS = {"international": "Monde"}
COULEURS = ["#3f4bb8", "#2f7fd6", "#5b6b7d", "#b8862f", "#d2483c"]     # dans l'ordre des temps : tempête → grand soleil
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]


PAR_SENS = 2                 # nouvelles inquiétantes, puis rassurantes, au plus sur chaque page
MIN_PAR_PAGE = 3             # en dessous, les nouvelles de la zone rejoignent la page commune « Et aussi »
MAX_PAR_PAGE = 4
CANDIDATES = 4               # nouvelles essayées pour chaque domaine de la page commune : seules celles qui ont une photo y entrent


def _photo_de_presse(it: dict) -> dict:
    """La photo de l'article de cette actualité et le média à créditer ({} sans photo)."""
    return {"image": reseaux.photo_grande(it["image"]), "source": it.get("image_source") or ""} if it.get("image") else {}


def telecharger(c: dict, dossier: Path) -> None:
    """Ajoute à chaque titre sa photo prête à intégrer (`photo`) ; une photo illisible ou trop petite est laissée de côté."""
    titres = [t for x in c["tuiles"] for t in x["titres"]] + c.get("autres", [])

    prises: set = set()
    for t in titres:             # d'abord la banque de photos libres, l'une après l'autre : jamais deux fois la même dans un carrousel
        libre = None if t.get("deces") else banque_photos.choisir(t["titre"], exclues=prises)
        if libre:
            prises.add(libre[0].name)
            t["photo"], t["source"] = _data(libre[0], "image/jpeg"), libre[1]

    def une(n):
        if titres[n].get("photo"):
            return
        f = reseaux.telecharger_photo(titres[n].get("image", ""), dossier / f"{n}.jpg")
        if f:
            titres[n]["photo"] = _data(f, "image/jpeg")
    with ThreadPoolExecutor(6) as fils:
        list(fils.map(une, range(len(titres))))


def _racines(titre: str) -> set[str]:
    return {m[:6] for m in re.findall(r"\w+", titre.lower()) if len(m) >= 5}


def _meme_affaire(a: str, b: str) -> bool:
    x, y = _racines(a), _racines(b)
    communs = len(x & y)
    return communs >= 2 or bool(communs) and min(len(x), len(y)) >= 2 and communs / min(len(x), len(y)) >= .5


# Ce qui ne fait pas la météo d'une zone : faits divers sordides, revues de presse et infographies (titres sans information propre).
ECARTES = re.compile(r"défenestr|bébé|fillette|infanticide|féminicide|\bviols?\b|infographie|selon un journal|revue de presse", re.I)


def _nouvelles(domaine: dict, par_id: dict, vus: list[dict]) -> list[dict]:
    """Les nouvelles d'une zone, sans celles déjà montrées (même fiche, ou même affaire sous un autre titre). Complète `vus`."""
    liste = []
    for sens in ("off", "on"):
        n = 0
        for ident, titre in domaine[sens]:
            if reseaux.a.sans_sujet(par_id.get(ident) or {}):
                continue
            deja = any(v["id"] == ident or _meme_affaire(v["titre"], titre) for v in vus)
            if n < PAR_SENS and not deja and not ECARTES.search(titre):
                n += 1
                nouvelle = {"id": ident, "sens": sens, "titre": titre, "deces": ident in par_id and reseaux.est_hommage(par_id[ident]),
                            **_photo_de_presse(par_id.get(ident, {}))}
                liste.append(nouvelle)
                vus.append(nouvelle)
    return liste


def _autres(donnees: dict, cles: list[str], noms: dict, vus: list[dict]) -> list[dict]:
    """Les nouvelles les plus importantes des dernières 24 heures de chaque domaine sans page à lui (culture, tech, sport…)."""
    liste = []
    for cle in cles:
        n = 0
        for it in sorted((i for i in climat.dernieres_24h(donnees) if i.get("domaine") == cle), key=lambda i: -(i.get("note") or 0)):
            titre = it.get("titre_court") or it.get("titre_fr") or it["titre"]
            if reseaux.a.sans_sujet(it) or ECARTES.search(titre) or any(v["id"] == it["id"] or _meme_affaire(v["titre"], titre) for v in vus):
                continue
            nouvelle = {"id": it["id"], "sens": None, "domaine": noms[cle], "titre": titre, "deces": reseaux.est_hommage(it), **_photo_de_presse(it)}
            liste.append(nouvelle)
            vus.append(nouvelle)
            n += 1
            if n == CANDIDATES:
                break
    return liste


def page_commune(c: dict) -> list[dict]:
    """« Et aussi » : quatre nouvelles au plus, toutes avec leur photo, un domaine après l'autre (demande du propriétaire, 24 décembre 2026 :
    pas de page presque vide, pas de carte sans image). Y entrent aussi les zones qui n'ont pas assez de nouvelles pour leur page."""
    par_domaine: dict[str, list] = {}
    for t in [{**t, "domaine": x["nom"], "sens": None} for x in c["tuiles"] if len(x["titres"]) < MIN_PAR_PAGE for t in x["titres"]] + c.get("autres", []):
        if t.get("photo"):
            par_domaine.setdefault(t["domaine"], []).append(t)
    tour = [t for rang in range(CANDIDATES) for liste in par_domaine.values() for t in liste[rang:rang + 1]][:MAX_PAR_PAGE]
    ordre = list(par_domaine)
    return sorted(tour, key=lambda t: ordre.index(t["domaine"])) if len(tour) > 1 else []


def _semaine(j: str, histo: dict, par_jour: dict) -> list[dict]:
    """Les températures des sept derniers jours : toute l'actualité, la France, le monde. Un jour sans mesure reste vide (None)."""
    fin = dt.date.fromisoformat(j)
    jours = [fin - dt.timedelta(days=n) for n in range(6, -1, -1)]
    general = {d: climat.temperature(x["score"]) for d, x in (histo.get("jours") or {}).items()}
    zones = [("Toute l'actualité", general)] + [(nom, {d: x[cle]["g"] for d, x in par_jour.items() if cle in x})
                                               for nom, cle in (("France", "france"), ("Monde", "international"))]
    return [{"nom": nom, "points": [(JOURS[d.weekday()], mesures.get(d.isoformat())) for d in jours]} for nom, mesures in zones]


def contenu(donnees: dict, histo: dict) -> dict | None:
    """Les chiffres et les titres du jour, les mêmes que sur le site. None s'il manque de la matière."""
    j = donnees["genere_le"]
    general = (histo.get("jours") or {}).get(j)
    par_jour = climat_page.donnees_domaines(donnees, nouvelles=12)
    domaines = par_jour.get(j) or {}
    if not general or "france" not in domaines or "international" not in domaines:
        return None
    noms = dict(climat_page.DOMAINES_METEO)
    par_id = {it["id"]: it for items in donnees["jours"].values() for it in items}
    vus: list[dict] = []
    d = dt.date.fromisoformat(j)
    tuiles = [{"nom": NOMS.get(c, noms[c]), **{k: domaines[c].get(k) for k in ("g", "i", "t", "s", "v")},
               "titres": _nouvelles(domaines[c], par_id, vus)} for c in climat_page.tuiles(domaines) if c in domaines]
    restants = [c for c, _ in climat_page.DOMAINES_METEO if NOMS.get(c, noms[c]) not in {x["nom"] for x in tuiles}]
    return {"jour": f"{JOURS[d.weekday()]} {'1er' if d.day == 1 else d.day} {MOIS[d.month - 1]}", "score": general["score"],
            "tuiles": tuiles, "autres": _autres(donnees, restants, noms, vus),
            "semaine": _semaine(j, histo, par_jour)}


def _data(chemin: Path, mime: str) -> str:
    return f"data:{mime};base64,{base64.b64encode(chemin.read_bytes()).decode()}"


def rang_du_temps(score: int) -> int:
    return next(i for i, m in enumerate(climat.METEO) if score < m[0])


def _couleur(score: int) -> str:
    return COULEURS[rang_du_temps(score)]


def _complete(semaine: list | None) -> bool:
    return bool(semaine) and all(sum(g is not None for _, g in z["points"]) >= 4 for z in semaine)


COURBES = (("#ffffff", 9, "Tout"), ("#3987e5", 6, "France"), ("#d95926", 6, "Monde"))       # toujours la même couleur pour la même zone


def semaine(zones: list[dict]) -> str:
    """« 7 jours d'actu » : un seul graphique, trois courbes (demande du propriétaire, 24 décembre 2026). Les trois cases du haut donnent
    la température du jour et servent de légende ; chaque courbe porte aussi son nom au bout."""
    degres = lambda n: f'{"−" if n < 0 else ""}{abs(n)}°'
    mesures = [g for z in zones for _, g in z["points"] if g is not None]
    bas, haut = min(min(mesures) // 5 * 5, 0), max(-(-max(mesures) // 5) * 5, 5)
    ensemble = [(g, jour) for jour, g in zones[0]["points"] if g is not None]
    froid, chaud = min(ensemble), max(ensemble)
    x, y = (lambda n: 112 + n * 117), (lambda g: 596 - (g - bas) / (haut - bas) * 550)

    cases = "".join(f'<div style="flex:1;background:#1b2538;border-radius:28px;padding:18px 26px"><div style="display:flex;align-items:center;gap:14px;font:700 32px Inter;'
                    f'white-space:nowrap"><i style="flex:none;width:30px;height:10px;border-radius:5px;background:{c}"></i>{html.escape(nom)}</div>'
                    f'<div style="font:700 72px/1.1 Fraunces;margin-top:4px">{degres(z["points"][-1][1]) if z["points"][-1][1] is not None else "–"}</div></div>'
                    for z, (c, _, _), nom in zip(zones, COURBES, ("Toute l’actu", "France", "Monde")))
    grille = "".join(f'<path d="M84 {y(g):.0f}H836" stroke="rgba(255,255,255,{".45" if g == 0 else ".13"})" stroke-width="2"/>'
                     f'<text x="66" y="{y(g) + 10:.0f}" text-anchor="end" font-size="28" fill="#b9c4d4">{degres(g)}</text>' for g in range(bas, haut + 1, 5))
    jours = "".join(f'<text x="{x(n)}" y="668" font-size="30" font-weight="{700 if n == 6 else 500}" fill="{"#fff" if n == 6 else "#b9c4d4"}">{"auj." if n == 6 else jour[:3] + "."}</text>'
                    for n, (jour, _) in enumerate(zones[0]["points"]))
    traces, bouts = "", []
    for z, (c, epais, nom) in reversed(list(zip(zones, COURBES))):          # l'ensemble se dessine en dernier : il reste au-dessus
        pts = [(x(n), y(g)) for n, (_, g) in enumerate(z["points"]) if g is not None]
        traces += (f'<polyline points="{" ".join(f"{a},{o:.0f}" for a, o in pts)}" fill="none" stroke="{c}" stroke-width="{epais}" stroke-linejoin="round" stroke-linecap="round"/>'
                   + "".join(f'<circle cx="{a}" cy="{o:.0f}" r="{epais + 4}" fill="{c}" stroke="#1b2538" stroke-width="4"/>' for a, o in pts))
        bouts.append([pts[-1][1], nom])
    bouts.sort()
    for a, o in zip(bouts, bouts[1:]):                  # deux noms ne se chevauchent jamais
        o[0] = max(o[0], a[0] + 36)
    noms = "".join(f'<text x="842" y="{o + 10:.0f}" text-anchor="start" font-size="30" font-weight="700" fill="#fff">{nom}</text>' for o, nom in bouts)
    return (f'<h1 style="margin-top:16px;font-size:88px">7 jours <em>d’actu</em></h1>'
            f'<p style="margin:8px 0 22px;font:600 34px/1.3 Inter">Le plus froid\u00a0: {froid[1]}, {degres(froid[0])}. Le plus doux\u00a0: {chaud[1]}, {degres(chaud[0])}.</p>'
            f'<div style="display:flex;gap:16px">{cases}</div>'
            f'<div style="flex:1;min-height:0;display:flex;align-items:center;background:#1b2538;border-radius:32px;margin:16px 0 22px">'
            f'<svg viewBox="0 0 968 690" width="968" height="690" font-family="Inter" text-anchor="middle">{grille}{jours}{traces}{noms}</svg></div>')


def pages(c: dict) -> list[str]:
    """Toutes les pages : même grille (marges de 56 px), même en-tête, même pied, titres alignés à gauche."""
    e = lambda t: html.escape(fr(str(t)))
    # Un titre d'actualité : apostrophes typographiques et mots composés gardés entiers (« États-Unis » ne se coupe pas).
    titre = lambda t: re.sub(r"(\w+(?:-\w+)+)", r'<span style="white-space:nowrap">\1</span>', e(str(t).replace("'", "’")))
    logo = _data(ROOT / "assets" / "logo.svg", "image/svg+xml")
    monde = sorted(c["tuiles"], key=lambda x: x["nom"] != "Monde")     # la une vient du monde, sinon de la France
    une = next((t for x in monde for t in x["titres"] if t.get("photo")), None)
    legende = titre(une["titre"]) if une else ""
    # Aucun texte sur une photo (demande du propriétaire, 24 décembre 2026) : la photo est dans son cadre, le texte sur fond uni.
    cadre = f"border-radius:28px;background:url({une['photo']}) 50% 35%/cover" if une else ""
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
                f'<div style="display:flex;align-items:center;justify-content:space-between;height:170px">'
                f'<span style="font:900 160px/1 Fraunces,serif;letter-spacing:-6px;white-space:nowrap;margin-left:-4px">{x["g"]}°</span>'
                f'{picto(rang_du_temps(x["s"]), 130)}</div>'
                f'<div data-fit style="font:600 36px Inter;white-space:nowrap;overflow:hidden">{e(x["t"])}</div></div>')

    colonnes = "".join(
        f'<div style="flex:1;min-width:0;padding:22px 26px 20px;{"border-left:2px solid #e3e8ef;" if n else ""}">'
        f'<div data-fit style="font:700 32px Inter;white-space:nowrap;overflow:hidden">{e(x["nom"])}</div>'
        f'<div style="display:flex;align-items:center;gap:14px;margin-top:4px">{picto(rang_du_temps(x["s"]), 66, "#8fa3b8", "#2f7fd6")}'
        f'<span style="font:900 80px/1.15 Fraunces,serif;white-space:nowrap;color:{_couleur(x["s"])}">{x["g"]}°</span></div>'
        f'<div data-fit style="font:600 25px Inter;color:#5b6b7d;white-space:nowrap;overflow:hidden">{e(x["t"])}</div></div>'
        for n, x in enumerate(c["tuiles"][2:5]))
    domaines = f'<div style="display:flex;margin-top:20px;background:#fff;color:#16202e;border-radius:32px">{colonnes}</div>' if colonnes else ""
    echelle = (f'<div style="display:flex;align-items:center;gap:20px;margin:24px 0 26px;font:600 24px Inter;color:#b9c4d4;white-space:nowrap">'
               f'<span>−10° inquiétant</span><span style="flex:1;height:10px;border-radius:5px;background:linear-gradient(90deg,{",".join(COULEURS)})"></span>'
               f'<span>rassurant 35°</span></div>')
    # La photo prend toute la place que le reste laisse libre : aucun vide, quel que soit le nombre de domaines.
    un = (tete + marque
          + f'<h1 style="margin:16px 0 0 -6px;font-size:132px;line-height:1.1;letter-spacing:-2px;white-space:nowrap">La météo <em>de l’actu</em></h1>'
          f'<p style="margin:0 0 24px;font:600 40px Inter">Le monde va-t-il mieux aujourd’hui\u00a0?</p>'
          f'<div style="flex:1;min-height:0;{cadre}"></div>'
          f'<p style="margin:12px 0 22px;font:600 32px/1.3 Inter;text-wrap:balance">{legende}</p>'
          f'<div style="display:flex;gap:20px">{"".join(grande(x) for x in c["tuiles"][:2])}</div>'
          + domaines + echelle
          + f'<div class="pied" style="margin-top:0"><span>L’actualité du jour, en France et dans le monde</span><b>lesscenarios.fr</b></div>')

    fleche = lambda t: "" if not t.get("sens") else ('<span style="color:#1f63c7">▼</span>' if t["sens"] == "off" else '<span style="color:#c93a2e">▲</span>')

    def carte(t, haut=208):                     # même hauteur sur toutes les pages : peu de nouvelles, elles restent en haut
        return (f'<div style="display:flex;flex:1;min-height:0;max-height:{haut}px;background:#fff;color:#16202e;border-radius:28px;overflow:hidden">'
                + (f'<div style="flex:none;width:280px;background:url({t["photo"]}) 50% 30%/cover"></div>' if t.get("photo") else "") +
                f'<div style="flex:1;min-width:0;display:flex;flex-direction:column;justify-content:center;padding:0 26px">'
                + (f'<div style="margin-bottom:6px;font:700 28px Inter;color:#66758a">{e(t["domaine"])}</div>' if t.get("domaine") else "") +
                f'<div data-fit style="max-height:{haut - 58 if t.get("domaine") else 196}px;overflow:hidden;font:700 {40 if t.get("domaine") else 44}px/1.2 Inter;text-wrap:pretty">{fleche(t)} {titre(t["titre"])}</div>'
                f'</div></div>')

    def tendance(x):
        if x.get("v") is None:
            return ""
        if not x["v"]:
            return " · comme hier"
        return f' · {"+" if x["v"] > 0 else "−"}{abs(x["v"])}° depuis hier'

    def zone(x):
        """Une page : la température sur un bandeau uni, puis les nouvelles, toutes au même format, chacune avec sa photo."""
        return (tete + marque
                + f'<div style="display:flex;align-items:center;gap:30px;margin-top:20px;padding:24px 34px;border-radius:32px;background:{_couleur(x["s"])}">'
                f'<div style="flex:1;min-width:0"><h1 data-fit style="font-size:72px;line-height:1.35;white-space:nowrap;overflow:hidden;text-shadow:none">{e(x["nom"])}</h1>'
                f'<div style="margin-top:10px;font:600 36px Inter;white-space:nowrap">{e(x["t"])}{e(tendance(x))}</div></div>'
                f'{picto(rang_du_temps(x["s"]), 124)}'
                f'<span style="font:900 150px/1 Fraunces,serif;letter-spacing:-5px;white-space:nowrap">{x["g"]}°</span></div>'
                + f'<div style="flex:1;min-height:0;display:flex;flex-direction:column;gap:16px;margin:20px 0 20px">{"".join(carte(t) for t in x["titres"][:MAX_PAR_PAGE])}</div>'
                + pied('<span style="font:600 27px Inter"><span style="color:#7fb2ff">▼</span> inquiète &nbsp; <span style="color:#ff8577">▲</span> rassure</span>').replace('class="pied"', 'class="pied" style="margin-top:0"'))

    communes = page_commune(c)

    def autres():
        """Les domaines qui n'ont pas leur page : une nouvelle chacun, sur une seule page."""
        noms = " · ".join(dict.fromkeys(t["domaine"] for t in communes))
        return (tete + marque
                + f'<div style="margin-top:20px;padding:24px 34px;border-radius:32px;background:#5b6b7d"><h1 style="font-size:72px;line-height:1.35;text-shadow:none">Et aussi</h1>'
                f'<div style="margin-top:10px;font:600 36px Inter">{e(noms)}</div></div>'
                f'<div style="flex:1;min-height:0;display:flex;flex-direction:column;gap:16px;margin:20px 0 20px">{"".join(carte(t) for t in communes)}</div>'
                + pied('<span></span>').replace('class="pied"', 'class="pied" style="margin-top:0"'))

    zones = [zone(x) for x in c["tuiles"] if len(x["titres"]) >= MIN_PAR_PAGE] + ([autres()] if communes else [])
    return [un, *zones] + ([tete + marque + semaine(c["semaine"]) + pied("<span>Rien n’est écrit à l’avance.</span>").replace('class="pied"', 'class="pied" style="margin-top:0"')]
                           if _complete(c.get("semaine")) else [])


# Réduit d'un point à la fois un texte trop long pour sa place (nom de domaine, titre d'actualité), sans jamais descendre sous 24 px.
AJUSTER = """() => document.querySelectorAll('[data-fit]').forEach(el => {
  let t = parseFloat(getComputedStyle(el).fontSize);
  while (t > 24 && (el.scrollWidth > el.clientWidth || el.scrollHeight > el.clientHeight + 1)) el.style.fontSize = --t + 'px';
})"""


def fabriquer(contenus: list[str], jour: str) -> list[Path]:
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


def credits(c: dict) -> str:
    """Les auteurs des photos montrées. Jamais sur les images : cette ligne ferme le texte de la publication (envoi_buffer.py)."""
    montrees = [t for x in c["tuiles"] if len(x["titres"]) >= MIN_PAR_PAGE for t in x["titres"][:MAX_PAR_PAGE]] + page_commune(c)
    noms = dict.fromkeys(t["source"] for t in montrees if t.get("photo") and t.get("source"))
    return ", ".join(sorted(noms, key=lambda n: " / CC " not in n))        # licence qui exige la mention : en tête, jamais coupée


def fiche(c: dict, jour: str, images: int) -> dict:
    """Ce que reseaux.py doit savoir pour publier les images : la date, leur nombre, le texte et les titres."""
    t = lambda g: f"{g}°".replace("-", "−")
    chiffres = ", ".join(f"{x['nom']} {t(x['g'])}" for x in c["tuiles"][:2])
    return {"date": jour, "images": images, "titre": f"La météo de l’actu, {c['jour']}",
            "texte": f"{chiffres}. Le monde va-t-il mieux aujourd’hui\u00a0?\n\nRien n’est écrit à l’avance.",
            "credit": credits(c), "titres": [t["titre"] for x in c["tuiles"] for t in x["titres"]]}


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
        print(f"Photos de presse : {sum(1 for x in c['tuiles'] for t in x['titres'] if t.get('photo'))} sur {sum(len(x['titres']) for x in c['tuiles'])}")
        faites = fabriquer(pages(c), jour)
    FICHE.write_text(json.dumps(fiche(c, jour, len(faites)), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    limite = (dt.date.fromisoformat(jour) - dt.timedelta(days=JOURS_GARDES)).isoformat()
    for f in DOSSIER.glob("*.jpg"):
        if f.name[:10] < limite:
            f.unlink()
    print("Images météo :", ", ".join(str(f.relative_to(ROOT)) for f in faites))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
