"""« Décryptage » : un article d'information court, écrit à partir de faits vérifiés (demande du propriétaire, 24 décembre 2026).

Sans --auto : un brouillon dans data/decryptages/brouillons/. Avec --auto (workflow) : publication si tous les contrôles passent
(accord du propriétaire, 24 décembre 2026). Interrupteur : "actif" dans data/decryptage.json.

Contrôle anti-hallucinations, dans l'ordre :
1. DeepSeek relève les faits dans les articles sources, chacun avec la phrase exacte qui le prouve ; Gemini cherche les confirmations ;
2. le programme vérifie que chaque phrase existe mot pour mot dans sa source ; un fait n'est gardé que s'il est prouvé par deux médias
   différents (ou une source officielle), ses nombres compris, avec leur unité (« 340 milliards » n'est pas « 340 millions ») ;
3. des repères (ce qu'est la chose, comment elle marche) sont tirés de Wikipédia, avec la même exigence de phrase exacte ;
   ils expliquent, mais ne comptent pas parmi les faits d'actualité exigés ;
4. Gemini relit chaque fait face à ses preuves et écarte ceux qu'elles n'établissent pas ;
5. Gemini rédige à partir des seuls faits gardés, en citant ceux de chaque paragraphe ;
6. le programme refuse tout nombre, nom propre, attribution, supposition ou citation absents des faits ;
7. DeepSeek puis Gemini relisent phrase par phrase : une seule objection suffit. Trois rédactions au plus, puis retrait des phrases
   contestées et nouveau contrôle complet. Un article qui ne passe pas n'est jamais publié.

Usage : python3 scripts/edition/decryptage.py [--sujet IDENTIFIANT | --auto]
"""
from __future__ import annotations

import argparse
import datetime as dt
import functools
import json
import os
import re
import sys
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
from generate_daily_edition import GenerationError, call_openrouter, fetch_source_full_text, strip_markdown_json_fence  # noqa: E402
import decryptage_publication as publication  # noqa: E402
import dates_texte  # noqa: E402
import pedagogie  # noqa: E402
import redaction_claude  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent.parent
ACTUALITES = ROOT / "data" / "actualites.json"
REGLAGE = ROOT / "data" / "decryptage.json"      # {"actif": true} : l'interrupteur de la publication automatique
APERCUS = ROOT / "editorial-previews"
HEURE_MIN, MIDI = 6, 12                         # deux rendez-vous (propriétaire, 31 décembre 2026) : le passage de 7 h prépare l'article de 11 h, ceux de
                                               # l'après-midi l'article de 17 h 30. Le second ne paraît que sur une nouvelle majeure (NOTE_SECOND).
NOTE_SECOND = 5
DEPENSE_MAX = 0.15                               # $ par jour pour le décryptage seul (faits et vérification, environ 0,08 $ ; Claude écrit sur le forfait).
                                               # Les autres tâches ne comptent plus : elles l'avaient bloqué le 30 décembre 2026 (remarque du propriétaire)
SUJETS_PAR_PASSAGE = 2                         # essais au plus à chaque passage (un seul article par demi-journée), pour borner le coût
SUJETS_PAR_JOUR = 4                            # après un refus, les passages suivants de la journée essaient d'autres sujets
SPECULATION = re.compile(r"\b(?:pourrai(?:t|ent)|devrai(?:t|ent)|risque(?:nt)? de|laisse présager|interroge(?:nt)? sur|reste à savoir)\b", re.I)
BROUILLONS = ROOT / "data" / "decryptages" / "brouillons"

RELEVEUR = "deepseek/deepseek-v4-flash"          # choix du sujet et relevé des faits
REDACTEUR = "google/gemini-3.7-flash"           # rédaction de secours (choix du 24 décembre 2026) : Claude écrit d'abord, sur le forfait (29 décembre 2026)
TOURS, RETOUCHES = 6, 2                        # relectures au plus ; les deux premières corrigent les phrases contestées, les suivantes les retirent (Claude : premier jet et première correction)
HEURE_LIMITE = 17                              # l'édition de demain passe avant le décryptage, mais on ne l'attend pas au-delà
CONTROLEUR = "google/gemini-3.7-flash"          # confirme les faits ; relit aussi l'article, après DeepSeek
RELECTEURS = (RELEVEUR, CONTROLEUR)             # deux modèles différents : le rédacteur n'est jamais seul juge de son texte
MEDIAS_MIN = 3                                  # trois médias au moins, à la présélection comme à la lecture
SOURCES_MAX = 8                                 # articles lus par sujet : borne le coût (une confirmation par article)
TEXTE_MAX = 8000                                 # signes lus par article : assez pour un programme en liste, sans alourdir chaque appel
FAITS_MIN = 6                                   # en dessous, pas assez de matière vérifiée pour un article
RECOUPES_MIN = 4                                # avant tout appel au modèle cher : faits déjà prouvés par deux médias dès le relevé (essais du 26 décembre 2026 : 2 pour un sujet refusé faute de sources, 7 à 21 pour les autres)
REPERES_MIN = 2                                 # sans repères, l'article raconte mais n'explique pas : il n'est pas publié
MOTS_MIN = 350                                  # en dessous, après retraits, il ne reste pas un article
EXCLUS = {"sport"}
RENVOI = re.compile(r"\W*(?:(?:mais|or|reste que|pourtant|ainsi|en face|de son côté)\W+)?(?:ils?|elles?|ce(?:t|tte|s|lui|lle|ux|la)?|c['’]|leurs?|sa|son|ses|le ministère|le ministre)\b", re.I)
OPINION = re.compile(r"^\W*(?:édito|éditorial|tribune|opinion|chronique|billet|entretien|interview|en direct|live)\b", re.I)
DECES = re.compile(r"\b(?:mort|morte|meurt|décès|décédée?|obsèques|hommages?)\b", re.I)
OFFICIELS = ("gouv.fr", "elysee.fr", "legifrance.gouv.fr", "conseil-constitutionnel.fr", "senat.fr", "assemblee-nationale.fr",
             "europa.eu", "insee.fr", "banque-france.fr", "service-public.fr")
REFERENCE = ("wikipedia.org", "vikidia.org")                     # pour les repères seulement (définitions, fonctionnement), jamais pour l'actualité


# ---------------------------------------------------------------------------
# Contrôles par le programme (aucun modèle)
# ---------------------------------------------------------------------------
normaliser = publication.normaliser


UNITES = [("G", r"milliards?|billions?|bn|md"), ("M", r"millions?|mn"), ("T", r"trillions?"), ("%", r"%|pour cent|per ?cent|pc")]
EN_LETTRES = {m: str(n) for n, m in enumerate("trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize".split(), 3)}
EN_LETTRES.update({"vingt": "20", "trente": "30", "quarante": "40", "cinquante": "50", "soixante": "60", "cent": "100"})
IN_LETTERS = {m: str(n) for n, m in enumerate("three four five six seven eight nine ten eleven twelve".split(), 3)}


def nombres(texte: str) -> set[str]:
    """Les nombres écrits en chiffres, avec leur unité, sous une forme comparable : « 1 500 » = « 1,500 » ; « 340 milliards » = « 340bn »."""
    t = unicodedata.normalize("NFKC", texte or "").lower()
    t = re.sub(r"(?<=\d)[ \u00a0\u202f](?=\d{3}(?!\d))", "", t)
    t = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", t)
    t = re.sub(r"(?<![\d.,])([1-9]\d{0,2})((?:\.\d{3})+)(?![\d.,]\d|\d)", lambda m: m[1] + m[2].replace(".", ""), t)   # « 450.000 » des dépêches
    trouves = set()
    for m in re.finditer(r"\d+(?:[.,]\d+)?", t):
        unite = next((u for u, motif in UNITES if re.match(rf"[\s-]?(?:{motif})(?!\w)", t[m.end():])), "")
        trouves.add(m.group().replace(",", ".") + unite)
    return trouves


def nombres_en_lettres(texte: str) -> set[str]:
    """« douze » → 12 (à partir de trois : « deux » est trop courant pour prouver quoi que ce soit). Hors « pour cent »."""
    mots = re.findall(r"\w+", re.sub(r"p(?:our|er) ?cent", " ", normaliser(texte)))
    return {EN_LETTRES.get(m) or IN_LETTERS.get(m) for m in mots} - {None}


