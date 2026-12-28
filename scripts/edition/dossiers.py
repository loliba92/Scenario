#!/usr/bin/env python3
"""Dossiers : une page durable par thème de l'actualité (dossiers/<thème>.html).

Un thème (voir themes.py : « Présidentielle 2027 », « Ukraine et Russie »…) regroupe les actualités d'une même affaire. La page
« L'actualité » ne garde que 7 jours et change chaque jour ; un dossier, lui, a une adresse fixe et une chronologie qui s'allonge :
c'est la page que l'on partage, et celle que Google et les moteurs de réponse peuvent classer.

- data/dossiers.json garde, par thème, les actualités déjà vues (90 jours, 200 au plus), avec le résumé « En clair » et les liens
  des médias. Rien n'est recopié des articles : ce sont nos résumés et des liens.
- Une page n'est créée qu'à partir de MIN_ENTREES actualités sur MIN_JOURS jours : jamais de page mince.
- Une suite de la même affaire garde sa fiche d'origine (étape datée) : la chronologie montre chaque étape.
- Les pages sont ajoutées au plan du site (sitemap.xml). Les éditions que Scénario a consacrées au thème sont liées.

Lancement seul : `python3 scripts/edition/dossiers.py` (relit data/actualite.json, jamais de modèle ni de réseau).
"""
from __future__ import annotations

import datetime as dt
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HISTORIQUE = ROOT / "data" / "dossiers.json"
DOSSIERS = ROOT / "dossiers"
GABARIT = Path(__file__).with_name("actualite_gabarit.html")
SITEMAP = ROOT / "sitemap.xml"
SITE = "https://lesscenarios.fr"
URL_ACTUALITE = f"{SITE}/actualite.html"

MIN_ENTREES = 5            # actualités au minimum pour qu'un thème ait sa page
MIN_JOURS = 2              # …réparties sur au moins deux jours (un jour chargé ne fait pas un dossier)
CONSERVATION_JOURS = 90
MAX_ENTREES = 200
MAX_LIENS = 2              # liens de médias gardés par actualité
AUTRES_MAX = 8             # autres dossiers proposés en bas de page : la moitié parmi les plus fournis, le reste à tour de rôle
DIRECTEUR = "Olivier Bertrand"     # éditeur et directeur de la publication (mentions-legales.html) : signature des pages, comme les éditions

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
NBSP = "\u00a0"


def e(s) -> str:
    return html.escape(str(s if s is not None else ""), quote=True)


def typo(s) -> str:
    """Échappe et colle « ? ! : ; » » à ce qui précède (espace insécable) : jamais seuls en début de ligne."""
    return re.sub(r" (?=[?!:;»])", "&nbsp;", e(s)).replace("« ", "«&nbsp;")


def slug(libelle: str) -> str:
    import themes
    return themes.slug(libelle)


def _date(iso: str) -> dt.date | None:
    try:
        return dt.date.fromisoformat(iso)
    except (ValueError, TypeError):
        return None


def jour_long(iso: str, annee: bool = False) -> str:
    d = _date(iso)
    if not d:
        return ""
    t = f"{JOURS[d.weekday()]} {'1er' if d.day == 1 else d.day} {MOIS[d.month - 1]}"
    return f"{t} {d.year}" if annee else t


# ---------------------------------------------------------------- historique

def liens_uniques(liens: list[dict]) -> list[dict]:
    """Un média n'est cité qu'une fois (son premier article), MAX_LIENS au plus ; seuls les liens sécurisés sont gardés."""
    vus, out = set(), []
    for l in liens:
        src, url = (l.get("source") or "").strip(), str(l.get("url") or "")
        if url.startswith("https://") and src not in vus:
            vus.add(src)
            out.append({"source": src, "url": url})
    return out[:MAX_LIENS]


