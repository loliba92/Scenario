#!/usr/bin/env python3
"""Page publique « L'actualité » (actualite.html) : tout ce que la veille a détecté, ce que ça veut dire,
et si Scénario en fait une édition (et quand).

Pour chaque sujet détecté (data/veille-candidats.json, réécrit à chaque passage de la veille) :
- le titre, expliqué en français en deux phrases (« En clair ») ;
- les médias et les liens vers les articles ;
- un drapeau : « Scénario prévu le … », « Scénario publié le … », « Scénario à venir » ou « Pas de scénario prévu ».

Ce que le script fait, dans l'ordre :
1. lit la veille : tous les sujets examinés, plus ceux déjà traités par une édition ;
2. demande à DeepSeek (modèle par défaut du dépôt) un titre français et deux phrases d'explication, à partir des seuls
   titres de presse, pour les sujets qui n'en ont pas encore (le résultat est gardé : jamais redemandé) ; sans clé
   ou en cas d'échec, la page reste publiée avec les titres de presse ;
3. range le tout par jour dans data/actualite.json (7 derniers jours) ;
4. met à jour la date de la page dans sitemap.xml, puis écrit actualite.html (cadre : actualite_gabarit.html).

Usage : OPENROUTER_API_KEY=… python3 scripts/edition/actualite.py
        python3 scripts/edition/actualite.py --sans-modele   # pas d'appel au modèle
        python3 scripts/edition/actualite.py --dry-run       # bilan seulement
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import datetime as dt
import functools
import html
import json
import os
import re
import sys
import unicodedata
import urllib.parse
from pathlib import Path

import alertes_pipeline
import decryptage_publication
import pedagogie
import climat
import dates_texte
import themes

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
VEILLE = ROOT / "data" / "veille-candidats.json"
HISTORIQUE = ROOT / "data" / "actualite.json"
GABARIT = Path(__file__).with_name("actualite_gabarit.html")
GABARIT_FIL = Path(__file__).with_name("actualite_gabarit_journal.html")          # la page L\'actualité seule ; les autres pages gardent GABARIT
SORTIE = ROOT / "actualite.html"
SITEMAP = ROOT / "sitemap.xml"
URL = "https://lesscenarios.fr/actualite.html"

MODELE = "deepseek/deepseek-v4-flash"   # rédaction : modèle par défaut du dépôt (CLAUDE.md) ; jamais Claude par défaut
MODELE_VERIF = MODELE                     # relecture sur DeepSeek aussi (choix du propriétaire, 22 décembre 2026 : coût) ; avant : google/gemini-3.7-flash
# La recherche de doublons reste sur Gemini : DeepSeek réunissait des nouvelles sans rapport (Yémen et Irak, 23 décembre 2026).
MODELE_TITRES = "google/gemini-3.7-flash"         # secours : Sonnet écrit titres et sous-titres sur le forfait (redaction_claude.pour_titres, décision du propriétaire, 29 décembre 2026) ; leur contrôle reste sur MODELE_VERIF
NOTE_TITRES = 3                                      # sous cette note, une nouvelle ne monte ni sur l'accueil ni sur les réseaux : son titre est écrit par MODELE (propriétaire, 27 décembre 2026)
MODELE_DOUBLONS = "google/gemini-3.7-flash"       # secours : Claude sur le forfait d'abord, comme pour les nouvelles dépassées (décision du propriétaire, 1er janvier 2027)
MODELE_DEPASSEES = "google/gemini-3.7-flash"      # nouvelles démenties par une plus récente (DeepSeek essayé le 26 décembre : un oubli sur trois, une contradiction inventée)
LOT = 12                                # sujets expliqués par appel
TOURS_TITRES = 4                        # essais au plus pour un titre ou un sous-titre refusé
TITRE_MAX = 75                          # 70 demandés aux modèles, cinq de tolérance : trois lignes sur téléphone (propriétaire, 30 décembre 2026)
LOT_TITRES = 6                          # titres réécrits par appel : à douze, le modèle recopiait les anciens (essai du 27 décembre 2026)
JOURS_CONSERVES = 7
MAX_LIENS = 3

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]

# Les matières du site (themes/*.html, archives.html) : slug -> libellé court affiché. Depuis le 25 décembre 2026, une nouvelle a une zone (France ou
# Monde) et un domaine ; « international » ne reste que pour les éditions et une fiche pas encore classée. « Société » n'existe que pour les nouvelles.
DOMAINES = {
    "international": "Monde",
    "politique-institutions": "Politique",
    "economie-entreprises": "Économie",
    "societe": "Société",
    "sciences-environnement": "Sciences",
    "tech-numerique": "Tech",
    "culture-divertissement": "Culture",
    "sport": "Sport",
    "autre": "Autres actualités",
}
ORDRE_DOMAINES = list(DOMAINES)
PICTO_SOCIETE = '<circle cx="9" cy="8" r="3.2"/><path d="M3 19c0-3.3 2.7-5.5 6-5.5s6 2.2 6 5.5"/><circle cx="17" cy="9" r="2.4"/><path d="M17.5 13.6c2.1.3 3.5 2 3.5 4.4"/>'
PICTO_AUTRE = '<rect x="4" y="5" width="16" height="14" rx="2"/><path d="M8 9h8M8 12.5h8M8 16h5"/>'


def nom_domaine(it: dict) -> str:
    """Le nom écrit sur une carte : la zone et le domaine, avec les mots de la météo (« France · Société »)."""
    zone = ZONES[zone_de(it)]
    return zone if it["domaine"] in ("international", "autre") else f'{zone} · {DOMAINES[it["domaine"]]}'


def zone_de(it: dict) -> str:
    """« france » ou « international » : la zone lue par `classer_nouvelles` ; à défaut (fiche ancienne, modèle en panne), les mots du titre et du résumé."""
    from climat_page import parle_de_france
    return it.get("zone") or ("france" if parle_de_france(it) else "international")


def picto(dom: str) -> str:
    """Pictogramme de la matière, le même que dans « Par matière » sur l'accueil. Décoratif : le nom est écrit à côté."""
    try:
        from build_html import MATIERE_ICONS
    except Exception:  # noqa: BLE001 — sans pictogramme, la carte reste lisible
        return ""
    chemins = PICTO_SOCIETE if dom == "societe" else MATIERE_ICONS.get(dom, PICTO_AUTRE)
    return ('<svg class="dm-ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
            f'stroke-linejoin="round" aria-hidden="true" focusable="false">{chemins}</svg>')
# La veille range les sujets par registre éditorial ; on les rattache à la matière du site.
VEILLE_VERS_MATIERE = {"geopolitique": "international", "france": "politique-institutions", "economie": "economie-entreprises",
                       "sciences": "sciences-environnement", "culture": "culture-divertissement", "sport": "sport"}
# Anciens slugs encore présents dans archives.html.
ARCHIVES_VERS_MATIERE = {"geopolitique": "international", "economie": "economie-entreprises", "culture": "culture-divertissement",
                         "sciences": "sciences-environnement", "politique": "politique-institutions"}
MAX_PAR_JOUR = 8                         # cartes visibles par jour ; les autres sont repliées
ANCIENNETE_MAX = 3                       # au-delà, l'actualité est postérieure au scénario : un fait nouveau, pas celui que le scénario évaluait (jours)
RESUME_MAX = 260                         # une explication tient en 2 à 3 lignes
UNE_FORCEE = ROOT / "data" / "actualite-une.json"   # optionnel : {"id": "…"} pour forcer le sujet « À la une »
EXPORT = ROOT / "data" / "actualites.json"          # export à plat, un sujet par entrée

RAISONS_NON = {
    "theme": "thème déjà très présent",
    "stock": "programme complet",
    "fait": "fait ponctuel, sans issue ouverte",
    "media": "un seul média",
}


# ---------------------------------------------------------------- données

@functools.lru_cache(maxsize=20000)               # le même titre est comparé des centaines de fois par passage
def norm(texte: str) -> str:
    """Texte sans accent, en minuscules, mots séparés par une espace : pour comparer deux titres."""
    t = unicodedata.normalize("NFD", texte or "").lower()
    t = "".join(c for c in t if not unicodedata.combining(c))
    return " ".join(re.findall(r"[a-z0-9]+", t))


def meme_titre(a: str, b: str) -> bool:
    """Deux titres désignent le même sujet : égaux, ou l'un est le début de l'autre (titres coupés dans les motifs)."""
    na, nb = norm(a), norm(b)
    if len(na) < 20 or len(nb) < 20:
        return na == nb and bool(na)
    return na == nb or na.startswith(nb) or nb.startswith(na)


def proche(a: str, b: str) -> bool:
    """Deux titres désignent très probablement le même sujet : égaux, début l'un de l'autre, ou assez de mots significatifs
    (5 lettres et plus) en commun, ou textes très proches. Plus souple que meme_titre, pour ne pas rater une édition déjà publiée."""
    if meme_titre(a, b):
        return True
    ka, kb = mots_cles(a), mots_cles(b)
    if ka and kb:
        commun = len(ka & kb)
        if commun >= 3 and commun / min(len(ka), len(kb)) >= 0.6:
            return True
    m = difflib.SequenceMatcher(None, norm(a), norm(b))      # deux majorants rapides d'abord : même résultat, bien moins de calcul
    return m.real_quick_ratio() >= 0.8 and m.quick_ratio() >= 0.8 and m.ratio() >= 0.8


def titres_file() -> list[str]:
    """Titres des sujets de la file pas encore publiés (data/sujets.json)."""
    donnees = charger_json(ROOT / "data" / "sujets.json", {})
    titres = []
    for sec in donnees.get("sections") or []:
        for ent in sec.get("entrees") or []:
            if ent.get("type") == "sujet" and ent.get("statut") != "publie" and ent.get("titre"):
                titres.append(ent["titre"])
    return titres


def editions_du_registre() -> list[tuple[str, str]]:
    """(titre du sujet, date de l'édition) des sujets publiés d'après data/sujets.json : l'édition porte souvent un autre
    titre que le sujet de départ (« … peut-il revenir ? » publié sous « … peut-il renverser Eisenkot ? »)."""
    donnees = charger_json(ROOT / "data" / "sujets.json", {})
    return [(ent["titre"], ent["edition"]) for sec in donnees.get("sections") or [] for ent in sec.get("entrees") or []
            if ent.get("type") == "sujet" and ent.get("statut") == "publie" and ent.get("titre")
            and re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(ent.get("edition") or ""))]


def lien_sur(url: str) -> bool:
    return bool(re.match(r"https?://[^\s\"'<>]+$", url or ""))


def titre_page(date: str) -> str:
    """Titre exact (« headline ») de la page de l'édition : la veille le cite parfois tel quel, différent de celui de archives.html."""
    try:
        debut = (ROOT / "archives" / f"{date}.html").read_text(encoding="utf-8")[:30000]
    except OSError:
        return ""
    m = re.search(r'"headline"\s*:\s*"((?:[^"\\]|\\.)*)"', debut)
    return html.unescape(json.loads(f'"{m.group(1)}"')) if m else ""


def charger_archives() -> list[dict]:
    try:
        import connexes
        editions = connexes.charger_archives()
        for ed in editions:
            ed["titre_page"] = titre_page(ed["date"])
        return editions
    except Exception:        # sans archives, on ne sait pas dire « déjà traité » : on reste prudent
        return []


