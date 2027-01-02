#!/usr/bin/env python3
"""Enrichit chaque jour la banque de photos libres (banque_photos.py) avec Wikimedia Commons.

1. Les personnalités les plus citées dans les titres des derniers jours sont servies d'abord ; plus une personne est citée, plus elle a
   droit à des photos (2 au moins, 8 au plus).
2. Une personne citée souvent et absente de la banque y entre, si Wikipédia confirme qu'il s'agit d'une personne vivante.
3. Les photos viennent des articles de Wikipédia sur la personne, puis de sa catégorie sur Wikimedia Commons.
4. Une personne pour qui rien n'a été trouvé n'est recherchée à nouveau qu'une semaine plus tard (data/banque-recherches.json) : les autres ont leur tour.

Une photo n'entre que si tout est vrai : licence libre, nom de la personne (et d'elle seule) dans le nom du fichier, un seul visage visible,
moins de quatre ans, 700 px de large au moins, rien qui dégrade la personne. Au moindre doute, elle est laissée de côté.
Thèmes (Ukraine, IA, pétrole… : data/banque-themes.json) : la photo doit rester juste quelle que soit la nouvelle. On ne cherche que parmi les
images reconnues pour leur qualité par Wikimedia Commons, en largeur, puis Gemini (sans connaître la suite) écarte ce qui n'est pas passe-partout.
Une photo choisie à l'œil peut être inscrite d'avance dans « a_prendre » (fiche du sujet, nom du fichier Commons) : elle passe en premier.
Chaque jour, la recherche part de ce qui manque (demande du propriétaire, 2 janvier 2027) : DeepSeek lit les titres importants pour lesquels nous n'avons
rien et propose les thèmes absents (`proposer_themes`) ; puis les thèmes cités et encore vides sont cherchés (`themes_a_servir`), douze regards au plus.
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
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import banque_photos as b
import openrouter
import point_focal

ACTUALITE = b.ROOT / "data" / "actualite.json"
REFUS = b.ROOT / "data" / "banque-refus.json"
RECHERCHES = b.ROOT / "data" / "banque-recherches.json"      # nom → jour à partir duquel on le recherche à nouveau
UA = "NewsImageLookup/1.0 (low volume)"
THEMES = b.ROOT / "data" / "banque-themes.json"
THEMES_PAR_JOUR, PHOTOS_PAR_THEME, AGE_MAX_THEME = 3, 5, 15
NOUVEAUX_THEMES, REGARDS_PAR_JOUR = 3, 12         # plafonds de la routine : environ trois centimes par jour
MODELE_MANQUES = os.environ.get("OPENROUTER_MODEL_MANQUES", "deepseek/deepseek-v4-flash")
QUALITE = "haswbstatement:P6731=Q63348069"        # « Quality image » : jugée par les contributeurs de Commons
ECARTES_THEME = re.compile(r"\b(map|carte|logo|diagram|plan|flag of|coat of arms|protest\w*|demonstration|war|ruins?|destroyed|memorial|cemetery|"
                           r"grave|funeral|military|soldiers?|tank|museum|model|painting|drawing|18\d\d|19\d\d)\b", re.I)
QUESTION_THEME = ("Un média veut une photo passe-partout pour illustrer n'importe quelle nouvelle sur le thème « {theme} ». Celle-ci convient-elle ? Elle doit évoquer "
                  "le thème au premier regard, rester juste quelle que soit la nouvelle (bonne ou mauvaise), et être nette et assez claire. Refuse si : le thème ne se "
                  "reconnaît pas, un visage est reconnaissable, une personne est au premier plan, une arme, un accident, une guerre, une fête ou un "
                  "événement précis est visible, un texte, un slogan ou un grand nom de marque se lit, "
                  "l'image est sombre, démodée, touristique au point d'être déplacée, ou retouchée à l'excès. Réponds en JSON : {{\"convient\": true ou false, \"raison\": \"…\"}}.")
PAR_JOUR, SUJETS_PAR_JOUR, NOUVEAUX_PAR_JOUR = 8, 15, 6
MAX_PAR_SUJET, CITATIONS_NOUVEAU, LARGEUR_MIN, AGE_MAX_ANS = 8, 3, 700, 4
PAUSE_THEME = 2        # un thème dont les quatre photos du jour ne vont pas laisse deux jours aux autres, puis on regarde les suivantes
PAUSE_VAINE, PAUSE_PAS_UNE_PERSONNE = 7, 30        # jours avant de rechercher à nouveau un nom qui n'a rien donné : les suivants ont leur tour
MODELE_THEME = os.environ.get("OPENROUTER_MODEL_THEME", "google/gemini-3.7-flash")
WIKIS = ("fr", "en")
EXAMINEES_MAX = 240
LARGES_VOULUES = 4         # photos où la tête tient entière dans un cadre large : le site n'emploie que celles-là (30 décembre 2026)
MOIS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
CITATIONS_MOIS, MOIS_FOUILLES = 15, 11
# Des lieux à majuscules, pas une seconde personne : « President Donald Trump delivers remarks in the Oval Office ».
LIEUX = re.compile(r"\b(White House|Oval Office|East Room|Rose Garden|South Lawn|North Lawn|West Wing|Air Force One|Joint Base Andrews|Mar-a-Lago|World Economic Forum|"
                   r"United Nations|United States|New York|State Dining Room|Roosevelt Room|Capitol Hill|Press Briefing Room|European Parliament|European Council)\b", re.I)
LICENCE = re.compile(r"^(public domain|pdm|cc0|cc by(-sa)? \d)", re.I)
# Fichiers qui ne montrent pas la personne elle-même, la montrent avec quelqu'un d'autre, ou la dégradent.
ECARTES = re.compile(r"\b(and|with|et|avec|y|con|und|mit|meets?|meeting|rencontre|visit|summit|sommet|family|famille|couple|signature|logo|"
                     r"poster|affiche|statue|caricature|cartoon|graffiti|mural|protest\w*|manifest\w*|rally|contre|against|mug ?shot|arrest\w*|"
                     r"court|trial|proc[eè]s|child|young|jeune|enfant|funeral|obs[eè]ques|grave|tombe|house|book|livre|stamp|wax|banner|banni[eè]re|building|b[aâ]timent|billboard|panneau|screen|[eé]cran|painting|portrait of|peinture|ai.generated|"
                     r"coins?|pi[eè]ce|medal|m[eé]daille|banknote|billet|drawing|dessin|sketch|engraving|gravure)\b|&", re.I)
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


def en_pause(nom: str, recherches: dict) -> bool:
    return recherches.get(nom, "") > dt.date.today().isoformat()


def mettre_en_pause(nom: str, recherches: dict, jours: int) -> None:
    recherches[nom] = (dt.date.today() + dt.timedelta(days=jours)).isoformat()


def manque_de_larges(sujet: dict, citations: int) -> int:
    """Combien de photos en largeur il manque à une personne souvent citée, même si elle a déjà son compte de portraits serrés."""
    if citations < CITATIONS_NOUVEAU:
        return 0
    return max(0, LARGES_VOULUES - sum(b.tient_en_large(b.DOSSIER / p["fichier"]) for p in sujet["photos"]))


def a_servir(titres: list[str], banque: dict, recherches: dict | None = None) -> list[tuple[str, int]]:
    """Les personnes de la banque à qui il manque des photos, les plus citées d'abord."""
    citations = collections.Counter(b.sujet_de(t, banque) for t in titres)
    manque = [(nom, citations[nom]) for nom, s in banque.items() if s["type"] == "personne"
              and (len(s["photos"]) < droit(citations[nom]) or manque_de_larges(s, citations[nom]))
              and (s.get("a_prendre") or not en_pause(nom, recherches or {}))]
    return sorted(manque, key=lambda x: -x[1])[:SUJETS_PAR_JOUR]


