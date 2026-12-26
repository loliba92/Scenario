#!/usr/bin/env python3
"""Les images « La météo de l'actu » du jour (1080x1350), pour Instagram et Facebook : un carrousel de sept pages au plus.

1. l'accroche, la photo de la nouvelle qui pèse le plus (dans son cadre, sans texte dessus) et les notes sur 10 (France, Monde, trois domaines) ;
2. une page par zone (France, Monde, puis les trois domaines qui pèsent le plus ce jour-là) : sa note, sa tendance et les
   nouvelles qui la font, inquiétantes et rassurantes. Une nouvelle n'apparaît qu'une fois ; une zone sans nouvelle propre n'a pas de page ;
   puis une page commune « Et aussi » pour les autres domaines (politique, culture, tech, sport…) : quatre nouvelles, toutes illustrées ;
3. la note des sept derniers jours : toute l'actualité, la France, le monde.

Chaque photo vient de la banque de photos libres, sinon de l'article, et son crédit ferme le texte de la publication (sans photo lisible : le titre seul).
Fabriquées une fois par jour, au passage du soir, dans assets/social/meteo/ ; les 14 derniers jours sont gardés.
Le script ne publie rien lui-même : reseaux.py les ajoute au flux, sauf le dimanche (carrousel de la semaine).

Usage : python3 scripts/social/generate_meteo_pub.py [--refaire]
"""
import base64
import copy
import datetime as dt
import html
import json
import re
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REGLE = "Les nouvelles du jour, notées sur 10. Sous 5, elles inquiètent\u00a0; au-dessus, elles rassurent."      # la même phrase sur les images et dans les textes
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT / "scripts" / "edition")]

import banque_photos  # noqa: E402
import climat  # noqa: E402
import climat_page  # noqa: E402
import ondes  # noqa: E402
import reseaux  # noqa: E402
from pictos_meteo import picto  # noqa: E402
from typo_fr import fr  # noqa: E402

DOSSIER = ROOT / "assets" / "social" / "meteo"
FICHE = ROOT / "data" / "meteo-pub.json"     # la publication du soir, lue par reseaux.py pour l'envoyer aux réseaux
NOMS = {"international": "Monde"}
COULEURS = ["#3f4bb8", "#2f7fd6", "#5b6b7d", "#b8862f", "#d9771f"]     # dans l'ordre des temps : tempête → grand soleil
JOURS = ondes.JOURS
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]


NOTE_MIN = 3                 # une nouvelle secondaire (note 1 ou 2) n'est jamais montrée : mieux vaut une page de moins
PAR_SENS = 2                 # nouvelles inquiétantes, puis rassurantes, au plus sur chaque page
MIN_PAR_PAGE = 3             # en dessous, les nouvelles de la zone rejoignent la page commune « Et aussi »
MAX_PAR_PAGE = 4
RESERVE = 8                  # nouvelles françaises de réserve, pour que la page France en ait toujours quatre
MEDIAS_RESERVE = 3           # page Monde : une nouvelle de réserve est reprise par trois médias au moins
CANDIDATES = 4               # nouvelles essayées pour chaque domaine de la page commune : seules celles qui ont une photo y entrent


def _photo_de_presse(it: dict) -> dict:
    """La photo de l'article de cette actualité et le média à créditer ({} sans photo)."""
    return {"image": reseaux.photo_grande(it["image"]), "source": it.get("image_source") or ""} if it.get("image") else {}