def charger_json(chemin: Path, defaut):
    try:
        return json.loads(chemin.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defaut


def domaine_du(cand: dict) -> str:
    d = cand.get("domaine")
    d = VEILLE_VERS_MATIERE.get(d, d)
    return d if d in DOMAINES and d != "autre" else "autre"


def domaine_archive(slug: str) -> str:
    slug = ARCHIVES_VERS_MATIERE.get(slug or "", slug or "")
    return slug if slug in DOMAINES and slug != "autre" else "autre"


def titre_complet(ref: str, prochains: list[dict], archives: list[dict]) -> str:
    """Les motifs de la veille coupent les titres (90 signes) : on retrouve le titre entier, jamais une phrase tronquée."""
    ref = (ref or "").strip()
    n = norm(ref)
    if len(n) < 20:
        return ref
    connus = list(titres_file()) + [p.get("titre", "") for p in prochains]
    for e in archives:
        connus += [e.get("titre", ""), e.get("question", ""), e.get("titre_page", "")]
    plus_longs = [t.strip() for t in connus if t and len(t.strip()) > len(ref) and norm(t).startswith(n)]
    return min(plus_longs, key=len) if plus_longs else ref


def sujet_coherent(cand: dict, ref: str) -> bool:
    """Le scénario rapproché parle-t-il bien de cette actualité ? Il faut au moins deux mots significatifs en commun
    entre les titres de presse du sujet et le titre du scénario (un seul, comme « présidentielle », ne suffit pas)."""
    textes = [cand.get("titre_brut") or ""] + [a.get("titre") or "" for a in articles_du_sujet(cand)]
    cles = set().union(*(mots_cles(t) for t in textes))
    return len(cles & mots_cles(ref)) >= 2


def item_coherent(item: dict, ref: str) -> bool:
    """Même contrôle sur une carte déjà enregistrée : titres de presse de la carte contre titre du scénario."""
    textes = [item.get("titre") or "", item.get("titre_fr") or ""] + [l.get("titre") or "" for l in item.get("liens") or []]
    return len(set().union(*(mots_cles(t) for t in textes)) & mots_cles(ref)) >= 2


def etat_pour_reference(ref: str, prochains: list[dict], archives: list[dict]) -> dict:
    """Le scénario désigné par ce titre : publié, prévu, en file, ou simplement « déjà abordé »."""
    for e in archives:
        if (proche(e.get("titre", ""), ref) or proche(e.get("question", ""), ref)
                or (e.get("titre_page") and proche(e["titre_page"], ref))):
            return {"etat": "traite", "date": e["date"], "titre": e.get("titre") or ref}
    for titre, date in editions_du_registre():   # le registre des sujets sait dans quelle édition le sujet a paru
        if (meme_titre(titre, ref) or proche(titre, ref)) and (ROOT / "archives" / f"{date}.html").exists():
            return {"etat": "traite", "date": date, "titre": titre_page(date) or ref}
    for p in prochains:
        if meme_titre(p.get("titre", ""), ref) and p.get("date"):
            return {"etat": "prevu", "date": p.get("date"), "titre": ref}
    if any(proche(t, ref) for t in titres_file()):
        return {"etat": "file", "date": None, "titre": ref}
    # Le pipeline dit « déjà connu » mais l'édition reste introuvable : jamais « à venir » (faux), on dit « déjà abordé ».
    return {"etat": "deja", "date": None, "titre": ref}


def rattacher_scenarios(donnees: dict, prochains: list[dict] | None = None, archives: list[dict] | None = None) -> int:
    """Rattrape les sujets du jour écartés à tort par le contrôle de cohérence : la veille parle de « doublon », mais le titre
    de presse était en anglais. Une fois le titre français connu, si deux mots significatifs correspondent au scénario, on le rattache."""
    prochains = prochains if prochains is not None else (donnees.get("prochains_sujets") or [])
    archives = archives if archives is not None else charger_archives()
    n = 0
    for items in (donnees.get("jours") or {}).values():     # planning déplacé : une fiche plus ancienne garde la date à jour
        for it in items:                                     # (22 décembre 2026 : un même sujet affiché « prévu le 23 » et « le 25 »)
            c = it.get("couverture") or {}
            if c.get("etat") == "prevu" and c.get("titre"):
                date = next((p.get("date") for p in prochains if meme_titre(p.get("titre", ""), c["titre"])), None)
                if date and date != c.get("date"):
                    c["date"] = date
                    n += 1
    for it in sujets_du_jour(donnees):
        c = it.get("couverture") or {}
        ref = c.get("ref_ecartee")
        if c.get("etat") == "non" and ref and it.get("titre_fr") and item_coherent(it, ref):
            it["couverture"] = etat_pour_reference(ref, prochains, archives)
            n += 1
        elif c.get("etat") == "deja" and c.get("titre"):        # édition introuvable au premier passage : on la recherche à nouveau
            nouveau = etat_pour_reference(c["titre"], prochains, archives)
            if nouveau.get("etat") != "deja":
                it["couverture"] = nouveau
                n += 1
    return n


def couverture(cand: dict, prochains: list[dict], archives: list[dict]) -> dict:
    """Ce que Scénario fait de ce sujet. etat : prevu | traite | file | non."""
    dossier = cand.get("dossier") or {}
    motif = cand.get("motif") or ""

    def prevu_pour(titre: str):
        for p in prochains:
            if meme_titre(p.get("titre", ""), titre):
                return p.get("date")
        return None

    if cand.get("decision") == "ajouté":
        accroche = (dossier.get("accroche") or dossier.get("question") or "").strip()
        date = prevu_pour(accroche)
        return {"etat": "prevu" if date else "file", "date": date, "titre": accroche}
    m = re.match(r"porte 4\s*:\s*doublon de\s*[«\"]\s*(.*?)\s*[»\"]?\s*$", motif)
    if m:
        ref = titre_complet(m.group(1), prochains, archives)
        if not sujet_coherent(cand, ref):      # la veille a vu un « doublon » là où il n'y a que le même thème : pas de scénario associé
            # On garde la référence écartée : le titre de presse est souvent anglais, et le titre français, connu plus tard,
            # peut montrer qu'il s'agissait bien du même sujet (voir rattacher_scenarios).
            return {"etat": "non", "raison": "fait", "ref_ecartee": ref}
        return etat_pour_reference(ref, prochains, archives)
    if motif.startswith("porte 1"):
        return {"etat": "non", "raison": "media"}
    if motif.startswith("porte 5"):
        return {"etat": "non", "raison": "theme"}
    if motif.startswith(("porte 6", "limite")):
        return {"etat": "non", "raison": "stock"}
    return {"etat": "non", "raison": "fait"}


def date_actualite(recent: str, defaut: str) -> str:
    """Jour (heure de Paris) du dernier article du sujet ; à défaut, le jour du passage de la veille."""
    try:
        d = dt.datetime.fromisoformat(recent.replace("Z", "+00:00")).astimezone(dt.timezone.utc).replace(tzinfo=None)
    except (ValueError, AttributeError):
        return defaut
    return (d + dt.timedelta(hours=1)).date().isoformat()   # écart d'une heure : la date locale ne change qu'après 23 h UTC


def mots_cles(titre: str) -> set[str]:
    """Mots significatifs d'un titre (5 lettres et plus, sans accent) : de quoi reconnaître un même sujet."""
    return {m for m in norm(titre).split() if len(m) >= 5}


# Mots courants (surtout anglais) de 5 lettres et plus, qui ne disent rien du sujet : « after » ne rapproche pas deux articles.
MOTS_COURANTS = frozenset("after about their there which would could other these those where while still every under between because "
                          "through during before against around within without call calls calling official officials".split())
RACINES_PAYS = (("chin", "chine"), ("russ", "russi"), ("ukra", "ukrai"))     # « chinois », « Chinese » et « China » désignent le même pays


def racines(titre: str) -> set[str]:
    """Racines des mots significatifs d'un titre : 5 premières lettres (« sportifs » et « sports » se rejoignent), mots courants écartés,
    sigles à chiffre gardés (« G20 »). Sert à reconnaître un même sujet d'une langue à l'autre."""
    out = set()
    for m in norm(titre).split():
        if m in MOTS_COURANTS:
            continue
        if len(m) >= 5:
            out.add(next((r for debut, r in RACINES_PAYS if m.startswith(debut)), m[:5]))
        elif len(m) >= 3 and any(c.isdigit() for c in m) and not re.fullmatch(r"\d{4}", m):
            out.add(m)
    return out


def en_commun(a_: str, b_: str) -> int:
    return len(racines(a_) & racines(b_))


def articles_du_sujet(cand: dict) -> list[dict]:
    """La veille regroupe parfois deux événements sans rapport (ex. un article sur Proton rangé sous un titre sur l'open source) : on ne garde
    que l'article d'origine du titre et les articles qui ont au moins deux racines de mots en commun avec lui (une seule si son titre
    n'en a qu'une). Un seul mot partagé (« Ukraine », « source », « après ») ne suffit pas."""
    brut = (cand.get("titre_brut") or "").strip()
    besoin = max(1, min(2, len(racines(brut))))
    gardes = []
    for a in cand.get("articles", []):
        t = (a.get("titre") or "").strip()
        if t == brut or en_commun(brut, t) >= besoin:
            gardes.append(a)
    if not gardes:
        # Titre de la veille en français, articles en anglais : aucun mot en commun. On garde alors le premier article du
        # groupe (celui dont vient le sujet) et ceux qui partagent un mot significatif avec lui, plutôt que de ne montrer aucun lien.
        arts = [a for a in cand.get("articles", []) if (a.get("titre") or "").strip()]
        if arts and est_anglais(arts[0]["titre"]) and not est_anglais(brut):
            gardes = [arts[0]] + [a for a in arts[1:] if len(racines(arts[0]["titre"]) & racines(a["titre"])) >= max(1, min(2, len(racines(arts[0]["titre"]))))]
        elif arts:
            # Même langue et aucun mot en commun : le groupe de la veille mêle deux événements (ex. un titre sur l'AfD
            # avec des articles sur le budget de la Sécu). On ne garde que ce qui partage un mot d'au moins 4 lettres
            # avec le titre ; sinon aucun lien, plutôt qu'un résumé et une photo qui ne correspondent pas au titre.
            courts = {m for m in norm(brut).split() if len(m) >= 4}
            gardes = [a for a in arts if courts & {m for m in norm(a["titre"]).split() if len(m) >= 4}]
    return gardes


IMAGE_GENERIQUE = re.compile(r"logo|placeholder|default|favicon|sprite|avatar", re.I)
# Un direct (« EN DIRECT », « LIVE ») montre la personne qu'il suit à cet instant, pas forcément celle du sujet
# (ex. direct sur Mélenchon rangé sous la QPC de Marine Le Pen) : sa photo n'illustre jamais un sujet.
TITRE_DIRECT = re.compile(r"^\W*(en direct|direct|live|[a-z ]*\blive\b)\b", re.I)


def est_direct(titre: str) -> bool:
    return bool(TITRE_DIRECT.search((titre or "").strip()))


# Médias dont la photo ne se charge pas de façon fiable chez le lecteur (signalé par le propriétaire) : l'article reste cité,
# la carte prend la photo d'un autre média du sujet. Ajouter un domaine ici suffit à l'écarter.
PHOTOTHEQUE = "https://lesscenarios.fr/assets/banque/"      # nos photos libres, vérifiées avant d'entrer
PHOTOS_ECARTEES = ("japantimes.co.jp", "investing.com")     # Investing.com : photos passe-partout sans rapport (des graines pour une frappe au Yémen, 26 décembre 2026)

# Captures d'antenne : bandeaux, citations en gros, parfois un gros mot (29 décembre 2026). BFM les sert toujours entières en 1280 x 720 ; ses
# vraies photos ont d'autres dimensions (19 images vérifiées à l'œil).
CAPTURE_TV = re.compile(r"nextradiotv\.com/[^/]+/0x0:1280x720/", re.I)


@functools.lru_cache(maxsize=1)
def medias_francophones() -> frozenset:
    """Noms des médias en français, tirés du tableau des sources de la veille (rien à tenir à jour ici)."""
    import veille_flux
    return frozenset(x["nom"].split(" — ")[0].strip().lower() for x in veille_flux.SOURCES if x["langue"] == "fr")


def est_francophone(source: str) -> bool:
    return (source or "").split(" — ")[0].strip().lower() in medias_francophones()


def image_valable(url: str) -> bool:
    if not (url and url.startswith("https://") and len(url) < 600 and not IMAGE_GENERIQUE.search(url) and not CAPTURE_TV.search(url)):
        return False
    hote = url[8:].split("/", 1)[0].lower()
    return not any(hote == d or hote.endswith("." + d) for d in PHOTOS_ECARTEES)


def construire_item(cand: dict, prochains: list[dict], archives: list[dict] | None = None, jour: str = "") -> dict:
    archives = archives or []
    liens, vus, extraits, image, texte_du = [], set(), [], {}, ""
    for a in articles_du_sujet(cand):
        if not image and not est_direct(a.get("titre") or "") and image_valable((a.get("image") or "").strip()) and lien_sur(a.get("lien")):
            image = {"image": a["image"].strip(), "image_source": (a.get("source") or "").split(" — ")[0].strip()}
        if avis_de_presse(a.get("titre") or ""):          # avis d'un journal : ni source, ni extrait du sujet
            continue
        u = a.get("lien")
        r = re.sub(r"\s+", " ", a.get("resume") or "").strip()
        if r and r not in extraits and not meme_titre(r, a.get("titre") or ""):
            extraits.append(r[:220])
        if lien_sur(u) and u.split("#")[0] not in vus:          # « …html#xtor=RSS-3 » : le même article, pas un second
            vus.add(u.split("#")[0])
            liens.append({"source": (a.get("source") or "").split(" — ")[0].strip() or "Article", "url": u,
                          "titre": (a.get("titre") or "").strip(), "extrait": r[:60]})
            texte_du = max(texte_du, a.get("date") or "", key=lambda d: _instant(d) or dt.datetime.min.replace(tzinfo=dt.timezone.utc))
    return {
        "id": cand.get("id") or "",
        "titre": (cand.get("titre_brut") or "").strip(),
        "domaine": domaine_du(cand),
        "score": round(float((cand.get("score") or {}).get("total") or 0), 1),
        "medias": list(cand.get("medias") or []),
        "liens": liens[:MAX_LIENS],
        "a_lire": list(cand.get("a_lire") or []),          # pour le Décryptage seulement, jamais montré
        "extraits": extraits[:3],
        "contexte": coupe_phrase(re.sub(r"\s+", " ", str((cand.get("dossier") or {}).get("contexte") or "")).strip(), RESUME_MAX),
        "recent": cand.get("date_la_plus_recente") or "",
        "date": date_actualite(cand.get("date_la_plus_recente") or "", jour),
        "couverture": couverture(cand, prochains, archives),
        "note": note_importance(cand),
        **({"texte_du": texte_du} if texte_du else {}),    # date des articles dont vient le texte, à ne pas confondre avec « recent »
        **image,
    }


def note_importance(cand: dict) -> int:
    """Importance de 1 à 5 donnée par la veille (0 si le passage n'en contient pas : ancien format)."""
    try:
        n = int((cand.get("dossier") or {}).get("importance") or 0)
    except (TypeError, ValueError):
        return 0
    return n if 1 <= n <= 5 else 0


def item_deja_traite(entree: dict, archives: list[dict], jour: str = "") -> dict | None:
    """Sujet de la presse déjà couvert par une édition (la veille ne le classe plus : il n'a ni médias ni liens)."""
    titre, ref = (entree.get("titre_brut") or "").strip(), (entree.get("edition_existante") or "").strip()
    if not titre or not ref:
        return None
    for e in archives:
        if meme_titre(e.get("titre", ""), ref) or meme_titre(e.get("question", ""), ref):
            return {"id": norm(titre)[:80].replace(" ", "-"), "titre": titre, "domaine": domaine_archive(e.get("domaine", "")),
                    "score": 0.0, "medias": [], "liens": [], "recent": "", "date": jour,
                    "couverture": {"etat": "traite", "date": e["date"], "titre": e.get("titre") or ref}}
    return None


def fusionner(histo: dict, veille: dict, archives: list[dict] | None = None) -> dict:
    """Ajoute le passage du jour à l'historique (idempotent) et garde les JOURS_CONSERVES derniers jours.
    Un sujet déjà montré un jour précédent n'est pas répété. Les explications déjà obtenues sont conservées."""
    jour = veille.get("genere_le") or ""
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", jour):
        raise ValueError("data/veille-candidats.json : champ « genere_le » absent ou invalide")
    jours = dict(histo.get("jours") or {})
    prochains = veille.get("prochains_sujets") or []
    archives = archives if archives is not None else charger_archives()
    deja = {it["id"] for j, items in jours.items() if j != jour for it in items}
    anciens = {it["id"]: it for it in jours.get(jour, [])}
    items = []
    for c in sorted(veille.get("candidats") or [], key=lambda x: x.get("rang") or 0):
        if not c.get("id") or c["id"] in deja or not (c.get("titre_brut") or "").strip() or avis_de_presse(c["titre_brut"]):
            continue
        items.append(construire_item(c, prochains, archives, jour))
    for entree in veille.get("deja_traites") or []:
        it = item_deja_traite(entree, archives, jour)
        if it and it["id"] not in deja and all(x["id"] != it["id"] for x in items):
            items.append(it)
    for it in items:      # garde ce qui a déjà été expliqué lors d'un passage précédent du même jour
        ancien = anciens.get(it["id"])
        if ancien:
            ecartes = set(ancien.get("liens_ecartes") or [])
            if ecartes:                      # article hors sujet déjà retiré : ni lui ni son extrait ne reviennent
                it["liens_ecartes"] = ancien["liens_ecartes"]
                perdus = {l["extrait"] for l in it["liens"] if l["url"] in ecartes}
                it["liens"] = [l for l in it["liens"] if l["url"] not in ecartes]
                it["extraits"] = [x for x in it["extraits"] if x[:60] not in perdus]
            # Rien de neuf dans la presse : les textes restent, avec les articles sur lesquels ils s'appuient. L'article reçu d'un doublon ne compte
            # pas comme un changement : titre et sous-titre étaient jetés puis réécrits, corrections à la main comprises (27 décembre 2026).
            memes_liens = bool(ancien.get("choisie")) or {l["url"] for l in it["liens"]} <= {l["url"] for l in ancien.get("liens") or []}
            if memes_liens:
                it["liens"], it["extraits"] = list(ancien.get("liens") or []), list(ancien.get("extraits") or it.get("extraits") or [])
                if ancien.get("coherence"):
                    it["coherence"] = ancien["coherence"]
            if ancien.get("resume_source"):      # résumé de secours : on laisse le modèle retenter au prochain passage
                if ancien.get("titre_fr") and not it.get("titre_fr"):
                    it["titre_fr"] = ancien["titre_fr"]
            elif ancien.get("en_clair") and len(ancien["en_clair"]) <= RESUME_MAX and memes_liens:
                for cle in ("titre_fr", "en_clair", "theme", "theme_origine", "titre_relu", "sans_fait", "texte_du", "points", "reunis"):
                    if ancien.get(cle):
                        it[cle] = ancien[cle]
            elif ancien.get("titre_fr") and not it.get("titre_fr"):     # titre traduit seul, sans explication
                it["titre_fr"] = ancien["titre_fr"]
            for cle in ("titre_relu", "sans_fait"):            # relecture du titre déjà faite, même pour une fiche sans résumé
                if ancien.get(cle):
                    it[cle] = ancien[cle]
            if ancien.get("choisie"):                          # demandée par le propriétaire : reste visible au passage suivant
                it["choisie"] = True
            if ancien.get("classe"):                           # zone et domaine déjà lus : on les garde
                it["domaine"], it["zone"], it["classe"] = ancien["domaine"], ancien["zone"], ancien["classe"]
                for cle in ("classe_titre", "etiquette_relue"):
                    if ancien.get(cle):
                        it[cle] = ancien[cle]
            if "theme" in ancien and "theme" not in it:         # thème déjà attribué (par le modèle ou, à défaut, par mots-clés)
                it["theme"], it["theme_origine"] = ancien["theme"], ancien.get("theme_origine", "mots-cles")
                if ancien.get("theme_v"):
                    it["theme_v"] = ancien["theme_v"]
            partis = {l.get("source") for l in ancien.get("liens", [])} - {l.get("source") for l in it["liens"]}
            if not it.get("image") and ancien.get("image") and ancien.get("image_source") not in partis:     # photo d'un passage précédent, pas celle d'un article parti
                it["image"], it["image_source"] = ancien["image"], ancien.get("image_source", "")
            if it.get("domaine") == "autre" and ancien.get("domaine") in DOMAINES and ancien["domaine"] != "autre":
                it["domaine"] = ancien["domaine"]       # rubrique déjà attribuée par le modèle
            if ancien.get("incoherent"):                       # fiche écartée par la relecture : elle le reste au passage suivant
                it["incoherent"] = ancien["incoherent"]
            if ancien.get("doublon_de"):                       # doublon déjà fusionné : la marque survit, la fiche gardée reçoit de nouveau ses médias
                it["doublon_de"] = ancien["doublon_de"]
                if ancien.get("depassee"):
                    it["depassee"] = True
    # Une fiche déjà montrée ce jour-là reste au jour où elle a paru, même si la veille ne la remonte plus à ce passage.
    # Sans cela elle disparaissait du jour, son identifiant n'était plus « déjà vu » et elle revenait le lendemain en « Nouveau ».
    presents = {it["id"] for it in items}
    items += [ancien for i, ancien in anciens.items() if i not in presents and i not in deja]
    par_id = {it["id"]: it for it in items}
    for it in items:
        cible = par_id.get(it.get("doublon_de") or "")
        if cible is not None and cible is not it and not it.get("depassee"):      # une nouvelle dépassée ne prête pas ses articles à celle qui la dément
            absorber(cible, it)
    marquer_importance(items, une_forcee())
    jours[jour] = items
    gardes = sorted(jours, reverse=True)[:JOURS_CONSERVES]
    return {
        "version": 2,
        "genere_le": jour,
        "sources": veille.get("sources") or {},
        "prochains_sujets": prochains,
        "jours": {j: jours[j] for j in gardes},
        "doublons_vus": histo.get("doublons_vus") or "",
        "depassees_vues": histo.get("depassees_vues") or "",
        "doublons_compares": histo.get("doublons_compares") or [],
    }


def completer_images(donnees: dict, limite: int = 30, lire=None) -> int:
    """Sujet du jour sans photo dans son flux : image d'aperçu (og:image) de son premier article, comme la revue de presse
    (press_images.py). Jamais bloquant ; au plus `limite` pages lues. L'image reste chez le média, jamais copiée."""
    if lire is None:
        try:
            from press_images import fetch_og_image
        except Exception:  # noqa: BLE001
            return 0
        lire = lambda u: fetch_og_image(u, timeout=6)    # noqa: E731
    ajout = essais = 0
    for it in donnees["jours"].get(donnees.get("genere_le"), []):
        if it.get("image") and image_valable(it["image"].strip()):
            continue
        for lien in [l for l in it.get("liens") or [] if not est_direct(l.get("titre") or "")]:    # le premier média qui donne une photo valable
            if essais >= limite:
                break
            essais += 1
            url = (lire(lien["url"]) or "").strip()
            if image_valable(url):
                it["image"], it["image_source"] = url, lien["source"]
                ajout += 1
                break
    return ajout


def sources_photos(donnees: dict) -> list[str]:
    """Photos affichées sur la page : celles des médias et, à défaut, l'image de l'édition liée au sujet."""
    out = []
    for items in donnees["jours"].values():
        for it in items:
            if image_valable(it.get("image") or "") and not it.get("photo_tue"):
                out.append(it["image"].strip())
            d = (it.get("couverture") or {}).get("date")
            if d and not it.get("image") and (ROOT / "assets/social/topic-images" / f"{d}.jpg").exists():
                out.append(f"assets/social/topic-images/{d}.jpg")
    return out


PLAFOND_MEDIAS = 25      # au-delà, un média de plus ne change plus le classement (neuf sujets étaient à égalité avec 15)


def couverture_medias(it: dict) -> int:
    """Nombre de médias qui reprennent le sujet (plafonné) : première mesure de son importance."""
    return min(len(it.get("medias") or []), PLAFOND_MEDIAS)


def marquer_importance(items: list[dict], forcee: str | None = None) -> None:
    """Pose `importance` ("haute" | "normale") et `une` (un seul sujet) sur les sujets d'un passage.
    Haute : bien noté par la veille (80 et plus) ou lié à un scénario prévu ou publié. Un sujet nommé dans
    data/actualite-une.json passe « À la une » sans toucher au HTML."""
    def poids(it):
        etat = (it.get("couverture") or {}).get("etat")
        # d'abord le nombre de médias ; le lien avec un scénario ne sert qu'à départager deux sujets à égalité
        # couverture_medias est plafonnée : au plafond, le vrai nombre départage (28 décembre 2026 : la Serbie passait devant les frappes à Cuba).
        return (couverture_medias(it), (it.get("note") or 0), len(it.get("medias") or []), etat in ("prevu", "traite") and bool(it.get("liens")), (it.get("score") or 0))
    for it in items:
        etat = (it.get("couverture") or {}).get("etat")
        it["importance"] = "haute" if ((it.get("note") or 0) >= 4 or (it.get("score") or 0) >= 80
                                       or (etat in ("prevu", "traite") and it.get("liens"))) else "normale"
        it["une"] = False
    candidats = [it for it in items if it.get("liens") and not it.get("incoherent") and not it.get("doublon_de")]
    choisi = next((it for it in candidats if forcee and it["id"] == forcee), None)
    if not choisi and candidats:
        choisi = max(candidats, key=lambda it: (it["importance"] == "haute", poids(it)))
    if choisi:
        choisi["une"], choisi["importance"] = True, "haute"


def une_forcee() -> str | None:
    d = charger_json(UNE_FORCEE, {})
    return d.get("id") if isinstance(d, dict) and isinstance(d.get("id"), str) else None


# ---------------------------------------------------------------- explications (modèle)

def textes_sources(it: dict) -> str:
    """Tout ce que la presse dit de ce sujet (titres, puis extraits des articles) : seule matière permise au modèle."""
    titres = [it["titre"]] + [l["titre"] for l in it["liens"] if l.get("titre") and l["titre"] != it["titre"]]
    lignes = [f"  - {t}" for t in titres[:4]] + [f"  · extrait : {x}" for x in (it.get("extraits") or [])[:3]]
    return "\n".join(lignes)


def prompt_explications(lot: list[dict], retours: dict | None = None, prudent: bool = False) -> str:
    retours = retours or {}
    blocs = []
    for it in lot:
        lignes = textes_sources(it)
        medias = ", ".join(it["medias"][:4]) or "médias non précisés"
        bloc = f"[{it['id']}] Médias : {medias}\n{lignes}"
        if it["id"] in retours:
            bloc += f"\n  ATTENTION, ta version précédente a été refusée : {retours[it['id']]} Réécris sans cet élément."
        blocs.append(bloc)
    forme = ("- \"en_clair\" : UNE seule phrase courte (180 caractères au plus) qui reformule fidèlement le titre et les extraits, "
             "sans rien ajouter ;\n" if prudent else
             "- \"en_clair\" : EXACTEMENT deux phrases courtes, 250 caractères au plus en tout. Elles s'affichent sous le titre, que le lecteur "
             "vient de lire : la première ne le répète jamais, même avec d'autres mots ; elle apporte ce qu'il ne dit pas (circonstances, chiffre, acteur, réaction, suite), pris dans les sources. "
             "Mauvais, sous « Un drone s'écrase en Pologne » : « Un drone s'est écrasé en Pologne, selon les autorités. » Bon : « L'armée polonaise confirme la violation de son espace aérien. » "
             "La seconde dit ce que cela change ou pourquoi cela compte ;\n")
    return (
        "Tu rédiges les fiches d'une page d'actualité française, lue par un public non spécialiste.\n"
        "Pour chaque sujet ci-dessous, tu reçois des titres de presse (parfois en anglais) et, souvent, des extraits d'articles. Tu renvoies :\n"
        "- \"titre\" : un titre français accrocheur et factuel, 70 caractères au plus : une vraie phrase, avec ses articles et son verbe (« Le pape prie pour la paix », jamais « Pape prie pour paix »), sans point final. "
        "Une alerte levée s'écrit par sa fin (« Fin de l'alerte cyclonique en Polynésie », jamais « Alerte cyclonique levée ») : le lecteur doit comprendre dès le premier mot. "
        "Il est lu seul, sans aucun autre texte : on sait toujours de qui ou de quoi il parle. Un nom célèbre en France est gardé (Trump, Orange) ; "
        "un nom peu connu est remplacé par sa fonction et son pays (« le président de l'Assemblée du Sénégal », « un investisseur néo-zélandais ») ;\n" + forme +
        "\n"
        "Règles strictes :\n"
        "- Le sujet est celui du PREMIER titre de chaque bloc : ignore tout titre ou extrait qui parle d'un autre événement.\n"
        "- Appuie-toi UNIQUEMENT sur les titres et extraits fournis pour CE sujet. N'ajoute aucun chiffre, nom, lieu, date, cause, "
        "auteur ni fait qui n'y figure pas. Traduis fidèlement les titres anglais.\n"
        "- Aucun superlatif ni comparaison (« le plus », « depuis des années », « historique ») sauf s'ils sont dans les titres.\n"
        "- La seconde phrase explique l'enjeu en termes généraux (ce qui est en jeu, ce qu'il faut suivre), "
        "sans introduire aucun fait nouveau.\n"
        "- Phrases simples, une idée par phrase, pas de jargon, pas de sigle épelé, pas de formule creuse.\n"
        "- Le titre se comprend seul, sans connaître le sujet : il dit QUI fait QUOI. Un nom de produit, de service ou de société peu connu "
        "est suivi de sa nature (« Gemini Agent, l'assistant de Google ») ; pas de surnom ni d'argot de presse.\n"
        "- Titre : jamais un sigle, un organisme étranger ou une personne peu connue en France sans dire de qui ou de quoi il s'agit. "
        "Remplace-les par leur fonction, avec le pays, si les sources la donnent (« Sénégal : le président de l'Assemblée visé par une enquête anticorruption », "
        "jamais « L'Ofnac enquête sur Ousmane Sonko »). Les noms connus de tous (ONU, SNCF, Trump, Macron) restent tels quels.\n"
        "- Titre : une maladie, un virus ou une substance est annoncé par sa nature (« Le virus Ebola a fait plus de 7 000 morts », jamais « Ebola a fait »), "
        "et un pays par son nom, jamais par un sigle (« en République démocratique du Congo », jamais « en RDC » ; États-Unis, Royaume-Uni).\n"
        "- Le titre rapporte un FAIT précis de l'actualité : quelqu'un a fait, décidé, dit ou découvert quelque chose. Jamais une vérité générale "
        "au présent (« L'IA donne des conseils dangereux », « Les écrans abîment le sommeil »). Une étude ou un test se raconte comme un fait : qui ou quoi a été testé, "
        "et le résultat.\n"
        "- Le titre dit ce que la chose fait concrètement et à qui, jamais seulement qu'elle est « dangereuse », « inquiétante » ou « critiquée » ; "
        "il la nomme par ce qu'elle est pour le lecteur (« Des assistants d'IA testés sur la santé ont donné des conseils dangereux quand le patient insistait », "
        "jamais « Des IA médicales deviennent dangereuses »).\n"
        "- Le titre ne dit jamais plus que les faits : une décision à venir, une menace, un projet ou un soupçon se lit comme tel "
        "(« Cuba : Trump tranchera sur une intervention militaire d'ici quelques semaines », jamais « Trump décidera d'une intervention militaire contre Cuba »).\n"
        "- Un auteur, une origine ou une cause que les sources disent probable, soupçonné ou présumé (« suspected », « likely ») le reste dans le titre "
        "(« Un drone probablement russe s'écrase en Pologne », jamais « Un drone russe s'écrase en Pologne »).\n"
        "- Si les titres et extraits ne disent pas de quel fait il s'agit (titre d'éditorial, formule, citation, avis d'un journal), "
        "renvoie titre et en_clair vides. N'écris jamais « selon un journal » ni « publie un article intitulé ».\n"
        "- Un titre n'est pas une question dont la réponse figure déjà dans les sources : donne la réponse.\n"
        "- Sujet de sport : le titre commence par le nom du sport (« Cricket : … », « Rugby : … ») dès que le titre ne le dit pas déjà ; "
        "il se déduit des titres et extraits (runs, test-match, essai, set…). Un terme propre à un sport peu suivi en France "
        "est expliqué en quelques mots dans en_clair.\n"
        "- Un intitulé d'émission ou de journal daté (« Journal de 18h », « Émission du… ») n'est pas un titre : "
        "titre fondé sur ce que disent les extraits, ou titre et en_clair vides s'ils ne disent rien de précis.\n"
        "- Ne parle jamais de toi, d'intelligence artificielle ni de la source de ces consignes.\n\n" + pedagogie.REGLE + "\n\n"
        "Réponds par un JSON : {\"items\": [{\"id\": \"...\", \"titre\": \"...\", \"en_clair\": \"...\", \"matiere\": \"...\"}]} "
        "avec un élément par sujet, l'id recopié à l'identique.\n\n"
        "SUJETS :\n" + "\n\n".join(blocs)
    )


def prompt_verification(lot: list[dict]) -> str:
    blocs = []
    for it in lot:
        lignes = textes_sources(it)
        titres = f"\nTitre proposé : {it['titre_fr']}"
        clair = f"\nExplication proposée : {it['en_clair']}"
        if it.get("relu_seul") == "titre":          # relecture des titres : on ne juge que ce qui vient d'être réécrit
            clair = "\nExplication : déjà relue, ne la juge pas."
        elif it.get("relu_seul"):
            titres = f"\nTitre (déjà relu, ne le juge pas) : {it['titre_fr']}"
        blocs.append(f"[{it['id']}]\nTitres de presse et extraits :\n{lignes}{titres}{clair}")
    return (
        "Tu es relecteur factuel. Pour chaque sujet, compare le titre et l'explication proposés aux titres de presse.\n"
        f"Nous sommes le {dates_texte.en_clair(dates_texte.aujourdhui())} : ok=false si un fait à venir est écrit comme déjà commencé (« en vigueur depuis le 1er janvier », écrit la veille).\n"
        "Réponds ok=true UNIQUEMENT si chaque fait (chiffre, nom, lieu, cause, auteur, comparaison) du titre et de l'explication "
        "figure dans les titres ou extraits de presse, ou en est une traduction fidèle. Réponds ok=false dès qu'un fait, un adjectif de "
        "jugement ou une comparaison n'y figure pas, ou si le sens est déformé (un « probablement », « soupçonné » ou « suspected » des sources disparu du titre), ou si l'explication parle d'un autre événement "
        "que celui du premier titre. Nommer le sport d'un sujet sportif, ou expliquer un terme de ce sport, n'est pas un fait ajouté ; "
        "réponds ok=false si un titre de sport ne dit pas de quel sport il s'agit. Réponds aussi ok=false si le titre ne se comprend pas seul pour un lecteur non spécialiste "
        "(nom de produit ou de société inconnu sans précision, sigle ou organisme étranger, personne peu connue en France citée sans sa fonction, jargon, intitulé d'émission daté). "
        "Lis enfin le titre SEUL, sans rien d'autre : ok=false si on ne sait pas de quel sujet il parle "
        "(« Une attaque à repousser selon un journal »). ok=false si le titre énonce une généralité au lieu d'un fait précis. ok=false encore si le titre nomme mal la chose, ou se contente de la dire "
        "dangereuse, inquiétante ou critiquée sans dire ce qu'elle fait et à qui (« Des IA médicales deviennent dangereuses » pour des assistants d'IA "
        "grand public qui donnent de mauvais conseils de santé quand on insiste). Au moindre doute : ok=false.\n\n"
        "Réponds par un JSON : {\"items\": [{\"id\": \"...\", \"ok\": true, \"probleme\": \"\"}]} "
        "avec un élément par sujet, l'id recopié à l'identique.\n\nSUJETS :\n" + "\n\n".join(blocs)
    )


def explication_valide(e: dict) -> bool:
    titre, clair = e.get("titre"), e.get("en_clair")
    return (isinstance(titre, str) and 15 <= len(titre.strip()) <= 160
            and isinstance(clair, str) and 40 <= len(clair.strip()) <= RESUME_MAX)


def prompt_titres(lot: list[dict], refus: dict | None = None) -> str:
    refus = refus or {}
    lignes = "\n\n".join(f"[{it['id']}]\nTitre : {it.get('titre_fr') or it['titre']}\n"
                        f"Médias : {', '.join((it.get('medias') or [])[:3])}\nSous-titre : {it.get('en_clair') or '(aucun)'}\nCe que disent les sources :\n{textes_sources(it)}"
                        + (f"\nATTENTION, ta proposition précédente a été refusée : {refus[it['id']]} Recommence sans cet élément, au plus près des sources." if it["id"] in refus else "") for it in lot)
    return (
        "Tu es secrétaire de rédaction d'un journal français grand public. Tu relis les titres, que le lecteur voit souvent seuls, et le sous-titre affiché juste dessous.\n\n"
        + pedagogie.REGLE_TITRES + "\n\n"
        "Un bon titre :\n"
        "1. rapporte un FAIT précis : quelqu'un a fait, décidé, dit ou subi quelque chose, ou une étude a trouvé quelque chose. "
        "Mauvais : « L'IA donne des conseils dangereux ». Bon : « Des assistants d'IA testés sur la santé ont donné des conseils dangereux » ;\n"
        "2. est une vraie phrase française, avec ses articles. Mauvais : « Hezbollah suspend manifestations pour Noël ». "
        "Bon : « Le Hezbollah suspend les manifestations au Liban pour Noël ». La forme « Lieu ou sujet : fait » est bonne aussi ;\n"
        "3. ne dit pas plus que le résumé. Mauvais : « Trump décidera d'une intervention militaire contre Cuba ». "
        "Bon : « Trump tranchera dans les prochaines semaines sur une intervention à Cuba » ;\n"
        "4. se comprend seul : on sait qui, quoi et où ; une personne ou un organisme peu connu en France est présenté par sa fonction et son pays ; "
        "une maladie ou une substance est annoncée par sa nature (« Le virus Ebola », jamais « Ebola » seul) et un pays par son nom, jamais par un sigle (« RDC »). La fonction d'une personne est celle qu'écrivent les sources, jamais celle que tu connais : elle a pu changer. Si elles ne la disent pas, écris seulement son nom ;\n"
        "5. n'a pas de mot vague ou creux (« suscite des polémiques », « entre tradition et controverse », « retour sur »).\n\n"
        "Pour chaque fiche, renvoie :\n"
        "- \"fait\" : false si la fiche ne rapporte AUCUN événement récent (émission ou journal de radio, extrait ou rediffusion, entretien ou portrait d'une personne, "
        "critique, palmarès, rétrospective, tour d'horizon, généralité, chronique, opinion, album de photos), sinon true. "
        "Une étude, un sondage, une déclaration publique, une enquête qui révèle quelque chose ou une fête en cours sont des faits. Sans résumé, juge sur le titre ; en cas de doute, true ;\n"
        "- \"frappant\" : le détail le plus fort des sources, en quelques mots : ce qu'un lecteur raconterait à un ami (chiffre, conséquence pour les gens, première fois, contradiction) ;\n"
        "- \"titre\" : une phrase de 70 caractères au plus, espaces compris (compte-les), bâtie sur ce détail, avec un verbe d'action. Il sert partout, page, images et vidéo : le reste va dans le sous-titre. Une seule idée : pas deux nouvelles collées par une virgule. "
        "Exemple : « Séisme au Chili : des dégâts et des victimes, le président s'exprime » devient « Un séisme prive d'eau un million de Chiliens ». "
        "Recopie l'ancien titre seulement s'il est déjà bâti ainsi ;\n"
        "- \"nouveau\" : le ou les faits des sources que TON titre ne dit pas et qui aident le plus à comprendre ;\n"
        "- \"sous_titre\" : une ou deux phrases courtes et complètes, avec leur point final, entre 50 et 240 caractères, écrites UNIQUEMENT avec ces faits nouveaux. Avant de répondre, relis-le juste après ton titre : "
        "si la première phrase raconte la même chose que le titre, même avec d'autres mots ou plus de détails, supprime-la et commence par la suite. Vide si la fiche n'en a pas.\n"
        "Tu n'écris que ce que disent la fiche et ses sources : aucun nom, chiffre, lieu, cause ou fait qui n'y est pas. "
        "Garde l'attribution (« selon… », « affirme », « probablement ») et la marge des nombres (« plus de », « près de »), même s'il faut couper ailleurs, et le refus ou le « mais » (« Trump refuse de signer la loi mais la laisse passer », jamais « Trump laisse passer la loi »). Pas de point final, pas de question.\n\n"
        "Réponds par un JSON : {\"items\": [{\"id\": \"...\", \"fait\": true, \"frappant\": \"...\", \"titre\": \"...\", \"nouveau\": \"...\", \"sous_titre\": \"...\"}]}, l'id recopié à l'identique.\n\nFICHES :\n" + lignes)


def _titre_fidele(nouveau: str, it: dict) -> bool:
    """Un titre corrigé n'apporte ni chiffre ni nom propre absents de la fiche (titre, résumé, titres de presse)."""
    fiche = " ".join([it["titre_fr"], it.get("en_clair") or "", textes_sources(it)])
    connu = norm(fiche)
    chiffres = set(re.findall(r"\d+", nouveau)) - set(re.findall(r"\d+", fiche))
    noms = [norm(m) for m in re.findall(r"(?<=[\s'’«(-])[A-ZÀ-Ý][\w-]+", nouveau)]
    mots = lambda texte: re.findall(r"[A-Za-zÀ-ÿ]+", texte)
    ecrits = {m[1:] for m in mots(fiche)}
    sigles = {fin.lower() for fin in ecrits if fin != fin.lower()}
    casse = all(m[1:] in ecrits for m in mots(nouveau) if m[1:].lower() in sigles)      # « SpaceX » ne devient pas « Spacex »
    return not chiffres and casse and all(n[:5] in connu for n in noms)


DOUTE = re.compile(r"suspect|soupconn|accus|presum|probabl|possibl|aurai|alleged|reportedly|attribu")


def _doute_perdu(nouveau: str, ancien: str) -> bool:
    """« Suspecté d'avoir commandité » ne devient pas « interpellé pour avoir commandité » (27 décembre 2026) : si l'ancien titre porte un
    doute ou une présomption d'innocence, le nouveau en porte un aussi. Contrôle fixe : le relecteur factuel laissait passer."""
    return bool(DOUTE.search(norm(ancien))) and not re.search(DOUTE.pattern + r"|\bselon\b|affirme", norm(nouveau))


def _chiffres(texte: str) -> set:
    return set(re.findall(r"\d+", re.sub(r"(?<=\d)[\s\u202f\xa0](?=\d{3})", "", texte)))


def _matiere(it: dict) -> str:
    """Tout ce que la fiche affirme : la seule preuve admise pour un chiffre."""
    return " ".join([it.get("titre_fr") or "", it.get("en_clair") or "", textes_sources(it)])


MARGE_CHIFFRE = r"(plus de|pres de|environ|au moins|moins de|quelque|une|over|more than|nearly|about|at least|almost|some) "


# « Au moins huit morts » était devenu « huit personnes » (essai du 30 décembre 2026) : les nombres écrits en lettres comptent aussi.
NOMBRES_EN_LETTRES = "deux|trois|quatre|cinq|six|sept|huit|neuf|dix|onze|douze|treize|quatorze|quinze|seize|vingt|trente|quarante|cinquante|soixante|cent|mille"


def _marge_perdue(nouveau: str, matiere: str) -> bool:
    """« Plus de 3 000 immeubles » ne devient pas « 3 000 immeubles » : un nombre que les sources donnent toujours avec une marge la garde."""
    colle = lambda x: re.sub(r"(?<=\d)[ .,](?=\d{3})", "", norm(x))
    n, m = colle(nouveau), colle(matiere)
    for x in set(re.findall(rf"\b(?:\d{{2,}}|{NOMBRES_EN_LETTRES})\b", n)):
        dans = len(re.findall(rf"\b{x}\b", m))
        if dans and dans == len(re.findall(rf"{MARGE_CHIFFRE}{x}\b", m)) and not re.search(rf"{MARGE_CHIFFRE}{x}\b", n):
            return True
    return False


def _fonction_inventee(texte: str, matiere: str) -> str:
    """« Le ministre des Armées », écrit d'une personne que les sources disent Premier ministre : le modèle recopiait sa fonction d'autrefois
    (deux fois le 27 décembre 2026). Renvoie la fonction en cause, ou une chaîne vide."""
    m = norm(matiere)
    if not re.search(r"premiere? ministre|prime minister", m):
        return ""
    for f in re.finditer(r"\bministre (?:des|du|de la|de l|de) (\w{4,})", norm(texte)):
        if f.group(1)[:5] not in m:
            return f.group(0)
    return ""


def _defaut_fixe(it: dict) -> str:
    """Les fautes qu'un calcul suffit à voir, sur le texte neuf comme sur l'ancien : doute disparu, marge d'un chiffre disparue."""
    presse, sources = it.get("titre") or "", textes_sources({**it, "liens": it.get("liens") or []})
    pb = []
    if _doute_perdu(it["titre_fr"], presse):
        pb.append(f"Titre : la presse exprime un doute (« {presse[:90]} »), garde-le.")
    if _marge_perdue(it["titre_fr"], sources):
        pb.append("Titre : les sources donnent ce nombre avec une marge (« plus de », « près de », « au moins »), garde-la.")
    for nom, cle in (("Titre", "titre_fr"), ("Sous-titre", "en_clair")):
        pb += [f"{nom} : {d}" for d in dates_texte.defauts(it.get(cle) or "")]
        f = _fonction_inventee(it.get(cle) or "", f"{presse} {sources}")
        if f:
            pb.append(f"{nom} : aucune source n'écrit « {f} », elles parlent du Premier ministre.")
    return " ".join(pb)


OMISSION = re.compile(r"\b(omet|omis|ne mentionne pas|ne precise pas|n.indique pas|il manque|il faut preciser)\b")
GRAVE = re.compile(DOUTE.pattern + r"|plus de|pres de|au moins|selon|affirme|coupable|sigle|comprend")


SANS_FAUTE = re.compile(r"\b(est correct|sont corrects|c.est correct|pas de faute|pas une faute|aucune faute)\b")
CORRIGER = re.compile(r"\b(corriger|corrigez|corrige|remplacer|remplacez|ecrire|ecrivez|il faudrait|devrait|mais|cependant|toutefois)\b(?!.*\b(pas de faute|pas une faute|aucune faute|c.est correct)\b)")


def _vraie_faute(motif) -> str:
    """Un titre ne dit jamais tout : « il ne précise pas que… » n'est une faute que si le manque change le sens (doute, marge, sigle)."""
    motif = str(motif or "").strip()
    if SANS_FAUTE.search(norm(motif)) and not CORRIGER.search(norm(motif)):      # « Le titre est correct » était compté comme un refus, et réécrit pour rien
        return ""
    return "" if OMISSION.search(norm(motif)) and not GRAVE.search(norm(motif)) else motif


def prompt_controle_titres(lot: list[dict]) -> str:
    """Contrôle final du couple titre et sous-titre, par des questions précises : le relecteur général (`prompt_verification`) laissait passer
    « 3 000 » pour « plus de 3 000 », un accusé devenu coupable ou une cause que personne n'avance (essai à l'aveugle sur 59 titres, 27 décembre 2026)."""
    blocs = "\n\n".join(f"[{it['id']}]\nSOURCES :\n{textes_sources(it)}\nTITRE : {it['titre_fr']}\nSOUS-TITRE : {it['en_clair'] or '(vide)'}" for it in lot)
    return (
        "Tu es le dernier contrôle avant publication. Pour chaque nouvelle, cherche activement une faute dans le titre et le sous-titre, en les comparant aux SOURCES.\n"
        "Dans l'ordre :\n"
        "1. chaque nombre : le même dans les sources, avec sa marge (« plus de », « près de ») ; une année est écrite dans les sources ;\n"
        "2. chaque lieu : l'événement s'y est bien passé (un missile venu du Yémen qui tombe à Riyad, c'est en Arabie saoudite) ;\n"
        "3. qui a fait quoi : personne n'est présenté comme coupable s'il est seulement soupçonné, accusé ou poursuivi ; « attribué à », « selon », « probablement », « affirme » restent quand les sources le disent ; la fonction d'une personne (ministre, président…) est celle qu'écrivent les sources ;\n"
        "4. chaque cause, but, durée ou qualificatif figure dans les sources ;\n"
        "5. le sous-titre apprend un fait que le titre ne dit pas, sa première phrase ne raconte pas la même chose que le titre, et il ne le contredit pas (titre : « le pays pourrait perdre des habitants », sous-titre : « 47 000 habitants de plus ») ; deux études différentes ne sont jamais mêlées, chacune garde son auteur ;\n"
        "6. le titre se comprend seul, sans sigle ni nom inconnu non expliqué, et c'est une phrase correcte.\n"
        "7. le raccourci : le titre est court et accrocheur, il ne doit pas tromper. Un lecteur qui ne lit que lui croit-il quelque chose que les sources ne disent pas "
        "(un projet devenu une décision, une partie devenue tout, un propos durci, une citation changée, un lien de cause inventé, un mot plus fort que les faits) ? Si oui, c'est une faute.\n"
        "8. une loi, un recours, un procès ou un accord : après avoir lu le titre et le sous-titre, un lecteur qui n'a rien suivi sait ce que cela change et pour qui. Sinon, et si les sources le disent, c'est une faute du sous-titre : écris ce qu'il doit ajouter.\n"
        "Ne signale que de vraies fautes : un détail omis, un synonyme exact ou une traduction fidèle n'en sont pas.\n\n"
        "À part, pour chaque nouvelle : « titre_parle_de » (qui et quel fait, dix mots au plus), « sous_titre_parle_de » (pareil, pour sa PREMIÈRE phrase seulement), puis « meme_histoire » : true si cette première phrase "
        "donne la cause, un détail, la suite ou la conséquence du fait du titre, ou présente la personne du titre ; false si elle passe à d'autres personnes et à un autre épisode de la même affaire "
        "(titre : « 33 Français de passage se signalent », sous-titre : « Donald Trump s'est félicité des frappes » : false). Le même thème ne suffit pas : false aussi si les rôles s'inversent sans explication (titre : « Un adolescent tué par un drone russe pendant la trêve », sous-titre : « La Russie accuse l'Ukraine d'avoir violé la trêve » : false, rien sur la victime ni sur l'attaque du titre).\n\n"
        "Réponds par un JSON : {\"items\": [{\"id\": \"...\", \"titre_parle_de\": \"\", \"sous_titre_parle_de\": \"\", \"meme_histoire\": true, \"titre\": \"\", \"sous_titre\": \"\"}]}, l'id recopié à l'identique ; « titre » et « sous_titre » restent vides si tout est bon, "
        "sinon la faute et comment la corriger, en une phrase. N'écris jamais « le titre est correct » : laisse vide.\n\nNOUVELLES :\n" + blocs)


def marque_titre(it: dict) -> str:
    """Empreinte du titre et du sous-titre relus ensemble : si l'un change, le couple est relu (1er janvier 2027 : un sous-titre venu d'une autre fiche).
    À poser dans `titre_relu` après une correction à la main : sans elle, le modèle réécrivait par-dessus."""
    return hashlib.sha1(f'{it.get("titre_fr") or it["titre"]}|{it.get("en_clair") or ""}'.encode()).hexdigest()[:10]


def texte_relu(it: dict) -> bool:
    """Seul un titre contrôlé avec son sous-titre part sur les réseaux ; sans réponse du relecteur, la nouvelle attend le passage suivant."""
    return it.get("titre_relu") == marque_titre(it) and not it.get("titre_a_revoir")


def relire_titres(donnees: dict, appel=None, journal=print, controle=None, appel_mineures=None) -> int:
    """Une relecture consacrée aux seuls titres (demande du propriétaire, 25 décembre 2026 : « nous présentons des faits, pas des phrases globales »).
    La relecture des faits, qui vérifie tout à la fois, laissait passer les généralités et le style télégraphique. Chaque titre n'est relu qu'une
    fois ; une correction infidèle à la fiche est ignorée. Le sous-titre est relu en même temps : il apprend quelque chose de plus que le titre
    (27 décembre 2026). Tout ce qui est réécrit repasse devant le relecteur factuel ; sans son accord, un seul second essai, puis l'ancien texte reste. Renvoie le nombre de titres corrigés."""
    marque = marque_titre
    # Aujourd'hui et hier, avec ou sans résumé (26 décembre 2026 : « Journal de 7 h », sans résumé, échappait à la relecture).
    hier = (date_iso(donnees["genere_le"]) - dt.timedelta(days=1)).isoformat()
    a_faire = [it for j in (donnees["genere_le"], hier) for it in donnees["jours"].get(j, []) if not it.get("incoherent")
               and not it.get("doublon_de") and (it.get("titre_relu") != marque(it) or (j == donnees["genere_le"] and dates_texte.defauts(f'{it.get("titre_fr") or it["titre"]}. {it.get("en_clair") or ""}')))]
    if not a_faire:
        return 0
    if appel is None:
        cle = os.environ.get("OPENROUTER_API_KEY")
        if not cle:
            return 0
        import redaction_claude
        appel, controle = redaction_claude.pour_titres(_appel_modele(MODELE_TITRES, cle), journal), controle or _appel_modele(MODELE_VERIF, cle)
        appel_mineures = _appel_modele(MODELE, cle)
    controle, appel_mineures = controle or appel, appel_mineures or appel
    importante = lambda it: (it.get("note") or 0) >= NOTE_TITRES
    from reseaux import sans_redite          # à l'appel : reseaux importe ce module
    CLES = ("titre_fr", "en_clair")
    corriges, refus, restants, defauts = set(), {}, a_faire, {}
    for tour in range(TOURS_TITRES):         # on recommence, avec le motif du refus, tant qu'un texte n'est pas bon (propriétaire : « 100 % de succès »)
        encore = []
        groupes = ((appel, [it for it in restants if importante(it)]), (appel_mineures, [it for it in restants if not importante(it)]))
        for ecrire, lot in [(ecrire, fiches[i:i + LOT_TITRES]) for ecrire, fiches in groupes for i in range(0, len(fiches), LOT_TITRES)]:
            try:
                par_id = {str(e.get("id")): e for e in elements_reponse(ecrire(prompt_titres(lot, refus)))}
            except Exception as err:        # noqa: BLE001 — jamais bloquant : ces titres seront relus au passage suivant
                journal(f"Relecture des titres : lot ignoré ({type(err).__name__})")
                continue
            essais = {}
            for fiche in lot:
                it, e = dict(fiche), par_id.get(fiche["id"])
                if not e:
                    encore.append(fiche)
                    continue
                if tour == 0:
                    fiche.pop("sans_fait", None)
                    if e.get("fait") is False:
                        fiche["sans_fait"] = True
                if not it.get("titre_fr") or not it.get("en_clair"):
                    fiche["titre_relu"] = marque(fiche)
                    continue
                presse = f"{fiche['titre_fr']} {fiche['titre']}"
                x = re.sub(r"\s+", " ", str(e.get("titre") or "")).strip().rstrip(".")
                if 12 <= len(x) <= TITRE_MAX and _titre_fidele(x, it) and not _doute_perdu(x, presse) and not _marge_perdue(x, _matiere(fiche)):
                    it["titre_fr"] = x
                s = re.sub(r"\s+", " ", str(e.get("sous_titre") or "")).strip()
                s += "" if not s or s[-1] in ".!?»…" else "."
                if 40 <= len(s) <= RESUME_MAX and _titre_fidele(s, it) and sans_redite(it["titre_fr"], s) == s and not _marge_perdue(s, _matiere(fiche)):
                    it["en_clair"] = s
                it["en_clair"] = sans_redite(it["titre_fr"], it["en_clair"])
                essais[it["id"]] = it
            try:                            # le contrôle juge tout le couple, même un texte ancien resté tel quel
                verdicts = {str(v.get("id")): v for v in elements_reponse(controle(prompt_controle_titres([it for it in essais.values()])))} if essais else {}
            except Exception as err:        # noqa: BLE001
                journal(f"Relecture des titres : contrôle impossible ({type(err).__name__})")
                verdicts = {}
            for fiche in lot:
                it, v = essais.get(fiche["id"]), verdicts.get(fiche["id"])
                if not it:
                    continue
                if not v:                   # pas de réponse n'est pas un accord (1er janvier 2027) : la fiche est redemandée
                    encore.append(fiche)
                    continue
                v = {**v, "titre": _vraie_faute(v.get("titre")), "sous_titre": _vraie_faute(v.get("sous_titre"))}
                if v.get("meme_histoire") is False and it["en_clair"]:      # 30 décembre 2026 : « 33 Français à Cuba », puis « Donald Trump s'est félicité »
                    v["sous_titre"] = (f"Sous-titre : il parle d'autre chose ({str(v.get('sous_titre_parle_de') or '')[:80]}) que le titre ({str(v.get('titre_parle_de') or '')[:80]}). "
                                       f"Sa première phrase raconte la suite du titre ; si les sources n'en disent rien, change de titre. {v['sous_titre']}").strip()
                fixe = _defaut_fixe(it)
                if len(it["titre_fr"]) > TITRE_MAX and tour < TOURS_TITRES - 1:      # au dernier essai, un titre juste mais long vaut mieux que rien
                    fixe = f"{fixe} Titre : trop long, 70 caractères au plus ; garde le détail le plus fort, le reste va dans le sous-titre.".strip()
                if fixe:
                    v["titre"] = f"{fixe} {v.get('titre') or ''}".strip()
                pb = " ".join(str(v.get(c) or "").strip() for c in ("titre", "sous_titre")).strip()
                if not it["en_clair"]:
                    pb = f"{pb} Sous-titre : il répétait le titre.".strip()
                if pb:
                    refus[fiche["id"]] = pb[:400]
                    defauts[fiche["id"]] = (fiche, it, v)
                    encore.append(fiche)
                    continue
                defauts.pop(fiche["id"], None)
                fiche.pop("titre_a_revoir", None)
                avant = tuple(fiche.get(c) for c in CLES)
                fiche.update({c: it[c] for c in CLES if it.get(c)})
                if tuple(fiche.get(c) for c in CLES) != avant:
                    corriges.add(fiche["id"])
                    journal(f"Titre corrigé : {avant[0][:80]} → {it['titre_fr'][:80]} (sous-titre : {it['en_clair'][:120]})")
                fiche["titre_relu"] = marque(fiche)
        restants = encore
        if not restants:
            break
    for fiche, it, v in defauts.values():    # jamais validé : la partie sans reproche est prise, l'autre garde l'ancien texte ; une redite s'en va toujours
        if not str(v.get("titre") or "").strip() and sans_redite(it["titre_fr"], fiche["en_clair"]):
            fiche["titre_fr"] = it["titre_fr"]
        if not str(v.get("sous_titre") or "").strip() and it["en_clair"] and sans_redite(fiche["titre_fr"], it["en_clair"]) == it["en_clair"]:
            fiche["en_clair"] = it["en_clair"]
        fiche["en_clair"] = sans_redite(fiche["titre_fr"], fiche["en_clair"]) or fiche["en_clair"]
        fiche["titre_a_revoir"] = refus[fiche["id"]][:200]      # tant qu'il est douteux, il ne part pas sur les réseaux (reseaux.py)
        fiche["titre_relu"] = marque(fiche)
        journal(f"Titre à revoir : {fiche['titre_fr'][:80]} — {refus[fiche['id']][:200]}")
    journal(f"Titres relus : {len(a_faire)} (dont {sum(map(importante, a_faire))} de note {NOTE_TITRES} et plus), corrigés : {len(corriges)}, validés : {sum(map(texte_relu, a_faire))}, à revoir : {len(defauts)}")
    return len(corriges)


def deja_parus(it: dict, donnees: dict, editions: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """(date, titre) de ce que le site a déjà publié sur ce sujet, trois jours avant la fiche ou plus : éditions des six dernières semaines et
    actualités gardées. Au moins deux mots significatifs en commun, sans compter les mots courants."""
    jour, mots = date_iso(it.get("date") or donnees["genere_le"]), mots_cles(it.get("titre_fr") or it["titre"]) - MOTS_COURANTS
    fin, debut = (jour - dt.timedelta(days=3)).isoformat(), (jour - dt.timedelta(days=42)).isoformat()
    connus = [(d, t) for t, d in editions] + [(j, x.get("titre_fr") or x["titre"]) for j, items in donnees["jours"].items() for x in items
                                              if not x.get("incoherent") and not x.get("doublon_de")]
    proches = [(len(mots & mots_cles(t)), d, t) for d, t in connus if debut <= d <= fin]
    return [(d, t) for n, d, t in sorted(proches, reverse=True) if n >= 2][:4]


def prompt_anciens(lot: list[tuple[dict, list]]) -> str:
    blocs = "\n\n".join(f"[{it['id']}]\nTitre : {it.get('titre_fr') or it['titre']}\nRésumé : {it.get('en_clair') or '(aucun)'}\nArticles du jour :\n{textes_sources(it)}\n"
                        "Déjà publié chez nous :\n" + "\n".join(f"- {d} : {t}" for d, t in connus) for it, connus in lot)
    return (
        "Tu es chef d'édition d'un journal. La page montre les nouvelles du jour. Une analyse publiée aujourd'hui sur un événement déjà raconté il y a "
        "plusieurs jours n'est pas une nouvelle.\n\nPour chaque fiche, compare le titre à la liste « Déjà publié chez nous » :\n"
        "- \"ancien\" : true si l'événement annoncé par le titre est le MÊME que celui d'une ligne déjà publiée (même élection, même accident, même décision) "
        "et que les articles du jour n'apportent aucun fait nouveau : ils l'analysent, l'expliquent ou le comparent ;\n"
        "- false si le titre annonce autre chose que la ligne déjà publiée : une suite (les corps rapatriés après une attaque, un procès après une arrestation), "
        "un événement qui se répète (un nouveau blocage, une nouvelle frappe), un bilan, un vote, une déclaration, un chiffre ; ou si le sujet est seulement voisin. "
        "En cas de doute, false.\n\n"
        "Réponds par un JSON : {\"items\": [{\"id\": \"...\", \"ancien\": false, \"raison\": \"en dix mots\"}]}, l'id recopié à l'identique.\n\nFICHES :\n" + blocs)


def ecarter_anciens(donnees: dict, appel=None, journal=print, editions=None, confirmer=None) -> int:
    """Une nouvelle du jour raconte un fait du jour (propriétaire, 26 décembre 2026 : deux analyses de l'élection de Saxe-Anhalt, vieille de dix
    jours, étaient devenues « L'AfD remporte une élection »). Seules les fiches dont le sujet est déjà paru chez nous sont soumises au modèle,
    une fois chacune ; une fiche n'est écartée que si un second modèle le confirme. Renvoie le nombre de fiches écartées."""
    editions = editions_du_registre() if editions is None else editions
    lot = []
    for it in donnees["jours"].get(donnees["genere_le"], []):
        if it.get("incoherent") or it.get("doublon_de") or it.get("ancien_relu") == (it.get("titre_fr") or it["titre"])[:60]:
            continue
        if connus := deja_parus(it, donnees, editions):
            lot.append((it, connus))
    if not lot:
        return 0
    if appel is None:
        cle = os.environ.get("OPENROUTER_API_KEY")
        if not cle:
            return 0
        appel, confirmer = _appel_modele(MODELE_VERIF, cle), _appel_modele(MODELE_DOUBLONS, cle)
    ecartees = 0
    for debut in range(0, len(lot), LOT):
        morceau = lot[debut:debut + LOT]
        try:
            par_id = {str(e.get("id")): e for e in elements_reponse(appel(prompt_anciens(morceau)))}
        except Exception as err:        # noqa: BLE001 — jamais bloquant : relues au passage suivant
            journal(f"Faits anciens : lot ignoré ({type(err).__name__})")
            continue
        soupcons = [(it, c) for it, c in morceau if (par_id.get(it["id"]) or {}).get("ancien") is True]
        if soupcons and confirmer:
            try:
                avis = {str(e.get("id")): e for e in elements_reponse(confirmer(prompt_anciens(soupcons)))}
            except Exception as err:        # noqa: BLE001 — sans confirmation, rien n'est écarté : relu au passage suivant
                journal(f"Faits anciens : confirmation impossible ({type(err).__name__})")
                avis = {}
            par_id.update({it["id"]: avis.get(it["id"]) for it, _ in soupcons})
        for it, _ in morceau:
            e = par_id.get(it["id"])
            if not e:
                continue
            it["ancien_relu"] = (it.get("titre_fr") or it["titre"])[:60]
            if e.get("ancien") is True:
                journal(f"Écartée, fait déjà raconté il y a plusieurs jours : {(it.get('titre_fr') or it['titre'])[:90]} ({str(e.get('raison'))[:80]})")
                ecarter_fiche(it, "fait ancien, déjà raconté")
                ecartees += 1
    journal(f"Faits anciens : {len(lot)} fiche(s) comparée(s), {ecartees} écartée(s)")
    return ecartees


MOTS_EN = {"the", "of", "in", "to", "and", "for", "on", "with", "by", "at", "after", "as", "from", "is", "are", "was", "new",
           "its", "that", "this", "over", "into", "about", "what", "how", "why", "who", "has", "have", "will", "says", "say"}
MOTS_FR = {"le", "la", "les", "des", "du", "de", "un", "une", "et", "en", "pour", "dans", "qui", "que", "sur", "au", "aux",
           "est", "sont", "par", "avec", "ce", "cette", "ses", "son", "sa", "pas", "plus", "il", "elle", "ou", "à"}


def est_anglais(titre: str) -> bool:
    """Heuristique simple : plus de mots courants anglais que français (les titres de presse sont courts)."""
    mots = re.findall(r"[a-zà-ÿ']+", (titre or "").lower().replace("’", "'"))
    mots = [m.split("'")[-1] for m in mots]
    en = sum(m in MOTS_EN for m in mots)
    fr = sum(m in MOTS_FR for m in mots)
    return en > fr


def prompt_traduction(lot: list[dict]) -> str:
    blocs = "\n".join(f'- id={it["id"]} | {it["titre"]}' for it in lot)
    return ("Traduis en français ces titres de presse. Règles : traduction fidèle et naturelle, sans rien ajouter ni retirer, "
            "sans commentaire ; garde les noms propres ; mets les unités et les chiffres tels quels ; une seule phrase, "
            "sans point final inutile. Seule exception : un titre de sport qui ne nomme pas son sport commence par ce sport "
            "(« Cricket : … »), déduit du titre (runs, test-match, essai, set…).\n\nTitres :\n" + blocs +
            '\n\nRéponds uniquement en JSON : {"items":[{"id":"…","titre":"…"}]}')


def traduire_titres(donnees: dict, appel=None, journal=print) -> int:
    """Donne un titre français à chaque sujet dont le titre de presse est anglais. Titre seul, sans explication."""
    a_faire = [it for it in sujets_du_jour(donnees) if not it.get("titre_fr") and est_anglais(it["titre"])]
    if not a_faire:
        return 0
    if appel is None:
        cle = os.environ.get("OPENROUTER_API_KEY")
        if not cle:
            journal("Pas de clé OPENROUTER_API_KEY : titres anglais non traduits.")
            return 0
        try:
            appel = _appel_modele(MODELE, cle)
        except Exception as err:        # noqa: BLE001
            journal(f"Modèle indisponible ({type(err).__name__}) : titres anglais non traduits.")
            return 0
    faits = 0
    for debut in range(0, len(a_faire), 20):
        lot = a_faire[debut:debut + 20]
        try:
            res = appel(prompt_traduction(lot))
        except Exception as err:        # noqa: BLE001 — jamais bloquant
            journal(f"Traduction : lot ignoré ({type(err).__name__}: {str(err)[:120]})")
            continue
        par_id = {str(x.get("id")): x for x in elements_reponse(res)}
        for it in lot:
            t = par_id.get(it["id"], {}).get("titre")
            if isinstance(t, str):
                t = re.sub(r"\s+", " ", t).strip()
                if 10 <= len(t) <= 200 and not est_anglais(t):
                    it["titre_fr"] = t
                    faits += 1
    journal(f"Titres traduits : {faits} sur {len(a_faire)}")
    return faits


def sujets_du_jour(donnees: dict) -> list[dict]:
    """Seuls les sujets du jour passent par le modèle : ceux des jours précédents sont figés (pas de nouvel appel payant)."""
    return list(donnees["jours"].get(donnees["genere_le"], []))


RUBRIQUES_LEGERES = ("culture-divertissement", "sport")
ZONES = {"france": "France", "international": "Monde"}
CLASSEMENT = 1                                   # version : l'augmenter fait relire toute la semaine (environ un centime)


CONSIGNE_ZONE = (
    "\"zone\" :\n"
    "- \"france\" : le fait se passe en France (outre-mer compris), ou il touche directement des Français, une entreprise française, "
    "l'État français ou la politique française. Un groupe étranger reste \"monde\", même s'il possède une marque connue en France ;\n"
    "- \"monde\" : tout le reste, y compris une étude ou une technologie sans lien avec la France, et un fait survenu à l'étranger qu'un dirigeant "
    "français ne fait que commenter. Si la réaction française est elle-même la nouvelle, c'est \"france\".\n\n")


def marque_etiquette(it: dict) -> str:
    """Le titre pour lequel l'étiquette (zone et domaine) a été choisie : s'il change, elle ne vaut plus rien."""
    return hashlib.sha1(norm(it.get("titre_fr") or it.get("titre") or "").encode()).hexdigest()[:10]


def prompt_classement(lot: list[dict]) -> str:
    blocs = "\n".join(f'[{it["id"]}] {it.get("titre_fr") or it["titre"]}' + (f' — {it["en_clair"]}' if it.get("en_clair") else "") for it in lot)
    return (
        "Range chaque nouvelle dans UNE zone et UN domaine, toujours les deux. Juge le fait lui-même, pas le décor ni le média qui en parle.\n\n"
        + CONSIGNE_ZONE +
        "\"domaine\", le premier qui convient :\n"
        "- \"politique-institutions\" : guerre, armée, attentat, diplomatie, gouvernement, élection, loi, dirigeants, manifestation politique ;\n"
        "- \"economie-entreprises\" : entreprises, emploi, prix, commerce, douanes, énergie, finance, budget ;\n"
        "- \"societe\" : crime, fait divers, procès sans enjeu politique, accident, catastrophe naturelle et ses victimes, école, religion, vie quotidienne ;\n"
        "- \"sciences-environnement\" : recherche, santé, médecine, espace, climat, météo sans victime, nature ;\n"
        "- \"tech-numerique\" : intelligence artificielle, logiciels, internet, réseaux sociaux, cybersécurité ;\n"
        "- \"culture-divertissement\" : œuvre, artiste, cinéma, livre, musique, spectacle, célébrité ;\n"
        "- \"sport\" : match, résultat, compétition, sportif. Une affaire de violence, de racisme ou de justice dans le sport ou la culture va en \"societe\".\n\n"
        "Réponds par un JSON : {\"items\": [{\"id\": \"...\", \"zone\": \"...\", \"domaine\": \"...\"}]}, l'id recopié à l'identique.\n\nNOUVELLES :\n" + blocs)


def classer_nouvelles(donnees: dict, appel=None, journal=print) -> int:
    """Une zone (France ou Monde) et un domaine pour chaque nouvelle de la semaine (demande du propriétaire, 25 décembre 2026 : « Monde »
    était un domaine comme les autres, et 29 nouvelles sur 79 ne comptaient ni pour la France ni pour le Monde). Une seule fois par fiche (`classe`).
    Sans réponse, la fiche garde le classement de la veille et sera relue au passage suivant. Ne lève jamais ; renvoie le nombre de fiches classées."""
    a_faire = [it for j in sorted(donnees["jours"], reverse=True) for it in donnees["jours"][j]
               if not it.get("incoherent") and (it.get("classe") != CLASSEMENT or it.get("classe_titre", marque_etiquette(it)) != marque_etiquette(it))]
    if not a_faire:
        return 0
    if appel is None:
        cle = os.environ.get("OPENROUTER_API_KEY")
        if not cle:
            return 0
        appel = _appel_modele(MODELE, cle)
    faits = 0
    for debut in range(0, len(a_faire), 25):
        lot = a_faire[debut:debut + 25]
        try:
            par_id = {str(x.get("id")): x for x in elements_reponse(appel(prompt_classement(lot)))}
        except Exception as err:        # noqa: BLE001 — jamais bloquant
            journal(f"Classement : lot ignoré ({type(err).__name__}: {str(err)[:120]})")
            continue
        for it in lot:
            x = par_id.get(it["id"]) or {}
            zone = {"france": "france", "monde": "international"}.get(x.get("zone"))
            if zone and x.get("domaine") in DOMAINES and x["domaine"] not in ("autre", "international"):
                it["zone"], it["domaine"], it["classe"], it["classe_titre"] = zone, x["domaine"], CLASSEMENT, marque_etiquette(it)
                faits += 1
    journal(f"Zone et domaine : {faits} nouvelles classées sur {len(a_faire)}")
    return faits


def etiquettes_douteuses(donnees: dict) -> list[dict]:
    """Les fiches de la semaine dont l'étiquette contredit les mots du texte : « France » sans rien de français, ou « Monde » qui parle de la France.
    Une fois relue, une fiche n'y revient que si son titre ou son étiquette change."""
    from climat_page import parle_de_france
    return [it for it in la_semaine(donnees) if it.get("classe") and (it.get("zone") == "france") != parle_de_france(it)
            and it.get("etiquette_relue") != f'{marque_etiquette(it)}-{it["zone"]}']


def relire_etiquettes(donnees: dict, appel=None, journal=print) -> int:
    """Double contrôle (demande du propriétaire, 28 décembre 2026 : « France » sur Trump et Cuba). Une règle gratuite repère les étiquettes douteuses,
    une seconde lecture les juge sans connaître la première réponse. Ne lève jamais ; renvoie le nombre d'étiquettes corrigées."""
    lot = etiquettes_douteuses(donnees)[:60]
    if not lot:
        return 0
    if appel is None:
        cle = os.environ.get("OPENROUTER_API_KEY")
        if not cle:
            return 0
        appel = _appel_modele(MODELE_VERIF, cle)
    blocs = "\n".join(f'[{n}] {it.get("titre_fr") or it["titre"]}' + (f' — {it["en_clair"]}' if it.get("en_clair") else "") for n, it in enumerate(lot))
    try:
        par_n = {str(x.get("id")): x for x in elements_reponse(appel(
            "Range chaque nouvelle dans UNE zone. Juge le fait lui-même, pas le décor ni le média qui en parle.\n\n" + CONSIGNE_ZONE
            + "Réponds par un JSON : {\"items\": [{\"id\": \"0\", \"zone\": \"...\"}]}, une réponse par nouvelle.\n\nNOUVELLES :\n" + blocs))}
    except Exception as err:        # noqa: BLE001 — jamais bloquant
        journal(f"Étiquettes : relecture ignorée ({type(err).__name__}: {str(err)[:120]})")
        return 0
    corrigees = 0
    for n, it in enumerate(lot):
        zone = {"france": "france", "monde": "international"}.get((par_n.get(str(n)) or {}).get("zone"))
        if not zone:
            continue
        if zone != it["zone"]:
            journal(f"Étiquette corrigée, {ZONES[it['zone']]} -> {ZONES[zone]} : {(it.get('titre_fr') or it['titre'])[:90]}")
            it["zone"] = zone
            corrigees += 1
        it["etiquette_relue"] = f"{marque_etiquette(it)}-{zone}"
    journal(f"Étiquettes : {len(lot)} douteuses relues, {corrigees} corrigées")
    return corrigees


def elements_reponse(rep) -> list:
    """Éléments d'une réponse de modèle, que celui-ci renvoie {"items": [...]} ou directement une liste.
    Tout le reste (texte, None, objet sans « items ») donne une liste vide."""
    if isinstance(rep, list):
        return [e for e in rep if isinstance(e, dict)]
    if isinstance(rep, dict) and isinstance(rep.get("items"), list):
        return [e for e in rep["items"] if isinstance(e, dict)]
    return []


def _appel_modele(modele: str, cle: str):
    from generate_daily_edition import call_openrouter
    # Vérifications Gemini : raisonnement réduit (accord du propriétaire, 22 décembre 2026) ; c'était le premier poste de dépense.
    reduit = {"effort": "low"} if modele.startswith("google/") else {}

    def appel(prompt):
        res, _usage = call_openrouter(prompt, modele, cle, temperature=0.2, max_tokens=6000, timeout=180, **reduit)
        return res
    return appel


def expliquer(donnees: dict, appel=None, appel_verif=None, journal=print) -> int:
    """Remplit titre_fr / en_clair des sujets qui n'en ont pas, après relecture par un second modèle.
    Renvoie le nombre de sujets expliqués. Ne lève jamais : un échec, ou une explication non confirmée,
    laisse simplement le titre de presse. Rien n'est publié sans la confirmation du second modèle."""
    retirer_resumes_anglais(donnees)
    a_faire = [it for it in sujets_a_expliquer(donnees) if not it.get("en_clair") and (it.get("liens") or it.get("couverture", {}).get("etat") in ("traite", "deja"))]
    if not a_faire:
        return 0
    if appel is None or appel_verif is None:
        cle = os.environ.get("OPENROUTER_API_KEY")
        if not cle:
            journal("Pas de clé OPENROUTER_API_KEY : pas d'explication pour les nouveaux sujets.")
            return 0
        try:
            appel = appel or _appel_modele(MODELE, cle)
            appel_verif = appel_verif or _appel_modele(MODELE_VERIF, cle)
        except Exception as err:        # noqa: BLE001
            journal(f"Modèle indisponible ({type(err).__name__}) : pas d'explication.")
            return 0
    faits = 0
    retours: dict[str, str] = {}
    restants = a_faire
    for tour in (1, 2, 3):                # nouvel essai avec le motif du refus ; le dernier, en une phrase prudente
        if not restants:
            break
        suivants = []
        for debut in range(0, len(restants), LOT):
            lot = restants[debut:debut + LOT]
            try:
                res = appel(prompt_explications(lot, retours, prudent=(tour == 3)))
            except Exception as err:        # noqa: BLE001 — jamais bloquant pour la veille
                journal(f"Explications : lot ignoré ({type(err).__name__}: {str(err)[:120]})")
                continue
            par_id = {str(e.get("id")): e for e in elements_reponse(res)}
            propositions = []
            for it in lot:
                e = par_id.get(it["id"])
                fausses = dates_texte.defauts(f'{e.get("titre") or ""}. {e.get("en_clair") or ""}') if e else []
                if fausses:                       # le calendrier tranche avant le relecteur
                    retours[it["id"]] = " ".join(fausses)[:240]
                    suivants.append(it)
                elif e and explication_valide(e) and not sans_sujet({"titre_fr": e["titre"], "en_clair": e["en_clair"]}):
                    propositions.append((it, re.sub(r"\s+", " ", e["titre"]).strip(), re.sub(r"\s+", " ", e["en_clair"]).strip()))
            if not propositions:
                continue
            essai = [{**it, "titre_fr": t, "en_clair": c} for it, t, c in propositions]   # relue avant d'être écrite
            try:
                ver = appel_verif(prompt_verification(essai))
            except Exception as err:        # noqa: BLE001
                journal(f"Relecture : lot non publié ({type(err).__name__}: {str(err)[:120]})")
                continue
            ok = {str(v.get("id")): v for v in elements_reponse(ver)}
            for it, t, c in propositions:
                v = ok.get(it["id"])
                if v and v.get("ok") is True:
                    it["titre_fr"], it["en_clair"] = t, c
                    faits += 1
                else:
                    probleme = str((v or {}).get("probleme") or "fait non présent dans les titres.").strip()[:240]
                    retours[it["id"]] = probleme
                    suivants.append(it)
        restants = suivants
    refuses = len(restants)
    journal(f"Explications confirmées : {faits} · refusées à la relecture : {refuses}")
    return faits


# ---------------------------------------------------------------- relecture de cohérence

JOURS_RELUS = 3          # fenêtre du haut de page : ce qui peut y figurer est relu
LOT_COHERENCE = 12


def empreinte_coherence(it: dict) -> str:
    """Résumé de ce que la relecture a vu : une fiche inchangée n'est pas relue (pas d'appel payant en double)."""
    brut = json.dumps([it.get("titre"), it.get("titre_fr"), it.get("en_clair"), [l.get("url") for l in it.get("liens") or []]], ensure_ascii=False)
    return hashlib.sha1(brut.encode("utf-8")).hexdigest()[:12]


def prompt_coherence(lot: list[dict]) -> str:
    blocs = []
    for it in lot:
        arts = "\n".join(f"  {n}. {l.get('titre') or ''}" for n, l in enumerate((it.get("liens") or [])[:5], 1)) or "  (aucun)"
        extr = "\n".join(f"  - {x}" for x in (it.get("extraits") or [])[:2]) or "  (aucun)"
        blocs.append(f"[{it['id']}]\nTitre : {it.get('titre_fr') or it['titre']}\nRésumé affiché : {it.get('en_clair') or '(aucun)'}\n"
                     f"Titres des articles proposés en lecture :\n{arts}\nExtraits :\n{extr}")
    return (
        "Tu relis la page d'actualité d'un site avant sa publication. Pour chaque fiche, vérifie qu'elle est cohérente : "
        "le titre, le résumé affiché et les articles proposés en lecture doivent parler du MÊME événement.\n"
        "Réponds ok=true si tout parle du même événement. Réponds ok=false si le résumé ou les articles traitent d'un autre événement "
        "que le titre (exemple : titre sur une élection en Allemagne, résumé sur un vote du budget en France). "
        "Indique alors dans \"faute\" ce qui ne va pas : \"resume\" (le résumé parle d'autre chose, les articles correspondent au titre), "
        "ou \"liens\" (certains articles proposés parlent d'autre chose que le titre : donne alors dans \"liens_hors_sujet\" la liste des numéros de ces articles), ou \"titre\" (le titre ne correspond ni au résumé ni aux articles). "
        "Des formulations différentes, une traduction ou un détail en plus ne sont pas une faute. Au moindre doute sur l'événement : ok=false.\n\n"
        'Réponds par un JSON : {"items": [{"id": "...", "ok": true, "faute": "", "liens_hors_sujet": [], "probleme": ""}]} '
        "avec un élément par fiche, l'id recopié à l'identique.\n\nFICHES :\n" + "\n\n".join(blocs)
    )


def retirer_liens_hors_sujet(it: dict, numeros) -> bool:
    """Retire seulement les articles signalés hors sujet (numéros à partir de 1) ; la fiche reste. Faux si rien ne peut être corrigé
    ainsi (aucun numéro valide, ou tous les articles sont en cause : la fiche est alors écartée)."""
    liens = it.get("liens") or []
    mauvais = {n - 1 for n in (numeros or []) if isinstance(n, int) and 1 <= n <= min(len(liens), 5)}
    if not mauvais or len(mauvais) >= len(liens):
        return False
    gardes = [l for n, l in enumerate(liens) if n not in mauvais]
    sources_gardees = {l.get("source") for l in gardes}
    if it.get("image_source") and it["image_source"] not in sources_gardees and any(liens[n].get("source") == it["image_source"] for n in mauvais):
        it.pop("image", None)
        it.pop("image_source", None)
    it["liens"] = gardes
    it["liens_ecartes"] = (it.get("liens_ecartes") or []) + [liens[n]["url"] for n in sorted(mauvais) if liens[n].get("url")]      # ne reviennent pas au passage suivant
    # l'extrait d'un article retiré part avec lui (27 décembre 2026 : un extrait sur l'eau sous un titre sur les urgences)
    extraits = it.get("extraits") or []
    if all("extrait" in l for l in liens):
        perdus = {liens[n]["extrait"] for n in mauvais} - {l["extrait"] for l in gardes}
        it["extraits"] = [x for x in extraits if x[:60] not in perdus]
    else:                                   # fiche d'avant cette règle : on ne sait pas d'où vient chaque extrait, sauf le premier
        it["extraits"] = [] if 0 in mauvais else extraits[:1]
    if it.get("resume_source") and resume_de_secours(it) != it.get("en_clair"):
        it.pop("en_clair", None)
        it.pop("resume_source", None)
    return True


def ecarter_fiche(it: dict, motif: str) -> None:
    """Une fiche incohérente n'est pas montrée : ni résumé, ni liens, ni photo qui ne correspondent pas à son titre."""
    it["incoherent"] = motif[:200]
    it["liens"], it["extraits"], it["en_clair"], it["contexte"] = [], [], None, ""
    it.pop("image", None)
    it.pop("image_source", None)
    it["une"], it["importance"] = False, "normale"


def _verdicts(appel, lot: list[dict], journal) -> dict[str, dict]:
    res: dict[str, dict] = {}
    for debut in range(0, len(lot), LOT_COHERENCE):
        morceau = lot[debut:debut + LOT_COHERENCE]
        rep = None
        for essai in (1, 2):                # une réponse illisible du modèle arrive : un second essai suffit presque toujours
            try:
                rep = appel(prompt_coherence(morceau))
                break
            except Exception as err:        # noqa: BLE001 — jamais bloquant
                if essai == 2:
                    journal(f"Relecture de cohérence : lot ignoré, relu au prochain passage ({type(err).__name__}: {str(err)[:80]})")
        if rep is None:
            continue
        res.update({str(x.get("id")): x for x in elements_reponse(rep)})
    return res


def relire_coherence(donnees: dict, appel=None, appel_explication=None, appel_verif=None, journal=print) -> dict:
    """Relit les fiches du haut de page (3 derniers jours) : titre, résumé et articles doivent parler du même événement.
    - résumé qui ne correspond pas (fiche du jour) : il est refait une fois, puis relu ; sinon la fiche est écartée ;
    - articles ou titre qui ne correspondent pas : la fiche est écartée (jamais montrée avec un faux contenu).
    Un modèle autre que celui qui rédige relit (MODELE_VERIF). Chaque fiche n'est relue que si elle a changé.
    Renvoie un bilan ; ne lève jamais (sans clé ou en cas de panne : rien n'est modifié)."""
    bilan = {"relues": 0, "corrigees": 0, "ecartees": []}
    jours = sorted(donnees["jours"], reverse=True)[:JOURS_RELUS]
    cible = [it for j in jours for it in donnees["jours"][j]
             if (it.get("liens") or it.get("en_clair")) and not it.get("incoherent") and it.get("coherence") != empreinte_coherence(it)]
    if not cible:
        return bilan
    if appel is None:
        cle = os.environ.get("OPENROUTER_API_KEY")
        if not cle:
            journal("Pas de clé OPENROUTER_API_KEY : relecture de cohérence ignorée.")
            return bilan
        try:
            appel = _appel_modele(MODELE_VERIF, cle)
            appel_explication = appel_explication or _appel_modele(MODELE, cle)
            appel_verif = appel_verif or appel
        except Exception as err:        # noqa: BLE001
            journal(f"Relecture de cohérence ignorée ({type(err).__name__})")
            return bilan
    du_jour = {id(it) for it in sujets_du_jour(donnees)}
    verdicts = _verdicts(appel, cible, journal)
    a_refaire = []
    for it in cible:
        v = verdicts.get(it["id"])
        if v is None:
            continue                         # pas de réponse : la fiche sera relue au prochain passage
        bilan["relues"] += 1
        if v.get("ok") is True:
            it["coherence"] = empreinte_coherence(it)
            continue
        motif = str(v.get("probleme") or "titre, résumé et articles ne parlent pas du même événement")
        if v.get("faute") == "liens" and retirer_liens_hors_sujet(it, v.get("liens_hors_sujet")):
            it["coherence"] = empreinte_coherence(it)
            bilan["corrigees"] += 1
            journal(f"Article hors sujet retiré : {(it.get('titre_fr') or it['titre'])[:70]}")
            continue
        if v.get("faute") == "resume" and it.get("liens") and id(it) in du_jour and appel_explication:
            it["en_clair"] = None            # refait par le modèle avec le motif, puis relu
            it.pop("points", None)
            a_refaire.append((it, motif))
        else:
            journal(f"Fiche écartée : {(it.get('titre_fr') or it['titre'])[:70]} — {motif[:100]}")
            ecarter_fiche(it, motif)
            bilan["ecartees"].append(it.get("titre_fr") or it["titre"])
    if a_refaire:
        expliquer(donnees, appel_explication, appel_verif, journal=journal)
        relus = _verdicts(appel, [it for it, _ in a_refaire if it.get("en_clair")], journal)
        for it, motif in a_refaire:
            if it.get("en_clair") and (relus.get(it["id"]) or {}).get("ok") is True:
                it["coherence"] = empreinte_coherence(it)
                bilan["corrigees"] += 1
                journal(f"Résumé refait et confirmé : {(it.get('titre_fr') or it['titre'])[:70]}")
            else:
                journal(f"Fiche écartée : {(it.get('titre_fr') or it['titre'])[:70]} — {motif[:100]}")
                ecarter_fiche(it, motif)
                bilan["ecartees"].append(it.get("titre_fr") or it["titre"])
    journal(f"Relecture de cohérence : {bilan['relues']} fiche(s) relue(s), {bilan['corrigees']} corrigée(s), {len(bilan['ecartees'])} écartée(s)")
    return bilan


# ---------------------------------------------------------------- doublons

def prompt_doublons(lot: list[dict]) -> str:
    # Le début du résumé aussi : deux titres peuvent cacher la même affaire (« Cyberattaque : le système Hesperis suspendu » et « Le ministère
    # visé par deux piratages », montrés tous les deux le 25 décembre 2026).
    resume = lambda it: re.sub(r"\s+", " ", it.get("en_clair") or "")[:180]
    lignes = "\n".join(" | ".join(filter(None, (f"- {it['id']}", it.get("titre_fr") or it["titre"], resume(it)))) for it in lot)
    return (
        "Voici des titres d'actualité des derniers jours, avec le début de leur résumé. Regroupe ceux qui parlent du MÊME ÉVÉNEMENT, même si les mots des titres diffèrent "
        "et même si l'un le raconte sous un autre angle (le fait, son analyse, le portrait de ses acteurs, ses premières réactions). "
        "Exemples de doublons : « La Fed relève ses taux » et « La Réserve fédérale américaine relève ses taux d'intérêt » ; "
        "« Un candidat d'extrême droite élu en Saxe-Anhalt » et « L'AfD au pouvoir : les nouveaux visages de l'extrême droite en Saxe-Anhalt ». "
        "Deux étapes d'une MÊME histoire autour des mêmes personnes sont aussi des doublons : « Eisenkot s'apprête à former un gouvernement » "
        "et « Eisenkot devient Premier ministre » ; « Un accord est sur le point d'être signé » et « L'accord est signé ». "
        "Le lecteur ne veut voir qu'une seule fois cette histoire, avec son état le plus récent. "
        "Ne regroupe PAS une suite qui ouvre un chapitre nouveau et distinct avec d'autres acteurs ou un autre enjeu (exemple : le vote d'un budget, "
        "puis la motion de censure déposée ensuite ; une annonce, puis la réponse chiffrée d'un autre acteur). "
        "Au moindre doute entre deux événements différents, ne regroupe pas.\n\n"
        'Réponds par un JSON : {"groupes": [["id1", "id2"], ["id3", "id4", "id5"]]} avec seulement les groupes d\'au moins deux fiches, '
        "les id recopiés à l'identique ; {\"groupes\": []} s'il n'y a aucun doublon.\n\nTITRES :\n" + lignes)


def _se_recoupent(x: dict, y: dict) -> bool:
    """Garde sur les groupes du modèle : deux mots en commun dans les titres, ou un seul et quatre avec les résumés. Les mots sont comparés
    par leurs six premières lettres : « défenestrés » et « défenestrée » sont le même mot (deux fiches sur Pantin, 25 décembre 2026) ;
    « vœux » reste un mot entier (sans cela, deux nouvelles sur les vœux de Macron semblaient sans rapport, 1er janvier 2027)."""
    mots = lambda texte: {m[:6] for m in norm(texte.lower().replace("œ", "oe")).split() if len(m) >= 4 and m not in MOTS_VIDES}
    titre = lambda it: it.get("titre_fr") or it["titre"]
    entier = lambda it: f"{titre(it)} {it.get('en_clair') or ''}"
    communs = len(mots(titre(x)) & mots(titre(y)))
    return communs >= 2 or communs == 1 and len(mots(entier(x)) & mots(entier(y))) >= 4


def _cle_comparee(it: dict) -> str:
    return f"{it['id']}:{hashlib.sha1((it.get('titre_fr') or it.get('titre') or '').encode()).hexdigest()[:6]}"


def a_recomparer(cible: list[dict], comparees: set) -> list[dict]:
    """Les seules fiches à montrer au modèle payant : celles qui recoupent une autre fiche (`_se_recoupent`, la garde appliquée ensuite à sa
    réponse : sans elle, aucune fusion n'est possible), dont l'une des deux au moins est nouvelle ou retitrée. Trois quarts du coût en moins
    (27 décembre 2026)."""
    neuve = {it["id"]: _cle_comparee(it) not in comparees for it in cible}
    return [x for x in cible if any(y is not x and (neuve[x["id"]] or neuve[y["id"]]) and _se_recoupent(x, y) for y in cible)]


GROUPE_MAX = 20                  # avant : 5. Le 28 décembre 2026, neuf fiches racontaient la même frappe sur La Havane : les suivantes restaient, et n'étaient plus jamais comparées


def regrouper_doublons(donnees: dict, appel=None, journal=print) -> int:
    """Une même nouvelle titrée de deux façons (« La Fed… » / « La Réserve fédérale… ») ne compte qu'une fois : la fiche la plus reprise
    est gardée et reçoit les médias et les articles des autres ; les autres sont marquées `doublon_de` et ne sont plus montrées ni comptées.
    Garde : deux titres regroupés doivent partager au moins un mot de 4 lettres. Renvoie le nombre de fiches fusionnées ; ne lève jamais."""
    evidents = doublons_evidents(fiches_a_comparer(donnees), journal)      # d'abord le filet gratuit, puis le modèle sur le reste
    cible = fiches_a_comparer(donnees)
    if len(cible) < 2:
        return evidents
    comparees = lambda: [_cle_comparee(it) for it in fiches_a_comparer(donnees)]
    entieres, cible = cible, a_recomparer(cible, set(donnees.get("doublons_compares") or []))
    if len(cible) < 2:
        donnees["doublons_compares"] = comparees()
        return evidents
    if donnees.get("doublons_vus") == empreinte_doublons(entieres):
        return evidents                             # mêmes fiches qu'au passage précédent : rien de nouveau à comparer (appel payant évité)
    if appel is None:
        cle = os.environ.get("OPENROUTER_API_KEY")
        if not cle:
            return evidents
        try:
            import redaction_claude
            appel = redaction_claude.pour_titres(_appel_modele(MODELE_DOUBLONS, cle), journal, "doublons")
        except Exception as err:        # noqa: BLE001
            journal(f"Recherche de doublons ignorée ({type(err).__name__})")
            return evidents
    rep = None
    for essai in (1, 2):
        try:
            rep = appel(prompt_doublons(cible))
            break
        except Exception as err:        # noqa: BLE001 — jamais bloquant
            if essai == 2:
                journal(f"Recherche de doublons ignorée ({type(err).__name__}: {str(err)[:80]})")
    if rep is None:
        return evidents
    par_id = {it["id"]: it for it in cible}
    fusionnees = 0
    # Une réaction française n'est pas la nouvelle étrangère qui la provoque (28 décembre 2026 : Macron, avalé par les frappes à Cuba).
    zones = [[i for i in g if str(i) in par_id and zone_de(par_id[str(i)]) == z] for g in (rep or {}).get("groupes", []) if isinstance(g, list) for z in ZONES]
    for groupe in zones:
        membres = []
        for i in groupe:
            it = par_id.get(str(i))
            if it is not None and it not in membres:
                membres.append(it)
        membres = membres[:GROUPE_MAX]
        if len(membres) < 2:
            continue
        # garde : deux mots en commun. Un seul (« Anthropic », « Niño ») réunissait deux nouvelles différentes (23 décembre 2026).
        membres = [it for it in membres if it is membres[0] or any(_se_recoupent(it, o) for o in membres if o is not it)]
        if len(membres) < 2:
            continue
        gardee = max(membres, key=lambda it: (len(it.get("medias") or []), it.get("recent") or ""))
        for it in membres:
            if it is gardee:
                continue
            absorber(gardee, it)
            fusionnees += 1
            journal(f"Doublon fusionné : {(it.get('titre_fr') or it['titre'])[:60]} → {(gardee.get('titre_fr') or gardee['titre'])[:60]}")
    donnees["doublons_compares"] = comparees()
    donnees["doublons_vus"] = empreinte_doublons(fiches_a_comparer(donnees))      # après fusion : le passage suivant n'a rien à refaire
    journal(f"Doublons : {fusionnees + evidents} fiche(s) fusionnée(s)")
    return fusionnees + evidents


def prompt_depassees(lot: list[dict], maintenant: str = "") -> str:
    lignes = "\n".join(f"- {it['id']} | {(it.get('texte_du') or it.get('recent') or it.get('date') or '')[:16]} | {it.get('titre_fr') or it['titre']} | "
                       + re.sub(r"\s+", " ", it.get("en_clair") or "")[:220] for it in lot)
    return (
        f"Nous sommes le {maintenant}. Voici les nouvelles affichées en ce moment sur un site d'actualité, de la plus ancienne à la plus récente, avec l'heure où leur texte a été écrit. "
        "Trouve celles qui ne sont PLUS VRAIES : leur titre décrit une situation qu'une nouvelle plus récente de la liste dit terminée, démentie ou "
        "remplacée. Le lecteur qui verrait les deux titres côte à côte les trouverait contradictoires. "
        "Exemples : « La trêve commence » ou « La trêve tient malgré des violations », puis « Des frappes juste après la fin de la trêve » ; « La grève se poursuit », puis « La grève "
        "est levée » ; « Untel favori pour le poste », puis « Un autre est nommé » ; « Un bilan de 12 morts », puis « Le bilan passe à 30 morts ». "
        "Une même nouvelle récente peut en dépasser plusieurs : signale-les toutes, y compris celle qui annonçait le début d'une situation désormais finie. "
        "Signale AUSSI une nouvelle écrite avant un événement qu'elle annonce ou commente d'avance (discours, vote, match, réunion, échéance), si cet événement a eu lieu depuis : "
        "« Le président adresse ses vœux ce soir et doit défendre son bilan », lu le lendemain. « recente » est alors la nouvelle qui raconte ce qui s'est passé, ou \"\" si aucune de la liste ne le raconte. "
        "Un événement encore à venir, ou une mesure annoncée qui s'applique maintenant comme prévu, n'est pas dépassé.\n"
        "Ne signale PAS : un fait passé qui reste vrai (une loi votée, une déclaration, un accident), une réaction, un appel ou une demande, une "
        "conséquence, un simple rapprochement de sujet. Au moindre doute, ne signale rien.\n\n"
        'Réponds par un JSON : {"depassees": [{"ancienne": "id", "recente": "id", "pourquoi": "ce qui n\'est plus vrai, en quelques mots"}]}, '
        'les id recopiés à l\'identique ; {"depassees": []} s\'il n\'y en a pas.\n\nNOUVELLES :\n' + lignes)


def retirer_depassees(donnees: dict, appel=None, journal=print, maintenant: dt.datetime | None = None) -> int:
    """Une nouvelle qu'une plus récente rend fausse quitte tous les écrans (26 décembre 2026 : « La trêve de Noël tient » était affichée sous
    « Des frappes de missiles à Kiev juste après la trêve »). Ce n'est pas un doublon, la recherche de doublons ne la voit donc pas. Elle est
    marquée `doublon_de` la nouvelle récente, sans lui donner ses articles. Un appel par passage au plus, aucun si rien n'a changé."""
    suivies = lambda: [it for it in climat.dernieres_24h(donnees, 48) if (it.get("note") or 0) >= 3]      # celles qui montent sur l'accueil et les réseaux
    cible = sorted(suivies(), key=lambda it: _instant(it.get("recent")) or dt.datetime.min.replace(tzinfo=dt.timezone.utc))
    maintenant = maintenant or dt.datetime.now(decryptage_publication.PARIS)
    empreinte = lambda lot: f"{empreinte_doublons(lot)} {maintenant.date()}"          # chaque jour, la question se repose : un événement annoncé a pu avoir lieu
    if len(cible) < 2 or donnees.get("depassees_vues") == empreinte(cible):
        return 0
    if appel is None:
        cle = os.environ.get("OPENROUTER_API_KEY")
        if not cle:
            return 0
        import redaction_claude
        appel = redaction_claude.pour_titres(_appel_modele(MODELE_DEPASSEES, cle), journal, "nouvelles dépassées")
    try:
        rep = appel(prompt_depassees(cible, f"{dates_texte.en_clair(maintenant.date())}, {maintenant:%H h %M}")) or {}
    except Exception as err:        # noqa: BLE001 — jamais bloquant, repris au passage suivant
        journal(f"Nouvelles dépassées : contrôle ignoré ({type(err).__name__}: {str(err)[:80]})")
        return 0
    par_id, n = {it["id"]: it for it in cible}, 0
    for paire in rep.get("depassees") or []:
        if not isinstance(paire, dict):
            continue
        vieille, neuve = par_id.get(str(paire.get("ancienne"))), par_id.get(str(paire.get("recente")))
        if vieille and not paire.get("recente") and not vieille.get("doublon_de") and (ecrit := _instant(vieille.get("texte_du") or vieille.get("recent"))) \
                and ecrit.astimezone(decryptage_publication.PARIS).date() < maintenant.date():
            vieille["annonce_passee"] = marque_titre(vieille)          # personne ne raconte la suite : ni une ni réseaux, tant que le texte n'est pas réécrit
            journal(f"Annonce passée, hors de la une et des réseaux : {(vieille.get('titre_fr') or vieille['titre'])[:70]} ({str(paire.get('pourquoi') or '')[:80]})")
            continue
        # Gardes : deux fiches connues, la bonne chronologie, le même sujet, et jamais au profit d'une fiche elle-même retirée.
        if not vieille or not neuve or vieille.get("doublon_de") or neuve.get("doublon_de") or not _texte_plus_recent(neuve, vieille) or not _se_recoupent(vieille, neuve):
            continue
        vieille["doublon_de"], vieille["depassee"] = neuve["id"], True
        n += 1
        journal(f"Dépassée, retirée : {(vieille.get('titre_fr') or vieille['titre'])[:70]} → {(neuve.get('titre_fr') or neuve['titre'])[:70]} ({str(paire.get('pourquoi') or '')[:80]})")
    donnees["depassees_vues"] = empreinte(suivies())
    journal(f"Nouvelles dépassées : {n} retirée(s) sur {len(cible)}")
    return n


MOTS_VIDES = {"dans", "pour", "avec", "sans", "selon", "apres", "avant", "contre", "entre", "leur", "leurs", "elle", "elles", "sont", "etre",
              "cette", "plus", "moins", "tres", "nouvelle", "nouveau", "nouvelles", "nouveaux"}


def _mots_titre(it: dict) -> set[str]:
    return {m for m in norm(it.get("titre_fr") or it.get("titre") or "").split() if len(m) >= 4 and m not in MOTS_VIDES}


def _url_propre(u) -> str:
    return re.sub(r"[?#].*$", "", str(u or "")).rstrip("/")


def _urls(it: dict) -> set[str]:
    return {_url_propre(l.get("url")) for l in (it.get("liens") or []) if isinstance(l, dict) and l.get("url")}


def _url_principale(it: dict) -> str | None:
    l = (it.get("liens") or [None])[0]
    return _url_propre(l.get("url")) if isinstance(l, dict) and l.get("url") else None


_DETERMINANTS = {"le", "la", "les", "l", "un", "une", "des", "du", "de", "d", "au", "aux", "en", "et", "the", "a"}


def _noms_propres(it: dict) -> set[str]:
    """Paires de mots à majuscule qui se suivent dans le titre (« Catherine Pollard », « Saddam Haftar »)."""
    mots = re.findall(r"[A-ZÀ-Ý][\w’'-]+", it.get("titre_fr") or it.get("titre") or "")
    t = it.get("titre_fr") or it.get("titre") or ""
    paires = set()
    for a, b in zip(mots, mots[1:]):
        if a.lower() in _DETERMINANTS or b.lower() in _DETERMINANTS or not re.search(re.escape(a) + r"\s+" + re.escape(b), t):
            continue
        paires.add(norm(a + " " + b))
    return paires


# Insensible à la casse pour la première forme seulement : « Mort d'un adolescent » n'annonce pas la mort d'une personne nommée.
_ANNONCE_DECES = re.compile(r"(?i:\b(?:morte?|meurt|d[ée]c[èé]d[ée]e?s?|s[’']est [ée]teinte?|s[’']éteint)\s+(?:à\s+(?:l[’']âge de\s+)?(?:[4-9]\d|1[01]\d)\s+ans)\b)"
                           r"|^(?:[Ll]a\s+)?[Mm]ort d(?:e\s+|[’'])[A-ZÀ-Ý]")
_DEUIL = re.compile(r"\b(?:morte?|meurt|mort de|décès|décédée?|s[’']éteint|éteinte?|hommages?|disparition)\b", re.I)


def doublons_deces(cible: list[dict], journal=print) -> int:
    """Une mort n'est racontée qu'une fois : les fiches de deuil qui nomment la personne dont la mort est annoncée sont réunies
    (23 décembre 2026 : Clint Eastwood montré deux fois, le modèle ayant fait deux groupes). Règle générale, à deux jours près."""
    titres = lambda it: [t for t in (it.get("titre_fr") or it.get("titre"),) if t]
    annonces = [it for it in cible if not it.get("doublon_de") and any(_ANNONCE_DECES.search(t) for t in titres(it))]
    noms: dict[str, int] = {}
    for it in annonces:
        for n in _noms_propres(it):
            noms[n] = noms.get(n, 0) + 1
    defunts = {n for n, k in noms.items() if k > 1} | {n for it in annonces if len(_noms_propres(it)) == 1 for n in _noms_propres(it)}
    fusionnees = 0
    for nom in sorted(defunts):
        groupe = [it for it in cible if not it.get("doublon_de") and nom in _noms_propres(it) and any(_DEUIL.search(t) for t in titres(it))]
        if len(groupe) < 2:
            continue
        gardee = max(groupe, key=lambda it: (len(it.get("medias") or []), it.get("recent") or ""))
        jour = a_la_date(gardee.get("date"))
        for it in groupe:
            autre = a_la_date(it.get("date"))
            if it is gardee or (jour and autre and abs((jour - autre).days) > 2):
                continue
            absorber(gardee, it)
            fusionnees += 1
            journal(f"Même décès, fiches réunies : {(it.get('titre_fr') or it['titre'])[:60]} → {(gardee.get('titre_fr') or gardee['titre'])[:60]}")
    return fusionnees


def a_la_date(texte) -> dt.date | None:
    try:
        return dt.date.fromisoformat(str(texte)[:10])
    except ValueError:
        return None


def doublons_evidents(cible: list[dict], journal=print) -> int:
    """Filet sans modèle (gratuit) : deux fiches qui citent le même article source, ou dont les titres partagent au moins 5 mots porteurs
    et 80 % des mots du plus court, sont la même nouvelle (21 décembre 2026 : « Trump menace de retirer les troupes américaines de Corée du Sud » montré le 19
    puis de nouveau le 21 avec l'étiquette « Nouveau »). La fiche la plus reprise est gardée et absorbe l'autre."""
    fusionnees = doublons_deces(cible, journal)
    # Un nom propre complet que seules deux fiches citent, avec trois mots porteurs en commun : la même nouvelle
    # (22 décembre 2026 : « Catherine Pollard pressentie pour diriger l'ONU » et « le Conseil de sécurité recommande Catherine Pollard »).
    # Le même jour seulement, et un nom très cité (Emmanuel Macron, Donald Trump) ne compte pas : il relie trop de sujets différents.
    frequence: dict[str, int] = {}
    for it in cible:
        for n in _noms_propres(it):
            frequence[n] = frequence.get(n, 0) + 1
    for i, x in enumerate(cible):
        for y in cible[i + 1:]:
            if x.get("doublon_de") or y.get("doublon_de"):
                continue
            mx, my = _mots_titre(x), _mots_titre(y)
            commun = mx & my
            # Le même article principal, ou deux articles en commun : la même nouvelle, quel que soit le titre. Un seul article
            # secondaire partagé ne suffit pas (la veille rattache parfois un même article à deux sujets voisins).
            ux, uy = _urls(x), _urls(y)
            meme_article = len(ux & uy) >= 2 or (_url_principale(x) is not None and _url_principale(x) == _url_principale(y))
            meme_jour = bool(x.get("recent")) and (x.get("recent") or "")[:10] == (y.get("recent") or "")[:10]
            meme_nom = meme_jour and len(commun) >= 3 and any(frequence.get(n) == 2 for n in _noms_propres(x) & _noms_propres(y))
            seuil = 0.6 if meme_jour else 0.8        # le même jour, cinq mots porteurs communs suffisent s'ils font 60 % du titre le plus court
            # Un article en commun et, le même jour, presque les mêmes mots de titre (23 décembre 2026 : « Au moins 31 morts » et
            # « Au moins 23 morts » dans un glissement de terrain au Pérou).
            meme_fait = meme_jour and bool(ux & uy) and len(commun) >= 3 and len(commun) >= 0.75 * min(len(mx), len(my))
            if meme_article or meme_fait or meme_nom or (len(commun) >= 5 and len(commun) >= seuil * min(len(mx), len(my))):
                gardee, autre = sorted((x, y), key=lambda it: (len(it.get("medias") or []), it.get("recent") or ""), reverse=True)
                if meme_fait and not meme_article:
                    # La fiche qui cite déjà l'article principal de l'autre, en plus du sien, est la plus à jour (bilan révisé).
                    if _url_principale(gardee) in _urls(autre) and _url_principale(autre) not in _urls(gardee):
                        gardee, autre = autre, gardee
                revise = meme_fait and _url_principale(autre) in _urls(gardee) and _url_principale(gardee) not in _urls(autre)
                textes = {c: gardee[c] for c in ("titre", "titre_fr", "en_clair") if gardee.get(c)} if revise else {}
                absorber(gardee, autre)
                gardee.update(textes)                  # son titre et son résumé disent le bilan révisé : l'autre fiche ne les remplace pas
                fusionnees += 1
                journal(f"Doublon évident fusionné : {(autre.get('titre_fr') or autre['titre'])[:60]} → {(gardee.get('titre_fr') or gardee['titre'])[:60]}")
    return fusionnees


def fiches_a_comparer(donnees: dict) -> list[dict]:
    jours = sorted(donnees["jours"], reverse=True)[:JOURS_RELUS]
    return [it for j in jours for it in donnees["jours"][j] if not it.get("incoherent") and not it.get("doublon_de") and (it.get("titre_fr") or it.get("titre"))]


def empreinte_doublons(cible: list[dict]) -> str:
    return hashlib.sha1("|".join(sorted(f"{it['id']}:{it.get('titre_fr') or it.get('titre')}" for it in cible)).encode()).hexdigest()[:12]


def absorber(gardee: dict, it: dict) -> None:
    """La fiche gardée reçoit les médias, les articles (3 au plus) et la meilleure note de son doublon ; le doublon est marqué."""
    gardee["medias"] = sorted(set(gardee.get("medias") or []) | set(it.get("medias") or []))
    vus = {l.get("url") for l in gardee.get("liens") or []}
    gardee["liens"] = ((gardee.get("liens") or []) + [l for l in it.get("liens") or [] if l.get("url") not in vus])[:MAX_LIENS]
    if gardee.get("a_lire") or it.get("a_lire"):
        gardee["a_lire"] = list(dict.fromkeys((gardee.get("a_lire") or []) + (it.get("a_lire") or [])))[:20]
    gardee["note"] = max(gardee.get("note") or 0, it.get("note") or 0) or gardee.get("note")
    if it.get("choisie"):
        gardee["choisie"] = True
    _rafraichir_date(gardee, it)
    it["doublon_de"] = gardee["id"]


def _instant(texte: str | None) -> dt.datetime | None:
    """Date et heure d'une fiche comme un instant comparable (les décalages horaires diffèrent d'un média à l'autre)."""
    try:
        d = dt.datetime.fromisoformat(texte or "")
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)


def _plus_recent(it: dict, gardee: dict) -> bool:
    a, b = _instant(it.get("recent")), _instant(gardee.get("recent"))
    if a and b:
        return a > b
    return (it.get("recent") or "") > (gardee.get("recent") or "")


def _texte_plus_recent(it: dict, gardee: dict) -> bool:
    """L'âge d'un texte est celui des articles dont il vient. « recent » date le dernier article du groupe, même s'il n'a pas servi au texte
    (28 décembre 2026 : des articles d'avant le vote, dans un groupe rafraîchi à 6 h 57, ont remplacé « élu président » par « donné favori »)."""
    a, b = _instant(it.get("texte_du")), _instant(gardee.get("texte_du"))
    return a > b if a and b else _plus_recent(it, gardee)


def ids_diffuses() -> set[str]:
    """Identifiants des actualités déjà sorties dans le flux des réseaux : leur titre ne change plus, pour que la page dise ce qu'ont lu les abonnés."""
    try:
        etat = json.loads((ROOT / "data" / "reseaux.json").read_text(encoding="utf-8"))
        return {e["id"] for e in etat.values() if isinstance(e, dict) and e.get("id") and e.get("vu")}
    except (OSError, ValueError, AttributeError):
        return set()


def _rafraichir_date(gardee: dict, it: dict) -> None:
    """Le même événement reste d'actualité tant qu'un article récent en parle : la fiche gardée prend la date (et l'heure) la plus récente
    de ses doublons. Sans cela, l'événement du jour passerait pour celui de la veille et sortirait des « 9 du jour ».
    Elle prend aussi le titre et le résumé du doublon le plus récent : le résumé dit les faits les plus à jour (bilan, décision…),
    pas ceux de la veille."""
    if (it.get("date") or "") > (gardee.get("date") or ""):
        gardee["date"] = it["date"]
    # Un résumé de secours (contexte recopié) cède toujours la place à un vrai texte, même un peu plus ancien (28 décembre 2026 : « CARICOM »).
    texte_neuf = _texte_plus_recent(it, gardee) or bool(gardee.get("resume_source"))
    if _plus_recent(it, gardee):
        gardee["recent"] = it["recent"]
    if texte_neuf:
        if it.get("en_clair") and not it.get("incoherent") and not it.get("resume_source"):
            gardee.pop("resume_source", None)
            if it.get("texte_du"):
                gardee["texte_du"] = it["texte_du"]
            figees = {"titre", "titre_fr"} if gardee.get("id") in ids_diffuses() else set()
            for cle in ("titre", "titre_fr", "en_clair"):
                if it.get(cle) and cle not in figees:
                    gardee[cle] = it[cle]
            for cle in ("titre_relu", "titre_a_revoir"):                 # l'avis du relecteur suit le texte
                gardee.pop(cle, None)
                if it.get(cle):
                    gardee[cle] = it[cle]
            if it.get("image") and "titre_fr" not in figees:             # la photo suit le titre (26 décembre 2026 : le pape illustrait la trêve en Ukraine)
                gardee["image"], gardee["image_source"] = it["image"], it.get("image_source", "")
            if it.get("titre_fr") and "titre_fr" not in figees:
                # L'étiquette suit le titre (28 décembre 2026 : « France » sur Trump et Cuba, restée d'une fiche sur les réactions françaises).
                if it.get("classe"):
                    gardee["zone"], gardee["domaine"], gardee["classe"] = it["zone"], it["domaine"], it["classe"]
                    gardee["classe_titre"] = marque_etiquette(gardee)
                else:
                    gardee.pop("classe", None)                           # titre jamais classé : relu au passage suivant


def controle_fixe(donnees: dict, journal=print) -> dict[str, int]:
    """Contrôle sans modèle (gratuit), à chaque passage : corrige ce qui se vérifie par une règle, signale le reste sans y toucher.
    Corrigé : un article cité deux fois, une photo qui n'est plus recevable ou dont le média n'est plus cité (completer_images en cherche
    une autre). Signalé : deux fiches du jour aux titres proches."""
    bilan = {"liens": 0, "photos": 0, "a_verifier": 0}
    for items in donnees["jours"].values():
        for it in items:
            if not it.get("incoherent") and not it.get("doublon_de") and it.get("sans_fait"):      # demande du propriétaire, 25 décembre 2026
                journal(f"Écartée, ne rapporte aucun fait : {(it.get('titre_fr') or it['titre'])[:90]}")
                ecarter_fiche(it, "ne rapporte aucun fait")
                continue
            if not it.get("incoherent") and not it.get("doublon_de") and sans_sujet(it):
                journal(f"Écartée, sujet absent du titre : {(it.get('titre_fr') or it['titre'])[:90]}")
                ecarter_fiche(it, "le titre ne dit pas de quoi il s'agit")
                continue
            liens = it.get("liens") or []
            # Même article au pistage près (« #xtor=… », « utm_… ») ; les autres paramètres désignent parfois l'article : on les garde.
            uniques = list({re.sub(r"#.*$|[?&](utm_|at_|xtor|maca)[^&#]*", "", str(l.get("url") or "")): l for l in reversed(liens)}.values())[::-1]
            if len(uniques) < len(liens):
                it["liens"] = uniques
                bilan["liens"] += len(liens) - len(uniques)
            cites = {l.get("source") for l in it.get("liens") or []} | set(it.get("medias") or [])
            if (it.get("image") or "").startswith(PHOTOTHEQUE):      # choisie par photos_site : pas la photo d'un média
                continue
            if it.get("image") and (not image_valable(it["image"].strip()) or (cites and it.get("image_source") and it["image_source"] not in cites)):
                it.pop("image", None)
                it.pop("image_source", None)
                bilan["photos"] += 1
    jour = [it for it in donnees["jours"].get(donnees.get("genere_le"), []) if not it.get("doublon_de") and not it.get("incoherent")]
    for i, x in enumerate(jour):
        for y in jour[i + 1:]:
            mx, my = _mots_titre(x), _mots_titre(y)
            if len(mx & my) >= 3 and len(mx & my) >= 0.6 * min(len(mx), len(my)):
                bilan["a_verifier"] += 1
                journal(f"À vérifier, titres proches : {(x.get('titre_fr') or x['titre'])[:70]} | {(y.get('titre_fr') or y['titre'])[:70]}")
    journal("Contrôle fixe : {liens} lien(s) en double retiré(s), {photos} photo(s) retirée(s), {a_verifier} paire(s) à vérifier.".format(**bilan))
    return bilan


def remonter_dates_doublons(donnees: dict) -> int:
    """Repasse sur les doublons déjà fusionnés (tous jours confondus) et rend à chaque fiche gardée la date la plus récente. Renvoie le nombre de fiches mises à jour."""
    par_id = {it["id"]: it for j in donnees.get("jours", {}) for it in donnees["jours"][j] if not it.get("doublon_de")}
    n = 0
    for j in donnees.get("jours", {}):
        for it in donnees["jours"][j]:
            cible = par_id.get(it.get("doublon_de") or "")
            if cible is not None and cible is not it:
                avant = (cible.get("date"), cible.get("recent"))
                _rafraichir_date(cible, it)
                n += (cible.get("date"), cible.get("recent")) != avant
    return n


def passage_avec_relecture(maintenant: dt.datetime | None = None) -> bool:
    """Le contrôle de cohérence et la recherche de doublons (second modèle) ne tournent qu'aux passages de 5 h et 13 h (heure de Paris),
    décision du 20 décembre 2026. Les explications, elles, sont faites à chaque passage (21 décembre : sans elles, les cartes arrivées
    à 7 h s'affichaient avec le titre brut du média et un résumé tronqué).
    ACTUALITE_RELECTURE=1 ou 0 force le choix (lancement à la main)."""
    force = os.environ.get("ACTUALITE_RELECTURE", "").strip()
    if force in ("0", "1"):
        return force == "1"
    from zoneinfo import ZoneInfo
    h = (maintenant or dt.datetime.now(ZoneInfo("Europe/Paris"))).hour
    return not (7 <= h < 12 or h >= 17)


def controler_actualite(donnees: dict, appel=None, appel_explication=None, appel_verif=None, journal=print) -> dict:
    """Contrôle de la page avant publication, en un seul passage :
    1. cohérence : titre, résumé et articles parlent du même événement (corrige ou écarte) ;
    2. doublons : un même fait titré de deux façons ne compte qu'une fois ;
    puis « À la une » est recalculée sans les fiches écartées ni les doublons. Renvoie un bilan ; ne lève jamais."""
    bilan = relire_coherence(donnees, appel=appel, appel_explication=appel_explication, appel_verif=appel_verif, journal=journal)
    bilan["doublons"] = regrouper_doublons(donnees, appel=appel, journal=journal)
    remonter_dates_doublons(donnees)
    marquer_importance(donnees["jours"].get(donnees["genere_le"], []), une_forcee())
    journal(f"Contrôle de l'actualité : {bilan['relues']} fiche(s) relue(s), {bilan['corrigees']} corrigée(s), "
            f"{len(bilan['ecartees'])} écartée(s), {bilan['doublons']} doublon(s) fusionné(s)")
    return bilan


def classer_themes(donnees: dict, avec_modele: bool = True, ecrire: bool = True, appel=None) -> tuple[dict, dict]:
    """Classe chaque actualité dans un thème (modèle, puis mots-clés à défaut), crée les thèmes nouveaux au registre et met à jour le
    décompte quotidien data/themes.json. Un même sujet vu plusieurs jours n'est classé qu'une fois. Ne lève jamais.
    Renvoie (historique des thèmes, registre des thèmes)."""
    par_id: dict[str, dict] = {}
    for j in sorted(donnees["jours"]):
        for it in donnees["jours"][j]:
            par_id.setdefault(it["id"], it)
    if appel is None and avec_modele and os.environ.get("OPENROUTER_API_KEY"):
        try:
            appel = _appel_modele(MODELE, os.environ["OPENROUTER_API_KEY"])
        except Exception as err:        # noqa: BLE001
            print(f"Thèmes : modèle indisponible ({type(err).__name__}) : mots-clés seulement.")
    registre = themes.charger_registre()
    bilan = themes.attribuer(list(par_id.values()), appel, registre=registre, aujourdhui=donnees["genere_le"])
    for j in donnees["jours"].values():
        for it in j:
            src = par_id[it["id"]]
            it["theme"], it["theme_origine"] = src.get("theme", ""), src.get("theme_origine", "mots-cles")
            if src.get("theme_v"):
                it["theme_v"] = src["theme_v"]
    print(f"Thèmes attribués : {bilan['modele']} par le modèle, {bilan['mots_cles']} par mots-clés ; thèmes créés : {bilan['nouveaux']}")
    unique = actualites_uniques(donnees)
    if not ecrire:
        return {"jours": themes.compter(unique, donnees["genere_le"])}, registre
    themes.ecrire_registre(registre)
    return themes.maj_historique(unique, donnees["genere_le"]), registre


def coupe_phrase(t: str, maxi: int) -> str:
    """Raccourcit à la dernière phrase entière qui tient dans `maxi` signes ; à défaut, au dernier mot, avec « … »."""
    if len(t) <= maxi:
        return t
    coupe = max(t.rfind(". ", 0, maxi), t.rfind("? ", 0, maxi), t.rfind("! ", 0, maxi))
    if coupe >= 40:
        return t[:coupe + 1]
    return t[:maxi].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def fin_propre(t: str) -> str:
    """Un texte qui s'arrête en plein mot (extrait déjà coupé par la veille) est ramené à sa dernière phrase entière ;
    à défaut, au dernier mot entier suivi de « … ». Un texte qui finit par une ponctuation est laissé tel quel."""
    t = t.strip()
    if not t or t[-1] in '.!?»")…':
        return t
    coupe = max(t.rfind(". "), t.rfind("? "), t.rfind("! "))
    if coupe >= 40:
        return t[:coupe + 1]
    return t.rsplit(" ", 1)[0].rstrip(",;:") + "…"


SURTITRE = re.compile(r"^[^a-zà-ÿ]{6,80}?\s+[-–—:]\s+")       # « LA BASCULE DU TEXAS (2/4) - » : rubrique du média, sans minuscule
FIN_PHRASE = re.compile(r"(?<![\s.][A-Z])(?<!\bM)[.!?][»”\")]?(?=\s|$)")


def phrases_entieres(t: str, maxi: int = RESUME_MAX) -> str:
    """Résumé de secours : seulement des phrases entières (jamais de texte coupé ni de « … »), sans le surtitre de rubrique du média.
    Vide s'il ne reste aucune phrase complète d'au moins 40 signes : mieux vaut pas de résumé qu'un résumé tronqué (21 décembre 2026)."""
    t = re.sub(r"\s+", " ", t or "").strip()
    t = SURTITRE.sub("", t, count=1)
    t = re.sub(r"\s*(\.\.\.|…)\s*$", "", t)            # un extrait déjà coupé par le média : sa fin n'est pas une phrase
    fins = [m.end() for m in FIN_PHRASE.finditer(t) if m.end() <= maxi]
    fins = [f for f in fins if f >= 40]
    return t[:fins[-1]].strip() if fins else ""


def retirer_resumes_anglais(donnees: dict) -> int:
    """Retire des fiches (tous jours confondus) un résumé de secours resté en anglais : l'extrait du média avait été recopié tel quel.
    La fiche repart sans résumé, et le modèle le rédige en français au prochain passage (voir sujets_a_expliquer). Renvoie le nombre de fiches."""
    n = 0
    for jour in donnees.get("jours", {}).values():
        for it in jour:
            if it.get("resume_source") and it.get("en_clair") and est_anglais(it["en_clair"]):
                it.pop("en_clair", None)
                it.pop("resume_source", None)
                n += 1
    return n


def sujets_a_expliquer(donnees: dict) -> list[dict]:
    """Sujets que le modèle doit expliquer : ceux du jour, et ceux des jours encore affichés (la semaine glissante) restés sans résumé.
    Sans cela, un sujet dont le modèle avait échoué le jour même restait sans résumé, ou avec celui du média, jusqu'à sa sortie de la page."""
    out = list(sujets_du_jour(donnees))
    try:
        fin = date_iso(donnees["genere_le"])
        for j, items in donnees["jours"].items():
            if j != donnees["genere_le"] and 0 < (fin - date_iso(j)).days < JOURS_SEMAINE:
                out += [it for it in items if not it.get("en_clair") and not it.get("incoherent") and not it.get("doublon_de")]
    except (ValueError, TypeError, KeyError):
        pass
    return out


PHRASES_VIDES = {"Une édition de Scénario traite déjà ce sujet de fond."}


def guillemets(s) -> str:
    """Guillemets droits "…" → guillemets français « … » (titres et résumés des modèles ou des médias)."""
    s = re.sub(r'"\s*([^"]{1,300}?)\s*"', r"« \1 »", str(s if s is not None else ""))
    return re.sub(r"\s*»", " »", re.sub(r"«\s*", "« ", s))          # « avec espaces » : typo() les rend insécables


def _mots_forts(s: str) -> set[str]:
    sans = unicodedata.normalize("NFD", (s or "").lower())
    return {m[:8].rstrip("s") for m in re.findall(r"[a-z]{5,}", "".join(c for c in sans if not unicodedata.combining(c)))}


def extrait_du_sujet(it: dict, extrait: str) -> bool:
    """L'extrait du premier article (celui du titre) est toujours bon ; un autre doit partager un mot fort avec le titre."""
    premier = ((it.get("liens") or [{}])[0] or {}).get("extrait")
    if premier and extrait.startswith(premier):
        return True
    titre = _mots_forts(f"{it.get('titre') or ''} {it.get('titre_fr') or ''}")
    return not titre or bool(titre & _mots_forts(extrait))


def resume_de_secours(it: dict) -> str:
    """Dernier recours, sans modèle : le début de l'extrait de l'article (texte du média lui-même, jamais réécrit),
    coupé à la fin d'une phrase. Vide s'il n'y a aucun extrait exploitable."""
    for x in it.get("extraits") or []:
        t = re.sub(r"\s+", " ", x).strip()
        if len(t) < 40 or est_anglais(t) or not extrait_du_sujet(it, t):          # un extrait en anglais n'est jamais montré tel quel : mieux vaut pas de résumé que le mauvais
            continue
        r = phrases_entieres(t)
        if r:
            return r
    ctx = re.sub(r"\s+", " ", it.get("contexte") or "").strip()       # contexte écrit par la veille à partir des mêmes articles
    if len(ctx) >= 40 and not est_anglais(ctx):
        r = phrases_entieres(ctx)
        if r:
            return r
    return ""          # rien à résumer (sujet sans article) : pas de phrase toute faite, la carte reste hors de On rembobine


def toujours_un_resume(donnees: dict, journal=print) -> int:
    """Chaque carte du jour doit porter un résumé. Après les essais du modèle, on retombe sur l'extrait du média ;
    à défaut, sur la question ou le contexte du dossier de la veille. Renvoie le nombre de sujets encore sans résumé."""
    sans = 0
    retirer_resumes_anglais(donnees)
    for jour in donnees["jours"].values():                      # un résumé de repli tronqué est ramené à ses phrases entières, ou refait
        for it in jour:
            if it.get("en_clair") in PHRASES_VIDES:                 # ancienne phrase de repli qui ne disait rien du sujet
                it.pop("en_clair", None)
                it.pop("resume_source", None)
            if it.get("resume_source") and it.get("en_clair"):
                propre = phrases_entieres(it["en_clair"])
                if propre != it["en_clair"]:
                    it.pop("en_clair", None)
                    it.pop("resume_source", None)
                    propre = propre and resume_de_secours(it) or propre
                    if propre:
                        it["en_clair"], it["resume_source"] = propre, True
    for it in sujets_du_jour(donnees):
        if it.get("en_clair") or it.get("incoherent"):
            continue
        t = resume_de_secours(it)
        if t:
            it["en_clair"], it["resume_source"] = t, True
        else:
            sans += 1
    journal(f"Sujets du jour sans résumé : {sans}")
    return sans


# ---------------------------------------------------------------- rendu

def e(s) -> str:
    return html.escape(str(s if s is not None else ""), quote=True)


def typo_page(source: str) -> str:
    """Dernier passage sur la page terminée : aucun « : ; ? ! » ne peut commencer une ligne, d'où que vienne le texte."""
    dossier = str(ROOT / "scripts" / "social")
    if dossier not in sys.path:
        sys.path.append(dossier)
    from typo_fr import page
    return page(source)


def typo(s) -> str:
    """Échappe et colle « ? ! : ; » » à ce qui précède (espace insécable) : jamais seuls en début de ligne ; de même « % », « € », « $ » et « ° »."""
    return re.sub(r"(?<=\d) (?=\d{3}(?!\d))", "&nbsp;", re.sub(r" (?=[?!:;»%€$°])|(?<=\d) (?=ans\b)", "&nbsp;", e(s)).replace("« ", "«&nbsp;"))   # et « 3 000 », « 11 ans » restent d'un bloc


def date_iso(s: str) -> dt.date:
    return dt.date.fromisoformat(s)


def jour_long(d: dt.date) -> str:
    return f"{JOURS[d.weekday()]} {'1er' if d.day == 1 else d.day} {MOIS[d.month - 1]}"


def jour_complet(d: dt.date) -> str:
    return f"{jour_long(d)} {d.year}"


def jour_court(d: dt.date) -> tuple[str, str]:
    return f"{JOURS[d.weekday()][:3]}.", str(d.day)


def etiquette_jour(d: dt.date, aujourdhui: dt.date) -> str:
    ecart = (aujourdhui - d).days
    if ecart == 0:
        return "Aujourd'hui"
    if ecart == 1:
        return "Hier"
    return jour_complet(d)


def heure_paris(iso: str) -> str:
    try:
        d = dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return ""

    def dernier_dimanche(annee, mois):
        x = dt.date(annee, mois, 31)
        return x - dt.timedelta(days=(x.weekday() + 1) % 7)
    u = d.astimezone(dt.timezone.utc).replace(tzinfo=None)
    debut = dt.datetime.combine(dernier_dimanche(u.year, 3), dt.time(1))
    fin = dt.datetime.combine(dernier_dimanche(u.year, 10), dt.time(1))
    local = u + dt.timedelta(hours=2 if debut <= u < fin else 1)
    return f"{local.hour} h {local.minute:02d}"


def meme_sujet(item: dict, publie: str, prevu: str) -> bool:
    """Le titre publié désigne bien le sujet prévu : titres proches, ou titre reformulé à la publication mais toujours
    celui de la carte (au moins deux mots en commun avec la presse) et du scénario prévu (au moins un)."""
    return proche(publie, prevu) or (item_coherent(item, publie) and bool(mots_cles(publie) & mots_cles(prevu)))


def verdict(item: dict, aujourdhui: dt.date) -> dict:
    """Le drapeau, résolu à la date du jour : un scénario « prévu » dont le jour est passé devient « publié »."""
    c = dict(item.get("couverture") or {"etat": "non", "raison": "fait"})
    if c.get("etat") in ("traite", "deja") and item.get("liens") and not item_coherent(item, c.get("titre", "")):
        return {"etat": "non", "raison": "fait"}                  # rapprochement sans rapport réel avec cette actualité
    if c.get("etat") == "prevu" and c.get("date") and date_iso(c["date"]) <= aujourdhui:
        publie = titre_page(date_iso(c["date"]).isoformat())      # l'édition de ce jour-là : est-ce bien ce sujet ?
        if not publie:
            pass                                                   # pas encore publiée : le scénario reste « prévu »
        elif meme_sujet(item, publie, c.get("titre", "")):
            c["etat"] = "traite"
            c["titre"] = publie           # le titre réellement publié remplace le titre prévu. Même sujet, titre reformulé (ex. « peut-elle changer de date ? » devenu « veut décaler le second tour »)
        else:                                                      # un autre sujet a été publié ce jour-là : le nôtre attend toujours
            c = {"etat": "file", "date": None, "titre": c.get("titre", "")}
    if c.get("etat") == "traite" and c.get("date"):
        try:
            jour = date_iso(item.get("date") or "")
        except (ValueError, TypeError):
            jour = aujourdhui
        if (jour - date_iso(c["date"])).days > ANCIENNETE_MAX:     # actualité survenue bien après le scénario : on n'affiche plus ses anciennes probabilités
            c = {"etat": "ancien", "date": c["date"], "titre": c.get("titre", "")}
    return c


def audit_associations(donnees: dict, aujourdhui: dt.date) -> list[str]:
    """Relit chaque carte telle qu'elle sera affichée et signale toute association scénario/actualité douteuse :
    - un scénario publié dont l'édition (lue dans sa page) parle d'autre chose que le titre affiché ;
    - un scénario sans aucun mot important en commun avec l'actualité ;
    - un scénario prévu à une date déjà passée, ou prévu pour deux jours à la fois.
    Liste vide : tout est cohérent."""
    problemes, prevus = [], {}
    for jour, items in sorted(donnees.get("jours", {}).items()):
        for it in items:
            c = verdict(it, aujourdhui)
            nom = (it.get("titre_fr") or it["titre"])[:60]
            if c.get("etat") not in ("traite", "prevu", "file", "deja"):
                continue
            ref = c.get("titre", "")
            if c["etat"] == "traite" and c.get("date"):
                page = titre_page(date_iso(c["date"]).isoformat())
                if page and not meme_sujet(it, page, ref):
                    problemes.append(f"{jour} « {nom} » : l'édition du {c['date']} parle de « {page[:70]} », pas de « {ref[:70]} »")
            if ref and it.get("liens") and not item_coherent(it, ref) and c["etat"] in ("traite", "deja"):
                problemes.append(f"{jour} « {nom} » : aucun rapport net avec « {ref[:70]} »")
            if c["etat"] == "prevu" and c.get("date"):
                if date_iso(c["date"]) < aujourdhui:
                    problemes.append(f"{jour} « {nom} » : scénario prévu le {c['date']}, date déjà passée")
                autre = prevus.setdefault(norm(ref), c["date"])
                if autre != c["date"]:
                    problemes.append(f"{jour} « {nom} » : prévu à deux dates ({autre} et {c['date']})")
    return problemes


STATUTS = {"traite": "publie", "deja": "publie", "prevu": "prevu", "file": "veille", "non": "veille", "ancien": "veille"}
SANS_SCENARIO = ("non", "ancien")        # états sans scénario associé (filtre « Sans scénario »)


def date_longue(iso: str) -> str:
    try:
        d = date_iso(iso)
    except (ValueError, TypeError):
        return ""
    return f"{'1er' if d.day == 1 else d.day} {MOIS[d.month - 1]} {d.year}"     # ex. « 6 décembre 2026 »


def date_sans_annee(iso: str) -> str:
    t = date_longue(iso)
    return t.rsplit(" ", 1)[0] if t else ""                     # ex. « 6 décembre »


_CARTE_SC = re.compile(r'<article class="card" data-kind="(favorable|stable|degrade)">.*?<div class="gauge-num">(\d{1,3})%</div>', re.S)
SC_NOMS = {"favorable": "Favorable", "stable": "Stable", "degrade": "Dégradé"}


def scenario_probable(date: str, racine: Path | None = None):
    """Le scénario le plus probable (type, nom, %) de l'édition publiée à cette date, lu dans sa page.
    None au moindre doute (page absente, moins de trois scénarios, égalité) : le bandeau reste alors neutre."""
    try:
        page = ((racine or ROOT) / "archives" / f"{date_iso(date).isoformat()}.html").read_text(encoding="utf-8")
        vus = {}
        for kind, pct in _CARTE_SC.findall(page):
            vus.setdefault(kind, int(pct))
        if len(vus) != 3:
            return None
        classes = sorted(vus.items(), key=lambda kv: -kv[1])
        if classes[0][1] == classes[1][1]:
            return None
        return classes[0][0], SC_NOMS[classes[0][0]], classes[0][1]
    except Exception:  # noqa: BLE001 — l'affichage ne dépend jamais de ce calcul
        return None


def statut_scenario(c: dict) -> str:
    """Pied de fiche, seulement s'il existe un scénario : une ligne d'état (point de couleur + libellé), puis la question.
    Rien pour les sujets sans scénario : on ne signale que ce qui existe."""
    etat, t = c.get("etat"), typo(c.get("titre") or "")
    if etat == "traite":
        sp = scenario_probable(c["date"])
        classe = f" st-{sp[0]}" if sp else ""
        proba = f'<span class="st-p">{e(sp[1])}&nbsp;{sp[2]}&nbsp;%</span>' if sp else ""
        return (f'<div class="st st-publie{classe}"><span class="st-l"><span class="st-t">Scénario publié · {e(date_sans_annee(c["date"]))}</span>{proba}</span>'
                f'<a class="st-q" href="archives/{e(c["date"])}.html">{t or "Lire le scénario"}</a></div>')
    if etat == "deja":
        return '<div class="st st-publie"><span class="st-l">Déjà traité sur Scénario</span></div>'
    if etat in ("prevu", "file"):                              # sans date : le sujet peut encore changer
        return '<div class="st st-file"><span class="st-l">Scénario en préparation</span>' + (f'<span class="st-q">{t}</span>' if t else "") + "</div>"
    if etat == "ancien":       # édition de plus de 30 jours : pas associée, simple renvoi sans son titre
        return (f'<div class="st st-ancien"><span class="st-l">Nouveau développement</span>'
                f'<a class="st-q" href="archives/{e(c["date"])}.html">Relire l\'édition du {e(date_longue(c["date"]))}</a></div>')
    return ""


NIVEAUX = {3: "Majeur", 2: "Important", 1: "Courant"}
FILTRES_IMPORTANCE = ((1, "Toutes"), (2, "Importantes"), (3, "Majeures"))


def niveau_importance(item: dict) -> int:
    """3 (majeur), 2 (important) ou 1 (courant). La note de 1 à 5 de la veille d'abord ; sans note (ancien format),
    la note de reprise par la presse et le lien avec un scénario (champ `importance` posé par marquer_importance)."""
    note = item.get("note") or 0
    if item.get("une") or note >= 5 or (not note and (item.get("score") or 0) >= 85):
        return 3
    if note >= 3:
        return 2
    if item.get("importance") == "haute":
        # « haute » vient aussi d'un score de reprise élevé (80 et plus), que beaucoup de médias suffisent à atteindre.
        # Quand le modèle a noté le sujet bas (1 ou 2), son avis prime, sauf lien avec un scénario prévu ou publié.
        lie = (item.get("couverture") or {}).get("etat") in ("prevu", "traite") and bool(item.get("liens"))
        if not note or lie:
            return 2
    return 1


def icone_importance(n: int) -> str:
    """Trois barres croissantes, n remplies ; toujours suivies du libellé (l'icône seule ne dirait rien)."""
    barres = "".join(f'<rect x="{1 + 4 * i}" y="{9 - 3 * i}" width="2.6" height="{3 + 3 * i}" rx=".6"{"" if i < n else " class=\"vide\""}/>'
                     for i in range(3))
    return (f'<span class="nw-imp imp-{n}"><svg viewBox="0 0 12 12" aria-hidden="true" focusable="false">{barres}</svg>'
            f'<span class="visually-hidden">Importance : </span>{NIVEAUX[n]}</span>')


def attr_focal(src: str) -> str:
    """Point focal de la photo (où est le visage) : placé en CSS d'abord (sans script), affiné par JS_CADRAGE selon le cadre."""
    try:
        import point_focal
        p = point_focal.point(src)
    except Exception:  # noqa: BLE001
        p = None
    return f' data-fx="{p[0]}" data-fy="{p[1]}" style="object-position:{p[0]}% {p[1]}%"' if p else ""


def photo(item: dict, c: dict, alt: str = "") -> str:
    """Photo de la carte : celle du média (lien direct, crédit visible), sinon celle de l'édition Scénario du sujet
    (publiée récemment, ou ancienne quand la carte renvoie vers elle : « Nouveau développement »)."""
    src, credit = "" if item.get("photo_tue") else item.get("image") or "", item.get("image_source") or ""      # nouvelle mineure : photo jamais regardée
    if not image_valable(src):
        src = ""
        if c["etat"] in ("traite", "ancien") and c.get("date") and (ROOT / "assets/social/topic-images" / f"{c['date']}.jpg").exists():
            src, credit = f"assets/social/topic-images/{c['date']}.jpg", ""
    # Toujours un visuel : sans photo (ou si elle ne se charge pas chez le lecteur), il reste le fond de la matière avec son pictogramme.
    repli = f'<span class="nw-repli" aria-hidden="true">{picto(item["domaine"])}</span>'
    if not src:
        return f'<figure class="nw-fig sans-photo">{repli}</figure>'
    return (f'<figure class="nw-fig">{repli}<img src="{e(src)}" alt="{e(alt)}" loading="lazy" decoding="async" referrerpolicy="no-referrer"{attr_focal(src)} '
            "onerror=\"var f=this.parentNode,c=f.querySelector('figcaption');if(c)c.remove();this.remove()\">"
            + (f'<figcaption>Photo&nbsp;: {e(credit)}</figcaption>' if credit else "<figcaption class=\"c-ed\">Image de l’édition</figcaption>") + "</figure>")


ICONE_LIEN = ('<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" '
              'aria-hidden="true" focusable="false"><path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/></svg>')
ICONE_PARTAGE = ('<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" '
                 'aria-hidden="true" focusable="false"><circle cx="18" cy="5" r="2.6"/><circle cx="6" cy="12" r="2.6"/><circle cx="18" cy="19" r="2.6"/>'
                 '<path d="M8.3 10.8l7.4-4.6M8.3 13.2l7.4 4.6"/></svg>')
# Médias connus d'abord : le lien en gras de la carte est celui que le lecteur reconnaît (sinon, le premier de la liste).
MEDIAS_DE_REFERENCE = ["le monde", "libération", "liberation", "le figaro", "france info", "franceinfo", "les echos", "les échos", "bbc", "the guardian",
                       "new york times", "reuters", "afp", "le parisien", "la croix", "courrier international", "euronews", "politico", "financial times"]


# Sites dont une partie au moins des articles est réservée aux abonnés (le site le déclare dans ses pages, ou c'est connu de tous).
# Relevé du 28 décembre 2026 : le propriétaire ne veut plus envoyer les lecteurs dans un cul-de-sac. À compléter ici, par nom de domaine.
PAYANTS = frozenset("""
    lemonde.fr liberation.fr lefigaro.fr mediapart.fr lesechos.fr leparisien.fr lepoint.fr lexpress.fr nouvelobs.com challenges.fr marianne.net
    courrierinternational.com telerama.fr ouest-france.fr sudouest.fr ladepeche.fr lavoixdunord.fr la-croix.com humanite.fr latribune.fr lopinion.fr
    lequipe.fr alternatives-economiques.fr arretsurimages.net lesjours.fr monde-diplomatique.fr ledevoir.com lalibre.be lesoir.be letemps.ch
    nytimes.com washingtonpost.com wsj.com ft.com economist.com bloomberg.com theatlantic.com newyorker.com wired.com theverge.com businessinsider.com
    foreignpolicy.com foreignaffairs.com thediplomat.com scmp.com thehindu.com japantimes.co.jp haaretz.com theglobeandmail.com smh.com.au thetimes.com
    telegraph.co.uk newscientist.com scientificamerican.com technologyreview.com nature.com science.org rollingstone.com hollywoodreporter.com marketwatch.com
""".split())


def payant(lien: dict) -> bool:
    """Le lien mène à un site qui réserve des articles à ses abonnés."""
    hote = (urllib.parse.urlsplit(lien.get("url") or "").hostname or "").lower()
    return any(hote == d or hote.endswith("." + d) for d in PAYANTS)


def lien_principal(uniques: list[dict]) -> dict:
    """Le lien mis en avant : un média français en accès libre d'abord, puis un média français payant, puis un média étranger (libre, puis payant).
    Dans chaque groupe, un média de référence passe devant."""
    francais = [l for l in uniques if est_francophone(l.get("source"))]
    for groupe in ([l for l in francais if not payant(l)], francais, [l for l in uniques if not payant(l)], uniques):
        for ref in MEDIAS_DE_REFERENCE:
            for l in groupe:
                if (l.get("source") or "").lower().startswith(ref):
                    return l
        if groupe:
            return groupe[0]


def anciennete(item: dict, aujourdhui: dt.date) -> str:
    """« aujourd'hui », « hier », « il y a 3 j », puis la date au-delà d'une semaine (jour du dernier article)."""
    d = (item.get("recent") or item.get("date") or "")[:10]
    try:
        n = (aujourdhui - date_iso(d)).days
    except (ValueError, TypeError):
        return ""
    if n <= 0:
        return "aujourd'hui"
    if n == 1:
        return "hier"
    return f"il y a {n} j" if n < 7 else date_sans_annee(d)


def pied_carte(item: dict, uniques: list[dict], aujourdhui: dt.date, avec_age: bool, titre: str) -> str:
    """Pied de carte : le média principal (lien et icône), l'ancienneté, les autres médias, et le bouton Partager."""
    jour_art = (item.get("recent") or item.get("date") or "")[:10]
    age = (f'<time class="nw-age" datetime="{e(jour_art)}" title="{e(date_sans_annee(jour_art))}">· {e(anciennete(item, aujourdhui))}</time>'
           if avec_age and anciennete(item, aujourdhui) and date_longue(jour_art) else "")
    if uniques:
        p = lien_principal(uniques)
        autres = "".join(f'<a href="{e(l["url"])}" target="_blank" rel="noopener noreferrer">{e(l["source"])}</a>'
                         for l in [x for x in uniques if x is not p][:3])
        src = (f'<a class="nw-src-a" href="{e(p["url"])}" target="_blank" rel="noopener noreferrer">{ICONE_LIEN}<b>{e(p["source"])}</b>'
               f'<span class="visually-hidden"> (nouvel onglet)</span></a>{age}'
               + (f'<span class="nw-aussi">Aussi : {autres}</span>' if autres else ""))
    elif item["medias"]:
        src = f'<span class="nw-src-a">Repris par {e(", ".join(item["medias"][:3]))}</span>{age}'
    else:
        src = age
    bouton = (f'<button type="button" class="nw-part" data-titre="{e(titre)}" aria-label="Partager : {e(titre)}">{ICONE_PARTAGE}'
              '<span class="nw-part-t">Partager</span></button>')
    return f'<div class="nw-pied2"><div class="nw-src">{src}</div>{bouton}</div>'


def note_climat(it: dict) -> str:
    """« 🌧️ 3/10 » : le temps et la note d'une nouvelle."""
    n = climat.note_de(it)
    return f'<span aria-hidden="true">{climat.icone(climat.meteo(n * 10)[0])}</span> {n}/10'


def etiquette_climat(item: dict) -> str:
    """Petite étiquette d'une carte : le temps et la note sur 10 de la nouvelle, reprise aussi sur la page Climat, avec l'origine de l'avis en infobulle ; « hors score » sans avis."""
    if item.get("domaine") in climat.SANS_BANDE:          # culture et sport : ni note, ni « hors score »
        return ""
    c = item.get("climat") or {}
    if c.get("sens") not in ("on", "off") and (item.get("climat_ia") or item.get("climat_manuel")):
        return '<span class="nw-rk rk-na" title="Pas d\'effet clair sur les marchés d\'après la lecture : le sujet ne compte pas dans le score">hors score</span>'
    if c.get("sens") not in ("on", "off"):
        return '<span class="nw-rk rk-na" title="Aucun mot-clé du lexique : ce sujet ne compte pas dans la météo de l’actu">hors score</span>'
    if item.get("climat_manuel"):
        mots = "Note fixée à la main"
    elif item.get("climat_ia"):
        mots = "Note donnée par le modèle de lecture : 1 très inquiétante, 9 très rassurante"
    else:
        mots = f"Mots-clés : {c['facteur']}" if c.get("facteur") else "Note d'après les mots-clés"
    return f'<span class="nw-rk rk-{climat.cote_de(item)}" title="{e(mots)}">{note_climat(item)}</span>'


def carte(item: dict, aujourdhui: dt.date, une: bool = False, jour: str = "", rang: int = 0, passage: str = "", dernier: str = "", ancre: bool = True, suite: int = 0) -> str:
    dom = item["domaine"]
    c = verdict(item, aujourdhui)
    titre = item.get("titre_fr") or item["titre"]
    date = item.get("date") or ""
    imp = niveau_importance(item)
    fig = photo(item, c, alt=titre)         # texte alternatif : le titre de la carte (la page entière en avait aucun)
    sp = scenario_probable(c["date"]) if c["etat"] == "traite" and c.get("date") else None
    couleur = f' data-kind="{sp[0]}"' if sp else ""
    theme_attr = f' data-theme="{themes.slug(item["theme"])}"' if item.get("theme") else ""
    pos_rk = climat.position_risque(item)
    risque_attr = f' data-risque="{pos_rk}"' if pos_rk is not None else ""
    nouveau = suite < 2 and bool(passage) and passage == dernier       # vue pour la première fois au dernier passage de la veille (le navigateur affine selon la dernière visite)
    h = [f'<article class="nw{" nw-une" if une else ""}{" avec-photo"}{" is-new" if nouveau else ""}" data-passage="{e(passage)}" data-zone="{zone_de(item)}" data-domaine="{e(dom)}" data-imp="{imp}" data-etat="{e(c["etat"])}" '
         f'data-statut="{STATUTS[c["etat"]]}"{couleur} data-sc="{"non" if c["etat"] in SANS_SCENARIO else "oui"}" data-id="{e(item["id"])}" data-date="{e(date)}" data-poids="{importance_actu(item)}"{theme_attr}{risque_attr}{f' id="n-{e(item["id"])}"' if ancre else ""}>',
         fig, '<div class="nw-meta">', (f'<span class="nw-rang"><span class="visually-hidden">n°</span>{rang}</span>' if rang else ""),
         '<span class="nw-new">Nouveau</span>',
         (f'<span class="nw-suite" title="Affaire déjà montrée les jours précédents : {suite}e jour">Suite<span class="nw-suite-j">\u00a0· {suite}e\u00a0jour</span></span>' if suite >= 2 else ""),
         f'<span class="nw-tag">{picto(dom)}{e(nom_domaine(item))}</span>', etiquette_climat(item)]
    if jour and date and date_longue(date) and date != jour:        # dans la liste, la date n'est rappelée que si elle diffère de celle du groupe
        h.append(f'<time class="nw-date" datetime="{e(date)}">{e(date_sans_annee(date))}</time>')
    h.append(icone_importance(imp))
    h.append("</div>")
    h.append(f'<h3 class="nw-titre">{typo(guillemets(titre))}</h3>')
    if item.get("en_clair"):
        h.append(f'<p class="nw-resume">{typo(guillemets(item["en_clair"]))}</p>')
    vus, uniques = set(), []
    for l in item["liens"]:                 # un média cité une seule fois
        if l["source"] not in vus:
            vus.add(l["source"])
            uniques.append(l)
    h.append(pied_carte(item, uniques, aujourdhui, not jour, titre))
    h.append(statut_scenario(c))
    h.append("</article>")
    return "".join(h)


def bandeau_prochains(prochains: list[dict], aujourdhui: dt.date) -> str:
    lignes = []
    for p in prochains:
        try:
            d = date_iso(p["date"])
        except (KeyError, ValueError):
            continue
        if d <= aujourdhui:      # l'édition du jour est déjà publiée : on annonce seulement la suite
            continue
        jc, num = jour_court(d)
        slug = {"actualite_francaise": "politique-institutions", "geopolitique": "international", "economie": "economie-entreprises",
                "sciences": "sciences-environnement", "culture": "culture-divertissement", "sport": "sport"}.get(p.get("section"), "autre")
        dom = picto(slug) + e(DOMAINES[slug] if slug != "autre" else "Carte blanche")
        lignes.append(
            f'<li><time class="pr-date" datetime="{e(p["date"])}"><b>{e(num)}</b>{e(jc)}</time>'
            f'<span class="pr-txt"><span class="nw-tag">{dom}</span>{typo(p.get("titre", ""))}</span></li>')
    if not lignes:
        return ""
    return ('<section class="actu-bloc" id="prochainement" aria-labelledby="t-pr"><div class="wrap">'
            '<h2 class="actu-label" id="t-pr">Prochainement dans Scénario</h2>'
            f'<ol class="prochains">{"".join(lignes[:7])}</ol></div></section>')


def tri_chrono(items: list[dict]) -> list[dict]:
    """Du plus récent au plus ancien (heure du dernier article), puis par note de la veille."""
    return sorted(items, key=lambda x: (x.get("recent") or "", (x.get("score") or 0)), reverse=True)


def tri_jour(items: list[dict]) -> list[dict]:
    """Ordre d'un jour : les plus importantes d'abord (note de 5 à 1), puis celles qui ont un scénario, puis les plus récentes."""
    return sorted(tri_chrono(items), key=lambda x: (-(x.get("note") or 0), x.get("couverture", {}).get("etat") in ("non", "ancien")))


NB_UNE = 12                      # nouvelles de la une (une.py)
NB_TOP = 9                       # « Les 9 du jour » et « Les 9 de la semaine » : une grande carte puis 4 rangées de 2 (l'accueil en montre 3)
MIN_JOUR = 5                     # moins d'actualités ce jour-là : le bloc du jour est complété avec celles d'hier
JOURS_SEMAINE = 7                # fenêtre glissante : aujourd'hui et les 6 jours précédents
MIN_SEMAINE = 3                  # moins que cela : pas de bloc
NOTE_MAX = 5


def importance_actu(it: dict) -> int:
    """Importance de 0 à 100 d'une actualité : la note d'importance du modèle (1 à 5, 3 si absente) multipliée par
    le nombre de médias qui la reprennent (plafonné, 1 au minimum), ramenée à 100. Une doyenne décédée (18 médias, note 1) vaut 14 ;
    un shutdown évité (16 médias, note 3) vaut 38. Le nombre de médias seul les plaçait dans l'ordre inverse."""
    note = min(max(it.get("note") or 3, 1), NOTE_MAX)
    return round(100 * note * max(1, couverture_medias(it)) / (NOTE_MAX * PLAFOND_MEDIAS))


def actualites_uniques(donnees: dict) -> list[dict]:
    """Toutes les actualités conservées, une seule fois chacune (la plus récemment vue), avec leur vraie date.
    Un même sujet vu plusieurs jours, ou titré presque pareil, ne compte qu'une fois et garde la plus haute importance."""
    vus, out = {}, []
    for j in sorted(donnees["jours"], reverse=True):
        for it in donnees["jours"][j]:
            if it.get("incoherent") or it.get("doublon_de"):          # fiche écartée (relecture) ou doublon d'une autre : ni montrée ni comptée
                continue
            if it["id"] in vus:
                vus[it["id"]]["note"] = max(vus[it["id"]].get("note") or 0, it.get("note") or 0) or vus[it["id"]].get("note")
                continue
            vus[it["id"]] = it
            out.append(it)
    sortie: list[dict] = []
    for it in sorted(out, key=lambda x: (-(x.get("note") or 0), -len(x.get("medias") or []))):
        titre = it.get("titre") or ""
        jumeau = next((o for o in sortie if abs((date_iso(date_de(it, donnees["genere_le"])) - date_iso(date_de(o, donnees["genere_le"]))).days) <= 2
                       and len(norm(titre)) >= 30 and len(norm(o.get("titre") or "")) >= 30 and proche(titre, o.get("titre") or "")), None)
        if jumeau is not None:
            jumeau["note"] = max(jumeau.get("note") or 0, it.get("note") or 0) or jumeau.get("note")
            continue
        sortie.append(it)
    ordre = {id(it): n for n, it in enumerate(out)}
    return sorted(sortie, key=lambda it: ordre[id(it)])


def date_de(it: dict, defaut: str = "") -> str:
    """Date de l'actualité (jour du dernier article) ; à défaut, le jour de passage de la veille."""
    return it.get("date") or defaut


FACTEUR_AGE = {0: 1.0, 1: 0.3}     # poids de l'importance selon l'âge de l'histoire (jours depuis sa première apparition) : nouveauté 1, hier 0,3…
FACTEUR_AGE_DEFAUT = 0.15          # …deux jours ou plus : 0,15. Une grosse histoire qui dure reste visible, mais cède la place aux nouveautés.


def _ages(donnees: dict) -> dict[str, int]:
    """Âge de chaque histoire en jours : de sa première apparition (le plus ancien jour où elle figure) au jour de génération."""
    ages: dict[str, int] = {}
    try:
        fin = date_iso(donnees["genere_le"])
        for j, items in donnees["jours"].items():
            for it in items:
                age = (fin - date_iso(j)).days
                ages[it["id"]] = max(ages.get(it["id"], 0), age)
        for items in donnees["jours"].values():          # la fiche gardée hérite de l'âge de ses doublons : une affaire née il y a trois jours
            for it in items:                             # n'est pas une nouveauté parce que sa fiche la plus récente date d'aujourd'hui
                cible = None if it.get("depassee") else it.get("doublon_de")      # celle qui en dément une autre reste une nouveauté
                if cible in ages:
                    ages[cible] = max(ages[cible], ages.get(it["id"], 0))
    except (ValueError, TypeError, KeyError):
        return {}
    return ages


MAX_SUIVIS = 2            # affaires déjà montrées un jour précédent admises dans « Les 9 du jour »
MIN_MEDIAS_SUIVI = 5      # …et seulement si elles sont reprises par au moins 5 médias, ou notées 4 et plus par la veille


def _rangs_suite(donnees: dict) -> dict[str, int]:
    """Jour de l'affaire pour chaque fiche qui est une suite : 2 pour sa deuxième journée dans l'actualité, 3 pour la troisième…
    Une fiche est une suite quand sa date dépasse celle de la première apparition de l'affaire (la sienne ou celle d'un doublon
    qu'elle a absorbé). Une actualité ordinaire de la veille n'en est pas une : elle est seulement plus ancienne."""
    premiere: dict[str, str] = {}
    try:
        for j, items in donnees["jours"].items():
            for it in items:
                # Une nouvelle qui en dément une autre n'en est pas la suite : c'est elle, la nouveauté.
                cible = it["id"] if it.get("depassee") else it.get("doublon_de") or it["id"]
                premiere[cible] = min(premiere.get(cible, j), j)
        rangs: dict[str, int] = {}
        for items in donnees["jours"].values():
            for it in items:
                if it.get("doublon_de"):
                    continue
                ecart = (date_iso(date_de(it)) - date_iso(premiere.get(it["id"], date_de(it)))).days
                if ecart >= 1:
                    rangs[it["id"]] = max(rangs.get(it["id"], 0), ecart + 1)
        return rangs
    except (ValueError, TypeError, KeyError):
        return {}


def est_suite(it: dict, rangs: dict[str, int]) -> bool:
    return rangs.get(it["id"], 0) >= 2


def jour_de_suite(it: dict, rangs: dict[str, int]) -> int:
    """Rang du jour de l'affaire (2, 3…), 0 si la fiche n'est pas une suite."""
    return rangs.get(it["id"], 0)


def limiter_suites(jour: list[dict], rangs: dict[str, int]) -> list[dict]:
    """Une affaire déjà montrée un jour précédent n'entre dans le bloc du jour que si elle est assez reprise (MIN_MEDIAS_SUIVI médias
    ou note 4 et plus), dans la limite de MAX_SUIVIS. Les autres restent dans la liste des 7 jours."""
    suites = [it for it in jour if est_suite(it, rangs) and (couverture_medias(it) >= MIN_MEDIAS_SUIVI or (it.get("note") or 0) >= 4)]
    gardees = {it["id"] for it in sorted(suites, key=lambda x: (-couverture_medias(x), -(x.get("note") or 0)))[:MAX_SUIVIS]}
    return [it for it in jour if not est_suite(it, rangs) or it["id"] in gardees]


def _classees(items: list[dict], dernier: str, ages: dict[str, int] | None = None) -> list[dict]:
    """Du plus important au moins important : la « Une » forcée du dernier passage d'abord, puis l'importance pondérée par la nouveauté
    (FACTEUR_AGE), puis le nombre de médias, puis la plus récente."""
    ages = ages or {}
    poids = lambda x: FACTEUR_AGE.get(ages.get(x["id"], 0), FACTEUR_AGE_DEFAUT)
    out = sorted(items, key=lambda x: x.get("recent") or "", reverse=True)
    return sorted(out, key=lambda x: (0 if x.get("une") and x.get("date") == dernier else 1, -importance_actu(x) * poids(x), -couverture_medias(x)))


HORS_ACTUALITE = re.compile(
    r"^\s*(?:le\s+)?(?:journal|jt|flash|bulletin|revue de presse|émission|emission|replay|rediffusion)\b[^:]{0,40}?"
    r"(?:\b\d{1,2}\s?h\b|\bdu\s+(?:lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche|\d)|\b\d{1,2}\s+\w+\s+20\d\d)"
    r"|^\s*consultation entre parents", re.IGNORECASE)


def hors_actualite(titre: str) -> bool:
    """Intitulé d'émission ou de journal daté (« Journal de 18h du lundi… », « Émission du 12 décembre ») : ce n'est pas un fait,
    on ne le classe pas parmi les actualités du jour et on ne le diffuse pas."""
    return bool(HORS_ACTUALITE.search(titre or ""))


# Titre d'un avis de presse relevé par une revue européenne (« Une attaque qu'il faut repousser | Frankfurter… - Allemagne ») :
# il commente un sujet sans le nommer. Ni fait, ni sujet : il n'entre pas dans les actualités.
AVIS_DE_PRESSE = re.compile(r"\s\|\s[^|\d]{2,60}\s[-–]\s[A-ZÀ-Ý][^\W\d_]+(?:[ '’-][^\W\d_]+){0,3}\s*$")
# Fiche qui ne dit pas de quoi elle parle : elle renvoie à un journal ou à un article au lieu de donner le fait.
SANS_SUJET = re.compile(r"\b(?:selon|d['’]après) (?:un|une|des|certains?) (?:journal|journaux|quotidien|m[ée]dias?|article|presse|magazine|hebdomadaire|site)\b"
                        r"|^un (?:journal|quotidien|éditorial|média|titre de presse)\b", re.I)
RENVOI_A_UN_ARTICLE = re.compile(r"\b(?:publie|consacre|signe) (?:un|une) (?:article|tribune|éditorial|édito|chronique|billet) (?:intitulée?|titrée?)\b"
                                 r"|^un titre de presse\b", re.I)


# Bulletin qui enchaîne plusieurs brèves sous une date (« ZDNET Morning 23/12/2026 : SAP…, ElevenLabs…, BYD… ») : ce n'est pas un sujet,
# et il se mêle à n'importe quelle actualité (le 24 décembre, il portait le résumé de la date de la présidentielle).
BULLETIN = re.compile(r"^.{0,40}\b(?:morning|matin(?:ale)?|briefing|brief|newsletter|digest)\b.{0,12}\d{1,2}[/.]\d{1,2}[/.]\d{2,4}\s*:", re.I)


def avis_de_presse(titre: str) -> bool:
    return bool(AVIS_DE_PRESSE.search(titre or "") or BULLETIN.search(titre or ""))


def sans_sujet(it: dict) -> bool:
    """Le lecteur ne peut pas savoir de quoi parle la fiche."""
    return (avis_de_presse(it.get("titre") or "") or SANS_SUJET.search(it.get("titre_fr") or "")
            or bool(RENVOI_A_UN_ARTICLE.search(it.get("en_clair") or "")))


def _eligibles(donnees: dict) -> list[dict]:
    return [it for it in actualites_uniques(donnees)
            if it.get("en_clair") and (it.get("titre_fr") or it.get("titre")) and not hors_actualite(it.get("titre_fr") or it["titre"])]


def _ecart_jours(donnees: dict, it: dict) -> int | None:
    try:
        return (date_iso(donnees["genere_le"]) - date_iso(date_de(it))).days
    except (ValueError, TypeError, KeyError):
        return None


# Mots de bilan : ils rapprochent deux catastrophes sans rapport (« un séisme fait 61 morts », « une explosion fait onze morts »).
MOTS_BILAN = {"fait", "font", "mort", "morts", "blesse", "blesses", "victime", "victimes", "disparus", "etats", "unis", "etatsunis"}
MOTS_PROCHES = 3                 # mots porteurs communs à partir desquels deux titres racontent la même histoire (même seuil que reseaux.meme_sujet)


def sans_repetition(classees: list[dict]) -> list[dict]:
    """Deux cartes du bloc du jour ne racontent jamais la même histoire : la mieux classée reste, l'autre cède sa place à la suivante et demeure
    dans le fil. Les deux fiches ne sont pas fusionnées, elles peuvent dire des faits différents (25 décembre 2026 : la prière du pape, montrée en 1re
    et en 3e place). Mesuré sur 50 passages de décembre : 8 répétitions sur 8 écartées, aucune carte à tort une fois les mots de bilan retirés."""
    gardees: list[tuple[dict, set[str]]] = []
    for it in classees:
        titre = re.sub(r"(?<=\w)-(?=[A-ZÀ-Ý])", "", it.get("titre_fr") or it.get("titre") or "")      # « Seine-Saint-Denis » : un mot, pas trois
        mots = _mots_titre({"titre": titre}) - MOTS_BILAN
        if all(len(mots & deja) < MOTS_PROCHES for _, deja in gardees):
            gardees.append((it, mots))
    return [it for it, _ in gardees]


def les_du_jour(donnees: dict, nb: int = NB_TOP) -> tuple[list[dict], bool]:
    """Les `nb` actualités les plus importantes d'aujourd'hui, de la plus à la moins importante (les nouveautés pèsent plus : voir
    FACTEUR_AGE), et si le bloc a dû
    être complété avec la veille (jour trop pauvre : moins de MIN_JOUR actualités). Aucune limite par rubrique."""
    if not donnees.get("jours"):
        return [], False
    pool = _eligibles(donnees)
    ages = _ages(donnees)
    jour = [it for it in pool if _ecart_jours(donnees, it) == 0 or (it.get("une") and it.get("date") == donnees["genere_le"])]
    jour = limiter_suites(jour, _rangs_suite(donnees))
    avec_veille = len(jour) < MIN_JOUR
    if avec_veille:
        jour += [it for it in pool if _ecart_jours(donnees, it) == 1 and it not in jour]
    if len(jour) < MIN_SEMAINE:
        return [], False
    return sans_repetition(_classees(jour, donnees["genere_le"], ages))[:nb], avec_veille


NOTE_FRANCE = 3                  # assez importante pour l'accueil
PLACE_FRANCE = 5                 # la cinquième et dernière carte de l'accueil


def place_france(ordre: list[dict], jour: str | None) -> list[dict]:
    """Au moins une nouvelle française parmi les cinq de l'accueil (accord du propriétaire, 28 décembre 2026 : cinq cartes « Monde » ce jour-là).
    Elle prend la dernière place, seulement si elle est du jour et assez importante ; de préférence une autre histoire que celles déjà montrées
    (la réaction française à une nouvelle étrangère ne vient qu'à défaut)."""
    premiers = ordre[:PLACE_FRANCE]
    if len(ordre) <= PLACE_FRANCE or any(zone_de(it) == "france" for it in premiers):
        return ordre
    francaises = [it for it in ordre[PLACE_FRANCE:] if zone_de(it) == "france" and date_de(it) == jour and (it.get("note") or 0) >= NOTE_FRANCE]
    francaises.sort(key=lambda it: -it["note"])          # la plus importante, pas la plus reprise (un fait divers passait devant le paracétamol français)
    if not francaises:
        return ordre
    choisie = next((it for it in francaises if not any(_se_recoupent(it, x) for x in premiers)), francaises[0])
    reste = [it for it in ordre if it is not choisie]
    return reste[:PLACE_FRANCE - 1] + [choisie] + reste[PLACE_FRANCE - 1:]


MEME_AFFAIRE_MAX = 2             # sur les cinq cartes de l'accueil
# Présents dans des nouvelles sans rapport entre elles : ils ne désignent pas une affaire.
NOMS_COURANTS = {"etat", "unis", "trum", "dona", "amer", "wash", "fran", "pari", "euro", "macr", "emma", "mais", "blan", "prem", "mini", "pres", "gouv", "asse", "nati", "sena",
                 "frap", "atta", "bomb", "guer", "mort", "apre", "avan", "plus", "moin", "deux", "troi", "quat", "cinq", "face", "selo", "acco"}      # souvent en début de titre


def _noms(it: dict) -> tuple[set[str], set[str]]:
    """(débuts des noms propres du titre, débuts de tous ses mots) : « Cuba » et « cubain » commencent pareil."""
    mots = re.findall(r"[^\W\d_]{4,}", it.get("titre_fr") or it.get("titre") or "")
    debut = lambda m: norm(m)[:4]
    return {debut(m) for m in mots if m[0].isupper()} - NOMS_COURANTS, {debut(m) for m in mots}


def _affaire_complete(it: dict, tete: list[dict], maxi: int = MEME_AFFAIRE_MAX) -> bool:
    """La tête compte déjà `maxi` cartes (deux) sur la même affaire que celle-ci."""
    noms, mots = _noms(it)
    return any(sum(n in _noms(x)[1] for x in tete) >= maxi for n in noms | mots & set().union(*(_noms(x)[0] for x in tete)))


def varier_fil(liste: list[dict], accueil: frozenset | set = frozenset()) -> list[dict]:
    """La même règle pour les nouvelles visibles d'une journée de L'actualité (30 décembre 2026 : six sur dix parlaient de Cuba). Celles en trop
    ne disparaissent pas : elles suivent, sous « Voir les autres nouvelles », si une nouvelle assez importante peut prendre leur place.
    `accueil` : les cartes de l'accueil restent toujours en tête, dans le même ordre (30 décembre 2026 : la cinquième était onzième ici)."""
    choisies = [it for it in liste if it.get("choisie")]       # demandées par le propriétaire (30 décembre 2026) : visibles, après les cinq premières
    if choisies:
        accueil = set(accueil) | {it["id"] for it in choisies}
        suite = [it for it in liste if not it.get("choisie")]
        liste = suite[:PLACE_FRANCE] + choisies + suite[PLACE_FRANCE:]
    tete, en_trop = [], []
    for k, it in enumerate(liste):
        if len(tete) == FIL_PAS:
            break
        if it["id"] not in accueil and _affaire_complete(it, tete):
            en_trop.append(it)
        elif k < FIL_PAS or (it.get("note") or 0) >= NOTE_FRANCE:
            tete.append(it)
    tete += en_trop[:FIL_PAS - len(tete)]
    ids = {it["id"] for it in tete}
    return tete + [it for it in liste if it["id"] not in ids]


def varier(ordre: list[dict], jour: str | None) -> list[dict]:
    """Pas plus de deux cartes sur la même affaire parmi les cinq de l'accueil (29 décembre 2026 : quatre cartes sur Cuba, sous un scénario sur Cuba).
    La troisième passe derrière, seulement si une autre nouvelle du jour assez importante (NOTE_FRANCE) peut prendre sa place."""
    tete, reportees, reste = [], [], list(ordre)
    while reste and len(tete) < PLACE_FRANCE:
        it = reste.pop(0)
        if _affaire_complete(it, tete):
            reportees.append(it)
        elif reportees and not (date_de(it) == jour and (it.get("note") or 0) >= NOTE_FRANCE):
            reste.insert(0, it)
            break
        else:
            tete.append(it)
    suite = tete + reportees + reste
    rang = {id(it): i for i, it in enumerate(ordre)}      # parmi les cinq choisies, la plus importante reste devant
    return sorted(suite[:PLACE_FRANCE], key=lambda it: rang[id(it)]) + suite[PLACE_FRANCE:]


def tete_du_jour(donnees: dict, nb: int = NB_UNE) -> list[dict]:
    """Les premières nouvelles de TOUS les écrans : la une (une.py), la même pour l'accueil, L'actualité, « On rembobine », les réseaux, le Reel et la lettre
    (1er janvier 2027). S'il manque des cartes, les plus importantes du jour la complètent."""
    import une
    ordre = list({it["id"]: it for it in une.la_une(donnees) + les_du_jour(donnees)[0] if it.get("liens") or edition_de(it)}.values())
    jour = donnees.get("genere_le")
    return varier(place_france(sans_repetition(ordre), jour), jour)[:nb]


def semaine_affichee(donnees: dict) -> tuple[list[dict], set[str], set[str]]:
    """L'ordre unique du fil et de « On rembobine » (25 décembre 2026 : la 2e actualité de l'accueil manquait dans « On rembobine », chaque écran
    faisant son propre tri) : la tête du jour, le reste des « 9 du jour », puis les autres par importance. Renvoie (fiches, identifiants de la
    tête, identifiants des répétitions) : dans une même journée, une fiche qui redit l'histoire d'une fiche mieux classée passe en dernier."""
    tete = tete_du_jour(donnees)
    premiers = tete + [it for it in les_du_jour(donnees)[0] if it not in tete]
    rang = {it["id"]: n for n, it in enumerate(premiers)}
    ordre = sorted(la_semaine(donnees), key=lambda it: rang.get(it["id"], len(rang)))
    par_jour: dict[str, list[dict]] = {}
    for it in ordre:
        par_jour.setdefault(date_de(it) or donnees["genere_le"], []).append(it)
    uniques = {it["id"] for items in par_jour.values() for it in sans_repetition(items)}
    redites = {it["id"] for it in ordre} - uniques
    ordre = sorted(ordre, key=lambda it: it["id"] in redites)
    files = {j: iter(varier_fil([it for it in ordre if (date_de(it) or donnees["genere_le"]) == j], {it["id"] for it in tete})) for j in par_jour}
    return [next(files[date_de(it) or donnees["genere_le"]]) for it in ordre], {it["id"] for it in tete}, redites


def de_la_semaine(donnees: dict, nb: int = NB_TOP, exclure: set | None = None) -> list[dict]:
    """Les `nb` plus importantes des JOURS_SEMAINE derniers jours (fenêtre glissante : aujourd'hui et les 6 jours
    précédents), sans celles déjà montrées dans le bloc du jour. Vide s'il en reste moins de MIN_SEMAINE."""
    exclure = exclure or set()
    semaine = []
    for it in _eligibles(donnees):
        ecart = _ecart_jours(donnees, it)
        if it["id"] not in exclure and ecart is not None and 0 <= ecart < JOURS_SEMAINE:
            semaine.append(it)
    return _classees(semaine, donnees["genere_le"])[:nb] if len(semaine) >= MIN_SEMAINE else []


NB_PAGE = 20                     # cartes visibles dans la liste des 7 jours ; le bouton « Voir les suivantes » en ajoute autant
JOUR_LISTE = "liste"             # valeur passée à carte() pour une liste à plat : la date de chaque actualité est toujours rappelée


def la_semaine(donnees: dict) -> list[dict]:
    """Toutes les actualités des JOURS_SEMAINE derniers jours (aujourd'hui compris), de la plus à la moins importante.
    L'importance seule compte ici (pas de bonus de nouveauté : c'est l'onglet « Aujourd'hui » qui met les nouveautés en avant)."""
    out = []
    for it in actualites_uniques(donnees):
        ecart = _ecart_jours(donnees, it)
        if ecart is None or ecart < JOURS_SEMAINE:
            out.append(it)
    return _classees(out, donnees["genere_le"])


ORDRE_STATUT = {"traite": 0, "prevu": 1, "file": 2, "deja": 3}


def texte_compteur(total: int, avec: int) -> str:
    """Compteur sans ambiguïté : le total, puis combien sont sur Scénario."""
    return f"{total} actualité{'s' if total > 1 else ''}, dont {avec} sur Scénario"


JOURS_FRAIS = 3          # aujourd'hui, hier, avant-hier : au-delà, les jours passent sous « Plus ancien » (replié)


def bloc_jour(date: str, items: list[dict], cart, aujourdhui: dt.date, tri=None, classe: str = "nw-liste") -> str:
    """Un jour de la liste : intertitre (« Aujourd'hui », « Hier », « mercredi 9 décembre 2026 ») et ses cartes ; au-delà de MAX_PAR_JOUR, le reste est replié."""
    items = sorted(items, key=lambda x: x.get("recent") or "", reverse=True)          # la plus récente d'abord…
    items.sort(key=tri or (lambda x: -(x.get("note") or 0)))                           # …puis par importance (tri stable)
    try:
        etiquette = etiquette_jour(date_iso(date), aujourdhui)
    except (ValueError, TypeError):
        etiquette = date
    titre_jour = f'<h4 class="actu-jour-t">{e(etiquette)}<span class="n">{len(items)}</span></h4>'
    corps = f'<div class="{classe}">' + "".join(cart(it, jour=date) for it in items[:MAX_PAR_JOUR]) + "</div>"
    plus = items[MAX_PAR_JOUR:]
    if plus:
        n = len(plus)
        corps += (f'<details class="nw-reste"><summary>{"Voir les " + str(n) + " autres actualités" if n > 1 else "Voir l’autre actualité"}'
                  f'</summary><div class="{classe}">' + "".join(cart(it, jour=date) for it in plus) + "</div></details>")
    return f'<div class="actu-jour" data-jour="{e(date)}">{titre_jour}{corps}</div>'


def jours_html(items: list[dict], cart, jour_defaut: str, aujourdhui: dt.date, tri=None, classe: str = "nw-liste") -> str:
    """Les actualités groupées par date réelle, du plus récent au plus ancien. Les jours de plus de JOURS_FRAIS jours sont réunis
    sous un seul bloc replié « Plus ancien » : la page reste celle du jour, sans perdre la mémoire des derniers jours."""
    groupes: dict[str, list[dict]] = {}
    for it in items:                                  # par date réelle de l'actualité, pas par jour de passage de la veille
        groupes.setdefault(date_de(it, jour_defaut), []).append(it)
    frais, anciens, n_anciens = [], [], 0
    for date in sorted(groupes, reverse=True):
        try:
            age = (aujourdhui - date_iso(date)).days
        except (ValueError, TypeError):
            age = 0
        bloc = bloc_jour(date, groupes[date], cart, aujourdhui, tri, classe)
        if age >= JOURS_FRAIS:
            anciens.append(bloc)
            n_anciens += len(groupes[date])
        else:
            frais.append(bloc)
    sortie = "".join(frais)
    if anciens:
        sortie += (f'<details class="nw-ancien"><summary>Plus ancien <span class="n">{n_anciens}</span></summary>' + "".join(anciens) + "</details>")
    return sortie


def titre_section(texte: str, n: int, ident: str) -> str:
    return f'<h3 class="actu-sec-t" id="{ident}">{e(texte)} <span class="n">{n}</span></h3>'


REGLE_CLASSEMENT = "Classées de la plus à la moins importante, selon la note d'importance de Scénario et le nombre de médias qui en parlent."


def periode_semaine(aujourdhui: dt.date) -> str:
    """« du 6 au 12 décembre » : la fenêtre glissante de JOURS_SEMAINE jours qui se termine aujourd'hui."""
    debut = aujourdhui - dt.timedelta(days=JOURS_SEMAINE - 1)
    if debut.month == aujourdhui.month:
        return f"du {debut.day} au {aujourdhui.day} {MOIS[aujourdhui.month - 1]}"
    return f"du {debut.day} {MOIS[debut.month - 1]} au {aujourdhui.day} {MOIS[aujourdhui.month - 1]}"


def rendre_contenu(donnees: dict, histo_themes: dict | None = None, registre_themes: dict | None = None) -> str:
    aujourdhui = date_iso(donnees["genere_le"])
    unique = actualites_uniques(donnees)
    analyse_themes = themes.analyse(histo_themes or {"jours": themes.compter(unique, donnees["genere_le"])}, donnees["genere_le"])
    jours = sorted(donnees["jours"], reverse=True)
    sources = donnees.get("sources") or {}
    passage_de = {it["id"]: j for j, items in donnees["jours"].items() for it in items}      # jour de la veille où chaque actualité est apparue
    dernier = donnees["genere_le"]
    nb_nouvelles = len({i for i, j in passage_de.items() if j == dernier})

    rangs_suite = _rangs_suite(donnees)

    def cart(it, **kw):
        return carte(it, aujourdhui, passage=passage_de.get(it["id"], ""), dernier=dernier, suite=jour_de_suite(it, rangs_suite), **kw)

    top, avec_veille = les_du_jour(donnees)
    ids_top = {it["id"] for it in top}
    semaine = la_semaine(donnees)
    avec_sc = [it for it in semaine if verdict(it, aujourdhui)["etat"] not in SANS_SCENARIO]
    total, avec = len(semaine), len(avec_sc)
    presents = {it["domaine"] for it in semaine} | {"international"}
    onglets = bool(top and semaine)          # sans « du jour » (jour trop pauvre), la liste des 7 jours est seule : pas d'onglets

    puces = '<button type="button" class="puce" data-dom="tous" aria-pressed="true">Tout</button>' \
            '<button type="button" class="puce-new" id="f-nouv" aria-pressed="false" hidden>Nouveautés <span class="n"></span></button>' \
            '<button type="button" class="puce" data-dom="france" aria-pressed="false">France</button>' + "".join(
        f'<button type="button" class="puce" data-dom="{k}" aria-pressed="false">{e(DOMAINES[k])}</button>'
        for k in ORDRE_DOMAINES if k in presents)
    h = [f'<main id="contenu" data-dernier="{e(dernier)}">',
         '<section class="hero actu-hero"><div class="wrap">',
         f'<p class="actu-label"><time datetime="{e(donnees["genere_le"])}">{e(jour_complet(aujourdhui).replace(f" {aujourdhui.year}", ""))}</time> · '
         f'{e(f"{int(sources.get("articles_lus") or 0):,}".replace(",", "\u00a0"))}\u00a0articles lus</p>',
         "<h1>L'actualité par Scénario</h1>",
         '<p class="actu-sous"><span>Ce qui s’est passé est écrit.</span> <span>Ce qui suit ne l’est pas.</span></p>',
         '<p class="lect-zone"><button type="button" class="lect-ouvrir" id="lect-ouvrir" aria-haspopup="dialog" hidden>'
         '<svg class="lect-ico" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M11 6v12L2.5 12zM21.5 6v12L13 12z"/></svg>On rembobine</button>'
         '<span class="lect-aide" id="lect-aide" hidden>Les temps forts de l’actualité.</span></p>',
         "</div></section>"]
    h.append('<div class="wrap th-actif-zone"><p class="th-actif" id="th-actif" role="status" tabindex="-1" hidden>Vous ne voyez que le thème : <strong></strong>'
             '<button type="button" id="th-reset">Tout afficher ✕</button></p></div>')

    niveaux = [niveau_importance(it) for it in semaine]
    imp_btn = "".join(
        f'<button type="button" class="imp-b" data-imp="{v}" aria-pressed="{"true" if v == 1 else "false"}">{libelle}'
        f'<span class="n">{sum(1 for x in niveaux if x >= v)}</span></button>' for v, libelle in FILTRES_IMPORTANCE)
    init_sem = texte_compteur(total, avec)
    init_jour = f"{len(top)} actualité{'s' if len(top) > 1 else ''} du jour"
    barre = ['<section class="actu-barre" id="actu-vues"><div class="wrap">']
    if onglets:
        barre.append('<div class="onglets" role="tablist" aria-label="Période affichée">'
                     f'<button type="button" role="tab" class="onglet" id="tab-jour" aria-controls="a-la-une" aria-selected="true" data-vue="jour">Aujourd’hui <span class="n">{len(top)}</span></button>'
                     f'<button type="button" role="tab" class="onglet" id="tab-sem" aria-controls="le-fil" aria-selected="false" data-vue="sem">Les 7 jours <span class="n">{total}</span></button></div>')
    barre.append('<div class="filtres" role="search" aria-label="Filtrer les actualités par domaine et par importance">'
                 f'<div class="puces" role="group" aria-label="Domaine">{puces}</div>'
                 f'<div class="imp-f" role="group" aria-labelledby="t-imp"><span class="imp-l" id="t-imp">Importance</span>{imp_btn}</div>'
                 '<button type="button" class="puce-new puce-sc" id="f-sc" aria-pressed="false">Sur Scénario seulement</button>'
                 f'<p class="compteur" id="compteur" aria-live="polite" data-total="{total}" data-total-jour="{len(top)}" '
                 f'data-init-sem="{e(init_sem)}" data-init-jour="{e(init_jour)}">{e(init_sem if not top else init_jour)}</p></div>')
    barre.append("</div></section>")
    h.append("".join(barre))

    if top:
        quand = jour_complet(aujourdhui).replace(f" {aujourdhui.year}", "")
        h.append('<section class="actu-bloc actu-vue actu-une" id="a-la-une" role="tabpanel" aria-labelledby="t-un"><div class="wrap">'
                 f'<h2 class="actu-label" id="t-un">Les {len(top)} du jour<span class="actu-fen"> · {e(quand)}</span></h2>'
                 f'<p class="actu-regle">{e(REGLE_CLASSEMENT)} Les nouveautés passent avant les sujets déjà vus les jours précédents.'
                 + (" Peu d'actualités ce jour : les plus importantes d'hier complètent la liste, avec leur date." if avec_veille else "")
                 + "</p>"
                 + cart(top[0], une=True, rang=1, jour=dernier if avec_veille else "")
                 + ('<div class="nw-grille nw-top">' + "".join(cart(it, rang=n, jour=dernier if avec_veille else "") for n, it in enumerate(top[1:], 2)) + "</div>" if len(top) > 1 else "")
                 + '<p class="actu-vide" id="filtre-vide-jour" hidden>Aucune actualité du jour pour ce filtre.</p>'
                 + "</div></section>")
    h.append('<section class="actu-bloc actu-vue" id="le-fil" role="tabpanel" aria-labelledby="t-fil"><div class="wrap">'
             # anciennes adresses de la page : elles arrivent ici, au début de la liste
             '<span class="alias" id="sur-scenario"></span><span class="alias" id="le-reste"></span><span class="alias" id="a-la-semaine"></span>'
             f'<h2 class="actu-label" id="t-fil">Les {JOURS_SEMAINE} derniers jours<span class="actu-fen"> · {e(periode_semaine(aujourdhui))}</span></h2>'
             f'<p class="actu-regle">Toutes les actualités de la semaine. {e(REGLE_CLASSEMENT)}</p>')
    if not total:
        h.append('<p class="actu-vide">Aucune actualité pour le moment.</p>')
    else:
        h.append('<div class="nw-liste" id="liste-semaine">'
                 + "".join(cart(it, jour=JOUR_LISTE, ancre=it["id"] not in ids_top) for it in semaine) + "</div>")
    h.append('<p class="actu-vide" id="filtre-vide" hidden>Aucune actualité pour ce filtre.</p>')
    h.append(f'<p class="voir-plus-z"><button type="button" class="voir-plus" id="voir-plus" data-pas="{NB_PAGE}" hidden></button></p>')
    h.append("</div></section>")
    h.append(themes.bloc_html(analyse_themes, actualites_uniques(donnees), lambda it: it.get("titre_fr") or it["titre"], registre_themes, ids_top))
    h.append("</main>")
    if onglets:
        h.append('<noscript><style>.onglets{ display:none; }</style></noscript>')
    h.append(JS_FILTRE)
    h.append(JS_HAUT)
    h.append(JS_PARTAGE)
    h.append(climat_pour_lecteur(donnees=donnees))
    h.append(js_lecteur())
    h.append(JS_CADRAGE)
    return "\n".join(x for x in h if x)


# ---------------------------------------------------------------- fil simple (21 décembre 2026)
# Page « L'actualité » réduite à un fil, comme Google Actualités : les jours du plus récent au plus ancien, chacun avec sa météo,
# et dans chaque jour les actualités de la plus à la moins importante. Toucher une carte ouvre l'article du média.
# Plus d'onglets, de filtres ni de lecteur « On rembobine » sur cette page.

FIL_PAS = 10          # nouvelles montrées par jour ; la suite sur demande


def edition_de(it: dict) -> str:
    """Page de l'édition qui a traité le sujet (« archives/AAAA-MM-JJ.html »), ou "" s'il n'y en a pas."""
    c = it.get("couverture") or {}
    d = c.get("date") or ""
    return f"archives/{d}.html" if c.get("etat") in ("traite", "deja") and re.match(r"^\d{4}-\d{2}-\d{2}$", d) else ""


def titre_sans_piege(titre: str) -> str:
    """« Alerte cyclonique levée en Polynésie face à Zita » se lit comme une alerte : la bonne nouvelle passe en premier
    (« Fin de l'alerte cyclonique en Polynésie »)."""
    m = re.match(r"(Alerte|Vigilance)((?: [\w-]+){0,2}) levée\b(.*)", titre or "")
    if not m:
        return titre
    return f"Fin de {'l’alerte' if m[1] == 'Alerte' else 'la vigilance'}{m[2]}{re.sub(r' (?:face à|malgré|après) .*', '', m[3])}"


ABONNES = '<span class="fl-abo">Article parfois réservé aux abonnés</span>'
PLUS = '<span class="fl-ch" aria-hidden="true"></span>'        # « + » ou « − », dessiné par la feuille de style
RUBRIQUES = (("france", "France"), ("monde", "Monde"), ("politique-institutions", "Politique"), ("economie-entreprises", "Économie"), ("societe", "Société"),
             ("sciences-environnement", "Sciences"), ("tech-numerique", "Tech"), ("culture-divertissement", "Culture"), ("sport", "Sport"))


@functools.lru_cache(maxsize=None)
def lire_edition(date: str, racine: Path | None = None) -> dict | None:
    """Titre, question et réponse d'une édition publiée. La réponse n'existe jamais sans sa question."""
    import build_html
    try:
        page = ((racine or ROOT) / "archives" / f"{date_iso(date).isoformat()}.html").read_text(encoding="utf-8")
        titre = html.unescape(re.sub(r"<.*?>", "", re.search(r"<h1>(.*?)</h1>", page[page.index('id="contexte"'):], re.S)[1])).strip()
    except (OSError, ValueError, TypeError):
        return None
    question, reponse = build_html.extract_problematique(page), build_html.extract_reponse(page)
    return {"titre": titre, "question": question if question and reponse else "", "reponse": reponse if question else None}


def derniere_edition(jour: str = "", racine: Path | None = None) -> str:
    """Date de la dernière édition publiée, au plus tard `jour`."""
    dates = [f.stem for f in ((racine or ROOT) / "archives").glob("????-??-??.html")]
    return max((d for d in dates if not jour or d <= jour), default="")


def boite_scenario(date: str, prefixe: str = "", liee: bool = False, racine: Path | None = None) -> str:
    """L'encadré « Notre scénario du… » : titre, question, réponse. `liee` : il porte sur la nouvelle qui le précède. "" si l'édition manque."""
    x = lire_edition(date, racine)
    if not x:
        return ""
    r = x["reponse"]
    return (f'<a class="ap" href="{prefixe}archives/{e(date)}.html"><span class="ap-l">{"Et après\u00a0? " if liee else ""}Notre scénario du {e(date_sans_annee(date))}</span>'
            f'<b>{typo(x["titre"])}</b>'
            + (f'<span class="ap-q">{typo(x["question"])}</span><span class="ap-r">Notre réponse\u00a0: <i>{e(r["mot"])}, à {r["pct"]}\u00a0%</i></span>' if r else "") + "</a>")


def scenario_du_jour(date: str) -> str:
    """À côté du fil (dessous sur téléphone) : la dernière édition, sa question et sa réponse dessinée, comme sur l'accueil."""
    x = lire_edition(date) if date else None
    if not x:
        return '<a class="suite" href="archives.html">Lire les scénarios</a>'
    import build_html
    r, lien, mots = x["reponse"], f"archives/{e(date)}.html", build_html.mots_entiers
    return (f'<h2>Notre scénario du {e(date_sans_annee(date))}</h2><h3 class="ff-t"><a href="{lien}">{mots(typo(x["titre"]))}</a></h3>'
            + (f'<p>{mots(typo(x["question"]))}</p>{build_html.eventail(r)}' if r else "") + f'<a class="suite" href="{lien}">Lire le scénario</a>')


def langue_source(source: str, avant: str) -> str:
    """« en anglais » après le nom d'un média qui n'est pas en français (rien si son nom le dit déjà)."""
    return "" if est_francophone(source) or "anglais" in source else avant + "en anglais"


def aussi_sur(liens: list[dict]) -> str:
    """Les autres médias : en français d'abord, puis en anglais."""
    tries = sorted(liens, key=payant)
    noms = lambda fr: ", ".join(f'<a href="{e(l["url"])}" target="_blank" rel="noopener noreferrer">{e(l["source"])}</a>'
                                for l in tries if l.get("source") and est_francophone(l["source"]) == fr)
    fr, en = noms(True), noms(False)
    if not fr and not en:
        return ""
    return ('<p class="fl-aussi">' + (f"Aussi\u00a0: {fr}" if fr else "") + ((("\u00a0; " if fr else "Aussi, ") + f"en anglais\u00a0: {en}") if en else "") + "</p>")


def points_de(it: dict) -> str:
    """Les faits apportés par les autres nouvelles réunies sous cette fiche (nouvelles_reunies.py), sous le résumé."""
    lignes = "".join(f"<li>{typo(guillemets(p))}</li>" for p in it.get("points") or [])
    return f'<ul class="fl-points">{lignes}</ul>' if lignes else ""


def carte_fil(it: dict, aujourdhui: dt.date, grande: bool = False, haut: bool = False, notre: dict | None = None) -> str:
    """Une carte du fil : photo, titre, média. Elle se déplie : résumé, scénario lié, article à lire. Sans résumé, elle mène
    à l'article ; sans article, à l'édition de Scénario qui a traité le sujet ; sinon pas de carte."""
    import build_html
    vus, uniques = set(), []
    for l in it.get("liens") or []:
        if isinstance(l, dict) and l.get("url") and l.get("source") not in vus:
            vus.add(l.get("source"))
            uniques.append(l)
    if not uniques:
        if not edition_de(it):
            return ""
        uniques = [{"url": edition_de(it), "source": "Scénario", "interne": True}]
    l = lien_principal(uniques)
    titre, source, c = it.get("titre_fr") or it["titre"], l.get("source") or "le site du média", verdict(it, aujourdhui)
    theme = f' data-theme="{themes.slug(it["theme"])}"' if it.get("theme") else ""
    autres = len(uniques) - 1
    hier = " · Hier" if haut and date_de(it) == (aujourdhui - dt.timedelta(days=1)).isoformat() else ""      # en tête de la page, mais parue la veille
    fig = photo(it, c, alt=titre)
    # Sans photo, le titre reste seul ; une photo qui ne se charge pas disparaît avec sa légende.
    fig = "" if "<img" not in fig else re.sub(r'onerror="[^"]*"', 'onerror="this.parentNode.remove()"', re.sub(r'<span class="nw-repli".*?</span>', "", fig, flags=re.S))
    deplie = bool(it.get("en_clair")) and not l.get("interne")
    ligne = (f'<p class="fl-src"><b>{e(source)}</b>' + (f'<span class="fl-plus"> et {autres}\u00a0autre{"s" if autres > 1 else ""}</span>' if autres else ""))
    # Notre décryptage du même sujet, comme sur l'accueil (propriétaire, 1er janvier 2027 : « quand je clique je ne tombe pas sur mon décryptage »)
    # et avec le fond doré de nos décryptages, même quand il a paru un autre jour (« pas en fond marron, pourquoi ? »).
    decryptage = f'<span class="fl-nos"><a class="suite fl-dec" href="{e(notre["chemin"])}">Lire le décryptage</a>{lien_chrono(notre)}</span>' if notre and deplie else ""
    texte = lambda fin: f'{fig}<div class="fl-txt"><p class="fl-tag">{e(nom_domaine(it))}{hier}</p><h3 class="fl-t">{build_html.mots_entiers(typo(guillemets(titre)))}</h3>{ligne}{fin}</p>{decryptage}</div>'
    tete = (f'<article class="fl{" fl-grande" if grande else ""}{" fl-notre" if decryptage else ""}" id="n-{e(it["id"])}" data-date="{e(date_de(it))}"{theme}{" data-haut" if haut else ""} '
            f'data-rub="{"france" if zone_de(it) == "france" else "monde"} {e(it["domaine"])}">')
    if l.get("interne"):
        return f'{tete}<a class="fl-a" href="{e(l["url"])}" aria-label="{e(titre)}, l’édition de Scénario">{texte("")}</a></article>'
    if not deplie:
        return (f'{tete}<a class="fl-a" href="{e(l["url"])}" target="_blank" rel="noopener noreferrer" aria-label="{e(titre)}, sur {e(source)} (nouvel onglet)">'
                + texte(langue_source(source, " · ") + (" · parfois réservé aux abonnés" if payant(l) else "")) + "</a></article>")
    scenario = boite_scenario(c["date"], liee=True) if c["etat"] in ("traite", "deja", "ancien") and c.get("date") else ""
    return (f'{tete}<details><summary class="fl-a">{texte(PLUS)}</summary><div class="fl-d"><p class="fl-res">{typo(it["en_clair"])}</p>{points_de(it)}{scenario}'
            f'<p class="fl-lire"><a href="{e(l["url"])}" target="_blank" rel="noopener noreferrer" aria-label="Lire sur {e(source)}{langue_source(source, ", ")} (nouvel onglet)">Lire sur {e(source)}{langue_source(source, ", ")}</a>{ABONNES if payant(l) else ""}</p>'
            + aussi_sur([x for x in uniques if x is not l])
            + "</div></details></article>")


def entete_jour(jour: str, histo: dict) -> str:
    d = date_iso(jour)
    k = (histo.get("jours") or {}).get(jour)
    meteo = ""
    if k and k.get("score") is not None:
        import climat_page
        ico, titre, _ = climat.meteo(k["score"])
        meteo = f'<a class="fl-meteo" href="climat.html"><span aria-hidden="true">{climat_page.dessin_temps(ico)}</span>{e(titre)}</a>'
    return f'<h2 class="fl-jour"><span class="fl-jour-d">{e(jour_long(d)[0].upper() + jour_long(d)[1:])}</span>{meteo}</h2>'


def lien_chrono(d: dict) -> str:
    """« 30 secondes chrono », quand la page du décryptage a ses cartes."""
    try:
        a_ses_cartes = 'id="chrono"' in (ROOT / d["chemin"]).read_text(encoding="utf-8")
    except OSError:
        return ""
    return f'<a class="fl-chrono" href="{e(d["chemin"])}#30-secondes">30 secondes chrono</a>' if a_ses_cartes else ""


def carte_maison(d: dict) -> str:
    """L'article de Scénario dans le fil : fond teinté, grande photo et chapeau, haut dans sa journée (propriétaire, 24 et 28 décembre 2026)."""
    import build_html
    theme = f' data-theme="{themes.slug(d["theme"])}"' if d.get("theme") else ""
    rub = next((s for s, nom in DOMAINES.items() if d.get("domaine") in (s, nom)), "monde" if d.get("domaine") == "International" else "")
    try:
        texte = (ROOT / d["chemin"]).read_text(encoding="utf-8")
    except OSError:
        texte = ""
    duree = re.search(r"\d+ min de lecture", texte)
    droite = lien_chrono(d) or (duree[0] if duree else "")
    domaine = DOMAINES.get(d.get("domaine"), d.get("domaine") or "")
    return (f'<article class="fl fl-maison" id="n-dc-{e(d["nom"])}" data-date="{e(d["jour"])}"{theme} data-rub="{rub}">'
            f'<div class="fl-a"><figure class="nw-fig"><img src="{e(d["image"])}" alt="{e(d["titre"])}" loading="lazy" decoding="async">'
            f'<figcaption>Photo&nbsp;: {e(d["credit"])} / Pexels</figcaption></figure>'
            f'<div class="fl-txt"><p class="fl-tag">Notre décryptage{" · " + e(domaine) if domaine else ""}</p><h3 class="fl-t"><a href="{e(d["chemin"])}">{build_html.mots_entiers(typo(guillemets(d["titre"])))}</a></h3>'
            f'<p class="fl-chapo">{typo(d["chapeau"])}</p><p class="fl-src"><span class="suite">Lire le décryptage</span>{droite}</p></div></div></article>')


def carte_maison_lecteur(d: dict) -> str:
    """Le même article dans « On rembobine », après la première actualité de sa journée (demande du propriétaire, 25 décembre 2026)."""
    titre = guillemets(d["titre"])
    return (f'<article class="nw avec-photo" data-maison="1" data-imp="0" data-id="dc-{e(d["nom"])}" data-date="{e(d["jour"])}" data-poids="100">'
            f'<figure class="nw-fig"><img src="{e(d["image"])}" alt="{e(d["titre"])}" loading="lazy" decoding="async"><figcaption>Photo&nbsp;: {e(d["credit"])} / Pexels</figcaption></figure>'
            f'<div class="nw-meta"><span class="nw-tag">Décryptage · Scénario</span></div><h3 class="nw-titre">{typo(titre)}</h3><p class="nw-resume">{typo(d["chapeau"])}</p>'
            f'<div class="nw-pied2"><div class="nw-src"><a class="nw-src-a" href="{e(d["chemin"])}">{ICONE_LIEN}<b>Lire notre article</b></a></div>'
            f'<button type="button" class="nw-part" data-url="{e(d["chemin"])}" data-titre="{e(titre)}" aria-label="Partager : {e(titre)}">{ICONE_PARTAGE}<span class="nw-part-t">Partager</span></button></div></article>')


def choix_rubrique(presentes: set[str]) -> str:
    """La liste des rubriques qui ont au moins une nouvelle. Affichée par le script, qui fait le tri."""
    options = "".join(f'<option value="{k}">{nom}</option>' for k, nom in RUBRIQUES if k in presentes)
    return ('<label class="fil-rub" hidden><select id="fil-rub" aria-label="Choisir une rubrique">'
            f'<option value="">Tous les sujets</option>{options}</select></label>')


def rendre_fil(donnees: dict, histo_climat: dict | None = None) -> str:
    aujourdhui = date_iso(donnees["genere_le"])
    histo = histo_climat if histo_climat is not None else climat.charger()
    par_jour: dict[str, list[dict]] = {}
    ordre, tete, _ = semaine_affichee(donnees)         # même ordre que l'accueil et « On rembobine »
    import une                                         # en haut, sans rien ouvrir, même datées d'hier : la une, puis ce que les réseaux ont reçu aujourd'hui
    envoyees, jour_meme = une.envoyees(donnees), donnees["genere_le"]
    haut = {it["id"] for it in ordre if it["id"] in tete | envoyees or it.get("choisie") and date_de(it) == jour_meme}
    for it in sorted(ordre, key=lambda it: 0 if it["id"] in tete or it.get("choisie") else 1 if it["id"] in envoyees else 2):
        par_jour.setdefault(jour_meme if it["id"] in haut else date_de(it) or jour_meme, []).append(it)
    h, toutes = [], [dict(it, date=date_de(it) or j) for j, l in donnees["jours"].items() for it in l]
    import build_html
    articles = decryptage_publication.index()
    avant = une.anciennes_adresses(donnees)
    adresses = lambda it, carte: carte.replace("</article>", "".join(f'<span id="n-{e(i)}"></span>' for i in avant.get(it["id"], [])) + "</article>")    # noqa: E731
    for jour in sorted(par_jour, reverse=True):
        trouves = {it["id"]: decryptage_publication.article_du_sujet(dict(it, date=date_de(it) or jour), articles) for it in par_jour[jour]}
        notre = lambda it: d if (d := trouves[it["id"]]) and d["jour"] != jour else None      # celui du jour a déjà sa propre carte dans cette journée
        cartes = [adresses(it, c) for it, c in ((it, carte_fil(it, aujourdhui, grande=(k == 0), haut=it["id"] in haut, notre=notre(it))) for k, it in enumerate(par_jour[jour])) if c]
        if cartes:
            for d in (d for d in articles if d["jour"] == jour):      # à sa place, selon son importance
                rang = decryptage_publication.place(d, par_jour[jour], toutes)                # au plus tard après les cinq premières : jamais replié
                cartes.insert(min(rang, PLACE_FRANCE), carte_maison(d))
            if not h:                                       # téléphone : sous la nouvelle principale, comme sur l'accueil ; ordinateur : colonne de droite
                cartes.insert(1, build_html.jeux())
            h.append(f'<section class="fl-j" data-jour="{e(jour)}">' + entete_jour(jour, histo) + "".join(cartes) + "</section>")
    presentes = {r for x in re.findall(r' data-rub="([^"]*)"', "".join(h)) for r in x.split()}
    h.insert(0, '<main id="contenu" class="fil"><section class="hero actu-hero"><div class="wrap"><div class="fil-tete"><h1>L\'actualité</h1>'
             + choix_rubrique(presentes) + '</div></div></section>\n'
             '<div class="wrap fil-z"><p class="fil-theme" id="fil-theme" hidden>Thème : <strong></strong> <a href="actualite.html">Tout afficher</a></p><div class="fil-liste">')
    h.append('</div><aside class="fil-fin">' + scenario_du_jour(derniere_edition(donnees["genere_le"][:10])) + build_html.jeux() + "</aside></div></main>")
    h.append(source_rembobine(donnees))
    h.append(climat_pour_lecteur(donnees=donnees))
    h.append(JS_FIL)
    h.append(js_lecteur())
    h.append(JS_CADRAGE)
    return "\n".join(x for x in h if x)


REMBOBINE_PAR_JOUR = 20        # comme MAX_JOUR du lecteur


def fiches_affichees(donnees: dict) -> list[dict]:
    """Les nouvelles montrées sur la page et dans « On rembobine », dans l'ordre de l'accueil, sans les redites."""
    par_jour, retenues = {}, []
    ordre, _, redites = semaine_affichee(donnees)     # même ordre que l'accueil et le fil ; le lecteur n'en lit pas plus de 20 par jour
    for it in ordre:
        j = date_de(it)
        if it["id"] not in redites and it.get("en_clair") and par_jour.get(j, 0) < REMBOBINE_PAR_JOUR:
            par_jour[j] = par_jour.get(j, 0) + 1
            retenues.append(it)
    return retenues


def source_rembobine(donnees: dict) -> str:
    """Cartes complètes (avec résumé) que lit « On rembobine », rangées dans un <template> : invisibles sur la page,
    sans ancre (les liens #n-… arrivent sur le fil), le lecteur les clone à l'ouverture."""
    aujourdhui = date_iso(donnees["genere_le"])
    passage_de = {it["id"]: j for j, items in donnees["jours"].items() for it in items}
    rangs = _rangs_suite(donnees)
    retenues, (_, tete, _) = fiches_affichees(donnees), semaine_affichee(donnees)
    maison: dict[str, list[dict]] = {}
    for d in decryptage_publication.index():
        maison.setdefault(d["jour"], []).append(d)
    cartes = ""
    for it in retenues:
        cartes += carte(it, aujourdhui, jour=JOUR_LISTE, passage=passage_de.get(it["id"], ""), dernier=donnees["genere_le"],
                        ancre=False, suite=jour_de_suite(it, rangs)).replace("<article ", '<article data-tete="1" ' if it["id"] in tete else "<article ", 1)
        cartes += "".join(map(carte_maison_lecteur, maison.pop(date_de(it), [])))
    return f'<template id="liste-semaine">{cartes}</template>' if cartes else ""


JS_FIL = """<script>
(function () {
  // Une photo trop petite pour la tête du jour reste une vignette, jamais étirée.
  Array.prototype.forEach.call(document.querySelectorAll('.fl-grande .nw-fig img'), function (i) {
    function voir() { if (i.naturalWidth && i.naturalWidth < i.clientWidth * .9) i.parentNode.classList.add('petite'); }
    if (i.complete) voir(); else i.addEventListener('load', voir);
  });
  // Le fil : 10 nouvelles par jour, la suite sur demande ; les jours passés sont repliés. Sans JavaScript, tout est visible.
  var PAS = %d, choix = document.getElementById('fil-rub'), rub = '', th = (/[?&]theme=([a-z0-9-]+)/.exec(location.search) || [])[1] || '';
  var jours = Array.prototype.map.call(document.querySelectorAll('.fl-j'), function (s, k) {
    var j = { s: s, ouvert: !k, tout: false, cartes: Array.prototype.slice.call(s.querySelectorAll('.fl')) }, h = s.querySelector('.fl-jour');
    if (k) {                                      // le titre du jour devient un bouton
      var nom = h.querySelector('.fl-jour-d').textContent;
      h.innerHTML = '<button type="button" class="fl-jour-b"><span class="fl-jour-d"></span><span class="fl-nb"></span><span class="fl-ch" aria-hidden="true"></span></button>';
      h.querySelector('.fl-jour-d').textContent = k === 1 ? 'Hier, ' + nom.split(' ').slice(1).join(' ') : nom;
      j.b = h.firstChild;
      j.b.addEventListener('click', function () { j.ouvert = !j.ouvert; if (!j.ouvert) j.tout = false; rendre(); });
    }
    j.p = document.createElement('button'); j.p.type = 'button'; j.p.className = 'fl-suite';
    j.p.addEventListener('click', function () {
      var v = visibles(j)[pas(visibles(j))]; j.tout = true; rendre();
      var f = v && v.querySelector('summary,a'); if (f) f.focus({ preventScroll: true });
    });
    s.appendChild(j.p);
    return j;
  });
  function pas(v) { return Math.max(PAS, v.filter(function (c) { return c.hasAttribute('data-haut'); }).length); }      // la une et les nouvelles envoyées sur les réseaux restent visibles
  function garde(c) { return (!rub || (' ' + (c.getAttribute('data-rub') || '') + ' ').indexOf(' ' + rub + ' ') >= 0) && (!th || c.getAttribute('data-theme') === th); }
  function visibles(j) { return j.cartes.filter(garde); }
  function rendre() {
    jours.forEach(function (j) {
      var v = visibles(j), p = pas(v), n = !j.ouvert ? 0 : j.tout || v.length <= p + 2 ? v.length : p;
      j.cartes.forEach(function (c) { var i = v.indexOf(c); c.hidden = i < 0 || i >= n; });
      j.s.hidden = !v.length;
      j.p.hidden = !j.ouvert || n >= v.length;
      j.p.textContent = 'Voir les ' + (v.length - n) + ' autres nouvelles' + (j.b ? ' de ce jour' : ' du jour');
      if (j.b) { j.b.setAttribute('aria-expanded', String(j.ouvert)); j.b.querySelector('.fl-nb').textContent = v.length + (v.length > 1 ? ' nouvelles' : ' nouvelle'); }
    });
  }
  function ouvrirPremier() { if (!jours.some(function (j) { return j.ouvert && visibles(j).length; })) { var p = jours.filter(function (j) { return visibles(j).length; })[0]; if (p) p.ouvert = true; } }
  choix.parentNode.hidden = false; choix.value = '';
  choix.addEventListener('change', function () { rub = choix.value; jours.forEach(function (j, k) { j.ouvert = !k; j.tout = false; }); ouvrirPremier(); rendre(); });
  if (th) { var b = document.getElementById('fil-theme'); b.hidden = false; b.querySelector('strong').textContent = th.replace(/-/g, ' '); ouvrirPremier(); }

  // Une nouvelle à montrer : son jour s'ouvre, elle se déplie, placée en haut de l'écran.
  function detail(id) { var c = id && document.getElementById(id); return c && c.querySelector('details'); }
  function ouverts() { return Array.prototype.map.call(document.querySelectorAll('.fl details[open]'), function (d) { return d.closest('.fl').id; }); }
  function placer(c) { scrollTo({ top: c.getBoundingClientRect().top + scrollY - 12, behavior: 'instant' }); }
  function deplier(ids) {
    ids.forEach(function (id) {
      var c = document.getElementById(id); if (!c) return;
      var j = jours.filter(function (x) { return x.cartes.indexOf(c) >= 0; })[0];
      if (j) { j.ouvert = true; if (visibles(j).indexOf(c) >= pas(visibles(j))) j.tout = true; }
      if (detail(id)) detail(id).open = true;
    });
    rendre();
  }
  function manuel(oui) { if ('scrollRestoration' in history) history.scrollRestoration = oui ? 'manual' : 'auto'; }
  var ici = location.pathname + location.search, etat = history.state && history.state.fil ? history.state : null;
  var ancre = /^#n-/.test(location.hash) ? decodeURIComponent(location.hash.slice(1)) : '', cible = ancre && document.getElementById(ancre);
  if (cible) { cible = cible.closest('.fl') || cible; ancre = cible.id; }          // adresse d'une nouvelle réunie depuis avec une autre
  deplier((etat ? etat.base.concat(etat.fil) : []).concat(cible ? [ancre] : []));
  var base = etat ? etat.base : ouverts();       // nouvelles déjà dépliées à l'arrivée
  if (cible) { manuel(true); placer(cible); addEventListener('load', function () { placer(cible); }, { once: true }); }

  // Bouton « retour » du téléphone : il replie d'abord. Une seule entrée d'historique, quel que soit le nombre de nouvelles dépliées.
  var derniere = ancre;
  document.querySelector('.fil').addEventListener('click', function (x) {
    var c = x.target.closest('.fl'), a = x.target.closest('a[href]'); if (!c) return;
    if (a) {                                      // départ vers une page du site : le retour ramène à cette carte
      if (!a.target) { manuel(true); history.replaceState(history.state, '', ici + '#' + c.id); }
      return;
    }
    if (!x.target.closest('summary')) return;
    setTimeout(function () {
      var f = ouverts().filter(function (id) { return base.indexOf(id) < 0; }), dans = history.state && history.state.fil;
      if (detail(c.id).open) derniere = c.id;
      if (f.length) {
        var e = { fil: f, base: base }, u = ici + '#' + (f.indexOf(derniere) >= 0 ? derniere : f[f.length - 1]);
        if (dans) history.replaceState(e, '', u); else { manuel(true); history.pushState(e, '', u); }
      } else if (dans) history.back();            // tout est replié à la main : l'entrée ajoutée s'en va
    }, 0);
  });
  addEventListener('popstate', function (x) {
    if (x.state && x.state.fil) {                 // « avancer » : on déplie de nouveau
      base = x.state.base; deplier(x.state.fil); derniere = location.hash.slice(1);
      var c = document.getElementById(derniere); if (c) placer(c);
      return;
    }
    var id = location.hash.slice(1);
    if (/^n-/.test(id) && detail(id) && !detail(id).open) { deplier([id]); base = ouverts(); placer(document.getElementById(id)); return; }
    var lue = document.getElementById(derniere), y = lue && lue.getBoundingClientRect().top;
    ouverts().forEach(function (i) { if (base.indexOf(i) < 0) detail(i).open = false; });
    if (lue && y !== null) { if (y < 0) placer(lue); else scrollBy({ top: lue.getBoundingClientRect().top - y, behavior: 'instant' }); }
  });
})();
</script>""" % FIL_PAS




def export_plat(donnees: dict) -> list[dict]:
    """data/actualites.json : un sujet par entrée, du plus récent au plus ancien, champs stables pour tout autre usage."""
    aujourdhui = date_iso(donnees["genere_le"])
    sortie = []
    for j in sorted(donnees["jours"], reverse=True):
        for it in tri_chrono(donnees["jours"][j]):
            c = verdict(it, aujourdhui)
            existe = c["etat"] == "traite"
            ancien = c["etat"] == "ancien"
            entree = {
                "id": it["id"], "titre": it.get("titre_fr") or it["titre"], "titre_presse": it["titre"],
                "domaine": DOMAINES[it["domaine"]], "domaine_slug": it["domaine"], "zone": zone_de(it), "date": it.get("date") or j,
                "resume": it.get("en_clair") or "", "source": ", ".join(it["medias"][:3]),
                "liens": [l["url"] for l in it["liens"]],
                "une": bool(it.get("une")) and j == donnees["genere_le"], "importance": it.get("importance", "normale"), "importance_note": it.get("note") or None,
                "scenario_existe": existe, "scenario_url": f"archives/{c['date']}.html" if existe else None,
                "scenario_statut": STATUTS[c["etat"]], "scenario_date": None if ancien else c.get("date"),
            }
            if it.get("a_lire") and j == donnees["genere_le"]:
                entree["a_lire"] = it["a_lire"]
            if ancien:
                entree["scenario_precedent_url"] = f"archives/{c['date']}.html"
            if it.get("trajectoire_impactee"):
                entree["trajectoire_impactee"] = it["trajectoire_impactee"]
            sortie.append(entree)
    return sortie


def json_ld(donnees: dict) -> str:
    """Liste des actualités les plus importantes (ordre de la page), chacune avec son ancre sur la page : le lecteur arrive sur la carte."""
    items = []
    for n, it in enumerate(tete_du_jour(donnees), 1):
        items.append({"@type": "ListItem", "position": n, "name": it.get("titre_fr") or it["titre"], "url": f"{URL}#n-{it['id']}"})
    page = {"@type": "CollectionPage", "name": "L'actualité — Scénario", "url": URL, "inLanguage": "fr",
            "dateModified": donnees["genere_le"],
            "isPartOf": {"@type": "WebSite", "name": "Scénario", "url": "https://lesscenarios.fr/"},
            "mainEntity": {"@type": "ItemList", "itemListElement": items}}
    fil = {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Accueil", "item": "https://lesscenarios.fr/"},
        {"@type": "ListItem", "position": 2, "name": "L'actualité", "item": URL}]}
    data = {"@context": "https://schema.org", "@graph": [page, fil]}
    return '<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False).replace("</", "<\\/") + "</script>"


