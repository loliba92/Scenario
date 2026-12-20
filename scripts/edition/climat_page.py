#!/usr/bin/env python3
"""Page « Climat des nouvelles » (climat.html) : le score du jour, sa courbe, ce qui pèse, et comment il est calculé.

Générée avec le passage de la page Actualité (même gabarit, mêmes styles). Le bloc lui-même vient de climat.bloc_html.
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

import actualite as a
import climat
import themes

ROOT = Path(__file__).resolve().parents[2]
SORTIE = ROOT / "climat.html"
URL = "https://lesscenarios.fr/climat.html"
TITRE = "Le climat des nouvelles : prudence ou appétit — Scénario"
DESCRIPTION = ("Un score de 0 à 100 tiré de toutes les actualités des trois derniers jours : "
               "les nouvelles poussent-elles à la prudence ou à l'appétit pour le risque ? Mis à jour chaque jour.")


def e(x) -> str:
    return html.escape(str(x), quote=True)


def methode() -> str:
    """Explication courte et lisible de la façon dont le score est calculé."""
    return (
        '<section class="actu-bloc" id="methode" aria-labelledby="t-me"><div class="wrap">'
        '<h2 class="actu-label" id="t-me">Comment le score est calculé</h2>'
        '<ol class="cl-etapes">'
        f'<li><strong>On lit toutes les actualités.</strong> Celles du jour et des {climat.FENETRE_JOURS - 1} jours précédents, '
        'soit un peu plus de cent sujets. Prendre plusieurs jours évite qu\'une seule journée agitée ne fasse tout basculer.</li>'
        '<li><strong>Un modèle de langage leur donne un sens.</strong> « Risk off » (valeur 0) si la nouvelle pousse à la prudence : '
        'guerre, attaque, crise, sanctions. « Risk on » (valeur 1) si elle détend le climat : accord, trêve, baisse des taux, reprise. '
        'Une actualité sans lien avec les marchés ni la géopolitique ne compte pas.</li>'
        f'<li><strong>Chaque actualité reçoit un poids de 0 à 100.</strong> Plus un sujet est repris par les médias, plus il pèse '
        f'(on s\'arrête à {climat.PLAFOND_MEDIAS} médias).</li>'
        '<li><strong>Le score est la moyenne pondérée.</strong> 100 × (somme des poids × sens) ÷ somme des poids. '
        f'En dessous de {climat.SEUIL_PRUDENCE}, c\'est la prudence ; au-dessus de {climat.SEUIL_APPETIT}, l\'appétit pour le risque ; entre les deux, un climat neutre.</li>'
        '</ol>'
        '<p class="cl-nb"><strong>Ce que ce n\'est pas.</strong> Un score de ce type ne lit pas les cours de bourse et ne prédit rien : '
        'il décrit le climat des nouvelles, qui peut influencer les décisions des investisseurs. '
        f'{e(climat.AVERTISSEMENT)}</p>'
        '<p class="cl-nb"><a href="actualite.html">Voir les actualités du jour →</a></p>'
        '</div></section>')


def actualites_lues(donnees: dict) -> str:
    """Les actualités prises en compte dans le score (celles du jour et des jours précédents de la fenêtre), avec leur sens et leur poids.
    C'est ici, et non sur les cartes de la page Actualité, que s'affichent les étiquettes « risk on » / « risk off »."""
    jours = sorted(donnees.get("jours") or {}, reverse=True)[:climat.FENETRE_JOURS]
    vus, lignes = set(), []
    for j in jours:
        for it in donnees["jours"][j]:
            c = it.get("climat") or {}
            if it["id"] in vus or c.get("sens") not in ("on", "off"):
                continue
            vus.add(it["id"])
            lignes.append((climat.importance(it), it))
    if not lignes:
        return ""
    lignes.sort(key=lambda x: -x[0])
    items = "".join(
        f'<li class="cl-lu">{a.etiquette_climat(it)}<span class="cl-lu-t">{e(it.get("titre_fr") or it["titre"])}</span>'
        f'<span class="cl-lu-p" title="Poids de 0 à 100 dans le score">poids {poids}</span></li>' for poids, it in lignes)
    return ('<section class="actu-bloc" id="lues" aria-labelledby="t-lu"><div class="wrap">'
            f'<h2 class="actu-label" id="t-lu">Les actualités lues<span class="actu-fen"> · {len(lignes)} sur {climat.FENETRE_JOURS} jours</span></h2>'
            '<p class="actu-regle">Chaque actualité qui compte dans le score, avec son sens (risk on ou risk off) et son poids, du plus lourd au plus léger.</p>'
            f'<ul class="cl-lues">{items}</ul></div></section>')


MIN_PAR_THEME = 5          # en dessous, le score d'un thème ne voudrait rien dire
MAX_THEMES = 10
MIN_TENDANCE = 4           # sujets au moins de chaque côté pour afficher une tendance
RECENT = 3                 # la tendance compare les RECENT derniers jours aux jours d'avant, dans la fenêtre de 7 jours


def _score(its: list[dict]) -> int | None:
    """Même formule que le score général (moyenne pondérée, « on » = 1, « off » = 0), sans minimum d'actualités."""
    p = [(climat.importance(it), it["climat"]["sens"]) for it in its if (it.get("climat") or {}).get("sens") in ("on", "off")]
    total = sum(x for x, _ in p)
    return round(100 * sum(x for x, s in p if s == "on") / total) if total else None


