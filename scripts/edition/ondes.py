"""« 7 jours d'actu » : la note sur 10 de toute l'actualité, de la France et du monde, en trois ondes sur un même graphique, avec un voile
de fils tissés entre la France et le monde (demandes du propriétaire, 24 décembre 2026).

Un seul dessin pour la page Climat (climat_page.py) et pour la dernière image du carrousel météo (generate_meteo_pub.py)."""
from __future__ import annotations

import datetime as dt
import math

import climat

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
COURBES = (("#ffd36b", "Toute l’actu", "Tout"), ("#3987e5", "France", "France"), ("#d95926", "Monde", "Monde"))       # une zone, une couleur, toujours la même


def zones(j: str, histo: dict, par_jour: dict) -> list[dict]:
    """Les notes (× 10, pour un tracé précis) des sept derniers jours : toute l'actualité, la France, le monde. Un jour sans mesure reste vide (None)."""
    fin = dt.date.fromisoformat(j)
    jours = [fin - dt.timedelta(days=n) for n in range(6, -1, -1)]
    general = {d: x["score"] for d, x in (histo.get("jours") or {}).items() if x.get("sur") == 10}
    trois = [("Toute l'actualité", general)] + [(nom, {d: x[cle]["s"] for d, x in par_jour.items() if cle in x})
                                               for nom, cle in (("France", "france"), ("Monde", "international"))]
    return [{"nom": nom, "points": [(JOURS[d.weekday()], mesures.get(d.isoformat())) for d in jours]} for nom, mesures in trois]


def complete(semaine: list | None) -> bool:
    return bool(semaine) and all(sum(g is not None for _, g in z["points"]) >= 4 for z in semaine)


def ondule(valeurs: list[float], pas: int = 24) -> list[float]:
    """Une onde douce qui passe exactement par chaque mesure et n'invente ni creux ni bosse (interpolation cubique monotone)."""
    ecarts = [b - a for a, b in zip(valeurs, valeurs[1:])]
    pentes = [0.0] + [0.0 if a * b <= 0 else 2 * a * b / (a + b) for a, b in zip(ecarts, ecarts[1:])] + [0.0]
    onde = []
    for a, b, p, q in zip(valeurs, valeurs[1:], pentes, pentes[1:]):
        for k in range(pas):
            t = k / pas
            onde.append((2 * t**3 - 3 * t**2 + 1) * a + (t**3 - 2 * t**2 + t) * p + (-2 * t**3 + 3 * t**2) * b + (t**3 - t**2) * q)
    return onde + [valeurs[-1]]


def sans_trou(points: list[tuple]) -> list[float]:
    """Un jour sans mesure prend la valeur du dernier jour connu, le temps du tracé (aucun point n'y est dessiné)."""
    connus = [g for _, g in points if g is not None]
    suite, dernier = [], connus[0]
    for _, g in points:
        dernier = dernier if g is None else g
        suite.append(dernier)
    return suite


