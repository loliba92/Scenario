#!/usr/bin/env python3
"""Passe une page fixe à la présentation « journal » (assets/journal.css), ou rafraîchit son en-tête technique.

Usage : python3 scripts/seo/pages_journal.py mentions-legales.html contact.html …
Sans danger à relancer : une page déjà convertie reçoit seulement l'adresse à jour de la feuille de style."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "edition"))
import actualite  # noqa: E402
import build_html  # noqa: E402

DEBUT, FIN = "<!-- journal:start -->", "<!-- journal:end -->"
ANCIENS = re.compile(r'<(?:meta name="(?:theme-color|apple-mobile-web-app-[a-z-]+)"|link rel="(?:icon|manifest|apple-touch-icon|preconnect)"|'
                     r'link rel="stylesheet" href="assets/pwa-install\.css"|link href="https://fonts\.googleapis)[^>]*>\n?')
FICHES = {"mentions-legales.html", "politique-de-confidentialite.html", "cookies.html", "contact.html",
          "guide-pedagogique.html", "bienvenue.html", "confirmez-votre-email.html"}   # titre à gauche, texte à droite


def convertir(page: str, nom: str) -> str:
    tete = f"{DEBUT}\n{build_html.tete_journal()}\n{FIN}"
    if DEBUT in page:
        return actualite.typo_page(re.sub(re.escape(DEBUT) + ".*?" + re.escape(FIN), lambda _: tete, page, count=1, flags=re.S))
    haut, corps = page.split("</head>", 1)
    haut = ANCIENS.sub("", haut)
    haut, n = re.subn(r"<style>.*?</style>", lambda _: tete, haut, count=1, flags=re.S)
    if n != 1:
        raise ValueError(f"{nom} : feuille de style d'origine introuvable")
    haut = haut.replace('<html lang="fr">', f'<html lang="fr" class="journal{" fiche" if nom in FICHES else ""}">', 1)
    # Petits libellés au-dessus de chaque titre, coches et flèches : retirés, le titre suffit.
    corps = re.sub(r'\n\s*<p class="(?:eyebrow|section-label|follow-block-label)">.*?</p>', "", corps, flags=re.S)
    corps = re.sub(r'\s*→(?=</(?:a|em)>)', "", corps)
    corps = re.sub(r'\n\s*<span style="flex-basis:100%"[^>]*></span>', "", corps)
    return actualite.typo_page(haut + "</head>" + corps)


def main(noms: list[str]) -> int:
    for nom in noms:
        f = ROOT / nom
        avant = f.read_text(encoding="utf-8")
        apres = convertir(avant, nom)
        if apres != avant:
            f.write_text(apres, encoding="utf-8")
        print(nom, "mise à jour" if apres != avant else "déjà à jour")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
