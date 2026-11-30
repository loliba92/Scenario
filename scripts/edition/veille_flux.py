"""Veille par flux RSS/Atom publics : plusieurs sources combinées pour proposer des sujets.

Pourquoi : la recherche web d'un modèle ramène toujours les mêmes sujets. Ici, des
médias différents sont lus directement, regroupés par sujet, et classés selon le
nombre de sources indépendantes qui en parlent.

Deux familles de sources :
- « actu » : médias généralistes (titres du jour) ; un sujet repris par plusieurs
  médias indépendants passe devant un sujet isolé ;
- « fond » : analyses, recherche, séries de données ; elles servent aux registres de
  fond (mardi « Grand futur », vendredi sciences) et donnent de la profondeur.

Lecture seule, sans clé, sans modèle. Une source en panne est ignorée : la veille
continue avec les autres. Les sujets déjà publiés sont écartés (même test que
l'anti-doublon des sujets chauds).

Utilisation :
    python3 scripts/edition/veille_flux.py                  # tous registres
    python3 scripts/edition/veille_flux.py --registre sciences
"""

import argparse
import html
import re
import sys
import xml.etree.ElementTree as ET
from urllib.parse import quote_plus
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))

USER_AGENT = "Mozilla/5.0 (compatible; ScenarioVeille/1.0; +https://lesscenarios.fr)"
TIMEOUT = 15
MAX_PAR_SOURCE = 40
AGE_MAX_JOURS = {"actu": 3, "fond": 30}
TOUS = "tous"

# Registres (même vocabulaire que sujets-prioritaires.md).
GEO, FRANCE, ECO, SCIENCES, CULTURE, SPORT, FUTUR = (
    "geopolitique", "france", "economie", "sciences", "culture", "sport", "grand-futur")
REGISTRES = [GEO, FRANCE, ECO, SCIENCES, CULTURE, SPORT, FUTUR]


def _gn(requete):
    """Flux Google News (français) pour une requête de mots-clés."""
    q = quote_plus(requete)
    return f"https://news.google.com/rss/search?q={q}&hl=fr&gl=FR&ceid=FR:fr"


# nom, url, famille, registres couverts (TOUS = tous les registres d'actualité)
SOURCES = [
    ("Le Monde — une", "https://www.lemonde.fr/rss/une.xml", "actu", {TOUS}),
    ("Le Monde — international", "https://www.lemonde.fr/international/rss_full.xml", "actu", {GEO}),
    ("Le Monde — économie", "https://www.lemonde.fr/economie/rss_full.xml", "actu", {ECO}),
    ("Libération", "https://www.liberation.fr/arc/outboundfeeds/rss-all/", "actu", {TOUS}),
    ("France Info", "https://www.francetvinfo.fr/titres.rss", "actu", {TOUS}),
    ("France 24", "https://www.france24.com/fr/rss", "actu", {GEO, FRANCE}),
    ("RFI", "https://www.rfi.fr/fr/rss", "actu", {GEO}),
    ("Courrier international", "https://www.courrierinternational.com/feed/all/rss.xml", "actu", {GEO, CULTURE}),
    ("BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml", "actu", {GEO, ECO}),
    ("Financial Times", "https://www.ft.com/rss/home/international", "actu", {ECO, GEO}),
    ("Banque centrale européenne", "https://www.ecb.europa.eu/rss/press.html", "actu", {ECO}),
    ("Google News — à la une", "https://news.google.com/rss?hl=fr&gl=FR&ceid=FR:fr", "actu", {TOUS}),
    ("Google News — sport", _gn("sport"), "actu", {SPORT}),
    ("Google News — culture", _gn("culture cinéma musique"), "actu", {CULTURE}),
    ("Google News — économie", _gn("économie finance marchés"), "actu", {ECO}),
    ("Google News — sciences", _gn("sciences recherche découverte"), "actu", {SCIENCES, FUTUR}),
    ("Ars Technica", "https://arstechnica.com/feed/", "actu", {SCIENCES, FUTUR}),
    ("Hacker News", "https://hnrss.org/frontpage", "actu", {FUTUR}),
    ("Le Monde — sciences", "https://www.lemonde.fr/sciences/rss_full.xml", "fond", {SCIENCES, FUTUR}),
    ("Le Monde — idées", "https://www.lemonde.fr/idees/rss_full.xml", "fond", {FUTUR, FRANCE, ECO}),
    ("The Conversation France", "https://theconversation.com/fr/articles.atom", "fond", {FUTUR, SCIENCES, FRANCE, ECO, GEO}),
    ("Nature", "https://www.nature.com/nature.rss", "fond", {SCIENCES, FUTUR}),
    ("Science", "https://www.science.org/rss/news_current.xml", "fond", {SCIENCES, FUTUR}),
    ("Our World in Data", "https://ourworldindata.org/atom.xml", "fond", {FUTUR, SCIENCES, ECO}),
]


def _sources_du_registre(registre):
    if registre in (None, TOUS):
        return list(SOURCES)
    out = []
    for nom, url, famille, regs in SOURCES:
        if registre in regs or (TOUS in regs and registre != FUTUR):
            out.append((nom, url, famille, regs))
    return out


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
    """Renvoie [{'titre', 'lien', 'date' (datetime|None), 'resume'}] depuis un flux
    RSS 2.0, RSS 1.0 (RDF) ou Atom. Lève ET.ParseError si le XML est invalide."""
    racine = ET.fromstring(xml_bytes)
    out = []
    for el in racine.iter():
        if _local(el.tag) not in ("item", "entry"):
            continue
        champs = {}
        lien = ""
        for enfant in el:
            nom = _local(enfant.tag)
            if nom == "link":
                lien = lien or (enfant.get("href") or (enfant.text or "")).strip()
            elif nom not in champs:
                champs[nom] = enfant.text or ""
        titre = _texte(champs.get("title"))
        if not titre:
            continue
        date = _date(champs.get("pubDate") or champs.get("published")
                     or champs.get("updated") or champs.get("date"))
        resume = _texte(champs.get("description") or champs.get("summary") or "")[:300]
        out.append({"titre": titre, "lien": lien, "date": date, "resume": resume})
    return out


