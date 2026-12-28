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
import decryptage_publication  # noqa: E402
from build_html import mots_entiers  # noqa: E402

ROOT = a.ROOT
INDEX = ROOT / "index.html"
FLUX = ROOT / "feed-actualite.xml"
FLUX_URL = "https://lesscenarios.fr/feed-actualite.xml"
SITE = "https://lesscenarios.fr/"
START, END = "<!-- actualite:start -->", "<!-- actualite:end -->"
CSS_START, CSS_END = "/* actualite-accueil:start */", "/* actualite-accueil:end */"
NB_ACCUEIL = 5
MIN_ACCUEIL = 3
NB_JOURS_FLUX = 7

CSS_ACCUEIL = """  /* ---- Accueil : « L'actualité », les 5 plus importantes en liste numérotée (proposition A, 7 décembre 2026) ---- */
  section.ac-home{ padding:0; }
  .ac-home .wrap{ padding:0; max-width:none; }
  .ac-home .ach-entete{ display:flex; align-items:baseline; justify-content:space-between; gap:12px; margin:0 0 6px; }
  .ac-home .section-label{ color:var(--gold); margin:0; font-size:.72rem; }
  .ac-home .ach-tout{ white-space:nowrap; font-family:"JetBrains Mono",monospace; font-size:.68rem; letter-spacing:.06em; text-transform:uppercase;
    color:var(--paper-dim); text-decoration:none; }
  .ac-home .ach-tout:hover{ color:var(--gold); }
  @media (max-width:760px){ .ac-home .ach-sous{ display:none; } }
  .ac-home .ach-climat-l{ margin:0 0 10px; font-size:.82rem; }
  .ac-home .ach-climat{ color:var(--paper-dim); text-decoration:none; }
  .ac-home .ach-climat strong{ color:var(--paper); font-weight:600; }
  .ac-home .ach-climat .ach-cl-l{ font-family:"JetBrains Mono",monospace; font-size:.64rem; letter-spacing:.08em; text-transform:uppercase; color:var(--gold); margin-right:6px; }
  .ac-home .ach-climat:hover strong{ color:var(--gold); }
  .ac-home .ach-liste{ list-style:none; margin:0; padding:0; counter-reset:rang; display:grid; gap:10px; }
  .ac-home .ach-liste li{ counter-increment:rang; }
  /* Chaque sujet est une carte ; la photo occupe sa droite (nette, fondue seulement sur son bord gauche), ou le haut sur téléphone */
  .ac-home .ach-liste a{ position:relative; isolation:isolate; overflow:hidden; display:grid; grid-template-columns:28px minmax(0,1fr); column-gap:10px; row-gap:3px;
    padding:14px 16px; background:var(--surface); border:1px solid var(--hairline); border-radius:12px; text-decoration:none; color:inherit; transition:border-color .15s; }
  .ac-home .ach-liste a:hover{ border-color:var(--gold); }
  .ac-home .ach-liste a:focus-visible{ outline:2px solid var(--gold); outline-offset:2px; }
  .ac-home .ach-liste a::before{ content:counter(rang); grid-row:1 / span 4; font-family:"Fraunces",serif; font-size:1.6rem; font-weight:600; color:var(--gold); line-height:1; }
  .ac-home .ach-liste a > :not(.nw-fig), .ac-home .ach-liste a::before{ position:relative; z-index:1; }
  .ac-home .ach-tag, .ac-home .ach-titre, .ac-home .ach-resume, .ac-home .ach-sc{ grid-column:2; }
  .ac-home .ach-tag{ font-family:"JetBrains Mono",monospace; font-size:.62rem; font-weight:700; letter-spacing:.06em; text-transform:uppercase; color:var(--paper-dim); }
  .ac-home .dm-ic{ width:1.3em; height:1.3em; vertical-align:-.3em; margin-right:.45em; }
  .ac-home .ach-liste a:has(> .nw-fig){ padding-right:calc(38% + 14px); min-height:156px; align-content:center; }
  .ac-home .nw-fig{ position:absolute; z-index:0; inset:0 0 0 auto; width:38%; margin:0; --cx:72%; --cy:36%; }   /* sujet dans la moitié nette (le fondu couvre la moitié gauche) */
  .ac-home .nw-fig .nw-repli{ position:absolute; inset:0; z-index:-1; display:flex; align-items:center; justify-content:center; color:var(--gold); }   /* repli (icône de la matière) : derrière la photo, jamais dans le flux */
  .ac-home .nw-fig .nw-repli .dm-ic{ width:34px; height:34px; margin:0; opacity:.55; }
  .ac-home .nw-fig img{ display:block; width:100%; height:100%; object-fit:cover; object-position:16% 20%; }   /* visages : plutôt en haut et à gauche */
  .ac-home .nw-fig::after{ content:""; position:absolute; inset:0; background:linear-gradient(90deg, rgba(26,33,43,1.000) 0%, rgba(26,33,43,0.976) 5%, rgba(26,33,43,0.905) 10%, rgba(26,33,43,0.794) 15%, rgba(26,33,43,0.655) 20%, rgba(26,33,43,0.500) 25%, rgba(26,33,43,0.345) 30%, rgba(26,33,43,0.206) 35%, rgba(26,33,43,0.095) 40%, rgba(26,33,43,0.024) 45%, rgba(26,33,43,0.000) 50%, rgba(26,33,43,0) 100%); }
  .ac-home .nw-fig figcaption{ position:absolute; z-index:1; right:8px; bottom:8px; max-width:calc(100% - 16px); overflow:hidden; text-overflow:ellipsis; white-space:nowrap;
    font-family:"JetBrains Mono",monospace; font-size:.54rem; letter-spacing:.04em; color:#fff; background:rgba(0,0,0,.55); padding:2px 6px; border-radius:4px; }
  @media (max-width:760px){
    .ac-home .ach-liste a{ padding:14px; }
    .ac-home .ach-liste a, .ac-home .ach-liste a:has(> .nw-fig){ grid-template-columns:22px minmax(0,1fr); padding:12px 116px 12px 12px; min-height:104px; align-content:center; }
    .ac-home .ach-liste a:not(:has(> .nw-fig)){ padding-right:12px; }
    .ac-home .nw-fig{ inset:0 0 0 auto; width:104px; --cx:50%; --cy:34%; }
    .ac-home .nw-fig img{ object-position:50% 20%; }
    .ac-home .nw-fig::after{ display:none; } .ac-home .nw-fig figcaption{ right:0; left:0; bottom:0; max-width:none; border-radius:0; font-size:.46rem; text-align:center; }
  }
  .ac-home .ach-titre{ font-family:"Fraunces",serif; font-weight:600; font-size:1.02rem; line-height:1.3; text-wrap:pretty; transition:color .15s; }
  .ac-home .ach-liste a:hover .ach-titre{ color:var(--gold); }
  .ac-home .ach-resume{ display:none; }      /* compact : titre et photo ; le résumé reste dans le code (moteurs de recherche, lecteurs) */
  .ac-home .ach-sc{ display:flex; align-items:center; gap:7px; margin-top:2px; font-family:"JetBrains Mono",monospace; font-size:.62rem;
    font-weight:600; letter-spacing:.06em; text-transform:uppercase; color:var(--paper-dim); }
  .ac-home .ach-sc.ach-dec{ justify-self:start; padding:5px 10px; border-radius:99px; color:var(--gold); background:color-mix(in srgb,var(--gold) 18%,var(--surface)); }
  .ac-home .ach-sc.ach-dec::before{ display:none; }
  .ac-home .ach-sc::before{ content:""; flex:none; width:6px; height:6px; border-radius:50%; background:currentColor; }
  .ac-home .ach-sc[class*="sc-"]{ align-self:start; justify-self:start; padding:3px 9px; border-radius:99px; background:color-mix(in srgb,var(--sc) 20%,var(--surface)); color:var(--sc); }
  /* « Lire notre décryptage » : un lien à part, sous le titre de la carte */
  .ac-home .ach-liste li:has(.ach-dl){ position:relative; }
  .home-duo .ac-home .ach-liste li:has(.ach-dl) > a:first-child{ padding-bottom:54px !important; }
  .ac-home .ach-liste a.ach-dl{ position:absolute; left:44px; bottom:4px; z-index:3; display:flex; align-items:center; min-height:44px; padding:0; border:0;
    background:none; overflow:visible; font:600 .86rem/1.2 Inter,system-ui,sans-serif; color:var(--gold); text-decoration:underline; text-underline-offset:3px; }
  .ac-home .ach-liste a.ach-dl::before{ content:none; }
  @media (min-width:761px){ .ac-home .ach-liste a.ach-dl{ left:54px; } }
  .ac-home .sc-favorable{ --sc:var(--favorable); } .ac-home .sc-stable{ --sc:var(--stable); } .ac-home .sc-degrade{ --sc:var(--degrade); }
"""


