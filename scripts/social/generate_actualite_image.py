#!/usr/bin/env python3
"""Image 1080x1350 d'une actualité de la page « L'actualité » (réseaux sociaux, flux feed-reseaux.xml).

Le style de Scénario (charte.py) : photo bord à bord avec le titre dedans, filet noir, résumé sur fond blanc.

Usage :
    python3 scripts/social/generate_actualite_image.py --data a.json --output assets/social/actualite/ID.png [--photo photo.jpg]
a.json : {"title": "...", "context": "...", "rubrique": "International", "tag": "Israël", "credit": "Le Monde"}
"""
import argparse
import base64
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "edition")]
import charte  # noqa: E402

ICONE_SPOTIFY = ('<svg class="ic-spotify" width="56" height="56" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg" aria-hidden="true"><path fill="#1DB954" d="M12 0C5.4 0 0 5.4 0 12s5.4 12 12 '
                 '12 12-5.4 12-12S18.66 0 12 0zm5.521 17.34c-.24.359-.66.48-1.021.24-2.82-1.74-6.36-2.101-10.561-1.141-.418.122-.779-.179-.899-.539-.12-.421.18-.78.54-.9 '
                 '4.56-1.021 8.52-.6 11.64 1.32.42.18.479.659.301 1.02zm1.44-3.3c-.301.42-.841.6-1.262.3-3.239-1.98-8.159-2.58-11.939-1.38-.479.12-1.02-.12-1.14-.6-.12-.48.12-1.021.6-1.141C9.6 '
                 '9.9 15 10.561 18.72 12.84c.361.181.54.78.241 1.2zm.12-3.36C15.24 8.4 8.82 8.16 5.16 9.301c-.6.179-1.2-.181-1.38-.721-.18-.601.18-1.2.72-1.381 4.26-1.26 11.28-1.02 '
                 '15.721 1.621.539.3.719 1.02.419 1.56-.299.421-1.02.599-1.559.3z"/></svg>')
ICONES = {"spotify": ICONE_SPOTIFY}


# Un décès : l'âge est dit dans le titre (« mort à 96 ans »), ou « Mort de Nom, qualité ». Un bilan (« 31 morts »), un procès
# (« Mort de X : trois condamnations ») n'en sont pas.
DECES_AGE = re.compile(r"\b(?:morte?|meurt|s[’']est éteinte?)\s+à\s+(?:l[’']âge de\s+)?(\d{2,3})\s+ans\b", re.I)
DECES_NOM = re.compile(r"^(?:La\s+)?[Mm]ort d(?:e\s+|[’'])[A-ZÀ-Ý][^:,]*,")
ANNEES = re.compile(r"\b(1[89]\d\d)\s*[-–]\s*(20\d\d)\b")


def est_deces(titre: str) -> bool:
    t = (titre or "").replace("\n", " ").strip()
    age = DECES_AGE.search(t)
    return bool(age and int(age.group(1)) >= 40) or bool(DECES_NOM.search(t))


def texte_resume(texte: str) -> str:
    """Le texte sous le titre ; plusieurs lignes : un fait par ligne."""
    lignes = [charte.titre(x) for x in texte.split("\n") if x.strip()]
    return "".join(f'<span class="fait">{x}</span>' for x in lignes) if len(lignes) > 1 else "".join(lignes)


def composer(data: dict, photo: Path | None) -> str:
    """L'image dans le style de Scénario (charte.py, docs/charte-visuelle.md)."""
    donnees, foyer, classes = "", (50, 40), []
    if photo and photo.exists():
        ext = {"jpg": "jpeg", "photo": "jpeg"}.get(photo.suffix.lstrip(".").lower(), photo.suffix.lstrip(".").lower() or "jpeg")
        donnees = f"data:image/{ext};base64,{base64.b64encode(photo.read_bytes()).decode()}"
        foyer = charte.foyer(photo, data.get("focus"))
    if data.get("couverture") and donnees:
        return charte.couverture(photo=donnees, foyer=foyer, titre_texte=data["title"], tag=data.get("tag", ""), rubrique=data.get("rubrique", ""),
                                 suivant=bool(data.get("suivant")), avancement=data.get("avancement") or 0)
    if data.get("fiche"):
        classes.append("gros")
    if data.get("style") == "actu" and donnees and (data.get("deces") or est_deces(data.get("title", ""))):    # hommage : noir et blanc, sans résumé
        classes.append("deces")
        annees = ANNEES.search(f'{data.get("title", "")} {data.get("resume", "")}')       # jamais calculées : seulement si les textes les donnent
        dates = data.get("annees") or (f"{annees.group(1)} – {annees.group(2)}" if annees else "")
        data = {**data, "tag": dates or "Disparition", "resume": "", "icone": ""}
    if data.get("reponse"):
        classes.append("court")          # la question en plus petit : c'est la réponse qu'on lit d'abord
    # jamais de crédit sur l'image : il est en fin de texte de la publication (envoi_buffer.py, demande du propriétaire)
    return charte.image(photo=donnees, foyer=foyer, rubrique="" if data.get("rubrique") == "L'actualité" else data.get("rubrique", ""), tag=data.get("tag", ""), suite_tag=ICONES.get(data.get("icone", ""), ""),
                        titre_html=charte.titre(data["title"]) if data.get("title") else "", resume_html=texte_resume(data.get("resume") or ""), reponse=data.get("reponse", ""),
                        suivant=bool(data.get("suivant")), avancement=data.get("avancement") or 0,
                        mini=500, classe=" ".join(classes), dedans=data.get("style") == "actu" and not classes)          # une nouvelle ; ni une carte explicative, ni un décès


def generer(data: dict, sortie: Path, photo: Path | None = None) -> Path:
    sortie.parent.mkdir(parents=True, exist_ok=True)
    tmp = sortie.with_suffix(".tmp.html")
    tmp.write_text(composer(data, photo), encoding="utf-8")
    from playwright.sync_api import sync_playwright

    from _chromium import chromium_launch_kwargs

    try:
        with sync_playwright() as p:
            navigateur = p.chromium.launch(**chromium_launch_kwargs())
            page = navigateur.new_page(viewport={"width": 1080, "height": 1350})
            page.goto(f"file://{tmp.resolve()}")
            page.evaluate("document.fonts.ready.then(() => true)")
            page.evaluate(charte.AJUSTER)
            if sortie.suffix.lower() in (".jpg", ".jpeg"):
                page.screenshot(path=str(sortie), type="jpeg", quality=88)   # ~250 Ko au lieu de ~1,2 Mo : le dépôt garde toutes les images
            else:
                page.screenshot(path=str(sortie))
            navigateur.close()
    finally:
        tmp.unlink(missing_ok=True)
    return sortie


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--photo")
    a = ap.parse_args()
    s = generer(json.loads(Path(a.data).read_text(encoding="utf-8")), Path(a.output), Path(a.photo) if a.photo else None)
    print(f"OK : {s} ({s.stat().st_size} octets)")


if __name__ == "__main__":
    main()
