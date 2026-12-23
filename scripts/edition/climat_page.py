#!/usr/bin/env python3
"""Page « Climat des nouvelles » (climat.html) : le score du jour, sa courbe, ce qui pèse, et comment il est calculé.

Générée avec le passage de la page Actualité (même gabarit, mêmes styles). Le bloc lui-même vient de climat.bloc_html.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import re
from pathlib import Path

import actualite as a
import climat
import themes
import reseaux

ROOT = Path(__file__).resolve().parents[2]
SORTIE = ROOT / "climat.html"
URL = "https://lesscenarios.fr/climat.html"
TITRE = "Le climat des nouvelles : prudence ou appétit — Scénario"
DESCRIPTION = ("Un score de 0 à 100 tiré de toutes les actualités du jour : "
               "les nouvelles poussent-elles à la prudence ou à l'appétit pour le risque ? Mis à jour chaque jour.")


def e(x) -> str:
    return html.escape(str(x), quote=True)


def methode() -> str:
    """Méthode, en quatre lignes."""
    n = "\u00a0"
    return (
        '<section class="actu-bloc" id="methode" aria-labelledby="t-me"><div class="wrap">'
        '<h2 class="actu-label" id="t-me">Méthode</h2>'
        '<dl class="cl-met">'
        f'<dt>Périmètre</dt><dd>Les actualités du jour liées aux marchés ou à la géopolitique.</dd>'
        '<dt>Sens</dt><dd>Un modèle de langage classe chaque sujet risk off (0) ou risk on (1).</dd>'
        f'<dt>Poids</dt><dd>Selon le nombre de médias qui le reprennent, plafonné à {climat.PLAFOND_MEDIAS}.</dd>'
        f'<dt>Température</dt><dd>Moyenne pondérée, affichée de −10° à 35°. Risk off sous {climat.temperature(climat.SEUIL_PRUDENCE)}°, risk on au-dessus de {climat.temperature(climat.SEUIL_APPETIT)}°.</dd>'
        '</dl>'
        f'<p class="cl-nb">{e(climat.AVERTISSEMENT)}</p>'
        '</div></section>')


MAX_LUS_VISIBLES = 15       # au-delà, les sujets sont repliés


def actualites_lues(donnees: dict) -> str:
    """Les actualités prises en compte dans le score (celles du jour et des jours précédents de la fenêtre), avec leur sens et leur poids.
    C'est ici, et non sur les cartes de la page Actualité, que s'affichent les étiquettes « risk on » / « risk off »."""
    jours = sorted(donnees.get("jours") or {}, reverse=True)[:climat.FENETRE_JOURS]
    vus, lignes = set(), []
    for j in jours:
        for it in donnees["jours"][j]:
            c = it.get("climat") or {}
            if it["id"] in vus or c.get("sens") not in ("on", "off"):
                continue
            vus.add(it["id"])
            lignes.append((climat.importance(it), it))
    if not lignes:
        return ""
    lignes.sort(key=lambda x: -x[0])
    def li(poids, it):
        return (f'<li class="cl-lu">{a.etiquette_climat(it)}<span class="cl-lu-t">{e(it.get("titre_fr") or it["titre"])}</span>'
                f'<span class="cl-lu-p" title="Poids de 0 à 100 dans le score">{poids}</span></li>')
    items = f'<ul class="cl-lues">{"".join(li(p_, it) for p_, it in lignes[:MAX_LUS_VISIBLES])}</ul>'
    reste = lignes[MAX_LUS_VISIBLES:]
    if reste:
        items += (f'<details class="cl-plus"><summary>Les {len(reste)} autres</summary>'
                  f'<ul class="cl-lues">{"".join(li(p_, it) for p_, it in reste)}</ul></details>')
    return ('<section class="actu-bloc" id="lues" aria-labelledby="t-lu"><div class="wrap">'
            f'<h2 class="actu-label" id="t-lu">Sujets lus<span class="actu-fen"> · {len(lignes)} · aujourd\'hui</span></h2>'
            '<p class="actu-regle">Classés par poids dans le score (0 à 100).</p>'
            f'{items}</div></section>')


MIN_PAR_THEME = 5          # en dessous, le score d'un thème ne voudrait rien dire
MAX_THEMES = 10
MIN_TENDANCE = 4           # sujets au moins de chaque côté pour afficher une tendance
RECENT = 3                 # la tendance compare les RECENT derniers jours aux jours d'avant, dans la fenêtre de 7 jours


def _score(its: list[dict]) -> int | None:
    """Même formule que le score général (moyenne pondérée, « on » = 1, « off » = 0), sans minimum d'actualités."""
    p = [(climat.importance(it), it["climat"]["sens"]) for it in its if (it.get("climat") or {}).get("sens") in ("on", "off")]
    total = sum(x for x, _ in p)
    return round(100 * sum(x for x, s in p if s == "on") / total) if total else None