def citation_presente(citation: str, texte: str) -> bool:
    c = normaliser(citation).strip(' ."')
    return len(c) >= 15 and c in normaliser(texte)


def noms_propres(texte: str) -> set[str]:
    """Les mots à majuscule qui ne commencent pas une phrase."""
    noms = set()
    for phrase in re.split(r"(?<=[.!?…])\s+|\n", texte or ""):
        mots = re.findall(r"[^\W\d_]+(?:-[^\W\d_]+)*", re.sub(r"\b[ldsnjmtc]['’]|\bqu['’]", " ", phrase, flags=re.I))
        noms |= {m for m in mots[1:] if m[0].isupper() and len(m) > 2}
    return noms


MEME_MEDIA = {"bbc.co.uk": "bbc.com", "francetvinfo.fr": "franceinfo.fr", "francetv.fr": "franceinfo.fr", "leparisien.com": "leparisien.fr"}


def media(url: str) -> str:
    """Le média derrière une adresse. Deux adresses du même groupe ne comptent que pour un."""
    morceaux = urlsplit(url).netloc.lower().split(".")
    garder = 3 if len(morceaux) > 2 and morceaux[-2] in ("co", "com", "org", "net") and len(morceaux[-1]) == 2 else 2
    nom = ".".join(morceaux[-garder:])
    return MEME_MEDIA.get(nom, nom)


def officiel(url: str) -> bool:
    hote = urlsplit(url).netloc.lower()
    return any(hote == d or hote.endswith("." + d) for d in OFFICIELS + REFERENCE)


@functools.lru_cache(maxsize=1)
def medias_connus() -> dict[str, str]:
    """Les médias suivis par la veille : adresse → nom à écrire dans l'article."""
    import veille_flux
    return {media(x["url"]): x["media"] for x in reversed(veille_flux.SOURCES) if x.get("media")}


def faits_confirmes(faits: list[dict], sources: list[dict], seul: bool = False) -> list[dict]:
    """Garde un fait si des phrases réellement présentes dans les sources le prouvent : deux médias différents, ou une source
    officielle ; et chacun de ses nombres figure dans ces preuves chez deux médias (ou chez la source officielle).
    Avec `seul`, un fait rapporté en entier par un seul média suivi par la veille est gardé aussi, marqué du nom de ce média :
    l'article devra le nommer. Sans cela, le détail d'un programme ou d'une loi disparaissait (24 décembre 2026)."""
    gardes = []
    for f in faits:
        preuves = [(p["source"], p["citation"]) for p in f.get("preuves") or []
                   if isinstance(p, dict) and isinstance(p.get("source"), int) and 0 <= p["source"] < len(sources)
                   and citation_presente(p.get("citation", ""), sources[p["source"]]["texte"])]
        preuves = list(dict.fromkeys(preuves))
        sur_officiel = [c for i, c in preuves if officiel(sources[i]["url"])]
        medias = {media(sources[i]["url"]) for i, _ in preuves}
        solide = (sur_officiel or len(medias) >= 2) and all(
            n in nombres(" ".join(sur_officiel)) or len({media(sources[i]["url"]) for i, c in preuves if n in nombres(c)}) >= 2
            for n in nombres(f["fait"]))
        auteur = None
        if not solide and seul:
            auteur = next((m for m in sorted(medias) if m in medias_connus() and nombres(f["fait"]) <= nombres(
                " ".join(c for i, c in preuves if media(sources[i]["url"]) == m))), None)
            preuves = [(i, c) for i, c in preuves if media(sources[i]["url"]) == auteur]
        if solide or auteur:
            gardes.append({"id": len(gardes) + 1, "fait": f["fait"], "preuves": [{"source": i, "citation": c} for i, c in preuves]}
                          | ({"media": medias_connus()[auteur]} if auteur else {}))
    return gardes


def phrases(texte: str) -> list[str]:
    return [x for x in re.split(r"(?<=[.!?…])\s+", texte or "") if x]


def structure_valable(article) -> bool:
    """Le modèle a-t-il rendu un article complet ? Sinon rien ne sert de le contrôler."""
    try:
        return (all(isinstance(article[c], str) and article[c].strip() for c in ("titre", "chapeau")) and len(article["sections"]) >= 2
                and all(isinstance(s["intertitre"], str) and s["intertitre"].strip() and s["paragraphes"] for s in article["sections"])
                and all(isinstance(p["texte"], str) and p["texte"].strip() and isinstance(p["faits"], list)
                        for s in article["sections"] for p in s["paragraphes"])
                and all(isinstance(m["terme"], str) and isinstance(m["definition"], str) for m in article.get("lexique", [])))
    except (KeyError, TypeError, AttributeError):
        return False


def problemes_du_texte(article: dict, faits: list[dict], sources: list[dict]) -> list[str]:
    """Contrôle par le programme, phrase par phrase. Chaque souci s'écrit « phrase : raison » (elaguer s'en sert)."""
    if not structure_valable(article):
        return ["article incomplet : titre, chapeau, deux parties au moins et paragraphes avec leurs faits"]
    par_id = {f["id"]: f for f in faits}

    def matiere(ids):
        return " ".join(par_id[i]["fait"] + " " + " ".join(p["citation"] for p in par_id[i]["preuves"]) for i in ids)

    tous = set(par_id)
    soucis_source: list[str] = []
    blocs = [("titre", article["titre"], tous), ("chapeau", article["chapeau"], tous)]
    for s in article["sections"]:
        blocs.append(("intertitre", s["intertitre"], tous))
        blocs += [("paragraphe", p["texte"], {i for i in p["faits"] if i in tous}) for p in s["paragraphes"]]
    blocs += [("lexique", f'{m["terme"]} {m["definition"]}', tous) for m in article.get("lexique", [])]
    surs = prouves(faits)
    for s in article["sections"]:                 # un fait d'un seul média : la partie qui l'emploie nomme ce média
        partie = normaliser(s["intertitre"] + " " + " ".join(p["texte"] for p in s["paragraphes"]))
        for p in s["paragraphes"]:
            muets = sorted({par_id[i]["media"] for i in p["faits"] if i in tous and par_id[i].get("media")
                            and normaliser(par_id[i]["media"]) not in partie})
            for m in muets:          # seulement la phrase qui en dépend : au moins deux mots que ce média est seul à donner
                propres = set().union(*(mots_pleins(par_id[i]["fait"]) for i in p["faits"] if i in tous and par_id[i].get("media") == m)) - surs - mots_pleins(m)
                soucis_source += [f"{x} : média à nommer dans cette partie, « selon {m} »" for x in phrases(p["texte"]) if len(mots_pleins(x) & propres) >= 2]
    textes_sources = normaliser(" ".join(s["texte"] for s in sources))
    connus = set(re.findall(r"[^\W\d_]+(?:-[^\W\d_]+)*", normaliser(matiere(tous))))
    soucis = list(soucis_source)
    for nom, texte, ids in blocs:
        if not ids:
            soucis += [f"{x} : aucun fait cité" for x in phrases(texte)]
            continue
        appui = normaliser(matiere(ids))
        chiffres = nombres(matiere(ids))
        en_lettres = {re.sub(r"\D+$", "", n) for n in chiffres} | nombres_en_lettres(matiere(ids))
        for x in phrases(texte):
            raisons = [f"nombre « {n} » absent des faits cités" for n in sorted(nombres(x) - chiffres)]
            raisons += [f"nombre « {n} » (en lettres) absent des faits cités" for n in sorted(nombres_en_lettres(x) - en_lettres)]
            if nom != "lexique":
                raisons += [f"nom « {m} » absent des faits" for m in sorted(noms_propres(x)) if normaliser(m) not in connus]
            # « selon X » ajouté après coup : accepté seulement si un fait cité le dit avec les mêmes mots.
            for prefixe, qui in re.findall(r"\b(selon|d['’]après) ([^,.;:]{2,40})", x, flags=re.I):
                if f"{normaliser(prefixe)} {normaliser(qui)}" not in appui:
                    raisons.append(f"attribution « {prefixe} {qui} » absente des faits")
            raisons += [f"date à corriger, {d.replace(' : ', ', ')}" for d in dates_texte.defauts(x)]
            raisons += [f"supposition « {mot} » absente des faits" for mot in SPECULATION.findall(x) if normaliser(mot) not in appui]
            raisons += [f"citation « {c[:40]} » introuvable dans les sources" for c in re.findall(r"[«\"“]\s*([^«»\"“”]{8,}?)\s*[»\"”]", x)
                        if normaliser(c) not in textes_sources]
            soucis += [f"{x} : {r}" for r in raisons]
    return soucis


