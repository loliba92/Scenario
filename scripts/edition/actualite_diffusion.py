#!/usr/bin/env python3
"""Diffusion de la page « L'actualité » : encadré de l'accueil et flux RSS (une actualité par jour).

- Encadré « L'actualité » de l'accueil : les 3 actualités les plus importantes du jour, avec leur résumé, placé juste
  après « À venir ». Il n'affiche jamais « pas de scénario » : seulement ce qui est publié ou prévu. Il est écrit entre
  <!-- actualite:start --> et <!-- actualite:end --> ; il ne lève jamais d'exception (l'accueil n'en dépend pas).
- Flux feed-actualite.xml : une entrée par jour (la plus importante, résumé confirmé de préférence), lien vers la fiche
  de la page « L'actualité ». Flux séparé de feed.xml (éditions) et de podcast.xml : rien d'existant n'est touché.

Appelé par scripts/edition/actualite.py (passage quotidien) et par scripts/edition/build_html.py (assemblage de l'accueil).
Usage : python3 scripts/edition/actualite_diffusion.py [--check]
"""
from __future__ import annotations

import datetime as dt
import email.utils
import json
import re
import sys
from pathlib import Path
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parent))
import actualite as a  # noqa: E402

ROOT = a.ROOT
INDEX = ROOT / "index.html"
FLUX = ROOT / "feed-actualite.xml"
FLUX_URL = "https://lesscenarios.fr/feed-actualite.xml"
SITE = "https://lesscenarios.fr/"
START, END = "<!-- actualite:start -->", "<!-- actualite:end -->"
CSS_START, CSS_END = "/* actualite-accueil:start */", "/* actualite-accueil:end */"
NB_ACCUEIL = 3
NB_JOURS_FLUX = 7

CSS_ACCUEIL = """  section.ac-home{ padding:22px 0 26px; border-top:1px dashed var(--hairline); }
  .ac-home .section-label{ color:var(--gold); margin:0; }
  .ac-home .ach-entete{ display:flex; align-items:baseline; justify-content:space-between; gap:12px; margin-bottom:14px; }
  .ac-home .ach-tout{ font-family:"JetBrains Mono",monospace; font-size:.72rem; letter-spacing:.06em; text-transform:uppercase; color:var(--paper-dim);
    text-decoration:none; border-bottom:1px solid transparent; padding:10px 0; }
  .ac-home .ach-tout:hover{ color:var(--gold); border-bottom-color:var(--gold); }
  .ac-home .ach-liste{ list-style:none; margin:0; padding:0; display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:14px; }
  .ac-home .ach-liste a{ display:flex; flex-direction:column; gap:6px; height:100%; padding:14px 16px; text-decoration:none; color:inherit;
    background:var(--surface); border:1px solid var(--hairline); border-radius:12px; transition:border-color .2s; }
  .ac-home .ach-liste a:hover{ border-color:var(--gold); }
  .ac-home .ach-tag{ font-family:"JetBrains Mono",monospace; font-size:.64rem; font-weight:700; letter-spacing:.06em; text-transform:uppercase; color:var(--gold); }
  .ac-home .ach-titre{ font-family:"Fraunces",serif; font-weight:600; font-size:1.02rem; line-height:1.3; text-wrap:pretty; }
  .ac-home .ach-resume{ font-size:.86rem; line-height:1.45; color:var(--paper-dim); display:-webkit-box; -webkit-line-clamp:3; -webkit-box-orient:vertical; overflow:hidden; }
  .ac-home .ach-sc{ margin-top:auto; padding-top:4px; display:flex; align-items:center; gap:7px; font-family:"JetBrains Mono",monospace; font-size:.64rem;
    font-weight:600; letter-spacing:.06em; text-transform:uppercase; color:var(--gold); }
  .ac-home .ach-sc::before{ content:""; flex:none; width:6px; height:6px; border-radius:50%; background:currentColor; }
  @media (max-width:760px){
    .ac-home .ach-liste{ grid-template-columns:1fr; gap:10px; }
  }
"""


# ---------------------------------------------------------------- choix des actualités