def scores_par_theme(donnees: dict) -> list[dict]:
    """Le climat de chaque thème sur les 7 derniers jours (même calcul que le score général, sur les seules actualités du thème),
    et sa tendance : les RECENT derniers jours comparés aux précédents. Les thèmes surtout culturels ou sportifs sont laissés de côté.
    Du plus tendu (score le plus bas) au plus détendu."""
    fin = a.date_iso(donnees["genere_le"])
    groupes: dict[str, list[dict]] = {}
    for it in a.la_semaine(donnees):
        if it.get("theme"):
            groupes.setdefault(it["theme"], []).append(it)
    out = []
    for th, its in groupes.items():
        if sum(1 for it in its if it.get("domaine") in a.RUBRIQUES_LEGERES) * 2 > len(its):
            continue
        r = climat.calculer(its)
        if not r or r["nb"] < MIN_PAR_THEME:
            continue
        recents = [it for it in its if (fin - a.date_iso(a.date_de(it, donnees["genere_le"]))).days < RECENT]
        avant = [it for it in its if it not in recents]
        assez = min(len(recents), len(avant)) >= MIN_TENDANCE           # trop peu de sujets d'un côté : pas de tendance (elle serait du bruit)
        s1, s0 = (_score(recents), _score(avant)) if assez else (None, None)
        out.append({"theme": th, "score": r["score"], "nb": r["nb"], "tendance": None if s1 is None or s0 is None else s1 - s0})
    out.sort(key=lambda x: (-x["nb"], x["theme"]))
    out = out[:MAX_THEMES]
    out.sort(key=lambda x: (x["score"], x["theme"]))
    return out


def _barre(score: int) -> str:
    """Barre divergente : part du centre (50, neutre) vers la gauche (risk off) ou la droite (risk on)."""
    ecart = score - 50
    cote = "cl-d-off" if ecart < 0 else "cl-d-on"
    gauche = 50 + min(ecart, 0)
    return (f'<span class="cl-d" aria-hidden="true"><span class="cl-d-m"></span>'
            f'<span class="cl-d-b {cote}" style="left:{gauche}%;width:{abs(ecart)}%"></span></span>')


def _tendance(t: int | None, degres: bool = False) -> str:
    if t is None:
        return '<span class="cl-t cl-t-0" title="Trop peu de sujets pour une tendance">–</span>'
    if abs(t) < 3:
        return '<span class="cl-t cl-t-0">=</span>'
    return f'<span class="cl-t {"cl-t-on" if t > 0 else "cl-t-off"}">{"▲" if t > 0 else "▼"} {f"{climat.ecart_degres(t)}°" if degres else abs(t)}</span>'


def par_theme(donnees: dict) -> str:
    lignes = scores_par_theme(donnees)
    if not lignes:
        return ""
    corps = "".join(
        f'<tr><th scope="row"><a href="dossiers/{e(themes.slug(l["theme"]))}.html">{e(l["theme"])}</a></th>'
        f'<td class="cl-c-b">{_barre(l["score"])}</td><td class="cl-c-n">{climat.temperature(l["score"])}°</td>'
        f'<td class="cl-c-t">{_tendance(l["tendance"], degres=True)}</td><td class="cl-c-s">{l["nb"]}</td></tr>' for l in lignes)
    return ('<section class="actu-bloc" id="themes" aria-labelledby="t-th"><div class="wrap">'
            '<h2 class="actu-label" id="t-th">Par thème<span class="actu-fen"> · 7 jours</span></h2>'
            f'<p class="actu-regle">Classement du plus tendu au plus détendu. Tendance sur {RECENT} jours.</p>'
            '<table class="cl-tab"><thead><tr><th scope="col">Thème</th>'
            '<th scope="col" class="cl-c-b"><span class="cl-ax"><span>◀ Off</span><span>On ▶</span></span></th>'
            '<th scope="col" class="cl-c-n">Temp.</th><th scope="col" class="cl-c-t">Tend.</th><th scope="col" class="cl-c-s">Sujets</th></tr></thead>'
            f'<tbody>{corps}</tbody></table></div></section>')


