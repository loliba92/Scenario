#!/usr/bin/env python3
"""Une édition dans la présentation « journal » : même texte, mêmes chiffres, nouvelle mise en page.

La page d'origine est lue, puis remontée dans le cadre commun (page_journal). Les repères lus par les autres
programmes (podcast, récap de la semaine, tableau des scénarios, navigation) gardent leur nom : question-text,
reponse-nette, dek, comprendre-text, card, gauge-num, why, france-line, essentiel-text, lexique…

Usage : python3 scripts/edition/edition_journal.py 2026-12-28 [2026-12-27 …]
Sans danger à relancer : une page déjà convertie n'est pas modifiée, sauf l'adresse de la feuille de style."""
from __future__ import annotations

import html
import re
import sys
from itertools import product
from pathlib import Path

from bs4 import BeautifulSoup

import build_html
import page_journal

ROOT = Path(__file__).resolve().parents[2]
NOMS = {"favorable": "Favorable", "stable": "Stable", "degrade": "Dégradé"}
FEUILLE = re.compile(r"(assets/journal\.css\?v=)[0-9a-f]+")
PARTAGE = """<script>
  (function(){
    var b = document.getElementById("partager");
    if (!b) return;
    var url = (document.querySelector('link[rel="canonical"]') || {}).href || location.href;
    b.hidden = false;
    b.addEventListener("click", function(){
      if (navigator.share) { navigator.share({ title: document.querySelector("h1").textContent, url: url }).catch(function(){}); return; }
      if (navigator.clipboard) navigator.clipboard.writeText(url).then(function(){
        b.textContent = "Lien copié";
        setTimeout(function(){ b.textContent = "Partager"; }, 2000);
      });
    });
  })();
  // Sur grand écran, les trois analyses s'ouvrent ensemble : les colonnes passent l'une sous l'autre, sans trou.
  document.querySelectorAll(".card-suite").forEach(function(d, i, tous){
    d.firstElementChild.addEventListener("click", function(e){
      e.preventDefault();
      (innerWidth < 800 ? [d] : tous).forEach(function(x){ x.open = true; });
      if (innerWidth >= 800) d.closest(".card").scrollIntoView();
    });
  });
</script>"""


def typo(s: str) -> str:
    """Espace insécable avant les signes doubles et le signe %, ni flèche ni pictogramme en fin de lien."""
    s = re.sub(r"(?<=\d)[ \u00a0\u202f](?=\d{3}(?!\d))", "\u00a0", s)     # « 6 500 » ne se coupe pas en fin de ligne
    s = re.sub(r"[ \u00a0\u202f]*[↗→↑↓](?=\s*(?:<|$))", "", s)
    return re.sub(r" (?=[?!:;»%])", "\u00a0", s).replace("« ", "«\u00a0")


def dedans(el) -> str:
    return typo(el.decode_contents().strip()) if el else ""


def texte(el) -> str:
    return re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip() if el else ""


def eventail_trois(parts: list[tuple[str, int]]) -> str:
    """Trois issues au lieu de deux : vingt traits, le faisceau le plus fourni en couleur."""
    total = sum(p for _, p in parts) or 1
    nb = [max(1, round(20 * p / total)) for _, p in parts]
    nb[nb.index(max(nb))] += 20 - sum(nb)
    fort = max(range(len(parts)), key=lambda i: parts[i][1])
    traits = noms = ""
    y, rang = 8.0, 0
    for i, (nom, pct) in enumerate(parts):
        cl = ' class="ev-r"' if i == fort else ""
        debut = y
        for _ in range(nb[i]):
            dep = 72 + (rang - 9.5) * 1.1
            traits += f'<path{cl} d="M0,{dep:.1f} C85,{dep:.1f} 105,{y:.1f} 178,{y:.1f}"/>'
            y += 4.4
            rang += 1
        noms += f'<text{cl} x="188" y="{(debut + y - 4.4) / 2 + 6:.0f}">{nom} {pct}\u00a0%</text>'
        y += 20
    return (f'<svg class="eventail" viewBox="0 0 345 146" role="img" aria-label="'
            + ", ".join(f"{n}\u00a0: {p}\u00a0%" for n, p in parts) + f'">{traits}{noms}</svg>')