def entree_depuis(it: dict, jour: str) -> dict:
    c = it.get("couverture") or {}
    edition = {"date": c["date"], "titre": c.get("titre") or ""} if c.get("etat") == "traite" and c.get("date") else None
    return {
        "id": it["id"],
        "date": it.get("date") or jour,
        "titre": (it.get("titre_fr") or it.get("titre") or "").strip(),
        "en_clair": (it.get("en_clair") or "").strip(),
        "liens": liens_uniques(it.get("liens") or []),
        "medias": len(it.get("medias") or []),
        "note": it.get("note") or 0,
        "edition": edition,
    }


def _eligible(it: dict) -> bool:
    return bool(it.get("theme") and it.get("en_clair") and (it.get("titre_fr") or it.get("titre"))
                and not it.get("doublon_de") and not it.get("incoherent"))


def _meme_nouvelle(x: dict, y: dict) -> bool:
    """Même jour, même premier article, et des titres qui disent la même chose (70 % des mots du plus court). Un article partagé ne suffit
    pas : il accompagne parfois deux nouvelles voisines. Des chiffres différents (« 19 morts », « 21 morts ») : un bilan révisé, on garde tout."""
    import actualite as a
    def article(en):
        return re.sub(r"[?#].*$", "", (en.get("liens") or [{}])[0].get("url") or "").rstrip("/")
    if x.get("date") != y.get("date") or not article(x) or article(x) != article(y):
        return False
    nx, ny = (set(re.findall(r"\d+", en.get("titre") or "")) for en in (x, y))
    if nx and ny and nx != ny:
        return False
    mx, my = a._mots_titre(x), a._mots_titre(y)
    return len(mx & my) >= 3 and len(mx & my) >= 0.7 * min(len(mx), len(my))


def sans_repetition(entrees: list[dict]) -> list[dict]:
    """Une nouvelle racontée plusieurs fois le même jour ne garde que sa fiche la plus reprise (28 décembre 2026 : la mort de
    Frankie Valli racontée trois fois dans « Musique »). Les fiches sorties de l'actualité ne passent plus par la recherche de
    doublons ; ce filet les rattrape. Des dates différentes restent des étapes de l'affaire."""
    gardees: list[dict] = []
    for en in sorted(entrees, key=lambda x: -(x.get("medias") or 0)):
        jumelle = next((g for g in gardees if _meme_nouvelle(g, en)), None)
        if jumelle is None:
            gardees.append(dict(en))
        elif not jumelle.get("edition"):
            jumelle["edition"] = en.get("edition")
    return gardees