ACCUEIL_THEMES = 5          # l'accueil ne montre que les thèmes les plus suivis ; le tableau complet est sur climat.html


DOMAINES_METEO = (("france", "France"), ("international", "International"), ("politique-institutions", "Politique"),
                  ("economie-entreprises", "Économie"), ("sciences-environnement", "Sciences"), ("tech-numerique", "Tech"),
                  ("culture-divertissement", "Culture"), ("sport", "Sport"))
AUTRES_AFFICHES = 3          # après France et International : les trois domaines qui pèsent le plus ce jour-là (ils changent d'un jour à l'autre)


def tuiles(jour: dict) -> list[str]:
    """Les domaines montrés pour un jour : France, International, puis les trois autres qui pèsent le plus."""
    autres = [cle for cle, _ in DOMAINES_METEO[2:] if cle in jour]
    return ["france", "international"] + sorted(autres, key=lambda c: -jour[c]["p"])[:AUTRES_AFFICHES]


def _poids(it: dict) -> int:
    """Poids d'une actualité comme dans le score général : importance × force de l'effet (1 à 3)."""
    c = it.get("climat") or {}
    return c.get("importance", climat.importance(it)) * (climat._force(c.get("force")) or 1)


MIN_FRANCE = 3
# Ce qui concerne la France : un mot du titre ou du résumé, ou un sujet de politique / d'économie repris par la seule presse de France.
FRANCE = re.compile(r"\b(?:France|[Ff]rançais(?:e|es)?|Paris(?:ien\w*)?|Macron|Matignon|Élysée|Assemblée nationale|Lecornu|Marseille|Lyon|Toulouse|"
                    r"Nantes|Lille|Bordeaux|Strasbourg|Corse|Bretagne|Mayotte|Guadeloupe|Martinique|Guyane|La Réunion|Nouvelle-Calédonie|SNCF|EDF|"
                    r"Le Pen|Mélenchon|Bardella|LFI|Bercy|[Pp]résidentielle 2027|Glucksmann|Retailleau|Attal|Édouard Philippe|Darmanin|Wauquiez|"
                    r"Ruffin|Zemmour|Bayrou|Hollande|Sarkozy|Lisnard|Barrot|préfecture|préfet)\b")
PRESSE_DE_FRANCE = frozenset(("le monde", "france info", "franceinfo", "libération", "le figaro", "20 minutes", "france culture", "bfm", "bfm tv",
                              "le nouvel obs", "la tribune", "télérama", "l'express", "vie-publique", "challenges", "lcp", "les echos",
                              "ouest-france", "public sénat", "la croix", "le point", "mediapart"))


def concerne_france(it: dict) -> bool:
    if it.get("domaine") in climat.SANS_BANDE:
        return False
    if FRANCE.search(f'{it.get("titre_fr") or it.get("titre") or ""} {it.get("en_clair") or ""}'):
        return True
    medias = [m.split(" — ")[0].strip().lower() for m in it.get("medias") or []]
    return (it.get("domaine") in ("politique-institutions", "economie-entreprises") and bool(medias)
            and all(m in PRESSE_DE_FRANCE for m in medias) and not reseaux.lieu_de(it))


JOURS_DOMAINES = 7          # la frise de la météo par domaine (climat.FENETRE_JOURS vaut 1 : le score général ne lit que le jour)