def _ordre(x: dict) -> tuple:
    """La Une d'abord (même sujet en avant que sur la page), puis note d'importance (5 à 1), puis résumé confirmé par le second modèle, puis note de la veille, puis le plus récent."""
    return (0 if x.get("une") else 1, -(x.get("note") or 0), 1 if x.get("resume_source") else 0, -(x.get("score") or 0), tuple(-ord(ch) for ch in (x.get("recent") or "")))


def choix_du_jour(donnees: dict, nb: int, aujourdhui: dt.date | None = None) -> list[dict]:
    """Jusqu'à nb actualités du jour le plus récent qui ont un résumé : les plus importantes d'abord, rubriques variées."""
    jours = sorted(donnees.get("jours") or {}, reverse=True)
    if not jours:
        return []
    pool = [it for it in donnees["jours"][jours[0]] if it.get("en_clair") and (it.get("titre_fr") or it.get("titre"))]
    pool.sort(key=_ordre)
    choisis, rubriques = [], set()
    for it in pool:                      # première passe : une rubrique différente par carte
        if len(choisis) < nb and it["domaine"] not in rubriques:
            choisis.append(it)
            rubriques.add(it["domaine"])
    for it in pool:
        if len(choisis) < nb and it not in choisis:
            choisis.append(it)
    return choisis


def _marque_scenario(it: dict, aujourdhui: dt.date) -> str:
    c = a.verdict(it, aujourdhui)
    if c["etat"] in ("traite", "deja"):
        return "Scénario publié"
    if c["etat"] == "prevu" and c.get("date"):
        return f"Scénario prévu le {a.date_iso(c['date']).day} {a.MOIS[a.date_iso(c['date']).month - 1]}"
    if c["etat"] == "file":
        return "Scénario à venir"
    return ""


# ---------------------------------------------------------------- encadré de l'accueil

def bloc_accueil(donnees: dict) -> str:
    """Bloc HTML de l'accueil, ou "" s'il n'y a rien de sûr à montrer."""
    try:
        aujourdhui = a.date_iso(donnees["genere_le"])
        items = choix_du_jour(donnees, NB_ACCUEIL)
        if len(items) < NB_ACCUEIL:       # pas assez de matière : mieux vaut ne rien montrer qu'un bloc maigre
            return ""
        lis = []
        for it in items:
            marque = _marque_scenario(it, aujourdhui)
            lis.append(
                f'<li><a href="actualite.html#n-{a.e(it["id"])}">'
                f'<span class="ach-tag">{a.e(a.DOMAINES[it["domaine"]])}</span>'
                f'<span class="ach-titre">{a.typo(it.get("titre_fr") or it["titre"])}</span>'
                f'<span class="ach-resume">{a.typo(it["en_clair"])}</span>'
                + (f'<span class="ach-sc">{a.e(marque)}</span>' if marque else "") + "</a></li>")
        return (f'{START}\n<section class="ac-home" id="actualite-accueil"><div class="wrap">\n'
                '<div class="ach-entete"><p class="section-label">L\'actualité</p>'
                '<a class="ach-tout" href="actualite.html">Toute l\'actualité →</a></div>\n'
                f'<ul class="ach-liste">{"".join(lis)}</ul>\n</div></section>\n{END}')
    except Exception as err:  # noqa: BLE001 — l'accueil ne doit jamais dépendre de ce bloc
        print(f"[actualite] encadré d'accueil ignoré : {err}", file=sys.stderr)
        return ""


def bloc_depuis_fichier() -> str:
    """Pour build_html.py : lit data/actualite.json (jamais d'exception)."""
    try:
        return bloc_accueil(json.loads(a.HISTORIQUE.read_text(encoding="utf-8")))
    except Exception as err:  # noqa: BLE001
        print(f"[actualite] encadré d'accueil ignoré : {err}", file=sys.stderr)
        return ""


def injecter(index_html: str, bloc_html: str) -> str:
    """Remplace l'encadré, ou l'insère après « À venir » (à défaut, après « La dernière édition »)."""
    sans = re.sub(r"\n*[ \t]*" + re.escape(START) + r".*?" + re.escape(END) + r"\n*", "\n\n", index_html, flags=re.S)
    if not bloc_html:
        return sans
    i = sans.find("<!-- a-venir:end -->")
    if i >= 0:
        fin = i + len("<!-- a-venir:end -->")
        return sans[:fin] + "\n\n" + bloc_html + "\n\n" + sans[fin:].lstrip("\n")
    m = re.search(r'<section class="featured-article">.*?</section>', sans, re.S)
    if not m:
        return sans
    return sans[:m.end()] + "\n\n" + bloc_html + "\n\n" + sans[m.end():].lstrip("\n")