def autres_dossiers(lib: str, publies: list[str]) -> list[str]:
    """Dossiers proposés au bas de `lib` : les plus fournis, puis ceux qui le suivent dans la liste, en boucle. Toujours les huit
    mêmes auparavant : quatorze dossiers n'étaient cités par aucun autre (audit du 28 décembre 2026)."""
    choix = [n for n in publies if n != lib][:AUTRES_MAX // 2]
    i = publies.index(lib) if lib in publies else -1
    for n in publies[i + 1:] + publies[:max(i, 0)]:
        if len(choix) >= AUTRES_MAX:
            break
        if n not in choix and n != lib:
            choix.append(n)
    return choix


def mettre_a_jour_historique(donnees: dict, histo: dict | None) -> dict:
    """Ajoute (ou met à jour) les actualités rangées dans un thème. Une fiche devenue doublon d'une autre le MÊME jour disparaît ;
    si les dates diffèrent, elle reste : c'est une étape de l'affaire."""
    histo = histo if isinstance(histo, dict) and isinstance(histo.get("themes"), dict) else {"version": 1, "themes": {}}
    themes_h = histo["themes"]
    actuels = {it["id"]: it for items in donnees["jours"].values() for it in items}
    for jour, items in donnees["jours"].items():
        for it in items:
            if not _eligible(it):
                continue
            th = themes_h.setdefault(it["theme"], {"entrees": []})
            e_new = entree_depuis(it, jour)
            for i, ancienne in enumerate(th["entrees"]):
                if ancienne["id"] == it["id"]:
                    th["entrees"][i] = e_new
                    break
            else:
                th["entrees"].append(e_new)
    limite = (_date(donnees["genere_le"]) or dt.date.today()) - dt.timedelta(days=CONSERVATION_JOURS)
    for nom in list(themes_h):
        gardees = []
        for en in themes_h[nom].get("entrees", []):
            src = actuels.get(en["id"])
            cible = actuels.get((src or {}).get("doublon_de") or "")
            if cible is not None and (cible.get("date") or "") == en.get("date"):
                continue                                   # même nouvelle, même jour : la fiche gardée suffit
            if (_date(en.get("date")) or limite) < limite:
                continue
            gardees.append(en)
        gardees = sans_repetition(gardees)
        gardees.sort(key=lambda x: (x["date"], x.get("note") or 0), reverse=True)
        if gardees:
            themes_h[nom]["entrees"] = gardees[:MAX_ENTREES]
        else:
            del themes_h[nom]
    histo["genere_le"] = donnees["genere_le"]
    return histo


def qualifies(histo: dict) -> list[str]:
    """Thèmes qui ont assez de matière pour leur page, du plus fourni au moins fourni."""
    out = []
    for nom, th in histo.get("themes", {}).items():
        ens = th.get("entrees", [])
        if len(ens) >= MIN_ENTREES and len({x["date"] for x in ens}) >= MIN_JOURS:
            out.append(nom)
    return sorted(out, key=lambda n: (-len(histo["themes"][n]["entrees"]), n))


# ---------------------------------------------------------------- rendu

CSS = """
  .dos-maj{ margin-bottom:12px; } main#contenu .actu-hero{ padding:16px 0 12px; } main#contenu .actu-hero h1{ margin:2px 0 4px; } main#contenu .actu-hero .actu-sous{ font-size:.95rem; margin:0; }
  #meteo{ padding-top:12px; } .dos-onglets{ display:flex; gap:8px; margin:0 0 4px; } .dos-onglets button{ flex:1; max-width:220px; padding:11px 8px; border-radius:999px; border:1px solid var(--line,rgba(255,255,255,.15)); background:transparent; color:var(--paper); font:600 .95rem inherit; cursor:pointer; }
  .dos-onglets button[aria-selected="true"]{ border-color:var(--gold); color:var(--gold); } [data-panneau][hidden]{ display:none !important; } .dos-temp{ white-space:nowrap; opacity:.8; }
  /* ---- Dossiers : une page durable par thème (scripts/edition/dossiers.py) ---- */
  .dos-corps{ max-width:820px; }
  .dos-jour{ font-family:"JetBrains Mono",monospace; font-size:.72rem; letter-spacing:.1em; text-transform:uppercase; color:var(--paper-dim); font-weight:600; margin:24px 0 10px; }
  .dos-jour:first-of-type{ margin-top:6px; }
  .dos-liste{ list-style:none; margin:0; padding:0; display:grid; gap:12px; }
  .dos-it{ background:var(--surface); border:1px solid var(--hairline); border-radius:14px; padding:14px 16px 12px; }
  .dos-titre{ font-family:"Fraunces",Georgia,serif; font-weight:600; font-size:1.08rem; line-height:1.28; margin:0 0 6px; text-wrap:balance; }
  .dos-resume{ margin:0 0 8px; font-size:.95rem; line-height:1.5; text-wrap:pretty; }
  .dos-src{ margin:0; font-size:.8rem; color:var(--paper-dim); }
  .dos-src a{ color:var(--gold); text-decoration:none; border-bottom:1px solid rgba(207,157,76,.4); }
  .dos-src a:hover{ border-bottom-color:var(--gold); }
  .dos-eds{ list-style:none; margin:0; padding:0; display:grid; gap:8px; }
  .dos-eds a{ color:var(--paper); text-decoration:none; border-bottom:1px solid var(--hairline); }
  .dos-eds a:hover{ border-bottom-color:var(--gold); }
  .dos-eds time{ font-family:"JetBrains Mono",monospace; font-size:.72rem; color:var(--paper-dim); margin-right:8px; }
  .dos-autres{ display:flex; flex-wrap:wrap; gap:8px; margin:0; padding:0; list-style:none; }
  .dos-autres a{ display:inline-block; padding:6px 12px; border:1px solid var(--hairline); border-radius:999px; color:var(--paper); text-decoration:none; font-size:.85rem; }
  .dos-autres a:hover{ border-color:var(--gold); color:var(--gold); }
  .dos-signature a, .dos-editeur a{ color:var(--gold); text-decoration:none; border-bottom:1px solid rgba(207,157,76,.4); }
  .dos-editeur{ margin:0; font-size:.9rem; line-height:1.55; color:var(--paper-dim); max-width:70ch; text-wrap:pretty; }
  .dos-signature{ margin-top:4px; }
  .dos-retour{ margin:22px 0 4px; font-size:.9rem; }
  .dos-retour a{ color:var(--gold); text-decoration:none; }
  @media (max-width:520px){ .dos-it{ padding:12px 14px 10px; } }
"""

_RELATIF = re.compile(r'(\b(?:href|src)=")(?!https?:|//|/|#|\.\./|data:|mailto:|tel:|javascript:)')


def en_sous_dossier(page: str) -> str:
    """La page est un cran plus profonde (dossiers/…) : tout lien relatif du gabarit remonte d'un niveau."""
    page = _RELATIF.sub(r"\1../", page)
    return page.replace('serviceWorkerPath: "OneSignalSDKWorker.js"', 'serviceWorkerPath: "../OneSignalSDKWorker.js"')


def titre_page(lib: str) -> str:
    return f"{lib}{NBSP}: l'actualité jour après jour — Scénario"


def description_page(lib: str, explication: str, maj: str, editions: bool = True) -> str:
    """160 caractères au plus, jamais coupée au milieu d'un mot. `editions` : le dossier renvoie à au moins une édition ;
    sinon, la description ne promet pas de scénarios."""
    from generate_seo_head import _truncate_at_word_boundary
    suite = "et les scénarios de Scénario" if editions else ", avec les médias qui en parlent"
    fin = f" Chaque étape datée{'' if suite[0] == ',' else ' '}{suite}. Mis à jour le {jour_long(maj, True)}."
    return _truncate_at_word_boundary(explication.strip(), 160 - len(fin)) + fin


def _lien_source(l: dict) -> str:
    return f'<a href="{e(l["url"])}" target="_blank" rel="noopener noreferrer">{e(l["source"] or "Article")}</a>'


def _bloc_jours(entrees: list[dict]) -> str:
    par_jour: dict[str, list[dict]] = {}
    for en in entrees:
        par_jour.setdefault(en["date"], []).append(en)
    h = []
    for jour in sorted(par_jour, reverse=True):
        lis = []
        for en in sorted(par_jour[jour], key=lambda x: -(x.get("note") or 0)):
            medias = f"Repris par {en['medias']}{NBSP}médias" if en.get("medias", 0) > 1 else "Un média"
            liens = ", ".join(_lien_source(l) for l in en.get("liens", []))
            lis.append(f'<li class="dos-it"><h3 class="dos-titre">{typo(en["titre"])}</h3>'
                       f'<p class="dos-resume">{typo(en["en_clair"])}</p>'
                       f'<p class="dos-src">{e(medias)}{" · " + liens if liens else ""}</p></li>')
        h.append(f'<h3 class="dos-jour"><time datetime="{e(jour)}">{e(jour_long(jour))}</time></h3><ul class="dos-liste">{"".join(lis)}</ul>')
    return "".join(h)


def _editions(entrees: list[dict]) -> list[dict]:
    vues: dict[str, dict] = {}
    for en in entrees:
        ed = en.get("edition")
        if ed and ed.get("date") and ed["date"] not in vues:
            vues[ed["date"]] = ed
    return [vues[d] for d in sorted(vues, reverse=True)]


def json_ld(lib: str, url: str, entrees: list[dict], maj: str) -> str:
    items = [{"@type": "ListItem", "position": n, "name": en["titre"], "url": (en["liens"][0]["url"] if en.get("liens") else url)}
             for n, en in enumerate(entrees[:10], 1)]
    debut = min((en["date"] for en in entrees), default=maj)
    page = {"@type": "CollectionPage", "name": titre_page(lib), "url": url, "inLanguage": "fr",
            "datePublished": debut, "dateModified": maj,
            "author": {"@type": "Person", "name": DIRECTEUR},
            "publisher": {"@type": "Organization", "name": "Scénario", "url": SITE + "/",
                          "logo": {"@type": "ImageObject", "url": f"{SITE}/assets/logo-512.png", "width": 512, "height": 512}},
            "isPartOf": {"@type": "WebSite", "name": "Scénario", "url": SITE + "/"},
            "mainEntity": {"@type": "ItemList", "itemListElement": items}}
    fil = {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Accueil", "item": SITE + "/"},
        {"@type": "ListItem", "position": 2, "name": "L'actualité", "item": URL_ACTUALITE},
        {"@type": "ListItem", "position": 3, "name": lib, "item": url}]}
    return '<script type="application/ld+json">' + json.dumps({"@context": "https://schema.org", "@graph": [page, fil]},
                                                              ensure_ascii=False).replace("</", "<\\/") + "</script>"