def donnees_domaines(donnees: dict) -> dict:
    # {jour: {domaine: météo}} sur les 7 derniers jours, avec la formule du score général. Sous MIN_PAR_THEME sujets : pas de météo.
    par_jour = {}
    for it in {it["id"]: it for j in sorted(donnees.get("jours") or {}) for it in donnees["jours"][j]}.values():
        if not it.get("doublon_de") and not it.get("incoherent") and (it.get("climat") or {}).get("sens") in ("on", "off"):
            j = a.date_de(it)
            par_jour.setdefault(j if isinstance(j, str) else j.isoformat(), []).append(it)
    sortie = {}
    for j in sorted(par_jour, reverse=True)[:JOURS_DOMAINES + 1]:      # un jour de plus : la tendance du septième
        jour = {}
        for cle, _ in DOMAINES_METEO:
            if cle == "france":
                its = [it for it in par_jour[j] if concerne_france(it)]
            else:                              # « International » : hors ce qui concerne la France, pour pouvoir comparer
                its = [it for it in par_jour[j] if it.get("domaine") == cle and not (cle == "international" and concerne_france(it))]
            if len(its) < (MIN_PAR_THEME if cle == "international" else MIN_FRANCE):
                continue
            its.sort(key=lambda it: -_poids(it))
            total = sum(map(_poids, its))
            if not total:
                continue
            s = round(100 * sum(_poids(it) for it in its if it["climat"]["sens"] == "on") / total)
            ico, titre, _phrase = climat.meteo(s)
            jour[cle] = {"s": s, "g": climat.temperature(s), "i": ico, "t": titre.replace(" sur l’actualité", ""), "n": len(its), "p": total,
                         **{c: [[it["id"], it.get("titre_court") or it.get("titre_fr") or it["titre"]]
                                for it in its if it["climat"]["sens"] == c][:3] for c in ("off", "on")}}
        if jour:
            sortie[j] = jour
    jours = sorted(sortie, reverse=True)
    for j, veille in zip(jours, jours[1:] + [None]):          # tendance : l'écart en degrés avec la veille, si le domaine y avait une météo
        hier = (dt.date.fromisoformat(j) - dt.timedelta(days=1)).isoformat()
        for cle, x in sortie[j].items():
            avant = sortie.get(hier, {}).get(cle)
            x["v"] = x["g"] - avant["g"] if avant else None
    return {j: sortie[j] for j in jours[:JOURS_DOMAINES]}


CSS_DOMAINES = '''<style>
.md-jours{display:flex;gap:4px;margin:12px 0}.md-jours button{flex:1;min-width:0;background:transparent;border:2px solid rgba(128,128,128,.25);border-radius:12px;color:inherit;padding:6px 0;font:600 .72rem inherit;cursor:pointer}
.md-jours b{display:block;font-size:.95rem}.md-jours button.ici{border-color:var(--gold);color:var(--gold)}
.md-carte{display:grid;grid-template-columns:repeat(6,1fr);gap:10px}.md-tu{grid-column:span 2;min-width:0}.md-tu:nth-child(-n+2){grid-column:span 3}.md-tu:nth-child(3):last-child{grid-column:span 6}.md-tu:nth-child(3):nth-last-child(2),.md-tu:nth-child(4):last-child{grid-column:span 3}@media(min-width:640px){.md-carte{grid-template-columns:none;grid-auto-flow:column;grid-auto-columns:1fr}.md-carte .md-tu{grid-column:auto}}
.md-tu{display:flex;flex-direction:column;text-align:left;border:2px solid transparent;border-radius:18px;padding:14px;color:#efe9dc;background:#2a313c;font:inherit;cursor:pointer}
.md-tu.ici{border-color:var(--gold)}.md-tu strong{font-size:.95rem}.md-ico{font-size:2.6rem;line-height:1.3}.md-deg{font:700 2.4rem "Fraunces",Georgia,serif;line-height:1.1}.md-v{font-size:.75rem;opacity:.8}
.md-tend{font:700 .85rem "JetBrains Mono",monospace;white-space:nowrap}.md-haut{color:#ff6b5b}.md-bas{color:#6f9dff}.md-eg{opacity:.7}
.md-barres{display:flex;gap:3px;align-items:flex-end;height:22px;margin-top:8px}.md-barres i{flex:1;border-radius:2px;background:rgba(255,255,255,.25)}.md-barres i.ici{background:var(--gold)}
.md-detail{margin-top:14px;scroll-margin:80px}.md-detail h3{margin:0 0 8px}.md-detail ul{list-style:none;padding:0;margin:0 0 12px}.md-detail li{padding:9px 0;border-top:1px solid rgba(128,128,128,.25)}
.md-detail a{color:inherit;text-decoration:none}.md-leg{font-weight:700;margin:10px 0 2px}.md-off{color:#6f9dff}.md-on{color:#ff6b5b}
</style>'''

