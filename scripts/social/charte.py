"""Le style de Scénario pour tout ce qui part sur les réseaux (demande du propriétaire, 30 décembre 2026 : « le style journal », le même partout).

Les règles sont expliquées dans docs/charte-visuelle.md. Images (generate_actualite_image.py, generate_meteo_pub.py, carrousel.py) et vidéos
(generate_meteo_reel.py) prennent ici leurs couleurs, leurs polices et leurs éléments : ne jamais réécrire un style ailleurs."""
from __future__ import annotations

import base64
import html
import io
import re
from functools import lru_cache
from pathlib import Path

from typo_fr import fr

ROOT = Path(__file__).resolve().parents[2]
PAPIER = "#ffffff"          # le blanc du site, partout (propriétaire, 30 décembre 2026) : jamais de crème ni de fond sombre
ENCRE, GRIS, FILET = "#121212", "#595959", "#d8d8d8"
OCRE, TRAIT = "#99600b", "#b8781a"           # ocre : étiquettes et « rio » ; trait : filet d'avancement, flèche, soleil


@lru_cache(maxsize=None)
def data(chemin: Path, mime: str) -> str:
    return f"data:{mime};base64,{base64.b64encode(chemin.read_bytes()).decode()}"


@lru_cache(maxsize=None)
def polices() -> str:
    """Archivo pour tout, Fraunces pour le nom « Scénario » : les fichiers du site, joints à la page (aucun appel extérieur)."""
    une = lambda nom, fichier, o: f'@font-face{{font-family:{nom};src:url({data(ROOT / "assets" / "polices" / fichier, "font/woff2")});{o}}}'
    return une("Archivo", "archivo.woff2", "font-weight:100 900;font-stretch:62% 125%") + une("Fraunces", "fraunces-700.woff2", "font-weight:700")


def e(texte) -> str:
    return html.escape(fr(str(texte).replace("'", "’")))


def titre(texte) -> str:
    """Un mot composé (« États-Unis »), un nom à article (« Le Pen ») ou un nombre et son mot (« 13 euros ») ne se coupent jamais en fin de ligne."""
    texte = re.sub(r"\b(Le|La) (?=[A-ZÉ])|(?<=\d) (?=\w)", lambda m: (m.group(1) or "") + "\u00a0", str(texte))
    return re.sub(r"(\w+(?:-\w+)+)", r'<span class="nb">\1</span>', e(texte))


def resume(texte: str, maxi: int = 150) -> str:
    """Les premières phrases entières d'un résumé qui tiennent en trois lignes (jamais coupées)."""
    garde = ""
    for phrase in re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Ý«])", (texte or "").strip()):
        if len(garde) + len(phrase) > maxi:
            break
        garde = f"{garde} {phrase}".strip()
    return garde


def foyer(image: Path | str, repere=None) -> tuple:
    """Ce qui doit rester visible sur une photo (fichier ou « data: »), en % : x, y et, pour un visage, le haut de la tête et le menton.
    Le visage d'abord, sinon le point déjà choisi pour le site, sinon la zone la plus détaillée."""
    import point_focal
    from PIL import Image
    try:
        octets = image.read_bytes() if isinstance(image, Path) else base64.b64decode(image.split(",")[1])
        with Image.open(io.BytesIO(octets)) as im:
            im = im.convert("RGB")
            return point_focal.tete_et_visage(im) or tuple((repere or point_focal.point_auto(im))[:2])
    except Exception:  # noqa: BLE001 — image illisible par Pillow : cadrage simple
        return tuple((repere or (50, 40))[:2])


def bandeau(gauche: str = "", droite: str = "lesscenarios.fr") -> str:
    """Le nom du journal en tête, au-dessus de la photo : jamais dessus (propriétaire, 30 décembre 2026 : « ça cache les images »)."""
    return f'<div class="une"><span>{e(gauche[:1].upper() + gauche[1:])}</span><strong>Scéna<b>rio</b></strong><span>{e(droite)}</span></div>'


def temps(rang: int) -> str:
    """Le temps qu'il fait : le même dessin au trait que sur le site, et son mot."""
    import climat
    import climat_page
    return f'<span class="tps">{climat_page.dessin_temps(climat.METEO[rang][1])}{climat.METEO[rang][2]}</span>'


def etiquette(texte: str, suite: str = "") -> str:
    return f'<p class="tag"><b>{e(texte)}</b>{suite}</p>' if texte or suite else ""


BASE = f""":root{{--papier:{PAPIER};--encre:{ENCRE};--gris:{GRIS};--fin:{FILET};--ocre:{OCRE};--trait:{TRAIT}}}
*{{box-sizing:border-box;margin:0;padding:0}}body{{overflow:hidden;position:relative;background:var(--papier);color:var(--encre);font-family:Archivo,sans-serif}}
.nb{{white-space:nowrap}}.photo img{{position:absolute;max-width:none}}.une{{flex:none;height:128px;padding:0 64px;display:grid;grid-template-columns:1fr auto 1fr;align-items:center;font:600 27px Archivo;color:var(--gris);white-space:nowrap}}
.une strong{{font:700 68px/1 Fraunces;color:var(--encre)}}.une b{{color:var(--ocre)}}.une span:last-child{{text-align:right}}
.fil{{position:relative;flex:none;height:10px;background:var(--encre)}}.fil i{{position:absolute;left:0;top:0;bottom:0;background:var(--trait)}}
.tag{{display:flex;align-items:center;gap:32px;font:700 38px/1.2 Archivo;color:var(--ocre)}}.tps{{display:flex;align-items:center;gap:12px;font-weight:600;color:var(--gris)}}
svg{{flex:none}}.tps svg{{width:58px;height:58px;color:var(--encre)}}
h1{{font:800 98px/1.01 Archivo;font-stretch:78%;letter-spacing:-1px;word-spacing:.05em;text-wrap:balance}}.res{{font:450 42px/1.34 Archivo;color:#2f2f2f;text-wrap:pretty}}"""