def mots_pleins(texte: str) -> set[str]:
    return {m[:6] for m in re.findall(r"[^\W_]{4,}|\d+", normaliser(texte))} - {"selon"}


def prouves(faits: list[dict]) -> set[str]:
    return set().union(*(mots_pleins(f["fait"]) for f in faits if not f.get("media")))


def sans_redites(faits: list[dict]) -> list[dict]:
    """Retire les faits d'un seul média que des faits recoupés disent déjà : en double, ils réclamaient un « selon X » inutile (1er janvier 2027)."""
    surs = prouves(faits)
    def redit(f):
        siens = mots_pleins(f["fait"].removeprefix(f"Selon {f['media']} : ")) - mots_pleins(f["media"])
        return len(siens & surs) >= .85 * len(siens)
    return [dict(f, id=n) for n, f in enumerate((f for f in faits if not f.get("media") or not redit(f)), 1)]


def rejets_de(soucis: list[str]) -> list[str]:
    return [x for x in (normaliser(re.split(r" : (?!.* : )| - ", x)[0]).strip(' ."\'') for x in soucis) if len(x) >= 8]


def elaguer(article: dict, soucis: list[str]) -> dict:
    """Dernier recours : retire les phrases et définitions contestées. Retirer ne peut rien inventer."""
    rejets = rejets_de(soucis)

    def conteste(texte):
        t = normaliser(texte).strip(' ."\'')
        return any(r in t or t in r for r in rejets)

    a = json.loads(json.dumps(article))
    if not structure_valable(a):
        return a
    orphelin = False                              # après un retrait, « Il », « Cette mesure »… ne renvoient plus à rien : retirés aussi
    for sec in a["sections"]:
        for p in sec["paragraphes"]:
            gardees = []
            for x in phrases(p["texte"]):
                if conteste(x) or orphelin and RENVOI.match(x):
                    orphelin = True
                else:
                    orphelin = False
                    gardees.append(x)
            p["texte"] = " ".join(gardees)
        sec["paragraphes"] = [p for p in sec["paragraphes"] if p["texte"]]
    a["sections"] = [x for x in a["sections"] if x["paragraphes"]]
    a["lexique"] = [m for m in a.get("lexique", []) if not conteste(m["terme"] + " " + m["definition"])
                    and normaliser(m["terme"]) not in rejets and not conteste(m["definition"])]
    return a


def longueur(article: dict) -> int:
    return len(" ".join([article.get("chapeau", "")] + [p["texte"] for s in article.get("sections", []) for p in s["paragraphes"]]).split())


def candidats(items: list[dict], deja: set[str], jours: tuple = (), note: int = 4) -> list[dict]:
    # Un événement culturel marquant (note 5 de « Monde & Culture ») peut avoir son article, même s'il pèse moins que la politique (propriétaire, 31 décembre 2026).
    import culture
    marquants = {i for i, x in culture.lire().items() if x.get("interet") == 5} if note <= 4 else set()
    jours = jours or (max((x.get("date") or "" for x in items), default=""),)
    bons = [x for x in items
            if x.get("date") in jours and not x.get("doublon_de") and not x.get("incoherent") and x["id"] not in deja
            and ((x.get("importance_note") or 0) >= note or x["id"] in marquants) and x.get("domaine_slug") not in EXCLUS
            and len([m for m in (x.get("source") or "").split(",") if m.strip()]) >= MEDIAS_MIN
            and len({media(u) for u in x.get("liens") or []}) >= 2 and not DECES.search(x.get("titre", "")) and not OPINION.search(x.get("titre", ""))]
    return sorted(bons, key=lambda x: (-(x.get("importance_note") or 0), x.get("zone") == "international"))


mots_du_titre = publication.mots_du_titre


def liens_du_sujet(sujet: dict, items: list[dict]) -> list[str]:
    """Les liens du sujet, plus ceux des fiches du même événement (elles partagent au moins un article source), un par média d'abord."""
    miens = list(sujet.get("liens") or []) + list(sujet.get("a_lire") or [])
    for x in items:
        meme = set(x.get("liens") or []) & set(sujet.get("liens") or []) or (
            x.get("date") == sujet.get("date") and len(mots_du_titre(x) & mots_du_titre(sujet)) >= 3)
        if x["id"] != sujet["id"] and meme:
            miens += (x.get("liens") or []) + (x.get("a_lire") or [])
    uniques = list(dict.fromkeys(miens))
    premiers = list({media(u): u for u in reversed(uniques)}.values())[::-1]
    return premiers + [u for u in uniques if u not in premiers]


# ---------------------------------------------------------------------------
# Appels aux modèles
# ---------------------------------------------------------------------------
def demander(prompt: str, modele: str, cle: str, temperature: float = 0.1, journal: list | None = None, effort: str = "low") -> dict:
    """Un appel, un objet JSON. Une réponse illisible est redemandée une fois, puis l'erreur remonte."""
    for essai in range(2):
        try:
            texte, usage = call_openrouter(prompt, modele, cle, temperature=temperature, max_tokens=16000, timeout=180, effort=effort)
            if journal is not None:
                journal.append({"modele": usage.get("model"), "cout": usage.get("cost")})
            r = texte if isinstance(texte, dict) else json.loads(strip_markdown_json_fence(texte))
            if isinstance(r, dict):
                return r
            raise ValueError("réponse sans objet JSON")
        except (ValueError, GenerationError):
            if essai:
                raise
    raise AssertionError("inatteignable")


def bloc_sources(sources: list[dict]) -> str:
    return "\n\n".join(f"### SOURCE {i} ({media(s['url'])})\n{s['texte']}" for i, s in enumerate(sources))


def choisir(liste: list[dict], cle: str, journal: list) -> dict:
    lignes = "\n".join(f"{i}. {x['titre']} — {x.get('resume', '')[:160]}" for i, x in enumerate(liste))
    r = demander("Choisis l'actualité qui a le plus besoin d'être EXPLIQUÉE à un lecteur français (règle, mécanisme, termes "
                 "techniques) et qui le concerne le plus. Réponds en JSON {\"numero\": n}.\n\n" + lignes, RELEVEUR, cle, journal=journal)
    n = r.get("numero")
    return liste[n] if isinstance(n, int) and 0 <= n < len(liste) else liste[0]


def classer(liste: list[dict], cle: str, journal: list, recents: list[str] = ()) -> list[dict]:
    """Les sujets à lire d'abord : ceux qui s'expliquent. Constat du 25 décembre 2026 : seuls les huit premiers sujets étaient ouverts, tous sur
    la même trêve ou une déclaration, et un nouveau médicament ou une loi sur les puces n'étaient jamais proposés."""
    if len(liste) < 3:
        return liste
    lignes = "\n".join(f"{i}. {x['titre']} — {x.get('resume', '')[:120]}" for i, x in enumerate(liste))
    try:
        r = demander("Voici des actualités. Classe les 8 qui méritent le plus un article d'EXPLICATION pour un lecteur français : une règle, une loi, un "
                     "médicament, une technologie, un mécanisme économique ou institutionnel que l'on comprend mal, une tradition, une religion ou un patrimoine mal connu. Écarte les cérémonies officielles, la météo, les "
                     "déclarations sans mesure concrète, les bilans d'accident ou de combat et les titres qui mêlent deux sujets. Une seule actualité par "
                     "affaire. Dans « deja », donne TOUS les numéros qui portent sur une affaire que nous avons déjà expliquée cette semaine, même sous un autre angle : "
                     + (" ; ".join(recents) or "aucune") + ". Réponds en JSON {\"numeros\": [n, …], \"deja\": [n, …]}, le meilleur d'abord.\n\n" + lignes, RELEVEUR, cle, journal=journal)
        deja = set(r.get("deja") or []) if recents else set()
        rangs = [n for n in dict.fromkeys(r.get("numeros") or []) if isinstance(n, int) and 0 <= n < len(liste) and n not in deja]
    except Exception as err:  # noqa: BLE001 — sans classement, l'ordre d'importance suffit
        print(f"classement indisponible ({type(err).__name__})", file=sys.stderr)
        rangs, deja = [], set()
    return [liste[n] for n in rangs] + [x for i, x in enumerate(liste) if i not in rangs and i not in deja]