def injecter_css(index_html: str) -> str:
    nouveau = f"  {CSS_START}\n{CSS_ACCUEIL.rstrip()}\n  {CSS_END}\n"
    motif = re.compile(r"[ \t]*" + re.escape(CSS_START) + r".*?" + re.escape(CSS_END) + r"\n", re.S)
    if motif.search(index_html):
        return motif.sub(lambda _: nouveau, index_html, count=1)
    i = index_html.index("</style>")
    return index_html[:i] + nouveau + index_html[i:]


def mettre_a_jour_accueil(donnees: dict, chemin: Path = INDEX) -> bool:
    """Réécrit l'encadré dans index.html. Renvoie True si le fichier a changé."""
    ancien = chemin.read_text(encoding="utf-8")
    nouveau = injecter(injecter_css(ancien), bloc_accueil(donnees))
    if nouveau == ancien:
        return False
    chemin.write_text(nouveau, encoding="utf-8")
    return True


# ---------------------------------------------------------------- flux RSS

def date_rfc822(jour: str) -> str:
    d = dt.datetime.combine(a.date_iso(jour), dt.time(7, 0), tzinfo=dt.timezone(dt.timedelta(hours=1)))
    return email.utils.format_datetime(d)


def entree_du_jour(donnees: dict, jour: str) -> dict | None:
    """L'actualité la plus importante du jour qui a un résumé (confirmé de préférence)."""
    pool = [it for it in donnees["jours"].get(jour, []) if it.get("en_clair") and (it.get("titre_fr") or it.get("titre"))]
    if not pool:
        return None
    pool.sort(key=_ordre)
    return pool[0]


def rendre_flux(donnees: dict) -> str:
    aujourdhui = a.date_iso(donnees["genere_le"])
    entrees = []
    for jour in sorted(donnees["jours"], reverse=True)[:NB_JOURS_FLUX]:
        it = entree_du_jour(donnees, jour)
        if not it:
            continue
        titre = it.get("titre_fr") or it["titre"]
        lien = f"{a.URL}#n-{it['id']}"
        c = a.verdict(it, aujourdhui)
        texte = it["en_clair"]
        if c["etat"] == "traite" and c.get("date"):
            texte += f" Scénario publié : {SITE}archives/{c['date']}.html"
        entrees.append(
            "    <item>\n"
            f"      <title>{escape(titre)}</title>\n"
            f"      <link>{escape(lien)}</link>\n"
            f'      <guid isPermaLink="false">actualite-{escape(it["id"])}</guid>\n'
            f"      <pubDate>{date_rfc822(jour)}</pubDate>\n"
            f"      <category>{escape(a.DOMAINES[it['domaine']])}</category>\n"
            f"      <description>{escape(texte)}</description>\n"
            "    </item>")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">\n  <channel>\n'
            "    <title>Scénario — L'actualité du jour</title>\n"
            f"    <link>{a.URL}</link>\n"
            f'    <atom:link href="{FLUX_URL}" rel="self" type="application/rss+xml"/>\n'
            "    <description>Chaque jour, l'actualité la plus importante de la veille de Scénario, expliquée en deux phrases.</description>\n"
            "    <language>fr</language>\n"
            + "\n".join(entrees) + "\n  </channel>\n</rss>\n")


def ecrire_flux(donnees: dict, chemin: Path = FLUX) -> None:
    chemin.write_text(rendre_flux(donnees), encoding="utf-8")


def main(argv=None) -> int:
    donnees = json.loads(a.HISTORIQUE.read_text(encoding="utf-8"))
    if "--check" in (argv or sys.argv[1:]):
        ok = (FLUX.exists() and FLUX.read_text(encoding="utf-8") == rendre_flux(donnees))
        print("feed-actualite.xml à jour" if ok else "feed-actualite.xml à mettre à jour")
        return 0 if ok else 1
    ecrire_flux(donnees)
    print("accueil : encadré « L'actualité » " + ("mis à jour" if mettre_a_jour_accueil(donnees) else "déjà à jour"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
