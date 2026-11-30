"""Veille par flux RSS/Atom publics : regrouper, prioriser, puis formuler la problématique.

Quatre étapes, les trois premières sans modèle ni clé :
  1. Collecte : ~150 flux (veille_sources.py), une source en panne est simplement ignorée.
  2. Regroupement : les articles qui parlent du même sujet forment un candidat ;
     les sujets déjà publiés sont écartés.
  3. Priorisation : score sur 100 (couverture, diversité, profondeur, fraîcheur,
     adéquation au registre, nouveauté face aux thèmes déjà traités) ; sortie JSON
     `data/veille-candidats.json` (schéma : docs/veille-flux.md).
  4. Problématique (--dossiers, OpenRouter, DeepSeek par défaut) : pour les meilleurs
     candidats, une question à issue ouverte, un contexte tiré des articles, des mots-clés,
     trois scénarios en brouillon ; un candidat sans issue ouverte est écarté avec son motif.

Utilisation :
    python3 scripts/edition/veille_flux.py                      # classement, tous registres
    python3 scripts/edition/veille_flux.py --registre sciences --json data/veille-candidats.json
    OPENROUTER_API_KEY=… python3 scripts/edition/veille_flux.py --registre grand-futur --dossiers
"""

import argparse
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
REGISTRES = [GEO, FRANCE, ECO, SCIENCES, CULTURE, SPORT, FUTUR]
LETTRES = {"G": GEO, "F": FRANCE, "E": ECO, "S": SCIENCES, "C": CULTURE, "P": SPORT, "U": FUTUR}
TOUS = "tous"
REGISTRES_DE_FOND = {FUTUR, SCIENCES}

# Un même média peut avoir plusieurs flux : il ne compte qu'une fois dans la couverture.
ALIAS_MEDIA = {"BBC News": "BBC", "BBC World": "BBC", "The Conversation France": "The Conversation",
               "The Conversation Europe": "The Conversation"}
AGREGATEURS = {"Google News"}  # lus pour repérer des sujets, mais jamais comptés comme média

# Promotions, quiz, jeux concours, horoscopes : jamais un sujet.
BRUIT = re.compile(r"(?i)cyber monday|black friday|bon plan|french days|soldes|code promo|prix (dingues|cassés)|"
                   r"jusqu.à -\s?\d+ ?%|meilleures offres|\bquiz\b|horoscope|jeu concours|à gagner|"
                   r"newsletter|podcast :|\bread .{3,60} with\b|giveaway|deal(s)? of the")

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