JS_HAUT = """<button type="button" class="haut" id="haut" hidden aria-label="Remonter en haut de la page"><svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 19V5M5 12l7-7 7 7"/></svg> Remonter en haut</button>
<script>
(function () {
  var b = document.getElementById('haut'); if (!b) return;
  function maj() { b.hidden = (window.pageYOffset || document.documentElement.scrollTop) < 700; }
  window.addEventListener('scroll', maj, { passive: true }); maj();
  b.addEventListener('click', function () {
    var calme = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    window.scrollTo({ top: 0, behavior: calme ? 'auto' : 'smooth' });
  });
})();
</script>"""

JS_CADRAGE = """<script>
(function () {
  /* Cadrage intelligent : place le point focal de chaque photo (data-fx / data-fy, en %) à l'endroit voulu du cadre
     (--cx / --cy du cadre, en %), sans sortir de l'image. Refait à chaque changement de taille. */
  var imgs = [].slice.call(document.querySelectorAll('.nw-fig img[data-fx]'));
  if (!imgs.length) return;
  function pct(v, defaut) { var n = parseFloat(v); return isNaN(n) ? defaut : n / 100; }
  function cadrer(img) {
    var nw = img.naturalWidth, nh = img.naturalHeight, W = img.clientWidth, H = img.clientHeight;
    if (!nw || !nh || !W || !H) return;
    var cs = getComputedStyle(img.parentNode);
    var tx = pct(cs.getPropertyValue('--cx'), .5), ty = pct(cs.getPropertyValue('--cy'), .4);
    var s = Math.max(W / nw, H / nh), w = nw * s, h = nh * s;
    var x = Math.min(0, Math.max(W - w, tx * W - parseFloat(img.dataset.fx) / 100 * w));
    var y = Math.min(0, Math.max(H - h, ty * H - parseFloat(img.dataset.fy) / 100 * h));
    img.style.objectPosition = x + 'px ' + y + 'px';
  }
  var attente = 0;
  function tout() { cancelAnimationFrame(attente); attente = requestAnimationFrame(function () { imgs.forEach(cadrer); }); }
  imgs.forEach(function (img) { if (img.complete) cadrer(img); else img.addEventListener('load', function () { cadrer(img); }); });
  window.addEventListener('resize', tout);
  if (window.ResizeObserver) { var ro = new ResizeObserver(tout); imgs.forEach(function (img) { ro.observe(img.parentNode); }); }
})();
</script>"""

