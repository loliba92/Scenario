#!/usr/bin/env python3
"""Une édition dans la présentation « journal » : même texte, mêmes chiffres, nouvelle mise en page.

La page d'origine est lue, puis remontée dans le cadre commun (page_journal). Les repères lus par les autres
programmes (podcast, récap de la semaine, tableau des scénarios, navigation) gardent leur nom : question-text,
reponse-nette, dek, comprendre-text, card, gauge-num, why, france-line, essentiel-text, lexique…

Usage : python3 scripts/edition/edition_journal.py 2026-12-28 [2026-12-27 …]
        python3 scripts/edition/edition_journal.py --derniere      (après la publication du jour, voir post-edition.yml)
        python3 scripts/edition/edition_journal.py --apercu        (preview.html, voir daily-preview.yml)
Si une seule phrase de l'édition manquait dans la nouvelle page, celle-ci n'est pas écrite.
Sans danger à relancer : une page déjà convertie n'est pas modifiée, sauf l'adresse de la feuille de style."""
from __future__ import annotations

import html
import re
import sys
from itertools import product
from pathlib import Path

from bs4 import BeautifulSoup, NavigableString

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


EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F]+ *")


def sans_emoji(t: str) -> str:
    return EMOJI.sub("", t).strip()


def graphique(boite) -> str:
    """Les chiffres en barres (lignes HTML ou, plus anciennement, un dessin de barres) ; une courbe garde son dessin, sur toute la largeur."""
    svg, lead = boite.select_one("svg"), dedans(boite.select_one(".dc-chart-lead"))
    fin = f'<p class="dc-chart-caption">{dedans(boite.select_one(".dc-chart-caption"))}</p></figure>'
    debut = lambda cl: f'<figure class="dc-chart-box{cl}"><figcaption class="dc-chart-lead">{lead}</figcaption>'
    if not svg:
        lignes = "".join(str(r) for r in boite.select(".dc-bar-row"))
        return debut("") + f'<div class="dc-bars" role="img" aria-label="{html.escape(boite.select_one(".dc-bars").get("aria-label", ""))}">{typo(lignes)}</div>' + fin
    nom, barres = html.escape(svg.get("aria-label", "")), svg.select("rect.dc-bar")
    if not barres:
        if not svg.find(True):
            raise ValueError("courbe dessinée par un script : à figer d'abord dans la page")
        return debut(" courbe") + re.sub(r"\bviewbox=", "viewBox=", re.sub(r"\bpreserveaspectratio=", "preserveAspectRatio=", str(svg))) + fin
    maxi = max(float(b["width"]) for b in barres)
    lignes = ""
    for nom_b, b, val in zip(svg.select(".dc-bar-label"), barres, svg.select(".dc-bar-value"), strict=True):
        lignes += (f'<div class="dc-bar-row"><span class="dc-bar-label">{dedans(nom_b)}</span><span class="dc-bar-line">'
                   f'<span class="{" ".join(b["class"])}" style="width:{float(b["width"]) / maxi * 70:.0f}%"></span>'
                   f'<span class="dc-bar-value">{dedans(val)}</span></span></div>')
    return debut("") + f'<div class="dc-bars" role="img" aria-label="{nom}">{typo(lignes)}</div>' + fin


def rendez_vous(boite) -> str:
    """Le calendrier « Les rendez-vous à surveiller » de certaines éditions : une date, l'événement, ce qui s'y joue."""
    lignes = "".join(f'\n    <li><b>{dedans(li.select_one(".list-box-rank"))}</b><span><strong>{dedans(li.select_one(".list-box-title"))}</strong> '
                     f'{dedans(li.select_one(".list-box-meta"))}</span></li>' for li in boite.select("li"))
    pied = dedans(boite.select_one(".list-box-foot"))
    return (f'<div class="rendez-vous"><h2>{dedans(boite.select_one(".list-box-label"))}</h2><ul>{lignes}\n  </ul>'
            + (f'<p class="dc-chart-caption">{pied}</p>' if pied else "") + "</div>")


