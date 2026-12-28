#!/usr/bin/env python3
"""Enrichit chaque jour la banque de photos libres (banque_photos.py) avec Wikimedia Commons.

1. Les personnalités les plus citées dans les titres des derniers jours sont servies d'abord ; plus une personne est citée, plus elle a
   droit à des photos (2 au moins, 8 au plus).
2. Une personne citée souvent et absente de la banque y entre, si Wikipédia et Wikidata confirment qu'il s'agit d'une personne vivante.
3. Les photos viennent des articles de Wikipédia sur la personne : des rédacteurs les ont déjà choisies et vérifiées.

Une photo n'entre que si tout est vrai : licence libre, nom de la personne (et d'elle seule) dans le nom du fichier, un seul visage visible,
moins de quatre ans, 700 px de large au moins, rien qui dégrade la personne. Au moindre doute, elle est laissée de côté.
Thèmes (Ukraine, IA, pétrole… : data/banque-themes.json) : la photo doit rester juste quelle que soit la nouvelle. On ne cherche que parmi les
images reconnues pour leur qualité par Wikimedia Commons, en largeur, puis Gemini (sans connaître la suite) écarte ce qui n'est pas passe-partout.
Une photo choisie à l'œil peut être inscrite d'avance dans « a_prendre » (fiche du sujet, nom du fichier Commons) : elle passe en premier.
Un fichier refusé est noté dans data/banque-refus.json et n'est plus jamais réessayé : pour retirer une photo de la banque, y ajouter son nom.

Usage : python3 scripts/edition/enrichir_banque.py [--essai]     (--essai : n'écrit rien dans le dépôt)
"""
import base64
import collections
import datetime as dt
import io
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import banque_photos as b
import point_focal

ACTUALITE = b.ROOT / "data" / "actualite.json"
REFUS = b.ROOT / "data" / "banque-refus.json"
UA = "NewsImageLookup/1.0 (low volume)"
THEMES = b.ROOT / "data" / "banque-themes.json"
THEMES_PAR_JOUR, PHOTOS_PAR_THEME, AGE_MAX_THEME = 6, 5, 15
QUALITE = "haswbstatement:P6731=Q63348069"        # « Quality image » : jugée par les contributeurs de Commons
ECARTES_THEME = re.compile(r"\b(map|carte|logo|diagram|plan|flag of|coat of arms|protest\w*|demonstration|war|ruins?|destroyed|memorial|cemetery|"
                           r"grave|funeral|military|soldiers?|tank|museum|model|painting|drawing|18\d\d|19\d\d)\b", re.I)
QUESTION_THEME = ("Un média veut une photo passe-partout pour illustrer n'importe quelle nouvelle sur le thème « {theme} ». Celle-ci convient-elle ? Elle doit évoquer "
                  "le thème au premier regard, rester juste quelle que soit la nouvelle (bonne ou mauvaise), et être nette et assez claire. Refuse si : le thème ne se "
                  "reconnaît pas, un visage est reconnaissable, une personne est au premier plan, une arme, un accident, une guerre, une fête ou un "
                  "événement précis est visible, une marque sans rapport domine, "
                  "l'image est sombre, démodée, touristique au point d'être déplacée, ou retouchée à l'excès. Réponds en JSON : {{\"convient\": true ou false, \"raison\": \"…\"}}.")
PAR_JOUR, SUJETS_PAR_JOUR, NOUVEAUX_PAR_JOUR = 8, 6, 3
MAX_PAR_SUJET, CITATIONS_NOUVEAU, LARGEUR_MIN, AGE_MAX_ANS = 8, 4, 700, 4
MODELE_THEME = os.environ.get("OPENROUTER_MODEL_THEME", "google/gemini-3.7-flash")
WIKIS = ("fr", "en")
LICENCE = re.compile(r"^(public domain|pdm|cc0|cc by(-sa)? \d)", re.I)
# Fichiers qui ne montrent pas la personne elle-même, la montrent avec quelqu'un d'autre, ou la dégradent.
ECARTES = re.compile(r"\b(and|with|et|avec|y|con|und|mit|meets?|meeting|rencontre|visit|summit|sommet|family|famille|couple|signature|logo|"
                     r"poster|affiche|statue|caricature|cartoon|graffiti|mural|protest\w*|manifest\w*|rally|contre|against|mug ?shot|arrest\w*|"
                     r"court|trial|proc[eè]s|child|young|jeune|enfant|funeral|obs[eè]ques|grave|tombe|house|book|livre|stamp|wax|banner|banni[eè]re|building|b[aâ]timent|billboard|panneau|screen|[eé]cran|painting|portrait of|peinture|ai.generated)\b|&", re.I)
