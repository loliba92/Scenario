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
ENTETE = """<header class="marque"><b><a href="/"><img src="../assets/logo.svg" alt="" width="30" height="30">Scéna<span>rio</span></a></b><nav class="topnav" aria-label="Menu"><a href="../actualite.html">L'actualité</a><a href="../climat.html">Météo</a><a href="../archives.html">Scénarios</a><a href="../le-projet.html">Le projet</a></nav></header>"""


CSS = """:root{--ink:#10151c;--surface:#1a212b;--line:#2c3644;--paper:#ece7da;--dim:#a9a89c;--gold:#cf9d4c}
*{box-sizing:border-box}body{margin:0;background:var(--ink);color:var(--paper);font:17px/1.65 Inter,system-ui,sans-serif}
main{max-width:720px;margin:0 auto;padding:22px 20px 40px}a{color:var(--paper)}
.marque{display:flex;justify-content:space-between;align-items:center;gap:12px;border-bottom:1px solid var(--line);padding-bottom:14px;margin-bottom:22px}
.marque b{font:600 22px Fraunces,serif}.marque b a{display:flex;align-items:center;text-decoration:none}.marque b img{width:30px;height:30px;margin-right:8px;border-radius:0}.marque span{color:var(--gold)}.marque nav a{margin-left:18px;font-size:14px;color:var(--dim);text-decoration:none}.marque nav a:hover{color:var(--gold)}
.sur{color:var(--gold);font-size:13px;font-weight:600;letter-spacing:.08em;text-transform:uppercase;margin:0 0 8px}
h1{font:600 clamp(28px,6vw,40px)/1.18 Fraunces,serif;margin:0 0 10px}.meta{color:var(--dim);font-size:14px;margin:0 0 18px}
figure{margin:0 0 20px}img{width:100%;height:auto;aspect-ratio:16/9;object-fit:cover;border-radius:12px;display:block}figcaption{color:var(--dim);font-size:12px;margin-top:6px}
.bref{background:var(--surface);border-left:3px solid var(--gold);border-radius:8px;padding:14px 16px}
h2{font:600 22px/1.3 Fraunces,serif;margin:30px 0 8px}p{margin:0 0 12px}
dl{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:10px;margin:12px 0 0}dl div{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:12px 14px}
dt{color:var(--gold);font-weight:600;font-size:15px}dd{margin:4px 0 0;font-size:14px;line-height:1.5}
.src,footer{border-top:1px solid var(--line);margin-top:30px;padding-top:14px;font-size:14px;color:var(--dim)}footer a{margin-right:14px}
@media(max-width:520px){dl{grid-template-columns:1fr}}
ul{padding-left:20px;margin:8px 0}li{margin:0 0 10px}li time{color:var(--dim);font-size:14px;display:block}
footer a{display:inline-block;padding:4px 0}
"""
# La suite de la lecture : le scénario du jour, puis la lettre.
CSS_SUITE = """.ap{display:block;margin:30px 0 0;padding:16px 18px;border-left:3px solid var(--gold);border-radius:0 10px 10px 0;background:var(--surface);color:var(--paper);text-decoration:none}.ap-l{display:block;margin-bottom:5px;color:var(--gold);font-size:14px;font-weight:600}.ap b{display:block;font:600 20px/1.3 Fraunces,serif}.ap-q{display:block;margin-top:8px;font-size:16px;line-height:1.5}.ap-r{display:block;margin-top:6px;font-size:16px}.ap-r i{font-style:normal;font-weight:600;color:var(--gold)}
.qui{color:var(--dim);font-size:13px;line-height:1.45;margin:-12px 0 18px;text-wrap:balance}.demain{margin:16px 0 0;font-size:15px}.demain a{color:var(--gold)}
"""
# La liste : des cartes avec photo ; en nombre impair, la plus récente prend toute la largeur (jamais de carte isolée).
CSS_LISTE = """main{max-width:920px}.intro{color:var(--dim);font-size:18px;margin:0 0 24px}
.liste{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:1fr 1fr;gap:18px}.liste li{margin:0}
.liste a{display:flex;flex-direction:column;height:100%;background:var(--surface);border:1px solid var(--line);border-radius:14px;overflow:hidden;text-decoration:none}.liste a:hover{border-color:var(--gold)}
.liste img{border-radius:0}.liste .t{padding:16px 18px 18px}.liste .sur{margin:0 0 6px;font-size:12px}.liste time{display:inline;color:var(--dim);font-size:12px;font-weight:400;letter-spacing:0;text-transform:none}
.liste h2{margin:0 0 8px;font-size:21px}.liste .c{margin:0;color:var(--dim);font-size:15px;line-height:1.55;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:3;overflow:hidden}
@media(min-width:721px){.liste li:first-child:nth-last-child(odd){grid-column:1/-1}.liste li:first-child:nth-last-child(odd) a{display:grid;grid-template-columns:1fr 1fr}}
@media(max-width:720px){.liste{grid-template-columns:1fr}}
"""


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


