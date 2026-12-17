#!/usr/bin/env python3
"""
Génère l'image de partage (1200x630, aperçu Google Discover, réseaux, messageries) d'un dossier de la page « L'actualité »
(dossiers/<thème>.html, voir scripts/edition/dossiers.py), à partir de scripts/social/dossier-template.html.

Aucune photo de presse : un visuel Scénario (logo, étiquette « Dossier », nom du thème, une phrase d'explication). Il ne change
que si le thème change : on ne le regénère donc pas chaque jour (`generer_si_absent`).

Usage :
    python3 scripts/social/generate_dossier_image.py "Présidentielle 2027" "Les candidats, les sondages et le calendrier…" \\
        assets/social/dossiers/presidentielle-2027.png
"""
import html
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from typo_fr import fr  # noqa: E402

TEMPLATE = Path(__file__).with_name("dossier-template.html")
SOUS_MAX = 150


def phrase_courte(texte: str, maxi: int = SOUS_MAX) -> str:
    """Première phrase de l'explication, coupée proprement si elle est trop longue."""
    t = " ".join((texte or "").split())
    if len(t) <= maxi:
        return t
    coupe = t[:maxi].rsplit(" ", 1)[0].rstrip(" ,;:")
    return coupe + "…"


def taille_titre(titre: str) -> int:
    n = len(titre)
    return 92 if n <= 16 else 80 if n <= 24 else 68


def generer(titre: str, explication: str, sortie: Path) -> Path:
    page = (TEMPLATE.read_text(encoding="utf-8")
            .replace("__TOPIC__", html.escape(fr(titre)))
            .replace("__SOUS__", html.escape(fr(phrase_courte(explication))))
            .replace("__TAILLE__", str(taille_titre(titre))))
    sortie.parent.mkdir(parents=True, exist_ok=True)
    tmp = sortie.with_suffix(".tmp.html")
    tmp.write_text(page, encoding="utf-8")
    from playwright.sync_api import sync_playwright
    from _chromium import chromium_launch_kwargs
    try:
        with sync_playwright() as p:
            nav = p.chromium.launch(**chromium_launch_kwargs())
            vue = nav.new_page(viewport={"width": 1200, "height": 630})
            vue.goto(f"file://{tmp.resolve()}")
            vue.wait_for_timeout(1200)          # le temps de charger les polices
            vue.screenshot(path=str(sortie))
            nav.close()
    finally:
        tmp.unlink(missing_ok=True)
    return sortie


def generer_si_absent(titre: str, explication: str, sortie: Path) -> bool:
    """Crée l'image si elle n'existe pas. Jamais bloquant : sans Chromium, la page garde l'image par défaut du site."""
    if sortie.exists():
        return False
    try:
        generer(titre, explication, sortie)
        return True
    except Exception as err:        # noqa: BLE001
        print(f"Image de dossier ignorée ({titre}) : {type(err).__name__}: {str(err)[:100]}")
        return False


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    generer(sys.argv[1], sys.argv[2], Path(sys.argv[3]))
    print("OK:", sys.argv[3])