# Repères de l'ancien habillage, absents de la nouvelle page par choix : tout le reste du texte doit s'y retrouver.
HABILLAGE = (".share-block, .rappel-edition, .masthead, .topnav, .intro-banner, .weekly-banner, .top-updates, .follow-inline, .section-label, .field-label, "
             ".gauge-word, .delta-gauge, .legal-links, .social-links, .pubdate, .footer-meta, .cross-link, .enjeu-label, .retenir-label, .question-label, "
             ".stakes-tag, .dc-chart-label, .archive-list, .caveat, .evo-arrow, .edition-nav, .share-inline, .toc, .skip-link, .bottom-nav, .related-articles .section-title, "
             ".article-image-masthead, .btn-outline, .related-articles-more, .theme-more, .stakes-label, .devise-footer, script, style, svg, template, button, head")


def manques(avant: str, apres: str) -> list[str]:
    """Les textes de l'ancienne page introuvables dans la nouvelle."""
    nu = lambda t: re.sub(r"\W+", "", t).lower()
    s = BeautifulSoup(avant, "html.parser")
    for x in s.select(HABILLAGE):
        x.extract()
    tout = nu(BeautifulSoup(apres, "html.parser").get_text())
    return [p.strip() for t in s.find_all(string=True) if type(t) is NavigableString and not GENERIQUE.search(t)
            for p in re.split(r"(?<=[.!?…»])\s+", t) if len(nu(p)) > 3 and nu(p) not in tout]


GENERIQUE = re.compile(r"Voici pourquoi\.|Démarrons par les faits|Notre évaluation de l'impact|revue de presse du jour|Photo d'illustration|^\s*Petit lexique|Voir toutes les éditions|Voir tous les |En savoir plus sur notre méthode")


def debut_et_suite(p: str, maxi: int = 290) -> tuple[str, str]:
    """Les premières phrases entières d'un paragraphe (jamais au milieu d'un lien ou d'un mot en gras), puis le reste."""
    if len(re.sub(r"<[^>]+>", "", p)) <= maxi + 60:
        return p, ""
    coupe = 0
    for m in re.finditer(r"(?<=[.!?…»])\s+(?=[A-ZÀ-ÝŒ«<])", p):
        tete = p[:m.start()]
        if len(re.findall(r"<(?!/)", tete)) != len(re.findall(r"</", tete)):
            continue
        if coupe and len(re.sub(r"<[^>]+>", "", tete)) > maxi:
            break
        coupe = m.end()
    return (p[:coupe].strip(), p[coupe:].strip()) if coupe else (p, "")


def carte(card, bref: str = "") -> str:
    """bref : la phrase « Ce qu'on évalue » des éditions longues ; l'analyse complète se déplie alors en dessous."""
    kind = card["data-kind"]
    pct = re.sub(r"\D", "", texte(card.select_one(".gauge-num")))
    why = [dedans(p) for p in card.select("p.why")]
    if why and not bref:                          # trois débuts de même longueur : pas de blanc sous la carte la plus courte
        why[0:1] = [x for x in debut_et_suite(why[0]) if x]
    france = card.select_one(".france-line")
    lib = france.select_one(".field-label")
    if lib:
        lib.extract()
    france_txt = re.sub(r'\s*<span class="evo-arrow[^>]*>.*?</span>', "", dedans(france))
    france_txt = re.sub(r"(Plutôt \w+ pour la France\.)\s*$", r"<span>\1</span>", france_txt)   # l'avis reste séparé du fait
    france_txt = re.sub(r"→\s*(?=(?:<span>)?(?:Plutôt|Neutre|Assez|Très))", "", france_txt)
    suite = "".join(f'\n  <p class="why">{p}</p>' for p in why[0 if bref else 1:] + [dedans(p) for p in card.select("p.indicators-note")])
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
  <h3>{html.escape(typo(sans_emoji(texte(card.select_one("h3")))), quote=False)}</h3>
  {premier}{suite}
  <div class="france-line" data-france-impact="{france.get("data-france-impact", "")}"><span class="field-label">En France</span> {france_txt.strip()}</div>
  </div>
