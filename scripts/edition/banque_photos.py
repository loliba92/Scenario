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


def sujet_de(titre: str, banque: dict, decor: bool = False) -> str | None:
    """`decor` : dernier recours, une vue du pays même pour un événement. Le sujet de la banque nommé dans le titre : une personne avant un lieu, un lieu avant un thème, puis le premier nommé. « sauf » écarte les homonymes."""
    titre = (titre or "").replace("’", "'").replace("\u00a0", " ")
    trouves = []
    for nom, s in banque.items():
        if s["type"] == "theme" and (len(s["photos"]) < THEME_MIN or EVENEMENT.search(titre) and not decor):
            continue
        if s.get("sauf") and re.search(s["sauf"], titre, re.I):
            continue
        places = [m.start() for mot in s["mots"] for m in [re.search(rf"(?<!\w){re.escape(mot)}(?!\w)", titre)] if m]
        # Un thème cité tard dans le titre n'est que le décor : une rue d'Ukraine ne dit rien de SpaceX ni de la prière du pape (25 décembre 2026).
        if places and (s["type"] != "theme" or min(places) <= len(titre) / 3):
            trouves.append((RANGS[s["type"]], min(places), nom))
    return min(trouves)[2] if trouves else None


CADRE_LARGE = 1.78           # le cadre le plus allongé du site (téléphone)


def tete_entiere(im) -> bool:
    import point_focal
    tete = point_focal.tete_et_visage(im)
    return not tete or (tete[3] - tete[2]) / 100 * im.height <= im.width / CADRE_LARGE


def tient_en_large(fichier: Path) -> bool:
    """La tête entière tient-elle dans un cadre large ? Un portrait serré et haut y perd le front ou le menton (30 décembre 2026, Sheikh Hasina)."""
    from PIL import Image
    try:
        with Image.open(fichier) as im:
            return tete_entiere(im.convert("RGB"))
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