NOM = re.compile(r"\b[A-ZÉÈÎÔ][a-zà-ÿ]+(?:-[A-ZÉ][a-zà-ÿ]+)?(?: (?:de|du|von|van|der|bin|ben|al|el|Le|La))* [A-ZÉÈÎÔ][a-zà-ÿA-Z'’-]+\b")


def sans_accents(t: str) -> str:
    return unicodedata.normalize("NFD", t).encode("ascii", "ignore").decode().lower()


class Sature(Exception):
    """Wikimedia demande de lever le pied : on s'arrête là pour aujourd'hui, ce qui est déjà trouvé est gardé."""


def appel(hote: str, parametres: dict, essais: int = 3) -> dict:
    """Une question à Wikipédia, Commons ou Wikidata, posée calmement : l'attente demandée par le site est respectée."""
    url = f"https://{hote}/w/api.php?" + urllib.parse.urlencode({"format": "json", "formatversion": 2, "maxlag": 5, **parametres})
    raison, attente = "", 1.5
    for n in range(essais):
        time.sleep(attente)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=25) as f:
                rep = json.load(f)
            if "error" not in rep:
                return rep
            raison, attente = rep["error"].get("code", "erreur"), 8 * (n + 1)
        except urllib.error.HTTPError as err:
            demandee = err.headers.get("Retry-After") or ""
            raison, attente = f"HTTP {err.code}", min(60, max(10, int(demandee) if demandee.isdigit() else 20))
        except Exception as err:  # noqa: BLE001 — réseau : on réessaie
            raison, attente = type(err).__name__, 10
    raise Sature(f"{hote} : {raison}")


def titres_recents(donnees: dict) -> list[str]:
    par_id = {it["id"]: it for j in sorted(donnees["jours"])[-7:] for it in donnees["jours"][j]}
    return [it.get("titre_fr") or it["titre"] for it in par_id.values()]