def nouveaux_noms(titres: list[str], banque: dict, recherches: dict | None = None) -> list[str]:
    connus = {sans_accents(n) for n in banque}
    vus = collections.Counter(n for t in titres if not b.sujet_de(t, banque) for n in {m.group(0) for m in NOM.finditer(t)})
    return [n for n, k in vus.most_common() if k >= CITATIONS_NOUVEAU and sans_accents(n) not in connus and not re.match(r"(La|Le|Les|Des|Un|Une) ", n)
            and not en_pause(n, recherches or {})][:NOUVEAUX_PAR_JOUR]


def personne_vivante(nom: str, interroger=appel) -> bool:
    """Wikipédia range chaque biographie dans « Naissance en… », et « Décès en… » le cas échéant. (Wikidata, interrogé avant, était saturé un jour sur deux.)"""
    page = ((interroger("fr.wikipedia.org", {"action": "query", "titles": nom, "redirects": 1, "prop": "categories", "cllimit": 500}).get("query") or {}).get("pages") or [{}])[0]
    if sans_accents(page.get("title", "")) != sans_accents(nom):        # renvoi vers une autre page : pas sûr
        return False
    categories = [c["title"].split(":", 1)[-1] for c in page.get("categories", [])]
    return any(c.startswith("Naissance ") for c in categories) and not any(c.startswith(("Décès ", "Mort ")) for c in categories)