def telecharger(c: dict, dossier: Path) -> None:
    """Ajoute à chaque titre sa photo prête à intégrer (`photo`) ; une photo illisible ou trop petite est laissée de côté."""
    titres = [t for x in c["tuiles"] for t in x["titres"] + x.get("reserve", [])] + c.get("autres", [])

    prises: set = set()
    for t in titres:             # d'abord la banque de photos libres, l'une après l'autre : jamais deux fois la même dans un carrousel
        libre = None if t.get("deces") else banque_photos.choisir(t["titre"], exclues=prises)
        if libre:
            prises.add(libre[0].name)
            t["photo"], t["source"] = _data(libre[0], "image/jpeg"), libre[1]

    vues: set = set()             # la photo d'un article partagée par deux nouvelles ne sert qu'à la première
    for t in titres:
        if not t.get("photo") and t.get("image"):
            t["image"] = "" if t["image"] in vues else t["image"]
            vues.add(t["image"])

    def une(n):
        if titres[n].get("photo"):
            return
        f = reseaux.telecharger_photo(titres[n].get("image", ""), dossier / f"{n}.jpg")
        if f and reseaux.photo_refusee(titres[n].get("fiche") or {})(f):      # titre ou logo d'un média, ou scène dure pour une nouvelle rassurante
            f = None
        if not f and titres[n].get("fiche"):          # photo refusée : celle d'un autre article du même sujet, comme pour le Reel
            it = copy.deepcopy(titres[n]["fiche"])
            f = reseaux.meilleure_photo(it, dossier / f"{n}-autre.photo", prises=prises)
            titres[n]["source"] = it.get("image_source") or titres[n].get("source", "")
        if f:
            titres[n]["photo"] = _data(f, "image/jpeg")
    with ThreadPoolExecutor(6) as fils:
        list(fils.map(une, range(len(titres))))
    for x in c["tuiles"]:                   # chaque page est complétée à quatre : les nouvelles illustrées d'abord
        if x.get("reserve"):
            x["titres"] = sorted(sorted(x["titres"] + x.pop("reserve"), key=lambda t: not t.get("photo"))[:MAX_PAR_PAGE], key=lambda t: t["sens"] == "on")
    for x in c["tuiles"]:                   # jamais de carte sans photo (propriétaire, 26 décembre 2026) : la réserve a pris la place ; sinon, page « Et aussi »
        x["titres"] = [t for t in x["titres"] if t.get("photo")]


# Ce qui ne fait pas la météo d'une zone : faits divers sordides, revues de presse et infographies (titres sans information propre).
ECARTES = re.compile(r"défenestr|bébé|fillette|infanticide|féminicide|\bviols?\b|infographie|selon un journal|revue de presse", re.I)


def deja_publiees(donnees: dict) -> list[dict]:
    """Ce que les réseaux ont déjà vu depuis trois jours : carrousels précédents, actualités, édition et articles, et les actualités qui
    partiront ce soir. Le carrousel et le Reel n'y reviennent pas (demande du propriétaire, 25 décembre 2026)."""
    jour = donnees["genere_le"]
    debut = (dt.date.fromisoformat(jour) - dt.timedelta(days=reseaux.JOURS_MEMOIRE - 1)).isoformat()
    etat = reseaux.charger_etat()
    parties = [{"id": n["id"], "titre": n["titre"]} for n in etat.values() if n.get("titre") and n.get("jour", "") >= debut
               and not n["id"].startswith(("meteo-", "carrousel"))]
    ce_soir = [{"id": it["id"], "titre": climat.titre_lisible(it)} for it in reseaux.retenues(donnees, etat, jour, "soir")]
    vus = reseaux.nouvelles_meteo(debut, sauf=jour) + parties + ce_soir
    principale = reseaux.fiche_principale(donnees)
    par_titre = {t: it["id"] for items in donnees["jours"].values() for it in items for t in (it.get("titre_fr"), climat.titre_lisible(it)) if t}
    for v in vus:                # la même affaire, même regroupée depuis sous une autre fiche et un autre titre (Kiev, 25 décembre 2026)
        v["id"] = principale.get(v["id"] or par_titre.get(v["titre"], ""), v["id"])
    return vus


def _connue(ident: str, titre: str, vus: list[dict]) -> bool:
    return any(v["id"] == ident or reseaux.meme_affaire(v["titre"], titre) for v in vus)


