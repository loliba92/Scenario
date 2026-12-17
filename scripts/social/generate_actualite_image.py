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
GABARIT_ACTU = HERE / "actualite-news-template.html"     # actualités : titre court + phrase d'explication ; l'édition et la pub gardent GABARIT
HAUTEUR_PHOTO_ACTU = 820                                   # la photo occupe le haut du cadre, le texte repose sur le noir en dessous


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


# Icône de Spotify (cercle vert, trois arcs) : « icone: "spotify" » dans les données l'ajoute au-dessus de l'étiquette.
ICONE_SPOTIFY = ('<svg class="ic-spotify" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg" aria-hidden="true"><path fill="#1DB954" d="M12 0C5.4 0 0 5.4 0 12s5.4 12 12 '
                 '12 12-5.4 12-12S18.66 0 12 0zm5.521 17.34c-.24.359-.66.48-1.021.24-2.82-1.74-6.36-2.101-10.561-1.141-.418.122-.779-.179-.899-.539-.12-.421.18-.78.54-.9 '
                 '4.56-1.021 8.52-.6 11.64 1.32.42.18.479.659.301 1.02zm1.44-3.3c-.301.42-.841.6-1.262.3-3.239-1.98-8.159-2.58-11.939-1.38-.479.12-1.02-.12-1.14-.6-.12-.48.12-1.021.6-1.141C9.6 '
                 '9.9 15 10.561 18.72 12.84c.361.181.54.78.241 1.2zm.12-3.36C15.24 8.4 8.82 8.16 5.16 9.301c-.6.179-1.2-.181-1.38-.721-.18-.601.18-1.2.72-1.381 4.26-1.26 11.28-1.02 '
                 '15.721 1.621.539.3.719 1.02.419 1.56-.299.421-1.02.599-1.559.3z"/></svg>')
ICONES = {"spotify": ICONE_SPOTIFY}


def bloc_tag(data: dict) -> str:
    """L'étiquette dorée ; avec une icône, elle est placée à sa gauche, sur la même ligne."""
    tag = f'<div class="tag">{html.escape(data.get("tag", ""))}</div>'
    icone = ICONES.get(data.get("icone", ""), "")
    return f'<div class="ligne">{icone}{tag}</div>' if icone else tag


def couleur_risque(p: int) -> str:
    """Couleur de la bande à la position p (0 = bleu, risk off ; 100 = rouge, risk on)."""
    bleu, rouge = (47, 111, 224), (224, 68, 58)
    return "rgb({},{},{})".format(*(round(b + (r - b) * p / 100) for b, r in zip(bleu, rouge)))


def bloc_risque(position) -> str:
    """Bande fine bleue (risk off) → rouge (risk on) avec un point lumineux à la position de l'actualité ; le libellé du côté où elle penche
    est en couleur, l'autre est pâle. Rien si l'actualité ne compte pas dans le climat."""
    if position is None:
        return ""
    p = max(0, min(100, int(position)))
    c = couleur_risque(p)
    actif_off, actif_on = (" actif", "") if p < 50 else ("", " actif")
    halo = c.replace("rgb", "rgba").replace(")", ",.3)")
    return (f'<div class="risque"><div class="barre"><div class="point" style="left:{p}%;background:{c};box-shadow:0 0 0 7px {halo},0 0 28px {c}"></div></div>'
            f'<div class="libelles"><span class="off{actif_off}">RISK OFF</span><span class="on{actif_on}">RISK ON</span></div></div>')


def couleur_france(score: float) -> str:
    """Rouge si l'impact pour la France est négatif, vert s'il est positif."""
    return "#e0443a" if score < 0 else "#3fae6a"


