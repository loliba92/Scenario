"""Veille par flux RSS/Atom publics : capter, regrouper, classer, puis déterminer le domaine et la problématique.

  1. Collecte : ~150 flux (veille_sources.py), TOUS domaines mélangés. Une source en panne est ignorée.
  2. Regroupement : les articles qui parlent du même sujet forment un candidat ; les sujets déjà publiés sont écartés.
  3. Classement : UN SEUL classement, sans domaine, par score sur 100 (couverture, diversité des pays, analyses de
     fond, fraîcheur, nouveauté face aux thèmes déjà traités).
  4. Domaine et problématique (--dossiers, OpenRouter, DeepSeek par défaut) : pour les meilleurs candidats, le modèle
     détermine le domaine d'après le CONTENU du sujet (géopolitique, France, économie, sciences, culture, sport, ou
     aucun), juge si l'issue est ouverte, puis écrit la question, le contexte tiré des articles, les mots-clés et
     trois scénarios en brouillon. Les rubriques des flux ne sont qu'un indice donné au modèle.

Utilisation :
    python3 scripts/edition/veille_flux.py                      # un classement, tous domaines mélangés
    python3 scripts/edition/veille_flux.py --json data/veille-candidats.json
    OPENROUTER_API_KEY=… python3 scripts/edition/veille_flux.py --dossiers 20
"""

import argparse
import gzip
import html
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pedagogie  # noqa: E402
import veille_sources  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
USER_AGENT = "Mozilla/5.0 (compatible; ScenarioVeille/1.0; +https://lesscenarios.fr)"
TIMEOUT = 15
MAX_PAR_SOURCE = 40
AGE_MAX_JOURS = {"actu": 3, "fond": 30, "recherche": 14}
FAMILLES_PROFONDES = {"fond", "recherche"}
FENETRE_VARIETE_JOURS = 14
SCHEMA_VERSION = 1
MODELE_PAR_DEFAUT = "deepseek/deepseek-v4-flash"

GEO, FRANCE, ECO, SCIENCES, CULTURE, SPORT, FUTUR = (
    "geopolitique", "france", "economie", "sciences", "culture", "sport", "grand-futur")
# Les six domaines du site. Le « grand futur » est abandonné comme domaine (décision du 30 novembre 2026) ;
# FUTUR ne sert plus qu'à lire le marquage de quelques flux de fond.
DOMAINES = [GEO, FRANCE, ECO, SCIENCES, CULTURE, SPORT]
LETTRES = {"G": GEO, "F": FRANCE, "E": ECO, "S": SCIENCES, "C": CULTURE, "P": SPORT, "U": FUTUR}
TOUS = "tous"

# Un même média peut avoir plusieurs flux : il ne compte qu'une fois dans la couverture.
ALIAS_MEDIA = {"BBC News": "BBC", "BBC World": "BBC", "The Conversation France": "The Conversation",
               "The Conversation Europe": "The Conversation"}
AGREGATEURS = {"Google News"}  # lus pour repérer des sujets, mais jamais comptés comme média

# Promotions, quiz, jeux concours, horoscopes, programmes TV (« sur quelle chaîne », 21 décembre 2026) : jamais un sujet.
BRUIT = re.compile(r"(?i)cyber monday|black friday|bon plan|french days|soldes|code promo|prix (dingues|cassés)|"
                   r"jusqu.à -\s?\d+ ?%|meilleures offres|\bquiz\b|horoscope|jeu concours|à gagner|"
                   r"newsletter|podcast :|\bread .{3,60} with\b|giveaway|deal(s)? of the|appel aux dons|revue de presse du |"
                   r"programme (tv|télé)|sur quelle chaîne|à quelle heure et sur quelle|où regarder|résumé et diffusions|"
                   r"diffusions? (tv|télé|en direct)|en direct et en streaming")

# Thèmes surveillés pour la variété : un même thème revient vite (IA : 11 éditions sur 79).
THEMES = {
    "ia": r"(?-i:\bIA\b|\bAI\b)|intelligence artificielle|artificial intelligence|OpenAI|Anthropic|Nvidia|ChatGPT|\bLLM\b",
    "chine": r"\bChin(e|a|ese|ois)|Pékin|Beijing|Xi Jinping|Taïwan|Taiwan",
    "russie-ukraine": r"Russi|Ukrain|Poutine|Putin|Zelensk|Kremlin|Kaliningrad",
    "moyen-orient": r"Iran|Israël|Israel|Gaza|Liban|Houthi|Ormuz|Hormuz|Arabie|Syrie|Yémen|Proche-Orient",
    "etats-unis": r"Trump|Maison[- ]Blanche|White House|Washington|Congrès|Congress|\bFed\b",
    "budget-social-france": r"budget|retraite|SMIC|chômage|Lecornu|point d.indice|Parcoursup|sécurité sociale|fonctionnaires",
    "politique-france": r"présidentielle|Assemblée nationale|Sénat|gouvernement français|Macron|Matignon",
    "climat-energie": r"climat|climate|carbone|carbon|nucléaire|nuclear|fusion|énergie|energy|renouvelable|pétrole|gaz\b",
    "sante": r"santé|health|cancer|vaccin|médicament|Ozempic|obésité|hôpital|épidémie",
    "espace": r"espace|space|NASA|Lune\b|Moon|Mars\b|satellite|fusée|rocket|télescope",
    "marches-taux": r"\bBCE\b|\bECB\b|taux d.intérêt|interest rate|inflation|Bourse|marchés financiers|dette",
    "tech-numerique": r"cyber|numérique|réseaux sociaux|social media|robot|semi-conducteur|chip|data center",
    "europe-ue": r"\bUE\b|\bEU\b|Union européenne|European Union|Bruxelles|Brussels|Commission européenne",
    "sport-business": r"Ligue 1|Coupe du monde|World Cup|Olympi|Premier League|Champions League|NBA|rugby|Tour de France",
    "culture-streaming": r"Netflix|Spotify|streaming|cinéma|film|album|concert|série\b",
}
THEMES_RE = {k: re.compile(v, re.I) for k, v in THEMES.items()}


# ---------------------------------------------------------------- sources