# ---------------------------------------------------------------- choix des actualités

def _ordre(x: dict) -> tuple:
    """La Une d'abord (même sujet en avant que sur la page), puis note d'importance (5 à 1), puis résumé confirmé par le second modèle, puis note de la veille, puis le plus récent."""
    return (0 if x.get("une") else 1, -(x.get("note") or 0), 1 if x.get("resume_source") else 0, -(x.get("score") or 0), tuple(-ord(ch) for ch in (x.get("recent") or "")))


def choix_du_jour(donnees: dict, nb: int, aujourdhui: dt.date | None = None) -> list[dict]:
    """Les `nb` premières actualités du jour : la même tête sur tous les écrans (voir actualite.tete_du_jour)."""
    return a.tete_du_jour(donnees, nb)


def _marque_scenario(it: dict, aujourdhui: dt.date) -> str:
    c = a.verdict(it, aujourdhui)
    if c["etat"] in ("traite", "deja"):
        return "Scénario publié"
    return ""


# ---------------------------------------------------------------- encadré de l'accueil

def _carte_article(d: dict) -> str:
    slug = next((s for s, nom in a.DOMAINES.items() if nom == d.get("domaine") or s == d.get("domaine")), "international")
    return (f'<li><a href="{a.e(d["chemin"])}"><figure class="nw-fig"><img src="{a.e(d["image"])}" alt="" loading="lazy" decoding="async">'
            f'<figcaption>Photo : {a.e(d["credit"])} / Pexels</figcaption></figure>'
            f'<span class="ach-tag">{a.e(a.DOMAINES[slug])}</span><span class="ach-titre">{mots_entiers(a.typo(d["titre"]))}</span>'
            f'<span class="ach-resume">{a.typo(d["chapeau"])}</span><span class="ach-dec"><span class="suite">Lire notre décryptage</span></span></a></li>')


