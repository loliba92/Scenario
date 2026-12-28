#!/usr/bin/env python3
"""Le cadre commun des pages « journal » : en-tête, menu, pied de page et scripts, repris de actualite_gabarit_journal.html.

Chaque générateur (scénarios, matières, revue de presse, météo, quiz, dossiers, décryptages) ne fournit que son contenu."""
from __future__ import annotations

import html
import re
from pathlib import Path

import build_html
from actualite import typo_page

GABARIT = Path(__file__).with_name("actualite_gabarit_journal.html")
RSS = re.compile(r'<link rel="alternate" type="application/rss\+xml"[^>]*>\n')
RELATIF = re.compile(r'(\b(?:href|src|srcset|action)=")(?!https?:|//|/|#|\.\./|data:|mailto:|tel:|javascript:)')


def e(x) -> str:
    return html.escape(str(x if x is not None else ""), quote=True)


def en_sous_dossier(page: str) -> str:
    """La page est un cran plus profonde (themes/…, dossiers/…) : tout lien relatif du gabarit remonte d'un niveau."""
    page = RELATIF.sub(r"\1../", page)
    return page.replace('serviceWorkerPath: "OneSignalSDKWorker.js"', 'serviceWorkerPath: "../OneSignalSDKWorker.js"')


def rendre(titre: str, description: str, url: str, contenu: str, jsonld: str = "", sous_dossier: bool = False,
           scripts: str = "", rss: bool = False, classe: str = "") -> str:
    """La page complète. `contenu` et `scripts` s'écrivent comme depuis la racine du site ; `sous_dossier` ajuste les liens."""
    page = GABARIT.read_text(encoding="utf-8").replace("{{TETE}}", build_html.tete_journal())
    if not rss:
        page = RSS.sub("", page)
    if classe:
        page = page.replace('<html lang="fr" class="journal">', f'<html lang="fr" class="journal {classe}">', 1)
    for cle, val in (("{{TITRE}}", e(titre)), ("{{DESCRIPTION}}", e(description)), ("{{URL}}", e(url)),
                     ("<style>{{CSS_LECTEUR}}</style>\n", ""), ("{{JSONLD}}", jsonld)):
        page = page.replace(cle, val)
    page = page.replace("{{CONTENU}}", contenu)
    if scripts:
        page = page.replace("\n<script data-goatcounter", f"\n{scripts}\n<script data-goatcounter", 1)
    return typo_page(en_sous_dossier(page) if sous_dossier else page)


def outils(etiquette: str, options: list[tuple[str, str]], tous: str, indication: str) -> str:
    """La recherche et le choix d'une matière, au-dessus d'une liste (assets/journal-liste.js fait le tri)."""
    choix = "".join(f'<option value="{e(v)}">{e(nom)}</option>' for v, nom in options)
    return (f'<div class="outils" data-outils hidden><input type="search" id="liste-q" placeholder="{e(indication)}" aria-label="{e(etiquette)}" autocomplete="off" enterkeyhint="search">'
            f'<label class="fil-rub"><select id="liste-d" aria-label="Choisir une matière"><option value="">{e(tous)}</option>{choix}</select></label></div>')


SCRIPT_LISTE = '<script defer src="assets/journal-liste.js"></script>'