def carte(card, bref: str = "") -> str:
    """bref : la phrase « Ce qu'on évalue » des éditions longues ; l'analyse complète se déplie alors en dessous."""
    kind = card["data-kind"]
    pct = re.sub(r"\D", "", texte(card.select_one(".gauge-num")))
    why = [dedans(p) for p in card.select("p.why")]
    france = card.select_one(".france-line")
    lib = france.select_one(".field-label")
    if lib:
        lib.extract()
    france_txt = re.sub(r'\s*<span class="evo-arrow[^>]*>.*?</span>', "", dedans(france))
    france_txt = re.sub(r"(Plutôt \w+ pour la France\.)\s*$", r"<span>\1</span>", france_txt)   # l'avis reste séparé du fait
    suite = "".join(f'\n  <p class="why">{p}</p>' for p in why[0 if bref else 1:])
    champs = ""
    for li in card.select(".field li"):
        avant, apres = texte(li.select_one(".evo-prev")), texte(li.select_one(".evo-current"))
        champs += (f'\n    <li><span class="field-name">{typo(html.escape(texte(li.select_one(".field-name"))))}</span> '
                   f'<b class="evo-current">{typo(html.escape(apres))}</b>'
                   + (f' <span class="evo-prev">{typo(html.escape(avant))}</span>' if avant else "") + "</li>")
    if champs:
        suite += f'\n  <div class="field"><span class="field-label">Ce que cela changerait</span><ul>{champs}\n  </ul></div>'
    if suite:
        suite = f'\n  <details class="card-suite"><summary>Lire l\'analyse complète</summary>{suite}\n  </details>'
    premier = f'<p class="card-bref">{bref}</p>' if bref else f'<p class="why">{why[0] if why else ""}</p>'
    return f"""<article class="card" data-kind="{kind}">
  <div class="card-head"><span class="kind-tag">{NOMS[kind]}</span> <div class="gauge" data-pct="{pct}"><div class="gauge-num">{pct}%</div></div></div>
  <div class="card-body">
  <h3>{html.escape(typo(texte(card.select_one("h3"))), quote=False)}</h3>
  {premier}{suite}
  <div class="france-line" data-france-impact="{france.get("data-france-impact", "")}"><span class="field-label">En France</span> {france_txt.strip()}</div>
  </div>
</article>"""