RELEVES = (
    # L'essentiel : ce que plusieurs médias rapportent. C'est la base de l'article.
    "Relève 25 faits que DEUX SOURCES AU MOINS rapportent (ce qui s'est passé, pourquoi, qui dit quoi, qui critique et pourquoi, ce que la "
    "personne répond, ce que cela change, comment cela fonctionne) et donne une preuve par source. Écris le fait avec ce que les sources ont EN COMMUN, "
    "sans détail propre à une seule.",
    # Le détail : sans lui, l'article reste superficiel.
    "Relève 25 faits CONCRETS qui donnent le détail : mesures, chiffres, conditions, calendrier, conséquences pour les gens, raisons données par ceux qui "
    "critiquent. Couvre tous les domaines du sujet (dépenses, travail, retraites, santé, école, sécurité, immigration…) et puise dans toutes les sources, "
    "huit faits au plus par source. Quand une source énumère des mesures, choisis les plus importantes pour le public. Une seule preuve suffit.",
)


def extraire(sujet: dict, sources: list[dict], cle: str, journal: list) -> list[dict]:
    """Deux relevés séparés : demandés ensemble, le détail d'une source longue prenait la place des faits recoupés."""
    def releve(consigne: str) -> list[dict]:
        prompt = (
            f"Sujet : {sujet['titre']}\n{consigne}\nSi une information vient d'une partie prenante, le fait le dit (« SpaceX affirme que… »). "
            "Faits courts, en français naturel, jamais mot à mot, compréhensibles seuls (qui, quoi) : une seule information et un seul chiffre par fait ; deux mesures font deux faits. "
            "Une personne est toujours nommée avec sa fonction (« Jean Dupont, porte-parole de l'armée »), un organisme avec ce qu'il fait ; un sigle "
            "étranger est remplacé par sa traduction. Un mot anglais à plusieurs sens est traduit d'après le contexte (« lines » d'un réseau : ses "
            "connexions, pas la ligne de front). Relève aussi ce que répond chaque partie mise en cause. N'ajoute rien de tes connaissances. "
            "Pour chaque fait, donne la preuve : le numéro de la source et une phrase recopiée EXACTEMENT, caractère pour caractère, dans sa langue "
            "d'origine. Réponds en JSON {\"faits\": [{\"fait\": \"...\", \"preuves\": [{\"source\": 0, \"citation\": \"...\"}]}]}.\n\n"
            + bloc_sources(sources))
        faits: list[dict] = []
        for modele in (RELEVEUR, CONTROLEUR):      # le premier rend parfois un relevé vide : le second prend alors le relais
            try:
                r = demander(prompt, modele, cle, journal=journal)
            except (ValueError, GenerationError):
                continue
            faits = [f for f in r.get("faits") or [] if isinstance(f, dict) and isinstance(f.get("fait"), str) and f["fait"].strip()][:30]
            if len(faits) >= FAITS_MIN:            # le second modèle coûte dix fois plus : seulement si le relevé est presque vide
                break
        return faits
    with ThreadPoolExecutor(2) as fils:
        return [f for liste in fils.map(releve, RELEVES) for f in liste]


def lire_wikipedia(titre: str) -> dict | None:
    """Le résumé de la page française ; None si elle n'existe pas ou renvoie à des homonymes. Une demande à la fois, espacées :
    si Wikipédia demande de patienter (429), on attend le délai indiqué, une seule fois."""
    demande = Request("https://fr.wikipedia.org/api/rest_v1/page/summary/" + quote(titre.strip().replace(" ", "_"), safe=""),
                      headers={"User-Agent": publication.AGENT})
    for essai in range(2):
        time.sleep(1)
        try:
            with urlopen(demande, timeout=15) as r:
                page = json.load(r)
            if page.get("type") != "standard" or len(page.get("extract") or "") < 100:
                return None
            return {"url": page["content_urls"]["desktop"]["page"], "texte": page["extract"][:4000]}
        except HTTPError as err:
            if err.code != 429 or essai:
                return None
            attente = err.headers.get("Retry-After") or ""
            time.sleep(min(int(attente) if attente.isdigit() else 10, 30))
        except (OSError, ValueError, KeyError):
            return None
    return None


def lire_vikidia(titre: str) -> dict | None:
    """La même notion dans l'encyclopédie pour les 8-13 ans : plus simple encore, et disponible quand Wikipédia limite les demandes."""
    q = urlencode({"action": "query", "format": "json", "prop": "extracts", "exintro": 1, "explaintext": 1, "redirects": 1, "titles": titre.strip()})
    try:
        with urlopen(Request("https://fr.vikidia.org/w/api.php?" + q, headers={"User-Agent": publication.AGENT}), timeout=15) as r:
            page = next(iter(json.load(r)["query"]["pages"].values()))
        texte = page.get("extract") or ""
        return {"url": "https://fr.vikidia.org/wiki/" + quote(page["title"].replace(" ", "_")), "texte": texte[:4000]} if len(texte) >= 100 else None
    except (OSError, ValueError, KeyError, StopIteration):
        return None


def lire_encyclopedie(titre: str) -> dict | None:
    return lire_wikipedia(titre) or lire_vikidia(titre)


def reperes(sujet: dict, faits: list[dict], cle: str, journal: list, lire=lire_encyclopedie) -> tuple[list[dict], list[dict]]:
    """Ce qu'il faut savoir pour comprendre : (pages lues, repères avec leur phrase exacte). Vide si rien n'est trouvé."""
    r = demander(
        "Un lecteur qui n'a rien suivi lit cette actualité. Quelles notions doit-on lui expliquer pour qu'il comprenne le mécanisme et l'enjeu "
        "(technique, institution, règle, contexte) ? La première est la chose même dont parle le titre. Donne 5 titres d'articles de Wikipédia en français, du plus utile au moins utile. "
        "Pas de personnalité. Réponds en JSON {\"notions\": [\"...\"]}.\n\n"
        f"Sujet : {sujet['titre']}\n" + "\n".join(f["fait"] for f in faits), RELEVEUR, cle, journal=journal)
    pages = [p for t in (r.get("notions") or [])[:5] if isinstance(t, str) and (p := lire(t))][:4]
    if not pages:
        return [], []
    r = demander(
        f"Actualité : {sujet['titre']}\nDans ces pages d'encyclopédie, relève au plus 8 repères simples qui aident un débutant à comprendre cette "
        "actualité : ce que c'est, à quoi ça sert, comment ça marche. Phrases courtes, mots de tous les jours, sans chiffre inutile. "
        "N'ajoute rien de tes connaissances. Pour chaque repère, recopie EXACTEMENT la phrase de la page qui l'établit. Réponds en JSON "
        "{\"faits\": [{\"fait\": \"...\", \"preuves\": [{\"source\": 0, \"citation\": \"...\"}]}]}.\n\n" + bloc_sources(pages),
        CONTROLEUR, cle, journal=journal)
    trouves = [f for f in r.get("faits") or [] if isinstance(f, dict) and isinstance(f.get("fait"), str) and f["fait"].strip()]
    return pages, faits_confirmes(trouves[:8], pages)


LOT_VERIF = 8                                   # au-delà, le relecteur oublie des preuves : les faits lui sont remis par petits lots