def nom_seul(fichier: str, nom: str) -> bool:
    """Le nom du fichier cite la personne, et personne d'autre (deux mots à majuscule qui ne sont pas les siens)."""
    propre = re.sub(r"\.\w+$", "", LIEUX.sub(" ", fichier.replace("_", " ")))
    famille = sans_accents(nom).split()[-1]
    if famille not in sans_accents(propre) or ECARTES.search(propre):
        return False
    siens = set(sans_accents(nom).replace("-", " ").split())
    autres = [m.group(0) for m in NOM.finditer(propre)]
    return all(siens & set(sans_accents(x).replace("-", " ").split()) for x in autres)


def candidates(nom: str, interroger=appel, citations: int = 0) -> list[str]:
    """Les photos des articles de Wikipédia sur la personne, puis de sa catégorie sur Commons, qui portent son seul nom."""
    fichiers: dict[str, None] = {}
    titre_en = nom
    for wiki in WIKIS:
        rep = interroger(f"{wiki}.wikipedia.org", {"action": "query", "titles": nom if wiki == "fr" else titre_en, "redirects": 1, "prop": "images|langlinks",
                                                  "imlimit": 500, "lllang": "en"})
        for page in (rep.get("query") or {}).get("pages") or []:
            if wiki == "fr" and page.get("langlinks"):
                titre_en = page["langlinks"][0]["title"]
            fichiers.update(dict.fromkeys(i["title"].split(":", 1)[1] for i in page.get("images", [])))
    annee = dt.date.today().year
    # Commons range par année les photos des plus connus, et par mois celles des plus photographiés : le dossier de l'année est alors
    # vide (Donald Trump, 30 décembre 2026) et l'on ouvre ses derniers mois.
    categories = [titre_en, f"{titre_en} in {annee}", f"{titre_en} in {annee - 1}"]
    mois = [dt.date.today().replace(day=1)]
    while len(mois) < MOIS_FOUILLES:
        mois.append((mois[-1] - dt.timedelta(days=1)).replace(day=1))
    if citations >= CITATIONS_MOIS:
        categories += [f"Speeches by {titre_en} in {annee}"] + [f"{titre_en} in {MOIS[m.month - 1]} {m.year}" for m in mois]
    for categorie in categories:
        rep = interroger("commons.wikimedia.org", {"action": "query", "list": "categorymembers", "cmnamespace": 6, "cmlimit": 200, "cmsort": "timestamp", "cmdir": "desc",
                                                   "cmtitle": f"Category:{categorie}"})
        fichiers.update(dict.fromkeys(i["title"].split(":", 1)[1] for i in (rep.get("query") or {}).get("categorymembers") or [] if ":" in i["title"]))
    return [f for f in fichiers if re.search(r"\.jpe?g$", f, re.I) and nom_seul(f, nom)]


def fiches(fichiers: list[str], interroger=appel) -> list[dict]:
    """La fiche de chaque photo, quarante par question ; un refus après la première garde ce qui est déjà lu."""
    if not fichiers:
        return []
    if len(fichiers) > 40:
        debut = fiches(fichiers[:40], interroger)
        try:
            return debut + fiches(fichiers[40:EXAMINEES_MAX], interroger)
        except Sature:
            return debut
    rep = interroger("commons.wikimedia.org", {"action": "query", "titles": "|".join("File:" + f for f in fichiers[:40]), "prop": "imageinfo",
                                               "iiprop": "url|size|extmetadata", "iiurlwidth": 1280})
    sortie = []
    for page in (rep.get("query") or {}).get("pages") or []:
        for i in page.get("imageinfo", []):
            lire = lambda c: re.sub(r"\s+", " ", re.sub("<[^>]+>", "", str((i["extmetadata"].get(c) or {}).get("value", "")))).strip()      # noqa: E731,B023
            sortie.append({"nom": page["title"].split(":", 1)[1], "largeur": i["width"], "hauteur": i.get("height") or 0, "licence": lire("LicenseShortName"), "licence_url": lire("LicenseUrl"),
                           "auteur": lire("Artist"), "date": lire("DateTimeOriginal"), "origine": i["descriptionurl"],
                           "image": i.get("thumburl") if i["width"] > 1280 else i["url"]})
    return sortie