JS_PARTAGE = """<script>
(function () {
  // Partager : le partage du système sur téléphone, sinon copie du lien de la carte dans le presse-papiers.
  var message = document.createElement('span');
  message.className = 'visually-hidden'; message.setAttribute('role', 'status'); document.body.appendChild(message);
  function dit(bouton, texte) {
    var t = bouton.querySelector('.nw-part-t'), avant = t.getAttribute('data-avant') || t.textContent;
    t.setAttribute('data-avant', avant); t.textContent = texte; bouton.classList.add('fait'); message.textContent = texte;
    setTimeout(function () { t.textContent = avant; bouton.classList.remove('fait'); message.textContent = ''; }, 2200);
  }
  function copier(url, bouton) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(url).then(function () { dit(bouton, 'Lien copié'); }, function () { window.prompt('Copiez ce lien :', url); });
    } else { window.prompt('Copiez ce lien :', url); }
  }
  document.addEventListener('click', function (ev) {
    var b = ev.target.closest ? ev.target.closest('.nw-part') : null;
    if (!b) return;
    var carte = b.closest('article'), url = b.getAttribute('data-url') ? new URL(b.getAttribute('data-url'), location.href).href : location.origin + location.pathname + '#n-' + carte.getAttribute('data-id'), titre = b.getAttribute('data-titre') || document.title;
    if (navigator.share) {
      navigator.share({ title: titre, text: titre, url: url }).catch(function (err) { if (!err || err.name !== 'AbortError') copier(url, b); });
    } else { copier(url, b); }
  });
})();
</script>"""