OG_DEFAUT = f"{SITE}/assets/social/og-image-v2.png"


def avec_image(page: str, lib: str, chemin_image: str) -> str:
    """Image de partage propre au dossier (1200x630) à la place de l'image générale du site."""
    url = f"{SITE}/{chemin_image}"
    page = page.replace(f'content="{OG_DEFAUT}"', f'content="{url}"')
    page = page.replace('<meta property="og:image:width" content="2508">', '<meta property="og:image:width" content="1200">')
    page = page.replace('<meta property="og:image:height" content="1412">', '<meta property="og:image:height" content="630">')
    return re.sub(r'(<meta property="og:image:alt" content=")[^"]*(">)',
                  lambda m: m.group(1) + e(f"Scénario — dossier : {lib}") + m.group(2), page, count=1)


JS_ONGLETS = '''<script>
(function () {
  var nav = document.querySelector('.dos-onglets'); if (!nav) return;
  var boutons = nav.querySelectorAll('button');
  function voir(nom) {
    Array.prototype.forEach.call(boutons, function (b) { var ici = b.getAttribute('data-vue') === nom; b.setAttribute('aria-selected', String(ici));
      Array.prototype.forEach.call(document.querySelectorAll('[data-panneau="' + b.getAttribute('data-vue') + '"]'), function (p) { p.hidden = !ici; }); });
  }
  Array.prototype.forEach.call(boutons, function (b) { b.addEventListener('click', function () { voir(b.getAttribute('data-vue')); }); });
  var cible = location.hash && document.querySelector(location.hash), p = cible && cible.closest('[data-panneau]');
  voir(p ? p.getAttribute('data-panneau') : 'meteo'); if (p) cible.scrollIntoView();
})();
</script>'''