CONSIGNE_MANQUES = """Un site d'actualité range des photos libres de droits par thème. Voici des titres récents pour lesquels il n'a aucune photo :
{titres}

Thèmes déjà prévus : {connus}.

Propose au plus {maxi} thèmes nouveaux, les plus utiles : des sujets généraux qui reviendront souvent dans l'actualité et qu'une même photo peut toujours illustrer (prison, emploi, poids lourds, vote…).
Jamais un événement précis, une personne, une entreprise, une œuvre, ni un sujet voisin d'un thème déjà prévu, ni un accident, une manifestation, une attaque ou une intempérie (la photo du journal est gardée).
Pour chacun :
- « nom » : le thème en français, un à trois mots ;
- « mots » : deux à huit mots français qui désignent ce thème sans ambiguïté, tels qu'ils apparaissent dans des titres (singulier et pluriel), dont un au moins figure dans un titre ci-dessus ; jamais un mot qui a un autre sens courant ;
- « recherches » : trois recherches en anglais sur Wikimedia Commons, deux ou trois mots concrets chacune, qui montrent un lieu ou un objet reconnaissable, sans personne au premier plan (« prison corridor », « ballot box »).
Rien d'utile : liste vide. Réponds uniquement en JSON : {{"themes": [{{"nom": "…", "mots": ["…"], "recherches": ["…"]}}]}}"""


def titres_sans_photo(donnees: dict, banque: dict) -> list[str]:
    """Les nouvelles importantes de la semaine pour lesquelles la banque n'a aucun sujet. Un événement précis (tempête, attaque…) garde la photo du journal."""
    fiches_ = {it["id"]: it for j in sorted(donnees["jours"])[-7:] for it in donnees["jours"][j]}.values()
    titres = [it.get("titre_fr") or it["titre"] for it in fiches_ if (it.get("note") or 0) >= 3 and not it.get("doublon_de") and not it.get("incoherent")]
    return [t for t in dict.fromkeys(titres) if not b.EVENEMENT.search(t) and not b.sujet_de(t, banque)]


def demander_texte(question: str) -> dict:
    import actualite
    return actualite._appel_modele(MODELE_MANQUES, os.environ["OPENROUTER_API_KEY"])(question)


def proposer_themes(manquants: list[str], banque: dict, themes: dict, appel_texte=demander_texte) -> dict[str, dict]:
    """Les thèmes nouveaux proposés par le modèle, gardés seulement s'ils sont bien formés et servent au moins un titre."""
    if not manquants:
        return {}
    try:
        rep = appel_texte(CONSIGNE_MANQUES.format(titres="\n".join(f"- {t}" for t in manquants[:80]), connus=", ".join([*themes, *(n for n in banque if n not in themes)]), maxi=NOUVEAUX_THEMES))
    except Exception as err:  # noqa: BLE001 — jamais bloquant : les thèmes connus sont servis quand même
        print(f"Thèmes manquants : pas de réponse ({type(err).__name__})")
        return {}
    pris = {sans_accents(m) for t in themes.values() for m in t["mots"]} | {sans_accents(n) for n in [*themes, *banque]}
    nouveaux: dict[str, dict] = {}
    for t in (rep or {}).get("themes") or []:
        nom = str(t.get("nom") or "").strip()
        mots = [str(m).strip() for m in t.get("mots") or [] if len(str(m).strip()) >= 4 and not b.EVENEMENT.search(str(m)) and sans_accents(str(m).strip()) not in pris]
        recherches = [str(q).strip().lstrip("+") for q in t.get("recherches") or [] if str(q).strip()][:3]
        fiche = {"mots": mots[:8], "recherches": ["+" + q for q in recherches], "auto": dt.date.today().isoformat()}
        if not nom or len(nom) > 30 or sans_accents(nom) in pris or not mots or not recherches \
                or not any(b.sujet_de(x, {nom: {"type": "lieu", "photos": [], **fiche}}) for x in manquants):
            continue
        nouveaux[nom] = fiche
        pris |= {sans_accents(nom), *map(sans_accents, mots)}
        print(f"Thème manquant : {nom} ({', '.join(fiche['mots'])})")
    return dict(list(nouveaux.items())[:NOUVEAUX_THEMES])