def droit(citations: int) -> int:
    """Combien de photos pour une personne citée tant de fois en une semaine : 2, puis une de plus toutes les 5 citations."""
    return min(MAX_PAR_SUJET, 2 + citations // 5)


def a_servir(titres: list[str], banque: dict) -> list[tuple[str, int]]:
    """Les personnes de la banque à qui il manque des photos, les plus citées d'abord."""
    citations = collections.Counter(b.sujet_de(t, banque) for t in titres)
    manque = [(nom, citations[nom]) for nom, s in banque.items() if s["type"] == "personne" and len(s["photos"]) < droit(citations[nom])]
    return sorted(manque, key=lambda x: -x[1])[:SUJETS_PAR_JOUR]


def nouveaux_noms(titres: list[str], banque: dict) -> list[str]:
    connus = {sans_accents(n) for n in banque}
    vus = collections.Counter(n for t in titres if not b.sujet_de(t, banque) for n in {m.group(0) for m in NOM.finditer(t)})
    return [n for n, k in vus.most_common(12) if k >= CITATIONS_NOUVEAU and sans_accents(n) not in connus][:NOUVEAUX_PAR_JOUR]


def personne_vivante(nom: str, interroger=appel) -> bool:
    page = (interroger("fr.wikipedia.org", {"action": "query", "titles": nom, "redirects": 1, "prop": "pageprops"}).get("query") or {}).get("pages") or [{}]
    ident = (page[0].get("pageprops") or {}).get("wikibase_item")
    if not ident or sans_accents(page[0].get("title", "")) != sans_accents(nom):        # renvoi vers une autre page : pas sûr
        return False
    fiche = ((interroger("www.wikidata.org", {"action": "wbgetentities", "ids": ident, "props": "claims"}).get("entities") or {}).get(ident) or {}).get("claims") or {}
    nature = {(c["mainsnak"].get("datavalue") or {}).get("value", {}).get("id") for c in fiche.get("P31", [])}
    return "Q5" in nature and "P570" not in fiche         # un être humain, sans date de décès


def nom_seul(fichier: str, nom: str) -> bool:
    """Le nom du fichier cite la personne, et personne d'autre (deux mots à majuscule qui ne sont pas les siens)."""
    propre = re.sub(r"\.\w+$", "", fichier.replace("_", " "))
    famille = sans_accents(nom).split()[-1]
    if famille not in sans_accents(propre) or ECARTES.search(propre):
        return False
    siens = set(sans_accents(nom).replace("-", " ").split())
    autres = [m.group(0) for m in NOM.finditer(propre)]
    return all(siens & set(sans_accents(x).replace("-", " ").split()) for x in autres)


def candidates(nom: str, interroger=appel) -> list[str]:
    """Les photos des articles de Wikipédia sur la personne qui portent son seul nom."""
    fichiers: dict[str, None] = {}
    titre_en = nom
    for wiki in WIKIS:
        rep = interroger(f"{wiki}.wikipedia.org", {"action": "query", "titles": nom if wiki == "fr" else titre_en, "redirects": 1, "prop": "images|langlinks",
                                                  "imlimit": 500, "lllang": "en"})
        for page in (rep.get("query") or {}).get("pages") or []:
            if wiki == "fr" and page.get("langlinks"):
                titre_en = page["langlinks"][0]["title"]
            fichiers.update(dict.fromkeys(i["title"].split(":", 1)[1] for i in page.get("images", [])))
    return [f for f in fichiers if re.search(r"\.jpe?g$", f, re.I) and nom_seul(f, nom)]


def fiches(fichiers: list[str], interroger=appel) -> list[dict]:
    if not fichiers:
        return []
    rep = interroger("commons.wikimedia.org", {"action": "query", "titles": "|".join("File:" + f for f in fichiers[:40]), "prop": "imageinfo",
                                               "iiprop": "url|size|extmetadata", "iiurlwidth": 1280})
    sortie = []
    for page in (rep.get("query") or {}).get("pages") or []:
        for i in page.get("imageinfo", []):
            lire = lambda c: re.sub(r"\s+", " ", re.sub("<[^>]+>", "", str((i["extmetadata"].get(c) or {}).get("value", "")))).strip()      # noqa: E731,B023
            sortie.append({"nom": page["title"].split(":", 1)[1], "largeur": i["width"], "licence": lire("LicenseShortName"), "licence_url": lire("LicenseUrl"),
                           "auteur": lire("Artist"), "date": lire("DateTimeOriginal"), "origine": i["descriptionurl"],
                           "image": i.get("thumburl") if i["width"] > 1280 else i["url"]})
    return sortie


def themes_a_servir(titres: list[str], banque: dict, themes: dict) -> list[str]:
    """Les thèmes incomplets, les plus présents dans l'actualité de la semaine d'abord."""
    essai = {n: {"type": "lieu", "photos": [], **t} for n, t in themes.items()}
    citations = collections.Counter(b.sujet_de(t, essai) for t in titres if (b.sujet_de(t, banque) or "") in ("", *themes))
    manque = [n for n in themes if len(banque.get(n, {}).get("photos", [])) < PHOTOS_PAR_THEME]
    return sorted(manque, key=lambda n: (-citations[n], len(banque.get(n, {}).get("photos", []))))[:THEMES_PAR_JOUR]


def photos_de_theme(recherches: list[str], interroger=appel) -> list[list[str]]:
    """Pour chaque recherche, les fichiers possibles, du plus pertinent au moins pertinent. « +mots » : parmi toutes les photos assez grandes de
    Commons, pas seulement celles jugées de qualité (sujets abstraits, où celles-ci sont trop rares)."""
    listes, refusees, raison = [], 0, None
    for q in recherches:
        noms = []
        libre = {"list": "search", "srnamespace": 6, "srlimit": 25, "srsearch": f"{q[1:]} filetype:bitmap filew:>1600"}
        for question in (libre,) if q.startswith("+") else ({"list": "categorymembers", "cmtype": "file", "cmlimit": 60, "cmtitle": f"Category:Quality images of {q}"},
                         {"list": "search", "srnamespace": 6, "srlimit": 25, "srsearch": f"{q} {QUALITE}"}):
            if len(noms) >= 8:                 # la catégorie suffit : le moteur de recherche, souvent saturé, n'est pas dérangé
                break
            try:
                rep = (interroger("commons.wikimedia.org", {"action": "query", **question}).get("query") or {}).get(question["list"]) or []
                noms += [x["title"].split(":", 1)[1] for x in rep]
            except Sature as err:
                refusees, raison = refusees + 1, err
                print(f"  recherche « {q} » refusée ({err})")
        listes.append([f for f in noms if re.search(r"\.jpe?g$", f, re.I) and not ECARTES_THEME.search(f.replace("_", " "))])
    if raison and not any(listes):
        raise raison
    return listes


def passe_partout(im, theme: str) -> bool | None:
    """L'avis de Gemini sur une photo de thème ; None s'il ne répond pas (la photo attendra)."""
    cle = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not cle:
        return None
    petite = im.copy()
    petite.thumbnail((768, 768))
    tampon = io.BytesIO()
    petite.save(tampon, "JPEG", quality=80)
    corps = {"model": MODELE_THEME, "temperature": 0, "max_tokens": 600, "response_format": {"type": "json_object"}, "messages": [{"role": "user", "content": [
        {"type": "text", "text": QUESTION_THEME.format(theme=theme)},
        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(tampon.getvalue()).decode()}}]}]}
    try:
        r = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", data=json.dumps(corps).encode(),
                                   headers={"Content-Type": "application/json", "Authorization": f"Bearer {cle}"})
        with urllib.request.urlopen(r, timeout=60) as f:
            rep = json.load(f)
            point_focal.noter_cout(rep, MODELE_THEME)
            avis = json.loads(rep["choices"][0]["message"]["content"])
        print(f"    {'oui' if avis['convient'] else 'non'} : {str(avis.get('raison', ''))[:110]}")
        return bool(avis["convient"])
    except Exception as err:  # noqa: BLE001
        print(f"    sans avis ({type(err).__name__})")
        return None