def climat_pour_lecteur(jours_max: int = 8, donnees: dict | None = None) -> str:
    """Climat des nouvelles des derniers jours, pour la carte « Climat du jour » qui ouvre chaque journée du lecteur « On rembobine ».
    Score, lecture (Prudence…), variation sur 24 h et les trois moteurs du jour. Rien si data/climat.json est absent."""
    jours = (charger_json(climat.FICHIER, {}) or {}).get("jours") or {}
    fiches = {t: it for items in (donnees or {}).get("jours", {}).values() for it in items for t in (it["titre"], it.get("titre_fr"), climat.titre_lisible(it)) if t}
    ico = lambda t, sens: climat.meteo((climat.note_montree(fiches.get(t) or {}, sens) or 5) * 10)[0]      # l'icône de la nouvelle, comme dans le fil
    sortie = {}
    for j in sorted(jours)[-jours_max:]:
        x = jours[j] or {}
        s = x.get("score")
        if not isinstance(s, (int, float)) or isinstance(s, bool):
            continue
        s = round(s)
        cotes = x.get("cotes") or {}
        sortie[j] = {"s": s, "p": climat.raison(x), "e": climat.etiquette(s), "v": x.get("variation"), **{c: [[t, ico(t, c)] for t in cotes[c]] for c in ("off", "on") if cotes.get(c)},
                     "f": [[f["titre"], f.get("sens") or "", ico(f["titre"], f.get("sens"))] for f in (x.get("facteurs") or [])[:3] if isinstance(f, dict) and f.get("titre")]}
    if not sortie:
        return ""
    if donnees:                          # la météo par domaine de la carte du jour (23 décembre 2026)
        import climat_page                # climat_page importe ce module : import au moment de l'appel
        domaines = climat_page.donnees_domaines(donnees)
        for j, fiche in sortie.items():
            d = domaines.get(j)
            if d:
                fiche["d"] = [[nom, x["i"], x["g"], x["t"], *[[[t, ico(t, c)] for _, t in x[c]] for c in ("off", "on")], x["v"]] if x else [nom]
                              for cle in climat_page.tuiles(d) for nom, x in [(dict(climat_page.DOMAINES_METEO)[cle], d.get(cle))]]
    return '<script type="application/json" id="climat-jours">' + json.dumps(sortie, ensure_ascii=False).replace("</", "<\\/") + "</script>"