def _photo(it: dict, c: dict, grande: bool) -> str:
    """La photo de la nouvelle ; `grande` : la version large, quand le média la propose. Sans photo : rien, le titre reste seul."""
    if grande:
        from reseaux import photo_grande
        it = dict(it, image=photo_grande(it.get("image") or ""))
    fig = a.photo(it, c)
    if "<img" not in fig:
        return ""
    fig = re.sub(r'<span class="nw-repli".*?</span>', "", fig, flags=re.S)
    return re.sub(r'onerror="[^"]*"', 'onerror="this.parentNode.remove()"', fig)


# Une photo trop petite pour la largeur d'affichage serait floue : elle passe alors en vignette.
JS_PHOTOS = """<script>
(function(){ var f=document.querySelector('.ach-liste li:first-child .nw-fig'), i=f&&f.querySelector('img'); if(!i) return; i.loading='eager';
  function voir(){ if(i.naturalWidth && i.naturalWidth<i.clientWidth*.9) f.classList.add('petite'); }
  if(i.complete) voir(); else i.addEventListener('load', voir); })();
</script>"""


def bloc_accueil(donnees: dict) -> str:
    """Bloc HTML de l'accueil, ou "" s'il n'y a rien de sûr à montrer."""
    try:
        aujourdhui = a.date_iso(donnees["genere_le"])
        items = choix_du_jour(donnees, NB_ACCUEIL)
        if len(items) < MIN_ACCUEIL:      # pas assez de matière : mieux vaut ne rien montrer qu'un bloc maigre
            return ""
        lis = []
        articles, montres = decryptage_publication.index(), set()
        for it in items:
            marque = _marque_scenario(it, aujourdhui)
            c = a.verdict(it, aujourdhui)
            sp = a.scenario_probable(c["date"]) if c["etat"] == "traite" and c.get("date") else None
            if sp:
                marque = f"{marque} · {sp[1]} {sp[2]}\u00a0%"
            fig = _photo(it, c, grande=not lis)
            notre = decryptage_publication.article_du_sujet(dict(it, date=a.date_de(it) or donnees["genere_le"]), articles)
            if notre:
                marque = ""
                montres.add(notre["nom"])
            lis.append(
                f'<li><a href="actualite.html#n-{a.e(it["id"])}">{fig}'
                f'<span class="ach-tag">{a.e(a.nom_domaine(it))}</span>'
                f'<span class="ach-titre">{mots_entiers(a.typo(it.get("titre_fr") or it["titre"]))}</span>'
                f'<span class="ach-resume">{a.typo(it["en_clair"])}</span>'
                + (f'<span class="ach-sc{" sc-" + sp[0] if sp else ""}">{a.e(marque)}</span>' if marque else "") + "</a>"
                + (f'<a class="ach-dl suite" href="{a.e(notre["chemin"])}">Lire notre décryptage</a>' if notre else "") + "</li>")
        du_jour = next((d for d in reversed(articles) if d["jour"] == donnees["genere_le"] and d["nom"] not in montres), None)
        if du_jour:                                  # notre article du jour n'est pas déjà signalé : une carte comme les autres, à sa place selon son importance
            toutes = [dict(it, date=a.date_de(it) or j) for j, l in donnees["jours"].items() for it in l]
            lis.insert(min(decryptage_publication.place(du_jour, items, toutes), NB_ACCUEIL - 1), _carte_article(du_jour))
            # une carte de trop : la dernière s'en va, sauf si c'est la seule nouvelle française (a.place_france)
            seule = len(lis) > NB_ACCUEIL and a.zone_de(items[-1]) == "france" and not any(a.zone_de(x) == "france" for x in items[:-1])
            if seule:
                del lis[next(n for n in range(len(lis) - 2, -1, -1) if "actualite.html#n-" in lis[n])]
            del lis[NB_ACCUEIL:]
        return (f'{START}\n<section class="ac-home" id="actualite-accueil" aria-labelledby="t-ac"><div class="wrap">\n'
                '<div class="bloc-tete"><h2 id="t-ac">L’actualité</h2><a class="suite" href="actualite.html" aria-label="Tout voir : L’actualité">Tout voir</a></div>\n'
                f'<ol class="ach-liste">{"".join(lis)}</ol>\n</div></section>\n{JS_PHOTOS}\n{a.JS_CADRAGE}\n{END}')
    except Exception as err:  # noqa: BLE001 — l'accueil ne doit jamais dépendre de ce bloc
        print(f"[actualite] encadré d'accueil ignoré : {err}", file=sys.stderr)
        return ""