def marge(faits, chiffres: str, graphe: str, lexique: str) -> str:
    """Place les blocs de la marge pour qu'elle avance avec le texte : ni trou entre deux blocs, ni colonne plus longue que l'autre.
    Hauteurs estimées en pixels (mesurées sur dix éditions) ; toutes les dispositions possibles sont comparées.
    Un encadré « Comprendre » qui ne tient pas dans la marge reste dans le fil du texte."""
    nu = lambda h: len(re.sub(r"(?:<[^>]+>|\s)+", " ", h))
    ESPACE = 29
    h_chiffres = chiffres.count('class="indicator"') * 135 + ESPACE if chiffres else 0
    h_graphe = 119 + graphe.count('class="dc-bar-row"') * 57 + ESPACE
    h_lexique = 70 + nu(lexique) * 0.46 + lexique.count("<dt") * 33 + ESPACE
    n = len(faits)
    encadres = [i for i, f in enumerate(faits) if f[0] == "note"]

    def essai(en_ligne, places, m):
        """places : {rang dans le texte: hauteurs des blocs de marge posés juste avant ce paragraphe} ;
        m : largeur de la marge, en centièmes."""
        ligne, etire = 69 * (95.4 - m) / 60.4, (35 / m) ** 0.8
        y_texte, y_marge, trous = 0.0, h_chiffres * etire, 0.0
        for i in range(n + 1):
            for h in places.get(i, ()):
                trous += max(0, y_texte - y_marge)
                y_marge = max(y_marge, y_texte) + h * etire
            if i < n and faits[i][0] == "texte":
                y_texte += -int(-faits[i][2] // ligne) * 26 + 15
            elif i in en_ligne:
                y_texte += faits[i][2] * 0.3 + 120
        return trous * 1.5 + abs(y_texte - y_marge)

    # Dans la marge, un encadré se place à côté du paragraphe qu'il explique (juste avant lui) ou du suivant.
    meilleur = None
    for posees in product(*[(None, i - 1, i) for i in encadres]):
        en_ligne = {e for e, p in zip(encadres, posees) if p is None}
        for g in (range(1, n) if graphe else [None]):
            for l in (range(1, n) if lexique else [None]):
                blocs = {}
                for e, p in zip(encadres, posees):
                    if p is not None:
                        blocs.setdefault(p, []).append((faits[e][2] * 0.46 + 95 + ESPACE, e))
                if g is not None:
                    blocs.setdefault(g, []).append((h_graphe, "g"))
                if l is not None:
                    blocs.setdefault(l, []).append((h_lexique, "l"))
                hauteurs = {k: [h for h, _ in v] for k, v in blocs.items()}
                for m in (35, 33, 37, 31, 39, 29):
                    cout = essai(en_ligne, hauteurs, m) + 25 * len(en_ligne) + 8 * abs(m - 35)
                    if meilleur is None or cout < meilleur[0]:
                        meilleur = (cout, en_ligne, blocs, m)
    _, en_ligne, blocs, m = meilleur
    # « --o » : l'ordre de lecture sur téléphone, où tout se suit (chiffres, texte avec ses encadrés, mots difficiles).
    bloc = lambda h, o, note=True: f'<div class="{"note" if note else "fil-texte"}" style="--o:{o}">{h}</div>'
    sortie = [bloc(chiffres, 0)] if chiffres else []
    for i in range(n + 1):
        for _, quoi in blocs.get(i, ()):
            sortie.append(bloc(graphe, n) if quoi == "g" else bloc(lexique, 99) if quoi == "l" else bloc(faits[quoi][1], 2 * quoi + 1))
        if i < n and (faits[i][0] == "texte" or i in en_ligne):
            sortie.append(bloc(faits[i][1], 2 * i + 1, note=False))
    return f'<div class="ed-texte" style="--m:{m}%">\n' + "\n".join(sortie) + "\n  </div>"


def contenu(s, date: str) -> str:
    """Le corps de la page, écrit comme depuis la racine du site."""
    un = s.select_one
    h1 = build_html.mots_entiers(html.escape(typo(texte(un("h1"))), quote=False))
    question = texte(un(".question-text"))
    cartes = s.select("#scenarios article.card")
    parts = [(NOMS[c["data-kind"]], int(re.sub(r"\D", "", texte(c.select_one(".gauge-num"))))) for c in cartes]
    nette = re.search(r"(oui|non), à (\d+)", texte(un(".reponse-nette")).replace("\u00a0", " "))
    if nette:
        dessin = (f'<p class="reponse-nette sr">Notre réponse&nbsp;: {nette[1]}, à {nette[2]}&nbsp;%</p>'
                  + build_html.eventail({"mot": nette[1], "pct": int(nette[2])}).replace('role="img"', 'aria-hidden="true"'))
    else:
        dessin = eventail_trois(parts)
    credit = dedans(un(".footer-photo-credit"))
    credit = re.sub(r"<svg.*?</svg>\s*", "", credit, flags=re.S).replace("Photo d'illustration. ", "Photo&nbsp;: ")

    # Les faits : le texte court à gauche, les encadrés, les chiffres et les mots difficiles se posent dans la marge de droite.
    enjeu, faits = "", []
    for el in un("#contexte").select(".enjeu-box, p.dek, .comprendre-box"):
        if el.name == "p":
            faits.append(("texte", f'<p class="dek">{dedans(el)}</p>', len(texte(el))))
            continue
        nom = "enjeu" if "enjeu-box" in el["class"] else "comprendre"
        lab = "" if nom == "enjeu" else '<span class="comprendre-label">Comprendre</span>\n  '
        bloc = (f'<div class="{nom}-box">\n  {lab}<p class="{nom}-lead">{dedans(el.select_one(f".{nom}-lead"))}</p>\n'
                f'  <p class="{nom}-text">{dedans(el.select_one(f".{nom}-text"))}</p>\n</div>')
        if nom == "enjeu":
            enjeu = bloc
        else:
            faits.append(("note", bloc, len(texte(el))))
    chiffres = ""
    for ind in s.select(".indicator"):
        val = ind.select_one(".value")
        delta = val.select_one(".delta")
        note = dedans(delta.extract()) if delta else ""
        chiffres += (f'\n    <div class="indicator"><span class="value">{dedans(val)}</span> <span class="label">{dedans(ind.select_one(".label"))}</span>'
                     + (f' <span class="delta">{note}</span>' if note else "") + "</div>")
    if chiffres:
        chiffres = f'<div class="indicator-strip"><h2>Les chiffres</h2>{chiffres}\n  </div>'
    graphe = un(".dc-chart-box")
    if graphe:
        lignes = "".join(str(r) for r in graphe.select(".dc-bar-row"))
        graphe = (f'<figure class="dc-chart-box"><figcaption class="dc-chart-lead">{dedans(graphe.select_one(".dc-chart-lead"))}</figcaption>'
                  f'<div class="dc-bars" role="img" aria-label="{html.escape(graphe.select_one(".dc-bars").get("aria-label", ""))}">{typo(lignes)}</div>'
                  f'<p class="dc-chart-caption">{dedans(graphe.select_one(".dc-chart-caption"))}</p></figure>')
    lexique = "".join(f'<dt id="{dt.get("id", "")}">{dedans(dt)}</dt><dd>{dedans(dt.find_next_sibling("dd"))}</dd>' for dt in s.select("#lexique dl dt"))

    faits = marge(faits, chiffres, graphe or "", f'<div class="lexique" id="lexique"><h2>Les mots difficiles</h2><dl class="glossary">{lexique}</dl></div>' if lexique else "")

    # L'essentiel : la question n'est pas réaffichée si c'est déjà celle du haut de page.
    ess = ""
    plat = lambda t: re.sub(r"\W+", "", t).lower()
    for p in s.select(".essentiel-box > p.essentiel-text"):
        ess += f'\n    <p class="essentiel-text"{" hidden" if plat(texte(p)) == plat(question) else ""}>{dedans(p)}</p>'
    delta = un(".delta-france")
    d_txt = delta.select_one(".delta-text")
    mot = texte(d_txt.select_one(".delta-word"))
    fort = d_txt.select_one("strong")
    if fort:
        fort.extract()
    for svg in d_txt.select("svg"):
        svg.extract()
    d_reste = dedans(d_txt).strip()
    d_reste = d_reste[:1].upper() + d_reste[1:]
    d_reste = re.sub(r"^[,.]\s*(\w)", lambda m: m[1].upper(), d_reste)
    retenir = dedans(un(".retenir-text"))

    connexes = ""
    for a in s.select(".related-articles:not(.theme-more) a.related-articles-item"):
        img = a.select_one("img")
        if img and not (ROOT / "archives" / img["src"]).exists():   # photo retirée depuis : la vignette de la page Scénarios
            vignette = f"../assets/social/archive-thumbs/{Path(img['src']).stem}.jpg"
            img = {"src": vignette} if (ROOT / "archives" / vignette).exists() else None
        connexes += (f'\n      <li><a href="{html.escape(a["href"])}" class="related-articles-item">'
                     + (f'<img class="related-articles-image" src="{html.escape(img["src"])}" alt="" width="1200" height="675" loading="lazy" decoding="async" onerror="this.remove()">' if img else "")
                     + f'<span class="related-articles-date">{dedans(a.select_one(".related-articles-date"))}</span> '
                     f'<span class="related-articles-title">{dedans(a.select_one(".related-articles-title"))}</span></a></li>')
    domaine = (un('meta[name="domain"]') or {}).get("content", "")
    slug = build_html.theme_slug_du_domaine((un('meta[property="article:section"]') or {}).get("content", "")) or build_html.theme_slug_du_domaine(domaine)
    matiere = (f'<a class="suite" href="../themes/{slug}.html">Tous les scénarios «&nbsp;{html.escape(build_html.THEME_SLUG_LABELS[slug])}&nbsp;»</a>' if slug else "")
    sources = "".join(f"\n      <li>{dedans(li)}</li>" for li in s.select(".sources-list li"))
    note = dedans(un(".indicators-note")).replace(" →</a>", "</a>")
    brefs = {}
    for li in s.select(".stakes-branches li"):
        li.select_one(".stakes-tag").extract()
        brefs[li["data-kind"]] = dedans(li)

    return f"""<main class="ed">
<section class="hero" id="contexte">
  <div class="wrap ed-une">
    <figure class="ed-photo"><img class="article-image-photo" src="../assets/social/topic-images/{date}-wide.jpg" alt="" width="1200" height="675" fetchpriority="high" data-secours="../assets/social/topic-images/{date}.jpg" onerror="this.onerror=null;this.src=this.dataset.secours"><figcaption>{credit}</figcaption></figure>
    <div class="ed-titre">
      <p class="eyebrow">{dedans(un(".eyebrow"))}</p>
      <h1>{h1}</h1>
      <p class="question-text">{html.escape(typo(question), quote=False)}</p>
      {dessin}
    </div>
  </div>
  <div class="wrap ed-barre">
    <nav class="toc" aria-label="Sommaire de l'édition"><a href="#scenarios">Les scénarios</a><a href="#essentiel">L'essentiel</a></nav>
    <button type="button" id="partager" hidden>Partager</button>
  </div>
</section>

<section class="ed-faits">
  <div class="wrap">
{enjeu}
  {faits}
  </div>
</section>

<section class="scenarios" id="scenarios">
  <div class="wrap">
    <h2 class="section-title">{dedans(un("#scenarios .section-title"))}</h2>
    <div class="cards">

{(chr(10) * 2).join(carte(c, brefs.get(c["data-kind"], "")) for c in cartes)}

    </div>
    <p class="indicators-note">{note}</p>
  </div>
</section>

<section class="ed-essentiel" id="essentiel">
  <div class="wrap ed-grille">
  <div class="essentiel-box"><h2>L'essentiel</h2>{ess}
  </div>
  <div class="ed-cote">
    <div class="retenir-box" id="retenir"><h2>À retenir</h2><p class="retenir-text">{retenir}</p></div>
    <div class="delta-france" data-kind="{delta.get("data-kind", "")}"><p class="essentiel-text delta-text"><strong>Pour la France&nbsp;: <span class="delta-word">{mot}</span>.</strong> {d_reste}</p></div>
  </div>
  </div>
</section>

<section class="related-articles">
  <div class="wrap">
    <h2 class="section-title">À lire aussi</h2>
    <ul class="related-articles-list">{connexes}
    </ul>
    {matiere}
  </div>
</section>

<section class="sources" id="sources">
  <div class="wrap">
    <h2 class="section-title">Sources</h2>
    <ul class="sources-list">{sources}
    </ul>
    <a class="suite" href="../sources.html#{date}">La revue de presse du jour</a>
  </div>
</section>
</main>"""


def tete(page: str) -> str:
    """Le <head> d'origine (titre, partage, données pour les moteurs) sans l'ancien habillage."""
    haut = page[page.index("<head>") + 6:page.index("</head>")]
    haut = re.sub(r"<style.*?</style>", "", haut, flags=re.S)
    haut = re.sub(r'<link\b[^>]*(?:fonts\.g|rel="(?:icon|manifest|apple-touch-icon|preconnect|stylesheet|preload)")[^>]*>', "", haut)
    haut = re.sub(r'<meta\b[^>]*(?:theme-color|color-scheme|apple-mobile-web-app)[^>]*>', "", haut)
    haut = re.sub(r"<script(?![^>]*ld\+json)[^>]*>.*?</script>", "", haut, flags=re.S)
    haut = re.sub(r"(<meta name=\"domain\"[^>]*>)(.*)\1", r"\1\2", haut, flags=re.S)
    return re.sub(r"\n\s*\n+", "\n", haut).strip()


def convertir(page: str, date: str) -> str:
    if '<main class="ed">' in page:
        return FEUILLE.sub(lambda m: m[1] + FEUILLE.search(build_html.tete_journal())[0].rsplit("=", 1)[1], page)
    s = BeautifulSoup(page, "html.parser")
    numero = html.escape(texte(s.select_one(".masthead .edition"))).replace("Édition du ", "").replace(" ", "\u00a0")
    nav = re.search(r"<!-- edition-nav -->.*?<!-- /edition-nav -->", page, re.S)
    nav = re.sub(r"← | →", "", nav[0]).replace('    <p class="section-label">Autres éditions</p>\n', "") if nav else ""
    corps = page_journal.GABARIT.read_text(encoding="utf-8")
    corps = corps[corps.index("<body>"):].replace("{{CONTENU}}", "{{CONTENU}}\n" + nav)
    corps = corps.replace("Scéna<span>rio</span></a>\n      </div>", f'Scéna<span>rio</span></a>\n      </div>\n      <div class="edition">{numero}</div>', 1)
    corps = page_journal.en_sous_dossier(corps.replace(nav, "{{NAV}}") if nav else corps).replace("{{NAV}}", nav)
    corps = corps.replace("{{CONTENU}}", contenu(s, date))
    corps = corps.replace("</body>", f'<script defer src="../assets/edition-audio.js"></script>\n{PARTAGE}\n</body>')
    return (f'<!DOCTYPE html>\n<html lang="fr" class="journal">\n<head>\n{tete(page)}\n{build_html.tete_journal("../")}\n</head>\n{corps}')


def main(dates: list[str]) -> int:
    for date in dates:
        f = ROOT / "archives" / f"{date}.html"
        avant = f.read_text(encoding="utf-8")
        apres = convertir(avant, date)
        if apres != avant:
            f.write_text(apres, encoding="utf-8")
        print(date, "convertie" if apres != avant else "déjà à jour")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