def article_du_sujet(it: dict, publies: list[dict]) -> dict | None:
    """Notre article sur cette actualité, s'il existe : même fiche, une source en commun, ou titres très proches à trois jours près."""
    liens = {x.get("url") if isinstance(x, dict) else x for x in it.get("liens") or []}
    mots, jour = mots_du_titre(it), it.get("date") or it.get("recent") or ""
    for p in reversed(publies):
        if p["sujet"] == it["id"] or liens & set(p.get("liens") or []):
            return p
        try:
            ecart = abs((dt.date.fromisoformat(jour[:10]) - dt.date.fromisoformat(p["jour"])).days)
        except ValueError:
            continue
        if ecart <= 3 and len(mots & mots_du_titre({"titre": p["sujet_titre"]})) >= 3:
            return p
    return None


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
    corps = "".join(f"<h2>{e(s['intertitre'])}</h2>" + "".join(f"<p>{e(p['texte'])}</p>" for p in s["paragraphes"])
                    for s in a["sections"])
    lexique = "".join(f"<div><dt>{e(m['terme'])}</dt><dd>{e(m['definition'])}</dd></div>" for m in a.get("lexique", []))
    sources = " · ".join(f'<a href="{e(u)}" target="_blank" rel="noopener noreferrer">{e(urllib.parse.urlsplit(u).netloc.removeprefix("www."))}</a>'
                         for u in fiche["sources"])
    suite = "".join(f'<li><a href="{e(p["nom"])}.html">{e(p["titre"])}</a></li>' for p in precedents)
    suite = f"<h2>À lire aussi</h2><ul>{suite}</ul>" if suite else ""
    import actualite                              # actualite importe ce module : import au moment de l'appel
    scenario = actualite.boite_scenario(actualite.derniere_edition(fiche["jour"]), prefixe="../")
    minutes = max(1, round(len(re.findall(r"\w+", " ".join(p["texte"] for s in a["sections"] for p in s["paragraphes"]))) / 200))
    return f"""<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(titre_page)}</title>
<meta name="description" content="{e(description)}">
<link rel="canonical" href="{e(url)}">
<link rel="icon" type="image/svg+xml" href="../assets/logo.svg">
<meta property="og:type" content="article"><meta property="og:site_name" content="Scénario">
<meta property="og:title" content="{e(a['titre'])}"><meta property="og:description" content="{e(description)}">
<meta property="og:url" content="{e(url)}"><meta property="og:image" content="{e(image)}">
<meta name="twitter:card" content="summary_large_image">
<script type="application/ld+json">{json.dumps(donnees, ensure_ascii=False).replace("</", "<\\/")}</script>
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,600&family=Inter:wght@400;500;600&display=swap" rel="stylesheet">
<style>
{CSS}{CSS_SUITE}</style>
</head>
<body>
<main>
{ENTETE}
<p class="qui">L’actualité expliquée simplement, et ce qui peut arriver ensuite.</p>
<article>
<p class="sur">Décryptage · {e(fiche['domaine'])}</p>
<h1>{e(a['titre'])}</h1>
<p class="meta"><time datetime="{e(fiche['publie_le'])}">{e(jour_long(fiche['jour']))}</time> · {minutes} min de lecture</p>
<figure><img src="../{e(fiche['image'])}" alt="{e(fiche['alt'])}" width="1200" height="675"><figcaption>Photo d'illustration\u00a0: {e(fiche['credit'])} / Pexels</figcaption></figure>
<p class="bref"><b>En bref.</b> {e(a['chapeau'])}</p>
{corps}
<h2>Les mots pour comprendre</h2>
<dl>{lexique}</dl>
{scenario}
<p class="demain">Un nouveau scénario chaque jour. <a href="../newsletter.html">Le recevoir par e-mail</a></p>
<p class="src">Sources\u00a0: {sources}</p>
{suite}
</article>
<footer><a href="./">Tous les décryptages</a><a href="../mentions-legales.html">Mentions légales</a></footer>
</main>
<script data-goatcounter="https://scenario.goatcounter.com/count" async src="//gc.zgo.at/count.js"></script>
<script defer src="../assets/bottom-nav.js"></script>
</body>
</html>
"""


