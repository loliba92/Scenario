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
    # Les ondes suivent la note affichée, pas la mesure exacte (26 décembre 2026 : trois « 4 » se trouvaient à trois hauteurs différentes).
    semaine = [{**z, "points": [(jour, None if g is None else climat.note(g) * 10) for jour, g in z["points"]]} for z in semaine]
    mesures = [g for z in semaine for _, g in z["points"] if g is not None]
    bas, haut = min(mesures), max(max(mesures), min(mesures) + 20)
    plafond, plancher = 26 + E(46), hauteur - E(68) - 56
    x, y = (lambda n: gauche + n * pas_jour), (lambda g: plancher - (g - bas) / (haut - bas) * (plancher - plafond))
    trace = lambda onde, dy=0: "M" + "L".join(f"{x(k * 6 / (len(onde) - 1)):.1f} {y(g) + dy:.1f}" for k, g in enumerate(onde))
    cote = {"France": -8 * trait, "Tout": 0, "Monde": 8 * trait}          # à note égale, les trois ondes se suivent côte à côte, comme un ruban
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
    ondes = "".join(f'<path d="{trace(o, cote[nom])}" stroke="{c}" stroke-width="{T(ep)}"/>' for o, (c, _, nom), ep in ((france, COURBES[1], 6), (monde, COURBES[2], 6), (tout, COURBES[0], 8)))
    niveaux = "".join(f'<path d="M{x(0) - 14} {y(g):.0f}H{x(6) + 14}" stroke="#fff" stroke-opacity=".14" stroke-width="2"/>'
                      f'<text x="{x(0) - 30}" y="{y(g) + E(10):.0f}" text-anchor="end" font-size="{E(30)}" font-weight="600" fill="#b9c4d4">{g // 10}</text>'
                      for g in range(bas, haut + 1, 10))
    bouts = sorted([y(o[-1]) + cote[nom], nom, c] for o, (c, _, nom) in zip((tout, france, monde), COURBES))
    fins = "".join(f'<circle cx="{x(6)}" cy="{o:.0f}" r="{T(9)}" fill="{c}" stroke="{fond}" stroke-width="{T(3)}"/>' for o, _, c in bouts)
    for a, o in zip(bouts, bouts[1:]):                  # deux noms ne se chevauchent jamais
        o[0] = max(o[0], a[0] + E(38))
    if bouts[-1][0] - bouts[0][0] <= 2 * E(38) + 1:      # trois notes égales : les noms se répartissent autour des points
        bouts = [[o - E(38) + 8 * trait, nom, c] for o, nom, c in bouts]
    noms = "".join(f'<text x="{x(6) + 24}" y="{o + E(10):.0f}" text-anchor="start" font-size="{E(31)}" font-weight="700">{nom}</text>' for o, nom, _ in bouts)
    jours = "".join(f'<text x="{x(n)}" y="{hauteur - 20}" font-size="{E(30)}" font-weight="{700 if n == 6 else 500}" fill="{"#fff" if n == 6 else "#b9c4d4"}">{"auj." if n == 6 else jour[:3] + "."}</text>'
                    for n, (jour, _) in enumerate(semaine[0]["points"]))
    return (f'<svg {attributs or f"""width="{largeur}" height="{hauteur}\""""} viewBox="0 0 {largeur} {hauteur}" font-family="Inter,sans-serif" text-anchor="middle" fill="#fff" stroke-linejoin="round" stroke-linecap="round">'
            f'{niveaux}<g fill="none"><g stroke-width="{T(1.5)}" stroke-opacity=".55">{voile}</g>{ondes}</g>{fins}{noms}{jours}</svg>')