def themes_a_servir(titres: list[str], banque: dict, themes: dict, recherches: dict | None = None) -> list[str]:
    """Les thèmes cités cette semaine et incomplets : d'abord ceux qui ne peuvent pas encore servir (moins de trois photos), puis les plus cités."""
    essai = {n: {"type": "lieu", "photos": [], **t} for n, t in themes.items()}
    citations = collections.Counter(b.sujet_de(t, essai) for t in titres if not b.EVENEMENT.search(t) and (b.sujet_de(t, banque) or "") in ("", *themes))
    nb = lambda n: len(banque.get(n, {}).get("photos", []))     # noqa: E731
    manque = [n for n in themes if citations[n] and nb(n) < PHOTOS_PAR_THEME and not en_pause(f"thème {n}", recherches or {})]
    return sorted(manque, key=lambda n: (nb(n) >= b.THEME_MIN, -citations[n], nb(n)))[:THEMES_PAR_JOUR]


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


QUESTION_PERSONNE = ("Cette image doit illustrer un article sur une personnalité, sur un site d'information. Convient-elle ? Non si l'on peut y lire un texte, "
                     "un slogan ou le nom ou le logo d'un média, d'un parti ou d'une marque (pupitre, affiche, mur, écran, vêtement) ; non si ce n'est pas une vraie photo "
                     "(dessin, pièce, montage) ; non si elle est floue, en noir et blanc, trop sombre ou ridicule ; "
                     "non si la tête ou le chapeau est coupé ou touche le bord, si la personne est petite, de dos ou cachée, si un objet ou quelqu'un de flou gêne au premier plan. Un drapeau, un insigne minuscule ou un texte illisible ne gênent pas. "
                     'Réponds en JSON : {"convient": true ou false, "raison": "une phrase courte"}')


def sans_texte(im) -> bool | None:
    """29 décembre 2026 : un pupitre « Le moment politique » et un mur de slogans étaient entrés ; le propriétaire ne veut aucun texte sur les photos."""
    return demander(im, QUESTION_PERSONNE)


def passe_partout(im, theme: str) -> bool | None:
    return demander(im, QUESTION_THEME.format(theme=theme))


def demander(im, question: str) -> bool | None:
    """L'avis de Gemini sur une photo ; None s'il ne répond pas (la photo attendra)."""
    cle = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not cle:
        return None
    petite = im.copy()
    petite.thumbnail((768, 768))
    tampon = io.BytesIO()
    petite.save(tampon, "JPEG", quality=80)
    corps = {"model": MODELE_THEME, "temperature": 0, "max_tokens": 600, "response_format": {"type": "json_object"}, "messages": [{"role": "user", "content": [
        {"type": "text", "text": question},
        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(tampon.getvalue()).decode()}}]}]}
    try:
        r = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", data=json.dumps(corps).encode(),
                                   headers={"Content-Type": "application/json", "Authorization": f"Bearer {cle}"})
        with openrouter.ouvrir(r) as f:
            rep = json.load(f)
            point_focal.noter_cout(rep, MODELE_THEME)
            avis = json.loads(rep["choices"][0]["message"]["content"])
        print(f"    {'oui' if avis['convient'] else 'non'} : {str(avis.get('raison', ''))[:110]}")
        return bool(avis["convient"])
    except Exception as err:  # noqa: BLE001
        print(f"    sans avis ({type(err).__name__})")
        return None