def verifier_faits(faits: list[dict], sources: list[dict], cle: str, journal: list, seul: bool = False) -> list[dict]:
    """Une phrase peut exister dans la source sans établir le fait. Chaque preuve est relue ; les mauvaises sont retirées, et le fait
    doit encore remplir la règle des deux médias avec celles qui restent."""
    def contexte(p: dict) -> str:
        """Ce qui précède la phrase dans l'article : dit de qui parlent « le candidat » ou « il »."""
        texte = sources[p["source"]]["texte"]
        n = texte.find(p["citation"][:40])
        return re.sub(r"\s+", " ", texte[:200] + " […] " + texte[max(0, n - 250):n]) if n > 0 else ""

    def lot(groupe: list[dict]) -> set[str]:
        lignes = [f"FAIT {f['id']} : {f['fait']}\n" + "\n".join(
            f"  preuve {f['id']}.{n} : « {p['citation']} »\n    (contexte, pour savoir de qui on parle : {contexte(p)})" for n, p in enumerate(f["preuves"]))
            for f in groupe]
        r = demander(
            "Pour chaque preuve, dis si la phrase citée établit le fait : même sens, mêmes personnes, mêmes chiffres, mêmes dates, même degré de "
            "certitude (une accusation, une annonce ou une prévision n'est pas un fait acquis). Le contexte dit de qui et de quoi parle la "
            "phrase : ne refuse pas parce qu'un nom, une fonction ou le thème ne figure que là. Une formulation différente de même sens est "
            "acceptée. En revanche, un chiffre, une date, une décision ou une position absents de la phrase citée est un refus. Rends un verdict pour CHAQUE preuve, sans en oublier. Réponds en JSON "
            "{\"verdicts\": {\"1.0\": \"oui\", \"1.1\": \"non : ce qui manque\"}}.\n\n" + "\n".join(lignes), CONTROLEUR, cle, journal=journal)
        v = r.get("verdicts")
        return {str(k) for k, x in v.items() if str(x).strip().lower().startswith("oui")} if isinstance(v, dict) else set()
    with ThreadPoolExecutor(4) as fils:
        bonnes = set().union(*fils.map(lot, [faits[n:n + LOT_VERIF] for n in range(0, len(faits), LOT_VERIF)]))
    return faits_confirmes([dict(f, preuves=[p for n, p in enumerate(f["preuves"]) if f"{f['id']}.{n}" in bonnes]) for f in faits], sources, seul)


def confirmer(faits: list[dict], sources: list[dict], cle: str, journal: list) -> list[dict]:
    """Une question par source : interrogé sur toutes à la fois, le modèle oublie des confirmations."""
    liste = "\n".join(f"{i}. {f['fait']}" for i, f in enumerate(faits))

    def question(source):
        return demander(
            "Pour chaque fait numéroté, cherche dans le texte une phrase qui l'établit entièrement (mêmes chiffres, mêmes personnes, "
            "même sens). Recopie-la EXACTEMENT, dans sa langue. Ne réponds rien pour un fait que le texte ne dit pas. Réponds en JSON "
            "{\"faits\": [{\"numero\": 0, \"citation\": \"...\"}]}.\n\nFAITS\n" + liste + "\n\nTEXTE\n" + source["texte"],
            CONTROLEUR, cle, journal=journal)

    with ThreadPoolExecutor(4) as fils:
        reponses = list(fils.map(question, sources))
    for n, r in enumerate(reponses):
        for x in r.get("faits", []):
            i = x.get("numero") if isinstance(x, dict) else None
            if isinstance(i, int) and 0 <= i < len(faits):
                faits[i]["preuves"] = list(faits[i].get("preuves", [])) + [{"source": n, "citation": x.get("citation", "")}]
    return faits


STYLE = """Tu es journaliste dans un quotidien français et tu écris la rubrique « Décryptage » : expliquer clairement à un lecteur
curieux qui n'a pas suivi l'affaire.

STYLE
- Titre court (12 mots et 60 caractères au plus), informatif, qui donne envie, sans sensationnalisme.
- Chapeau de 2 phrases : l'information principale, puis l'enjeu ou le désaccord. Jamais « Voici les faits », et ne parle
  jamais de l'article lui-même (« Ce décryptage détaille… »).
- Le lecteur ne connaît rien au sujet. Construis l'article comme une explication : 1) ce qui s'est passé, 2) de quoi on parle et comment
  ça marche, à l'aide des REPÈRES, 3) pourquoi c'est important et qui n'est pas d'accord, 4) ce qui reste ouvert.
- Montre le lien entre les idées (« concrètement », « c'est pourquoi », « autrement dit »), mais seulement si les faits l'établissent.
- 4 à 6 intertitres. Chacun est une phrase courte qui DIT un fait (« Elles étaient déjà presque introuvables »), jamais un thème (« Les conséquences
  sur le commerce mondial », « Ce qui s'est passé ») ni une question.
- La première phrase de chaque partie se comprend seule et apporte le fait le plus important, sans répéter l'intertitre : elle peut servir de carte.
- Paragraphes de 2 ou 3 phrases, une idée par paragraphe, reliés par des transitions (« Mais », « En face », « Reste que »).
- Phrases de longueur variée, voix active, français naturel : aucun calque de l'anglais.
- Une personne dont les faits ne disent pas la fonction n'est pas nommée : laisse ce fait de côté.
- Les REPÈRES servent l'histoire : garde ceux qui aident à la comprendre, reformulés simplement ; ne les récite pas.
- Aucun jargon : remplace ou explique chaque mot technique ou étranger dès sa première apparition, avec des mots de tous les jours.
- Sois concret, jamais superficiel : pour un programme, une loi ou une décision, présente les mesures domaine par domaine, avec leurs
  chiffres, et dis pour chacune ce qui changerait pour les gens quand les faits l'établissent. Une critique est donnée avec sa raison.
  Une phrase générale (« ses mesures suscitent le débat ») n'apprend rien : supprime-la.
- Attribue les affirmations en variant les verbes (affirme, assure, conteste, précise), sans répéter « a déclaré que ».

RIGUEUR
- Utilise UNIQUEMENT les faits fournis : aucun autre nombre, nom, date, cause ou conséquence.
- Quand les faits donnent la réponse de la partie mise en cause, elle figure dans l'article.
- Un fait qui commence par « Selon LCP : » ne vient que de ce média : écris « selon LCP » (avec le nom indiqué) UNE seule fois
  dans la partie qui l'emploie, pas dans sa première phrase. Les autres faits sont recoupés, n'y ajoute pas de média.
- Une déclaration n'est pas une vérité établie : garde son auteur, tel qu'il figure dans le fait, et n'en ajoute aucun.
- Pas de scénarios, de prévisions ni d'avis. Utilise tous les faits qui apprennent quelque chose, sans te répéter.
- Écris les nombres en chiffres, tels qu'ils figurent dans les faits, avec leur unité. Espace avant « : ».
- 500 à 750 mots, tant que les faits apportent du neuf ; plus court plutôt que du remplissage. Lexique de 3 à 5 termes employés dans l'article, définitions d'une phrase, sans chiffres,
  qui donnent le sens du mot dans CETTE histoire : le fentanyl que l'on accuse un pays de vouloir répandre est d'abord une drogue mortelle, pas « un produit médical ».

""" + pedagogie.REGLE


def rediger(sujet: dict, faits: list[dict], cle: str, journal: list, corrections: list[str], modele: str = REDACTEUR,
            avant: dict | None = None, claude: bool = False) -> dict:
    prompt = (
        STYLE + "\n\nRéponds en JSON {\"titre\": \"...\", \"chapeau\": \"...\", \"sections\": [{\"intertitre\": \"...\", "
        "\"paragraphes\": [{\"texte\": \"...\", \"faits\": [1, 2]}]}], \"lexique\": [{\"terme\": \"...\", \"definition\": \"...\"}], "
        "\"image\": \"2 à 4 mots anglais pour chercher une photo d'illustration sans personnalité\"}.\n\n"
        f"Sujet : {sujet['titre']}\nFAITS\n" + "\n".join(f"{f['id']}. {f['fait']}" for f in faits if not f.get("repere"))
        + "\nREPÈRES (pour expliquer, à citer par leur numéro comme les faits)\n"
        + "\n".join(f"{f['id']}. {f['fait']}" for f in faits if f.get("repere")))
    if corrections:
        prompt += ("\n\nTA VERSION PRÉCÉDENTE\n" + json.dumps(avant, ensure_ascii=False) if avant else "")
        prompt += ("\n\nElle a été relue. Rends l'article entier : corrige ou supprime seulement les passages signalés, recopie le reste "
                   "mot pour mot. Points à corriger :\n- " + "\n- ".join(corrections[:15]))
    if claude and (reponse := redaction_claude.ecrire(prompt, redaction_claude.LIMITE_DECRYPTAGE, "Décryptage")):
        try:
            article = json.loads(strip_markdown_json_fence(reponse[0]))
            if isinstance(article, dict) and article.get("sections"):
                journal.append({"modele": reponse[1]["model"], "cout": 0})
                return article
        except ValueError:
            pass
        print("décryptage : réponse de Claude illisible, Gemini écrit", file=sys.stderr)
    return demander(prompt, modele, cle, temperature=0.5, journal=journal)