def rendre_page(lib: str, entrees: list[dict], explication: str, autres: list[str], maj: str, css_page: str, image: str = "",
                meteo: str = "", tuiles_meteo: dict | None = None) -> str:
    import climat_page
    url = f"{SITE}/dossiers/{slug(lib)}.html"
    gabarit = GABARIT.read_text(encoding="utf-8")
    page = gabarit
    for cle, val in (("{{TITRE}}", titre_page(lib)), ("{{DESCRIPTION}}", description_page(lib, explication, maj, bool(_editions(entrees)))), ("{{URL}}", url)):
        page = page.replace(cle, e(val))
    page = page.replace("{{CSS_PAGE}}", css_page + CSS + climat_page.CSS_METEO_THEME).replace("{{JSONLD}}", json_ld(lib, url, entrees, maj))
    debut = min(en["date"] for en in entrees)
    medias = sum(en.get("medias", 0) for en in entrees)
    editions = _editions(entrees)
    h = ['<main id="contenu">', '<section class="hero actu-hero"><div class="wrap dos-corps">',
         '<p class="actu-label">Dossier</p>', f"<h1>{typo(lib)}</h1>",
         f'<p class="actu-sous">{typo(explication)}</p>']
    signature = [f'<p class="actu-maj">Mis à jour le <time datetime="{e(maj)}">{e(jour_long(maj, True))}</time> · '
         f'{len(entrees)}{NBSP}actualités depuis le {e(jour_long(debut))}</p>',
         f'<p class="actu-maj dos-signature">Publié par <a href="le-projet.html">Scénario</a> · Directeur de la publication{NBSP}: {e(DIRECTEUR)}</p>']
    if not meteo:
        h += signature
    actus = ' data-panneau="actus"' if meteo else ""
    if meteo:
        h.append('<div class="dos-onglets" role="tablist"><button type="button" role="tab" data-vue="meteo" aria-selected="true">⛅ Météo</button>'
                 f'<button type="button" role="tab" data-vue="actus" aria-selected="false">Actualités</button></div>')
    h.append("</div></section>")
    if meteo:
        h.append(f'<section class="actu-bloc" id="meteo" data-panneau="meteo"><div class="wrap dos-corps">{meteo}</div></section>')
        h.append('<div class="wrap dos-corps dos-maj">' + "".join(signature) + "</div>")
    if editions:
        lis = "".join(f'<li><time datetime="{e(x["date"])}">{e(jour_long(x["date"], True))}</time>'
                      f'<a href="archives/{e(x["date"])}.html">{typo(x["titre"] or "Édition du " + x["date"])}</a></li>' for x in editions[:6])
        h.append(f'<section class="actu-bloc" id="scenarios"{actus}><div class="wrap dos-corps"><h2 class="actu-label">Ce que Scénario en dit</h2>'
                 f'<ul class="dos-eds">{lis}</ul></div></section>')
    h.append(f'<section class="actu-bloc" id="chronologie"{actus}><div class="wrap dos-corps"><h2 class="actu-label">Jour après jour</h2>'
             + _bloc_jours(entrees) + "</div></section>")
    h.append('<section class="actu-bloc" id="editeur"><div class="wrap dos-corps"><h2 class="actu-label">Qui publie ce dossier</h2>'
             f'<p class="dos-editeur">Ce dossier est publié par <a href="le-projet.html">Scénario</a>, site édité par {e(DIRECTEUR)}, directeur de la publication '
             '(<a href="mentions-legales.html">mentions légales</a>). Les résumés « En clair » sont rédigés avec l\'aide d\'une intelligence artificielle, '
             'sous supervision humaine ; chaque actualité renvoie vers les articles des médias cités, qui restent la source. '
             'Une erreur à signaler&nbsp;? <a href="contact.html">Écrivez-nous</a>.</p></div></section>')
    temps = tuiles_meteo or {}
    liens = "".join(f'<li><a href="/dossiers/{slug(n)}.html">{typo(n)}{temps.get(n, "")}</a></li>' for n in autres_dossiers(lib, autres))
    pied = ['<section class="actu-bloc" id="autres-dossiers"><div class="wrap dos-corps">']
    if liens:
        pied.append(f'<h2 class="actu-label">Autres dossiers</h2><ul class="dos-autres">{liens}</ul>')
    pied.append('<p class="dos-retour"><a href="actualite.html">← L\'actualité du jour</a></p></div></section>')
    h.append("".join(pied))
    h.append("</main>")
    if meteo:
        h.append(JS_ONGLETS)
    page = page.replace("{{CONTENU}}", "\n".join(h))
    if image:
        page = avec_image(page, lib, image)
    return en_sous_dossier(page)