def enrichir_themes(banque: dict, refus: dict, titres: list[str], themes: dict, dossier: Path, interroger=appel, lire_image=None, juger=passe_partout,
                    maxi: int = PHOTOS_PAR_THEME, choisis: list[str] | None = None, recherches: dict | None = None, regards: int = 10 ** 6) -> int:
    from PIL import Image, ImageOps
    n, annee, echecs = 0, dt.date.today().year, 0
    a_faire = choisis or themes_a_servir(titres, banque, themes, recherches)
    for rang, nom in enumerate(a_faire):
        reserve = regards - regards // (len(a_faire) - rang)        # chacun sa part : la Russie avait pris neuf regards sur douze (2 janvier 2027)
        fiche = banque.setdefault(nom, {"type": "theme", "photos": []})
        fiche.update({k: v for k, v in themes[nom].items() if k not in ("recherches", "auto")})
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
        essais, avant, non_lues = 0, n, 0
        for f in (infos[x] for x in dict.fromkeys(ordre) if x in infos):
            if len(fiche["photos"]) >= maxi or essais >= 9 or regards <= reserve:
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
                non_lues += 1
                continue
            print(f"  ? {f['nom'][:80]}")
            avis = 0.7 <= im.width / im.height <= 2.2 and not deja_vue(im, [d / p["fichier"] for p in fiche["photos"] for d in {b.DOSSIER, dossier}])
            if avis:
                regards -= 1
                avis = juger(im, nom)
            if avis is None:
                continue
            if not avis:
                refus[f["nom"]] = f"{nom} : pas passe-partout, ou déjà vue"
                continue
            enregistrer(im, banque, nom, f, dossier)
            n += 1
        if n == avant and essais and not non_lues and recherches is not None:
            mettre_en_pause(f"thème {nom}", recherches, PAUSE_THEME)        # rien de bon : les autres thèmes ont leur tour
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


def belle_en_large(im) -> bool:
    with tempfile.NamedTemporaryFile(suffix=".jpg") as f:
        im.save(f.name, "JPEG", quality=90)
        return b.tient_en_large(Path(f.name))


def ajouter(banque: dict, nom: str, f: dict, octets: bytes, dossier: Path, large: bool = False) -> bool | None:
    """True : ajoutée ; False : refusée pour de bon ; None : bonne, mais trop serrée pour un cadre large (`large`)."""
    from PIL import Image, ImageOps
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(octets))).convert("RGB")
    if large and not belle_en_large(im):
        return None
    if im.width < LARGEUR_MIN or point_focal.nombre_de_visages(im) != 1 \
            or deja_vue(im, [rep / p["fichier"] for p in banque[nom]["photos"] for rep in {b.DOSSIER, dossier}]):
        return False
    avis = sans_texte(b.recadrer(im, b.CADRES[0], point_focal.point_auto(im))[0] if large else im)      # en large : jugée comme le lecteur la verra
    if avis is None:
        raise OSError("sans avis")
    if avis:
        enregistrer(im, banque, nom, f, dossier)
    return avis


def enrichir(banque: dict, refus: dict, titres: list[str], dossier: Path, ajoutees: list[str], interroger=appel, lire_image=telecharger,
             recherches: dict | None = None) -> None:
    """Un site occupé pour une personne n'arrête plus la journée : on passe à la suivante, et l'on renonce après trois refus de suite."""
    recherches = {} if recherches is None else recherches
    echecs = 0
    for nom in nouveaux_noms(titres, banque, recherches):
        try:
            vivante, echecs = personne_vivante(nom, interroger), 0
        except Sature as err:
            print(f"{nom} : pas de réponse ({err})")
            echecs += 1
            if echecs == 3:
                raise
            continue
        if vivante:
            print(f"Nouveau sujet : {nom}")
            banque[nom] = {"type": "personne", "mots": [nom], "photos": []}
        else:
            mettre_en_pause(nom, recherches, PAUSE_PAS_UNE_PERSONNE)
    connues = {urllib.parse.unquote(p["origine"]) for s in banque.values() for p in s["photos"]}
    servis, echecs = a_servir(titres, banque, recherches), 0
    for nom, citations in servis:
        libres, larges = droit(citations) - len(banque[nom]["photos"]), manque_de_larges(banque[nom], citations)
        place = max(libres, larges)
        retenues = banque[nom].get("a_prendre", [])           # photos déjà choisies à l'œil : elles passent en premier
        try:
            trouvees, echecs = fiches([x for x in dict.fromkeys(retenues + candidates(nom, interroger, citations)) if x not in refus], interroger), 0
        except Sature as err:
            print(f"{nom} : pas de réponse ({err})")
            echecs += 1
            if echecs == min(3, len(servis)):
                raise
            continue
        except Exception as err:  # noqa: BLE001 — une réponse inattendue pour une personne ne prive pas les autres (29 décembre 2026)
            print(f"{nom} : réponse inattendue ({type(err).__name__}: {str(err)[:80]})")
            continue
        trouvees.sort(key=lambda f: (f["nom"] not in retenues, f["largeur"] <= f.get("hauteur", 0)))      # en largeur d'abord
        print(f"{nom} : {citations} citations, {place} place(s), {len(trouvees)} photo(s) à examiner")
        avant, non_lues = len(ajoutees), 0
        for f in trouvees:
            if len(ajoutees) >= PAR_JOUR or place <= 0:
                break
            if urllib.parse.unquote(f["origine"]) in connues or not acceptable(f, dt.date.today()):
                continue
            try:
                octets = lire_image(f["image"])
                bonne = ajouter(banque, nom, f, octets, dossier, large=larges > 0 or libres <= 0)
                if bonne is None and libres > 0:          # un portrait serré vaut mieux que rien (Sébastien Lecornu : sept photos trouvées, aucune gardée, 1er janvier 2027)
                    bonne = ajouter(banque, nom, f, octets, dossier)
            except Exception as err:  # noqa: BLE001 — image non servie : on réessaiera demain
                print(f"  photo non lue ({type(err).__name__}) : {f['nom'][:70]}")
                non_lues += 1
                continue
            if bonne:
                ajoutees.append(f["nom"])
                if f["nom"] in retenues:
                    retenues.remove(f["nom"])
                place, libres = place - 1, libres - 1
                print(f"  + {f['nom'][:80]} · {credit(f)}")
            elif bonne is False:
                refus[f["nom"]] = f"{nom} : pas un visage seul, déjà vue, ou un texte sur la photo"
        if len(ajoutees) == avant and not non_lues and len(ajoutees) < PAR_JOUR:
            mettre_en_pause(nom, recherches, PAUSE_VAINE)


