#!/usr/bin/env python3
"""Les images « La météo de l'actu » du jour (1080x1350), pour Instagram, Facebook et Threads : un carrousel de dix pages au plus, dans l'esprit
du Reel (demande du propriétaire, 26 décembre 2026).

1. la couverture : la première nouvelle de France, sa photo en grand, et les deux notes sur 10 (France, Monde) ;
2. une photo en grand par nouvelle, avec sa zone, son temps en un mot et un très gros titre : quatre pour la France (couverture comprise), quatre
   pour le Monde, puis les autres domaines s'il reste de la place. Une zone finit sur une nouvelle rassurante, s'il y en a une ;
3. la note des sept derniers jours (toute l'actualité, la France, le monde), la légende et l'invitation à suivre le compte.

Chaque photo vient de la banque de photos libres, sinon de l'article, et son crédit ferme le texte de la publication. Sans photo nette : pas de page.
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
import point_focal  # noqa: E402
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
AGRANDI_MAX, AGRANDI_COUVERTURE = 2.6, 2.3      # au-delà, la photo devient molle en plein écran ; la couverture, seule image vue dans la grille du profil, est plus exigeante
MEDIAS_COUVERTURE = 3        # la nouvelle de couverture est reprise par trois médias au moins
CLARTE_MOYENNE = 45          # sur 255 : en dessous, une photo plein écran ne montre plus rien sous le titre
MAX_PAR_ZONE = 4             # France, puis Monde : quatre nouvelles chacune au plus
MAX_NOUVELLES = 8            # avec la couverture et la semaine : dix images, le maximum d'Instagram
RESERVE = 8                  # nouvelles françaises de réserve, pour que la page France en ait toujours quatre
MEDIAS_RESERVE = 3           # page Monde : une nouvelle de réserve est reprise par trois médias au moins
CANDIDATES = 4               # nouvelles essayées pour chaque autre domaine, quand la France et le Monde laissent de la place


def _photo_de_presse(it: dict) -> dict:
    """La photo de l'article de cette actualité et le média à créditer ({} sans photo)."""
    return {"image": reseaux.photo_grande(it["image"]), "source": it.get("image_source") or ""} if it.get("image") else {}


def _agrandi(im) -> float:
    """De combien la photo est agrandie pour remplir l'image (1080 x 1350)."""
    return max(1080 / im.size[0], 1350 / im.size[1])


def en_grand(photo: Path, adresse: str) -> bool:
    """La photo tient-elle sur toute l'image ? Ni logo de journal incrusté (The Guardian), ni floue, ni trop sombre : le texte et son voile
    occupent déjà le bas (incendie de nuit au Brésil, 26 décembre 2026)."""
    if "overlay" in adresse or reseaux.floue(photo) or reseaux.trop_sombre(photo):
        return False
    from PIL import Image, ImageStat
    with Image.open(photo) as im:
        if _agrandi(im) > AGRANDI_MAX:
            return False
        return ImageStat.Stat(im.convert("L")).mean[0] >= CLARTE_MOYENNE


def telecharger(c: dict, dossier: Path) -> None:
    """Ajoute à chaque titre sa photo prête à intégrer (`photo`) ; une photo illisible ou trop petite est laissée de côté."""
    titres = [t for x in c["tuiles"] for t in x["titres"] + x.get("reserve", [])] + c.get("autres", [])

    prises: set = set()
    for t in titres:             # d'abord la banque de photos libres, l'une après l'autre : jamais deux fois la même dans un carrousel
        libre = None if t.get("deces") else banque_photos.choisir(t["titre"], exclues=prises)
        if libre:
            prises.add(libre[0].name)
            t["banque"] = True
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
        if f and not en_grand(f, titres[n]["image"]):
            f = None
        if f and reseaux.photo_refusee(titres[n].get("fiche") or {})(f):      # titre ou logo d'un média, ou scène dure pour une nouvelle rassurante
            f = None
        if not f and titres[n].get("fiche"):          # photo refusée : celle d'un autre article du même sujet, comme pour le Reel
            it = copy.deepcopy(titres[n]["fiche"])
            f = reseaux.meilleure_photo(it, dossier / f"{n}-autre.photo", prises=prises)
            titres[n]["source"] = it.get("image_source") or titres[n].get("source", "")
            if f and not en_grand(f, it.get("image") or ""):          # rien de mieux ailleurs : une autre nouvelle prendra la place
                f = None
        if f:
            titres[n]["photo"] = _data(f, "image/jpeg")
            titres[n]["focus"] = reseaux.point_focal_de(titres[n].get("fiche") or {}) if not f.name.endswith("-autre.photo") else None
    with ThreadPoolExecutor(6) as fils:
        list(fils.map(une, range(len(titres))))
    for x in c["tuiles"]:                   # chaque page est complétée à quatre : les nouvelles illustrées d'abord
        if x.get("reserve"):
            x["titres"] = completer(x["titres"] + x.pop("reserve"))
    for x in c["tuiles"]:                   # jamais de carte sans photo (propriétaire, 26 décembre 2026) : la réserve a pris la place
        x["titres"] = [t for t in x["titres"] if t.get("photo")]