JS_LECTEUR = """<script>
(function () {
  // Mode lecture : les actualités importantes des 7 jours, une par une, dans l'ordre de la liste (déjà classée par importance).
  var ouvrir = document.getElementById('lect-ouvrir'), aide = document.getElementById('lect-aide'), liste = document.getElementById('liste-semaine');
  if (!liste) return;
  if (!ouvrir) ouvrir = document.createElement('button');      // sans bouton sur la page : ouvert par ?rembobine=1
  if (liste.content) liste = liste.content;          // page « fil » : les cartes du lecteur sont rangées dans un <template>
  var MAX = 120, MIN_JOUR = 10, MAX_JOUR = 20, sens = 0, cartes = [], i = 0, couche = null, avant = null, x0 = null, y0 = null;
  // Dégressif : tout le jour même, puis un seuil d'importance (indice de 0 à 100 : note du modèle × médias) qui monte avec
  // l'ancienneté. Chaque jour garde au moins MIN_JOUR cartes (les plus importantes), même sous le seuil.
  var SEUILS = [5, 5, 10, 15, 15, 20, 20];      // le jour même aussi : un seuil, pour écarter les sujets mineurs (émissions, appels aux dons…)
  function recolter() {
    var tout = Array.prototype.slice.call(liste.querySelectorAll('article.nw')).filter(function (c) { return !!c.querySelector('.nw-resume'); }), r = [];   // jamais une carte sans résumé
    var dates = tout.map(function (c) { return c.getAttribute('data-date') || ''; }).filter(Boolean).sort();
    var ref = Date.parse(dates[dates.length - 1] || '');
    function age(d) { var t = Date.parse(d); return isNaN(t) || isNaN(ref) ? 99 : Math.round((ref - t) / 864e5); }
    function poids(c) { return parseInt(c.getAttribute('data-poids') || '0', 10); }
    // Peu de répétitions : au plus 2 suites (affaires déjà vues les jours précédents) et 2 cartes d'un même thème par jour.
    var suites = {}, themes = {}, parJour = {}, prises = [];
    function prendre(c, toujours) {
      if (prises.indexOf(c) >= 0) return;
      var d = c.getAttribute('data-date') || '', th = d + '|' + (c.getAttribute('data-theme') || '');
      if (!toujours && (parJour[d] || 0) >= MAX_JOUR) return;                 // au plus MAX_JOUR cartes par jour
      if (!toujours && c.querySelector('.nw-suite') && (suites[d] || 0) >= 2) return;
      if (!toujours && c.getAttribute('data-theme') && (themes[th] || 0) >= 2) return;
      if (c.querySelector('.nw-suite')) suites[d] = (suites[d] || 0) + 1;
      if (c.getAttribute('data-theme')) themes[th] = (themes[th] || 0) + 1;
      parJour[d] = (parJour[d] || 0) + 1; prises.push(c); r.push(c);
    }
    function lettres(t) { return String(t || '').toLowerCase().replace(/[^a-z0-9à-ÿ]/g, ''); }
    tout.forEach(function (c) { if (c.hasAttribute('data-tete') || c.hasAttribute('data-maison')) prendre(c, true); });      // les actualités de tête de l'accueil sont toujours montrées
    tout.forEach(function (c) {                                  // 0. ce que cite la météo du jour est toujours montré
      var d = c.getAttribute('data-date') || '', t = c.querySelector('.nw-titre');
      var cite = t && ((CLIMAT[d] || {}).f || []).some(function (f) { return lettres(f[0]) === lettres(t.textContent); });
      if (cite && age(d) < SEUILS.length) prendre(c, true);
    });
    tout.forEach(function (c) {                                  // 1. au-dessus du seuil du jour
      var a = age(c.getAttribute('data-date') || '');
      if (a < SEUILS.length && poids(c) >= SEUILS[a]) prendre(c);
    });
    tout.forEach(function (c) {                                  // 2. complément jusqu'au minimum, les plus importantes d'abord
      var d = c.getAttribute('data-date') || '';
      if (age(d) < SEUILS.length && (parJour[d] || 0) < MIN_JOUR && prises.indexOf(c) < 0) prendre(c);
    });
    r = r.map(function (c, k) { return [c, k]; }).sort(function (a, b) {           // les plus récentes d'abord si l'on dépasse MAX
      var aa = age(a[0].getAttribute('data-date') || ''), ab = age(b[0].getAttribute('data-date') || '');
      return aa !== ab ? aa - ab : poids(b[0]) - poids(a[0]) || a[1] - b[1];
    }).slice(0, MAX).map(function (x) { return x[0]; });
    // Lecture par date, du plus récent au plus ancien ; dans un même jour, l'ordre de l'accueil.
    return r.map(function (c, k) { return [c, k]; }).sort(function (a, b) {
      var da = a[0].getAttribute('data-date') || '', db = b[0].getAttribute('data-date') || '';
      if (da !== db) return da < db ? 1 : -1;
      return tout.indexOf(a[0]) - tout.indexOf(b[0]);          // l'ordre de la page, le même que l'accueil et le fil
    }).map(function (x) { return x[0]; });
  }
  // Carte « Climat du jour » en tête de chaque journée (note sur 10, moteurs), si le climat de ce jour est connu.
  var CLIMAT = {};
  try { var cj = document.getElementById('climat-jours'); if (cj) CLIMAT = JSON.parse(cj.textContent) || {}; } catch (x) { CLIMAT = {}; }
  function estJour(c) { return !!c && c.hasAttribute('data-jour-carte'); }
  function avecJours(r) {
    var out = [], vu = {};
    r.forEach(function (c) {
      var d = c.getAttribute('data-date') || '';
      if (d && !vu[d]) {
        vu[d] = 1;
        if (CLIMAT[d]) { var j = document.createElement('div'); j.setAttribute('data-date', d); j.setAttribute('data-imp', '0'); j.setAttribute('data-jour-carte', '1'); out.push(j); }
      }
      out.push(c);
    });
    return out;
  }
  // Ordinateur (900 px et plus) : deux nouvelles par page, toujours du même jour (demande du propriétaire, 29 décembre 2026) ; trois sur la
  // dernière page d'un jour au nombre impair, pour ne jamais en laisser une seule au milieu du vide. Téléphone et tablette : une par page.
  var LARGE = window.matchMedia ? window.matchMedia('(min-width:900px)') : { matches: false };
  function page(k) {          // [première carte, nombre de cartes] de la page où se trouve la carte k
    if (!LARGE.matches || k >= cartes.length || estJour(cartes[k])) return [k, 1];
    var d = cartes[k].getAttribute('data-date'), a = k, b = k;
    function meme(q) { return cartes[q] && !estJour(cartes[q]) && cartes[q].getAttribute('data-date') === d; }
    while (meme(a - 1)) a--;
    while (meme(b + 1)) b++;
    var n = b - a + 1, debut = a + 2 * Math.floor((k - a) / 2);
    if (n % 2 && n > 1 && k >= b - 2) return [b - 2, 3];
    return [debut, Math.min(2, n)];
  }
  function nbActu() { return cartes.filter(function (c) { return !estJour(c); }).length; }
  function esc(s) { return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'); }
  // La note du jour (0 à 10) et son temps, avec les mêmes dessins que la page météo (climat_page.TEMPS).
  var TEMPS = __TEMPS__;
  var METEO = [[25, '⛈️', 'Alarmant', 'Les nouvelles sont très inquiétantes.'],
               [45, '🌧️', 'Inquiétant', 'Les nouvelles inquiètent plus qu’elles ne rassurent.'],
               [55, '⛅', 'Mitigé', 'Les nouvelles sont mitigées, entre inquiétude et espoir.'],
               [75, '🌤️', 'Rassurant', 'Les nouvelles rassurent plus qu’elles n’inquiètent.'],
               [101, '☀️', 'Excellent', 'Les nouvelles sont très rassurantes.']];
  function icone(i) { return '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">' + TEMPS[i] + '</svg>'; }          // comme dessin_temps
  function echelle(p) {          // un filet, un repère : d'« Inquiète » à « Rassure »
    return '<p class="lect-risque"><span' + (p < 50 ? ' class="actif"' : '') + '>Inquiète</span><span class="lr-barre"><i style="left:' + p + '%"></i></span><span' + (p < 50 ? '' : ' class="actif"') + '>Rassure</span></p>';
  }
  function note(n) { return Math.round(n); }          // jamais de virgule : la note montrée est entière
  function meteoDe(sc) { var x = Math.max(0, Math.min(100, sc)); return METEO.filter(function (m) { return x < m[0]; })[0]; }
  function moteur(titre, ico) {          // l'icône de la nouvelle, la même que dans le fil (25 décembre 2026 : les triangles ne disaient rien)
    var mot = METEO.filter(function (m) { return m[1] === ico; })[0][2];
    return '<li><span class="jc-fl" role="img" aria-label="' + mot + '">' + icone(ico) + '</span><span>' + esc(titre).replace(/ ([»:;?!])/g, '\u00a0$1').replace(/« /g, '«\u00a0') + '</span></li>';
  }
  function colonne(libelle, titres) {          // ordinateur : les deux côtés, côte à côte
    return '<div><p class="actu-label">' + libelle + '</p>' + (titres && titres.length
      ? '<ol class="jc-fac">' + titres.map(function (t) { return moteur(t[0], t[1]); }).join('') + '</ol>' : '<p class="jc-rien">Rien de marquant ce jour.</p>') + '</div>';
  }
  function carteJour(d) {
    var k = CLIMAT[d], s = Math.max(0, Math.min(100, k.s)), v = Math.abs(k.v || 0) >= 10 ? note(s / 10) - note((s - k.v) / 10) : 0;      // moins d'un point d'écart : rien à conclure
    var n = cartes.filter(function (c) { return !estJour(c) && c.getAttribute('data-date') === d; }).length, m = meteoDe(s);
    var el = document.createElement('div'); el.className = 'lect-jc';
    el.innerHTML = '<p class="actu-label">Météo du jour</p>' +
      '<div class="jc-meteo"><span class="jc-ico">' + icone(m[1]) + '</span><p class="jc-temp"><b>' + note(s / 10) + '</b> sur 10</p><div class="jc-txt"><h2>' + m[2] + '</h2><p>' + esc(k.p || m[3]) +
      (v ? ', ' + (v > 0 ? 'plus rassurant' : 'plus inquiétant') + ' que la veille (' + (v > 0 ? '+' : '−') + Math.abs(v) + ')' : '') + '</p></div></div>' + echelle(s) +
      (k.d && k.d.length ? '<div class="jc-doms">' + k.d.map(function (x, n) {
        return '<button type="button" class="jc-dom" aria-pressed="false" data-n="' + n + '"' + (x.length < 2 ? ' disabled title="Trop peu de nouvelles"' : '') + '><span>' + esc(x[0]) + '</span><b>' + (x.length < 2 ? '–' : icone(x[1]) + note(x[2])) + '</b>' + (x.length < 2 || !x[6] ? '' : '<em>veille\u00a0: ' + (note(x[2]) - note(x[6])) + '</em>') + '</button>'; }).join('') + '</div><div class="jc-dom-detail" hidden></div>' : '') +
      (k.f && k.f.length ? '<div class="jc-un"><p class="actu-label">Ce qui fait la météo</p><ol class="jc-fac">' + k.f.map(function (f) { return moteur(f[0], f[2]); }).join('') + '</ol></div>' : '') +
      ((k.off && k.off.length) || (k.on && k.on.length) ? '<div class="jc-deux">' + colonne('Ce qui inquiète', k.off) + colonne('Ce qui rassure', k.on) + '</div>' : '') +
      '<p class="jc-pied"><span>' + n + ' actualité' + (n > 1 ? 's' : '') + ' ce jour</span><a href="climat.html">La météo en détail</a></p>';
    var detail = el.querySelector('.jc-dom-detail'), generaux = el.querySelectorAll('.jc-un, .jc-deux'), boutons = el.querySelectorAll('.jc-dom');
    Array.prototype.forEach.call(boutons, function (b) {          // toucher un domaine : ses actualités remplacent celles du jour ; retoucher : retour
      b.addEventListener('click', function (ev) {
        ev.stopPropagation();
        var ouvrirLe = b.getAttribute('aria-pressed') !== 'true', x = k.d[+b.getAttribute('data-n')];
        Array.prototype.forEach.call(boutons, function (a) { a.setAttribute('aria-pressed', 'false'); });
        Array.prototype.forEach.call(generaux, function (g) { g.style.display = ouvrirLe ? 'none' : ''; });
        detail.hidden = !ouvrirLe;
        if (!ouvrirLe) return;
        b.setAttribute('aria-pressed', 'true');
        detail.innerHTML = '<p class="actu-label">' + esc(x[0]) + '\u00a0: ' + esc(x[3].toLowerCase()) + '</p><ol class="jc-fac">' +
          x[4].slice(0, x[5].length ? 2 : 3).map(function (t) { return moteur(t[0], t[1]); }).join('') + x[5].slice(0, 3 - Math.min(x[4].length, 2)).map(function (t) { return moteur(t[0], t[1]); }).join('') + '</ol>';
      });
    });
    return el;
  }
  cartes = avecJours(recolter());
  if (nbActu() < 3) return;
  ouvrir.hidden = false; if (aide) aide.hidden = false;
  function construire() {
    couche = document.createElement('div');
    couche.className = 'lect'; couche.setAttribute('role', 'dialog'); couche.setAttribute('aria-modal', 'true'); couche.setAttribute('aria-label', 'Lecture des actualités');
    couche.innerHTML =
      '<div class="lect-haut"><p class="lect-cpt" aria-live="polite"></p><button type="button" class="lect-fermer">Fermer</button></div>' +
      '<div class="lect-barre" aria-hidden="true"><span></span></div>' +
      '<div class="lect-scene" tabindex="-1"></div>' +
      '<div class="lect-bas"><button type="button" class="lect-prec">Précédente</button><span class="lect-geste" aria-hidden="true">ou glissez du doigt</span>' +
      '<button type="button" class="lect-suiv">Suivante</button></div>';
    document.body.appendChild(couche);
    try { if (localStorage.getItem('lect-geste')) couche.classList.add('geste-vu'); } catch (x) {}     // l'indication disparaît pour de bon après un premier balayage
    couche.querySelector('.lect-fermer').addEventListener('click', fermer);
    couche.querySelector('.lect-prec').addEventListener('click', precedente);
    couche.querySelector('.lect-suiv').addEventListener('click', suivante);
    // Balayage : écouté sur toute la couche et déclenché dès que le doigt a assez bougé (sans attendre qu'il se lève :
    // certains téléphones annulent le geste en cours de route). Pouce vers la gauche = actualité plus ancienne (sens validé par le propriétaire sur son téléphone).
    var fait = false;
    function debut(ev) { var t = ev.touches ? ev.touches[0] : ev; x0 = t.clientX; y0 = t.clientY; fait = false; }
    function mouvement(ev) {
      if (x0 === null || fait) return;
      var t = ev.touches ? ev.touches[0] : ev; if (!t) return;
      var dx = t.clientX - x0, dy = t.clientY - y0;
      if (Math.abs(dx) > 40 && Math.abs(dx) > Math.abs(dy) * 1.2) { fait = true; (dx < 0 ? suivante : precedente)(); couche.classList.add('geste-vu'); try { localStorage.setItem('lect-geste', '1'); } catch (x) {} }
    }
    function fin() { x0 = null; }
    couche.addEventListener('touchstart', debut, { passive: true });
    couche.addEventListener('touchmove', mouvement, { passive: true });
    couche.addEventListener('touchend', fin, { passive: true });
    couche.addEventListener('touchcancel', fin, { passive: true });
    if (window.PointerEvent) {          // souris et stylet (ordinateur) : glisser avec le bouton enfoncé
      couche.addEventListener('pointerdown', function (ev) { if (ev.pointerType === 'mouse' && ev.button === 0 && !ev.target.closest('button, a')) debut(ev); });
      couche.addEventListener('pointermove', function (ev) { if (ev.pointerType === 'mouse' && ev.buttons === 1) mouvement(ev); });
      couche.addEventListener('pointerup', fin);
    }
  }
  function carteFinale() {          // la fin : la nouvelle la plus importante de chaque jour, à relire d'un geste
    var vus = {}, une = cartes.map(function (c, k) {
      var d = c.getAttribute('data-date'), t = c.querySelector('.nw-titre');
      if (estJour(c) || !t || vus[d]) return '';
      vus[d] = 1;
      return '<li><button type="button" data-va="' + k + '"><span>' + jourTexte(d, { weekday: 'long' }) + '</span>' + esc(t.textContent) + '</button></li>';
    }).join('');
    return '<div class="lect-fin"><p class="actu-label">Vous avez tout lu</p><h2>Voilà les ' + nbActu() + ' actualités importantes des 7 jours</h2>' +
      '<p>Chaque jour, Scénario en tire une édition\u00a0: ce qui peut se passer ensuite, avec des probabilités.</p>' +
      '<p class="lect-fin-b"><a class="suite" href="archives.html">Lire les scénarios</a><button type="button" class="suite lect-rejouer">Recommencer</button></p>' +
      '<h3>La semaine, jour par jour</h3><ol class="lect-une">' + une + '</ol></div>';
  }
  function jourTexte(iso, opt) { var p = iso.split('-'); return new Date(Date.UTC(+p[0], +p[1] - 1, +p[2], 12)).toLocaleDateString('fr-FR', Object.assign({ timeZone: 'UTC' }, opt)); }
  function indexDuJour(d) { for (var k = 0; k < cartes.length; k++) { if (cartes[k].getAttribute('data-date') === d) return k; } return -1; }
  function frise(iso) {
    // Frise des 7 jours : le jour de l'actualité affichée est souligné.
    var jours = [];
    Array.prototype.forEach.call(liste.querySelectorAll('article.nw'), function (c) { var d = c.getAttribute('data-date'); if (d && jours.indexOf(d) < 0) jours.push(d); });
    jours.sort(); jours = jours.slice(-7);
    var dernier = jours[jours.length - 1]; jours.reverse();   // frise : le plus récent à gauche, le plus ancien à droite
    var ecart = iso ? Math.round((Date.parse(dernier) - Date.parse(iso)) / 86400000) : 0;
    var quand = !iso ? '' : ecart <= 0 ? 'Aujourd\u2019hui' : ecart === 1 ? 'Hier' : 'Il y a ' + ecart + ' jours';
    var el = document.createElement('div'); el.className = 'lect-temps';
    var rail = jours.map(function (d) {
      var premier = indexDuJour(d), ok = premier >= 0;
      return '<li class="' + (d === iso ? 'ici' : '') + '"><button type="button" class="lect-jour" data-jour="' + d + '"' + (d === iso ? ' aria-current="date"' : '') + (ok ? '' : ' disabled') +
        ' aria-label="' + (ok ? 'Aller au ' : 'Aucune actualité importante le ') + jourTexte(d, { weekday: 'long', day: 'numeric', month: 'long' }) +
        (CLIMAT[d] ? ', ' + meteoDe(CLIMAT[d].s)[2].toLowerCase() : '') + '">' +
        '<i>' + jourTexte(d, { weekday: 'short' }).replace('.', '') + '</i><b>' + (+d.slice(8)) + '</b>' + (CLIMAT[d] ? icone(meteoDe(CLIMAT[d].s)[1]) : '') + '</button></li>';
    }).join('');
    el.innerHTML = '<p class="lect-quand"><strong>' + jourTexte(iso, { weekday: 'long', day: 'numeric', month: 'long' }) + '</strong>, ' + quand.toLowerCase() + '</p><ol class="lect-rail" aria-label="Les 7 derniers jours">' + rail + '</ol>';
    el.querySelector('.lect-rail').addEventListener('click', function (ev) {
      var b = ev.target.closest ? ev.target.closest('.lect-jour') : null;
      if (b && !b.disabled) aller(indexDuJour(b.getAttribute('data-jour')));
    });
    return el;
  }
  // Les médias donnent souvent une vignette (BBC 240 px, Le Monde 644 px) : on demande la même photo en grand (essai testé : BBC 976 px, Le Monde 1288 px).
  // Si le média refuse, on retombe sur la vignette d'origine.
  function agrandir(u) {
    return (u || '').replace(/(ichef\\.bbci\\.co\\.uk\\/ace\\/standard\\/)\\d+(\\/)/, '$1976$2')
      .replace(/(img\\.lemde\\.fr\\/(?:[^\\/]+\\/){7})644\\/322\\/\\d+(\\/)/, '$11288/644/80$2');
  }
  function friseEnBas(sc) {
    var tp = sc.querySelector('.lect-temps'), bas = document.createElement('div'); bas.className = 'lect-rail-bas';
    bas.appendChild(tp.querySelector('.lect-rail')); sc.appendChild(bas); sc.classList.add('frise-bas');
  }
  function serrer(sc) {
    couche.classList.remove('serre1', 'serre2', 'serre3', 'serre4');
    if (window.matchMedia && window.matchMedia('(max-width:699px)').matches) {
      ['serre1', 'serre2', 'serre3', 'serre4'].some(function (cl) { if (sc.scrollHeight - sc.clientHeight <= 1) return true; couche.classList.add(cl); return false; });
    }
  }
  function carteLue(k) {          // la carte du fil, remise en page pour la lecture
    var c = cartes[k].cloneNode(true);
    c.removeAttribute('id'); c.removeAttribute('hidden'); c.classList.add('lect-carte');
    if (sens) c.classList.add(sens > 0 ? 'vers-ancien' : 'vers-recent');
    var fig = c.querySelector('.nw-fig'), txt = document.createElement('div'), meta = c.querySelector('.nw-meta'), imp = parseInt(c.getAttribute('data-imp') || '1', 10);
    txt.className = 'lc-txt';                                                      // comme dans un journal : la photo et son crédit, puis la rubrique, le titre et le texte
    Array.prototype.slice.call(c.childNodes).forEach(function (n) { if (n !== fig) txt.appendChild(n); });
    c.appendChild(txt);
    if (meta && imp) { var mot = document.createElement('span'); mot.className = 'lc-imp'; mot.textContent = imp >= 3 ? 'Majeure' : 'Importante'; meta.appendChild(mot); }
    var srcA = c.querySelector('.nw-src-a[target]'); if (srcA) srcA.insertAdjacentHTML('beforebegin', '<span class="lc-src">Source\u00a0: </span>');
    var im = c.querySelector('.nw-fig img');                                       // ordinateur : la photo de la carte aussi en grand
    if (im && im.getAttribute('src')) {
      var o2 = im.getAttribute('src'), gr2 = agrandir(o2);
      if (gr2 !== o2) {
        im.removeAttribute('onerror'); im.removeAttribute('loading');
        im.addEventListener('error', function () {
          if (im.getAttribute('src') === gr2) { im.src = o2; return; }
          var f2 = im.parentNode, cap = f2 && f2.querySelector('figcaption'); if (cap) cap.remove(); im.remove();
        });
        im.src = gr2;
      }
    }
    var ti = c.querySelector('.nw-titre'), por = ti && (ti.querySelector('a') || ti);          // « États-Unis » ne se coupe pas en fin de ligne
    if (por && !por.children.length) por.innerHTML = por.innerHTML.replace(/[^\\s<>-]+(?:-[^\\s<>-]+)+/g, function (m) { return m.length < 16 ? '<span style="white-space:nowrap">' + m + '</span>' : m; });
    Array.prototype.forEach.call(c.querySelectorAll('.st-prevu, .st-file'), function (b) { b.remove(); });   // « en préparation » n'apporte rien au lecteur : seul le lien vers une édition parue reste
    var pr = c.getAttribute('data-risque');                                        // bande « inquiète → rassure » : la note de la nouvelle
    if (pr !== null && pr !== '') {
      txt.insertAdjacentHTML('beforeend', echelle(Math.max(0, Math.min(100, parseInt(pr, 10)))));
    }
    Array.prototype.forEach.call(c.querySelectorAll('[id]'), function (n) { n.removeAttribute('id'); });
    return c;
  }
  function afficher() {
    var sc = couche.querySelector('.lect-scene'), fin = i >= cartes.length;
    sc.innerHTML = ''; sc.classList.remove('frise-bas');
    if (fin) { sc.innerHTML = carteFinale(); sc.querySelector('.lect-rejouer').addEventListener('click', function () { aller(0); });
      Array.prototype.forEach.call(sc.querySelectorAll('[data-va]'), function (b) { b.addEventListener('click', function () { aller(+b.getAttribute('data-va')); }); }); }
    else if (estJour(cartes[i])) {
      var dj = cartes[i].getAttribute('data-date');
      sc.appendChild(frise(dj));
      var cj2 = carteJour(dj); if (sens) cj2.classList.add(sens > 0 ? 'vers-ancien' : 'vers-recent');
      sc.appendChild(cj2);
      if (window.matchMedia('(max-width:699px)').matches) friseEnBas(sc);      // téléphone : la frise des jours en bas, comme sur les actualités
      serrer(sc);
    }
    else {
      sc.appendChild(frise(cartes[i].getAttribute('data-date')));
      var pg = page(i), hote = sc;
      if (pg[1] > 1) { hote = document.createElement('div'); hote.className = 'lect-pages lect-' + pg[1]; sc.appendChild(hote); }
      for (var q = pg[0]; q < pg[0] + pg[1]; q++) hote.appendChild(carteLue(q));
      var tp = sc.querySelector('.lect-temps');
      if (window.matchMedia('(max-width:699px)').matches && tp) friseEnBas(sc);   // téléphone : la frise des jours est toujours en bas, avec ou sans photo
      // Téléphone : si la carte déborde, on serre d'abord un peu les textes puis les espaces, avant de laisser défiler.
      serrer(sc);
    }
    couche.classList.toggle('est-fin', fin);
    couche.querySelector('.lect-cpt').innerHTML = '<strong>On rembobine</strong> <span>' + (fin ? 'terminé' : estJour(cartes[i]) ? 'météo' : rangJour(i)) + '</span>';
    couche.querySelector('.lect-barre span').style.width = Math.round(100 * Math.min(i + page(i)[1], cartes.length) / cartes.length) + '%';
    couche.querySelector('.lect-prec').disabled = i === 0;
    couche.querySelector('.lect-suiv').disabled = fin;
    sc.scrollTop = 0;
  }
  function rangJour(k) {             // « 3 sur 18 » : la progression dans la journée, pas sur toute la semaine
    var d = cartes[k].getAttribute('data-date'), r = 0, n = 0;
    cartes.forEach(function (c, q) { if (!estJour(c) && c.getAttribute('data-date') === d) { n++; if (q <= k) r++; } });
    var nb = page(k)[1];             // « 3 et 4 sur 18 » quand la page en montre deux
    return r + (nb > 2 ? ' à ' + (r + nb - 1) : nb > 1 ? ' et ' + (r + 1) : '') + ' sur ' + n;
  }
  function rang(k) { var r = 0; for (var q = 0; q <= k && q < cartes.length; q++) { if (!estJour(cartes[q])) r++; } return r; }
  function suivante() { aller(i + page(i)[1]); }
  function precedente() { aller(i - 1); }
  function aller(n) {
    var m = page(Math.max(0, Math.min(cartes.length, n)))[0];
    if (m === i && couche) {          // butée : petit rebond pour montrer que le geste est reconnu
      var sc = couche.querySelector('.lect-scene'); sc.classList.remove('rebond'); void sc.offsetWidth; sc.classList.add('rebond'); return;
    }
    sens = m > i ? 1 : -1; i = m; afficher();
  }
  if (LARGE.addEventListener) LARGE.addEventListener('change', function () {          // fenêtre élargie ou rétrécie : la même nouvelle, remise en page
    if (couche && !couche.hidden) { sens = 0; i = page(i)[0]; afficher(); }
  });
  function ouvrirLecteur() {
    cartes = avecJours(recolter()); avant = document.activeElement;
    if (!couche) construire();
    couche.hidden = false; document.documentElement.classList.add('lect-ouvert');
    i = 0; sens = 0; afficher(); couche.querySelector('.lect-scene').focus({ preventScroll: true });
  }
  function fermer() {
    if (!couche) return;
    couche.hidden = true; document.documentElement.classList.remove('lect-ouvert');
    if (avant && avant.focus) avant.focus();
  }
  ouvrir.addEventListener('click', ouvrirLecteur);
  // Sur cette page, les liens « On rembobine » ouvrent le lecteur sans recharger ; depuis l'accueil, ?rembobine=1 l'ouvre à l'arrivée.
  document.querySelectorAll('.home-jeux a[href$="?rembobine=1"]').forEach(function (l) {
    l.addEventListener('click', function (ev) { if (ev.ctrlKey || ev.metaKey || ev.shiftKey) return; ev.preventDefault(); ouvrirLecteur(); });
  });
  if (/[?&]rembobine=1/.test(location.search)) { ouvrirLecteur(); if (history.replaceState) history.replaceState(null, '', location.pathname + location.hash); }
  document.addEventListener('keydown', function (ev) {
    if (!couche || couche.hidden) return;
    if (ev.key === 'Escape') fermer();
    else if (ev.key === 'ArrowRight') suivante();
    else if (ev.key === 'ArrowLeft') precedente();
    else if (ev.key === 'Tab') {
      var f = Array.prototype.filter.call(couche.querySelectorAll('button:not([disabled]), a[href]'), function (n) { return n.offsetParent !== null; });
      if (!f.length) return;
      var a = f[0], z = f[f.length - 1];
      if (ev.shiftKey && document.activeElement === a) { ev.preventDefault(); z.focus(); }
      else if (!ev.shiftKey && document.activeElement === z) { ev.preventDefault(); a.focus(); }
    }
  });
})();
</script>"""