def main(argv: list[str]) -> int:
    essai = "--essai" in argv
    dossier = Path("/tmp/banque-essai") if essai else b.DOSSIER
    banque, refus, recherches = b._lire(b.BANQUE), b._lire(REFUS), b._lire(RECHERCHES)
    donnees = json.loads(ACTUALITE.read_text(encoding="utf-8"))
    titres = titres_recents(donnees)
    ajoutees: list[str] = []
    themes = b._lire(THEMES)
    choisis = [n.strip() for n in os.environ.get("THEMES", "").split(",") if n.strip() in themes]      # demandés à la main : les portraits attendent
    try:
        if not choisis:
            enrichir(banque, refus, titres, dossier, ajoutees, recherches=recherches)
    except Sature as err:
        print(f"Arrêt pour aujourd'hui, site saturé ({err}).")
    n_themes = 0
    try:
        if not choisis and os.environ.get("OPENROUTER_API_KEY"):
            themes.update(proposer_themes(titres_sans_photo(donnees, banque), banque, themes))
        n_themes = enrichir_themes(banque, refus, titres, themes, dossier, juger=(lambda im, nom: True) if essai else passe_partout,
                                   maxi=PHOTOS_PAR_THEME + (3 if essai else 0), choisis=choisis, recherches=recherches,      # essai : gratuit, le tri se fait à l'œil
                                   regards=10 ** 6 if choisis else REGARDS_PAR_JOUR)
    except Sature as err:
        print(f"Thèmes : arrêt pour aujourd'hui, site saturé ({err}).")
    banque = {n: s for n, s in banque.items() if s["photos"]}
    if essai:
        dossier.mkdir(parents=True, exist_ok=True)
        (dossier / "banque.json").write_text(json.dumps(banque, ensure_ascii=False, indent=1), encoding="utf-8")
        (dossier / "refus.json").write_text(json.dumps(refus, ensure_ascii=False, indent=1), encoding="utf-8")
    else:
        THEMES.write_text("{\n" + ",\n".join(f" {json.dumps(n, ensure_ascii=False)}: {json.dumps(t, ensure_ascii=False)}" for n, t in themes.items()) + "\n}\n", encoding="utf-8")      # une ligne par thème
        b.BANQUE.write_text(json.dumps(banque, ensure_ascii=False, indent=1), encoding="utf-8")
        recherches = {n: j for n, j in recherches.items() if en_pause(n, recherches)}
        RECHERCHES.write_text(json.dumps(recherches, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        REFUS.write_text(json.dumps(refus, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Banque : {len(ajoutees)} portrait(s) et {n_themes} photo(s) de thème ajoutés, {sum(len(s['photos']) for s in banque.values())} photos pour {len(banque)} sujets.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