def retoucher(article: dict, soucis: list[str], faits: list[dict], cle: str, journal: list, claude: bool = False) -> dict:
    """Réécrit seulement les phrases contestées, à leur place (1er janvier 2027 : réécrire tout l'article à chaque objection coûtait cher et
    faisait naître d'autres fautes ailleurs ; deux sujets payés, aucun article). Une phrase impossible à prouver est rendue vide : elle est retirée."""
    a = json.loads(json.dumps(article))
    raison_de = {}
    for x in soucis:
        morceaux = re.split(r" : (?!.* : )", x)
        raison_de.setdefault(normaliser(morceaux[0]).strip(' ."\''), morceaux[-1])
    lignes = []                                   # (phrase, où la remettre)
    def voir(porteur: dict, champ: str, paragraphe: bool = False):
        for x in phrases(porteur[champ]):
            if raison := raison_de.get(normaliser(x).strip(' ."\'')):
                lignes.append((x, raison, porteur, champ, paragraphe))
    voir(a, "titre")
    voir(a, "chapeau")
    for sec in a["sections"]:
        voir(sec, "intertitre")
        for p in sec["paragraphes"]:
            voir(p, "texte", True)
    if not lignes:
        return a
    prompt = (
        "Voici un article déjà écrit et la liste des seuls faits vérifiés. Quelques phrases ont été contestées à la relecture. Réécris SEULEMENT ces "
        "phrases, avec ce que les faits disent vraiment, sans rien ajouter, dans un français simple qui s'enchaîne avec le reste. Le titre fait 70 "
        "signes au plus. Raison « média à nommer » : écris « selon ce média » dans la phrase, ou retire-en ce que lui seul affirme. Si les faits ne permettent pas de dire la phrase, rends un texte vide (jamais pour le titre, le chapeau ou un intertitre). "
        "Réponds en JSON {\"phrases\": [{\"n\": 0, \"texte\": \"...\", \"faits\": [numéros des faits qui la prouvent]}]}.\n\nFAITS\n"
        + "\n".join(f"{f['id']}. {f['fait']}" for f in faits) + "\n\nARTICLE\n" + json.dumps(article, ensure_ascii=False)
        + "\n\nPHRASES CONTESTÉES\n" + "\n".join(f"{n}. [{'paragraphe' if par else champ}] {x}\n   raison : {raison}" for n, (x, raison, _, champ, par) in enumerate(lignes)))
    rep = None
    if claude and (reponse := redaction_claude.ecrire(prompt, redaction_claude.LIMITE_DECRYPTAGE, "Décryptage")):
        try:
            rep = json.loads(strip_markdown_json_fence(reponse[0]))
            journal.append({"modele": reponse[1]["model"], "cout": 0})
        except ValueError:
            pass
    if not isinstance(rep, dict):
        rep = demander(prompt, REDACTEUR, cle, journal=journal)
    connus, media_de = {f["id"] for f in faits}, {f["id"]: f.get("media") for f in faits}
    for v in rep.get("phrases") or []:
        if not isinstance(v, dict) or v.get("n") not in range(len(lignes)) or not isinstance(v.get("texte"), str):
            continue
        x, _, porteur, champ, par = lignes[v["n"]]
        neuf = v["texte"].strip()
        if neuf or par:
            porteur[champ] = re.sub(r"\s{2,}", " ", porteur[champ].replace(x, neuf, 1)).strip()
        if par and neuf:
            dit = normaliser(porteur["texte"])      # un fait d'un seul média, que la phrase réécrite n'emploie plus, ne réclame plus son nom
            porteur["faits"] = list(dict.fromkeys([i for i in porteur["faits"] if normaliser(media_de.get(i) or "") in dit] + [i for i in v.get("faits") or [] if i in connus]))
    for sec in a["sections"]:
        sec["paragraphes"] = [p for p in sec["paragraphes"] if p["texte"]]
    a["sections"] = [x for x in a["sections"] if x["paragraphes"]]
    return a


def relire(article: dict, faits: list[dict], cle: str, journal: list, modele: str = CONTROLEUR, valides: set | None = None) -> list[str]:
    """Un avis par phrase (« juste » ou « fausse ») ; une phrase que ce relecteur a déjà validée, mot pour mot, n'est pas rejugée. Sans verdict explicite, certains modèles listent aussi les phrases correctes."""
    textes = phrases(article["titre"]) + phrases(article["chapeau"])
    for s in article["sections"]:
        textes += [s["intertitre"]] + [x for p in s["paragraphes"] for x in phrases(p["texte"])]
    textes += [f'{m["terme"]} {m["definition"]}' for m in article.get("lexique", [])]
    debut_lexique = len(textes) - len(article.get("lexique", []))
    valides = set() if valides is None else valides
    a_juger = [n for n, x in enumerate(textes) if x not in valides]
    if not a_juger:
        return []
    r = demander(
        "Voici un article découpé en phrases numérotées, dans l'ordre, et les seuls faits vérifiés. Donne un verdict pour "
        + ("CHAQUE phrase. " if len(a_juger) == len(textes) else f"chacune de ces phrases seulement : {', '.join(map(str, a_juger))} (les autres sont déjà vérifiées). ") +
        "« fausse » : elle affirme quelque chose que les faits ne disent pas ou contredisent (cause ajoutée, exagération, généralisation, "
        "prise de parti, propos attribué à la mauvaise personne, accusation présentée comme un fait), ou nomme une personne sans que l'article "
        f"ait dit qui elle est. À partir de la phrase {debut_lexique}, ce sont des définitions : « fausse » seulement si la définition est erronée. "
        "« juste » : tout le reste, y compris une reformulation fidèle, un résumé incomplet ou une transition. Réponds en JSON "
        "{\"verdicts\": [{\"numero\": 0, \"verdict\": \"juste\", \"raison\": \"\"}]} (raison courte, seulement si fausse).\n\nFAITS\n"
        + "\n".join(f"{f['id']}. {f['fait']}" for f in faits) + "\n\nPHRASES\n" + "\n".join(f"{n}. {x}" for n, x in enumerate(textes)),
        modele, cle, journal=journal)
    avis = {v["numero"]: v for v in r.get("verdicts") or [] if isinstance(v, dict) and v.get("numero") in a_juger}
    if len(avis) < len(a_juger):                                  # une phrase sans avis n'est pas une phrase validée
        raise ValueError(f"relecture incomplète : {len(avis)} avis pour {len(a_juger)} phrases")
    valides |= {textes[n] for n, v in avis.items() if v.get("verdict") == "juste"}
    return [f"{textes[n]} : {str(v.get('raison') or 'non prouvée').replace(' : ', ', ')}" for n, v in sorted(avis.items()) if v.get("verdict") != "juste"]


def controler(article: dict, faits: list[dict], sources: list[dict], cle: str, journal: list, valides: dict | None = None) -> list[str]:
    """Le programme et les deux relecteurs, tous à chaque tour : leurs objections arrivent ensemble et se corrigent d'un seul coup. Une seule suffit."""
    soucis = problemes_du_texte(article, faits, sources)
    if not structure_valable(article):
        return soucis
    for m in RELECTEURS:
        soucis += relire(article, faits, cle, journal, m, (valides or {}).get(m))
    return soucis


CARTES_MIN, CARTES_MAX = 2, 3                  # cartes explicatives des réseaux, après la couverture, pour chaque article (propriétaire, 30 décembre 2026)
CARTE_MIN, CARTE_LONGUEUR = 40, 150             # signes : une seule phrase courte (propriétaire, 31 décembre 2026 : trop à lire)


# « selon Le Figaro », « Selon Channel NewsAsia » : rien à faire sur une carte (31 décembre 2026).
MEDIA_CITE = re.compile(r"\b(?:[Ss]elon|[Dd]['’]après) (?:(?:le|la|les|l['’]) ?)?[A-Z]")


def cartes_valables(choix, article: dict) -> list[dict]:
    """Garde les cartes dont le titre est un intertitre de l'article et dont chaque phrase y figure mot pour mot, dans cette partie."""
    parties, gardees = {normaliser(s["intertitre"]): s for s in article.get("sections") or []}, []
    for c in choix if isinstance(choix, list) else []:
        s = parties.pop(normaliser(str(c.get("titre") or "")), None) if isinstance(c, dict) else None
        texte = re.sub(r"\s+", " ", str(c.get("texte") or "")).strip() if s else ""
        permises = {normaliser(p) for q in s["paragraphes"] for p in phrases(q["texte"])} if s else set()
        if CARTE_MIN <= len(texte) <= CARTE_LONGUEUR and not MEDIA_CITE.search(texte) and all(normaliser(p) in permises for p in phrases(texte)):
            gardees.append({"titre": s["intertitre"], "texte": texte})
    ordre = [s["intertitre"] for s in article.get("sections") or []]
    return sorted(gardees[:CARTES_MAX], key=lambda c: ordre.index(c["titre"]))