def scores_par_theme(donnees: dict) -> list[dict]:
    """Le climat de chaque thème sur les 7 derniers jours (même calcul que le score général, sur les seules actualités du thème),
    et sa tendance : les RECENT derniers jours comparés aux précédents. Les thèmes surtout culturels ou sportifs sont laissés de côté.
    Du plus tendu (score le plus bas) au plus détendu."""
    fin = a.date_iso(donnees["genere_le"])
    groupes: dict[str, list[dict]] = {}
    for it in a.la_semaine(donnees):
        if it.get("theme"):
            groupes.setdefault(it["theme"], []).append(it)
    out = []
    for th, its in groupes.items():
        if sum(1 for it in its if it.get("domaine") in a.RUBRIQUES_LEGERES) * 2 > len(its):
            continue
        r = climat.calculer(its)
        if not r or r["nb"] < MIN_PAR_THEME:
            continue
        recents = [it for it in its if (fin - a.date_iso(a.date_de(it, donnees["genere_le"]))).days < RECENT]
        avant = [it for it in its if it not in recents]
        assez = min(len(recents), len(avant)) >= MIN_TENDANCE           # trop peu de sujets d'un côté : pas de tendance (elle serait du bruit)
        s1, s0 = (_score(recents), _score(avant)) if assez else (None, None)
        out.append({"theme": th, "score": r["score"], "nb": r["nb"], "tendance": None if s1 is None or s0 is None else s1 - s0})
    out.sort(key=lambda x: (-x["nb"], x["theme"]))
    out = out[:MAX_THEMES]
    out.sort(key=lambda x: (x["score"], x["theme"]))
    return out


def _barre(score: int) -> str:
    """Barre divergente : part du centre (50, neutre) vers la gauche (risk off) ou la droite (risk on)."""
    ecart = score - 50
    cote = "cl-d-off" if ecart < 0 else "cl-d-on"
    gauche = 50 + min(ecart, 0)
    return (f'<span class="cl-d" aria-hidden="true"><span class="cl-d-m"></span>'
            f'<span class="cl-d-b {cote}" style="left:{gauche}%;width:{abs(ecart)}%"></span></span>')


def _tendance(t: int | None) -> str:
    if t is None:
        return '<span class="cl-t cl-t-0" title="Trop peu de sujets pour une tendance">–</span>'
    if abs(t) < 3:
        return '<span class="cl-t cl-t-0">=</span>'
    return f'<span class="cl-t {"cl-t-on" if t > 0 else "cl-t-off"}">{"▲" if t > 0 else "▼"} {abs(t)}</span>'