def enrichir_themes(banque: dict, refus: dict, titres: list[str], themes: dict, dossier: Path, interroger=appel, lire_image=None, juger=passe_partout,
                    maxi: int = PHOTOS_PAR_THEME, choisis: list[str] | None = None) -> int:
    from PIL import Image, ImageOps
    n, annee, echecs = 0, dt.date.today().year, 0
    for nom in choisis or themes_a_servir(titres, banque, themes):
        fiche = banque.setdefault(nom, {"type": "theme", "photos": []})
        fiche.update({k: v for k, v in themes[nom].items() if k != "recherches"})
        connues = {urllib.parse.unquote(p["origine"]) for p in fiche["photos"]}
        try:
            listes = photos_de_theme(themes[nom]["recherches"], interroger)
            echecs = 0
        except Sature:
            echecs += 1
            if echecs == 3:                    # trois thèmes de suite sans réponse : on n'insiste pas
                raise
            continue
        ordre = [f for rang in range(25) for liste in listes for f in liste[rang:rang + 1] if f not in refus]      # une photo de chaque recherche, à tour de rôle
        infos = {f["nom"]: f for f in fiches(list(dict.fromkeys(ordre))[:40], interroger)}
        print(f"{nom} : {len(infos)} photo(s) à examiner")
        essais = 0
        for f in (infos[x] for x in dict.fromkeys(ordre) if x in infos):
            if len(fiche["photos"]) >= maxi or essais >= 9:
                break
            annees = [int(x) for x in re.findall(r"\b(20\d\d)\b", f["date"])]
            if urllib.parse.unquote(f["origine"]) in connues or not LICENCE.search(f["licence"]) or not f["auteur"] or f["largeur"] < 1200 \
                    or not annees or max(annees) < annee - AGE_MAX_THEME:
                continue
            essais += 1
            try:
                im = ImageOps.exif_transpose(Image.open(io.BytesIO((lire_image or telecharger)(f["image"])))).convert("RGB")
            except Exception as err:  # noqa: BLE001
                print(f"  photo non lue ({type(err).__name__}) : {f['nom'][:70]}")
                continue
            print(f"  ? {f['nom'][:80]}")
            avis = 0.7 <= im.width / im.height <= 2.2 and not deja_vue(im, [d / p["fichier"] for p in fiche["photos"] for d in {b.DOSSIER, dossier}]) and juger(im, nom)
            if avis is None:
                continue
            if not avis:
                refus[f["nom"]] = f"{nom} : pas passe-partout, ou déjà vue"
                continue
            enregistrer(im, banque, nom, f, dossier)
            n += 1
    return n