def bloc_themes(donnees: dict) -> str:
    """Bloc thèmes de l'accueil : le climat par thème (climat_page.bloc_accueil), ou "" s'il manque de la matière."""
    try:
        import climat_page                  # 22 décembre 2026 : le climat par thème remplace « Les thèmes du moment » (demande du propriétaire)
        return climat_page.bloc_accueil(donnees)
    except Exception as err:  # noqa: BLE001 — l'accueil ne doit jamais dépendre de ce bloc
        print(f"[actualite] bloc « thèmes » d'accueil ignoré : {err}", file=sys.stderr)
        return ""


def bloc_themes_depuis_fichier() -> str:
    """Pour build_html.py : lit data/actualite.json et data/themes.json (jamais d'exception)."""
    try:
        return bloc_themes(json.loads(a.HISTORIQUE.read_text(encoding="utf-8")))
    except Exception as err:  # noqa: BLE001
        print(f"[actualite] bloc « thèmes » d'accueil ignoré : {err}", file=sys.stderr)
        return ""


def injecter_themes(index_html: str, bloc_html: str) -> str:
    """Remplace le bloc météo sur place (à côté de l'actualité) ; à défaut, l'insère après le scénario du jour."""
    d, f = a.themes.START_ACCUEIL, a.themes.END_ACCUEIL
    motif = re.compile(re.escape(d) + r".*?" + re.escape(f), re.S)
    if motif.search(index_html):
        return motif.sub(lambda _: bloc_html or f"{d}\n{f}", index_html, count=1)
    if not bloc_html:
        return index_html
    m = re.search(r'<section class="featured-article"[^>]*>.*?</section>', index_html, re.S)
    if not m:
        return index_html
    return index_html[:m.end()] + "\n\n" + bloc_html + "\n\n" + index_html[m.end():].lstrip("\n")