def page_liste(articles: list[dict]) -> str:
    """decryptages/ : tous les articles, du plus récent au plus ancien (sans elle, un article sorti du fil n'aurait plus de lien)."""
    url, description = SITE + "decryptages/", "L’actualité expliquée simplement : des articles courts, recoupés dans plusieurs médias, avec les mots pour comprendre."
    lignes = "".join(f'<li><a href="{e(a["nom"])}.html"><img src="../{e(a["image"])}" alt="" width="1200" height="675" loading="lazy"><div class="t">'
                     f'<p class="sur">{e(a["domaine"]) + " · " if a.get("domaine") else ""}<time datetime="{e(a["jour"])}">{e(jour_long(a["jour"]))}</time></p>'
                     f'<h2>{e(a["titre"])}</h2><p class="c">{e(a["chapeau"])}</p></div></a></li>' for a in reversed(articles))
    return f"""<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Décryptages : l’actualité expliquée — Scénario</title>
<meta name="description" content="{description}">
<link rel="canonical" href="{url}">
<link rel="icon" type="image/svg+xml" href="../assets/logo.svg">
<meta property="og:type" content="website"><meta property="og:site_name" content="Scénario">
<meta property="og:title" content="Décryptages\u00a0: l’actualité expliquée"><meta property="og:description" content="{description}">
<meta property="og:url" content="{url}"><meta property="og:image" content="{SITE + articles[-1]['image']}">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,600&family=Inter:wght@400;500;600&display=swap" rel="stylesheet">
<style>
{CSS}{CSS_LISTE}</style>
</head>
<body>
<main>
{ENTETE}
<h1>Décryptages</h1>
<p class="intro">Un sujet important, repris depuis le début.</p>
<ul class="liste">{lignes}</ul>
<footer><a href="../actualite.html">L'actualité</a><a href="../glossaire.html">Glossaire</a><a href="../le-projet.html">Le projet</a><a href="../mentions-legales.html">Mentions légales</a></footer>
</main>
<script data-goatcounter="https://scenario.goatcounter.com/count" async src="//gc.zgo.at/count.js"></script>
<script defer src="../assets/bottom-nav.js"></script>
</body>
</html>
"""


def inscrire_dans_les_plans(racine: Path = RACINE, maintenant: dt.datetime | None = None) -> None:
    """Ajoute les articles absents au plan du site et, pour ceux de moins de 46 heures, au plan d'actualités. Sans doublon."""
    maintenant = maintenant or dt.datetime.now(PARIS)
    plan, nouv = racine / "sitemap.xml", racine / "sitemap-news.xml"
    texte, actus = plan.read_text(encoding="utf-8"), nouv.read_text(encoding="utf-8")
    articles = index(racine)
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
                                  "    <changefreq>never</changefreq>\n    <priority>0.6</priority>\n  </url>\n</urlset>")
        recent = maintenant - dt.datetime.fromisoformat(f["publie_le"]) < dt.timedelta(hours=46)
        if recent and f"<loc>{url}</loc>" not in actus:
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


if __name__ == "__main__":
    if "--plan" in sys.argv:
        inscrire_dans_les_plans()