def acceptable(f: dict, aujourdhui: dt.date) -> bool:
    annees = [int(x) for x in re.findall(r"\b(20\d\d)\b", f["date"])]
    return bool(LICENCE.search(f["licence"]) and f["largeur"] >= LARGEUR_MIN and f["auteur"] and annees and max(annees) >= aujourdhui.year - AGE_MAX_ANS)


def credit(f: dict) -> str:
    auteur = re.sub(r"^(photo(graph)?( by)?|author|©)\s*:?\s*", "", f["auteur"], flags=re.I)
    auteur = re.sub(r"\s*\((talk|website|discussion|https?:[^)]*|www\.[^)]*|[^)]*(shutterstock|istock)[^)]*)\)", "", auteur, flags=re.I)
    auteur = re.sub(r"https?://|/$", "", auteur.strip(" .")) if len(auteur) <= 70 else re.split(r" - |, ", auteur)[0][:70].strip()
    return auteur if re.match(r"public domain|pdm|cc0", f["licence"], re.I) else f"{auteur} / {f['licence']}"


def telecharger(url: str) -> bytes:
    time.sleep(4)                       # les images sont servies avec parcimonie : une toutes les quatre secondes
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=30) as f:
        return f.read(12_000_000)


def empreinte(im) -> int:
    """Une empreinte de 64 bits : deux photos presque identiques (même scène, autre recadrage léger) ont presque la même."""
    g = im.convert("L").resize((9, 8)).tobytes()
    return sum((g[r * 9 + c] > g[r * 9 + c + 1]) << (r * 8 + c) for r in range(8) for c in range(8))


def deja_vue(im, fichiers: list[Path]) -> bool:
    from PIL import Image
    e = empreinte(im)
    return any(f.exists() and bin(e ^ empreinte(Image.open(f))).count("1") <= 12 for f in fichiers)


def enregistrer(im, banque: dict, nom: str, f: dict, dossier: Path) -> None:
    im.thumbnail((1400, 1500))
    base = re.sub(r"[^a-z0-9]+", "-", sans_accents(nom)).strip("-")
    n = 1 + max([int(m.group(1)) for p in banque[nom]["photos"] if (m := re.search(r"-(\d+)\.jpg$", p["fichier"]))] or [0])
    dossier.mkdir(parents=True, exist_ok=True)
    im.save(dossier / f"{base}-{n}.jpg", quality=84, optimize=True)
    banque[nom]["photos"].append({"fichier": f"{base}-{n}.jpg", "credit": credit(f), "licence": f["licence"], "licence_url": f["licence_url"],
                                  "auteur": f["auteur"][:120], "date": f["date"], "origine": f["origine"], "ajoutee": dt.date.today().isoformat()})


def ajouter(banque: dict, nom: str, f: dict, octets: bytes, dossier: Path) -> bool:
    from PIL import Image, ImageOps
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(octets))).convert("RGB")
    if im.width < LARGEUR_MIN or point_focal.nombre_de_visages(im) != 1 \
            or deja_vue(im, [rep / p["fichier"] for p in banque[nom]["photos"] for rep in {b.DOSSIER, dossier}]):
        return False
    enregistrer(im, banque, nom, f, dossier)
    return True