def charger_sources(texte=None):
    """Lit le tableau de veille_sources.py → liste de dicts (nom, url, famille, registres, langue, pays, media)."""
    out = []
    for ligne in (texte or veille_sources.SOURCES_TEXTE).strip().splitlines():
        ligne = ligne.strip()
        if not ligne or ligne.startswith("#"):
            continue
        nom, url, famille, regs, langue, pays = [x.strip() for x in ligne.split("|")]
        registres = {TOUS} if "T" in regs else {LETTRES[c] for c in regs if c in LETTRES}
        media = re.sub(r"\s*\(.*\)$", "", nom.split(" — ")[0])
        media = ALIAS_MEDIA.get(media, media)
        out.append({"nom": nom, "url": url, "famille": famille, "registres": registres,
                    "langue": langue, "pays": pays, "media": media})
    return out


SOURCES = charger_sources()


# ---------------------------------------------------------------- lecture

def _texte(el):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", el or ""))).strip()


def _date(txt):
    if not txt:
        return None
    txt = txt.strip()
    try:
        d = parsedate_to_datetime(txt)
    except (TypeError, ValueError):
        try:
            d = datetime.fromisoformat(txt.replace("Z", "+00:00"))
        except ValueError:
            return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    maintenant = datetime.now(timezone.utc)
    if d > maintenant + timedelta(hours=1):          # article daté de demain par son site (27 décembre 2026) : il est d'aujourd'hui, sans passer devant tout le monde
        d = maintenant.replace(hour=0, minute=0, second=0, microsecond=0)
    return d


def _local(tag):
    return tag.rsplit("}", 1)[-1]


_EXT_IMAGE = re.compile(r"\.(?:jpe?g|png|webp|gif)(?:[?#]|$)", re.I)


def image_de_l_article(el):
    """Image jointe à un article de flux (media:content, media:thumbnail ou enclosure de type image), ou "".
    Quand le flux propose la même photo en plusieurs largeurs, la plus grande (28 décembre 2026 : la première faisait 140 pixels)."""
    def largeur(x):
        return int(x.get("width")) if (x.get("width") or "").isdigit() else 0

    for x in el.iter():
        nom, url = _local(x.tag), (x.get("url") or "").strip()
        if not url.startswith(("http://", "https://")):
            continue
        genre = (x.get("type") or "").lower()
        if nom == "thumbnail" and "mrss" in x.tag:
            return url
        if nom == "content" and "mrss" in x.tag and (x.get("medium") == "image" or genre.startswith("image/")
                                                       or (not x.get("medium") and not genre and _EXT_IMAGE.search(url))):
            base = url.split("?")[0].rsplit("/", 1)[0]
            autres = [y for y in el.iter() if y.tag == x.tag and largeur(y) and (y.get("url") or "").strip().startswith(base)]
            return max(autres, key=largeur).get("url").strip() if autres else url
        if nom == "enclosure" and (genre.startswith("image/") or (not genre and _EXT_IMAGE.search(url))):
            return url
    return ""


def parser_flux(xml_bytes):
    """[{'titre','lien','date','resume','image'}] depuis un flux RSS 2.0, RSS 1.0 (RDF) ou Atom.
    Lève ET.ParseError si le XML est invalide."""
    racine = ET.fromstring(xml_bytes)
    out = []
    for el in racine.iter():
        if _local(el.tag) not in ("item", "entry"):
            continue
        champs, lien = {}, ""
        for enfant in el:
            nom = _local(enfant.tag)
            if nom == "link":
                lien = lien or (enfant.get("href") or (enfant.text or "")).strip()
            elif nom not in champs:
                champs[nom] = enfant.text or ""
        titre = _texte(champs.get("title"))
        if not titre:
            continue
        d = _date(champs.get("pubDate") or champs.get("published") or champs.get("updated") or champs.get("date"))
        out.append({"titre": titre, "lien": lien, "date": d,
                    "resume": _texte(champs.get("description") or champs.get("summary") or "")[:300],
                    "image": image_de_l_article(el)})
    return out


def lire_source(source, maintenant=None):
    """Articles récents d'une source, ou None si elle est indisponible (distinct d'une source vide)."""
    maintenant = maintenant or datetime.now(timezone.utc)
    limite = maintenant - timedelta(days=AGE_MAX_JOURS[source["famille"]])
    try:
        req = Request(source["url"], headers={"User-Agent": USER_AGENT})
        with urlopen(req, timeout=TIMEOUT) as r:
            donnees = r.read()
        if donnees[:2] == b"\x1f\x8b":      # certains serveurs (Vie-publique) répondent compressé sans qu'on l'ait demandé
            donnees = gzip.decompress(donnees)
        articles = parser_flux(donnees)
    except Exception as e:  # réseau, blocage, XML invalide
        print(f"[veille] {source['nom']} indisponible : {type(e).__name__}", file=sys.stderr)
        return None
    garde = []
    for a in articles[:MAX_PAR_SOURCE]:
        if a["date"] is not None and a["date"] < limite:
            continue
        if BRUIT.search(a["titre"]):
            continue
        if source["media"] in AGREGATEURS:  # Google News ajoute « - Média » en fin de titre
            a["titre"] = re.sub(r"\s+[-–]\s+[^-–]{2,40}$", "", a["titre"])
        a.update(source=source["nom"], media=source["media"], famille=source["famille"],
                 langue=source["langue"], pays=source["pays"], registres=source["registres"])
        garde.append(a)
    return garde


def lire_sources(sources, lecteur=lire_source):
    """Lit en parallèle. Renvoie (articles, noms_des_sources_en_panne)."""
    with ThreadPoolExecutor(max_workers=12) as pool:
        resultats = list(pool.map(lecteur, sources))
    articles, pannes = [], []
    for s, lot in zip(sources, resultats):
        if lot is None:
            pannes.append(s["nom"])
        else:
            articles += lot
    return articles, pannes


# ---------------------------------------------------------------- regroupement

def _racines_defaut(texte):
    import generate_hot_topics as ht
    return ht._racines(texte)


def _seuils_defaut():
    import generate_hot_topics as ht
    return ht.MIN_RACINES_COMMUNES, ht.PART_RACINES_COMMUNES


MOIS_DATES = ("janvier février mars avril mai juin juillet août septembre octobre novembre décembre "
              "january february march april may june july august september october november december")