JS_DOMAINES = '''<script>
(function () {
  var src = document.getElementById('md-donnees'); if (!src) return;
  var D = JSON.parse(src.textContent), N = JSON.parse(src.getAttribute('data-domaines')), J = Object.keys(D).sort().reverse(), j = J[0], k = N[0][0];
  function el(t, c, x) { var e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e; }
  function tendance(v) {
    if (v === null || v === undefined) return el('span', 'md-tend md-eg', '–');
    if (!v) return el('span', 'md-tend md-eg', '= stable');
    return el('span', 'md-tend ' + (v > 0 ? 'md-haut' : 'md-bas'), (v > 0 ? '▲ +' : '▼ −') + Math.abs(v) + '°');
  }
  function rendre() {
    var jours = document.getElementById('md-jours'), carte = document.getElementById('md-carte'), det = document.getElementById('md-detail');
    jours.textContent = ''; carte.textContent = ''; det.textContent = '';
    J.forEach(function (d) {
      var b = el('button', d === j ? 'ici' : ''), q = new Date(d + 'T12:00'); b.type = 'button';
      b.appendChild(el('b', '', q.getDate())); b.appendChild(el('span', '', q.toLocaleDateString('fr-FR', { weekday: 'short' })));
      b.onclick = function () { j = d; rendre(); }; jours.appendChild(b);
    });
    var vus = N.slice(0, 2).concat(N.slice(2).filter(function (n) { return D[j][n[0]]; })
      .sort(function (a, b) { return D[j][b[0]].p - D[j][a[0]].p; }).slice(0, 3));      // France, International, puis les trois qui pèsent le plus
    if (!D[j][k] || !vus.some(function (n) { return n[0] === k; })) k = vus.filter(function (n) { return D[j][n[0]]; })[0][0];
    vus.forEach(function (n) {
      var x = D[j][n[0]], b = el('button', 'md-tu' + (n[0] === k ? ' ici' : '')); b.type = 'button'; b.appendChild(el('strong', '', n[1]));
      if (!x) { b.disabled = true; b.appendChild(el('span', 'md-v', 'Trop peu de nouvelles')); carte.appendChild(b); return; }
      b.appendChild(el('span', 'md-ico', x.i)); b.appendChild(el('span', 'md-deg', x.g + '°')); b.appendChild(tendance(x.v)); b.appendChild(el('span', 'md-v', x.t + ' · ' + x.n + ' actus'));
      var g = el('span', 'md-barres');
      J.slice().reverse().forEach(function (d) { var y = D[d][n[0]], i = el('i', d === j ? 'ici' : ''); i.style.height = (y ? Math.max(12, y.s) : 6) + '%'; g.appendChild(i); });
      b.appendChild(g); b.onclick = function () { k = n[0]; rendre(); det.scrollIntoView({ behavior: 'smooth', block: 'nearest' }); }; carte.appendChild(b);
    });
    var x = D[j][k]; if (!x) return;
    var nom = N.filter(function (n) { return n[0] === k; })[0][1];
    det.appendChild(el('h3', '', x.i + ' ' + nom + ' : ' + x.t.toLowerCase() + ', ' + x.g + '°'));
    [['off', '▼ Ce qui inquiète'], ['on', '▲ Ce qui rassure']].forEach(function (c) {
      if (!x[c[0]].length) return;
      det.appendChild(el('p', 'md-leg md-' + c[0], c[1])); var u = el('ul');
      x[c[0]].forEach(function (t) { var l = el('li'), a = el('a', '', t[1]); a.href = 'actualite.html#n-' + t[0]; l.appendChild(a); u.appendChild(l); });
      det.appendChild(u);
    });
  }
  rendre();
})();
</script>'''


def meteo_domaines(donnees: dict) -> str:
    d = donnees_domaines(donnees)
    if not d:
        return ""
    brut = json.dumps(d, ensure_ascii=False).replace("</", "<\\/")
    return (CSS_DOMAINES + '<section class="actu-bloc" id="domaines" aria-labelledby="t-md"><div class="wrap">'
            '<h2 class="actu-label" id="t-md">La météo par domaine</h2>'
            '<p class="actu-regle">Touchez un domaine. Plus il fait froid, plus l’actualité inquiète.</p>'
            '<div class="md-jours" id="md-jours"></div><div class="md-carte" id="md-carte"></div><div class="md-detail" id="md-detail"></div>'
            f'<script type="application/json" id="md-donnees" data-domaines="{e(json.dumps(DOMAINES_METEO, ensure_ascii=False))}">{brut}</script>'
            '</div></section>' + JS_DOMAINES)