def par_theme(donnees: dict) -> str:
    lignes = scores_par_theme(donnees)
    if not lignes:
        return ""
    corps = "".join(
        f'<tr><th scope="row"><a href="dossiers/{e(themes.slug(l["theme"]))}.html">{e(l["theme"])}</a></th>'
        f'<td class="cl-c-b">{_barre(l["score"])}</td><td class="cl-c-n">{l["score"]}</td>'
        f'<td class="cl-c-t">{_tendance(l["tendance"])}</td><td class="cl-c-s">{l["nb"]}</td></tr>' for l in lignes)
    return ('<section class="actu-bloc" id="themes" aria-labelledby="t-th"><div class="wrap">'
            '<h2 class="actu-label" id="t-th">Par thème<span class="actu-fen"> · 7 jours</span></h2>'
            f'<p class="actu-regle">Classement du plus tendu au plus détendu. Tendance sur {RECENT} jours.</p>'
            '<table class="cl-tab"><thead><tr><th scope="col">Thème</th>'
            '<th scope="col" class="cl-c-b"><span class="cl-ax"><span>◀ Off</span><span>On ▶</span></span></th>'
            '<th scope="col" class="cl-c-n">Score</th><th scope="col" class="cl-c-t">Tend.</th><th scope="col" class="cl-c-s">Sujets</th></tr></thead>'
            f'<tbody>{corps}</tbody></table></div></section>')


def contenu(donnees: dict, histo: dict | None = None) -> str:
    d = a.date_iso(donnees["genere_le"])
    bloc = climat.bloc_html(histo, prefixe="actualite.html")
    if not bloc:
        bloc = ('<section class="actu-bloc" id="climat"><div class="wrap"><p class="actu-regle">'
                'Pas assez d\'actualités concernées aujourd\'hui pour calculer un score fiable : il revient dès demain.</p></div></section>')
    return ("\n".join([
        '<main id="contenu">',
        '<section class="hero actu-hero"><div class="wrap">',
        '<p class="actu-label">Indicateur</p>',
        "<h1>Le climat des nouvelles</h1>",
        '<p class="actu-sous">Un score de 0 à 100 pour dire si les nouvelles du moment poussent à la prudence ou à l\'appétit pour le risque.</p>',
        f'<p class="actu-maj"><time datetime="{e(donnees["genere_le"])}">{e(a.jour_complet(d))}</time></p>',
        '<nav class="actu-som" aria-label="Sur cette page"><a href="#climat">Le score ↓</a><a href="#themes">Par thème ↓</a><a href="#lues">Les actualités lues ↓</a><a href="#methode">Comment il est calculé ↓</a></nav>',
        "</div></section>",
        bloc,
        par_theme(donnees),
        actualites_lues(donnees),
        methode(),
        "</main>"]))


def json_ld(donnees: dict) -> str:
    data = {"@context": "https://schema.org", "@type": "WebPage", "name": "Le climat des nouvelles", "url": URL, "inLanguage": "fr",
            "description": DESCRIPTION, "dateModified": donnees["genere_le"],
            "isPartOf": {"@type": "WebSite", "name": "Scénario", "url": "https://lesscenarios.fr/"}}
    return '<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False) + "</script>"


