#!/usr/bin/env python3
"""Génère sources.html (la revue de presse) à partir de sources-log.json, en présentation « journal ».

Une seule page qui grandit : un bloc par jour, avec la date pour ancre (sources.html#2026-09-04), et un groupe repliable par mois.
Seuls les articles vérifiés (champ « verifie », voir scripts/edition/source_links.py) sont affichés : une adresse que le
modèle aurait inventée reste dans le journal des sources, mais n'arrive jamais devant un lecteur. Idempotent.
"""
import html
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "edition"))      # à la publication, le script tourne dans une copie : PYTHONPATH donne le vrai dossier
import page_journal  # noqa: E402

SOURCES_LOG = ROOT / "sources-log.json"
SOURCES_HTML = ROOT / "sources.html"
URL = "https://lesscenarios.fr/sources.html"
TITRE = "Revue de presse — Scénario"
DESCRIPTION = "Chaque jour, quelques articles lus dans la presse française et étrangère : le fait essentiel et le lien vers le média."

MATIERES = {"economie-entreprises": "Économie", "politique-institutions": "Politique", "international": "International",
            "sciences-environnement": "Sciences", "tech-numerique": "Tech", "culture-divertissement": "Culture", "sport": "Sport"}
ANCIENS = {"geopolitique": "international", "economie": "economie-entreprises", "economie-mondiale": "economie-entreprises",
           "politique": "politique-institutions", "sciences": "sciences-environnement", "culture": "culture-divertissement", "tech": "tech-numerique"}
LANGUES = {"en": "en anglais", "other": "dans une autre langue"}
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
JOURS = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"]


def e(x):
    return html.escape(str(x or ""), quote=True)


def matiere_de(article):
    d = article.get("domain") or ""
    return ANCIENS.get(d, d)


def article_html(a):
    m, langue = matiere_de(a), LANGUES.get(a.get("lang"), "")
    image = (f'<figure class="nw-fig"><img src="{e(a["image"])}" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" '
             'onerror="this.parentNode.remove()"></figure>') if a.get("image") else ""      # image du média, jamais copiée chez nous
    return (f'<article class="fl" data-item data-domain="{e(m)}"><a class="fl-a" href="{e(a["url"])}" target="_blank" rel="noopener noreferrer">{image}'
            f'<div class="fl-txt"><p class="fl-tag">{e(MATIERES.get(m, m.capitalize()))}</p><h3 class="fl-t">{e(a["title"])}</h3>'
            f'<p class="fl-res">{e(a.get("summary"))}</p><p class="fl-src"><b>{e(a["source"])}</b>{", " + langue if langue else ""}</p></div></a></article>')


def jour_html(j):
    d = date.fromisoformat(j["date"])
    return (f'<section id="{j["date"]}" class="rp-jour" data-jour><h3 class="rp-date">{JOURS[d.weekday()]} {"1er" if d.day == 1 else d.day} {MOIS[d.month - 1]}</h3>\n'
            + "\n".join(map(article_html, j["articles"])) + "\n</section>")


def verifies(jours):
    """Les jours, du plus récent au plus ancien, avec leurs seuls articles vérifiés ; un jour vide disparaît."""
    gardes = [{"date": j["date"], "articles": [a for a in j.get("articles", []) if a.get("verifie")]} for j in jours]
    return sorted((j for j in gardes if j["articles"]), key=lambda j: j["date"], reverse=True)


def render_page(jours):
    jours = verifies(jours)
    mois = {}
    for j in jours:
        mois.setdefault(j["date"][:7], []).append(j)
    blocs = []
    for i, (cle, js) in enumerate(mois.items()):
        n = sum(len(j["articles"]) for j in js)
        blocs.append(f'<details class="mois" data-groupe{" open" if i == 0 else ""}><summary class="fl-jour"><span class="fl-jour-b"><span class="fl-jour-d" role="heading" aria-level="2">'
                     f'{MOIS[int(cle[5:]) - 1].capitalize()} {cle[:4]}</span><span class="fl-nb"><span data-nb>{n}</span></span><span class="fl-ch" aria-hidden="true"></span></span></summary>\n'
                     + "\n".join(map(jour_html, js)) + "\n</details>")
    presentes = {matiere_de(a) for j in jours for a in j["articles"]}
    contenu = f"""<main id="contenu" class="fil">
<section class="hero"><div class="wrap"><h1>Revue de presse</h1>
{page_journal.outils("Rechercher dans la revue de presse", [(s, n) for s, n in MATIERES.items() if s in presentes], "Toutes les matières", "Rechercher")}</div></section>
<div class="wrap"><div class="fil-liste rp">
<p id="liste-etat" class="liste-etat" aria-live="polite"></p>
{chr(10).join(blocs)}
<p id="liste-rien" hidden>Aucun article ne correspond.</p>
</div></div>
</main>"""
    return page_journal.rendre(TITRE, DESCRIPTION, URL, contenu, scripts=page_journal.SCRIPT_LISTE)


def main():
    jours = json.loads(SOURCES_LOG.read_text(encoding="utf-8")).get("days", [])
    total, gardes = sum(len(j.get("articles", [])) for j in jours), sum(len(j["articles"]) for j in verifies(jours))
    print(f"Lu {len(jours)} jour(s), {total} article(s) au total, {gardes} vérifié(s) et affiché(s).")
    SOURCES_HTML.write_text(render_page(jours), encoding="utf-8")
    print(f"✓ Generated {SOURCES_HTML.name}")


if __name__ == "__main__":
    main()