def _racines_de_date(racines) -> set:
    """Racines qui ne disent que la date (mois français et anglais, années) : elles ne rapprochent pas deux titres
    (« Loi du 16 décembre 2026… missions » et « APOD: 2026 December 23… Missing » avaient été réunis, 23 décembre 2026)."""
    return set().union(*(racines(m) for m in MOIS_DATES.split()))


def regrouper(articles, racines=None, min_communes=None, part=None):
    """Un groupe = un sujet. Deux titres sont du même sujet s'ils partagent assez de racines de mots
    (même règle que l'anti-doublon). Un index par racine évite de comparer chaque article à tous."""
    racines = racines or _racines_defaut
    if min_communes is None or part is None:
        d_min, d_part = _seuils_defaut()
        min_communes = d_min if min_communes is None else min_communes
        part = d_part if part is None else part
    groupes, index = [], {}
    dates = _racines_de_date(racines)
    for a in articles:
        r = {m for m in racines(a["titre"]) if m not in dates and not re.fullmatch(r"(19|20)\d\d", m)}
        cible = None
        if r:
            vus = {}
            for mot in r:
                for i in index.get(mot, ()):
                    vus[i] = vus.get(i, 0) + 1
            for i, n in sorted(vus.items(), key=lambda kv: -kv[1]):
                g = groupes[i]
                if n >= min_communes and n / min(len(r), len(g["_racines"])) >= part:
                    cible = g
                    break
        if cible is None:
            cible = {"titre": a["titre"], "articles": [], "_racines": r}
            groupes.append(cible)
            for mot in r:
                index.setdefault(mot, []).append(len(groupes) - 1)
        cible["articles"].append(a)
    return groupes


def _plier(mot):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", mot.lower()) if unicodedata.category(c) != "Mn")


