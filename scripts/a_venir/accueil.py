#!/usr/bin/env python3
"""Encadré « À venir » de l'accueil : les 3 prochains rendez-vous de data/a-venir.json.

Remplace l'ancien bloc « Le dernier suivi ». Le bloc est placé juste après « La dernière édition »,
entre <!-- a-venir:start --> et <!-- a-venir:end -->. Il ne lève jamais d'exception (accueil jamais bloqué).
Usage : python3 scripts/a_venir/accueil.py [--check] [--date AAAA-MM-JJ]
Appelé aussi par scripts/edition/build_html.py (assemblage quotidien) et par signaux.yml.
"""
import argparse
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_a_venir as g  # noqa: E402

RACINE = g.RACINE
INDEX = RACINE / "index.html"
START, END = "<!-- a-venir:start -->", "<!-- a-venir:end -->"
ANCIEN_START, ANCIEN_END = "<!-- dernier-suivi:start -->", "<!-- dernier-suivi:end -->"
CSS_START, CSS_END = "/* a-venir-accueil:start */", "/* a-venir-accueil:end */"
NB = 6


def qui_court(r):
    """« DGFiP (Direction…) » → « DGFiP » ; « Gouvernements …, sous médiation » → « Gouvernements … »."""
    return re.split(r" \(|, ", r["qui"])[0]


MOIS_COURTS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]


def insecables(texte):
    """Jamais un « : » en début de ligne, jamais un numéro de jour séparé de son mois."""
    texte = re.sub(r" (?=[:;?!»])", "&nbsp;", texte)
    return re.sub(r"(\d{1,2}(?:er)?) (?=(?:janvier|février|mars|avril|mai|juin|juillet|août|septembre|octobre|novembre|décembre))", r"\1&nbsp;", texte)


def carte(r, jour):
    """Une date de la frise : jour et mois dans une pastille, puis la question, puis « domaine · qui »."""
    d = date.fromisoformat(r["date"])
    echeance = g.quand_court(r).startswith("D'ici")
    return (f'<li class="avh-point"><a href="a-venir.html#rv-{g.esc(r["id"])}">'
            f'<span class="avh-d" aria-hidden="true">{"<i>avant le</i>" if echeance else ""}<b>{d.day}</b><span>{MOIS_COURTS[d.month - 1]}</span></span>'
            f'<span class="avh-txt"><span class="avh-question">{insecables(g.nbsp(g.sans_date(r)))}</span>'
            f'<span class="avh-qui">{g.esc(r["domaine"])} · {g.esc(qui_court(r))}'
            f'<span class="visually-hidden"> · {g.esc(g.quand_court(r))}</span></span></span></a></li>')


def bloc(jour=None, racine=RACINE):
    """Bloc HTML, ou "" au moindre problème ou s'il n'y a aucun rendez-vous à venir."""
    if g.EN_PAUSE:
        return ""
    try:
        jour = jour or g.aujourdhui()
        prochains = g.a_venir(g.charger(racine), jour)[:NB]
        if not prochains:
            return ""
        return (f'{START}\n<section class="av-home" id="a-venir" aria-labelledby="t-av"><div class="wrap">\n'
                '<div class="avh-entete"><h2 class="section-label" id="t-av">Les signaux à surveiller</h2>'
                '<a class="avh-tout" href="a-venir.html">Tous les signaux →</a></div>\n'
                '<ol class="avh-frise">' + "".join(carte(r, jour) for r in prochains) + '</ol>\n'
                '</div></section>\n' + END)
    except Exception as e:  # noqa: BLE001 — l'accueil ne doit jamais dépendre de ce bloc
        print(f"[a_venir] bloc ignoré : {e}", file=sys.stderr)
        return ""


def injecter(index_html, bloc_html):
    """Remplace le bloc sur place s'il existe (il peut être dans une colonne de l'accueil), sinon retire l'ancien
    « dernier suivi » et insère le bloc après « Le dernier scénario »."""
    motif = re.compile(re.escape(START) + r".*?" + re.escape(END), re.S)
    if motif.search(index_html):          # vide : on garde les repères en place pour le prochain passage
        return motif.sub(lambda _: bloc_html or f"{START}\n{END}", index_html, count=1)
    sans = index_html
    for debut, fin in ((START, END), (ANCIEN_START, ANCIEN_END)):
        sans = re.sub(r"\n*[ \t]*" + re.escape(debut) + r".*?" + re.escape(fin) + r"\n*", "\n\n", sans, flags=re.S)
    if not bloc_html:
        return sans
    m = re.search(r'<section class="featured-article"[^>]*>.*?</section>', sans, re.S)
    if not m:
        return sans
    return sans[:m.end()] + "\n\n" + bloc_html + "\n\n" + sans[m.end():].lstrip("\n")


def injecter_css(index_html):
    """Place la feuille de style de l'encadré dans le <style> de l'accueil (les éditions la reprennent)."""
    css = (Path(__file__).resolve().parent / "accueil.css").read_text(encoding="utf-8")
    nouveau = f"  {CSS_START}\n{css.rstrip()}\n  {CSS_END}\n"
    motif = re.compile(r"[ \t]*" + re.escape(CSS_START) + r".*?" + re.escape(CSS_END) + r"\n", re.S)
    if motif.search(index_html):
        return motif.sub(lambda _: nouveau, index_html, count=1)
    i = index_html.index("</style>")
    return index_html[:i] + nouveau + index_html[i:]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="ne rien écrire ; code 1 si index.html n'est pas à jour")
    ap.add_argument("--date")
    args = ap.parse_args(argv)
    jour = date.fromisoformat(args.date) if args.date else None
    ancien = INDEX.read_text(encoding="utf-8")
    nouveau = injecter(injecter_css(ancien), bloc(jour))
    if nouveau == ancien:
        print("index.html : encadré « À venir » déjà à jour")
        return 0
    if args.check:
        print("index.html : encadré « À venir » à mettre à jour")
        return 1
    INDEX.write_text(nouveau, encoding="utf-8")
    print("index.html : encadré « À venir » mis à jour")
    return 0


if __name__ == "__main__":
    sys.exit(main())