IMAGE = """body{width:1080px;height:1350px;display:flex;flex-direction:column}.photo{position:relative;flex:1 1 0;min-height:0;overflow:hidden}
.corps{flex:none;padding:32px 64px 0;display:flex;flex-direction:column;gap:18px}.pied{flex:none;margin:28px 64px 0;height:92px;border-top:2px solid var(--fin);display:flex;align-items:center;justify-content:space-between;font:500 28px Archivo;color:var(--gris)}
.pied .fl{width:68px;height:68px;border-radius:50%;background:var(--trait);display:grid;place-items:center}.marge{flex:none;height:64px}
.rep{font:800 176px/1 Archivo;font-stretch:78%;letter-spacing:-5px;color:var(--ocre)}.court h1{font-size:72px}
.fait{display:block;padding:18px 0;border-top:2px solid var(--fin)}.fait:first-child{border-top:0;padding-top:4px}.fait:last-child{padding-bottom:0}
.deces .photo img{filter:grayscale(1) contrast(1.06)}
.sans .corps{flex:1}
.notes{display:flex;border-top:2px solid var(--fin);margin-top:6px}.notes div{flex:1;display:flex;align-items:center;gap:16px;padding-top:20px;font:600 38px Archivo}.notes div+div{border-left:2px solid var(--fin);padding-left:32px}
.notes strong{font:800 88px/1 Archivo;font-stretch:78%}.notes small{font:600 34px Archivo;color:var(--gris)}.notes svg{width:74px;height:74px}"""

FLECHE = '<span class="fl"><svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="M4 12h15M13 6l6 6-6 6"/></svg></span>'

# Le texte se resserre tant que la photo n'a pas sa hauteur minimale ; puis la photo se cale sur le visage ou le sujet, jamais au hasard.
AJUSTER = """() => { const q = s => document.querySelector(s), p = q('.photo'), t = [['h1', 60], ['.res', 39]].map(([s, m]) => [q(s), m]).filter(x => x[0]);
  const taille = x => parseFloat(getComputedStyle(x).fontSize);
  if (p) { const i = q('.photo img'), [, , tete, menton] = i.dataset.foyer.split(',').map(v => v / 100);
    const portrait = tete === undefined ? 0 : (menton - tete) * i.naturalHeight * p.offsetWidth / i.naturalWidth + 16;      // un gros plan demande plus de hauteur, pour garder la tête entière
    const mini = Math.max(+p.dataset.mini, Math.min(portrait, 720)); for (let k = 0; k < 60 && p.offsetHeight < mini; k++) t.forEach(([x, m]) => { if (taille(x) > m) x.style.fontSize = taille(x) - 1 + 'px'; }); }
  document.querySelectorAll('.photo img').forEach(i => { if (!i.naturalWidth) return; const p = i.closest('.photo');
    const [x, y, tete, menton] = i.dataset.foyer.split(',').map(v => v / 100), L = p.offsetWidth, H = p.offsetHeight, w = i.naturalWidth, h = i.naturalHeight, k0 = Math.max(L / w, H / h);
    const k = Math.max(k0, Math.min(k0 * 1.3, .4 * H / (Math.max(1 - y, .01) * h))), cale = (v, n, cadre) => Math.min(0, Math.max(cadre - n * k, v));      // un sujet tout en bas : on agrandit un peu pour le remonter
    let haut = H * .38 - y * h * k;
    if (tete !== undefined) { const a = 8 - tete * h * k, b = H - 8 - menton * h * k; haut = a <= b ? Math.max(a, Math.min(b, haut)) : H / 2 - y * h * k; }      // la tête entière ; un très gros plan : le visage au milieu
    Object.assign(i.style, {width: w * k + 'px', height: h * k + 'px', left: cale(L / 2 - x * w * k, w, L) + 'px', top: cale(haut, h, H) + 'px'}); }); }"""


def image(*, photo: str = "", foyer: tuple = (50, 40), rubrique: str = "", tag: str = "", suite_tag: str = "", titre_html: str = "", resume_html: str = "", reponse: str = "", apres: str = "",
          pied: str = "", suivant: bool = False, avancement: float = 0, mini: int = 520, classe: str = "") -> str:
    """Une image 1080 x 1350 : le bandeau « Scénario », la photo bord à bord, le filet noir, puis l'étiquette, le titre, le texte et le pied.
    La photo prend toute la place que le texte laisse : jamais de vide. `avancement` : la part du carrousel déjà vue, en ocre sur le filet."""
    haut = f'<div class="photo" data-mini="{mini}"><img src="{photo}" data-foyer="{",".join(map(str, foyer))}"></div>' if photo else ""
    corps = (etiquette(tag, suite_tag) + (f"<h1>{titre_html}</h1>" if titre_html else "") + (f'<p class="rep">{e(reponse)}</p>' if reponse else "")
             + (f'<div class="res">{resume_html}</div>' if resume_html else "") + apres)
    return (f'<!doctype html><meta charset="utf-8"><style>{polices()}{BASE}{IMAGE}</style><body class="{classe}{"" if photo else " sans"}">{bandeau(rubrique)}{haut}'
            f'<div class="fil"><i style="width:{avancement * 100:.1f}%"></i></div><div class="corps">{corps}</div>'
            + (f'<div class="pied"><span>{e(pied)}</span>{FLECHE if suivant else ""}</div>' if pied or suivant else '<div class="marge"></div>') + "</body>")