</article>"""


def hauteur(genre: str, bloc: str, m: int) -> float:
    """Hauteur estimée d'un bloc, en pixels, quand la marge fait `m` centièmes de la largeur (mesurée sur 139 éditions)."""
    haut_titre = 42 if 'class="dek-titre"' in bloc else 0
    nu = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", re.sub(r"<h2.*?</h2>", "", bloc) if genre == "texte" else bloc)).strip()
    if genre == "texte":
        return haut_titre - int(-len(nu) // (76 * (95.4 - m) / 60.4)) * 26
    if genre == "ligne":
        return len(nu) * 0.3 + 95
    signes, etire = len(nu.replace(" ", "")), (35 / m) ** 0.8
    if genre == "chiffres":
        return bloc.count('class="indicator"') * 135 * etire
    if genre == "graphe":
        return (125 + bloc.count('class="dc-bar-row"') * 60) * etire
    if genre == "lexique":
        return (75 + signes * 0.49 + bloc.count("<dt") * 35) * etire
    return (signes * 0.55 + 92) * etire


def marge(faits, chiffres: str, graphe: str, lexique: str) -> str:
    """Place les blocs de la marge pour qu'elle avance avec le texte : ni trou entre deux blocs, ni colonne plus longue que l'autre.
    Toutes les dispositions possibles sont comparées.
    Un encadré « Comprendre » qui ne tient pas dans la marge reste dans le fil du texte."""
    n = len(faits)
    encadres = [i for i, f in enumerate(faits) if f[0] == "note"]
    LARGEURS = (35, 33, 37, 31, 39, 29)
    H = {m: {"chiffres": hauteur("chiffres", chiffres, m) + 29 if chiffres else 0, "g": hauteur("graphe", graphe, m) + 29, "l": hauteur("lexique", lexique, m) + 29,
             **{i: hauteur("texte", f[1], m) + 15 if f[0] == "texte" else (hauteur("encadre", f[1], m) + 29, hauteur("ligne", f[1], m) + 20) for i, f in enumerate(faits)}}
         for m in LARGEURS}

    debuts, fins = [], []

    def essai(en_ligne, blocs, h):
        """blocs : {rang dans le texte: blocs de marge posés juste avant ce paragraphe} ; le vide à éviter, en pixels."""
        y_texte, y_marge, trous = 0.0, h["chiffres"], 0.0
        debuts[:] = [0.0]                        # le haut de chaque bloc du texte
        for i in range(n + 1):
            for q in blocs.get(i, ()):
                trous += max(0, y_texte - y_marge)
                y_marge = max(y_marge, y_texte) + (h[q] if q in ("g", "l") else h[q][0])
            if i < n and faits[i][0] == "texte":
                y_texte += h[i]
            elif i in en_ligne:
                y_texte += h[i][1]
            debuts.append(y_texte)
        fins[:] = [y_texte, y_marge]
        # Un texte plus long que la marge finit sur toute la largeur (voir plus bas) : il gêne moins qu'une marge trop longue.
        return trous * 1.5 + (y_marge - y_texte if y_marge > y_texte else (y_texte - y_marge) * 0.6)

    # Dans la marge, un encadré se place à côté du paragraphe qu'il explique (juste avant lui) ou d'un voisin.
    large = len(encadres) < 3
    places = [(None, *range(max(0, i - 2), min(n, i + 2))) if large else (None, i - 1, i) for i in encadres]
    essais = []
    for posees in product(*places):
        en_ligne = {e for e, p in zip(encadres, posees) if p is None}
        for g in (range(n) if graphe else [None]):
            for l in (range(1, n) if lexique else [None]):
                blocs = {}
                for q, p in [*zip(encadres, posees), ("g", g), ("l", l)]:
                    if p is not None:
                        blocs.setdefault(p, []).append(q)
                essais.append((essai(en_ligne, blocs, H[35]) + 25 * len(en_ligne), len(essais), en_ligne, blocs))
    # Les meilleures dispositions, puis la largeur de marge qui convient le mieux à chacune.
    meilleur = min(((essai(e, b, H[m]) + 25 * len(e) + 8 * abs(m - 35), rang, e, b, m) for _, rang, e, b in sorted(essais, key=lambda x: x[:2])[:60] for m in LARGEURS),
                   key=lambda x: x[:2])
    _, _, en_ligne, blocs, m = meilleur
    # La marge est finie bien avant le texte : les derniers paragraphes prennent toute la largeur, sur deux colonnes.
    essai(en_ligne, blocs, H[m])
    pleine = n
    if fins[0] - fins[1] > 140:
        while pleine and (faits[pleine - 1][0] == "texte" or pleine - 1 in en_ligne) and debuts[pleine - 1] >= fins[1] - 12:
            pleine -= 1
        if n - pleine == 1 and len(re.sub(r"<[^>]+>", "", faits[n - 1][1])) < 600:      # un seul paragraphe court ne se coupe pas en deux colonnes
            pleine = n
    # « --o » : l'ordre de lecture sur téléphone, où tout se suit (chiffres, texte avec ses encadrés, mots difficiles).
    bloc = lambda h, o, note=True: f'<div class="{"note" if note else "fil-texte"}" style="--o:{o}">{h}</div>'
    sortie = [bloc(chiffres, 0)] if chiffres else []
    for i in range(n + 1):
        for quoi in blocs.get(i, ()):
            sortie.append(bloc(graphe, n) if quoi == "g" else bloc(lexique, 99) if quoi == "l" else bloc(faits[quoi][1], 2 * quoi + 1))
        if i == pleine < n:
            sortie.append(f'<div class="fil-texte pleine" style="--o:{2 * i + 1}">{"".join(f[1] for f in faits[i:])}</div>')
        elif i < pleine and (faits[i][0] == "texte" or i in en_ligne):
            sortie.append(bloc(faits[i][1], 2 * i + 1, note=False))
    return f'<div class="ed-texte" style="--m:{m}%">\n' + "\n".join(sortie) + "\n  </div>"


ECHEANCE = re.compile(r"\bd['’]ici(?: à| au| le| la)?\s+((?:(?:la )?fin (?:de )?)?(?:\d{1,2}(?:er)?\s+)?(?:[a-zéûà]+\s+)?20\d\d)", re.I)


def echeance_si_redite(titre: str, question: str) -> str:
    """La date limite, si la question ne dit rien de plus que le titre à part elle ; chaîne vide sinon (retour du propriétaire, 28 décembre 2026).
    Le sous-titre affiché est alors la phrase de « L'enjeu en clair », qui apporte un fait de plus."""
    date = ECHEANCE.search(question.replace("\u00a0", " "))
    if not titre.rstrip().endswith("?") or not date:
        return ""
    mots = lambda t: {m[:5] for m in re.findall(r"\w{4,}", t.lower())}
    du_titre, neufs = mots(titre), mots(ECHEANCE.sub("", question.replace("\u00a0", " "))) - mots(titre)
    return date[1] if du_titre and len(du_titre & mots(question)) / len(du_titre) >= 0.7 and len(neufs) <= 2 else ""


def ouverture_de_contexte(bloc: str) -> str:
    """Le même bandeau d'ouverture chaque jour (28 décembre 2026). Quand sa phrase d'accroche est déjà le sous-titre de la page, la première
    phrase de l'introduction prend sa place en grand."""
    m = re.search(r'<p class="enjeu-text">(.*?)</p>', bloc, re.S)
    debut, _, suite = (m[1] if m else "").partition(". ")
    if not suite or debut.count("<") != debut.count(">") or debut.count("<a") != debut.count("</a") or len(debut.split()) > 30:
        debut, suite = "", m[1] if m else ""
    if "<" not in debut:
        debut = build_html.mots_entiers(debut)
    neuf = (f'<p class="enjeu-lead">{debut}.</p>\n  ' if debut else "") + f'<p class="enjeu-text">{suite}</p>'
    bloc = re.sub(r'<p class="enjeu-lead">.*?</p>\s*', "", bloc, count=1, flags=re.S)
    return bloc.replace(m[0], neuf, 1) if m else bloc


def contenu(s, date: str) -> str:
    """Le corps de la page, écrit comme depuis la racine du site."""
    un = s.select_one
    h1 = build_html.mots_entiers(html.escape(typo(texte(un("h1"))), quote=False))
    question = sans_emoji(texte(un(".question-text")))
    echeance = echeance_si_redite(texte(un("h1")), question) if un(".enjeu-lead") else ""
    sous_titre = f'<p class="question-text">{html.escape(typo(question), quote=False)}</p>'
    if echeance:
        sous_titre = (sous_titre.replace('"question-text"', '"question-text sr"') + f'\n      <p class="sous-titre">{dedans(un(".enjeu-lead"))}</p>'
                      f'\n      <p class="ed-echeance">Échéance&nbsp;: {html.escape(echeance)}</p>')
    cartes = s.select("#scenarios article.card")
    parts = [(NOMS[c["data-kind"]], int(re.sub(r"\D", "", texte(c.select_one(".gauge-num"))))) for c in cartes]
    nette = re.search(r"(oui|non), à (\d+)", texte(un(".reponse-nette")).replace("\u00a0", " "))
    if nette:
        dessin = (f'<p class="reponse-nette sr">Notre réponse&nbsp;: {nette[1]}, à {nette[2]}&nbsp;%</p>'
                  + build_html.eventail({"mot": nette[1], "pct": int(nette[2])}).replace('role="img"', 'aria-hidden="true"'))
    else:
        dessin = eventail_trois(parts)
    credit = dedans(un(".footer-photo-credit") or un(".article-image-caption"))
    credit = re.sub(r"<svg.*?</svg>\s*", "", credit, flags=re.S).replace("Photo d'illustration. ", "Photo&nbsp;: ")

    # Les faits : le texte court à gauche, les encadrés, les chiffres et les mots difficiles se posent dans la marge de droite.
    enjeu, faits, intertitre = "", [], ""
    for el in un("#contexte").select(".enjeu-box, h2.dek-titre, p.dek, .comprendre-box"):
        if el.name == "h2":                      # l'intertitre reste collé au paragraphe qu'il annonce
            intertitre = f'<h2 class="dek-titre">{html.escape(typo(texte(el)), quote=False)}</h2>'
            continue
        if el.name == "p":
            faits.append(("texte", f'{intertitre}<p class="dek">{dedans(el)}</p>', len(texte(el))))
            intertitre = ""
            continue
        nom = "enjeu" if "enjeu-box" in el["class"] else "comprendre"
        lab = "" if nom == "enjeu" else f'<span class="comprendre-label">{dedans(el.select_one(".comprendre-label")) or "Comprendre"}</span>\n  '
        bloc = (f'<div class="{nom}-box">\n  {lab}<p class="{nom}-lead">{dedans(el.select_one(f".{nom}-lead"))}</p>\n'
                + "".join(f'  <p class="{nom}-text">{dedans(p)}</p>\n' for p in el.select(f".{nom}-text")) + "</div>")
        if nom == "enjeu":
            enjeu = (ouverture_de_contexte(bloc) if echeance else bloc).replace('  <p class="enjeu-', '  <p class="enjeu-label">Le contexte</p>\n  <p class="enjeu-', 1)
        else:
            faits.append(("note", bloc, len(texte(el))))
    chiffres = ""
    for ind in s.select(".indicator"):
        val = ind.select_one(".value")
        delta = val.select_one(".delta")
        note = re.sub(r"^(?:[▲▼▬►]|—)\s*(?=[A-Za-zÀ-ÿ])", "", dedans(delta.extract())) if delta else ""
        chiffres += (f'\n    <div class="indicator"><span class="value">{dedans(val)}</span> <span class="label">{dedans(ind.select_one(".label"))}</span>'
                     + (f' <span class="delta">{note}</span>' if note else "") + "</div>")
    if chiffres:
        chiffres = f'<div class="indicator-strip"><h2>Les chiffres</h2>{chiffres}\n  </div>'
    graphe, dessous = "", ""
    for boite in s.select(".dc-chart-box"):
        g = graphique(boite)
        if graphe or 'courbe"' in g:              # une courbe est trop large pour la marge
            dessous += g
        else:
            graphe = g
    dessous += "".join(rendez_vous(b) for b in s.select(".list-box"))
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
    retenir = f'<div class="retenir-box" id="retenir"><h2>À retenir</h2><p class="retenir-text">{retenir}</p></div>\n    ' if retenir else ""

    connexes = ""
    for a in s.select(".related-articles:not(.theme-more) a.related-articles-item"):
        img = a.select_one("img")
        if not img or not (ROOT / "archives" / img["src"]).exists():        # la photo de l'édition citée, si elle existe
            photo = f"../assets/social/topic-images/{Path(a['href']).stem}-wide.jpg"
            img = {"src": photo} if (ROOT / "archives" / photo).exists() else None
        connexes += (f'\n      <li><a href="{html.escape(a["href"])}" class="related-articles-item">'
                     + (f'<img class="related-articles-image" src="{html.escape(img["src"])}" alt="" width="1200" height="675" loading="lazy" decoding="async" onerror="this.remove()">' if img else "")
                     + f'<span class="related-articles-date">{dedans(a.select_one(".related-articles-date"))}</span> '
                     f'<span class="related-articles-title">{dedans(a.select_one(".related-articles-title"))}</span></a></li>')
    domaine = (un('meta[name="domain"]') or {}).get("content", "")
    slug = build_html.theme_slug_du_domaine((un('meta[property="article:section"]') or {}).get("content", "")) or build_html.theme_slug_du_domaine(domaine)
    matiere = (f'<a class="suite" href="../themes/{slug}.html">Tous les scénarios «&nbsp;{html.escape(build_html.THEME_SLUG_LABELS[slug])}&nbsp;»</a>' if slug else "")
    sources = "".join(f"\n      <li>{dedans(li)}</li>" for li in s.select(".sources-list li"))
    if connexes.count("<img") != connexes.count("<li>"):       # une photo sur trois serait bancale : aucune
        connexes = re.sub(r"<img[^>]*>", "", connexes)
    if connexes:
        connexes = f'\n    <h2 class="section-title">À lire aussi</h2>\n    <ul class="related-articles-list">{connexes}\n    </ul>'
    avis = "".join(f'\n    <p class="indicators-note">{dedans(p)}</p>' for p in s.select(".hero p.article-meta, .sources p")
                   if not p.select_one('a[href*="sources.html"]') and "section-label" not in p.get("class", []) and not p.find_parent("li"))
    evalue = "".join(f'\n    <p class="stakes-text">{dedans(p)}</p>' for p in s.select("p.stakes-text"))
    note = " ".join(dedans(p) for p in s.select("#scenarios > .wrap > .indicators-note")).replace(" →</a>", "</a>")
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
      {sous_titre}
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
  {dessous}
  </div>
</section>

<section class="scenarios" id="scenarios">
  <div class="wrap">
    <h2 class="section-title">{dedans(un("#scenarios .section-title"))}</h2>{evalue}
    <div class="cards">

{(chr(10) * 2).join(carte(c, brefs.get(c["data-kind"], "")) for c in cartes)}

    </div>
    <p class="indicators-note">{note}</p>
  </div>
</section>

<section class="ed-essentiel" id="essentiel">
  <div class="wrap ed-grille{'' if retenir else ' seul'}">
  <div class="essentiel-box"><h2>L'essentiel</h2>{ess}
  </div>
  <div class="ed-cote">
    {retenir}<div class="delta-france" data-kind="{delta.get("data-kind", "")}"><p class="essentiel-text delta-text"><strong>Pour la France&nbsp;: <span class="delta-word">{mot}</span>.</strong> {d_reste}</p></div>
  </div>
  </div>
</section>

<section class="related-articles">
  <div class="wrap">{connexes}
    {matiere}
  </div>
</section>

<section class="sources" id="sources">
  <div class="wrap">
    <h2 class="section-title">Sources</h2>
    <ul class="sources-list">{sources}
    </ul>{avis}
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
    # « F-35 », « G-7 » : jamais coupés en fin de ligne (dans le texte seulement, pas dans les adresses)
    corps = corps.replace("{{CONTENU}}", re.sub(r">[^<]+", lambda m: re.sub(r"\b([A-Z]{1,3})-(?=\d)", "\\1\u2011", m[0]), contenu(s, date)))
    corps = corps.replace("</body>", f'<script defer src="../assets/edition-audio.js"></script>\n{PARTAGE}\n</body>')
    return (f'<!DOCTYPE html>\n<html lang="fr" class="journal">\n<head>\n{tete(page)}\n{build_html.tete_journal("../")}\n</head>\n{corps}')


def apercu(fichier: Path = ROOT / "preview.html") -> int:
    """La page d'aperçu de demain, dans la même présentation que l'édition publiée (28 décembre 2026 : elle montrait encore l'ancienne)."""
    avant = fichier.read_text(encoding="utf-8")
    try:
        date = re.search(r"archives/(\d{4}-\d\d-\d\d)\.html", avant)[1]
        apres = re.sub(r'(\b(?:href|src|data-secours|serviceWorkerPath:)[= ]")\.\./', r"\1", convertir(avant, date))          # l'aperçu est à la racine du site
        photo = re.search(r"https://images\.pexels\.com/[^\"' )]+", avant)
        manuelle = f"assets/social/photos-manuelles/{date}-large.jpg"          # photo choisie à la main : déjà dans le dépôt
        if manuelle in avant and (ROOT / manuelle).exists():
            apres, photo = apres.replace(f'src="assets/social/topic-images/{date}-wide.jpg"', f'src="{manuelle}"'), None
        if photo and not (ROOT / f"assets/social/topic-images/{date}-wide.jpg").exists():       # la photo n'est enregistrée qu'à la parution
            large = html.escape(html.unescape(photo[0]).partition("?")[0] + "?auto=compress&cs=tinysrgb&fit=crop&w=1200&h=675")
            apres = re.sub(rf'src="assets/social/topic-images/{date}-wide\.jpg"([^>]*?) data-secours="[^"]*" onerror="[^"]*"', lambda m: f'src="{large}"{m[1]}', apres)
        perdus = manques(avant, apres) if '<main class="ed">' not in avant else []
    except Exception as err:  # noqa: BLE001 — l'aperçu d'origine reste en place
        apres, perdus = avant, [f"{type(err).__name__} : {err}"]
    if perdus:
        print("aperçu gardé tel quel :", " / ".join(perdus)[:400])
        return 1
    fichier.write_text(apres, encoding="utf-8")
    print("aperçu", date, "dans la présentation du site")
    return 0


def main(dates: list[str]) -> int:
    if dates == ["--apercu"]:
        return apercu()
    echecs = 0
    if dates == ["--derniere"]:
        dates = [max(f.stem for f in (ROOT / "archives").glob("20??-??-??.html"))]
    for date in dates:
        f = ROOT / "archives" / f"{date}.html"
        avant = f.read_text(encoding="utf-8")
        try:
            apres = convertir(avant, date)
            perdus = [] if apres.count('<main class="ed">') == avant.count('<main class="ed">') else manques(avant, apres)
        except Exception as err:  # noqa: BLE001 — la page d'origine reste en place
            apres, perdus = avant, [f"{type(err).__name__} : {err}"]
        if perdus:
            print(date, "gardée telle quelle :", " / ".join(perdus)[:400])
            echecs += 1
            continue
        if apres != avant:
            f.write_text(apres, encoding="utf-8")
        print(date, "convertie" if apres != avant else "déjà à jour")
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