# ---------------------------------------------------------------- plan du site

def maj_sitemap(texte: str, pages: dict[str, str]) -> str:
    """Ajoute ou met à jour une entrée par dossier (slug -> date). Le reste du plan du site n'est pas touché."""
    for sl, jour in sorted(pages.items()):
        loc = f"{SITE}/dossiers/{sl}.html"
        motif = re.compile(r"(<loc>" + re.escape(loc) + r"</loc>\s*<lastmod>)[^<]*(</lastmod>)")
        if motif.search(texte):
            texte = motif.sub(lambda m: m.group(1) + jour + m.group(2), texte, count=1)
        else:
            bloc = (f"  <url>\n    <loc>{loc}</loc>\n    <lastmod>{jour}</lastmod>\n"
                    "    <changefreq>daily</changefreq>\n    <priority>0.5</priority>\n  </url>\n")
            texte = texte.replace("</urlset>", bloc + "</urlset>", 1)
    return texte


# ---------------------------------------------------------------- programme

def image_du_dossier(lib: str, explication: str, racine: Path = ROOT) -> str:
    """Chemin (depuis la racine du site) de l'image de partage du dossier ; elle est créée si besoin (une seule fois par thème).
    Chaîne vide si elle n'existe pas et ne peut pas être créée (pas de navigateur) : la page garde alors l'image générale."""
    chemin = f"assets/social/dossiers/{slug(lib)}.png"
    if not (racine / chemin).exists():
        try:
            sys.path.insert(0, str(ROOT / "scripts" / "social"))
            from generate_dossier_image import generer_si_absent
            generer_si_absent(lib, explication, racine / chemin)
        except Exception as err:        # noqa: BLE001 — jamais bloquant
            print(f"Image de dossier ignorée ({lib}) : {type(err).__name__}: {str(err)[:100]}")
    return chemin if (racine / chemin).exists() else ""