def bloc_france(score) -> str:
    """Bande de l'édition : défavorable (rouge) → favorable (vert) pour la France, avec un point au score de l'édition (de -1 à +1).
    Rien si l'édition n'a pas de score."""
    if score is None:
        return ""
    try:
        s = max(-1.0, min(1.0, float(score)))
    except (TypeError, ValueError):
        return ""
    p = max(4, min(96, round((s + 1) / 2 * 100)))          # le point reste dans la bande, même pour un score extrême
    c = couleur_france(s)
    actif_off, actif_on = (" actif", "") if s < 0 else ("", " actif")
    return (f'<div class="risque france"><div class="barre"><div class="point" style="left:{p}%;background:{c};box-shadow:0 0 0 7px rgba(255,255,255,.18),0 0 24px {c}"></div></div>'
            f'<div class="libelles"><span class="off{actif_off}">DÉFAVORABLE</span><span class="mid">POUR LA FRANCE</span><span class="on{actif_on}">FAVORABLE</span></div></div>')


VISAGE_MAX_Y = 430      # px depuis le haut : sous cette ligne, le texte (étiquette, titre) recouvre la photo


def y_sans_texte(photo: Path, fx: float, fy: float) -> float:
    """Position verticale (%) du cadrage pour que le point focal reste au-dessus du texte. Seule une photo plus haute que le cadre peut
    glisser ; une photo large (cas le plus courant) n'a pas de jeu vertical : le point reste alors où il est."""
    try:
        from PIL import Image
        with Image.open(photo) as im:
            l, h = im.size
    except Exception:  # noqa: BLE001 — jamais bloquant : cadrage demandé tel quel
        return fy
    haut = max(HAUTEUR_PHOTO_ACTU, h * LARGEUR / l)           # hauteur de la photo mise à la largeur du cadre (object-fit: cover)
    jeu = haut - HAUTEUR_PHOTO_ACTU
    if jeu < 1:
        return fy
    visage = haut * fy / 100 - jeu * fy / 100                  # position du point dans le cadre pour ce cadrage
    if visage <= VISAGE_MAX_Y:
        return fy
    voulu = (haut * fy / 100 - VISAGE_MAX_Y) / jeu * 100       # cadrage qui ramène le point à la ligne limite
    return max(0.0, min(100.0, voulu))


def composer(data: dict, photo: Path | None) -> str:
    actu = data.get("style") == "actu"
    modele = (GABARIT_ACTU if actu else GABARIT).read_text(encoding="utf-8")
    if photo and photo.exists():
        ext = {"jpg": "jpeg"}.get(photo.suffix.lstrip(".").lower(), photo.suffix.lstrip(".").lower() or "jpeg")
        fx, fy = ((data.get("focus") or (50, 30))[:2])
        if actu:
            fy = y_sans_texte(photo, fx, fy)
        style = (f"left:0;top:0;width:{LARGEUR}px;height:{HAUTEUR_PHOTO_ACTU}px;object-fit:cover;object-position:{fx}% {fy}%" if actu
                 else cadrage_css(photo, data.get("focus")))
        tag_photo = f'<img class="photo" style="{style}" src="data:image/{ext};base64,{base64.b64encode(photo.read_bytes()).decode()}">'
        classe = ""
    else:
        tag_photo, classe = "", "sans-photo"
    credit = f'<div class="credit">Photo : {html.escape(data["credit"])}</div>' if (classe == "" and data.get("credit")) else ""
    return (modele.replace("__PHOTO_TAG__", tag_photo).replace("__CLASSE__", classe).replace("__CREDIT__", credit).replace("__TAG_BLOC__", bloc_tag(data))
            .replace("__RUBRIQUE__", html.escape(data.get("rubrique", ""))).replace("__TAG__", html.escape(data.get("tag", ""))).replace("__TITLE__", html.escape(fr(data["title"])))
            .replace("__LONG__", "long" if len(data["title"]) > 70 else "").replace("__RESUME__", html.escape(fr(data.get("resume") or ""))).replace("__RISQUE__", bloc_france(data["france"]) if data.get("france") is not None else bloc_risque(data.get("risque")))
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