def bloc_accueil(donnees: dict, histo: dict | None = None) -> str:
    """Bloc de l'accueil (22 décembre 2026, à la place de « Les thèmes du moment ») : le climat des cinq thèmes qui comptent le plus
    de sujets sur 7 jours, du plus tendu au plus détendu, chaque ligne menant à la page du thème. "" s'il manque de la matière."""
    lignes = scores_par_theme(donnees)
    if len(lignes) < 3:
        return ""
    lignes = sorted(sorted(lignes, key=lambda l: -l["nb"])[:ACCUEIL_THEMES], key=lambda l: (l["score"], l["theme"]))
    d = climat.dernier(histo)
    ensemble = (f'<p class="thh-intro">Ensemble de l’actualité\u00a0: <strong>{e(climat.sens(d[1]["score"]).capitalize())}</strong>, '
                f'{climat.temperature(d[1]["score"])}°. Les thèmes les plus suivis, du plus tendu au plus détendu.</p>') if d else \
               '<p class="thh-intro">Les thèmes les plus suivis, du plus tendu au plus détendu.</p>'
    lis = "".join(
        f'<li><a class="clh-l" href="dossiers/{e(themes.slug(l["theme"]))}.html" '
        f'aria-label="{e(l["theme"])} : {climat.temperature(l["score"])} degrés, {e(climat.sens(l["score"]))}">'
        f'<span class="clh-nom">{e(l["theme"]).replace("-", "\u2011")}</span>{_barre(l["score"])}<span class="clh-n">{climat.temperature(l["score"])}°</span>{_tendance(l["tendance"], degres=True)}</a></li>'
        for l in lignes)
    return (f'{themes.START_ACCUEIL}\n<section class="th-home" id="themes-accueil" aria-labelledby="t-thh"><div class="wrap clh">\n'
            '<h2 class="section-label" id="t-thh">Le climat par thème<span class="thh-sous"> · 7 jours</span></h2>\n' + ensemble +
            '<p class="clh-ax" aria-hidden="true"><span></span><span class="cl-ax"><span>◀ Off</span><span>On ▶</span></span><span>Temp.</span><span>Tend.</span></p>'
            f'<ul class="clh-liste">{lis}</ul>\n'
            '<a class="clh-tout" href="climat.html#themes">Voir tous les thèmes →</a>\n'
            f'<style>{CSS_ACCUEIL}</style>\n</div></section>\n{themes.END_ACCUEIL}')


CSS_ACCUEIL = """
  #themes-accueil .clh{ max-width:760px; }
  .clh-ax, .clh-l{ display:grid; grid-template-columns:minmax(0,1fr) minmax(90px,38%) 3.2rem 3.6rem; align-items:center; column-gap:12px; }
  .clh-ax{ margin:10px 0 4px; font-family:"JetBrains Mono",monospace; font-size:.6rem; letter-spacing:.08em; text-transform:uppercase; color:var(--paper-dim); }
  .clh-ax .cl-ax{ display:flex; justify-content:space-between; } .clh-ax > span:nth-child(3), .clh-ax > span:nth-child(4){ text-align:right; }
  .clh-liste{ list-style:none; margin:0; padding:0; }
  .clh-l{ padding:11px 0; border-top:1px solid var(--hairline,rgba(255,255,255,.08)); text-decoration:none; color:var(--paper); }
  .clh-l:hover .clh-nom, .clh-l:focus-visible .clh-nom{ color:var(--gold); }
  .clh-nom{ font-weight:600; }
  .clh-n{ text-align:right; font-family:"Fraunces",Georgia,serif; font-weight:600; font-variant-numeric:tabular-nums; }
  .clh-l .cl-t{ text-align:right; font-family:"JetBrains Mono",monospace; font-size:.72rem; white-space:nowrap; }
  .clh-tout{ display:inline-block; margin:14px 0 0; font-family:"JetBrains Mono",monospace; font-size:.72rem; letter-spacing:.06em; text-transform:uppercase;
    color:var(--gold); border:1px solid var(--gold); border-radius:999px; padding:9px 16px; text-decoration:none; }
  .clh-tout:hover{ background:color-mix(in srgb,var(--gold) 12%,transparent); }
  @media (max-width:520px){ .clh-ax, .clh-l{ grid-template-columns:minmax(0,1fr) 22% 2.4rem 2.9rem; column-gap:8px; } .clh-nom{ font-size:.9rem; } }
  .cl-d{ position:relative; display:block; height:8px; background:color-mix(in srgb,var(--paper-dim) 12%,transparent); border-radius:2px; }
  .cl-d-m{ position:absolute; left:50%; top:-3px; bottom:-3px; width:1px; background:var(--paper-dim); opacity:.6; }
  .cl-d-b{ position:absolute; top:0; bottom:0; border-radius:2px; }
  .cl-d-off{ background:#5b8fc9; } .cl-d-on{ background:var(--gold); }
  .cl-t-off{ color:#7fa9dc; } .cl-t-on{ color:var(--gold); } .cl-t-0{ color:var(--paper-dim); }
"""