def enrichir(banque: dict, refus: dict, titres: list[str], dossier: Path, ajoutees: list[str], interroger=appel, lire_image=telecharger) -> None:
    for nom in nouveaux_noms(titres, banque):
        if personne_vivante(nom, interroger):
            print(f"Nouveau sujet : {nom}")
            banque[nom] = {"type": "personne", "mots": [nom], "photos": []}
    connues = {urllib.parse.unquote(p["origine"]) for s in banque.values() for p in s["photos"]}
    for nom, citations in a_servir(titres, banque):
        place = droit(citations) - len(banque[nom]["photos"])
        retenues = banque[nom].get("a_prendre", [])           # photos déjà choisies à l'œil : elles passent en premier
        trouvees = fiches([x for x in dict.fromkeys(retenues + candidates(nom, interroger)) if x not in refus], interroger)
        trouvees.sort(key=lambda f: f["nom"] not in retenues)
        print(f"{nom} : {citations} citations, {place} place(s), {len(trouvees)} photo(s) à examiner")
        for f in trouvees:
            if len(ajoutees) >= PAR_JOUR or place <= 0:
                break
            if urllib.parse.unquote(f["origine"]) in connues or not acceptable(f, dt.date.today()):
                continue
            try:
                bonne = ajouter(banque, nom, f, lire_image(f["image"]), dossier)
            except Exception as err:  # noqa: BLE001 — image non servie : on réessaiera demain
                print(f"  photo non lue ({type(err).__name__}) : {f['nom'][:70]}")
                continue
            if bonne:
                ajoutees.append(f["nom"])
                if f["nom"] in retenues:
                    retenues.remove(f["nom"])
                place -= 1
                print(f"  + {f['nom'][:80]} · {credit(f)}")
            else:
                refus[f["nom"]] = f"{nom} : pas un visage seul, ou déjà vue"


def main(argv: list[str]) -> int:
    essai = "--essai" in argv
    dossier = Path("/tmp/banque-essai") if essai else b.DOSSIER
    banque, refus = b._lire(b.BANQUE), b._lire(REFUS)
    titres = titres_recents(json.loads(ACTUALITE.read_text(encoding="utf-8")))
    ajoutees: list[str] = []
    themes = b._lire(THEMES)
    choisis = [n.strip() for n in os.environ.get("THEMES", "").split(",") if n.strip() in themes]      # demandés à la main : les portraits attendent
    try:
        if not choisis:
            enrichir(banque, refus, titres, dossier, ajoutees)
    except Sature as err:
        print(f"Arrêt pour aujourd'hui, site saturé ({err}).")
    n_themes = 0
    try:
        # Les thèmes ne se complètent qu'à la demande : la recherche automatique rapporte trop de hors-sujet (24 décembre 2026).
        n_themes = 0 if not choisis else enrichir_themes(banque, refus, titres, themes, dossier, juger=(lambda im, nom: True) if essai else passe_partout,
                                   maxi=PHOTOS_PAR_THEME + (3 if essai else 0), choisis=choisis)      # essai : gratuit, le tri se fait à l'œil
    except Sature as err:
        print(f"Thèmes : arrêt pour aujourd'hui, site saturé ({err}).")
    banque = {n: s for n, s in banque.items() if s["photos"]}
    if essai:
        dossier.mkdir(parents=True, exist_ok=True)
        (dossier / "banque.json").write_text(json.dumps(banque, ensure_ascii=False, indent=1), encoding="utf-8")
        (dossier / "refus.json").write_text(json.dumps(refus, ensure_ascii=False, indent=1), encoding="utf-8")
    else:
        b.BANQUE.write_text(json.dumps(banque, ensure_ascii=False, indent=1), encoding="utf-8")
        REFUS.write_text(json.dumps(refus, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Banque : {len(ajoutees)} portrait(s) et {n_themes} photo(s) de thème ajoutés, {sum(len(s['photos']) for s in banque.values())} photos pour {len(banque)} sujets.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
