#!/usr/bin/env python3
"""La banque de photos libres de Scénario : personnalités et lieux qui reviennent souvent dans l'actualité.

data/banque-photos.json donne, pour chaque sujet, les mots qui le désignent et ses photos (auteur, licence, page d'origine) ; les fichiers
sont dans assets/banque/. Chaque photo a été regardée une fois avant d'entrer ; aucune n'est générée par une IA.
La banque passe avant la photo du média quand le titre de l'actualité nomme un de ses sujets (accord du propriétaire, 24 décembre 2026) ;
sinon la photo du média reste. On prend toujours la photo du sujet montrée le moins récemment (data/banque-usage.json)."""
import datetime as dt
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BANQUE = ROOT / "data" / "banque-photos.json"
USAGE = ROOT / "data" / "banque-usage.json"
DOSSIER = ROOT / "assets" / "banque"


def _lire(chemin: Path) -> dict:
    try:
        return json.loads(chemin.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


RANGS = {"personne": 0, "lieu": 1, "theme": 2}
THEME_MIN = 3        # un thème (Ukraine, IA, pétrole…) ne sert qu'avec trois photos au moins : jamais la même image à chaque nouvelle

# Un événement précis se montre : une vue générale du pays n'en dirait rien, et une belle vue de Kiev jurerait avec une frappe. La photo du média reste.
EVENEMENT = re.compile(r"séisme|tremblement|explosion|incendie|inondation|coulée|glissement|ouragan|typhon|naufrage|crash|déraille|effondre|tombe\b|"
                       r"découv|archéolog|fouilles|mammifère|animal|animaux|espèce|manifest|rassemblement|hommage"
                       r"|\bmorts?\b|\btuée?s?\b|blessé|victime|\bfrapp|bombard|\battaqu|\bviol|décès|mortel|\bbombes?\b|pilonn|missile|\bdrones?\b|écras|abatt|accident|tempête|\bimages?\b|\bphotos?\b|dévoile", re.I)


def motif(mot: str) -> str:
    """« urgences » reconnaît aussi « Urgences : le Samu… » en tête de titre (2 janvier 2027) ; un nom propre garde sa majuscule (« Rome », pas « rome »)."""
    return f"[{mot[0]}{mot[0].upper()}]{re.escape(mot[1:])}" if mot[:1].islower() else re.escape(mot)


def sujet_de(titre: str, banque: dict, decor: bool = False) -> str | None:
    """`decor` : dernier recours, une vue du pays même pour un événement. Le sujet de la banque nommé dans le titre : une personne avant un lieu, un lieu avant un thème, puis le premier nommé. « sauf » écarte les homonymes."""
    titre = (titre or "").replace("’", "'").replace("\u00a0", " ")
    trouves = []
    for nom, s in banque.items():
        if s["type"] == "theme" and (len(s["photos"]) < THEME_MIN or EVENEMENT.search(titre) and not decor):
            continue
        if s.get("sauf") and re.search(s["sauf"], titre, re.I):
            continue
        places = [m.start() for mot in s["mots"] for m in [re.search(rf"(?<!\w){motif(mot)}(?!\w)", titre)] if m]
        # Un thème cité tard dans le titre n'est que le décor : une rue d'Ukraine ne dit rien de SpaceX ni de la prière du pape (25 décembre 2026).
        if places and (s["type"] != "theme" or min(places) <= len(titre) / 3):
            trouves.append((RANGS[s["type"]], min(places), nom))
    return min(trouves)[2] if trouves else None


CADRES = (1.78, 1.38)     # les cadres du site : le plus allongé (téléphone), le plus haut (« On rembobine » sur ordinateur)
LARGEUR_NETTE = 900       # pixels visibles après recadrage : en dessous, la photo paraît floue en grand


def recadrer(im, rapport: float, point: tuple[int, int], cy: float = .42):
    """Le recadrage du site (actualite.JS_CADRAGE) : (image recadrée, boîte), le point focal au milieu et un peu haut, sans sortir de l'image."""
    l, h = (im.width, im.width / rapport) if im.width / im.height <= rapport else (im.height * rapport, im.height)
    x = min(im.width - l, max(0, point[0] / 100 * im.width - l / 2))
    y = min(im.height - h, max(0, point[1] / 100 * im.height - cy * h))
    boite = tuple(round(v) for v in (x, y, x + l, y + h))
    return im.crop(boite), boite


def noir_et_blanc(im) -> bool:
    """Presque aucune couleur : au milieu des autres photos du site, elle ferait vieille archive."""
    couleurs = sorted(im.convert("HSV").resize((80, 60)).getchannel("S").tobytes())
    return couleurs[len(couleurs) * 9 // 10] < 20


def defaut_de_qualite(fichier: Path) -> str:
    """Pourquoi cette photo serait laide sur le site (trop petite, floue, sombre, tête coupée ou collée au bord), ou « »."""
    from PIL import Image

    import point_focal
    if point_focal.floue(fichier):
        return "floue"
    if point_focal.trop_sombre(fichier):
        return "trop sombre"
    with Image.open(fichier) as f:
        im = f.convert("RGB")
    if noir_et_blanc(im):
        return "noir et blanc"
    tete, point = point_focal.tete_et_visage(im), point_focal.point_auto(im)
    for rapport in CADRES:
        _, (x1, y1, x2, y2) = recadrer(im, rapport, point)
        if x2 - x1 < LARGEUR_NETTE:
            return "trop petite"
        if tete:
            haut, bas, milieu, marge = tete[2] / 100 * im.height, tete[3] / 100 * im.height, tete[0] / 100 * im.width, .01 * im.height
            demi = (bas - haut) * .4
            if haut < y1 - marge or bas > y2 + marge or milieu - demi < x1 or milieu + demi > x2:
                return "tête coupée"
    return ""


def tient_en_large(fichier: Path) -> bool:
    """La photo est-elle belle dans les cadres larges du site ? Un portrait serré y perd le front ou le menton (30 décembre 2026, Sheikh Hasina)."""
    try:
        return not defaut_de_qualite(fichier)
    except OSError:
        return False


def choisir(titre: str, banque: dict | None = None, usage: Path = USAGE, dossier: Path = DOSSIER, exclues=(), decor: bool = False, large: bool = False) -> tuple[Path, str] | None:
    """(fichier, crédit) de la photo à montrer pour ce titre, ou None si la banque n'a rien de juste. `large` : pour les cadres larges
    du site, seulement les photos où la tête tient entière ; les images des réseaux, en hauteur, les prennent toutes."""
    banque = _lire(BANQUE) if banque is None else banque
    nom = sujet_de(titre, banque, decor)
    photos = [p for p in banque[nom]["photos"] if p["fichier"] not in exclues and (dossier / p["fichier"]).is_file()] if nom else []
    if large:
        photos = [p for p in photos if tient_en_large(dossier / p["fichier"])]
    if not photos:
        return None
    vues = _lire(usage)
    p = min(photos, key=lambda p: vues.get(p["fichier"], ""))
    vues[p["fichier"]] = dt.datetime.now(dt.timezone.utc).isoformat()
    usage.write_text(json.dumps(vues, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return dossier / p["fichier"], p["credit"]