def _nouvelles(domaine: dict, par_id: dict, vus: list[dict]) -> list[dict]:
    """Les nouvelles d'une zone, sans celles déjà montrées (même fiche, ou même affaire sous un autre titre). Complète `vus`."""
    liste = []
    for sens in ("off", "on"):
        n = 0
        for ident, titre in domaine[sens]:
            if reseaux.a.sans_sujet(par_id.get(ident) or {}) or ident in par_id and (par_id[ident].get("note") or 0) < NOTE_MIN:
                continue
            deja = _connue(ident, titre, vus)
            if n < PAR_SENS and not deja and not ECARTES.search(titre):
                n += 1
                nouvelle = {"id": ident, "sens": sens, "titre": titre, "deces": ident in par_id and reseaux.est_hommage(par_id[ident]),
                            "fiche": par_id.get(ident), **_photo_de_presse(par_id.get(ident, {}))}
                liste.append(nouvelle)
                vus.append(nouvelle)
    return liste


def reserve(domaine: dict, par_id: dict, vus: list[dict], medias_min: int = 0) -> list[dict]:
    """La France a toujours sa page de quatre nouvelles (demande du propriétaire, 25 décembre 2026 : elle manquait au carrousel, ses grandes
    nouvelles étant déjà parues). Voici de quoi la compléter : ses autres nouvelles, même secondaires, jamais déjà montrées, les plus
    importantes puis les plus reprises d'abord. `telecharger` y puise jusqu'à MAX_PAR_PAGE. Le Monde en a une aussi (26 décembre 2026 : une
    nouvelle sans photo n'avait pas de remplaçante), mais seulement avec des nouvelles reprises par plusieurs médias (`medias_min`)."""
    poids = lambda x: (-(par_id[x[1]].get("note") or 0), -len(par_id[x[1]].get("medias") or []))
    liste = []
    for sens, ident, titre in sorted(((s, i, t) for s in ("off", "on") for i, t in domaine[s] if i in par_id), key=poids):
        if len(liste) < RESERVE and len(par_id[ident].get("medias") or []) >= medias_min and not reseaux.a.sans_sujet(par_id[ident]) and not ECARTES.search(titre) and not _connue(ident, titre, vus):
            liste.append({"id": ident, "sens": sens, "titre": titre, "deces": reseaux.est_hommage(par_id[ident]), "fiche": par_id[ident], **_photo_de_presse(par_id[ident])})
            vus.append(liste[-1])
    return liste


def _autres(donnees: dict, cles: list[str], noms: dict, vus: list[dict]) -> list[dict]:
    """Les nouvelles les plus importantes des dernières 24 heures de chaque domaine sans page à lui (culture, tech, sport…)."""
    liste = []
    for cle in cles:
        n = 0
        for it in sorted((i for i in climat.dernieres_24h(donnees) if i.get("domaine") == cle), key=lambda i: -(i.get("note") or 0)):
            titre = climat.titre_lisible(it)
            if (it.get("note") or 0) < NOTE_MIN or reseaux.a.sans_sujet(it) or ECARTES.search(titre) or _connue(it["id"], titre, vus):
                continue
            nouvelle = {"id": it["id"], "sens": None, "domaine": noms[cle], "titre": titre, "deces": reseaux.est_hommage(it), "fiche": it, **_photo_de_presse(it)}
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
    for t in [{**t, "domaine": x["nom"]} for x in c["tuiles"] if len(x["titres"]) < MIN_PAR_PAGE for t in x["titres"]] + c.get("autres", []):
        if t.get("photo"):
            par_domaine.setdefault(t["domaine"], []).append(t)
    tour = [t for rang in range(CANDIDATES) for liste in par_domaine.values() for t in liste[rang:rang + 1]][:MAX_PAR_PAGE]
    ordre = list(par_domaine)
    return sorted(tour, key=lambda t: ordre.index(t["domaine"])) if len(tour) >= MIN_PAR_PAGE else []


