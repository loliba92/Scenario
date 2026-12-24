"""Les cinq pictogrammes de la météo de l'actu, dessinés pour Scénario (demande du propriétaire, 24 décembre 2026 : pas d'émojis sur les images)."""

NUAGE = "M30 76a18 18 0 0 1-2-35.9A24 24 0 0 1 74 36a20 20 0 0 1 2 40z"
SOLEIL = "#ffc83d"


def _rayons(x: int, y: int, r: int) -> str:
    traits = "".join(f'<path d="M{x} {y - r - 7}v-10" transform="rotate({n * 45} {x} {y})"/>' for n in range(8))
    return f'<g stroke="{SOLEIL}" stroke-width="6" stroke-linecap="round">{traits}</g><circle cx="{x}" cy="{y}" r="{r}" fill="{SOLEIL}"/>'


def picto(rang: int, taille: int, nuage: str = "#fff", pluie: str = "#bfe0ff") -> str:
    """Le temps numéro `rang`, dans l'ordre de climat.METEO : 0 tempête, 1 averses, 2 variable, 3 éclaircies, 4 grand soleil."""
    haut = f'<path d="{NUAGE}" fill="{nuage}" transform="translate(0 -14)"/>'
    gouttes = lambda xs: f'<g stroke="{pluie}" stroke-width="6" stroke-linecap="round">' + "".join(f'<path d="M{x} 72l-6 16"/>' for x in xs) + "</g>"
    dessin = (haut + gouttes((30, 80)) + f'<path d="M56 60 42 82h12l-5 18 20-26H56l7-14z" fill="{SOLEIL}"/>',
              haut + gouttes((34, 54, 74)),
              _rayons(70, 34, 15) + f'<path d="{NUAGE}" fill="{nuage}" transform="translate(-4 8)"/>',
              _rayons(58, 42, 20) + f'<path d="{NUAGE}" fill="{nuage}" transform="translate(-6 42) scale(.62)"/>',
              _rayons(50, 50, 24))[rang]
    return f'<svg viewBox="0 0 100 104" width="{taille}" height="{taille}" style="flex:none;display:block" aria-hidden="true">{dessin}</svg>'