def bloc_depuis_fichier() -> str:
    """Pour build_html.py : lit data/actualite.json (jamais d'exception)."""
    try:
        return bloc_accueil(json.loads(a.HISTORIQUE.read_text(encoding="utf-8")))
    except Exception as err:  # noqa: BLE001
        print(f"[actualite] encadré d'accueil ignoré : {err}", file=sys.stderr)
        return ""


def injecter(index_html: str, bloc_html: str) -> str:
    """Remplace l'encadré sur place s'il existe (il est dans une colonne de l'accueil) ; sinon l'insère après
    « À venir » (à défaut, après « Le dernier scénario »)."""
    motif = re.compile(re.escape(START) + r".*?" + re.escape(END), re.S)
    if motif.search(index_html):          # vide : on garde les repères en place pour le prochain passage
        return motif.sub(lambda _: bloc_html or f"{START}\n{END}", index_html, count=1)
    sans = re.sub(r"\n*[ \t]*" + re.escape(START) + r".*?" + re.escape(END) + r"\n*", "\n\n", index_html, flags=re.S)
    if not bloc_html:
        return sans
    i = sans.find("<!-- a-venir:end -->")
    if i >= 0:
        fin = i + len("<!-- a-venir:end -->")
        return sans[:fin] + "\n\n" + bloc_html + "\n\n" + sans[fin:].lstrip("\n")
    m = re.search(r'<section class="featured-article"[^>]*>.*?</section>', sans, re.S)
    if not m:
        return sans
    return sans[:m.end()] + "\n\n" + bloc_html + "\n\n" + sans[m.end():].lstrip("\n")


def injecter_css(index_html: str) -> str:
    nouveau = f"  {CSS_START}\n{CSS_ACCUEIL.rstrip()}\n{a.themes.CSS_ACCUEIL.rstrip()}\n  {CSS_END}\n"
    motif = re.compile(r"[ \t]*" + re.escape(CSS_START) + r".*?" + re.escape(CSS_END) + r"\n", re.S)
    if motif.search(index_html):
        return motif.sub(lambda _: nouveau, index_html, count=1)
    i = index_html.index("</style>")
    return index_html[:i] + nouveau + index_html[i:]


def mettre_a_jour_accueil(donnees: dict, chemin: Path = INDEX) -> bool:
    """Réécrit l'encadré dans index.html. Renvoie True si le fichier a changé."""
    ancien = chemin.read_text(encoding="utf-8")
    nouveau = injecter_themes(injecter(injecter_css(ancien), bloc_accueil(donnees)), bloc_themes(donnees))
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
            f"      <category>{escape(a.nom_domaine(it))}</category>\n"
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