JS_FILTRE = """<script>
(function () {
  var cpt = document.getElementById('compteur');
  var puces = Array.prototype.slice.call(document.querySelectorAll('.puce'));
  var each = function (sel, f) { Array.prototype.forEach.call(document.querySelectorAll(sel), f); };
  var pl = function (n) { return n > 1 ? 's' : ''; };
  // « Nouveau » : actualité apparue depuis la dernière visite de ce navigateur. On retient le dernier jour de visite avant aujourd'hui ;
  // sans mémoire (première visite, stockage refusé), seules les actualités du dernier passage de la veille sont nouvelles.
  var dernier = (document.getElementById('contenu') || {}).getAttribute ? document.getElementById('contenu').getAttribute('data-dernier') : '';
  var avant = '';
  try {
    var m = JSON.parse(localStorage.getItem('scenario-actualite-vu') || 'null') || {};
    if (m.vu && m.vu !== dernier) m = { vu: dernier, avant: m.vu };
    else if (!m.vu) m = { vu: dernier, avant: '' };
    localStorage.setItem('scenario-actualite-vu', JSON.stringify(m));
    avant = m.avant || '';
  } catch (err) { avant = ''; }
  var vus = {};
  each('.nw', function (c) {
    var j = c.getAttribute('data-passage') || '', nouveau = !c.querySelector('.nw-suite') && !!j && (avant ? j > avant : j === dernier);
    c.classList.toggle('is-new', nouveau);
    if (nouveau) vus[c.getAttribute('data-id')] = 1;        // une actualité présente dans les deux onglets ne compte qu'une fois
  });
  var nbNouv = Object.keys(vus).length;
  var bNouv = document.getElementById('f-nouv'), nouv = false;
  if (bNouv && nbNouv) { bNouv.hidden = false; bNouv.querySelector('.n').textContent = nbNouv; }
  var panJour = document.getElementById('a-la-une'), panSem = document.getElementById('le-fil');
  var tabJour = document.getElementById('tab-jour'), tabSem = document.getElementById('tab-sem');
  var onglets = !!(tabJour && tabSem && panJour && panSem);
  var vue = onglets ? 'jour' : 'sem', limite = 20;
  var voirPlus = document.getElementById('voir-plus'), pas = voirPlus ? +voirPlus.getAttribute('data-pas') || 20 : 20;
  var ANCIENNES = { 'le-fil': 'sem', 'sur-scenario': 'sem', 'le-reste': 'sem', 'a-la-semaine': 'sem', 'a-la-une': 'jour' };
  // Arrivée par une ancre (accueil, flux RSS, anciennes adresses) : ouvrir le bon onglet et le repli qui contient la carte, puis la placer en haut de l'écran.
  function viserAncre() {
    var id = decodeURIComponent((location.hash || '').slice(1)), c = id && document.getElementById(id);
    if (!c) return;
    if (onglets) {
      var p = ANCIENNES[id] || (c.closest('#le-fil') ? 'sem' : c.closest('#a-la-une') ? 'jour' : '');
      if (p && p !== vue) montrer(p, false);
    }
    if (c.hidden && c.closest('#le-fil')) { limite = 1e9; filtrer(); }        // carte derrière « Voir les suivantes »
    var d = c.closest('details'); while (d) { d.open = true; d = d.parentElement && d.parentElement.closest('details'); }
    var aller = function () { c.scrollIntoView({ block: 'start' }); };
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(aller); else aller();
  }
  if (!cpt || !puces.length) { viserAncre(); return; }
  var total = +cpt.getAttribute('data-total'), totalJour = +cpt.getAttribute('data-total-jour') || 0;
  var dom = 'tous', imp = 1, th = '', sc = false;
  var bloc = document.getElementById('themes'), debutThemes = (bloc && bloc.getAttribute('data-debut')) || '';
  // Un thème ne compte que les actualités des jours de sa barre : barre, bouton et filtre disent le même nombre.
  var duTheme = function (c) { return c.getAttribute('data-theme') === th && (!debutThemes || (c.getAttribute('data-date') || '') >= debutThemes); };
  var actif = document.getElementById('th-actif');
  var imps = Array.prototype.slice.call(document.querySelectorAll('.imp-b'));
  var bSc = document.getElementById('f-sc');
  var ok = function (c) {
    return (dom === 'tous' || c.getAttribute('data-domaine') === dom || c.getAttribute('data-zone') === dom) && +(c.getAttribute('data-imp') || 1) >= imp && (!th || duTheme(c))
      && (!nouv || c.classList.contains('is-new')) && (!sc || c.getAttribute('data-sc') === 'oui');
  };
  function filtrer() {
    var tout = dom === 'tous' && imp === 1 && !th && !nouv && !sc, nJour = 0, nSem = 0, montres = 0;
    each('#a-la-une .nw', function (c) { var o = ok(c); c.hidden = !o; if (o) nJour++; });
    each('#le-fil .nw', function (c) {        // liste des 7 jours : seules les `limite` premières cartes retenues sont montrées
      var o = ok(c); if (o) nSem++;
      c.hidden = !o || nSem > limite; if (!c.hidden) montres++;
    });
    var ici = vue === 'jour' ? nJour : nSem;
    document.body.classList.toggle('th-on', !!th);
    if (bloc) bloc.hidden = !!th;       // un thème choisi : les résultats viennent tout de suite sous la pastille
    if (voirPlus) {
      var reste = nSem - montres;
      voirPlus.hidden = vue !== 'sem' || reste <= 0;
      voirPlus.textContent = reste === 1 ? 'Voir la suivante' : 'Voir les ' + Math.min(pas, reste) + ' suivantes';
    }
    var ref = vue === 'jour' ? totalJour : total;
    cpt.textContent = tout ? cpt.getAttribute(vue === 'jour' ? 'data-init-jour' : 'data-init-sem')
      : th ? ici + ' actualité' + pl(ici) + ' sur ce thème'
      : nouv && dom === 'tous' && imp === 1 && !sc ? ici + ' nouvelle' + pl(ici) + ' actualité' + pl(ici)
      : ici + ' sur ' + ref + ' actualité' + pl(ref);
    var vide = document.getElementById('filtre-vide'); if (vide) vide.hidden = vue !== 'sem' || nSem > 0;
    var videJour = document.getElementById('filtre-vide-jour'); if (videJour) videJour.hidden = vue !== 'jour' || nJour > 0;
  }
  function montrer(v, garder) {
    vue = onglets ? v : 'sem';
    if (onglets) {
      panJour.hidden = vue !== 'jour'; panSem.hidden = vue !== 'sem';
      tabJour.setAttribute('aria-selected', vue === 'jour' ? 'true' : 'false'); tabSem.setAttribute('aria-selected', vue === 'sem' ? 'true' : 'false');
      tabJour.tabIndex = vue === 'jour' ? 0 : -1; tabSem.tabIndex = vue === 'sem' ? 0 : -1;
    }
    filtrer();
    if (garder) memoriser();
  }
  function memoriser() {
    if (!history.replaceState) return;
    var u = new URL(location.href);
    if (dom === 'tous') u.searchParams.delete('domaine'); else u.searchParams.set('domaine', dom);
    if (!th) u.searchParams.delete('theme'); else u.searchParams.set('theme', th);
    if (!nouv) u.searchParams.delete('nouveau'); else u.searchParams.set('nouveau', '1');
    if (!sc) u.searchParams.delete('scenario'); else u.searchParams.set('scenario', '1');
    if (imp === 1) u.searchParams.delete('importance'); else u.searchParams.set('importance', imp === 3 ? 'majeures' : 'importantes');
    if (!onglets || vue === 'jour') u.searchParams.delete('vue'); else u.searchParams.set('vue', 'semaine');
    history.replaceState(null, '', u.pathname + u.search + u.hash);
  }
  function marquerPuces() {      // « Tout » n'est allumé que si rien n'est filtré ; « Nouveautés » et « Sur Scénario » restent combinables avec une rubrique
    puces.forEach(function (x) { var d = x.getAttribute('data-dom'); x.setAttribute('aria-pressed', d === dom && !(d === 'tous' && (nouv || sc)) ? 'true' : 'false'); });
    if (bNouv) bNouv.setAttribute('aria-pressed', nouv ? 'true' : 'false');
    if (bSc) bSc.setAttribute('aria-pressed', sc ? 'true' : 'false');
  }
  function choisir(valeur, garder) {
    dom = valeur; limite = pas;
    if (dom === 'tous') { nouv = false; sc = false; }        // « Tout » remet tout à zéro
    marquerPuces();
    filtrer();
    if (garder) memoriser();
  }
  function nouveautes(valeur, garder) {
    nouv = !!valeur; limite = pas;
    marquerPuces();
    filtrer();
    if (garder) memoriser();
  }
  function surScenario(valeur, garder) {
    sc = !!valeur; limite = pas;
    marquerPuces();
    filtrer();
    if (garder) memoriser();
  }
  function niveau(valeur, garder) {
    imp = valeur; limite = pas;
    imps.forEach(function (x) { x.setAttribute('aria-pressed', +x.getAttribute('data-imp') === imp ? 'true' : 'false'); });
    filtrer();
    if (garder) memoriser();
  }
  function theme(valeur, libelle, garder) {
    th = valeur || ''; limite = pas;
    if (actif) { actif.hidden = !th; var f = actif.querySelector('strong'); if (f) f.textContent = libelle || '';
      if (th) { actif.classList.remove('flash'); void actif.offsetWidth; actif.classList.add('flash'); } }
    if (th && onglets) montrer('sem', false); else filtrer();        // les résultats d'un thème sont dans la liste des 7 jours
    if (garder) memoriser();
  }
  each('.th-b', function (b) {
    b.addEventListener('click', function () {
      var d = document.getElementById(b.getAttribute('aria-controls')), ouvert = d && !d.hidden;
      each('.th-det', function (x) { x.hidden = true; }); each('.th-b', function (x) { x.setAttribute('aria-expanded', 'false'); });
      if (d && !ouvert) { d.hidden = false; b.setAttribute('aria-expanded', 'true'); }
    });
  });
  each('.th-voir', function (b) {
    b.addEventListener('click', function () {
      theme(b.getAttribute('data-theme'), b.getAttribute('data-libelle'), true);
      if (actif) { actif.scrollIntoView({ block: 'start' }); actif.focus({ preventScroll: true }); }
    });
  });
  each('.th-tri-b', function (b) {       // tri des thèmes : « les plus gros » (ordre de la page) ou « les plus en hausse »
    b.addEventListener('click', function () {
      var cle = b.getAttribute('data-tri') === 'hausse' ? 'data-hausse' : 'data-poids';
      each('.th-tri-b', function (x) { x.setAttribute('aria-pressed', x === b ? 'true' : 'false'); });
      var main = document.querySelector('#themes .th-bloc > .th-liste'); if (!main) return;
      var plus = main.querySelector('.th-plus'), reste = plus && plus.querySelector('.th-liste');
      var tous = [].slice.call(main.querySelectorAll('li.th'));
      tous.sort(function (x, y) { return x.getAttribute(cle) - y.getAttribute(cle); });
      tous.forEach(function (li, i) { if (i < 6 || !reste) main.insertBefore(li, plus || null); else reste.appendChild(li); });
    });
  });
  var rz = document.getElementById('th-reset'); if (rz) rz.addEventListener('click', function () { theme('', '', true); });
  puces.forEach(function (b) { b.addEventListener('click', function () { choisir(b.getAttribute('data-dom'), true); }); });
  imps.forEach(function (b) { b.addEventListener('click', function () { niveau(+b.getAttribute('data-imp'), true); }); });
  if (bNouv) bNouv.addEventListener('click', function () { nouveautes(!nouv, true); });
  if (bSc) bSc.addEventListener('click', function () { surScenario(!sc, true); });
  if (voirPlus) voirPlus.addEventListener('click', function () { limite += pas; filtrer(); });
  if (onglets) {
    [tabJour, tabSem].forEach(function (t) {
      t.addEventListener('click', function () { montrer(t.getAttribute('data-vue'), true); });
      t.addEventListener('keydown', function (ev) {        // flèches gauche et droite : on passe d'un onglet à l'autre
        if (ev.key !== 'ArrowLeft' && ev.key !== 'ArrowRight') return;
        var autre = t === tabJour ? tabSem : tabJour; montrer(autre.getAttribute('data-vue'), true); autre.focus(); ev.preventDefault();
      });
    });
  }
  var q = new URLSearchParams(location.search), demande = q.get('domaine'), dImp = { importantes: 2, majeures: 3 }[q.get('importance')];
  if (dImp) niveau(dImp, false);
  if (q.get('nouveau') === '1' && nbNouv) nouveautes(true, false);
  if (q.get('scenario') === '1') surScenario(true, false);
  if (demande && puces.some(function (x) { return x.getAttribute('data-dom') === demande; })) choisir(demande, false);
  montrer(q.get('vue') === 'semaine' ? 'sem' : vue, false);
  var dTh = q.get('theme'), bTh = dTh && document.querySelector('.th-b[data-theme="' + dTh + '"]');
  if (bTh) {
    theme(dTh, bTh.getAttribute('data-libelle'), false);
    var vers = function () { if (actif && !location.hash) actif.scrollIntoView({ block: 'start' }); };
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(vers); else vers();
  }
  viserAncre();
})();
</script>"""