def cartes(article: dict, cle: str, journal: list) -> list[dict]:
    """Les cartes du carrousel : le modèle choisit seulement, il n'écrit rien. S'il en manque, `cartes_de_secours` complète :
    chaque article part avec ses cartes."""
    try:
        r = demander(
            "Cet article devient un carrousel pour Instagram, Facebook et Threads : 3 cartes qui, lues dans l'ordre, font comprendre le POURQUOI à quelqu'un "
            "qui n'a rien suivi. Choisis 3 parties. Pour chacune, donne son intertitre exact et UNE phrase de cette partie, la plus courte qui explique, recopiée "
            f"EXACTEMENT, sans rien changer ({CARTE_LONGUEUR} signes au plus). Elle doit se comprendre seule (pas de « il », « cette » ou "
            "« mais » qui renvoie à une phrase absente), apprendre un fait concret et ne pas répéter le chapeau, le titre, son intertitre ni une autre carte. "
            "Si l'intertitre pose une question, la phrase y répond. Dis ce qui change pour les gens, jamais le nom officiel d'une loi, le nom d'un média, d'un cabinet ou d'un expert. "
            "Réponds en JSON {\"cartes\": [{\"titre\": \"...\", \"texte\": \"...\"}]}.\n\n"
            + json.dumps({"titre": article["titre"], "chapeau": article["chapeau"], "parties": [
                {"intertitre": s["intertitre"], "textes": [q["texte"] for q in s["paragraphes"]]} for s in article["sections"]]}, ensure_ascii=False),
            REDACTEUR, cle, journal=journal)
        choix = cartes_valables(r.get("cartes"), article)
    except Exception as err:  # noqa: BLE001 — sans cartes, l'article se publie quand même
        print(f"cartes du décryptage indisponibles ({type(err).__name__})", file=sys.stderr)
        choix = []
    return choix if len(choix) >= CARTES_MIN else cartes_de_secours(article, choix)


RENVOI = re.compile(r"^(?:il|elle|ils|elles|ce|cet|cette|ces|cela|ceci|c['’]|mais|or|et|puis|ainsi|cependant|pourtant|toutefois|en effet|celui|celle|son|sa|ses|leur|leurs|selon (?:lui|elle))\b|^c['’]", re.I)


def cartes_de_secours(article: dict, gardees: list[dict] = ()) -> list[dict]:
    """Sans modèle : la première phrase de chaque partie qui se comprend seule, jamais plus. Toujours recopié mot pour mot."""
    choix = list(gardees)
    for s in article.get("sections") or []:
        if len(choix) >= CARTES_MAX:
            break
        if s["intertitre"] in {c["titre"] for c in choix}:
            continue
        for q in s["paragraphes"]:
            suite = phrases(q["texte"])
            if texte := next((x for x in suite if not RENVOI.match(x.strip()) and not MEDIA_CITE.search(x) and CARTE_MIN <= len(x) <= CARTE_LONGUEUR), None):
                choix.append({"titre": s["intertitre"], "texte": texte})
                break
    choix = cartes_valables(choix, article)
    return choix if len(choix) >= CARTES_MIN else []


def deja_traite(sujet: dict, publies: list[dict]) -> bool:
    """Même fiche, ou même affaire qu'un article récent (sept jours : au-delà, une affaire qui dure peut revenir). Le titre de la nouvelle et celui
    de l'article comptent tous les deux : le 29 décembre 2026, un second article sur les frappes à Cuba était paru le lendemain du premier."""
    from reseaux import meme_affaire
    limite = (dt.date.fromisoformat(sujet["date"]) - dt.timedelta(days=7)).isoformat() if sujet.get("date") else ""
    return any(p["sujet"] == sujet["id"] or (p.get("jour", "9999") >= limite
               and any(meme_affaire(t, sujet["titre"]) for t in (p.get("sujet_titre"), p.get("titre")) if t)) for p in publies)


def lire_sources(liens: list[str], lire=fetch_source_full_text) -> list[dict]:
    """Les articles les plus complets, SOURCES_MAX au plus : d'abord le plus fourni de chaque média, puis les autres. L'ordre des liens
    ne compte pas (24 décembre 2026 : l'article le plus riche, arrivé quinzième, n'était pas lu). Gratuit : aucun modèle."""
    adresses = [u for u in dict.fromkeys(liens) if u.startswith("http")][:20]
    with ThreadPoolExecutor(8) as fils:
        textes = list(fils.map(lambda u: lire(u, max_chars=TEXTE_MAX), adresses))
    lus = sorted(({"url": u, "texte": t} for u, t in zip(adresses, textes) if t), key=lambda s: -len(s["texte"]))
    vus: set[str] = set()
    premiers = [s for s in lus if not (media(s["url"]) in vus or vus.add(media(s["url"])))]
    return (premiers + [s for s in lus if s not in premiers])[:SOURCES_MAX]


def assez_de_medias(sources: list[dict]) -> bool:
    return len({media(s["url"]) for s in sources}) >= MEDIAS_MIN