def lire_source(source, maintenant=None):
    """Articles récents d'une source, ou [] si elle est indisponible."""
    nom, url, famille, _ = source
    maintenant = maintenant or datetime.now(timezone.utc)
    limite = maintenant - timedelta(days=AGE_MAX_JOURS[famille])
    try:
        req = Request(url, headers={"User-Agent": USER_AGENT})
        with urlopen(req, timeout=TIMEOUT) as r:
            articles = parser_flux(r.read())
    except Exception as e:  # réseau, blocage, XML invalide : on continue sans cette source
        print(f"[veille] {nom} indisponible : {type(e).__name__}", file=sys.stderr)
        return []
    garde = []
    for a in articles[:MAX_PAR_SOURCE]:
        if a["date"] is not None and a["date"] < limite:
            continue
        # Google News ajoute « - Média » à la fin du titre : on le retire.
        a["titre"] = re.sub(r"\s+[-–]\s+[^-–]{2,40}$", "", a["titre"]) if nom.startswith("Google News") else a["titre"]
        a.update(source=nom, famille=famille)
        garde.append(a)
    return garde


def lire_sources(sources, lecteur=lire_source):
    """Lit les sources en parallèle. `lecteur` est injectable pour les tests."""
    with ThreadPoolExecutor(max_workers=8) as pool:
        resultats = list(pool.map(lecteur, sources))
    return [a for lot in resultats for a in lot]


# ---------------------------------------------------------------- regroupement

def _meme(a, b):
    import generate_hot_topics as ht  # import tardif : ce module est lourd et lit le dépôt
    return ht.meme_sujet(a, b)


def regrouper(articles, meme=_meme):
    """Regroupe les articles qui parlent du même sujet. Renvoie une liste de groupes
    {'titre', 'articles', 'sources' (noms distincts), 'familles'}, triée par nombre de
    sources distinctes (puis présence d'une source de fond, puis date)."""
    groupes = []
    for a in articles:
        for g in groupes:
            if meme(a["titre"], g["titre"]):
                g["articles"].append(a)
                break
        else:
            groupes.append({"titre": a["titre"], "articles": [a]})
    for g in groupes:
        g["sources"] = sorted({x["source"].split(" — ")[0] for x in g["articles"]})
        g["familles"] = sorted({x["famille"] for x in g["articles"]})
        dates = [x["date"] for x in g["articles"] if x["date"]]
        g["date"] = max(dates) if dates else None
    groupes.sort(key=lambda g: (-len(g["sources"]), "fond" not in g["familles"],
                                -(g["date"].timestamp() if g["date"] else 0)))
    return groupes


def ecarter_deja_traites(groupes, titres_publies, meme=_meme):
    """Sépare les groupes en (nouveaux, deja_traites) selon les éditions déjà publiées."""
    nouveaux, vus = [], []
    for g in groupes:
        connu = next((t for t in titres_publies if meme(g["titre"], t)), None)
        if connu:
            g["deja_traite"] = connu
            vus.append(g)
        else:
            nouveaux.append(g)
    return nouveaux, vus


def selectionner(groupes, registre, limite=15):
    """Pour un registre de fond, la profondeur prime : les groupes qui contiennent une
    source de fond viennent d'abord. Sinon, le classement par nombre de sources suffit."""
    if registre in (FUTUR, SCIENCES):
        groupes = sorted(groupes, key=lambda g: ("fond" not in g["familles"], -len(g["sources"])))
    return groupes[:limite]


def veille(registre=None, titres_publies=None, limite=15, lecteur=lire_source):
    """Point d'entrée : lit, regroupe, écarte le déjà traité, classe."""
    articles = lire_sources(_sources_du_registre(registre), lecteur)
    if titres_publies is None:
        import generate_hot_topics as ht
        titres_publies = ht.tous_titres_publies()
    nouveaux, vus = ecarter_deja_traites(regrouper(articles), titres_publies)
    return selectionner(nouveaux, registre, limite), vus, len(articles)


def bloc_prompt(groupes, limite=15):
    """Texte à joindre à un prompt de sélection de sujets. Vide si aucun candidat."""
    if not groupes:
        return ""
    lignes = ["Sujets repérés dans la presse aujourd'hui (flux publics, plusieurs médias combinés ; "
              "plus il y a de sources distinctes, plus le sujet est établi). Ce ne sont que des "
              "pistes : vérifier chaque fait et garder uniquement ceux dont l'issue reste ouverte "
              "et qui ont un mécanisme de fond, pas un simple événement du jour :"]
    for g in groupes[:limite]:
        fond = " [analyse de fond]" if "fond" in g["familles"] else ""
        lignes.append(f"- {g['titre']} — {len(g['sources'])} source(s) : {', '.join(g['sources'][:5])}{fond}")
    return "\n".join(lignes)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--registre", choices=REGISTRES, default=None)
    p.add_argument("--limite", type=int, default=15)
    args = p.parse_args(argv)
    groupes, vus, n = veille(args.registre, limite=args.limite)
    print(f"{n} article(s) lus, {len(vus)} sujet(s) déjà traité(s) écartés.\n")
    print(bloc_prompt(groupes, args.limite) or "Aucun candidat (sources indisponibles ?).")
    for g in vus[:5]:
        print(f"  écarté : {g['titre']}  ← déjà publié : {g['deja_traite']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