# Un crime ou une disparition : le plus repris suffit par zone, sinon le compte ressemble à une page de faits divers (agent réseaux sociaux, 26 décembre 2026).
FAITS_DIVERS = re.compile(r"fusillade|interpell|dispar(?:u|ition)|meurtr(?:e|ier)\b|assassin|poignard|homicide|braquage|cambriol|garde à vue|féminicide|agress|écrou|retrouvée? morte?", re.I)
# Un souhait n'est pas une bonne nouvelle acquise : la place rassurante va à un fait.
VOEU = re.compile(r"\b(?:appelle|exhorte|demande|réclame|souhaite|espère|promet|envisage|cherche)\b", re.I)


def completer(candidates: list[dict]) -> list[dict]:
    """Quatre nouvelles pour une zone, les illustrées d'abord. S'il existe une nouvelle rassurante avec sa photo, l'une des quatre lui revient,
    et elle ferme la zone (conseil de l'agent marketing, 26 décembre 2026 : sept nouvelles sur huit inquiétaient)."""
    reprises = lambda t: len((t.get("fiche") or {}).get("medias") or [])
    divers = sorted((t for t in candidates if t.get("photo") and FAITS_DIVERS.search(t.get("titre") or "")), key=lambda t: -reprises(t))[1:]
    ordre = sorted(candidates, key=lambda t: 2 if not t.get("photo") else any(t is d for d in divers))      # un seul fait divers, sauf s'il en faut pour être quatre
    choix = ordre[:MAX_PAR_ZONE]
    if not any(t["sens"] == "on" and t.get("photo") for t in choix):
        choix = choix[:MAX_PAR_ZONE - 1] + next(([t] for t in ordre[MAX_PAR_ZONE:] if t["sens"] == "on" and t.get("photo") and not VOEU.search(t.get("titre") or "")), choix[MAX_PAR_ZONE - 1:])
    return sorted(choix, key=lambda t: t["sens"] == "on")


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
    importantes puis les plus reprises d'abord. `telecharger` y puise jusqu'à MAX_PAR_ZONE. Le Monde en a une aussi (26 décembre 2026 : une
    nouvelle sans photo n'avait pas de remplaçante), mais seulement avec des nouvelles reprises par plusieurs médias (`medias_min`)."""
    poids = lambda x: (-(par_id[x[1]].get("note") or 0), -len(par_id[x[1]].get("medias") or []))
    liste = []
    for sens, ident, titre in sorted(((s, i, t) for s in ("off", "on") for i, t in domaine[s] if i in par_id), key=poids):
        place = len(liste) < RESERVE or sens == "on" and not any(t["sens"] == "on" for t in liste)      # toujours une rassurante parmi les réserves
        if place and len(par_id[ident].get("medias") or []) >= medias_min and not reseaux.a.sans_sujet(par_id[ident]) and not ECARTES.search(titre) and not _connue(ident, titre, vus):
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
    return (f'<h1 style="margin:20px 0 34px;font-size:104px">7 jours <em>d’actu</em></h1>'
            f'<div style="display:flex">{aujourdhui}</div>'
            f'<div style="flex:1;min-height:0;display:flex;align-items:flex-end;margin:0 -56px 14px">{ondes.dessin(zones, hauteur=700)}</div>')


def legende_meteo() -> str:
    """La légende, en une ligne au bas des cartes : les cinq temps, leur nom et leurs notes, mêmes mots que sur le site (demande du
    propriétaire, 25 décembre 2026 : plus de carte d'explication à part)."""
    cases = "".join(
        f'<div style="flex:1;display:flex;align-items:center;justify-content:center;gap:10px">{picto(n, 54)}'
        f'<span style="font:700 23px/1.2 Inter;white-space:nowrap">{nom}<br><span style="font-weight:600;color:#b9c4d4">{plage}</span></span></div>'
        for n, (nom, plage) in enumerate(climat_page.ECHELLE))
    return f'<div class="legende" style="display:flex;gap:6px;margin:0 -14px;height:92px;align-items:center">{cases}</div>'


def a_montrer(c: dict) -> list[tuple[str, dict]]:
    """Les nouvelles du carrousel, une par image : la France, le Monde, puis les autres domaines s'il reste de la place. Toutes ont leur photo."""
    zones = [(x["nom"], t) for x in c["tuiles"][:2] for t in [t for t in x["titres"] if t.get("photo")][:MAX_PAR_ZONE]]
    return (zones + [(t["domaine"], t) for t in c.get("autres", []) if t.get("photo")])[:MAX_NOUVELLES]


# Les mots de prudence : un titre court qui les perd affirme ce qui n'est que supposé (« arrêté pour commandite d'assassinats », 26 décembre 2026).
PRUDENCE = re.compile(r"suspect|soupçon|présum|accus|mis en cause|mis en examen|probabl|potentiel|\bpourrai|\baurai|risque|menace|envisag|\bvise|selon ", re.I)


def _nette(t: dict) -> bool:
    """La photo peut-elle ouvrir le carrousel ?"""
    import io
    from PIL import Image
    try:
        im = Image.open(io.BytesIO(base64.b64decode(t["photo"].split(",")[1])))
        # Pas d'inconnu en couverture : seule la banque de photos garantit que le visage est celui de la personne dont on parle.
        return _agrandi(im) <= AGRANDI_COUVERTURE and (t.get("banque") or point_focal.visage(im) is None)
    except Exception:  # noqa: BLE001 — sans mesure, la photo reste
        return True


def sources(t: dict) -> str:
    """« Source : Le Monde et 7 autres médias », au bas de l'image : d'où vient l'information (ce n'est pas le crédit de la photo)."""
    f = t.get("fiche") or {}
    noms = [re.sub(r"\s*\(.*\)$", "", l.get("source") or "") for l in f.get("liens") or []]
    noms = [n for n in noms if n and n not in AGREGATEURS]
    nom = next((n for n in noms if n in reseaux.a.medias_francophones()), noms[0] if noms else "")          # un média francophone d'abord
    autres = len(set(f.get("medias") or [])) - 1
    return nom and f"Source\u00a0: {nom}" + (f" et {autres} autre{'s' if autres > 1 else ''} média{'s' if autres > 1 else ''}" if autres > 0 else "")


AGREGATEURS = ("Google News", "Hacker News", "Investing.com")


def etiquette(nom: str, t: dict) -> str:
    """La zone, avec le dossier quand le titre ne dit pas de quoi il s'agit (« Guterres appelle à un cessez-le-feu » : en Ukraine)."""
    theme = (t.get("fiche") or {}).get("theme") or ""
    mots = [m for m in re.findall(r"\w+", theme.lower()) if len(m) > 3]
    dit = any(m[:5] in titre_court(t).lower() for m in mots)
    return f"{nom} · {theme}" if nom == NOMS["international"] and theme and len(theme) <= 20 and not dit else nom


def vedette(c: dict) -> dict | None:
    """La nouvelle de la couverture : la première de France, de préférence sans mort ni accusation (un fait se comprend en une seconde, une
    note demande une explication). Elle compte parmi les quatre de sa zone et ne revient pas dans la suite."""
    montrees = a_montrer(c)
    fiche = lambda t: t.get("fiche") or {}
    declare = lambda t: "%" in t["titre"] and re.search(r"déclar|estim|sondage", fiche(t).get("en_clair") or "", re.I)        # un sondage présenté comme un fait
    solide = lambda t: len(fiche(t).get("medias") or []) >= MEDIAS_COUVERTURE and not FAITS_DIVERS.search(t["titre"]) and not PRUDENCE.search(t["titre"]) and not declare(t) and _nette(t)
    for nom in dict.fromkeys(n for n, _ in montrees):                       # la France d'abord, sinon le Monde
        bonnes = [t for n, t in montrees if n == nom and solide(t)]
        if bonnes:
            return min(bonnes, key=lambda t: (climat.bilan_morts(t["titre"]) > 0, t["sens"] == "on"))
    premiere = [t for nom, t in montrees if nom == montrees[0][0]] if montrees else []
    return min(premiere, key=lambda t: (climat.bilan_morts(t["titre"]) > 0, bool(PRUDENCE.search(t["titre"])), t["sens"] == "on"), default=None)


# Un crime que seul le titre court nomme : il transforme un soupçon en fait (« écroué pour le meurtre de son ex-compagne »).
CRIME = re.compile(r"meurtre|assassin|\bviols?\b|homicide|terroris|fraude|corruption", re.I)


def titre_court(t: dict) -> str:
    """Le titre écrit en très grand (demande du propriétaire, 26 décembre 2026) : le court s'il existe et s'il garde la prudence du long ; une
    accusation garde sa source."""
    from actualite import court_trahit          # à l'appel : actualite est lourd
    f = t.get("fiche") or {}
    court = f.get("titre_court") or t["titre"]
    if PRUDENCE.search(t["titre"]) and not PRUDENCE.search(court) or CRIME.search(court) and not CRIME.search(t["titre"]) or court_trahit({**f, "titre_court": court}):
        return t["titre"]
    source = re.search(r", selon .+$", f.get("titre_fr") or "")
    return court + (source.group(0) if source and "selon" not in court else "")


def _visage(photo: str) -> tuple[int, int] | None:
    import io
    from PIL import Image
    try:
        return point_focal.visage(Image.open(io.BytesIO(base64.b64decode(photo.split(",")[1]))).convert("RGB"))
    except Exception:  # noqa: BLE001 — image illisible par Pillow
        return None


def cadrage(photo: str, focus=None) -> str:
    """La position de la photo dans l'image : le visage, sinon le sujet (le point déjà choisi pour le site), reste visible au-dessus du texte."""
    import io
    from PIL import Image
    try:
        im = Image.open(io.BytesIO(base64.b64decode(photo.split(",")[1]))).convert("RGB")
        px, py = point_focal.visage(im) or focus or point_focal.point_auto(im)
    except Exception:  # noqa: BLE001 — image illisible par Pillow : cadrage au centre
        return "50% 40%"
    echelle = max(1080 / im.size[0], 1350 / im.size[1])
    large, haut = im.size[0] * echelle, im.size[1] * echelle
    borne = lambda v: max(0, min(100, v))
    return f"{borne((px / 100 * large - 540) / max(large - 1080, 1) * 100):.0f}% {borne((py / 100 * haut - 330) / max(haut - 1350, 1) * 100):.0f}%"


STYLE = """<!doctype html><meta charset="utf-8"><link href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,700;9..144,900&family=Inter:wght@500;600;700;800&display=swap" rel="stylesheet">
<style>*{box-sizing:border-box;margin:0;padding:0}
body{width:1080px;height:1350px;overflow:hidden;position:relative;display:flex;flex-direction:column;padding:44px 56px 0;font-family:Inter,sans-serif;color:#fff;background:#0f1624}
body>*{position:relative;flex:none}.ph,.v{position:absolute;inset:0}.ph{background-size:cover}
.v{background:linear-gradient(180deg,rgba(8,12,22,.6),rgba(8,12,22,0) 22%,rgba(8,12,22,.1) 36%,rgba(8,12,22,.7) 58%,rgba(8,12,22,.94))}
.v.une{background:linear-gradient(180deg,rgba(8,12,22,.82),rgba(8,12,22,.45) 18%,rgba(8,12,22,0) 32%,rgba(8,12,22,.72) 52%,rgba(8,12,22,.95) 78%)}
.m{display:flex;align-items:center;height:72px;font:700 46px Fraunces,serif;text-shadow:0 2px 14px rgba(0,0,0,.7)}.m img{width:96px;height:96px;margin:-12px -14px -12px -26px}.m b{color:#ffd36b}
.m .d{margin-left:auto;font:600 30px Inter}
h1{font:900 64px/1.08 Fraunces,serif;letter-spacing:-.5px;text-shadow:0 3px 24px rgba(0,0,0,.55)}h1 em{font-style:normal;color:#ffd36b}
h3{font:700 78px/1.14 Inter,sans-serif;letter-spacing:-1.5px;margin-top:24px;padding-bottom:.12em;text-wrap:balance;text-shadow:0 3px 20px rgba(0,0,0,.7)}
.haut{display:flex;align-items:center;gap:20px;font:700 38px/1 Inter}.zone{background:#cf9d4c;color:#101622;border-radius:8px;padding:17px 22px 19px}
.tps{display:inline-flex;align-items:center;gap:14px;border-radius:60px;padding:7px 30px 7px 20px}
.pied{margin:auto 0 0;height:100px;display:flex;align-items:center;justify-content:space-between;border-top:2px solid rgba(255,255,255,.2);font:600 30px Inter}
.pied b{font:700 36px Fraunces,serif;color:#ffd36b}</style>"""


SUIVRE = "Suivez Scénario pour la prochaine météo"


def _e(t) -> str:
    return html.escape(fr(str(t)))


def _titre(t) -> str:
    """Un titre d'actualité : apostrophes typographiques et mots composés gardés entiers (« États-Unis » ne se coupe pas)."""
    return re.sub(r"(\w+(?:-\w+)+)", r'<span style="white-space:nowrap">\1</span>', _e(str(t).replace("'", "’")))


def marque(droite: str) -> str:
    logo = _data(ROOT / "assets" / "logo.svg", "image/svg+xml")
    return f'<div class="m"><img src="{logo}" alt=""><span>Scéna<b>rio</b></span><span class="d">{_e(droite)}</span></div>'


def pied(gauche: str, marge: int = 0) -> str:
    return f'<div class="pied" style="margin-top:{marge}px"><span data-fit style="flex:1;min-width:0;margin-right:24px;white-space:nowrap;overflow:hidden">{_e(gauche)}</span><b>lesscenarios.fr</b></div>'


def fond(t: dict) -> str:
    return f'<div class="ph" style="background-image:url({t["photo"]});background-position:{cadrage(t["photo"], t.get("focus"))}"></div>'


def couverture(droite: str, nom: str, sous: str, premiere: dict | None, bas: str, gauche: str, ciel: str = "") -> str:
    """La couverture des carrousels du soir et du dimanche : une nouvelle en grand sous le nom de la rubrique."""
    return (STYLE + (fond(premiere) if premiere else ciel) + '<div class="v une"></div>' + marque(droite)
            + f'<h1 style="margin-top:22px;font-size:84px;letter-spacing:-1px;white-space:nowrap">{nom}</h1>{sous}<div style="flex:1"></div>'
            + (f'<h3 data-fit style="max-height:560px;overflow:hidden">{_titre(titre_court(premiere))}</h3>' if premiere else "")
            + bas + pied(gauche))


def page_nouvelle(nom: str, t: dict, droite: str) -> str:
    """Une nouvelle : son titre dans la police des autres publications (Inter ; propriétaire, 26 décembre 2026), sa photo sur toute l'image,
    sa zone, son temps en un mot."""
    n = climat.note_montree(t.get("fiche") or {}, t.get("sens"))
    place = 500 if _visage(t["photo"]) else 585           # un visage reste dégagé au-dessus du titre
    temps = "" if n is None else (f'<span class="tps" style="background:{_couleur(n * 10)}">{picto(rang_du_temps(n * 10), 58)}<span>{climat.METEO[rang_du_temps(n * 10)][2]}</span></span>')
    return (STYLE + fond(t) + '<div class="v"></div>' + marque(droite)
            + f'<div style="flex:1"></div><div class="haut"><span class="zone">{_e(etiquette(nom, t))}</span>{temps}</div>'
            f'<h3 data-fit style="max-height:{place}px;overflow:hidden">{_titre(titre_court(t))}</h3>' + pied(sources(t), 36))


def page_semaine(zones: list[dict] | None, droite: str, suivre: str) -> list[str]:
    """La dernière image : le graphique des sept jours, la légende et l'invitation à suivre. Rien si la semaine est incomplète."""
    return [STYLE + marque(droite) + semaine(zones) + legende_meteo() + pied(suivre)] if ondes.complete(zones) else []


def pages(c: dict) -> list[str]:
    """Le carrousel, dans l'esprit du Reel (demande du propriétaire, 26 décembre 2026) : la couverture, une photo en grand par nouvelle, puis la semaine."""
    premiere = vedette(c)

    def note(x):
        return (f'<div style="flex:1;min-width:0;display:flex;align-items:center;gap:18px;white-space:nowrap"><span style="font:700 38px Inter">{_e(x["nom"])}</span>'
                f'<span style="font:900 100px/1 Fraunces,serif;letter-spacing:-3px">{x["g"]}<span style="font:600 34px Inter;letter-spacing:0;opacity:.85">/10</span></span>'
                f'{picto(rang_du_temps(x["s"]), 76)}</div>')
    notes = f'<div style="display:flex;gap:30px;height:128px;margin-top:14px">{"".join(note(x) for x in c["tuiles"][:2])}</div>'
    ciel = f'<div class="ph" style="background-image:url({_data(ROOT / climat.photo_meteo(c["score"])[0], "image/jpeg")});background-position:50% 50%"></div>'
    compte = f"{c['raison']} notées sur 10" if c["raison"].endswith("nouvelles") else c["raison"]
    return [couverture(c["jour"], "La météo <em>de l’actu</em>", "", premiere, notes, compte, ciel),
            *(page_nouvelle(nom, t, c["jour"]) for nom, t in a_montrer(c) if t is not premiere), *page_semaine(c.get("semaine"), c["jour"], SUIVRE)]


# Réduit d'un point à la fois un texte trop long pour sa place (nom de domaine, titre d'actualité), sans jamais descendre sous 24 px.
AJUSTER = """() => document.querySelectorAll('[data-fit]').forEach(el => {
  let t = parseFloat(getComputedStyle(el).fontSize);
  while (t > 24 && (el.scrollWidth > el.clientWidth || el.scrollHeight > el.clientHeight + 1)) el.style.fontSize = --t + 'px';
})"""


def fabriquer(contenus: list[str], jour: str, sorties: list[Path] | None = None) -> list[Path]:
    from playwright.sync_api import sync_playwright
    from _chromium import chromium_launch_kwargs
    DOSSIER.mkdir(parents=True, exist_ok=True)
    sorties = sorties or [DOSSIER / f"{jour}-{n}.jpg" for n in range(1, len(contenus) + 1)]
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
    montrees = [t for _, t in a_montrer(c)]
    noms = dict.fromkeys(t["source"] for t in montrees if t.get("photo") and t.get("source"))
    return ", ".join(sorted(noms, key=lambda n: " / CC " not in n))        # licence qui exige la mention : en tête, jamais coupée


def en_tete(c: dict) -> str:
    """Le texte s'ouvre sur les nouvelles elles-mêmes, deux ou trois titres : celle de la couverture, une autre de France, une du Monde.
    Court, pour que les notes tiennent aussi dans les 500 signes de Threads."""
    une, montrees = vedette(c), a_montrer(c)
    suite = [next((t for nom, t in montrees if nom == x["nom"] and t is not une), None) for x in c["tuiles"][:2]]
    lignes: list[str] = []
    for t in [une, *reversed(suite)]:
        if t and len("\n".join([*lignes, t["titre"]])) < 235:
            lignes.append(t["titre"].rstrip(".") + ".")
    return "\n".join(lignes)


def liste_des_nouvelles(c: dict, deja: str) -> str:
    """Pour Instagram et Facebook : les autres nouvelles du carrousel, zone par zone, un titre par ligne. Instagram cherche dans ce texte."""
    zones: dict[str, list[str]] = {}
    for nom, t in a_montrer(c):
        if t["titre"].rstrip(".") not in deja:
            zones.setdefault(nom, []).append(t["titre"].rstrip(".") + ".")
    return "\n\n".join("\n".join([nom, *titres]) for nom, titres in zones.items())


def fiche(c: dict, jour: str, images: int) -> dict:
    """Ce que reseaux.py doit savoir pour publier les images : la date, leur nombre, le texte et les titres."""
    chiffres = ", ".join(f"{x['nom']} {x['g']}/10" for x in c["tuiles"][:2])
    nom = f"La météo de l’actu, {c['jour']}"
    return {"date": jour, "images": images, "titre": nom,
            "texte": f"{en_tete(c)}\n\n{nom}\u00a0: {chiffres}.\n\n{REGLE}".strip(),
            "suite": liste_des_nouvelles(c, en_tete(c)),
            "credit": credits(c), "titres": [t["titre"] for _, t in a_montrer(c)],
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