def sources_du_registre(registre, sources=None):
    sources = SOURCES if sources is None else sources
    if registre in (None, TOUS):
        return list(sources)
    # Un généraliste ne nourrit pas le registre « grand futur » (les titres du jour n'y ont pas leur place).
    return [s for s in sources
            if registre in s["registres"] or (TOUS in s["registres"] and registre != FUTUR)]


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
    return d


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def parser_flux(xml_bytes):
    """[{'titre','lien','date','resume'}] depuis un flux RSS 2.0, RSS 1.0 (RDF) ou Atom.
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
                    "resume": _texte(champs.get("description") or champs.get("summary") or "")[:300]})
    return out


def lire_source(source, maintenant=None):
    """Articles récents d'une source, ou None si elle est indisponible (distinct d'une source vide)."""
    maintenant = maintenant or datetime.now(timezone.utc)
    limite = maintenant - timedelta(days=AGE_MAX_JOURS[source["famille"]])
    try:
        req = Request(source["url"], headers={"User-Agent": USER_AGENT})
        with urlopen(req, timeout=TIMEOUT) as r:
            articles = parser_flux(r.read())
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


def regrouper(articles, racines=None, min_communes=None, part=None):
    """Un groupe = un sujet. Deux titres sont du même sujet s'ils partagent assez de racines de mots
    (même règle que l'anti-doublon). Un index par racine évite de comparer chaque article à tous."""
    racines = racines or _racines_defaut
    if min_communes is None or part is None:
        d_min, d_part = _seuils_defaut()
        min_communes = d_min if min_communes is None else min_communes
        part = d_part if part is None else part
    groupes, index = [], {}
    for a in articles:
        r = racines(a["titre"])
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


_ENTITE = re.compile(r"[A-ZÀ-Ý][\wÀ-ÿ'’-]{3,}|[A-Z]{3,}")
ENTITES_BANALES = {"france", "paris", "europe", "monde", "londres", "washington", "etats", "unis", "union", "president",
                   "premier", "ministre", "gouvernement", "english", "news", "live", "direct", "comment", "pourquoi",
                   "what", "when", "will", "with", "from", "this", "that", "after", "ukraine", "russie", "russia",
                   "israel", "chine", "china", "trump", "macron", "gaza", "iran", "africa", "afrique"}
MAX_GROUPES_PAR_ENTITE = 4   # au-delà, le nom est trop courant pour prouver que deux titres parlent du même fait
MAX_ARTICLES_FUSIONNES = 30


def _entites(titre):
    out = set()
    for i, m in enumerate(titre.split()):
        if i == 0:
            continue  # majuscule de début de phrase
        for e in _ENTITE.findall(m):
            e = _plier(e.strip("'’-"))
            if len(e) >= 5 and e not in ENTITES_BANALES:
                out.add(e)
    return out


def _entites_du_groupe(g):
    """Noms propres qui reviennent dans les titres du groupe (au moins un titre sur trois)."""
    compte = {}
    for a in g["articles"]:
        for e in _entites(a["titre"]):
            compte[e] = compte.get(e, 0) + 1
    seuil = max(1, len(g["articles"]) // 3)
    return {e for e, n in compte.items() if n >= seuil}


def fusionner_par_entites(groupes):
    """Deuxième passe : un petit groupe rejoint le groupe le plus gros avec lequel il partage un nom propre RARE
    (Sánchez, Duterte, Sarkozy…). Sert à réunir un même événement relaté dans deux langues, que la comparaison de
    mots rate. Pas de réaction en chaîne : un groupe qui en a absorbé un autre ne peut plus être absorbé."""
    ordre = sorted(range(len(groupes)), key=lambda i: -len(groupes[i]["articles"]))
    ent = {i: _entites_du_groupe(groupes[i]) for i in ordre}
    par_nom = {}
    for i in ordre:
        for e in ent[i]:
            par_nom.setdefault(e, []).append(i)
    absorbe_par, tetes = {}, set()
    for i in ordre:
        meilleur, force = None, 0
        for e in ent[i]:
            idx = par_nom[e]
            if len(idx) > MAX_GROUPES_PAR_ENTITE:
                continue
            for j in idx:
                if j == i or j in absorbe_par or ordre.index(j) > ordre.index(i):
                    continue
                if len(groupes[j]["articles"]) + len(groupes[i]["articles"]) > MAX_ARTICLES_FUSIONNES:
                    continue
                n = len(ent[i] & ent[j])
                if n > force:
                    meilleur, force = j, n
        if meilleur is not None and i not in tetes:
            absorbe_par[i] = meilleur
            tetes.add(meilleur)
            groupes[meilleur]["articles"] += groupes[i]["articles"]
    return [g for i, g in enumerate(groupes) if i not in absorbe_par]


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

POIDS = {"couverture": 35, "diversite": 10, "profondeur": 20, "fraicheur": 10, "adequation": 15, "nouveaute": 10}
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


def noter(groupe, registre, recents, maintenant):
    """Complète le groupe : medias, pays, theme, registres_probables et score détaillé (0-100)."""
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

    compte = {}
    for a in arts:
        for r in a["registres"]:
            if r != TOUS:
                compte[r] = compte.get(r, 0) + 1
    groupe["registres_probables"] = [r for r, _ in sorted(compte.items(), key=lambda kv: -kv[1])][:3]

    de_fond = bool(set(familles) & FAMILLES_PROFONDES)
    s = {}
    s["couverture"] = round(POIDS["couverture"] * min(len(medias), 6) / 6, 1)
    s["diversite"] = round(POIDS["diversite"] * min(len(pays), 4) / 4, 1)
    # Profondeur : l'analyse de fond compte plein pour les registres de fond, moitié pour les autres.
    s["profondeur"] = POIDS["profondeur"] if de_fond and registre in REGISTRES_DE_FOND else (
        POIDS["profondeur"] * 0.5 if de_fond else 0)
    if groupe["date"]:
        age = (maintenant - groupe["date"]).total_seconds() / 86400
        s["fraicheur"] = 10 if age < 1 else 7 if age < 2 else 4 if age < 3 else 2
    else:
        s["fraicheur"] = 4
    if de_fond and registre in REGISTRES_DE_FOND:
        s["fraicheur"] = max(s["fraicheur"], 6)  # un sujet de fond ne vieillit pas en trois jours
    # Médias qui ont classé ce sujet dans la RUBRIQUE du registre (flux de rubrique, pas un généraliste).
    if registre in (None, TOUS):
        groupe["medias_rubrique"] = medias
        part = max([len({a["media"] for a in independants if r in a["registres"]}) / max(len(medias), 1)
                    for r in REGISTRES], default=0)
    else:
        groupe["medias_rubrique"] = sorted({a["media"] for a in independants if registre in a["registres"]})
        part = len(groupe["medias_rubrique"]) / max(len(medias), 1)
    s["adequation"] = round(POIDS["adequation"] * part, 1)
    nb_theme = recents.get(groupe["theme"], 0) if groupe["theme"] else 0
    s["nouveaute"] = max(0, POIDS["nouveaute"] - 5 * nb_theme)
    groupe["saturation_theme"] = {"theme": groupe["theme"], "editions_14j": nb_theme}
    groupe["score"] = {**s, "total": round(sum(s.values()), 1)}
    return groupe


def retenable(g):
    """Au moins deux médias indépendants, ou une source de fond : un titre isolé n'est pas un sujet."""
    return len(g["medias"]) >= 2 or bool(set(g["familles"]) & FAMILLES_PROFONDES)


def prioriser(groupes, registre, recents, maintenant, limite=30):
    notes = [noter(g, registre, recents, maintenant) for g in groupes]
    notes = [g for g in notes if retenable(g)]
    notes.sort(key=lambda g: (-g["score"]["total"], -(g["date"].timestamp() if g["date"] else 0)))
    for rang, g in enumerate(notes, 1):
        g["rang"] = rang
    return notes[:limite]


def identifiant(titre):
    s = re.sub(r"[^a-z0-9]+", "-", re.sub(r"[àâä]", "a", re.sub(r"[éèêë]", "e", titre.lower())))
    return s.strip("-")[:60]


# ---------------------------------------------------------------- sortie JSON

def candidats_json(groupes, registre, nb_articles, pannes, nb_sources, aujourdhui, deja_traites=()):
    """Document `data/veille-candidats.json` (schéma décrit dans docs/veille-flux.md)."""
    return {
        "version": SCHEMA_VERSION,
        "genere_le": aujourdhui.isoformat(),
        "registre": registre or TOUS,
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
            "medias_rubrique": g["medias_rubrique"],
            "preuves_rubrique": g.get("preuves_rubrique"),
            "pays": g["pays"],
            "familles": g["familles"],
            "date_la_plus_recente": g["date"].isoformat() if g["date"] else None,
            "articles": [{"source": a["source"], "titre": a["titre"], "lien": a["lien"],
                          "date": a["date"].isoformat() if a["date"] else None, "resume": a["resume"]}
                         for a in g["articles"][:8]],
            "dossier": g.get("dossier"),
        } for g in groupes],
        "deja_traites": [{"titre_brut": g["titre"], "edition_existante": g["deja_traite"]}
                         for g in list(deja_traites)[:20]],
    }