def dessin(semaine: list[dict], *, largeur: int = 1080, hauteur: int = 720, gauche: int = 92, pas_jour: int = 136, trait: float = 1.0, texte: float = 1.0,
           fils: int = 72, finesse: int = 24, fond: str = "#0f1623", attributs: str = "") -> str:
    """Le graphique en SVG. `trait` et `texte` grossissent les traits et les lettres (petit écran) ; moins de `fils` et de `finesse` : page plus légère."""
    T, E = (lambda n: f"{n * trait:g}"), (lambda n: round(n * texte))
    mesures = [g for z in semaine for _, g in z["points"] if g is not None]
    bas, haut = min(mesures), max(max(mesures), min(mesures) + 20)
    ensemble = [(g, n) for n, (_, g) in enumerate(semaine[0]["points"]) if g is not None]
    froid, chaud = min(ensemble), max(ensemble)
    plafond, plancher = 26 + E(46), hauteur - E(68) - 56
    x, y = (lambda n: gauche + n * pas_jour), (lambda g: plancher - (g - bas) / (haut - bas) * (plancher - plafond))
    trace = lambda onde: "M" + "L".join(f"{x(k * 6 / (len(onde) - 1)):.1f} {y(g):.1f}" for k, g in enumerate(onde))
    tout, france, monde = (ondule(sans_trou(z["points"])) for z in semaine)
    trame = [ondule(sans_trou(z["points"]), finesse) for z in semaine[1:]]

    rvb = lambda c: [int(c[k:k + 2], 16) for k in (1, 3, 5)]
    voile = ""
    for k in range(fils):                               # chaque fil passe d'une onde à l'autre : le croisement de tous les fils fait l'étoffe
        phase = 2 * math.pi * k / fils
        part = [0.5 + 0.5 * math.sin(phase + 1.15 * math.pi * n / (len(trame[0]) - 1)) for n in range(len(trame[0]))]
        t = 0.5 + 0.5 * math.sin(phase + 0.57 * math.pi)
        teinte = ",".join(str(round(a + (b - a) * t)) for a, b in zip(rvb("#6fb1ff"), rvb("#ff8a5c")))
        voile += f'<path d="{trace([a + (b - a) * q for a, b, q in zip(*trame, part)])}" stroke="rgb({teinte})"/>'
    ondes = "".join(f'<path d="{trace(o)}" stroke="{c}" stroke-width="{T(ep)}"/>' for o, c, ep in ((france, COURBES[1][0], 5), (monde, COURBES[2][0], 5), (tout, COURBES[0][0], 9)))
    # Le repère « 5 » est une bande, de 4,5 à 5,5 : tout point noté 5 est dedans, tout autre point est dehors (25 décembre 2026 : avec une
    # simple ligne, un 5 pouvait se trouver nettement au-dessus ou au-dessous).
    b1, b2 = max(climat.SEUIL_INQUIET, bas), min(climat.SEUIL_RASSURE, haut)
    milieu = (f'<rect x="{x(0) - 14}" y="{y(b2):.0f}" width="{x(6) - x(0) + 28}" height="{y(b1) - y(b2):.0f}" rx="12" fill="#fff" fill-opacity=".09"/>'
              f'<text x="{x(0) - 30}" y="{(y(b1) + y(b2)) / 2 + E(9):.0f}" text-anchor="end" font-size="{E(26)}" fill="#b9c4d4">5</text>') if b2 > b1 else ""
    bouts = sorted([y(o[-1]), nom, c] for o, (c, _, nom) in zip((tout, france, monde), COURBES))
    fins = "".join(f'<circle cx="{x(6)}" cy="{o:.0f}" r="{T(11)}" fill="{c}" stroke="{fond}" stroke-width="{T(4)}"/>' for o, _, c in bouts)
    for a, o in zip(bouts, bouts[1:]):                  # deux noms ne se chevauchent jamais
        o[0] = max(o[0], a[0] + E(38))
    noms = "".join(f'<text x="{x(6) + 24}" y="{o + E(10):.0f}" text-anchor="start" font-size="{E(31)}" font-weight="700">{nom}</text>' for o, nom, _ in bouts)
    # Les extrêmes de la semaine : ceux de l'ensemble (en doré), puis le plus haut et le plus bas des trois ondes.
    tous = [(g, n, c) for z, (c, _, _) in zip(semaine, COURBES) for n, (_, g) in enumerate(z["points"]) if g is not None]
    sommet, creux = max(tous, key=lambda p: (p[0], p[1])), min(tous, key=lambda p: (p[0], -p[1]))
    marques = {}
    for g, n, c, dessus in ((*sommet, True), (*creux, False), (*chaud, COURBES[0][0], True), (*froid, COURBES[0][0], True)):
        if climat.note(g) not in {climat.note(vu) for vu, _ in marques}:          # une même note n'est écrite qu'une fois
            if dessus and g < climat.SEUIL_INQUIET and milieu and y(g) - 26 - E(44) < y(b1):      # un 4 ne s'écrit pas dans la bande du 5
                dessus = False
            marques[(g, n)] = (c, dessus)
    reperes = "".join(f'<circle cx="{x(n)}" cy="{y(g):.0f}" r="{T(10)}" fill="{fond}" stroke="{c}" stroke-width="{T(5)}"/>'
                      + (f'<text x="{x(n) - 22}" y="{y(g) + E(14):.0f}" text-anchor="end"' if n == 0 else f'<text x="{x(n)}" y="{y(g) + (-26 if dessus else 12 + E(44)):.0f}"')
                      + f' font-family="Fraunces,serif" font-size="{E(44 if n else 38)}" font-weight="700" stroke="{fond}" stroke-width="8" paint-order="stroke">{climat.note(g)}</text>'
                      for (g, n), (c, dessus) in marques.items() if n < 6)
    jours = "".join(f'<text x="{x(n)}" y="{hauteur - 20}" font-size="{E(30)}" font-weight="{700 if n == 6 else 500}" fill="{"#fff" if n == 6 else "#b9c4d4"}">{"auj." if n == 6 else jour[:3] + "."}</text>'
                    for n, (jour, _) in enumerate(semaine[0]["points"]))
    return (f'<svg {attributs or f"""width="{largeur}" height="{hauteur}\""""} viewBox="0 0 {largeur} {hauteur}" font-family="Inter,sans-serif" text-anchor="middle" fill="#fff" stroke-linejoin="round" stroke-linecap="round">'
            f'{milieu}<g fill="none"><g stroke-width="{T(1.5)}" stroke-opacity=".55">{voile}</g>{ondes}</g>{reperes}{fins}{noms}{jours}</svg>')