def contenu(donnees: dict, histo: dict | None = None) -> str:
    d = a.date_iso(donnees["genere_le"])
    bloc = climat.bloc_html(histo, prefixe="actualite.html")
    if not bloc:
        bloc = ('<section class="actu-bloc" id="climat"><div class="wrap"><p class="actu-regle">'
                'Pas assez d\'actualités concernées aujourd\'hui pour calculer un score fiable : il revient dès demain.</p></div></section>')
    return ("\n".join([
        '<main id="contenu">',
        '<section class="hero actu-hero"><div class="wrap">',
        '<p class="actu-label">Indicateur</p>',
        "<h1>Le climat des nouvelles</h1>",
        '<p class="actu-sous">L\'humeur de l\'actualité, de −10° (risk off) à 35° (risk on).</p>',
        f'<p class="actu-maj"><time datetime="{e(donnees["genere_le"])}">{e(a.jour_complet(d))}</time></p>',
        '<nav class="actu-som" aria-label="Sur cette page"><a href="#climat">Score ↓</a><a href="#domaines">Domaines ↓</a><a href="#themes">Thèmes ↓</a><a href="#lues">Sujets ↓</a><a href="#methode">Méthode ↓</a></nav>',
        "</div></section>",
        bloc,
        meteo_domaines(donnees),
        par_theme(donnees),
        actualites_lues(donnees),
        methode(),
        "</main>"]))


def json_ld(donnees: dict) -> str:
    data = {"@context": "https://schema.org", "@type": "WebPage", "name": "Le climat des nouvelles", "url": URL, "inLanguage": "fr",
            "description": DESCRIPTION, "dateModified": donnees["genere_le"],
            "isPartOf": {"@type": "WebSite", "name": "Scénario", "url": "https://lesscenarios.fr/"}}
    return '<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False) + "</script>"


CSS_TABLE = """
  .cl-tab{ width:100%; max-width:760px; border-collapse:collapse; font-variant-numeric:tabular-nums; }
  .cl-tab th, .cl-tab td{ padding:9px 0; border-top:1px solid var(--hairline,rgba(255,255,255,.08)); text-align:left; vertical-align:middle; }
  .cl-tab thead th{ border-top:0; padding:0 0 6px; font-family:"JetBrains Mono",monospace; font-size:.6rem; letter-spacing:.08em; text-transform:uppercase; color:var(--paper-dim); font-weight:500; }
  .cl-tab tbody th{ font-weight:600; width:34%; padding-right:12px; }
  .cl-tab tbody th a{ color:var(--paper); text-decoration:none; } .cl-tab tbody th a:hover{ color:var(--gold); }
  .cl-c-b{ width:38%; } .cl-c-n, .cl-c-t, .cl-c-s{ text-align:right !important; white-space:nowrap; }
  .cl-c-n{ width:9%; padding-left:14px !important; font-family:"Fraunces",Georgia,serif; font-weight:600; color:var(--paper); }
  .cl-c-t{ width:10%; padding-left:12px !important; font-family:"JetBrains Mono",monospace; font-size:.72rem; } .cl-c-s{ width:9%; font-family:"JetBrains Mono",monospace; font-size:.72rem; color:var(--paper-dim); }
  .cl-ax{ display:flex; justify-content:space-between; }
  .cl-d{ position:relative; display:block; height:8px; background:color-mix(in srgb,var(--paper-dim) 12%,transparent); border-radius:2px; }
  .cl-d-m{ position:absolute; left:50%; top:-3px; bottom:-3px; width:1px; background:var(--paper-dim); opacity:.6; }
  .cl-d-b{ position:absolute; top:0; bottom:0; border-radius:2px; }
  .cl-d-off{ background:#5b8fc9; } .cl-d-on{ background:var(--gold); }
  .cl-t-off{ color:#7fa9dc; } .cl-t-on{ color:var(--gold); } .cl-t-0{ color:var(--paper-dim); }
  @media (max-width:640px){ .cl-tab tbody th{ width:auto; font-size:.86rem; padding-right:8px; } .cl-c-b{ width:24%; } .cl-c-n{ padding-left:8px !important; } .cl-c-t{ padding-left:6px !important; } .cl-c-s{ display:none; } }
"""

