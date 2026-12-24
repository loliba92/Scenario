#!/usr/bin/env python3
"""Enrichit chaque jour la banque de photos libres (banque_photos.py) avec Wikimedia Commons. Aucun modèle, aucun coût.

1. Les personnalités les plus citées dans les titres des derniers jours sont servies d'abord ; plus une personne est citée, plus elle a
   droit à des photos (2 au moins, 8 au plus).
2. Une personne citée souvent et absente de la banque y entre, si Wikipédia et Wikidata confirment qu'il s'agit d'une personne vivante.
3. Les photos viennent des articles de Wikipédia sur la personne : des rédacteurs les ont déjà choisies et vérifiées.

Une photo n'entre que si tout est vrai : licence libre, nom de la personne (et d'elle seule) dans le nom du fichier, un seul visage visible,
moins de quatre ans, 700 px de large au moins, rien qui dégrade la personne. Au moindre doute, elle est laissée de côté.
Une photo choisie à l'œil peut être inscrite d'avance dans « a_prendre » (fiche du sujet, nom du fichier Commons) : elle passe en premier.
Un fichier refusé est noté dans data/banque-refus.json et n'est plus jamais réessayé : pour retirer une photo de la banque, y ajouter son nom.

Usage : python3 scripts/edition/enrichir_banque.py [--essai]     (--essai : n'écrit rien dans le dépôt)
"""
import collections
import datetime as dt
import io
import json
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
PAR_JOUR, SUJETS_PAR_JOUR, NOUVEAUX_PAR_JOUR = 8, 6, 3
MAX_PAR_SUJET, CITATIONS_NOUVEAU, LARGEUR_MIN, AGE_MAX_ANS = 8, 4, 700, 4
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


def appel(hote: str, parametres: dict) -> dict:
    """Une question à Wikipédia, Commons ou Wikidata, posée calmement : l'attente demandée par le site est respectée, trois essais au plus."""
    url = f"https://{hote}/w/api.php?" + urllib.parse.urlencode({"format": "json", "formatversion": 2, "maxlag": 5, **parametres})
    raison, attente = "", 1.5
    for _ in range(3):
        time.sleep(attente)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=25) as f:
                rep = json.load(f)
            if "error" not in rep:
                return rep
            raison, attente = rep["error"].get("code", "erreur"), 6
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


def acceptable(f: dict, aujourdhui: dt.date) -> bool:
    annees = [int(x) for x in re.findall(r"\b(20\d\d)\b", f["date"])]
    return bool(LICENCE.search(f["licence"]) and f["largeur"] >= LARGEUR_MIN and f["auteur"] and annees and max(annees) >= aujourdhui.year - AGE_MAX_ANS)


def credit(f: dict) -> str:
    auteur = re.sub(r"^(photo(graph)?( by)?|author|©)\s*:?\s*", "", f["auteur"], flags=re.I)[:90].strip()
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


def ajouter(banque: dict, nom: str, f: dict, octets: bytes, dossier: Path) -> bool:
    from PIL import Image, ImageOps
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(octets))).convert("RGB")
    if im.width < LARGEUR_MIN or point_focal.nombre_de_visages(im) != 1 \
            or deja_vue(im, [rep / p["fichier"] for p in banque[nom]["photos"] for rep in {b.DOSSIER, dossier}]):
        return False
    im.thumbnail((1400, 1500))
    base = re.sub(r"[^a-z0-9]+", "-", sans_accents(nom)).strip("-")
    n = 1 + max([int(m.group(1)) for p in banque[nom]["photos"] if (m := re.search(r"-(\d+)\.jpg$", p["fichier"]))] or [0])
    dossier.mkdir(parents=True, exist_ok=True)
    im.save(dossier / f"{base}-{n}.jpg", quality=84, optimize=True)
    banque[nom]["photos"].append({"fichier": f"{base}-{n}.jpg", "credit": credit(f), "licence": f["licence"], "licence_url": f["licence_url"],
                                  "auteur": f["auteur"][:120], "date": f["date"], "origine": f["origine"], "ajoutee": dt.date.today().isoformat()})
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
    try:
        enrichir(banque, refus, titres, dossier, ajoutees)
    except Sature as err:
        print(f"Arrêt pour aujourd'hui, site saturé ({err}).")
    banque = {n: s for n, s in banque.items() if s["photos"]}
    if not essai:
        b.BANQUE.write_text(json.dumps(banque, ensure_ascii=False, indent=1), encoding="utf-8")
        REFUS.write_text(json.dumps(refus, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Banque : {len(ajoutees)} photo(s) ajoutée(s), {sum(len(s['photos']) for s in banque.values())} photos pour {len(banque)} sujets.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