def _titre_du_groupe(articles):
    """Titre le plus lisible : français de préférence, jamais un « EN DIRECT », de longueur médiane."""
    candidats = [a for a in articles if not re.match(r"(?i)\s*(en direct|live)\b", a["titre"])] or articles
    fr = [a for a in candidats if a["langue"] == "fr"] or candidats
    fr = sorted(fr, key=lambda a: len(a["titre"]))
    return fr[len(fr) // 2]["titre"]


def theme_de(texte):
    for nom, motif in THEMES_RE.items():
        if motif.search(texte or ""):
            return nom
    return None


def ecarter_deja_traites(groupes, titres_publies, meme=None):
    """(nouveaux, deja_traites) selon les éditions déjà publiées (même test que l'anti-doublon)."""
    if meme is None:
        import generate_hot_topics as ht
        meme = ht.meme_sujet
    nouveaux, vus = [], []
    for g in groupes:
        connu = next((t for t in titres_publies if meme(g["titre"], t)), None)
        if connu:
            g["deja_traite"] = connu
            vus.append(g)
        else:
            nouveaux.append(g)
    return nouveaux, vus


# ---------------------------------------------------------------- priorisation

POIDS = {"couverture": 40, "diversite": 10, "profondeur": 20, "fraicheur": 15, "nouveaute": 15}
assert sum(POIDS.values()) == 100


def themes_recents(editions, aujourdhui, jours=FENETRE_VARIETE_JOURS):
    """{theme: nombre d'éditions publiées sur ce thème dans les `jours` derniers jours}.
    `editions` = [(AAAA-MM-JJ, titre)]."""
    limite = (aujourdhui - timedelta(days=jours)).isoformat()
    compte = {}
    for d, titre in editions:
        if limite <= d < aujourdhui.isoformat():
            t = theme_de(titre)
            if t:
                compte[t] = compte.get(t, 0) + 1
    return compte


def noter(groupe, recents, maintenant):
    """Complète le groupe : medias, pays, theme, indice de rubrique et score détaillé (0-100).
    Le score ne dépend d'AUCUN domaine : il mesure la force du sujet (couverture, diversité, profondeur, fraîcheur,
    nouveauté). Le domaine est déterminé ensuite, d'après le contenu du sujet (voir problematiser)."""
    arts = groupe["articles"]
    independants = [a for a in arts if a["media"] not in AGREGATEURS]
    medias = sorted({a["media"] for a in independants})
    pays = sorted({a["pays"] for a in independants})
    familles = sorted({a["famille"] for a in arts})
    groupe["titre"] = _titre_du_groupe(arts)
    groupe["medias"], groupe["pays"], groupe["familles"] = medias, pays, familles
    groupe["theme"] = theme_de(groupe["titre"] + " " + " ".join(a["resume"] for a in arts[:3]))
    dates = [a["date"] for a in arts if a["date"]]
    groupe["date"] = max(dates) if dates else None

    # Indice seulement (jamais une décision) : les rubriques des flux d'où viennent les articles.
    compte = {}
    for a in arts:
        for r in a["registres"]:
            if r in DOMAINES:
                compte[r] = compte.get(r, 0) + 1
    groupe["registres_probables"] = [r for r, _ in sorted(compte.items(), key=lambda kv: -kv[1])][:3]

    de_fond = bool(set(familles) & FAMILLES_PROFONDES)
    s = {}
    s["couverture"] = round(POIDS["couverture"] * min(len(medias), 6) / 6, 1)
    s["diversite"] = round(POIDS["diversite"] * min(len(pays), 4) / 4, 1)
    s["profondeur"] = POIDS["profondeur"] if de_fond else 0
    if groupe["date"]:
        age = (maintenant - groupe["date"]).total_seconds() / 86400
        s["fraicheur"] = 15 if age < 1 else 10 if age < 2 else 6 if age < 3 else 3
    else:
        s["fraicheur"] = 6
    if de_fond:
        s["fraicheur"] = max(s["fraicheur"], 9)  # un sujet de fond ne vieillit pas en trois jours
    nb_theme = recents.get(groupe["theme"], 0) if groupe["theme"] else 0
    s["nouveaute"] = max(0, POIDS["nouveaute"] - 7 * nb_theme)
    groupe["saturation_theme"] = {"theme": groupe["theme"], "editions_14j": nb_theme}
    groupe["score"] = {**s, "total": round(sum(s.values()), 1)}
    return groupe


def retenable(g):
    """Au moins deux médias indépendants, ou une source de fond : un titre isolé n'est pas un sujet."""
    return len(g["medias"]) >= 2 or bool(set(g["familles"]) & FAMILLES_PROFONDES)


# Places réservées à la France (demande du propriétaire, 24 décembre 2026) : en plus du classement général, où il faut faire mieux
# que le dernier retenu (environ 60 sur 100), un sujet français entre dès SCORE_MIN_FRANCE. Un sujet purement français perd des
# points de « diversité de pays » : sans ces places, il restait dehors.
PLACES_FRANCE = 20
SCORE_MIN_FRANCE = 45
DEPARTEMENTS = ("Seine-Saint-Denis|Hauts-de-Seine|Val-de-Marne|Val-d.Oise|Seine-et-Marne|Yvelines|Essonne|Île-de-France|Hauts-de-France|Pas-de-Calais|Bouches-du-Rhône|"
                "Haute-Garonne|Gironde|Loire-Atlantique|Ille-et-Vilaine|Finistère|Morbihan|Côtes-d.Armor|Seine-Maritime|Alpes-Maritimes|Hérault|Isère|Haute-Savoie|"
                "Bas-Rhin|Haut-Rhin|Meurthe-et-Moselle|Puy-de-Dôme|Pyrénées-Atlantiques|Pyrénées-Orientales|Dordogne|Vendée|Maine-et-Loire|Indre-et-Loire|"
                "Occitanie|Normandie|Nouvelle-Aquitaine|Auvergne|Alsace|Polynésie française|Wallis-et-Futuna|Saint-Pierre-et-Miquelon")
PARLE_DE_FRANCE = re.compile(rf"\b(?:{DEPARTEMENTS}|\w+\.gouv\.fr|"
                    r"France|[Ff]rançais(?:e|es)?|Paris(?:ien\w*)?|Macron|Matignon|Élysée|Lecornu|Marseille|Lyon|Toulouse|"
                    r"Nantes|Lille|Bordeaux|Strasbourg|Corse|Bretagne|Mayotte|Guadeloupe|Martinique|Guyane|La Réunion|Nouvelle-Calédonie|SNCF|EDF|"
                    r"Le Pen|Mélenchon|Bardella|LFI|Bercy|[Pp]résidentielle 2027|Glucksmann|Retailleau|Attal|Édouard Philippe|Darmanin|Wauquiez|"
                    r"Ruffin|Zemmour|Bayrou|Hollande|Sarkozy|Lisnard|Barrot)\b")


def concerne_la_france(groupe):
    """Sujet français repris par au moins deux médias (ni culture ni sport, que la météo « France » ne compte pas)."""
    if len(groupe["medias"]) < 2 or groupe.get("registres_probables", [])[:1] in (["culture"], ["sport"]):
        return False
    return bool(PARLE_DE_FRANCE.search(f'{groupe["titre"]} {groupe["articles"][0].get("resume") or ""}'))


def places_france(classes, limite, places):
    """Les `limite` premiers du classement, puis jusqu'à `places` sujets français au-delà, dès SCORE_MIN_FRANCE."""
    france = [g for g in classes[limite:] if g["score"]["total"] >= SCORE_MIN_FRANCE and concerne_la_france(g)]
    return classes[:limite] + france[:places]


# Places réservées à la culture (propriétaire, 31 décembre 2026) : une revue d'art ou de musique est souvent seule à raconter un sujet, que la règle
# des deux médias écartait toujours. Le modèle choisit avec la consigne de la page « Monde & Culture » (culture.reperer).
PLACES_CULTURE = 3


def places_culture(tous, retenus, choisir):
    """Les sujets de culture restés hors du classement que `choisir(sujets)` désigne, du meilleur au moins bon."""
    pris = {id(g) for g in retenus}
    reste = {f"c{g['rang']}": g for g in tous if id(g) not in pris and g["registres_probables"][:1] == ["culture"] and "actu" in g["familles"]}
    ids = choisir([{"id": i, "titre": g["titre"], "resume": g["articles"][0].get("resume") or "", "liens": [a["lien"] for a in g["articles"]]} for i, g in reste.items()])
    return retenus + sorted((reste[i] for i in ids[:PLACES_CULTURE] if i in reste), key=lambda g: g["rang"])


def prioriser(groupes, recents, maintenant, limite=30, garder=retenable):
    notes = [noter(g, recents, maintenant) for g in groupes]
    notes = [g for g in notes if garder(g)]
    notes.sort(key=lambda g: (-g["score"]["total"], -(g["date"].timestamp() if g["date"] else 0)))
    for rang, g in enumerate(notes, 1):
        g["rang"] = rang
    return notes[:limite]


def identifiant(titre):
    s = re.sub(r"[^a-z0-9]+", "-", re.sub(r"[àâä]", "a", re.sub(r"[éèêë]", "e", titre.lower())))
    return s.strip("-")[:60]


# ---------------------------------------------------------------- sortie JSON

def a_lire(articles, maximum=12):
    """Une adresse par média, douze au plus : matière du Décryptage. Certains médias refusent les lecteurs automatiques ; avec les trois seuls
    liens montrés au public, un sujet couvert par dix médias restait illisible (25 décembre 2026)."""
    par_media = {}
    for a in articles:
        if (a.get("lien") or "").startswith("https://"):
            par_media.setdefault(a.get("media") or a.get("source"), a["lien"])
    return list(par_media.values())[:maximum]


def articles_du_titre_d_abord(g):
    """L'article dont vient le titre, puis les plus proches de lui. Le 29 décembre 2026, un groupe mêlait trois cyberattaques : les huit articles
    gardés parlaient d'une autre que le titre, et la nouvelle (le vol de données du cadastre) a été écartée comme contradictoire."""
    mots = _racines_defaut(g["titre"])
    return sorted(g["articles"], key=lambda a: (a["titre"] != g["titre"], -len(mots & _racines_defaut(a["titre"]))))


def candidats_json(groupes, nb_articles, pannes, nb_sources, aujourdhui, deja_traites=()):
    """Document `data/veille-candidats.json` (schéma décrit dans docs/veille-flux.md)."""
    return {
        "version": SCHEMA_VERSION,
        "genere_le": aujourdhui.isoformat(),
        "registre": TOUS,
        "sources": {"configurees": nb_sources, "en_panne": sorted(pannes), "articles_lus": nb_articles},
        "poids_du_score": POIDS,
        "candidats": [{
            "id": identifiant(g["titre"]),
            "rang": g["rang"],
            "titre_brut": g["titre"],
            "score": g["score"],
            "theme": g["theme"],
            "saturation_theme": g["saturation_theme"],
            "registres_probables": g["registres_probables"],
            "medias": g["medias"],
            "pays": g["pays"],
            "familles": g["familles"],
            "date_la_plus_recente": g["date"].isoformat() if g["date"] else None,
            "articles": [{"source": a["source"], "titre": a["titre"], "lien": a["lien"],
                          "date": a["date"].isoformat() if a["date"] else None, "resume": a["resume"],
                          **({"image": a["image"]} if a.get("image") else {})}
                         for a in articles_du_titre_d_abord(g)[:8]],
            "a_lire": a_lire(g["articles"]),
            "dossier": g.get("dossier"),
        } for g in groupes],
        "deja_traites": [{"titre_brut": g["titre"], "edition_existante": g["deja_traite"]}
                         for g in list(deja_traites)[:20]],
    }


CHAMPS_CANDIDAT = {"id", "rang", "titre_brut", "score", "theme", "saturation_theme", "registres_probables",
                   "medias", "pays", "familles", "date_la_plus_recente", "articles", "dossier"}
CHAMPS_DOSSIER = {"retenu", "motif_ecart", "note_enjeu", "importance", "doublon_de", "accroche", "question", "rationnel", "contexte",
                  "mots_cles", "scenarios", "a_verifier", "horizon", "registre"}


def valider_candidats(doc):
    """Liste d'erreurs de structure (vide si le document respecte le schéma)."""
    e = []
    for cle in ("version", "genere_le", "registre", "sources", "poids_du_score", "candidats", "deja_traites"):
        if cle not in doc:
            e.append(f"champ manquant : {cle}")
    if e:
        return e
    rangs = []
    for c in doc["candidats"]:
        manque = CHAMPS_CANDIDAT - set(c)
        if manque:
            e.append(f"candidat {c.get('id')} : champs manquants {sorted(manque)}")
            continue
        rangs.append(c["rang"])
        if not 0 <= c["score"]["total"] <= 100:
            e.append(f"candidat {c['id']} : score hors de 0-100")
        d = c["dossier"]
        if d is not None:
            m = CHAMPS_DOSSIER - set(d)
            if m:
                e.append(f"candidat {c['id']} : dossier incomplet {sorted(m)}")
            elif d["retenu"] and not str(d["rationnel"]).startswith("La question"):
                e.append(f"candidat {c['id']} : le rationnel doit commencer par « La question : »")
            elif d["retenu"] and set(d["scenarios"]) != {"favorable", "stable", "degrade"}:
                e.append(f"candidat {c['id']} : trois scénarios attendus (favorable, stable, degrade)")
    if rangs != sorted(rangs) or len(set(rangs)) != len(rangs):
        e.append("rangs non croissants ou en double")
    return e


# ---------------------------------------------------------------- problématique (modèle)

DEFINITIONS_DOMAINES = {
    GEO: "geopolitique : conflits, diplomatie, rapports de force entre États. Pas de politique intérieure.",
    FRANCE: "france : politique, institutions, société en France. Le monde extérieur seulement s'il touche la France.",
    ECO: "economie : marchés, monnaies, dette, matières premières, entreprises ; un indicateur chiffré est au centre.",
    SCIENCES: "sciences : recherche, espace, médecine, énergie, climat, IA. Un résultat de recherche seul n'est pas un sujet : il faut un enjeu qui se tranche en trois scénarios.",
    CULTURE: "culture : arts, cinéma, musique, livres, médias, industries culturelles. Pas de décès ni de vie privée.",
    SPORT: "sport : enjeux sportifs ou économiques, jamais la vie privée des sportifs ; pas un résultat de match.",
}
LOT_DOSSIERS = 12   # candidats par appel au modèle
IMPORTANCE_FORCE = 4      # importance 4 ou 5 : on trouve absolument une problématique (2e demande si le modèle a refusé)
IMPORTANCE_SOUPLE = 3     # importance 3 : on se force aussi, mais sans passer outre les limites de rythme


def prompt_problematique(candidats, aujourdhui, existants=(), forcer=False):
    lignes = [
        *(["MISSION PRIORITAIRE : ces sujets ont été jugés IMPORTANTS (importance 4 ou 5). Pour chacun, 'retenu' doit être true : "
           "trouve une problématique à issue ouverte (les suites de l'événement : décision attendue, réaction, seuil, échéance), "
           "avec 'registre' choisi parmi les domaines (jamais « aucun »). Renvoie un dossier complet.", ""] if forcer else []),
        "Tu prépares les sujets d'un site d'analyse prospective français, « Scénario ». Chaque édition pose UNE "
        "problématique à issue ouverte, qui se tranche en trois scénarios chiffrables : favorable, stable, dégradé. "
        f"Nous sommes le {aujourdhui.isoformat()}.",
        "",
        "Les candidats ci-dessous sont des sujets repérés dans la presse, TOUS domaines mélangés. Pour chacun, "
        "décide d'abord à quel domaine il appartient, d'après son contenu (les rubriques des médias ne sont qu'un "
        "indice, souvent faux), puis s'il fait un bon sujet, puis renvoie son dossier. N'utilise QUE les faits "
        "présents dans les articles fournis : aucun chiffre ni date inventés ; ce qui manque va dans 'a_verifier'.",
        "- 'registre' : le domaine, l'un de : " + ", ".join(DOMAINES) + ", ou « aucun » si le sujet ne relève d'aucun "
        "(faits divers, météo, vie privée, consommation, etc.). Définitions :",
        *[f"    · {d}" for d in DEFINITIONS_DOMAINES.values()],
        "- 'importance' : entier de 1 à 5 = le POIDS de l'actualité pour un lecteur français, sans aucun rapport avec la "
        "facilité d'en faire un scénario. 5 = événement majeur (attentat de masse, guerre qui bascule, crise financière, décision "
        "d'État historique) ; 4 = important (décision, résultat ou choc aux conséquences larges et durables) ; 3 = notable ; "
        "2 = secondaire ; 1 = anecdote (animal, fait divers local, people). Un chien écrasé vaut 1, un attentat de masse vaut 5. "
        "Une curiosité ou une histoire insolite reste à 1 ou 2, même si toute la presse la raconte (des robots qui « se marient ») : demande-toi "
        "ce qu'elle change concrètement, et pour combien de personnes. "
        "Sois sévère : la plupart des articles du jour valent 1 ou 2. Exceptions : un sondage, une décision ou une annonce qui "
        "touche la présidentielle de 2027, le budget de l'État ou le fonctionnement des institutions françaises vaut au moins 3, "
        "même si peu de médias le reprennent ; il vaut 4 quand il change le rapport de force entre les favoris (par exemple "
        "un sondage qui donne un favori battu au second tour). La mort d'une personnalité très connue du grand public en France "
        "(artiste, écrivain, sportif, responsable politique) vaut au moins 3 : ce n'est pas du « people », même si elle relève "
        "de la culture ou du sport ; la vie privée ou les rumeurs sur une célébrité restent à 1 ou 2. "
        "L'adoption définitive d'une loi par le Parlement (vote final de l'Assemblée nationale ou du Sénat, ou promulgation) vaut "
        "au moins 3 : c'est une décision qui s'applique à tous, même si peu de médias la reprennent. Un danger annoncé ou en cours "
        "qui touche une grande partie de la France (tempête, inondation, canicule, neige, panne ou grève générale des transports) vaut 4 : "
        "les gens doivent s'y préparer, même s'il n'a encore fait aucun dégât ; 3 s'il se limite à une région, 1 ou 2 pour la météo ordinaire. Le fond l'emporte sur le décor : une condamnation pour racisme, une violence ou "
        "une affaire de justice vaut plus qu'un résultat sportif ou une sortie culturelle, même si elle a lieu dans un stade ou sur une scène. Juge le poids de l'information si elle se confirme, pas seulement "
        "le bruit qu'elle fait aujourd'hui.",
        "- Si 'importance' vaut 4 ou 5 : 'retenu' DOIT être true. Cherche la problématique à issue ouverte la plus solide "
        "(une conséquence à venir, une décision attendue, un seuil, une échéance), même si le fait de départ est un événement "
        "du jour ou un fait divers : la question porte alors sur ses suites. Et 'registre' ne peut pas être « aucun » : choisis "
        "le domaine le plus proche. Si 'importance' vaut 3 : fais l'effort de trouver une problématique ; false seulement si "
        "aucune n'existe vraiment.",
        "- 'note_enjeu' : entier de 0 à 5. 5 = mécanisme de fond clair ET au moins un indicateur chiffré qui permet de "
        "trancher entre trois scénarios (taux, prix, effectifs, dates butoirs…) ; 3 = enjeu réel mais peu mesurable ; "
        "0 = fait divers, polémique, déclaration, personne, résultat. Sois sévère : la plupart des articles du jour valent 0 à 2.",
        "- 'retenu' : true si l'issue est réellement ouverte et s'il y a un mécanisme de fond (pas un simple "
        "événement du jour, un fait divers, un résultat sportif, un décès, une annonce déjà tranchée). Sinon false et "
        "'motif_ecart' en une phrase.",
        "- 'doublon_de' : si ce sujet pose la même problématique ou raconte le même événement qu'un des TITRES DÉJÀ EN FILE OU "
        "PUBLIÉS listés en fin de message, recopie ce titre exactement ; sinon null. Deux sujets sont des doublons s'ils ont les "
        "mêmes acteurs et le même enjeu, même si l'angle, la langue ou les mots diffèrent.",
        "- 'accroche' : une QUESTION de 60 à 110 caractères, compréhensible sans avoir suivi l'actualité, sujet réel "
        "dans les premiers mots, un seul deux-points au plus, aucun acronyme inconnu. " + pedagogie.REGLE_SUJET,
        "- 'question' : la problématique à issue ouverte en UNE phrase précise, avec l'horizon.",
        "- 'rationnel' : commence par « La question : » suivi de la question elle-même, précise, avec l'horizon (jamais "
        "« l'issue est ouverte car… »), puis pourquoi l'issue est ouverte (forces en présence, ce qui ferait pencher vers "
        "chaque scénario), puis l'enjeu pour un lecteur français. Pas d'adjectif de mise en scène (« brûlant », « crucial »).",
        "- 'contexte' : 3 à 5 phrases de FAITS tirés des articles (déclencheur daté, acteurs, chiffres). Pas d'opinion.",
        "- 'mots_cles' : 4 à 8 requêtes précises pour retrouver des articles (noms propres, lieux, chiffres).",
        "- 'scenarios' : {\"favorable\",\"stable\",\"degrade\"}, 2 phrases chacune, avec un repère chiffrable ou daté quand les articles en donnent un.",
        "- 'a_verifier' : ce qu'il faut recouper avant rédaction. 'horizon' : court (<1 an), moyen (1-5 ans), long (5-30 ans).",
        "",
        'Renvoie un JSON unique {"dossiers":[{"id","registre","retenu","motif_ecart","importance","note_enjeu","accroche","question","rationnel",'
        '"contexte","mots_cles","scenarios","a_verifier","horizon"}]}, un dossier par candidat, dans le même ordre. '
        "Pour un candidat écarté, les autres champs restent présents mais peuvent être vides.",
        "",
        "CANDIDATS :",
    ]
    for c in candidats:
        indice = f" ; rubriques des médias : {', '.join(c['registres_probables'])}" if c.get("registres_probables") else ""
        lignes.append(f"\n[{c['id']}] {c['titre_brut']}  (médias : {', '.join(c['medias'][:6])}{indice})")
        for a in c["articles"][:5]:
            lignes.append(f"  - {a['source']} : {a['titre']}" + (f" — {a['resume'][:200]}" if a["resume"] else ""))
    if existants:
        lignes += ["", "TITRES DÉJÀ EN FILE OU PUBLIÉS (pour 'doublon_de') :", *[f"- {t}" for t in existants]]
    return "\n".join(lignes)


def liste_mots_cles(valeur):
    """Mots-clés propres, sans doublon. Le modèle renvoie parfois un TEXTE (« Espagne, élections, Vox ») au lieu d'une
    liste : on le découpe sur « ; » « , » et les retours à la ligne, au lieu de l'éclater en lettres (défaut du
    1er décembre 2026 : des sujets sont entrés avec des mots-clés réduits à des caractères)."""
    if isinstance(valeur, str):
        morceaux = re.split(r"[;,\n]", valeur)
    elif isinstance(valeur, (list, tuple)):
        morceaux = [m for x in valeur for m in (re.split(r"[;\n]", x) if isinstance(x, str) else [str(x)])]
    else:
        morceaux = []
    vus, out = set(), []
    for m in morceaux:
        m = m.strip(" \t\"'«»-•")
        if len(m) >= 2 and m.lower() not in vus:
            vus.add(m.lower())
            out.append(m)
    return out


def _dossier_propre(d):
    dossier = {k: d.get(k) for k in CHAMPS_DOSSIER}
    dossier["retenu"] = bool(dossier["retenu"])
    try:
        dossier["note_enjeu"] = max(0, min(5, int(dossier["note_enjeu"])))
    except (TypeError, ValueError):
        dossier["note_enjeu"] = 0
    try:
        dossier["importance"] = max(1, min(5, int(dossier["importance"])))
    except (TypeError, ValueError):
        dossier["importance"] = 1
    dossier["mots_cles"] = liste_mots_cles(dossier["mots_cles"])
    dd = str(dossier["doublon_de"] or "").strip()
    dossier["doublon_de"] = dd if dd and dd.lower() not in ("null", "none", "aucun", "non") else None
    sc = dossier["scenarios"] or {}
    dossier["scenarios"] = {k: sc.get(k, "") for k in ("favorable", "stable", "degrade")}
    if dossier["retenu"] and not str(dossier["rationnel"] or "").startswith("La question"):
        dossier["retenu"], dossier["motif_ecart"] = False, "rationnel sans problématique explicite"
    return dossier


def problematiser(doc, nombre, modele, api_key, aujourdhui, appeler=None, lot=LOT_DOSSIERS, existants=(), connus=None):
    """Ajoute le champ `dossier` (domaine déterminé par le modèle, issue ouverte ou non, problématique, scénarios)
    aux `nombre` meilleurs candidats, par lots. `appeler(prompt, modele, cle)` renvoie le JSON déjà décodé
    (injectable pour les tests)."""
    if appeler is None:
        import enrich_sujets as en
        appeler = lambda p, m, k: en._appeler_avec_reprises(  # noqa: E731
            p, m, k, temperature=0.3, max_tokens=12000, timeout=240)
    choisis = doc["candidats"][:nombre]
    # Un sujet déjà examiné au passage précédent (même identifiant, dossier avec importance) n'est pas redemandé au modèle.
    reutilises = set()
    for c in choisis:
        ancien = (connus or {}).get(c["id"])
        if ancien and isinstance(ancien, dict) and ancien.get("importance") and not c.get("dossier"):
            c["dossier"] = dict(ancien)
            reutilises.add(c["id"])
    doc["dossiers_reutilises"] = len(reutilises)
    # Deux passes : un candidat que le modèle a oublié dans sa réponse est redemandé une fois.
    for _ in range(2):
        restants = [c for c in choisis if not c.get("dossier")]
        for i in range(0, len(restants), lot):
            morceau = restants[i:i + lot]
            reponse = appeler(prompt_problematique(morceau, aujourdhui, existants), modele, api_key)
            if isinstance(reponse, tuple):  # (contenu, usage) pour _appeler_avec_reprises
                reponse = reponse[0]
            par_id = {d.get("id"): d for d in reponse.get("dossiers", []) if isinstance(d, dict)}
            for c in morceau:
                if c["id"] in par_id:
                    c["dossier"] = _dossier_propre(par_id[c["id"]])
    # Les sujets importants sans problématique : une seconde demande, qui impose d'en trouver une.
    # On ne remplace le dossier que si la nouvelle réponse est retenue ; sinon on garde la première (et son motif).
    refuses = [c for c in choisis if c.get("dossier") and c["dossier"]["importance"] >= IMPORTANCE_FORCE
               and not c["dossier"]["retenu"] and c["id"] not in reutilises]
    for i in range(0, len(refuses), lot):
        morceau = refuses[i:i + lot]
        try:
            reponse = appeler(prompt_problematique(morceau, aujourdhui, existants, forcer=True), modele, api_key)
        except Exception:  # noqa: BLE001 — jamais bloquant : on garde la première réponse
            continue
        if isinstance(reponse, tuple):
            reponse = reponse[0]
        par_id = {d.get("id"): d for d in (reponse or {}).get("dossiers", []) if isinstance(d, dict)}
        for c in morceau:
            if c["id"] in par_id:
                neuf = _dossier_propre(par_id[c["id"]])
                if neuf["retenu"]:
                    neuf["importance"] = max(neuf["importance"], c["dossier"]["importance"])
                    c["dossier"] = neuf
    return doc


# ---------------------------------------------------------------- regroupement des mêmes événements par le modèle

POOL_FUSION = 80          # meilleurs sujets dont le modèle regroupe les doublons
MAX_ARTICLES_FUSIONNES = 60


def prompt_fusion(items):
    lignes = [
        "Voici des sujets repérés dans la presse aujourd'hui (titres en français ou en anglais). Plusieurs racontent le "
        "MÊME événement ou la MÊME histoire (par exemple dix articles sur le résultat d'une même élection, ou la même "
        "frontière fermée vue par deux médias). Regroupe ceux-là.",
        "Règles : ne regroupe que les sujets qui ont les mêmes acteurs ET le même fait déclencheur. Deux événements "
        "différents d'un même pays, ou deux angles très différents d'un même thème, restent séparés. En cas de doute, ne "
        "regroupe pas.",
        'Renvoie un JSON unique {"groupes": [["g3","g17"],["g5","g9","g22"]]} : uniquement les regroupements de 2 sujets '
        "ou plus, chaque identifiant au plus une fois. {\"groupes\": []} s'il n'y a aucun doublon.",
        "",
        "SUJETS :",
    ]
    for it in items:
        lignes.append(f"[{it['id']}] {it['titre']}  ({it['medias']} média(s))")
    return "\n".join(lignes)


def demander_fusions(items, modele, api_key, appeler=None):
    """Demande au modèle quels sujets racontent le même événement. Renvoie une liste de listes d'identifiants."""
    if appeler is None:
        import enrich_sujets as en
        appeler = lambda p, m, k: en._appeler_avec_reprises(  # noqa: E731
            p, m, k, temperature=0.1, max_tokens=4000, timeout=180)
    reponse = appeler(prompt_fusion(items), modele, api_key)
    if isinstance(reponse, tuple):
        reponse = reponse[0]
    return (reponse or {}).get("groupes") or []


def appliquer_fusions(groupes, listes):
    """Réunit les groupes que le modèle donne comme un même événement. Identifiants inconnus ou répétés ignorés ;
    une fusion qui dépasserait MAX_ARTICLES_FUSIONNES est refusée. Renvoie (nouveaux groupes, fusions appliquées)."""
    par_id = {f"g{i + 1}": g for i, g in enumerate(groupes)}
    pris, absorbes, appliquees = set(), set(), []
    for liste in listes:
        if not isinstance(liste, (list, tuple)):
            continue
        ids = [i for i in liste if i in par_id and i not in pris]
        if len(ids) < 2:
            continue
        tete = par_id[ids[0]]
        if sum(len(par_id[i]["articles"]) for i in ids) > MAX_ARTICLES_FUSIONNES:
            continue
        for i in ids:
            pris.add(i)
        for i in ids[1:]:
            tete["articles"] = tete["articles"] + par_id[i]["articles"]
            absorbes.add(i)
        appliquees.append([par_id[i]["titre"] for i in ids])
    return [g for i, g in par_id.items() if i not in absorbes], appliquees


# ---------------------------------------------------------------- orchestration

def veille(aujourdhui=None, limite=40, lecteur=lire_source, editions=None, sources=None, fusion=None, france=0, culture=None):
    """Lit TOUS les flux une fois, regroupe, écarte le déjà traité, note et classe : un seul classement, tous domaines
    mélangés. Le domaine de chaque sujet n'est PAS décidé ici : il l'est par le modèle (problematiser).
    `fusion(items)` (facultatif) renvoie les listes d'identifiants qui racontent le même événement : les groupes sont
    alors réunis avant le classement final (voir demander_fusions)."""
    import controle_doublon as cd
    aujourdhui = aujourdhui or date.today()
    maintenant = datetime.now(timezone.utc)
    sources = SOURCES if sources is None else sources
    articles, pannes = lire_sources(sources, lecteur)
    editions = cd.editions_publiees() if editions is None else editions
    nouveaux, vus = ecarter_deja_traites(regrouper(articles), [t for _, t in editions])
    recents = themes_recents(editions, aujourdhui)
    fusions = []
    if fusion is not None:
        tout = prioriser(nouveaux, recents, maintenant, len(nouveaux))
        # Les sujets français qui peuvent prendre une place réservée passent eux aussi par le regroupement : sinon la même
        # nouvelle reviendrait en double (le report de la présidentielle, déjà retenu, 24 décembre 2026).
        pool = places_france(tout, POOL_FUSION, 2 * PLACES_FRANCE if france else 0)
        items = [{"id": f"g{i + 1}", "titre": g["titre"], "medias": len(g["medias"])} for i, g in enumerate(pool)]
        pris = {id(g) for g in pool}
        reste = [g for g in nouveaux if id(g) not in pris]      # hors du lot regroupé : encore candidats aux places France
        nouveaux, fusions = appliquer_fusions(pool, fusion(items))
        nouveaux = nouveaux + reste
    tous = prioriser(nouveaux, recents, maintenant, len(nouveaux), garder=lambda g: True)
    classes = places_france([g for g in tous if retenable(g)], limite, france)
    if culture is not None:
        classes = sorted(places_culture(tous, classes, culture), key=lambda g: g["rang"])
    doc = candidats_json(classes, len(articles), pannes, len(sources), aujourdhui, vus)
    doc["fusions"] = fusions
    return doc


def bloc_prompt(doc, limite=15):
    """Texte à joindre à un prompt de sélection de sujets. Vide si aucun candidat."""
    if not doc["candidats"]:
        return ""
    lignes = ["Sujets repérés dans la presse (flux publics, plusieurs médias combinés, classés par score de 0 à 100 : "
              "couverture, diversité des pays, analyses de fond, fraîcheur, nouveauté face aux thèmes déjà traités). "
              "Ce ne sont que des pistes : vérifier chaque fait et ne garder que les sujets dont l'issue reste "
              "ouverte et qui ont un mécanisme de fond, pas seulement un événement du jour :"]
    for c in doc["candidats"][:limite]:
        sat = c["saturation_theme"]
        note = f" ⚠ thème « {sat['theme']} » déjà traité {sat['editions_14j']} fois en 14 jours" if sat["editions_14j"] >= 2 else ""
        fond = " [analyse de fond]" if set(c["familles"]) & FAMILLES_PROFONDES else ""
        lignes.append(f"- ({c['score']['total']:.0f}) {c['titre_brut']} — {len(c['medias'])} média(s) : "
                      f"{', '.join(c['medias'][:5])}{fond}{note}")
    return "\n".join(lignes)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--limite", type=int, default=30, help="candidats gardés dans le JSON")
    p.add_argument("--json", metavar="CHEMIN", help="écrit le document JSON des candidats")
    p.add_argument("--dossiers", type=int, nargs="?", const=8, default=0, metavar="N",
                   help="formule la problématique des N meilleurs candidats (OpenRouter, clé requise)")
    p.add_argument("--model", default=MODELE_PAR_DEFAUT)
    args = p.parse_args(argv)
    doc = veille(limite=args.limite)
    if args.dossiers:
        cle = os.environ.get("OPENROUTER_API_KEY")
        if not cle:
            print("ERREUR : OPENROUTER_API_KEY absent de l'environnement.", file=sys.stderr)
            return 1
        problematiser(doc, args.dossiers, args.model, cle, date.today())
    erreurs = valider_candidats(doc)
    for e in erreurs:
        print(f"SCHÉMA : {e}", file=sys.stderr)
    s = doc["sources"]
    print(f"{s['articles_lus']} article(s) lus, {len(s['en_panne'])} source(s) en panne sur {s['configurees']}, "
          f"{len(doc['deja_traites'])} sujet(s) déjà traité(s) écartés.\n")
    print(bloc_prompt(doc, args.limite) or "Aucun candidat (sources indisponibles ?).")
    if args.json:
        Path(args.json).write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nÉcrit : {args.json}")
    return 1 if erreurs else 0


if __name__ == "__main__":
    sys.exit(main())