CHAMPS_CANDIDAT = {"id", "rang", "titre_brut", "score", "theme", "saturation_theme", "registres_probables",
                   "medias", "medias_rubrique", "pays", "familles", "date_la_plus_recente", "articles", "dossier"}
CHAMPS_DOSSIER = {"retenu", "motif_ecart", "note_enjeu", "accroche", "question", "rationnel", "contexte",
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

REGLE_REGISTRE = {
    GEO: "- Registre géopolitique : conflits, diplomatie, rapports de force entre États. Pas de politique intérieure.",
    FRANCE: "- Registre actualité française : politique, institutions, société en France. Le monde extérieur seulement s'il touche la France.",
    ECO: "- Registre économie et finance : marchés, monnaies, dette, matières premières, entreprises ; un indicateur chiffré est au centre.",
    SCIENCES: "- Registre sciences : recherche, espace, médecine, énergie, climat, IA. Un résultat de recherche seul n'est pas un sujet : il faut un enjeu qui se tranche en trois scénarios.",
    CULTURE: "- Registre culture : arts, cinéma, musique, livres, médias, industries culturelles. Pas de décès ni de vie privée.",
    SPORT: "- Registre sport : enjeux sportifs ou économiques, jamais la vie privée des sportifs ; pas un résultat de match.",
    FUTUR: "- Registre grand futur : tendance de fond à 5-30 ans (technologie, démographie, ressources, espace, IA, recherche). "
           "'horizon' doit être moyen ou long ; au conditionnel, avec une vraie incertitude. Un événement de la semaine n'est pas un grand futur.",
}


def prompt_problematique(candidats, registre, aujourdhui):
    lignes = [
        "Tu prépares les sujets d'un site d'analyse prospective français, « Scénario ». Chaque édition pose UNE "
        "problématique à issue ouverte, qui se tranche en trois scénarios chiffrables : favorable, stable, dégradé. "
        f"Nous sommes le {aujourdhui.isoformat()}. Registre visé : {registre or 'tous'}.",
        "",
        "Pour chaque candidat ci-dessous (articles de presse réels, titres et résumés), décide s'il fait un bon sujet, "
        "puis renvoie son dossier. N'utilise QUE les faits présents dans les articles fournis : aucun chiffre ni date "
        "inventés ; ce qui manque va dans 'a_verifier'.",
        "- 'note_enjeu' : entier de 0 à 5. 5 = mécanisme de fond clair ET au moins un indicateur chiffré qui permet de "
        "trancher entre trois scénarios (taux, prix, effectifs, dates butoirs…) ; 3 = enjeu réel mais peu mesurable ; "
        "0 = fait divers, polémique, déclaration, personne, résultat. Sois sévère : la plupart des articles du jour valent 0 à 2.",
        "- 'retenu' : true seulement si l'issue est réellement ouverte et s'il y a un mécanisme de fond (pas un simple "
        "événement du jour, un fait divers, un résultat sportif, un décès, une annonce déjà tranchée). Sinon false et "
        "'motif_ecart' en une phrase.",
        "- 'accroche' : une QUESTION de 60 à 110 caractères, compréhensible sans avoir suivi l'actualité, sujet réel "
        "dans les premiers mots, un seul deux-points au plus, aucun acronyme inconnu.",
        "- 'question' : la problématique à issue ouverte en UNE phrase précise, avec l'horizon.",
        "- 'rationnel' : commence par « La question : » suivi de la question elle-même, précise, avec l'horizon (jamais "
        "« l'issue est ouverte car… »), puis pourquoi l'issue est ouverte (forces en présence, ce qui ferait pencher vers "
        "chaque scénario), puis l'enjeu pour un lecteur français. Pas d'adjectif de mise en scène (« brûlant », « crucial »).",
        "- 'contexte' : 3 à 5 phrases de FAITS tirés des articles (déclencheur daté, acteurs, chiffres). Pas d'opinion.",
        "- 'mots_cles' : 4 à 8 requêtes précises pour retrouver des articles (noms propres, lieux, chiffres).",
        "- 'scenarios' : {\"favorable\",\"stable\",\"degrade\"}, 2 phrases chacune, avec un repère chiffrable ou daté quand les articles en donnent un.",
        "- 'a_verifier' : ce qu'il faut recouper avant rédaction. 'horizon' : court (<1 an), moyen (1-5 ans), long (5-30 ans).",
        "- 'registre' : l'un de geopolitique, france, economie, sciences, culture, sport, grand-futur. Si le sujet "
        "ne relève pas du registre visé, mets retenu à false et motif_ecart « autre registre ».",
        REGLE_REGISTRE.get(registre, ""),
        "",
        'Renvoie un JSON unique {"dossiers":[{"id","retenu","motif_ecart","note_enjeu","accroche","question","rationnel","contexte",'
        '"mots_cles","scenarios","a_verifier","horizon","registre"}]}, un dossier par candidat, dans le même ordre. '
        "Pour un candidat écarté, les autres champs restent présents mais peuvent être vides.",
        "",
        "CANDIDATS :",
    ]
    for c in candidats:
        lignes.append(f"\n[{c['id']}] {c['titre_brut']}  (médias : {', '.join(c['medias'][:6])})")
        for a in c["articles"][:5]:
            lignes.append(f"  - {a['source']} : {a['titre']}" + (f" — {a['resume'][:200]}" if a["resume"] else ""))
    return "\n".join(lignes)


def problematiser(doc, nombre, modele, api_key, aujourdhui, appeler=None):
    """Ajoute le champ `dossier` aux `nombre` meilleurs candidats. `appeler(prompt, modele, cle)` renvoie
    le JSON déjà décodé (injectable pour les tests)."""
    if appeler is None:
        import enrich_sujets as en
        appeler = lambda p, m, k: en._appeler_avec_reprises(  # noqa: E731
            p, m, k, temperature=0.3, max_tokens=12000, timeout=240)
    choisis = doc["candidats"][:nombre]
    if not choisis:
        return doc
    reponse = appeler(prompt_problematique(choisis, doc["registre"], aujourdhui), modele, api_key)
    if isinstance(reponse, tuple):  # (contenu, usage) pour _appeler_avec_reprises
        reponse = reponse[0]
    par_id = {d.get("id"): d for d in reponse.get("dossiers", []) if isinstance(d, dict)}
    for c in choisis:
        d = par_id.get(c["id"])
        if d is None:
            continue
        dossier = {k: d.get(k) for k in CHAMPS_DOSSIER}
        dossier["retenu"] = bool(dossier["retenu"])
        try:
            dossier["note_enjeu"] = max(0, min(5, int(dossier["note_enjeu"])))
        except (TypeError, ValueError):
            dossier["note_enjeu"] = 0
        dossier["mots_cles"] = list(dossier["mots_cles"] or [])
        sc = dossier["scenarios"] or {}
        dossier["scenarios"] = {k: sc.get(k, "") for k in ("favorable", "stable", "degrade")}
        if dossier["retenu"] and not str(dossier["rationnel"] or "").startswith("La question"):
            dossier["retenu"], dossier["motif_ecart"] = False, "rationnel sans problématique explicite"
        c["dossier"] = dossier
    return doc


# ---------------------------------------------------------------- affectation à un registre

MAX_MEDIAS_GRAND_FUTUR = 5
REGISTRES_RUBRIQUE = [GEO, FRANCE, ECO, SCIENCES, CULTURE, SPORT]  # ordre de préférence à égalité


def affecter_registres(groupes):
    """Chaque sujet va dans UN SEUL registre : celui où le plus de médias l'ont classé dans leur rubrique
    (flux de rubrique : « international », « sport », « économie »…). Un généraliste ne compte pas.
    Évite que le même grand titre du jour revienne dans tous les registres. Le grand futur est un cas à part :
    il regroupe les sujets traités par une source de fond ou de recherche (un sujet peut y figurer aussi)."""
    par_registre = {r: [] for r in REGISTRES}
    for g in groupes:
        independants = [a for a in g["articles"] if a["media"] not in AGREGATEURS]
        preuves = {r: len({a["media"] for a in independants if r in a["registres"]}) for r in REGISTRES_RUBRIQUE}
        g["preuves_rubrique"] = preuves
        meilleur = max(REGISTRES_RUBRIQUE, key=lambda r: (preuves[r], -REGISTRES_RUBRIQUE.index(r)))
        if preuves[meilleur] >= 2:
            g["registre_affecte"] = meilleur
            par_registre[meilleur].append(g)
        else:
            g["registre_affecte"] = None
        # Grand futur : traité par une source de fond ou de recherche ET pas une nouvelle que tout le monde couvre
        # (cinq médias ou plus = actualité du jour, pas une tendance).
        if ({a["famille"] for a in g["articles"]} & FAMILLES_PROFONDES
                and any(FUTUR in a["registres"] for a in g["articles"])
                and len({a["media"] for a in independants}) < MAX_MEDIAS_GRAND_FUTUR):
            par_registre[FUTUR].append(g)
    return par_registre


# ---------------------------------------------------------------- orchestration

def veille_jour(aujourdhui=None, limite=25, lecteur=lire_source, editions=None, sources=None):
    """Une seule lecture de tous les flux, puis un document de candidats par registre (dict registre -> document)."""
    import controle_doublon as cd
    aujourdhui = aujourdhui or date.today()
    maintenant = datetime.now(timezone.utc)
    sources = SOURCES if sources is None else sources
    articles, pannes = lire_sources(sources, lecteur)
    editions = cd.editions_publiees() if editions is None else editions
    nouveaux, vus = ecarter_deja_traites(fusionner_par_entites(regrouper(articles)), [t for _, t in editions])
    recents = themes_recents(editions, aujourdhui)
    docs = {}
    for registre, groupes in affecter_registres(nouveaux).items():
        classes = prioriser(groupes, registre, recents, maintenant, limite)
        docs[registre] = candidats_json(classes, registre, len(articles), pannes, len(sources), aujourdhui, vus)
    return docs


def veille(registre=None, aujourdhui=None, limite=30, **kw):
    """Document de candidats d'un registre, ou (registre=None) de tous les registres réunis, triés par score."""
    docs = veille_jour(aujourdhui, limite, **kw)
    if registre not in (None, TOUS):
        return docs[registre]
    fusion = dict(next(iter(docs.values())))
    vus, cands = set(), []
    for d in docs.values():
        for c in d["candidats"]:
            if c["id"] not in vus:
                vus.add(c["id"])
                cands.append(c)
    cands.sort(key=lambda c: -c["score"]["total"])
    for i, c in enumerate(cands, 1):
        c["rang"] = i
    fusion.update(registre=TOUS, candidats=cands[:limite])
    return fusion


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
    p.add_argument("--registre", choices=REGISTRES, default=None)
    p.add_argument("--limite", type=int, default=30, help="candidats gardés dans le JSON")
    p.add_argument("--json", metavar="CHEMIN", help="écrit le document JSON des candidats")
    p.add_argument("--dossiers", type=int, nargs="?", const=8, default=0, metavar="N",
                   help="formule la problématique des N meilleurs candidats (OpenRouter, clé requise)")
    p.add_argument("--model", default=MODELE_PAR_DEFAUT)
    args = p.parse_args(argv)
    doc = veille(args.registre, limite=args.limite)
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