CSS = """
  .cl-etapes{ margin:6px 0 14px; padding-left:1.2rem; max-width:70ch; }
  .cl-etapes li{ margin:0 0 .7rem; color:var(--paper); line-height:1.55; }
  .cl-nb{ max-width:70ch; color:var(--paper-dim); line-height:1.55; margin:0 0 .8rem; }
  .cl-nb a{ color:var(--gold); }
  .actu-som{ flex-wrap:wrap; overflow:visible; }
  .cl-lues{ list-style:none; margin:0; padding:0; }
  .cl-lu{ display:grid; grid-template-columns:auto minmax(0,1fr) auto; align-items:baseline; gap:4px 12px; padding:8px 0; border-top:1px dotted var(--hairline,rgba(255,255,255,.12)); }
  .cl-lu-t{ color:var(--paper); line-height:1.35; }
  .cl-lu-p{ font-family:"JetBrains Mono",monospace; font-size:.68rem; color:var(--paper-dim); white-space:nowrap; }
  .cl-tab{ width:100%; max-width:760px; border-collapse:collapse; font-variant-numeric:tabular-nums; }
  .cl-tab th, .cl-tab td{ padding:9px 0; border-top:1px solid var(--hairline,rgba(255,255,255,.08)); text-align:left; vertical-align:middle; }
  .cl-tab thead th{ border-top:0; padding:0 0 6px; font-family:"JetBrains Mono",monospace; font-size:.6rem; letter-spacing:.08em; text-transform:uppercase; color:var(--paper-dim); font-weight:500; }
  .cl-tab tbody th{ font-weight:600; width:34%; padding-right:12px; }
  .cl-tab tbody th a{ color:var(--paper); text-decoration:none; } .cl-tab tbody th a:hover{ color:var(--gold); }
  .cl-c-b{ width:38%; } .cl-c-n, .cl-c-t, .cl-c-s{ text-align:right !important; white-space:nowrap; }
  .cl-c-n{ width:9%; padding-left:14px !important; font-family:"Fraunces",Georgia,serif; font-weight:600; color:var(--paper); }
  .cl-c-t{ width:10%; padding-left:12px !important; font-family:"JetBrains Mono",monospace; font-size:.72rem; } .cl-c-s{ width:9%; font-family:"JetBrains Mono",monospace; font-size:.72rem; color:var(--paper-dim); }
  .cl-ax{ display:flex; justify-content:space-between; }
  .cl-d{ position:relative; display:block; height:8px; background:color-mix(in srgb,var(--paper-dim) 12%,transparent); border-radius:2px; }
  .cl-d-m{ position:absolute; left:50%; top:-3px; bottom:-3px; width:1px; background:var(--paper-dim); opacity:.6; }
  .cl-d-b{ position:absolute; top:0; bottom:0; border-radius:2px; }
  .cl-d-off{ background:#5b8fc9; } .cl-d-on{ background:var(--gold); }
  .cl-t-off{ color:#7fa9dc; } .cl-t-on{ color:var(--gold); } .cl-t-0{ color:var(--paper-dim); }
  @media (max-width:640px){ .cl-tab tbody th{ width:auto; font-size:.86rem; padding-right:8px; } .cl-c-b{ width:24%; } .cl-c-n{ padding-left:8px !important; } .cl-c-t{ padding-left:6px !important; } .cl-c-s{ display:none; } }
  @media (max-width:520px){ .cl-lu{ grid-template-columns:auto minmax(0,1fr); } .cl-lu-p{ grid-column:2; } }
"""


def rendre_page(donnees: dict, histo: dict | None = None) -> str:
    page = a.GABARIT.read_text(encoding="utf-8")
    for cle, val in (("{{TITRE}}", TITRE), ("{{DESCRIPTION}}", DESCRIPTION), ("{{URL}}", URL)):
        page = page.replace(cle, e(val))
    page = page.replace("{{CSS_PAGE}}", a.CSS_PAGE + climat.CSS + CSS).replace("{{JSONLD}}", json_ld(donnees))
    return page.replace("{{CONTENU}}", contenu(donnees, histo))


def maj_sitemap(texte: str, jour: str) -> str:
    """Ajoute climat.html au plan du site ou met sa date à jour."""
    if f"<loc>{URL}</loc>" in texte:
        return re.sub(r"(<loc>" + re.escape(URL) + r"</loc>\s*<lastmod>)[^<]*(</lastmod>)",
                      lambda m: m.group(1) + jour + m.group(2), texte, count=1)
    entree = (f"  <url>\n    <loc>{URL}</loc>\n    <lastmod>{jour}</lastmod>\n    <changefreq>daily</changefreq>\n    <priority>0.5</priority>\n  </url>\n")
    return texte.replace("</urlset>", entree + "</urlset>", 1)


def ecrire(donnees: dict) -> None:
    SORTIE.write_text(rendre_page(donnees), encoding="utf-8")
    if a.SITEMAP.exists():
        a.SITEMAP.write_text(maj_sitemap(a.SITEMAP.read_text(encoding="utf-8"), donnees["genere_le"]), encoding="utf-8")
