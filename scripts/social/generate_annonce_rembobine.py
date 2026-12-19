#!/usr/bin/env python3
"""Image d'annonce de « On rembobine » pour Instagram et Facebook (1080 x 1350) : fond clair et chaleureux, titre, trois idées
en pastilles, et la vraie interface du lecteur dans un téléphone (capture assets/social/annonce/rembobine-telephone.png, avec une photo
libre de droits à la place de celle du média). Image faite une fois ; le script sert à la refaire à l'identique."""
from __future__ import annotations

import base64
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from typo_fr import fr  # noqa: E402

RACINE = Path(__file__).resolve().parents[2]
CAPTURE = RACINE / "assets" / "social" / "annonce" / "rembobine-telephone.png"
SORTIE = RACINE / "assets" / "social" / "actualite" / "2026-12-19-on-rembobine.jpg"

MARQUE = ('<svg viewBox="0 0 120 120" xmlns="http://www.w3.org/2000/svg" fill="none" stroke-width="4.6" stroke-linecap="round" stroke-linejoin="round">'
          '<path d="M57,96 L57,70 Q57,65 60,63" stroke="#b8862f"/><path d="M63,96 L63,70 Q63,65 60,63" stroke="#b8862f"/><path d="M60,63 L60,55" stroke="#b8862f"/>'
          '<path d="M60,55 L60,31" stroke="#4d7396"/><path d="M55.8,38.9 L60,31 L64.2,38.9" stroke="#4d7396"/><path d="M60,63 L53.4,56.9" stroke="#b8862f"/>'
          '<path d="M53.4,56.9 L34,39" stroke="#3f8a62"/><path d="M36.97,47.5 L34,39 L42.69,41.3" stroke="#3f8a62"/><path d="M60,63 L66.6,56.9" stroke="#b8862f"/>'
          '<path d="M66.6,56.9 L86,39" stroke="#b5503a"/><path d="M83.03,47.5 L86,39 L77.31,41.3" stroke="#b5503a"/></svg>')

HTML = """<!doctype html><html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,700;9..144,900&family=Inter:wght@600;700;800;900&display=swap" rel="stylesheet">
<style>
*{box-sizing:border-box;margin:0;padding:0}
html,body{width:1080px;height:1350px}
body{position:relative;overflow:hidden;font-family:"Inter",sans-serif;color:#1d1710;
  background:radial-gradient(900px 700px at 50% 92%,rgba(224,170,76,.55),rgba(224,170,76,0) 70%),linear-gradient(180deg,#fdf7e9 0%,#f7e6c2 100%)}
.marque{position:absolute;top:52px;left:64px;display:flex;align-items:center;gap:12px}
.marque svg{width:54px;height:54px}
.marque .mot{font-family:"Fraunces",serif;font-weight:700;font-size:40px;color:#1d1710}
.marque .mot span{color:#b8862f}
.nouveau{position:absolute;top:56px;right:64px;font-weight:900;font-size:26px;letter-spacing:.14em;color:#fff;background:#c4872a;padding:12px 24px;border-radius:999px}
h1{position:absolute;top:170px;left:64px;right:64px;font-family:"Fraunces",serif;font-weight:900;font-size:150px;line-height:1;letter-spacing:-.02em}
h1 em{font-style:normal;color:#b8862f}
.sous{position:absolute;top:350px;left:64px;width:900px;font-weight:700;font-size:48px;line-height:1.22;color:#3a2f21;letter-spacing:-.005em}
.pastilles{position:absolute;top:510px;left:64px;right:64px;display:flex;gap:12px}
.pastilles span{font-weight:800;font-size:25px;white-space:nowrap;color:#3a2f21;background:rgba(255,255,255,.75);border:2px solid rgba(184,134,47,.55);padding:11px 20px;border-radius:999px}
.tel{position:absolute;left:50%;top:625px;width:500px;margin-left:-250px;border:13px solid #1b1712;border-radius:70px 70px 0 0;border-bottom:0;background:#0e0c09;overflow:hidden;
  box-shadow:0 30px 80px rgba(80,50,10,.38),0 0 0 2px rgba(255,255,255,.5)}
.tel img{display:block;width:100%;height:auto}
</style></head><body>
<div class="marque">__MARQUE__<div class="mot">Scéna<span>rio</span></div></div>
<div class="nouveau">NOUVEAUTÉ</div>
<h1>On <em>rembobine</em></h1>
<div class="sous">__SOUS__</div>
<div class="pastilles">__PASTILLES__</div>
<div class="tel"><img src="data:image/png;base64,__CAPTURE__"></div>
</body></html>"""

SOUS = "Une nouvelle façon de découvrir l'actualité."
PASTILLES = ["7 derniers jours", "Ni de droite, ni de gauche", "Une carte à la fois"]


def composer() -> str:
    capture = base64.b64encode(CAPTURE.read_bytes()).decode()
    pastilles = "".join(f"<span>{fr(p)}</span>" for p in PASTILLES)
    return (HTML.replace("__MARQUE__", MARQUE).replace("__SOUS__", fr(SOUS)).replace("__PASTILLES__", pastilles).replace("__CAPTURE__", capture))


def generer(sortie: Path = SORTIE) -> Path:
    from playwright.sync_api import sync_playwright

    from _chromium import chromium_launch_kwargs

    sortie.parent.mkdir(parents=True, exist_ok=True)
    tmp = sortie.with_suffix(".tmp.html")
    tmp.write_text(composer(), encoding="utf-8")
    try:
        with sync_playwright() as p:
            nav = p.chromium.launch(**chromium_launch_kwargs())
            page = nav.new_page(viewport={"width": 1080, "height": 1350})
            page.goto(f"file://{tmp.resolve()}")
            page.wait_for_timeout(900)
            page.screenshot(path=str(sortie), type="jpeg", quality=90)
            nav.close()
    finally:
        tmp.unlink(missing_ok=True)
    return sortie


if __name__ == "__main__":
    s = generer()
    print(f"OK : {s} ({s.stat().st_size} octets)")