def contenu(donnees: dict, histo: dict) -> dict | None:
    """Les chiffres et les titres du jour, les mêmes que sur le site. None s'il manque de la matière."""
    j = donnees["genere_le"]
    general = (histo.get("jours") or {}).get(j)
    par_jour = climat_page.donnees_domaines(donnees, nouvelles=60)
    domaines = par_jour.get(j) or {}
    if not general or "france" not in domaines or "international" not in domaines:
        return None
    noms = dict(climat_page.DOMAINES_METEO)
    par_id = {it["id"]: it for items in donnees["jours"].values() for it in items}
    vus: list[dict] = deja_publiees(donnees)
    d = dt.date.fromisoformat(j)
    tuiles = [{"nom": NOMS.get(c, noms[c]), **{k: domaines[c].get(k) for k in ("g", "i", "t", "s", "v")},
               "titres": _nouvelles(domaines[c], par_id, vus)} for c in climat_page.tuiles(domaines) if c in domaines]
    france = next(x for x in tuiles if x["nom"] == noms["france"])
    france["reserve"] = reserve(domaines["france"], par_id, vus)
    for c, x in zip([c for c in climat_page.tuiles(domaines) if c in domaines], tuiles):
        if c == "international":
            x["reserve"] = reserve(domaines[c], par_id, vus, medias_min=MEDIAS_RESERVE)
    restants = [c for c, _ in climat_page.DOMAINES_METEO if NOMS.get(c, noms[c]) not in {x["nom"] for x in tuiles}]
    return {"jour": f"{JOURS[d.weekday()]} {'1er' if d.day == 1 else d.day} {MOIS[d.month - 1]}", "score": general["score"], "raison": climat.raison(general),
            "tuiles": tuiles, "autres": _autres(donnees, restants, noms, vus),
            "semaine": ondes.zones(j, histo, par_jour)}


def _data(chemin: Path, mime: str) -> str:
    return f"data:{mime};base64,{base64.b64encode(chemin.read_bytes()).decode()}"


def rang_du_temps(score: int) -> int:
    return next(i for i, m in enumerate(climat.METEO) if score < m[0])


def _couleur(score: int) -> str:
    return COULEURS[rang_du_temps(score)]


def semaine(zones: list[dict]) -> str:
    """« 7 jours d'actu » : le graphique commun avec la page Climat (ondes.py) ; les trois notes du haut servent de légende."""
    aujourdhui = "".join(f'<div style="flex:1"><div style="font:700 104px/1 Fraunces">{climat.note(z["points"][-1][1])}<span style="font:600 34px Inter;opacity:.7">/10</span></div>'
                         f'<div style="display:flex;align-items:center;gap:14px;font:600 32px Inter;white-space:nowrap;margin-top:8px">'
                         f'<i style="flex:none;width:34px;height:10px;border-radius:5px;background:{c}"></i>{nom}</div></div>' for z, (c, nom, _) in zip(zones, ondes.COURBES))
    return (f'<h1 style="margin:28px 0 44px;font-size:104px">7 jours <em>d’actu</em></h1>'
            f'<div style="display:flex">{aujourdhui}</div>'
            f'<div style="flex:1;min-height:0;display:flex;align-items:flex-end;margin:0 -56px 24px">{ondes.dessin(zones, hauteur=640)}</div>')


