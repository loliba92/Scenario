#!/usr/bin/env python3
"""Image 1080x1350 d'une actualité de la page « L'actualité » (réseaux sociaux, flux feed-reseaux.xml).

Photo de l'article en haut (fondue vers le noir), étiquette dorée, titre, résumé, devise. Sans photo exploitable :
fond sombre uni, même mise en page. Même logique que generate_suivi_image.py (gabarit HTML + Chromium).

Usage :
    python3 scripts/social/generate_actualite_image.py --data a.json --output assets/social/actualite/ID.png [--photo photo.jpg]
a.json : {"title": "...", "context": "...", "rubrique": "International", "tag": "Israël", "credit": "Le Monde"}
"""
import argparse
import base64
import html
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
GABARIT = HERE / "actualite-template.html"


def composer(data: dict, photo: Path | None) -> str:
    modele = GABARIT.read_text(encoding="utf-8")
    if photo and photo.exists():
        ext = {"jpg": "jpeg"}.get(photo.suffix.lstrip(".").lower(), photo.suffix.lstrip(".").lower() or "jpeg")
        tag_photo = f'<img class="photo" src="data:image/{ext};base64,{base64.b64encode(photo.read_bytes()).decode()}">'
        classe = ""
    else:
        tag_photo, classe = "", "sans-photo"
    credit = f'<div class="credit">Photo : {html.escape(data["credit"])}</div>' if (classe == "" and data.get("credit")) else ""
    return (modele.replace("__PHOTO_TAG__", tag_photo).replace("__CLASSE__", classe).replace("__CREDIT__", credit)
            .replace("__RUBRIQUE__", html.escape(data.get("rubrique", ""))).replace("__TAG__", html.escape(data.get("tag", ""))).replace("__TITLE__", html.escape(data["title"]))
            )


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
            page.wait_for_timeout(600)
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
