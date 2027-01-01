"""Publication d'un article « Décryptage » validé par le contrôle (accord du propriétaire, 24 décembre 2026).

Écrit la page decryptages/<adresse>.html (titre, description, données structurées), sa photo libre de droits, l'index
data/decryptages.json et les plans du site. La page « L'actualité » (actualite.py) et le flux des réseaux (reseaux.py) lisent
l'index : rien n'est ajouté à data/actualites.json, donc un article maison ne pèse jamais sur la météo de l'actu.

Usage : python3 scripts/edition/decryptage_publication.py --plan   (réinscrit les articles dans les plans du site)
"""
from __future__ import annotations

import datetime as dt
import html
import io
import json
import os
import re
import sys
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

RACINE = Path(__file__).resolve().parents[2]
SITE = "https://lesscenarios.fr/"
PARIS = ZoneInfo("Europe/Paris")
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
AGENT = "Scenario/1.0 (lesscenarios.fr)"


def e(s) -> str:
    return html.escape(str(s or ""))


def index(racine: Path = RACINE) -> list[dict]:
    try:
        return json.loads((racine / "data" / "decryptages.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def normaliser(texte: str) -> str:
    t = unicodedata.normalize("NFKC", texte or "").lower()
    t = t.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').replace("«", '"').replace("»", '"')
    return re.sub(r'\s*"\s*', '"', re.sub(r"\s+", " ", t)).strip()


def mots_du_titre(x: dict) -> set[str]:
    return {m[:6] for m in re.findall(r"\w+", normaliser(x.get("titre", ""))) if len(m) >= 5 or m.isdigit()}


# Mots qui ne disent pas de quoi on parle : des boîtes de thon étaient reliées au budget par « depuis », « France » et « janvier » (1er janvier 2027).
BANALS = {m[:6] for m in """depuis france français française premier première après avant contre selon entre toute toutes leurs encore moins année années
          janvier février mars avril juillet septembre octobre novembre décembre""".split()}


def mots_du_sujet(titre: str) -> set[str]:
    return {m for m in mots_du_titre({"titre": titre}) if not m.isdigit()} - BANALS


def article_du_sujet(it: dict, publies: list[dict]) -> dict | None:
    """Notre article sur cette actualité, s'il existe : même fiche, une source en commun, ou trois mots du sujet en commun à trois jours près.
    Si plusieurs conviennent, le plus proche, pas le plus récent."""
    liens = {x.get("url") if isinstance(x, dict) else x for x in it.get("liens") or []}
    mots, jour = mots_du_sujet(it.get("titre") or ""), it.get("date") or it.get("recent") or ""
    meilleur, score = None, 2
    for p in reversed(publies):
        if p["sujet"] == it["id"] or liens & set(p.get("liens") or []):
            return p
        try:
            ecart = abs((dt.date.fromisoformat(jour[:10]) - dt.date.fromisoformat(p["jour"])).days)
        except ValueError:
            continue
        communs = len(mots & mots_du_sujet(p["sujet_titre"]))
        if ecart <= 3 and communs > score:
            meilleur, score = p, communs
    return meilleur


def place(d: dict, items: list[dict], toutes: list[dict]) -> int:
    """Le rang de notre article parmi `items`, selon son importance : la meilleure note des nouvelles qui parlent du même sujet (3 à défaut).
    Jamais avant la première actualité, puis juste avant la première nouvelle moins importante que lui (propriétaire, 28 décembre 2026)."""
    note = max((x.get("note") or 0 for x in toutes if article_du_sujet(x, [d])), default=0) or 3
    return next((k for k, it in enumerate(items) if k and (it.get("note") or 0) < note), len(items))


def alertes_du_jour(jour: str, racine: Path = RACINE) -> list[dict]:
    """Les pannes du dernier essai, pour le tableau de bord (un article refusé par le contrôle n'est pas une panne)."""
    try:
        r = json.loads((racine / "data" / "decryptage.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [{"etape": "Décryptage", "detail": str(x)[:160]} for x in r.get("erreurs") or []] if r.get("dernier_essai") == jour else []


def adresse(titre: str) -> str:
    t = unicodedata.normalize("NFKD", titre).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")[:70].strip("-")


def jour_long(jour: str) -> str:
    d = dt.date.fromisoformat(jour)
    return f"{'1er' if d.day == 1 else d.day} {MOIS[d.month - 1]} {d.year}"


def couper(texte: str, limite: int) -> str:
    """Coupe au dernier mot entier, sans finir sur un petit mot."""
    if len(texte) <= limite:
        return texte
    mots = texte[:limite + 1].split()[:-1]
    while mots and len(mots[-1]) <= 3:
        mots.pop()
    return " ".join(mots).rstrip(",;:") + "…"


def metrique(m: re.Match) -> str:
    """« 80 mph » → « environ 130 km/h » : converti par le programme, après le contrôle, jamais par le modèle."""
    valeur = float(m.group(1).replace(",", ".")) * 1.609
    return f"environ {round(valeur, -1 if valeur >= 100 else 0):.0f} {'km/h' if m.group(2).lower() in ('mph', 'miles par heure', 'miles/h') else 'km'}"


def typographier(x):
    """Espaces insécables avant « : ; ? ! » % » et dans les grands nombres, partout dans l'article : jamais de signe en début de ligne."""
    if isinstance(x, str):
        x = re.sub(r"\b(\d+(?:,\d+)?)\s?(mph|miles par heure|miles/h|miles)\b", metrique, x, flags=re.I).replace(" de environ", " d’environ")
        x = re.sub(r"\s+(?=[?!:;»%])", "\u00a0", re.sub(r"\s+", " ", x).strip())
        x = re.sub(r"(?<=\d) (?=(?:km/h|km|kg|m|euros?|dollars?|millions?|milliards?|ans?)\b)", "\u00a0", x)
        return re.sub(r"(?<=\d) (?=\d{3}(?!\d))", "\u00a0", re.sub(r"«\s*", "«\u00a0", x)).replace("'", "’")
    if isinstance(x, list):
        return [typographier(v) for v in x]
    return {k: typographier(v) for k, v in x.items()} if isinstance(x, dict) else x


def chercher_photo(requete: str, cle: str, deja: set | None = None) -> tuple[bytes, str, int]:
    """Une photo libre de droits (Pexels) jamais utilisée, le nom de son auteur et son numéro. Repli sur une requête générale."""
    def ouvrir(url, entetes):
        return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": AGENT, **entetes}), timeout=30).read()
    photos = []
    for texte in (requete, "newspaper"):
        q = urllib.parse.urlencode({"query": texte, "per_page": 15, "orientation": "landscape"})
        photos += json.loads(ouvrir("https://api.pexels.com/v1/search?" + q, {"Authorization": cle})).get("photos") or []
        if photos:
            break
    photo = next((x for x in photos if x["id"] not in (deja or set())), photos[0])
    src = photo["src"]["original"] + "?auto=compress&cs=tinysrgb&fit=crop&w=1200&h=675"
    return ouvrir(src, {}), photo["photographer"], photo["id"]


def tableau(t: dict | None) -> str:
    """Une vue d'ensemble dans une partie d'article (facultatif) : {"entetes": [...], "lignes": [[...], ...]}, trois colonnes au plus pour le téléphone."""
    if not t:
        return ""
    tete = "".join(f'<th scope="col">{e(c)}</th>' for c in t["entetes"])
    lignes = "".join(f'<tr><th scope="row">{e(l[0])}</th>' + "".join(f"<td>{e(c)}</td>" for c in l[1:]) + "</tr>" for l in t["lignes"])
    return f'<table class="art-tab"><thead><tr>{tete}</tr></thead><tbody>{lignes}</tbody></table>'


CHRONO_MOTS = 130                                  # au-delà, « 30 secondes chrono » serait une promesse fausse


def avec_chrono(html_: str, fiche: dict) -> str:
    """La page avec « 30 secondes chrono » : les cartes des réseaux, lues en plein écran (assets/chrono.js). Rien d'autre à écrire, aucun coût.
    Sans cartes, ou si elles sont trop longues, la page reste telle quelle."""
    cartes = fiche.get("cartes") or []
    accroche = re.split(r"(?<=[.!?])\s", fiche["chapeau"])[0]
    pages = [{"label": "Décryptage" + (f" · {fiche['domaine']}" if fiche.get("domaine") else ""), "titre": fiche["titre"], "texte": accroche}] + \
            [{"titre": c["titre"], "texte": c["texte"]} for c in cartes]
    if not cartes:
        return html_
    return poser_chrono(html_, {"pages": pages}, r'(<p class="art-date">)(.*? min)( de lecture)</p>',
                        lambda m: f'{m[1]}<span>{m[2]}<span class="lect-long">{m[3]}</span></span>{BOUTON_CHRONO}</p>')


BOUTON_CHRONO = '<button type="button" class="art-chrono" hidden>30 secondes chrono</button>'


def poser_chrono(html_: str, donnees: dict, ligne: str, bouton) -> str:
    """Le bouton sur la ligne repérée par `ligne`, et les textes en fin de page. Servi aux décryptages et au scénario du jour (cartes_scenario.py)."""
    if 'id="chrono"' in html_ or not re.search(ligne, html_) or sum(len((p["titre"] + " " + p["texte"]).split()) for p in donnees["pages"]) > CHRONO_MOTS:
        return html_
    donnees = json.loads(re.sub(r" (?=[:;?!%»])|(?<=«) ", "\u00a0", json.dumps(donnees, ensure_ascii=False)).replace("\"\u00a0:", "\":"))      # jamais « ? » ou « % » seul en début de ligne
    donnees = json.dumps(donnees, ensure_ascii=False).replace("</", "<\\/")
    html_ = re.sub(ligne, bouton, html_, count=1)
    return html_.replace("</body>", f'<script type="application/json" id="chrono">{donnees}</script>\n<script defer src="../assets/chrono.js"></script>\n</body>', 1)


def page(fiche: dict, precedents: list[dict] = ()) -> str:
    a, url = fiche["article"], SITE + fiche["chemin"]
    titre_page = a["titre"] + " — Scénario" if len(a["titre"]) <= 59 else couper(a["titre"], 70)
    description = couper(a["chapeau"], 160)
    image = SITE + fiche["image"]
    donnees = {"@context": "https://schema.org", "@type": "NewsArticle", "headline": a["titre"], "description": description,
               "image": [image], "datePublished": fiche["publie_le"], "dateModified": fiche["publie_le"], "inLanguage": "fr",
               "mainEntityOfPage": url, "author": {"@type": "Organization", "name": "Scénario", "url": SITE + "le-projet.html"},
               "publisher": {"@type": "Organization", "name": "Scénario", "logo": {"@type": "ImageObject", "url": SITE + "assets/logo.svg"}},
               "citation": fiche["sources"]}
    corps = "".join(f"<h2>{e(s['intertitre'])}</h2>" + "".join(f"<p>{e(p['texte'])}</p>" for p in s["paragraphes"]) + tableau(s.get("tableau"))
                    for s in a["sections"])
    lexique = "".join(f"<div><dt>{e(m['terme'])}</dt><dd>{e(m['definition'])}</dd></div>" for m in a.get("lexique", []))
    sources = ", ".join(f'<a href="{e(u)}" target="_blank" rel="noopener noreferrer">{e(urllib.parse.urlsplit(u).netloc.removeprefix("www."))}</a>'
                        for u in fiche["sources"])
    suite = "".join(f'<li><a href="decryptages/{e(p["nom"])}.html">{e(p["titre"])}</a></li>' for p in precedents)
    import actualite                              # actualite importe ce module : import au moment de l'appel
    scenario = actualite.boite_scenario(actualite.derniere_edition(fiche["jour"]))
    minutes = max(1, round(len(re.findall(r"\w+", " ".join(p["texte"] for s in a["sections"] for p in s["paragraphes"]))) / 200))
    html_ = assembler(titre_page, description, url, image, a["titre"], json.dumps(donnees, ensure_ascii=False).replace("</", "<\\/"),
                     domaine=fiche["domaine"], publie_le=fiche["publie_le"], jour=jour_long(fiche["jour"]), minutes=minutes, chapeau=e(a["chapeau"]),
                     photo=fiche["image"], alt=fiche["alt"], credit=fiche["credit"], corps=corps, lexique=lexique, scenario=scenario, sources=sources, suite=suite)
    return avec_chrono(html_, dict(fiche, titre=a["titre"], chapeau=a["chapeau"]))


def _og(page_: str, titre: str, image: str, article: bool = False) -> str:
    """Le titre et la photo de l'article dans les partages, à la place de ceux du site."""
    page_ = re.sub(r'(<meta (?:property|name)="(?:og|twitter):title" content=")[^"]*', lambda m: m[1] + e(titre), page_)
    page_ = re.sub(r'(<meta (?:property|name)="(?:og|twitter):image" content=")[^"]*', lambda m: m[1] + e(image), page_)
    page_ = re.sub(r'<meta property="og:image:(?:width|height|alt|type)"[^>]*>\n?', "", page_)
    return page_.replace('property="og:type" content="website"', 'property="og:type" content="article"') if article else page_


def assembler(titre_page: str, description: str, url: str, image: str, titre: str, donnees: str, *, domaine: str, publie_le: str, jour: str, minutes: int,
              chapeau: str, photo: str, alt: str, credit: str, corps: str, lexique: str, scenario: str, sources: str, suite: str) -> str:
    """La page d'un article (présentation « journal »). `chapeau`, `corps`, `lexique`, `scenario`, `sources` et `suite` sont déjà en HTML."""
    import page_journal
    from build_html import mots_entiers
    cote = (f'<h2>Les mots pour comprendre</h2><dl class="art-mots">{lexique}</dl>' if lexique else "") + \
           (f'<h2>À lire aussi</h2><ul class="cote-l">{suite}</ul>' if suite else "")
    contenu = f"""<main id="contenu" class="fil art">
<section class="hero"><div class="wrap"><p class="fl-tag">Décryptage{" · " + e(domaine) if domaine else ""}</p>
<h1>{mots_entiers(e(titre))}</h1>
<p class="dek">{chapeau}</p></div></section>
<div class="wrap fil-z"><article class="fil-liste">
<p class="art-date"><time datetime="{e(publie_le)}">{e(jour)}</time> · {minutes} min de lecture</p>
<figure><img src="{e(photo)}" alt="{e(alt)}" width="1200" height="675"><figcaption>Photo d'illustration\u00a0: {e(credit)} / Pexels</figcaption></figure>
<div class="art-corps">{corps}
{scenario}
<p class="art-src">Sources\u00a0: {sources}</p>
<a class="suite" href="decryptages/">Tous les décryptages</a></div>
</article><aside class="cote">{cote}</aside></div>
</main>"""
    html_ = page_journal.rendre(titre_page, description, url, contenu, f'<script type="application/ld+json">{donnees}</script>', sous_dossier=True)
    return _og(html_, titre, image, article=True)


def page_liste(articles: list[dict]) -> str:
    """decryptages/ : tous les articles, du plus récent au plus ancien (sans elle, un article sorti du fil n'aurait plus de lien)."""
    import page_journal
    url, description = SITE + "decryptages/", "L’actualité expliquée simplement : des articles courts, recoupés dans plusieurs médias, avec les mots pour comprendre."
    lignes = "".join(f'<article class="fl{"" if n else " fl-grande"}"><a class="fl-a" href="decryptages/{e(a["nom"])}.html"><figure class="nw-fig"><img src="{e(a["image"])}" alt="" width="1200" height="675"'
                     f'{" loading=" + chr(34) + "lazy" + chr(34) if n else ""}></figure><div class="fl-txt">'
                     f'<p class="fl-tag">{e(a["domaine"]) + " · " if a.get("domaine") else ""}<time datetime="{e(a["jour"])}">{e(jour_long(a["jour"]))}</time></p>'
                     f'<h2 class="fl-t">{e(a["titre"])}</h2><p class="fl-res">{e(a["chapeau"])}</p></div></a></article>' for n, a in enumerate(reversed(articles)))
    contenu = f'<main id="contenu" class="fil decs">\n<section class="hero"><div class="wrap"><h1>Décryptages</h1></div></section>\n<div class="wrap">{lignes}</div>\n</main>'
    return _og(page_journal.rendre("Décryptages : l’actualité expliquée — Scénario", description, url, contenu, sous_dossier=True),
               "Décryptages\u00a0: l’actualité expliquée", SITE + articles[-1]["image"])


def inscrire_dans_les_plans(racine: Path = RACINE, maintenant: dt.datetime | None = None) -> None:
    """Ajoute les articles absents au plan du site et, pour ceux de moins de 46 heures, au plan d'actualités (Google Actualités).
    Les articles y sont réécrits à chaque fois : un titre corrigé après la parution gardait l'ancien (31 décembre 2026)."""
    maintenant = maintenant or dt.datetime.now(PARIS)
    plan, nouv = racine / "sitemap.xml", racine / "sitemap-news.xml"
    texte, actus = plan.read_text(encoding="utf-8"), nouv.read_text(encoding="utf-8")
    articles = index(racine)
    actus = re.sub(rf"<url><loc>{re.escape(SITE)}decryptages/.*?</url>", "", actus, flags=re.S)
    if articles:                                  # la page qui les liste, datée du dernier article
        url, jour = SITE + "decryptages/", articles[-1]["jour"]
        if f"<loc>{url}</loc>" in texte:
            texte = re.sub(rf"(<loc>{re.escape(url)}</loc>\s*<lastmod>)[^<]*", rf"\g<1>{jour}", texte)
        else:
            texte = texte.replace("</urlset>", f"  <url>\n    <loc>{url}</loc>\n    <lastmod>{jour}</lastmod>\n"
                                  "    <changefreq>daily</changefreq>\n    <priority>0.7</priority>\n  </url>\n</urlset>")
    for f in articles:
        url = SITE + f["chemin"]
        if f"<loc>{url}</loc>" not in texte:
            texte = texte.replace("</urlset>", f"  <url>\n    <loc>{url}</loc>\n    <lastmod>{f['jour']}</lastmod>\n"
                                  "    <priority>0.6</priority>\n  </url>\n</urlset>")
        if maintenant - dt.datetime.fromisoformat(f["publie_le"]) < dt.timedelta(hours=46):
            actus = actus.replace("</urlset>", f"<url><loc>{url}</loc><news:news><news:publication><news:name>Scénario</news:name>"
                                  "<news:language>fr</news:language></news:publication>"
                                  f"<news:publication_date>{f['publie_le']}</news:publication_date>"
                                  f"<news:title>{html.escape(f['titre'], quote=False)}</news:title></news:news></url></urlset>")
    plan.write_text(texte, encoding="utf-8")
    nouv.write_text(actus, encoding="utf-8")


def publier(fiche: dict, sujet: dict, racine: Path = RACINE, photo=chercher_photo, maintenant: dt.datetime | None = None) -> dict:
    """Publie un article passé au contrôle. Lève une erreur (rien n'est écrit) si la photo est introuvable."""
    if fiche.get("statut") != "brouillon" or fiche.get("problemes"):
        raise ValueError("article non validé par le contrôle")
    maintenant = (maintenant or dt.datetime.now(PARIS)).replace(microsecond=0)
    a, precedents = typographier(fiche["article"]), index(racine)
    octets, auteur, numero = photo(str(fiche["article"].get("image") or "newspaper"), os.environ.get("PEXELS_API_KEY", ""),
                                   {p.get("photo") for p in precedents})
    jour = maintenant.date().isoformat()
    nom = f"{jour}-{adresse(a['titre'])}"
    entree = {"nom": nom, "sujet": sujet["id"], "sujet_titre": sujet["titre"], "liens": [s for s in fiche["sources"] if not re.search(r"(wikipedia|vikidia)\.org", s)], "titre": a["titre"], "chapeau": a["chapeau"],
              "jour": jour, "publie_le": maintenant.isoformat(), "domaine": sujet.get("domaine") or "", "theme": sujet.get("theme") or "",
              "chemin": f"decryptages/{nom}.html", "image": f"assets/decryptage/{nom}.jpg", "credit": auteur, "photo": numero}
    if fiche.get("cartes"):                       # le carrousel des réseaux (reseaux.py)
        entree["cartes"] = typographier(fiche["cartes"])
    if sujet.get("demande"):                      # demandé par le propriétaire : va sur les trois réseaux même si l'affaire y est déjà passée
        entree["demande"] = True
    html_page = page(dict(entree, article=a, sources=fiche["sources"], alt="Illustration de l’article"), precedents[:-4:-1])
    for chemin in (racine / entree["image"], racine / entree["chemin"], racine / "data" / "decryptages.json"):
        chemin.parent.mkdir(parents=True, exist_ok=True)
    (racine / entree["image"]).write_bytes(octets)
    (racine / entree["chemin"]).write_text(html_page, encoding="utf-8")
    (racine / "data" / "decryptages.json").write_text(json.dumps(precedents + [entree], ensure_ascii=False, indent=1) + "\n",
                                                      encoding="utf-8")
    (racine / "decryptages" / "index.html").write_text(page_liste(precedents + [entree]), encoding="utf-8")
    inscrire_dans_les_plans(racine, maintenant)
    return entree


def reunir(liste: list[dict], racine: Path = RACINE) -> int:
    """Ajoute à la liste en place les articles de `liste` qu'elle n'a pas et dont la page est là, puis refait la page « Décryptages » et les plans."""
    en_place = index(racine)
    connus = {d["chemin"] for d in en_place}
    neufs = [d for d in liste if d["chemin"] not in connus and (racine / d["chemin"]).exists()]
    if neufs:
        tout = sorted(en_place + neufs, key=lambda d: d["publie_le"])
        (racine / "data" / "decryptages.json").write_text(json.dumps(tout, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        (racine / "decryptages" / "index.html").write_text(page_liste(tout), encoding="utf-8")
    inscrire_dans_les_plans(racine)
    return len(neufs)


if __name__ == "__main__":
    if "--plan" in sys.argv:
        inscrire_dans_les_plans()
    if "--reunir" in sys.argv:
        print(f"[decryptage] {reunir(json.loads(Path(sys.argv[-1]).read_text(encoding='utf-8')))} article(s) ajouté(s) à la liste")