def ecrire(donnees: dict, registre: dict | None, css_page: str, racine: Path = ROOT) -> list[str]:
    """Met l'historique à jour, écrit les pages des thèmes qui en ont assez et le plan du site. Renvoie les thèmes publiés."""
    import climat
    import climat_page      # climat_page importe actualite : import au moment de l'appel
    chemin = racine / "data" / "dossiers.json"
    try:
        ancien = json.loads(chemin.read_text(encoding="utf-8")) if chemin.exists() else None
    except (OSError, ValueError):
        ancien = None
    histo = mettre_a_jour_historique(donnees, ancien)
    chemin.write_text(json.dumps(histo, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    publies = qualifies(histo)
    sortie = racine / "dossiers"
    sortie.mkdir(exist_ok=True)
    maj = donnees["genere_le"]
    tuiles = {}
    for l in climat_page.scores_par_theme(donnees):
        tuiles[l["theme"]] = f' <span class="dos-temp">{climat.icone(climat.meteo(l["score"])[0])} {climat.note_html(l["score"])}</span>'
    pages: dict[str, str] = {}
    for nom in publies:
        ens = histo["themes"][nom]["entrees"]
        explication = ((registre or {}).get(nom) or {}).get("explication") or ""
        if not explication:
            import themes
            explication = themes.explication_de(nom, registre)
        image = image_du_dossier(nom, explication, racine)
        (sortie / f"{slug(nom)}.html").write_text(rendre_page(nom, ens, explication, publies, maj, css_page, image,
                                                             climat_page.bloc_meteo_theme(donnees, nom, ens), tuiles), encoding="utf-8")
        pages[slug(nom)] = max(en["date"] for en in ens)
    plan = racine / "sitemap.xml"
    if pages and plan.exists():
        plan.write_text(maj_sitemap(plan.read_text(encoding="utf-8"), pages), encoding="utf-8")
    return publies


def main() -> int:
    sys.path.insert(0, str(Path(__file__).parent))
    import actualite as a
    import themes
    donnees = json.loads((ROOT / "data" / "actualite.json").read_text(encoding="utf-8"))
    registre = themes.charger_registre()
    publies = ecrire(donnees, registre, a.CSS_PAGE + themes.CSS)
    print(f"Dossiers publiés : {len(publies)} ({', '.join(publies)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