CSS = CSS_TABLE + """
  .cl-plus summary{ cursor:pointer; font-family:"JetBrains Mono",monospace; font-size:.72rem; letter-spacing:.06em; text-transform:uppercase; color:var(--gold); margin:10px 0 4px; }
  .cl-met{ display:grid; grid-template-columns:max-content 1fr; gap:8px 22px; max-width:760px; margin:6px 0 14px; }
  .cl-met dt{ font-family:"JetBrains Mono",monospace; font-size:.68rem; letter-spacing:.08em; text-transform:uppercase; color:var(--paper-dim); padding-top:3px; }
  .cl-met dd{ margin:0; color:var(--paper); }
  @media (max-width:640px){ .cl-met{ grid-template-columns:1fr; gap:2px; } .cl-met dd{ margin-bottom:10px; } }
  .cl-etapes{ margin:6px 0 14px; padding-left:1.2rem; max-width:70ch; }
  .cl-etapes li{ margin:0 0 .7rem; color:var(--paper); line-height:1.55; }
  .cl-nb{ max-width:70ch; color:var(--paper-dim); line-height:1.55; margin:0 0 .8rem; }
  .cl-nb a{ color:var(--gold); }
  .actu-som{ flex-wrap:wrap; overflow:visible; }
  .cl-lues{ list-style:none; margin:0; padding:0; }
  .cl-lu{ display:grid; grid-template-columns:auto minmax(0,1fr) auto; align-items:baseline; gap:4px 12px; padding:8px 0; border-top:1px dotted var(--hairline,rgba(255,255,255,.12)); }
  .cl-lu-t{ color:var(--paper); line-height:1.35; }
  .cl-lu-p{ font-family:"JetBrains Mono",monospace; font-size:.68rem; color:var(--paper-dim); white-space:nowrap; }
  @media (max-width:520px){ .cl-lu{ grid-template-columns:auto minmax(0,1fr); } .cl-lu-p{ grid-column:2; } }
"""


def rendre_page(donnees: dict, histo: dict | None = None) -> str:
    page = a.GABARIT.read_text(encoding="utf-8")
    for cle, val in (("{{TITRE}}", TITRE), ("{{DESCRIPTION}}", DESCRIPTION), ("{{URL}}", URL)):
        page = page.replace(cle, e(val))
    page = page.replace("{{CSS_PAGE}}", a.CSS_PAGE + climat.CSS + CSS).replace("{{JSONLD}}", json_ld(donnees))
    return page.replace("{{CONTENU}}", contenu(donnees, histo))


def maj_sitemap(texte: str, jour: str) -> str:
    """Ajoute climat.html au plan du site ou met sa date à jour."""
    if f"<loc>{URL}</loc>" in texte:
        return re.sub(r"(<loc>" + re.escape(URL) + r"</loc>\s*<lastmod>)[^<]*(</lastmod>)",
                      lambda m: m.group(1) + jour + m.group(2), texte, count=1)
    entree = (f"  <url>\n    <loc>{URL}</loc>\n    <lastmod>{jour}</lastmod>\n    <changefreq>daily</changefreq>\n    <priority>0.5</priority>\n  </url>\n")
    return texte.replace("</urlset>", entree + "</urlset>", 1)


def ecrire(donnees: dict) -> None:
    SORTIE.write_text(rendre_page(donnees), encoding="utf-8")
    if a.SITEMAP.exists():
        a.SITEMAP.write_text(maj_sitemap(a.SITEMAP.read_text(encoding="utf-8"), donnees["genere_le"]), encoding="utf-8")
