#!/usr/bin/env python3
"""Génère les pages matières (themes/<matière>.html), une par matière du site, en présentation « journal ».

Chaque page liste toutes les éditions de sa matière (maillage interne). Mêmes lignes que « Tous les scénarios »
(generate_archives_table.py), relues dans les éditions publiées. Idempotent : à relancer après chaque édition.
"""
import html
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_archives_table as gat  # noqa: E402

page_journal = gat.page_journal
ROOT = Path(__file__).resolve().parents[2]
THEMES_DIR = ROOT / "themes"
SITE_URL = gat.SITE_URL
DOMAINS = [{"slug": s, "label": nom} for s, nom in gat.DOMAIN_LABELS.items()]


def editions():
    suivis = gat.build_suivi_mapping()
    return [gat.parse_article(f, suivis) for f in sorted(gat.ARCHIVES_DIR.glob("*.html"), reverse=True)]


def render_page(domain, articles, toutes):
    """`articles` : les éditions de la matière, de la plus récente à la plus ancienne ; `toutes` : celles du site (pour les nombres)."""
    n = len(articles)
    title = f"{domain['label']} — Scénario"
    description = (f"Toutes les éditions de Scénario sur le thème {domain['label'].lower()} : "
                   f"{n} articles, chacun avec 3 scénarios chiffrés (favorable, stable, dégradé).")
    url = f"{SITE_URL}/themes/{domain['slug']}.html"
    contenu = f"""<main id="contenu" class="fil">
<section class="hero"><div class="wrap"><h1>{html.escape(domain['label'])}</h1></div></section>
<div class="wrap fil-z"><div class="fil-liste">
<h2 class="fl-jour"><span class="fl-jour-d">{n} scénario{"s" if n > 1 else ""}</span></h2>
{gat.liste(articles, matiere=False)}
<p><a class="suite" href="archives.html">Tous les scénarios, par date</a></p>
</div>
{gat.cote(toutes, {}, courant=domain["slug"])}
</div>
</main>"""
    return page_journal.rendre(title, description, url, contenu, gat.donnees_page(title, description, url), sous_dossier=True)


def main():
    toutes = editions()
    THEMES_DIR.mkdir(exist_ok=True)
    for domain in DOMAINS:
        ici = [a for a in toutes if a["domain"] == domain["slug"]]
        (THEMES_DIR / f"{domain['slug']}.html").write_text(render_page(domain, ici, toutes), encoding="utf-8")
        print(f"→ themes/{domain['slug']}.html : {len(ici)} articles")


if __name__ == "__main__":
    main()