def legende_meteo() -> str:
    """La légende, en une ligne au bas des cartes : les cinq temps, leur nom et leurs notes, mêmes mots que sur le site (demande du
    propriétaire, 25 décembre 2026 : plus de carte d'explication à part)."""
    cases = "".join(
        f'<div style="flex:1;display:flex;align-items:center;justify-content:center;gap:10px">{picto(n, 54)}'
        f'<span style="font:700 23px/1.2 Inter;white-space:nowrap">{nom}<br><span style="font-weight:600;color:#b9c4d4">{plage}</span></span></div>'
        for n, (nom, plage) in enumerate(climat_page.ECHELLE))
    return f'<div class="legende" style="display:flex;gap:6px;margin:0 -14px;height:92px;align-items:center">{cases}</div>'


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
                f'<span style="font:900 160px/1 Fraunces,serif;letter-spacing:-6px;white-space:nowrap;margin-left:-4px">{x["g"]}<span style="font:600 44px Inter;letter-spacing:0;opacity:.8">/10</span></span>'
                f'{picto(rang_du_temps(x["s"]), 130)}</div></div>')

    colonnes = "".join(
        f'<div style="flex:1;min-width:0;padding:22px 26px 20px;{"border-left:2px solid #e3e8ef;" if n else ""}">'
        f'<div data-fit style="font:700 32px Inter;white-space:nowrap;overflow:hidden">{e(x["nom"])}</div>'
        f'<div style="display:flex;align-items:center;gap:14px;margin-top:4px">{picto(rang_du_temps(x["s"]), 66, "#8fa3b8", "#2f7fd6")}'
        f'<span style="font:900 80px/1.15 Fraunces,serif;white-space:nowrap;color:{_couleur(x["s"])}">{x["g"]}<span style="font:600 26px Inter;color:#5b6b7d">/10</span></span></div></div>'
        for n, x in enumerate(c["tuiles"][2:5]))
    domaines = f'<div style="display:flex;margin-top:20px;background:#fff;color:#16202e;border-radius:32px">{colonnes}</div>' if colonnes else ""
    # La photo prend toute la place que le reste laisse libre : aucun vide, quel que soit le nombre de domaines.
    un = (tete + marque
          + f'<h1 style="margin:16px 0 0 -6px;font-size:132px;line-height:1.1;letter-spacing:-2px;white-space:nowrap">La météo <em>de l’actu</em></h1>'
          f'<p style="margin:0 0 24px;font:600 40px Inter">Le monde va-t-il mieux aujourd’hui\u00a0?</p>'
          f'<div style="flex:1;min-height:0;{cadre}"></div>'
          f'<p style="margin:12px 0 22px;font:600 32px/1.3 Inter;text-wrap:balance">{legende}</p>'
          f'<div style="display:flex;gap:20px">{"".join(grande(x) for x in c["tuiles"][:2])}</div>'
          + domaines + '<div style="height:12px"></div>' + legende_meteo()
          + f'<div class="pied" style="margin-top:0"><span>{e(c["raison"])}</span><b>lesscenarios.fr</b></div>')

    def temps(t):               # l'icône de la nouvelle, en bas de sa photo comme sur le site (25 décembre 2026 : les triangles ne disaient rien)
        n = climat.note_montree(t.get("fiche") or {}, t.get("sens"))
        return "" if n is None else (f'<span style="position:absolute;left:12px;bottom:12px;padding:6px 10px;border-radius:16px;background:rgba(10,9,7,.74)">'
                                     f'{picto(rang_du_temps(n * 10), 62)}</span>')

    def carte(t, haut=208):                     # même hauteur sur toutes les pages : peu de nouvelles, elles restent en haut
        return (f'<div style="display:flex;flex:1;min-height:0;max-height:{haut}px;background:#fff;color:#16202e;border-radius:28px;overflow:hidden">'
                + (f'<div style="position:relative;flex:none;width:280px;background:url({t["photo"]}) 50% 30%/cover">{temps(t)}</div>' if t.get("photo") else
                   f'<div style="position:relative;flex:none;width:110px">{temps(t)}</div>' if temps(t) else "") +
                f'<div style="flex:1;min-width:0;display:flex;flex-direction:column;justify-content:center;padding:0 26px">'
                + (f'<div style="margin-bottom:6px;font:700 28px Inter;color:#66758a">{e(t["domaine"])}</div>' if t.get("domaine") else "") +
                f'<div data-fit style="max-height:{haut - 58 if t.get("domaine") else 168}px;overflow:hidden;font:700 {40 if t.get("domaine") else 44}px/1.2 Inter;text-wrap:pretty">{titre(t["titre"])}</div>'
                f'</div></div>')

    def tendance(x):
        if not x.get("v"):                      # moins d'un point d'écart : rien à conclure
            return ""
        return f'{"+" if x["v"] > 0 else "−"}{abs(x["v"])} depuis hier'

    def zone(x):
        """Une page : la note sur un bandeau uni, puis les nouvelles, toutes au même format, chacune avec sa photo."""
        sous = " · ".join(filter(None, (x["t"], tendance(x))))
        return (tete + marque
                + f'<div style="display:flex;align-items:center;gap:30px;min-height:190px;margin-top:20px;padding:24px 34px;border-radius:32px;background:{_couleur(x["s"])}">'
                f'<div style="flex:1;min-width:0"><h1 data-fit style="font-size:72px;line-height:1.35;white-space:nowrap;overflow:hidden;text-shadow:none">{e(x["nom"])}</h1>'
                + (f'<div style="margin-top:10px;font:600 36px Inter;white-space:nowrap">{e(sous)}</div>' if sous else "") + '</div>'
                f'{picto(rang_du_temps(x["s"]), 124)}'
                f'<span style="font:900 150px/1 Fraunces,serif;letter-spacing:-5px;white-space:nowrap">{x["g"]}<span style="font:600 42px Inter;letter-spacing:0;opacity:.8">/10</span></span></div>'
                + f'<div style="flex:1;min-height:0;display:flex;flex-direction:column;gap:16px;margin:20px 0 20px">{"".join(carte(t) for t in x["titres"][:MAX_PAR_PAGE])}</div>'
                + legende_meteo() + pied("<span></span>").replace('class="pied"', 'class="pied" style="margin-top:0"'))

    communes = page_commune(c)

    def autres():
        """Les domaines qui n'ont pas leur page : une nouvelle chacun, sur une seule page."""
        noms = " · ".join(dict.fromkeys(t["domaine"] for t in communes))
        return (tete + marque
                + f'<div style="margin-top:20px;padding:24px 34px;border-radius:32px;background:#5b6b7d"><h1 style="font-size:72px;line-height:1.35;text-shadow:none">Et aussi</h1>'
                f'<div style="margin-top:10px;font:600 36px Inter">{e(noms)}</div></div>'
                f'<div style="flex:1;min-height:0;display:flex;flex-direction:column;gap:16px;margin:20px 0 20px">{"".join(carte(t) for t in communes)}</div>'
                + legende_meteo() + pied("<span></span>").replace('class="pied"', 'class="pied" style="margin-top:0"'))

    zones = [zone(x) for x in c["tuiles"] if len(x["titres"]) >= MIN_PAR_PAGE] + ([autres()] if communes else [])
    return [un, *zones] + ([tete + marque + semaine(c["semaine"]) + pied("<span>Rien n’est écrit à l’avance.</span>").replace('class="pied"', 'class="pied" style="margin-top:0"')]
                           if ondes.complete(c.get("semaine")) else [])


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
    chiffres = ", ".join(f"{x['nom']} {x['g']}/10" for x in c["tuiles"][:2])
    return {"date": jour, "images": images, "titre": f"La météo de l’actu, {c['jour']}",
            "texte": f"{chiffres}. Le monde va-t-il mieux aujourd’hui\u00a0?\n\n{c['raison']}\n\n{REGLE}\n\nRien n’est écrit à l’avance.",
            "credit": credits(c), "titres": [t["titre"] for x in c["tuiles"] for t in x["titres"]] + [t["titre"] for t in page_commune(c)],
            "precedentes": reseaux.nouvelles_meteo((dt.date.fromisoformat(jour) - dt.timedelta(days=reseaux.JOURS_MEMOIRE)).isoformat(), sauf=jour)}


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
    print("Images météo :", ", ".join(str(f.relative_to(ROOT)) for f in faites))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