CSS_LECTEUR = """
/* « On rembobine » : une nouvelle par page (deux sur ordinateur), comme un journal qu'on feuillette. Couleurs et police de assets/journal.css, claires ou sombres. */
html.lect-ouvert{overflow:hidden;overscroll-behavior-x:none}
.lect,.lect-scene{touch-action:pan-y}          /* le balayage horizontal revient à la lecture */
.lect{position:fixed;inset:0;z-index:99000;background:var(--fond);color:var(--encre);display:flex;flex-direction:column;align-items:center;padding-top:env(safe-area-inset-top,0px)}
.lect>*{width:calc(100% - 40px);max-width:1020px;flex:none}
.lect button,.lect a{-webkit-tap-highlight-color:transparent}
.lect-haut{display:flex;align-items:center;justify-content:space-between;gap:14px;padding-top:4px}
.lect-cpt{display:flex;align-items:baseline;gap:10px;color:var(--gris);font-size:16px}
.lect-cpt strong{font-weight:800;font-stretch:75%;font-size:28px;line-height:1.1;color:var(--encre)}
.lect-fermer{font-weight:600;min-height:44px;text-decoration:underline;text-decoration-color:var(--trait);text-decoration-thickness:2px;text-underline-offset:5px}
.lect-barre{height:3px;background:var(--encre)}
.lect-barre span{display:block;height:100%;background:var(--trait);transition:width .2s}
.lect .lect-scene{flex:1 1 auto;min-height:0;overflow-y:auto;overflow-x:hidden;outline:0;overscroll-behavior:contain;display:flex;flex-direction:column;padding-bottom:12px}
.lect-scene>*{flex:none}
.lect-quand{padding:9px 0;color:var(--gris);font-size:15px}
.lect-quand strong{color:var(--encre);font-weight:600;display:inline-block}
.lect-quand strong::first-letter{text-transform:uppercase}
.lect .visually-hidden{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
.lect .actu-label{color:var(--ocre);font-weight:700;font-size:15px;line-height:1.3}

/* Les sept jours */
.lect-rail{display:flex;border-top:1px solid var(--encre);border-bottom:1px solid var(--fin)}
.lect-rail li{flex:1 1 0}
.lect-jour{width:100%;display:grid;justify-items:center;gap:1px;padding:7px 0 6px;line-height:1.2}
.lect-jour i{font-style:normal;font-size:13px;color:var(--gris)}
.lect-jour b{font-weight:800;font-stretch:75%;font-size:20px}
.lect-jour svg{width:22px;height:22px}
.lect-jour:disabled{opacity:.4;cursor:default}
.lect-rail .ici{box-shadow:inset 0 -3px var(--trait)}
.lect-rail .ici i{color:var(--encre);font-weight:600}
.lect-rail-bas{margin-top:auto;padding-top:12px;position:sticky;bottom:0;background:var(--fond)}.lect-rail-bas .lect-rail{border-bottom:0}.lect .frise-bas{padding-bottom:0}

/* Une nouvelle */
.lect-carte .nw-repli,.lect-carte .dm-ic,.lect-carte .nw-rk,.lect-carte .nw-date,.lect-carte .nw-imp,.lect-carte .ic{display:none}
.lect-carte .nw-fig{margin:0}
.lect-carte .nw-fig img{width:100%;aspect-ratio:16/9;object-fit:cover}
.lect-carte figcaption{color:var(--gris);font-size:13px;line-height:1.3;padding:5px 0 0}
.lect-carte .nw-meta{display:flex;flex-wrap:wrap;gap:0 12px;margin:9px 0 5px;color:var(--gris);font-size:15px}
.lect-carte .nw-tag{order:-1;color:var(--ocre);font-weight:700}
.lect-carte .nw-titre{font-weight:800;font-size:31px;line-height:1.04;letter-spacing:-.1px;overflow-wrap:break-word}
.lect-carte .nw-resume{font-size:18px;line-height:1.42;margin-top:9px}
.lect-carte .nw-pied2{display:flex;align-items:baseline;justify-content:space-between;gap:16px;margin-top:10px;font-size:15px}
.lect-carte .nw-src{color:var(--gris);line-height:1.6}
.lect-carte .nw-src-a b,.lect-carte .nw-part{font-weight:600;color:var(--encre);text-decoration:underline;text-decoration-color:var(--trait);text-decoration-thickness:2px;text-underline-offset:5px}
.lect-carte .nw-aussi{display:block}
.lect-carte .nw-aussi a{text-decoration:underline;text-decoration-color:var(--fin);text-underline-offset:3px}
.lect-carte .nw-aussi a+a{margin-left:12px}
.lect-carte .nw-part{min-height:32px;flex:none}
.lect-carte .st{margin-top:12px;border-top:1px solid var(--fin);padding-top:9px}
.lect-carte .st-l{display:flex;flex-wrap:wrap;gap:0 12px;color:var(--gris);font-size:15px}
.lect-carte .st-t{color:var(--ocre);font-weight:700}
.lect-carte .st-q{display:block;font-weight:800;font-stretch:75%;font-size:21px;line-height:1.15;margin-top:3px;text-decoration:underline;text-decoration-color:var(--trait);text-decoration-thickness:2px;text-underline-offset:4px}
.lect-risque{display:flex;align-items:center;gap:12px;margin-top:14px;color:var(--gris);font-size:14px}
.lect-risque .actif{color:var(--encre);font-weight:600}
.lr-barre{position:relative;flex:1;height:1px;background:var(--autre)}
.lr-barre i{position:absolute;top:-6px;width:13px;height:13px;margin-left:-6px;border-radius:50%;background:var(--trait);box-shadow:0 0 0 3px var(--fond)}

/* La météo du jour */
.jc-ico,.jc-temp{flex:none}
.jc-meteo{display:flex;align-items:center;gap:14px;margin-top:4px}
.jc-ico svg{display:block;width:62px;height:62px}
.jc-temp{color:var(--gris);font-size:16px;white-space:nowrap}
.jc-temp b{font-weight:800;font-stretch:75%;font-size:62px;line-height:1;color:var(--encre)}
.jc-txt h2{font-weight:800;font-size:26px;line-height:1.1}
.jc-txt p{color:var(--gris);font-size:15px;line-height:1.3}
.jc-doms{display:flex;border-top:1px solid var(--encre);border-bottom:1px solid var(--fin);margin:16px 0 14px}
.jc-dom{flex:1 1 0;align-self:stretch;display:flex;flex-direction:column;align-items:center;padding:8px 2px 7px;line-height:1.25;font-size:14px}
.jc-dom+.jc-dom{border-left:1px solid var(--fin)}
.jc-dom b{display:flex;align-items:center;justify-content:center;gap:5px;font-weight:800;font-stretch:75%;font-size:25px;line-height:1.2}
.jc-dom svg{width:24px;height:24px}
.jc-dom em{display:block;font-style:normal;font-size:12px;color:var(--gris)}
.jc-dom[aria-pressed="true"]{box-shadow:inset 0 -3px var(--trait)}
.jc-dom[aria-pressed="true"] span{font-weight:600}
.jc-dom:disabled{color:var(--gris);cursor:default}
.jc-fac li{display:flex;gap:12px;padding:9px 0;font-size:17px;line-height:1.3}
.jc-fac li+li{border-top:1px solid var(--fin)}
.jc-fl{flex:none}.jc-fl svg{display:block;width:24px;height:24px;margin-top:-1px}
.jc-rien{color:var(--gris);padding:9px 0}
.jc-deux{display:none}
.jc-pied{display:flex;justify-content:space-between;gap:16px;border-top:1px solid var(--fin);padding-top:10px;color:var(--gris);font-size:15px}
.jc-pied a{font-weight:600;color:var(--encre);text-decoration:underline;text-decoration-color:var(--trait);text-decoration-thickness:2px;text-underline-offset:5px}

/* La fin */
.lect-fin{padding-top:16px}
.lect-fin h2{font-weight:800;font-size:34px;line-height:1.03;margin:3px 0 10px}
.lect-fin>p:not(.actu-label){font-size:17px}
.lect-fin .lect-fin-b{display:flex;flex-wrap:wrap;gap:0 24px;margin:4px 0 12px}
.lect-fin h3{font-weight:800;font-size:24px;line-height:1.1;padding-bottom:7px;border-bottom:1px solid var(--encre)}
.lect-une button{display:grid;grid-template-columns:78px 1fr;gap:10px;width:100%;text-align:left;padding:9px 0;font-weight:600;font-size:16px;line-height:1.28}
.lect-une span{color:var(--ocre);font-weight:700;font-size:15px}
.lect-une span::first-letter{text-transform:uppercase}
.lect-une li+li{border-top:1px solid var(--fin)}

/* Le bas : tourner la page */
.lect-bas{display:flex;align-items:center;justify-content:space-between;border-top:1px solid var(--fin);padding-bottom:env(safe-area-inset-bottom,0px)}
.lect-bas button{min-height:46px;font-weight:600}
.lect-bas button:disabled{color:var(--autre);cursor:default}
.lect-geste{color:var(--gris);font-size:14px}
.geste-vu .lect-geste{display:none}
@media (hover:hover) and (pointer:fine){.lect-geste{display:none}}

@media (min-width:900px) and (min-height:760px){.lect-carte .nw-fig img{aspect-ratio:4/3!important}}

/* On tourne la page */
.lect-carte.vers-ancien,.lect-jc.vers-ancien{animation:lect-d .3s cubic-bezier(.2,.7,.2,1)}
.lect-carte.vers-recent,.lect-jc.vers-recent{animation:lect-g .3s cubic-bezier(.2,.7,.2,1)}
.lect-scene.rebond{animation:lect-rebond .28s ease-out}
@keyframes lect-d{from{opacity:0;transform:translateX(34px)}}
@keyframes lect-g{from{opacity:0;transform:translateX(-34px)}}
@keyframes lect-rebond{35%{transform:translateX(14px)}}
@media (prefers-reduced-motion:reduce){.lect *,.lect-scene.rebond{animation:none!important;transition:none!important}}

/* Téléphone : ce qui déborde se resserre un peu avant de défiler ; la photo prend la place qui reste */
@media (max-width:699px){
  .frise-bas .lect-jc{flex:1 0 auto;display:flex;flex-direction:column;justify-content:space-between}
  .lect:not(.serre1) .jc-ico svg{width:88px;height:88px}.lect:not(.serre1) .jc-temp b{font-size:88px}.lect:not(.serre1) .jc-txt h2{font-size:30px}
  .lect-carte .nw-fig img{aspect-ratio:3/2}.serre1 .lect-carte .nw-fig img{aspect-ratio:16/9}
  .serre2 .lect-carte .nw-titre{font-size:27px}.serre2 .lect-carte .nw-resume{font-size:17px;line-height:1.36}
  .serre2 .jc-fac li{font-size:16px;padding:7px 0}.serre2 .jc-doms{margin:11px 0 10px}
  .serre3 .lect-carte .nw-fig img{aspect-ratio:21/9}
  .serre4 .lect-carte .nw-titre{font-size:25px}.serre4 .lect-carte .nw-resume{font-size:16px;line-height:1.33}.serre4 .lect-jour svg{display:none}
  .serre4 .jc-ico svg{width:48px;height:48px}.serre4 .jc-temp b{font-size:48px}
}
@media (max-width:384px){.jc-dom{font-size:12.5px}.jc-dom svg{width:20px;height:20px}}
@media (min-width:700px){
  .lect-haut{padding-top:10px}.lect-cpt strong{font-size:34px}
  .lect-rail{margin-bottom:22px}
  .lect-jour{grid-auto-flow:column;justify-content:center;align-items:center;gap:8px;padding:9px 0}
  .lect-jour i{font-size:15px}
  .lect-une button{grid-template-columns:110px 1fr;font-size:18px}
  .lect-fin h2{font-size:44px}
}
@media (min-width:900px){
  .lect-carte{display:grid;grid-template-columns:1.25fr 1fr;gap:32px}
  .lect-carte .nw-fig img{aspect-ratio:3/2}
  .lect-carte .nw-meta{margin-top:-4px}
  .lect-carte .nw-titre{font-size:40px}
  .lect-carte .nw-resume{font-size:19px;margin-top:12px}
  .lect-jc .jc-un:has(~ .jc-deux){display:none}
  .jc-un[style*="none"] ~ .jc-deux{display:none}
  .jc-deux{display:grid;grid-template-columns:1fr 1fr;gap:0 40px}
  .jc-meteo{gap:20px}.lect-jc .lect-risque{max-width:560px}.jc-ico svg{width:78px;height:78px}.jc-temp b{font-size:78px}.jc-txt h2{font-size:34px}.jc-txt p{font-size:17px}
  .jc-dom{font-size:16px}.jc-dom b{font-size:28px}
  /* Deux nouvelles par page, côte à côte, un filet entre elles ; les photos ont la même hauteur et prennent la place libre, sans devenir plus hautes que larges */
  .lect .lect-pages{flex:1 1 auto;display:grid;grid-template-columns:1fr 1fr;grid-template-rows:minmax(170px,1fr) auto;gap:0 49px;max-height:var(--haut,760px)}
  .lect-pages .lect-carte{grid-row:1/3;display:grid;grid-template-columns:1fr;grid-template-rows:subgrid;gap:0;position:relative}
  .lect-pages .lect-carte+.lect-carte::before{content:"";position:absolute;left:-25px;top:0;bottom:0;border-left:1px solid var(--fin)}
  .lect-pages .nw-fig{display:flex;flex-direction:column;min-height:0}
  .lect-pages .nw-fig img{flex:1 1 0;min-height:0;aspect-ratio:auto!important}
  .lect-pages .nw-meta{margin-top:10px}
  .lect-pages .nw-titre{font-size:30px}
  .lect-pages .nw-resume{font-size:17px;margin-top:8px}
  .lect-pages .lect-carte:not(:has(.nw-fig img)) .nw-fig{display:none}          /* sans photo : le texte prend toute la place */
  .lect-pages .lect-carte:not(:has(.nw-fig img)) .lc-txt{grid-row:1/-1;grid-column:1/-1}
  .lect-3{grid-template-columns:repeat(3,1fr)!important;gap:0 37px!important;--haut:640px}
  .lect-3 .lect-carte+.lect-carte::before{left:-19px}
  .lect-3 .nw-titre{font-size:25px}.lect-3 .nw-resume{font-size:16px}
  .lect-pages .lect-carte:not(:has(.nw-fig img)) .nw-meta{margin-top:-4px}
}
/* Fenêtre basse (petit portable) : on resserre pour tout voir sans défiler */
@media (min-width:900px) and (max-height:759px){
  .lect>*{max-width:1180px}
  .lect-haut{padding-top:0}.lect-quand{padding:5px 0}.lect-jour{padding:4px 0}.lect-rail{margin-bottom:12px}
  .lect .lect-pages{grid-template-rows:minmax(150px,1fr) auto}
  .lect-pages .nw-meta{margin:6px 0 3px}.lect-pages .nw-titre{font-size:26px}.lect-pages .nw-resume{font-size:16px;line-height:1.36;margin-top:6px}
  .lect-pages .nw-pied2{margin-top:6px}.lect-pages .lect-risque{margin-top:8px}.lect-3 .nw-titre{font-size:23px}
}
/* Fenêtre haute : l'une sous l'autre, la photo à gauche */
@media (min-width:900px) and (min-height:1100px){
  .lect .lect-2{display:block;max-height:none}
  .lect-2 .lect-carte{grid-template-columns:1.25fr 1fr;grid-template-rows:auto;gap:32px}
  .lect-2 .lect-carte+.lect-carte{margin-top:22px;padding-top:23px;border-top:1px solid var(--fin)}
  .lect-2 .lect-carte+.lect-carte::before{content:none}
  .lect-2 .nw-fig{display:block}.lect-2 .nw-fig img{aspect-ratio:5/4!important}.lect-2 .nw-meta{margin-top:-4px}
  .lect-2 .nw-titre{font-size:36px}.lect-2 .nw-resume{font-size:18px}
  .lect .lect-3{display:block;max-height:none}
  .lect-3 .lect-carte{grid-template-columns:1fr 1.5fr;grid-template-rows:auto;gap:30px}
  .lect-3 .lect-carte+.lect-carte{margin-top:16px;padding-top:17px;border-top:1px solid var(--fin)}
  .lect-3 .lect-carte+.lect-carte::before{content:none}
  .lect-3 .nw-fig{display:block}.lect-3 .nw-fig img{aspect-ratio:3/2!important}.lect-3 .nw-meta{margin-top:-4px}
  .lect-3 .nw-titre{font-size:28px}
}
"""


def js_lecteur() -> str:
    """Le programme de « On rembobine », avec les dessins du temps de la page météo."""
    from climat_page import TEMPS
    return JS_LECTEUR.replace("__TEMPS__", json.dumps(TEMPS, ensure_ascii=False).replace("</", "<\\/"))


TITRE_PAGE = "L'actualité du jour et ses scénarios — Scénario"      # moins de 60 caractères : Google coupe au-delà


def rendre_page(donnees: dict, histo_themes: dict | None = None, registre_themes: dict | None = None) -> str:
    import build_html
    gabarit = GABARIT_FIL.read_text(encoding="utf-8").replace("{{TETE}}", build_html.tete_journal())
    d = date_iso(donnees["genere_le"])
    titre = TITRE_PAGE
    description = f"Les actualités du jour en deux phrases, chacune avec son scénario : publié, prévu ou pas encore. Mis à jour le {jour_complet(d)}."
    page = gabarit
    for cle, val in (("{{TITRE}}", titre), ("{{DESCRIPTION}}", description), ("{{URL}}", URL)):
        page = page.replace(cle, e(val))
    page = page.replace("{{CSS_LECTEUR}}", CSS_LECTEUR).replace("{{JSONLD}}", json_ld(donnees))
    return page.replace("{{CONTENU}}", rendre_fil(donnees))


def maj_sitemap(texte: str, jour: str) -> str:
    """Met la date de modification de actualite.html à jour dans le plan du site (rien si l'entrée est absente)."""
    return re.sub(r"(<loc>" + re.escape(URL) + r"</loc>\s*<lastmod>)[^<]*(</lastmod>)",
                  lambda m: m.group(1) + jour + m.group(2), texte, count=1)


# ---------------------------------------------------------------- programme

ALERTES: list[dict] = []        # étapes ignorées pendant ce passage (voir alertes_pipeline.py)


def etape_sans_bloquer(nom: str, etape, *args):
    """Lance une étape qui s'appuie sur un modèle. Si elle échoue, l'erreur est écrite dans le journal et la page
    se met à jour quand même avec ce qui existe : une réponse inattendue du modèle ne doit pas figer le site."""
    try:
        return etape(*args)
    except Exception as err:        # noqa: BLE001 — jamais bloquant
        print(f"ATTENTION : étape « {nom} » ignorée — {type(err).__name__}: {str(err)[:160]}")
        ALERTES.append(alertes_pipeline.alerte(nom, err))      # affichée dans le tableau de bord privé
        return None


def controler_ecrans(donnees: dict, ecrire: bool) -> None:
    """Dernière étape : les pages écrites se contredisent-elles ? Chaque écart devient une alerte du tableau de bord."""
    import controle_ecrans
    ecarts = etape_sans_bloquer("Contrôle des écrans", controle_ecrans.des_fichiers) or []
    for x in ecarts:
        print(f"ATTENTION : {x}")
    ALERTES.extend(alertes_pipeline.alerte("Cohérence des écrans", x) for x in ecarts)
    if ecrire:
        alertes_pipeline.ecrire(ALERTES + decryptage_publication.alertes_du_jour(donnees["genere_le"][:10]))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dry-run", action="store_true", help="affiche le bilan sans rien écrire")
    ap.add_argument("--sans-modele", action="store_true", help="n'appelle pas le modèle (titres de presse seulement)")
    args = ap.parse_args(argv)

    veille = charger_json(VEILLE, None)
    if not veille:
        print("data/veille-candidats.json introuvable ou illisible : rien à faire.", file=sys.stderr)
        return 1
    donnees = fusionner(charger_json(HISTORIQUE, {}), veille)
    relecture = passage_avec_relecture()
    if not args.sans_modele and not args.dry_run:
        etape_sans_bloquer("Titres traduits", traduire_titres, donnees)
        n = etape_sans_bloquer("Explications", expliquer, donnees)      # à chaque passage : une carte nouvelle n'est jamais montrée brute
        print(f"Explications obtenues : {n or 0}")
        etape_sans_bloquer("Relecture des titres", relire_titres, donnees)      # après les explications : le résumé sert à corriger le titre
        etape_sans_bloquer("Faits anciens", ecarter_anciens, donnees)
        etape_sans_bloquer("Zone et domaine", classer_nouvelles, donnees)
        import quiz_ia                       # à chaque passage : trois questions (facile, moyen, difficile) par actualité importante nouvelle
        etape_sans_bloquer("Quiz", quiz_ia.mettre_a_jour, donnees)
        if not relecture:
            # Les doublons sont cherchés à chaque passage (23 décembre 2026 : des nouvelles déjà montrées revenaient en « Nouveau ») ;
            # l'appel ne part que si les fiches ont changé. La cohérence reste aux passages de 5 h et 13 h.
            if etape_sans_bloquer("Doublons", regrouper_doublons, donnees):
                remonter_dates_doublons(donnees)
                marquer_importance(donnees["jours"].get(donnees["genere_le"], []), une_forcee())
    if not args.sans_modele and not args.dry_run and relecture:
        etape_sans_bloquer("Contrôle de l'actualité", controler_actualite, donnees)   # cohérence (titre, résumé, articles) et doublons ; « À la une » recalculée
    if not args.sans_modele and not args.dry_run and etape_sans_bloquer("Nouvelles dépassées", retirer_depassees, donnees):
        marquer_importance(donnees["jours"].get(donnees["genere_le"], []), une_forcee())
    if doublons_evidents(fiches_a_comparer(donnees)):      # filet gratuit, à chaque passage : une nouvelle déjà montrée ne revient pas en « Nouveau »
        remonter_dates_doublons(donnees)
        marquer_importance(donnees["jours"].get(donnees["genere_le"], []), une_forcee())
    if not args.sans_modele and not args.dry_run:      # après les doublons : une fiche a pu recevoir le titre d'une autre
        import nouvelles_reunies             # toutes les nouvelles réunies sont lues : aucun détail important perdu (30 décembre 2026)
        etape_sans_bloquer("Nouvelles réunies", nouvelles_reunies.mettre_a_jour, donnees)
        etape_sans_bloquer("Relecture des titres changés", relire_titres, donnees)      # seuls les couples changés par une fusion sont relus
        etape_sans_bloquer("Zone et domaine, titres changés", classer_nouvelles, donnees)
        etape_sans_bloquer("Contrôle des étiquettes", relire_etiquettes, donnees)
    etape_sans_bloquer("Contrôle fixe", controle_fixe, donnees)
    rattacher_scenarios(donnees)
    toujours_un_resume(donnees)
    if not args.dry_run and not args.sans_modele:
        import une                           # la une, avant tout ce qui s'en sert : météo, pages, réseaux, Reel
        etape_sans_bloquer("La une", une.choisir, donnees)
    if not args.dry_run:
        for it in (it for liste in donnees["jours"].values() for it in liste):
            if it.get("titre_fr"):
                relu = it.get("titre_relu") == marque_titre(it)
                it["titre_fr"] = titre_sans_piege(it["titre_fr"])
                if relu:                                # simple mise en forme : le texte reste relu
                    it["titre_relu"] = marque_titre(it)
        appel_climat = None
        if not args.sans_modele and os.environ.get("OPENROUTER_API_KEY"):
            appel_climat = _appel_modele(climat.MODELE, os.environ["OPENROUTER_API_KEY"])
        climat.mettre_a_jour(donnees, ecrire=True, appel=appel_climat)   # climat des nouvelles : score du jour (jamais bloquant)
    histo_themes, registre_themes = classer_themes(donnees, avec_modele=not args.sans_modele and not args.dry_run, ecrire=not args.dry_run)
    if not args.dry_run:
        print(f"Photos ajoutées depuis les pages des articles : {completer_images(donnees)}")
        import culture                       # « Monde & Culture » : avant le contrôle des photos, qui regarde aussi les siennes
        etape_sans_bloquer("Monde & Culture", culture.choisir, donnees)
        import photos_site
        etape_sans_bloquer("Texte sur les photos", photos_site.controler, donnees)
        try:
            import point_focal
            print(f"Points focaux calculés : {point_focal.completer(sources_photos(donnees))}")
        except Exception as err:        # noqa: BLE001 — jamais bloquant : sans point focal, cadrage par défaut
            print(f"Points focaux ignorés : {type(err).__name__}: {err}")
    for j in donnees["jours"].values():
        for it in j:
            if (it.get("couverture") or {}).get("etat") == "deja":
                print(f"ATTENTION : doublon sans édition retrouvée — « {it['couverture'].get('titre', '')[:90]} » (à rapprocher à la main)")
    for pb in audit_associations(donnees, dt.date.today()):
        print(f"ATTENTION : association douteuse — {pb}")
    bilan = ", ".join(f"{j} : {len(v)}" for j, v in sorted(donnees["jours"].items(), reverse=True))
    print(f"Sujets par jour — {bilan}")
    if args.dry_run:
        return 0
    if not args.sans_modele:                # un passage sans modèle (essai local) ne dit rien de la chaîne réelle
        alertes_pipeline.ecrire(ALERTES + decryptage_publication.alertes_du_jour(donnees["genere_le"][:10]))
    HISTORIQUE.write_text(json.dumps(donnees, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    try:                                   # pages durables par thème (dossiers/) : avant la page, qui y renvoie ; jamais bloquant
        import dossiers
        print(f"Dossiers publiés : {len(dossiers.ecrire(donnees, registre_themes))}")
    except Exception as err:        # noqa: BLE001
        print(f"Dossiers ignorés : {type(err).__name__}: {err}")
    SORTIE.write_text(typo_page(rendre_page(donnees, histo_themes, registre_themes)), encoding="utf-8")
    EXPORT.write_text(json.dumps(export_plat(donnees), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if SITEMAP.exists():
        SITEMAP.write_text(maj_sitemap(SITEMAP.read_text(encoding="utf-8"), donnees["genere_le"]), encoding="utf-8")
    print(f"Écrit : {HISTORIQUE.relative_to(ROOT)}, {SORTIE.relative_to(ROOT)}")
    try:                                   # flux RSS et encadré de l'accueil : jamais bloquants
        import actualite_diffusion as diffusion
        diffusion.ecrire_flux(donnees)
        diffusion.mettre_a_jour_accueil(donnees)
        import culture
        culture.ecrire(donnees)
        import climat_page
        climat_page.ecrire(donnees)
        import quiz                          # la page suit les questions du jour (data/quiz.json) et les mots du lexique
        quiz.ecrire(donnees["genere_le"])
        print("Écrit : feed-actualite.xml, encadré « L'actualité » de l'accueil")
    except Exception as err:        # noqa: BLE001
        print(f"Diffusion (flux, accueil) ignorée : {type(err).__name__}: {err}")
        ALERTES.append(alertes_pipeline.alerte("Accueil et flux", err))
    controler_ecrans(donnees, ecrire=not args.sans_modele)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