def absence(jour: str) -> str | None:
    """Pourquoi aucun article n'est paru ce jour-là ; None s'il y en a un, ou s'il a été retiré ou arrêté par le propriétaire (30 décembre 2026)."""
    try:
        r = json.loads(REGLAGE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        r = {"actif": True}
    if not r.get("actif") or r.get("retire_le") == jour or any(p["jour"] == jour for p in publication.index()):
        return None
    raisons = [str(x) for x in (r.get("bilan") or []) + (r.get("erreurs") or [])] if r.get("dernier_essai") == jour else []
    return " ; ".join(raisons)[:300] or "aucun essai aujourd'hui"


def automatique(cle: str, maintenant: dt.datetime | None = None) -> str:
    """Un article le matin, un second l'après-midi si une nouvelle majeure le mérite, publiés seulement s'ils passent tous les contrôles. Renvoie ce qui s'est passé et le note dans REGLAGE."""
    maintenant = maintenant or dt.datetime.now(publication.PARIS)
    try:
        reglage = json.loads(REGLAGE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        reglage = {}
    jour = maintenant.date().isoformat()
    if not reglage.get("actif"):
        return "inactif"
    if reglage.get("retire_le") == jour:        # article du jour retiré par le propriétaire : ni autre article, ni autre dépense
        return "article du jour retiré, pas d'autre aujourd'hui"
    publies = publication.index()
    tentes = list(reglage.get("tentes") or []) if reglage.get("dernier_essai") == jour else []      # déjà refusés aujourd'hui
    matin = maintenant.hour < MIDI
    parus = [dt.datetime.fromisoformat(p["publie_le"]).astimezone(publication.PARIS).hour < MIDI for p in publies if p["jour"] == jour]
    if maintenant.hour < HEURE_MIN or len(tentes) >= SUJETS_PAR_JOUR or matin in parus or parus and maintenant.hour >= HEURE_LIMITE:
        return "rien à faire à ce passage"
    demain = maintenant.date() + dt.timedelta(days=1)
    if os.environ.get("CLAUDE_CODE_OAUTH_TOKEN") and not matin and maintenant.hour < HEURE_LIMITE and not (APERCUS / f"{demain.isoformat()}.content.json").exists():
        return "l'édition de demain passe d'abord : décryptage au prochain passage"
    avant = float(reglage.get("cout") or 0) if reglage.get("dernier_essai") == jour else 0.0
    if avant >= DEPENSE_MAX:
        return f"pas d'article : {avant:.2f} $ déjà dépensés aujourd'hui pour le décryptage (limite {DEPENSE_MAX:.2f} $)"
    items = json.loads(ACTUALITES.read_text(encoding="utf-8"))
    bilan, erreurs, couts = [], [], []
    depense = lambda: avant + sum(float(c.get("cout") or 0) for c in couts)
    ecartes = publies + [{"sujet": x["id"], "sujet_titre": x["titre"]} for x in tentes]
    try:                                        # jamais l'affaire du scénario du jour, parti à 9 h
        ecartes.append({"sujet": "", "titre": json.loads((APERCUS / f"{jour}.content.json").read_text(encoding="utf-8"))["h1"]})
    except (OSError, ValueError, KeyError):
        pass
    jours = (jour, (maintenant.date() - dt.timedelta(days=1)).isoformat()) if matin else (jour,)       # à 7 h, l'essentiel date de la veille au soir
    liste = classer([x for x in candidats(items, set(), jours, NOTE_SECOND if parus else 4) if not deja_traite(x, ecartes)], cle, couts,
                    [p["titre"] for p in publies if p.get("titre") and p.get("jour", "") >= (dt.date.fromisoformat(jour) - dt.timedelta(days=7)).isoformat()])
    # Lire d'abord (gratuit) : seuls les sujets que l'on peut vraiment recouper sont proposés au modèle.
    lisibles: list[tuple[dict, list[dict]]] = []
    for sujet in liste:
        if len(lisibles) == 8:
            break
        if not deja_traite(sujet, [{"sujet": x["id"], "sujet_titre": x["titre"]} for x, _ in lisibles]):
            sources = lire_sources(liens_du_sujet(sujet, items))
            if assez_de_medias(sources):
                lisibles.append((sujet, sources))
    lisibles.sort(key=lambda x: -min(len({media(s["url"]) for s in x[1]}), 4))
    lisibles = lisibles[:4]                       # les mieux recoupés (quatre médias suffisent), puis l'ordre du classement
    for _ in range(min(SUJETS_PAR_PASSAGE, SUJETS_PAR_JOUR - len(tentes))):
        if not lisibles:
            break
        try:
            sujet = choisir([x for x, _ in lisibles], cle, couts)
            sources = next(t for x, t in lisibles if x is sujet)
            lisibles = [(x, t) for x, t in lisibles if x is not sujet]
            tentes.append({"id": sujet["id"], "titre": sujet["titre"]})
            fiche = produire(sujet, cle, sources, couts)
            if fiche["statut"] == "brouillon":
                bilan.append(f"publié : {publication.publier(fiche, sujet)['chemin']}")
                break
            if depense() >= DEPENSE_MAX:
                lisibles = []
            bilan.append(f"refusé ({fiche.get('motif')}) : {sujet['titre']}")
        except Exception as err:  # noqa: BLE001 — une panne sur un sujet n'empêche pas d'essayer l'autre
            erreurs.append(f"{type(err).__name__} : {err}"[:160])
    reglage.update(dernier_essai=jour, tentes=tentes, bilan=bilan or ([] if erreurs else ["aucun sujet recoupable"]), erreurs=erreurs,
                   cout=round(depense(), 4))
    REGLAGE.write_text(json.dumps(reglage, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return " | ".join(reglage["bilan"] + erreurs)


def produire(sujet: dict, cle: str, sources: list[dict], journal: list | None = None) -> dict:
    journal = [] if journal is None else journal
    fiche = {"sujet": sujet["id"], "titre_sujet": sujet["titre"], "cree_le": dt.datetime.now(dt.timezone.utc).isoformat(),
             "statut": "refusé", "couts": journal, "sources": [s["url"] for s in sources]}
    if not assez_de_medias(sources):
        return dict(fiche, motif=f"moins de {MEDIAS_MIN} médias lisibles")
    releves = extraire(sujet, sources, cle, journal)
    recoupes = lambda: sum(not f.get("media") for f in faits)
    faits = faits_confirmes(releves, sources)     # contrôle gratuit : les phrases citées sont cherchées dans les articles déjà lus
    if recoupes() < RECOUPES_MIN:
        return dict(fiche, motif=f"sources trop peu concordantes : {recoupes()} faits recoupés au relevé (minimum {RECOUPES_MIN})")
    faits = faits_confirmes(confirmer(releves, sources, cle, journal), sources, seul=True)
    if recoupes() >= FAITS_MIN:
        faits = verifier_faits(faits, sources, cle, journal, seul=True)
    for f in faits:
        if f.get("media"):
            f["fait"] = f"Selon {f['media']} : {f['fait']}"
    faits = sans_redites(faits)
    fiche.update(faits=faits, faits_releves=[f["fait"] for f in releves])
    if recoupes() < FAITS_MIN:                    # la base de l'article reste recoupée par deux médias
        return dict(fiche, motif=f"{recoupes()} faits confirmés seulement (minimum {FAITS_MIN})")
    pages, aides = reperes(sujet, faits, cle, journal)
    if len(aides) >= REPERES_MIN:
        debut = len(sources)
        aides = [dict(f, id=n, preuves=[dict(p, source=p["source"] + debut) for p in f["preuves"]]) for n, f in enumerate(aides, 1)]
        sources = sources + pages
        aides = verifier_faits(aides, sources, cle, journal)
    if len(aides) < REPERES_MIN:
        return dict(fiche, motif="pas assez de repères pour expliquer le sujet simplement")
    faits += [dict(f, id=len(faits) + n, repere=True) for n, f in enumerate(aides, 1)]
    fiche["faits"] = faits
    fiche["sources"] = list(dict.fromkeys(sources[p["source"]]["url"] for f in faits for p in f["preuves"]))    # celles qui ont servi
    return ecrire_article(fiche, sujet, faits, sources, cle, journal)


def ecrire_article(fiche: dict, sujet: dict, faits: list[dict], sources: list[dict], cle: str, journal: list) -> dict:
    """La rédaction, à partir de faits déjà vérifiés (donc déjà payés) : elle doit aboutir, en ne reprenant que ce qui est contesté."""
    article = rediger(sujet, faits, cle, journal, [], claude=True)
    valides = {m: set() for m in RELECTEURS}      # une phrase finit toujours par avoir l'accord des deux relecteurs, ou par disparaître
    for tour in range(TOURS):
        soucis = controler(article, faits, sources, cle, journal, valides)
        mots = longueur(article) if structure_valable(article) else 0
        fiche.update(article=article, problemes=soucis)
        print(f"[decryptage] tour {tour + 1} : {mots} mots, {len(soucis)} objection(s)" + "".join(f"\n    - {x[:230]}" for x in soucis))
        if not soucis and mots >= MOTS_MIN:
            return dict(fiche, statut="brouillon", cartes=cartes(article, cle, journal))
        if tour == TOURS - 1:
            break
        if not soucis or not mots:                # trop court ou incomplet : l'article entier est repris, une seule fois
            if fiche.get("repris"):
                break
            fiche["repris"] = True
            article = rediger(sujet, faits, cle, journal, soucis or [f"article trop court : {mots} mots, il en faut 500 à 750"], avant=article, claude=True)
        elif tour < RETOUCHES:
            article = retoucher(article, soucis, faits, cle, journal, claude=tour == 0)
        else:                                     # encore contestées : ces phrases sont retirées ; titre, chapeau et intertitres, eux, sont réécrits
            article = retoucher(elaguer(article, soucis), soucis, faits, cle, journal)
    raison = f"reste contesté : {soucis[0][:200]}" if soucis else f"article trop court après retraits : {mots} mots"
    return dict(fiche, motif=raison)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sujet")
    ap.add_argument("--auto", action="store_true", help="publie au plus un article par demi-journée (voir data/decryptage.json)")
    args = ap.parse_args()
    cle = os.environ.get("OPENROUTER_API_KEY", "")
    if not cle:
        print("OPENROUTER_API_KEY absente.", file=sys.stderr)
        return 1
    if args.auto:
        print("Décryptage :", automatique(cle))
        return 0
    items = json.loads(ACTUALITES.read_text(encoding="utf-8"))
    BROUILLONS.mkdir(parents=True, exist_ok=True)
    deja = {json.loads(f.read_text(encoding="utf-8")).get("sujet") for f in BROUILLONS.glob("*.json")}
    if args.sujet:
        sujet = next(x for x in items if x["id"] == args.sujet)
    else:
        liste = candidats(items, deja)[:10]
        if not liste:
            print("Aucun sujet ne remplit les critères.")
            return 0
        sujet = choisir(liste, cle, [])
    fiche = produire(sujet, cle, lire_sources(liens_du_sujet(sujet, items)))
    sortie = BROUILLONS / f"{dt.date.today().isoformat()}-{sujet['id'][:50].strip('-')}.json"
    sortie.write_text(json.dumps(fiche, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    cout = sum(float(c.get("cout") or 0) for c in fiche["couts"])
    print(f"{fiche['statut']} : {sujet['titre']}\n{fiche.get('motif', '')}\n{len(fiche.get('faits', []))} faits confirmés, "
          f"coût {cout:.4f} $\n{sortie}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
