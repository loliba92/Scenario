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
from typo_fr import fr
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
GABARIT = HERE / "actualite-template.html"


LARGEUR, HAUTEUR = 1080, 1350
Y_VISAGE = 0.40          # le sujet est placé à ce niveau du cadre : au-dessus du titre, sous la rubrique
ZOOM_MAX = 1.5           # au-delà, la photo devient floue


def cadrage_css(photo: Path, focus) -> str:
    """Position et taille de la photo dans le cadre portrait, pour garder le sujet (point focal en %) visible.

    La photo remplit le cadre. Si le sujet est dans la moitié basse, on agrandit un peu (jamais plus que ZOOM_MAX) pour
    le remonter au-dessus du titre ; il reste toujours dans le cadre et la photo ne laisse jamais de vide."""
    try:
        from PIL import Image
        with Image.open(photo) as im:
            w, h = im.size
    except Exception:  # noqa: BLE001 — sans dimensions : cadrage CSS simple
        fx, fy = (focus or (50, 30))[:2]
        return f"left:0;top:0;width:{LARGEUR}px;height:{HAUTEUR}px;object-fit:cover;object-position:{fx}% {fy}%"
    fx, fy = ((focus or (50, 30))[:2])
    fx, fy = fx / 100, fy / 100
    base = max(LARGEUR / w, HAUTEUR / h)
    z = 1.0
    ty = Y_VISAGE * HAUTEUR
    while z < ZOOM_MAX:
        Hz = h * base * z
        if Hz * (1 - fy) >= HAUTEUR - ty:         # le bas de la photo atteint le bas du cadre avec le sujet à sa place
            break
        z += 0.05
    Wz, Hz = w * base * z, h * base * z
    left = min(0.0, max(LARGEUR - Wz, LARGEUR / 2 - fx * Wz))
    top = min(0.0, max(HAUTEUR - Hz, ty - fy * Hz))
    return f"left:{left:.0f}px;top:{top:.0f}px;width:{Wz:.0f}px;height:{Hz:.0f}px"


def composer(data: dict, photo: Path | None) -> str:
    modele = GABARIT.read_text(encoding="utf-8")
    if photo and photo.exists():
        ext = {"jpg": "jpeg"}.get(photo.suffix.lstrip(".").lower(), photo.suffix.lstrip(".").lower() or "jpeg")
        style = cadrage_css(photo, data.get("focus"))
        tag_photo = f'<img class="photo" style="{style}" src="data:image/{ext};base64,{base64.b64encode(photo.read_bytes()).decode()}">'
        classe = ""
    else:
        tag_photo, classe = "", "sans-photo"
    credit = f'<div class="credit">Photo : {html.escape(data["credit"])}</div>' if (classe == "" and data.get("credit")) else ""
    return (modele.replace("__PHOTO_TAG__", tag_photo).replace("__CLASSE__", classe).replace("__CREDIT__", credit)
            .replace("__RUBRIQUE__", html.escape(data.get("rubrique", ""))).replace("__TAG__", html.escape(data.get("tag", ""))).replace("__TITLE__", html.escape(fr(data["title"])))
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
