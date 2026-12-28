#!/usr/bin/env python3
"""Page « La météo de l'actu » (climat.html) : le score du jour, sa courbe, ce qui pèse, et comment il est calculé.

Générée avec le passage de la page Actualité (cadre commun : page_journal.py ; styles : assets/journal.css).
"""
from __future__ import annotations

import datetime as dt
import html
import json
import re
from pathlib import Path

import actualite as a
import climat
import ondes
import page_journal
import themes
import reseaux
import veille_flux

ROOT = Path(__file__).resolve().parents[2]
SORTIE = ROOT / "climat.html"
URL = "https://lesscenarios.fr/climat.html"
TITRE = "La météo de l'actu : les nouvelles du jour notées sur 10 — Scénario"
DESCRIPTION = ("Une note sur 10 tirée de toutes les actualités du jour, en France et dans le monde : "
               "les nouvelles inquiètent-elles ou rassurent-elles ? Mise à jour chaque jour.")


def e(x) -> str:
    return html.escape(str(x), quote=True)


def methode() -> str:
    """Méthode, en quatre lignes."""
    lignes = (("Nouvelles comptées", "Les actualités des dernières 24 heures, sans la culture ni le sport."),
              ("La note d’une nouvelle", "1\u00a0: très inquiétante. 3\u00a0: inquiétante. 5\u00a0: neutre ou mitigée. 7\u00a0: rassurante. 9\u00a0: très rassurante."),
              ("La note d’un jour", f"La moyenne de ses nouvelles. Les plus reprises par les médias comptent davantage (jusqu’à {climat.PLAFOND_MEDIAS} médias)."),
              ("Quand il y en a trop peu", f"Moins de {MIN_PAR_THEME} nouvelles\u00a0: pas de note. Moins d’un point d’écart avec la veille\u00a0: aucune tendance."))
    return ('<section id="methode" aria-labelledby="t-me"><h2 class="fl-jour" id="t-me">Méthode</h2><dl class="cl-met">'
            + "".join(f"<div><dt>{q}</dt><dd>{r}</dd></div>" for q, r in lignes) + f'</dl></section>')


MIN_PAR_THEME = 5          # en dessous, le score d'un thème ne voudrait rien dire
MAX_THEMES = 10
MIN_24H = 5                # sous ce nombre d'actualités en 24 heures, un thème garde sa note sur 7 jours, et le dit


_CACHE: dict[int, tuple] = {}


def _semaine_et_scores(donnees: dict) -> tuple[list[dict], list[dict]]:
    """La semaine et les scores des thèmes, calculés une seule fois par jeu de données (le dédoublonnage de la semaine est long)."""
    garde = _CACHE.get(id(donnees))
    if not garde or garde[0] is not donnees:
        garde = _CACHE[id(donnees)] = (donnees, a.la_semaine(donnees), scores_par_theme(donnees))
    return garde[1], garde[2]


def _sensees(its: list[dict]) -> list[dict]:
    return [it for it in its if (it.get("climat") or {}).get("sens") in ("on", "off")]


def _par_jour(donnees: dict) -> dict[str, list[dict]]:
    """Les actualités classées « on » ou « off », une seule fois chacune, rangées par jour."""
    out: dict[str, list[dict]] = {}
    for it in {x["id"]: x for j in sorted(donnees.get("jours") or {}) for x in donnees["jours"][j]}.values():
        if not it.get("doublon_de") and not it.get("incoherent") and (it.get("climat") or {}).get("sens") in ("on", "off"):
            out.setdefault(str(a.date_de(it, donnees["genere_le"]))[:10], []).append(it)
    return out


def _score_du_jour(par_jour: dict, j: str, lib: str) -> int | None:
    """La barre d'un jour passé : le thème ce jour-là (au moins trois actualités)."""
    du_theme = [it for it in par_jour.get(j, []) if it.get("theme") == lib and it.get("domaine") not in climat.SANS_BANDE]
    return climat.moyenne(du_theme) if len(du_theme) >= 3 else None


def note_theme(donnees: dict, lib: str, score7: int) -> dict:
    """LA note d'un thème, la même sur l'accueil, la page Climat et le dossier (audit du 24 décembre 2026) : les 24 dernières heures ;
    sinon `score7`, annoncé comme tel. La tendance est l'écart avec la barre d'hier : ce que le lecteur voit."""
    jour = _sensees(climat.dernieres_24h(donnees))
    ici = [it for it in jour if it.get("theme") == lib and it.get("domaine") not in climat.SANS_BANDE]
    s = climat.moyenne(ici)
    if len(ici) < MIN_24H or s is None:
        return {"score": score7, "tendance": None, "fenetre": "7j", "n24": len(ici)}
    hier = (dt.date.fromisoformat(donnees["genere_le"]) - dt.timedelta(days=1)).isoformat()
    avant = _score_du_jour(_par_jour(donnees), hier, lib)
    return {"score": s, "tendance": climat.ecart_net(s, avant), "fenetre": "24h", "n24": len(ici)}


def scores_par_theme(donnees: dict) -> list[dict]:
    """Les thèmes les plus suivis des 7 derniers jours, chacun avec sa note (voir note_theme). Les thèmes surtout
    culturels ou sportifs sont laissés de côté. Du plus tendu (score le plus bas) au plus détendu."""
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
        out.append({"theme": th, "nb": r["nb"], **note_theme(donnees, th, r["score"])})
    out.sort(key=lambda x: (-x["nb"], x["theme"]))
    out = out[:MAX_THEMES]
    out.sort(key=lambda x: (x["score"], x["theme"]))
    return out


MIN_METEO_THEME = 3        # en dessous, un thème n'a pas de météo


def bloc_meteo_theme(donnees: dict, lib: str) -> str:
    """La météo d'un dossier : le temps, la note et les sept derniers jours. "" s'il manque de la matière."""
    semaine, _ = _semaine_et_scores(donnees)
    its = [it for it in semaine if it.get("theme") == lib and (it.get("climat") or {}).get("sens") in ("on", "off")]
    r = climat.calculer(its) if its else None
    if not r or r["nb"] < MIN_METEO_THEME:
        return ""
    m = note_theme(donnees, lib, r["score"])
    par_jour = _par_jour(donnees)
    fin = dt.date.fromisoformat(donnees["genere_le"])
    cases = []
    for recul in range(6, -1, -1):          # sept jours, tous présents : un jour sans mesure montre un tiret
        j = fin - dt.timedelta(days=recul)
        v = (m["score"] if m["fenetre"] == "24h" else None) if recul == 0 else _score_du_jour(par_jour, j.isoformat(), lib)
        dessin = "" if v is None else f'<span class="mh-i" aria-hidden="true">{dessin_temps(climat.meteo(v)[0])}</span>'
        cases.append(f'<li><span>{ondes.JOURS[j.weekday()][:3]}. {j.day}</span>{dessin}<b>{climat.note(v)}</b></li>')
    ico, titre, _ = climat.meteo(m["score"])
    quand = f'{m["n24"]} nouvelles en 24 heures' if m["fenetre"] == "24h" else "note des sept derniers jours"
    return (f'<p class="md-gen"><span aria-hidden="true">{dessin_temps(ico)}</span><b>{climat.note_html(m["score"])}</b><span>{e(titre)}<small>{quand}</small></span></p>'
            f'<ol class="dos-sem" aria-label="Note sur 10, jour par jour">{"".join(cases)}</ol>')


def _tous_les_dossiers(deja: list[str]) -> str:
    """Des liens vers les autres pages de thème : sans eux, Google les trouve mal (demande de référencement, 23 décembre 2026)."""
    montres = {themes.slug(t) for t in deja}
    liens = []
    for f in sorted((a.ROOT / "dossiers").glob("*.html")):
        if f.stem not in montres:
            m = re.search(r"<h1[^>]*>(.*?)</h1>", f.read_text(encoding="utf-8"), re.S)
            liens.append(f'<li><a href="dossiers/{e(f.name)}">{m.group(1) if m else e(f.stem)}</a></li>')
    return f'<h3 class="th-tous-t">Les autres dossiers</h3><ul class="th-tous">{"".join(liens)}</ul>' if liens else ""


def par_theme(donnees: dict) -> str:
    lignes = scores_par_theme(donnees)
    if not lignes:
        return ""
    rangs = []
    for l in lignes:
        ico, titre, _ = climat.meteo(l["score"])
        dedans = (f'<strong>{e(l["theme"])}<small>{l["n24"] if l["fenetre"] == "24h" else l["nb"]} nouvelles{"" if l["fenetre"] == "24h" else " en 7\u00a0jours"}</small></strong>'
                  f'<span class="mh-i" aria-hidden="true">{dessin_temps(ico)}</span><em>{e(titre)}</em><b>{climat.note_html(l["score"])}</b>')
        chemin = f'dossiers/{themes.slug(l["theme"])}.html'
        rangs.append(f'<li><a class="mh-t" href="{e(chemin)}">{dedans}</a></li>' if (a.ROOT / chemin).exists()
                     else f'<li><span class="mh-t">{dedans}</span></li>')
    return ('<section id="themes" aria-labelledby="t-th"><h2 class="fl-jour" id="t-th">Par dossier</h2>'
            f'<ul class="mh-l th-l">{"".join(rangs)}</ul>{_tous_les_dossiers([l["theme"] for l in lignes])}</section>')


MIN_TUILES = 3              # l'accueil ne montre la météo qu'à partir de trois domaines


DOMAINES_METEO = (("france", "France"), ("international", "Monde"), ("politique-institutions", "Politique"),
                  ("economie-entreprises", "Économie"), ("societe", "Société"), ("sciences-environnement", "Sciences"), ("tech-numerique", "Tech"),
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


# Ce qui concerne la France : un mot du titre ou du résumé, ou un sujet de politique / d'économie repris par la seule presse de France.
FRANCE = veille_flux.PARLE_DE_FRANCE          # même définition que la sélection des sujets (places réservées à la France)
PRESSE_DE_FRANCE = frozenset(("le monde", "france info", "franceinfo", "libération", "le figaro", "20 minutes", "france culture", "bfm", "bfm tv",
                              "le nouvel obs", "la tribune", "télérama", "l'express", "vie-publique", "challenges", "lcp", "les echos",
                              "ouest-france", "public sénat", "la croix", "le point", "mediapart"))


def concerne_france(it: dict) -> bool:
    """Une nouvelle de la zone France, hors culture et sport (qui ne comptent pas dans la météo)."""
    return it.get("domaine") not in climat.SANS_BANDE and a.zone_de(it) == "france"


def parle_de_france(it: dict) -> bool:
    """Sans zone lue par le modèle : les mots du titre et du résumé, à défaut les médias."""
    if FRANCE.search(f'{it.get("titre_fr") or it.get("titre") or ""} {it.get("en_clair") or ""}'):
        return True
    if reseaux.lieu_de(it):
        return False
    # Un fait divers ou une décision de Paris ne disent pas toujours « France » (25 décembre 2026 : Pantin, le paiement des contraventions).
    # La rubrique « politique et institutions » est celle de la vie publique française : trois médias de France suffisent, même si la presse étrangère en parle.
    medias = {m.split(" — ")[0].strip().lower() for m in it.get("medias") or []}
    de_france = medias & PRESSE_DE_FRANCE
    return (it.get("domaine") in ("politique-institutions", "economie-entreprises") and bool(medias) and de_france == medias
            or it.get("domaine") == "politique-institutions" and len(de_france) >= 3)


JOURS_DOMAINES = 7          # la frise de la météo par domaine (climat.FENETRE_JOURS vaut 1 : le score général ne lit que le jour)


def _du_domaine(its: list[dict], cle: str) -> list[dict]:
    """Les nouvelles d'une zone (France, Monde) ou d'un domaine. Chacune compte une fois dans sa zone et une fois dans son domaine."""
    if cle in a.ZONES:
        return [it for it in climat.pesees_de(its) if a.zone_de(it) == cle]
    return [it for it in its if it.get("domaine") == cle]


def _assez(its: list[dict]) -> bool:
    return len(its) >= MIN_PAR_THEME and climat.moyenne(its) is not None


def donnees_domaines(donnees: dict, nouvelles: int = 3) -> dict:
    # {jour: {domaine: météo}} sur les 7 derniers jours, avec la formule du score général. Sous MIN_PAR_THEME sujets : pas de météo.
    par_jour = {}
    for it in {it["id"]: it for j in sorted(donnees.get("jours") or {}) for it in donnees["jours"][j]}.values():
        if not it.get("doublon_de") and not it.get("incoherent") and (it.get("climat") or {}).get("sens") in ("on", "off"):
            j = a.date_de(it)
            par_jour.setdefault(j if isinstance(j, str) else j.isoformat(), []).append(it)
    recentes = [it for it in climat.dernieres_24h(donnees) if (it.get("climat") or {}).get("sens") in ("on", "off")]
    if recentes:                                 # aujourd'hui : les 24 dernières heures, comme la température générale
        par_jour[donnees["genere_le"]] = recentes
    sortie = {}
    for j in sorted(par_jour, reverse=True)[:JOURS_DOMAINES + 1]:      # un jour de plus : la tendance du septième
        jour = {}
        for cle, _ in DOMAINES_METEO:
            # France et Monde se partagent exactement les nouvelles de la note générale, qui tombe donc toujours entre les deux
            # (27 décembre 2026 : France 5, Monde 5, mais 4 pour l'ensemble).
            its = _du_domaine(climat._fenetre(donnees, j) if cle in a.ZONES else par_jour[j], cle)
            if not _assez(its):
                continue
            its.sort(key=lambda it: -_poids(it))
            s = climat.moyenne(its)
            ico, titre, _phrase = climat.meteo(s)
            jour[cle] = {"s": s, "g": climat.note(s), "i": ico, "t": titre, "n": len(its), "p": sum(map(_poids, its)),
                         **{c: [[it["id"], climat.titre_lisible(it)]
                                for it in its if climat.cote_de(it) == c][:nouvelles] for c in ("off", "on")}}
        if jour:
            sortie[j] = jour
    jours = sorted(sortie, reverse=True)
    for j, veille in zip(jours, jours[1:] + [None]):          # tendance : l'écart net avec la veille, si le domaine y avait une météo
        hier = (dt.date.fromisoformat(j) - dt.timedelta(days=1)).isoformat()
        for cle, x in sortie[j].items():
            avant = sortie.get(hier, {}).get(cle)
            x["v"] = climat.ecart_net(x["s"], avant["s"] if avant else None)
    return {j: sortie[j] for j in jours[:JOURS_DOMAINES]}


JS_DOMAINES = '''<script>
(function () {
  var src = document.getElementById('md-donnees'); if (!src) return;
  var D = JSON.parse(src.textContent), N = JSON.parse(src.getAttribute('data-domaines')), J = Object.keys(D).sort().reverse(), j = J[0], q0 = /[?&]domaine=([a-z-]+)/.exec(location.search), k = q0 && D[J[0]][q0[1]] ? q0[1] : null, niv = null;   // lien direct depuis l'accueil ; sinon aucun domaine ouvert
  var TEMPS = __TEMPS__;
  function el(t, c, x) { var e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e; }
  function icone(b, i) { b.innerHTML = '<svg viewBox="0 0 24 24" focusable="false">' + TEMPS[i] + '</svg>'; return b; }          // comme dessin_temps
  function note(b, n) { b.textContent = n; b.insertAdjacentHTML('beforeend', '__SUR_10__'); return b; }
  function tendance(v) {
    if (!v) return document.createDocumentFragment();            // moins d'un point d'écart : rien à conclure
    return el('small', '', (v > 0 ? '+' : '−') + Math.abs(v) + ' depuis hier');
  }
  // L'histogramme du jour : une colonne par temps (notes 1, 3, 5, 7 et 9), un trait ondulé par nouvelle.
  function relief(G) {
    var s = document.getElementById('md-relief'), T = (G && G.n) || []; s.style.display = T.length ? '' : 'none'; if (!T.length) return;
    var L = s.parentNode.clientWidth, petit = L < 500, H = petit ? 210 : 270, bas = H - 36, h = '';
    var pas = Math.min((bas - 40) / Math.max.apply(null, T), petit ? 7 : 9), larg = L / 5 * (petit ? .74 : .62), amp = petit ? 2.5 : 5;
    T.forEach(function (v, q) {
      var cx = L * (q + .5) / 5, x0 = cx - larg / 2, r = function (a) { return Math.round(a * 10) / 10; };
      h += '<g class="md-col" data-q="' + q + '"' + (v ? ' role="button" tabindex="0" aria-label="' + v + (v > 1 ? ' nouvelles, ' : ' nouvelle, ') + document.querySelectorAll('#md-ech li b')[q].textContent.toLowerCase() + '"' : '') + '><rect x="' + r(L * q / 5) + '" y="0" width="' + r(L / 5) + '" height="' + bas + '" fill="transparent"/>';
      for (var k = 0; k < v; k++) {
        var y = bas - k * pas, haut = k === v - 1;
        h += '<path class="md-t md-q' + q + '" style="animation-delay:' + k * 12 + 'ms" d="M' + r(x0) + ' ' + r(y) + 'c' + [r(larg / 3), -amp * 2, r(larg * 2 / 3), amp * 2, r(larg), 0].join(' ') + '" stroke-width="' + (haut ? 3 : 1.4) + '" opacity="' + (haut ? 1 : (.45 + .4 * k / v).toFixed(2)) + '"/>';
      }
      h += '<text x="' + r(cx) + '" y="' + r(bas - Math.max(v - 1, 0) * pas - 13) + '" class="md-rn">' + v + '</text></g>';
    });
    for (var n = 1; n <= 10; n++) h += '<text x="' + n * L / 10 + '" y="' + (H - 8) + '" class="md-rx' + (n === G.g ? ' ici' : '') + '"' + (n === 10 ? ' style="text-anchor:end"' : '') + '>' + n + '</text>';
    s.setAttribute('viewBox', '0 0 ' + L + ' ' + H); s.style.height = H + 'px'; s.innerHTML = h;
    s.setAttribute('aria-label', 'Nombre de nouvelles par niveau : ' + T.map(function (v, q) { return v + ' à ' + (2 * q + 1) + ' sur 10'; }).join(', '));
  }
  // Sous l'histogramme : les nouvelles de la colonne touchée ; sinon les trois qui pèsent le plus sur la note.
  function lister(G) {
    var r = document.getElementById('md-raisons'), t = document.getElementById('md-liste-t'), cases = document.querySelectorAll('#md-ech li'), c = niv === null ? null : cases[niv]; r.textContent = '';
    var L = !G ? [] : c ? G.l[niv].map(function (n) { return [n[0], n[1], c.getAttribute('data-i'), c.querySelector('b').textContent]; }) : G.f;
    t.textContent = !L.length ? '' : c ? c.querySelector('b').textContent + ' : ' + L.length + (L.length > 1 ? ' nouvelles' : ' nouvelle') : 'Les plus marquantes';
    L.forEach(function (f, q) {
      var l = el('li', 'cl-f'), s = icone(el('span', 'mh-i'), f[2]), a = el('a', '', f[1]);
      s.setAttribute('role', 'img'); s.setAttribute('aria-label', f[3]); l.hidden = q >= 6;
      if (f[0]) a.href = 'actualite.html#n-' + f[0]; l.appendChild(s); l.appendChild(a); r.appendChild(l);
    });
    if (L.length > 6) {
      var p = el('li', ''), b = el('button', 'fl-suite', 'Voir les ' + L.length + ' nouvelles'); b.type = 'button'; p.appendChild(b); r.appendChild(p);
      b.onclick = function () { p.remove(); Array.prototype.forEach.call(r.children, function (l) { l.hidden = false; }); };
    }
    Array.prototype.forEach.call(document.querySelectorAll('.md-col'), function (g, q) { g.style.opacity = c && q !== niv ? .3 : 1; g.setAttribute('aria-pressed', q === niv); });
    Array.prototype.forEach.call(cases, function (l, q) { l.classList.toggle('choisi', q === niv); });
  }
  function choisir(q) {
    var G = JSON.parse(src.getAttribute('data-general') || '{}')[j]; if (!G || !G.n[q]) return;
    niv = niv === q ? null : q; lister(G);
  }
  Array.prototype.forEach.call(document.querySelectorAll('#md-ech li'), function (l, q) { l.onclick = function () { choisir(q); }; });
  document.getElementById('md-relief').addEventListener('click', function (ev) {
    var c = this.getBoundingClientRect(); choisir(Math.min(4, Math.max(0, Math.floor((ev.clientX - c.left) / c.width * 5))));
  });
  document.getElementById('md-relief').addEventListener('keydown', function (ev) {
    var g = ev.target.closest('.md-col'); if (g && (ev.key === 'Enter' || ev.key === ' ')) { ev.preventDefault(); choisir(+g.getAttribute('data-q')); }
  });
  function rendre() {
    var jours = document.getElementById('md-jours'), carte = document.getElementById('md-carte');
    jours.textContent = ''; carte.textContent = '';
    var G = JSON.parse(src.getAttribute('data-general') || '{}')[j], gen = document.getElementById('md-gen'), titre = document.getElementById('t-md');
    titre.textContent = j === J[0] ? 'Aujourd’hui' : new Date(j + 'T12:00').toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' }).replace(/^./, function (c) { return c.toUpperCase(); });
    gen.textContent = ''; gen.hidden = !G;
    if (G) {
      var ic = icone(el('span', ''), G.i); ic.setAttribute('aria-hidden', 'true'); gen.appendChild(ic); gen.appendChild(note(el('b', ''), G.g));
      var d2 = el('span', '', G.t); d2.appendChild(el('small', '', G.p)); d2.appendChild(tendance(G.v)); gen.appendChild(d2);
    }
    if (!G || niv !== null && !G.n[niv]) niv = null;
    Array.prototype.forEach.call(document.querySelectorAll('#md-ech li'), function (c) { c.className = G && c.getAttribute('data-i') === G.i ? 'ici' : ''; });
    relief(G); lister(G);
    J.slice().reverse().forEach(function (d) {
      var b = el('button', d === j ? 'ici' : ''), q = new Date(d + 'T12:00'); b.type = 'button'; b.setAttribute('aria-pressed', d === j);
      b.appendChild(el('span', '', q.toLocaleDateString('fr-FR', { weekday: 'short' }))); b.appendChild(el('b', '', q.getDate()));
      b.onclick = function () { j = d; rendre(); }; jours.appendChild(b);
    });
    var vus = N.slice(0, 2).concat(N.slice(2).filter(function (n) { return D[j][n[0]]; })
      .sort(function (a, b) { return D[j][b[0]].p - D[j][a[0]].p; }).slice(0, 3));      // France, Monde, puis les trois qui pèsent le plus
    if (!D[j][k] || !vus.some(function (n) { return n[0] === k; })) k = null;
    vus.forEach(function (n) {
      var x = D[j][n[0]], l = el('li'), b = el('button', 'mh-t'), s = el('strong', '', n[1]); b.type = 'button'; l.appendChild(b); carte.appendChild(l); b.appendChild(s);
      if (!x) { b.disabled = true; s.appendChild(el('small', '', 'Trop peu de nouvelles')); return; }
      var ouvert = n[0] === k; b.setAttribute('aria-expanded', ouvert); s.appendChild(el('small', '', x.n + ' nouvelles' + (x.v ? ', ' + (x.v > 0 ? '+' : '−') + Math.abs(x.v) : '')));
      var i = icone(el('span', 'mh-i'), x.i); i.setAttribute('aria-hidden', 'true'); b.appendChild(i); b.appendChild(el('em', '', x.t)); b.appendChild(note(el('b', ''), x.g)); b.appendChild(el('span', 'fl-ch'));
      b.onclick = function () { k = ouvert ? null : n[0]; rendre(); var c = carte.children[vus.indexOf(n)].firstChild; c.focus({ preventScroll: true }); if (k) c.parentNode.scrollIntoView({ behavior: 'smooth', block: 'nearest' }); };
      if (!ouvert) return;
      var det = el('div', 'md-detail');
      [['off', 'Ce qui inquiète'], ['on', 'Ce qui rassure']].forEach(function (c) {
        if (!x[c[0]].length) return;
        det.appendChild(el('p', 'fl-tag', c[1])); var u = el('ul');
        x[c[0]].forEach(function (t) { var li = el('li'), a = el('a', '', t[1]); a.href = 'actualite.html#n-' + t[0]; li.appendChild(a); u.appendChild(li); });
        det.appendChild(u);
      });
      l.appendChild(det);
    });
  }
  var lien = k; if (!k && innerWidth >= 800) k = 'france';          // sur ordinateur, un domaine ouvert remplit la colonne de droite
  rendre();
  if (lien) document.getElementById('domaines').scrollIntoView();          // venu d'un domaine de l'accueil : on arrive sur sa carte
  var large = innerWidth; addEventListener('resize', function () { if (innerWidth !== large) { large = innerWidth; rendre(); } });
})();
</script>'''.replace("__SUR_10__", climat.SUR_10)      # les dessins (TEMPS) sont ajoutés par meteo_domaines()


def generales(histo: dict | None, jours: list[str], donnees: dict | None = None) -> dict:
    """La note de toute l'actualité pour chaque jour de la frise : elle suit le jour choisi (signalé par le propriétaire, 23 décembre 2026)."""
    garde = (histo or climat.charger()).get("jours") or {}
    par_id = {it["id"]: it for items in (donnees or {}).get("jours", {}).values() for it in items}
    temps = lambda f: climat.meteo((climat.note_montree(par_id.get(f["id"]) or {}, f["sens"]) or 5) * 10)[:2]      # l'icône et le mot de la nouvelle
    fil = set(re.findall(r'id="n-([^"]+)"', a.SORTIE.read_text(encoding="utf-8"))) if a.SORTIE.exists() else set()
    out = {}
    for j in jours:
        x = garde.get(j) or {}
        if x.get("score") is None:
            continue
        niveaux = climat.par_niveau(donnees, j) if j in (donnees or {}).get("jours", {}) else []
        ico, titre, _ = climat.meteo(x["score"])
        var = x.get("variation")
        out[j] = {"g": climat.note(x["score"]), "i": ico, "t": titre, "p": climat.raison(x), "n": [len(n) for n in niveaux], "l": [[[i if i in fil else "", t] for i, t in n] for n in niveaux],      # sortie du fil : titre sans lien
                  "f": [[f["id"], f["titre"], *temps(f)] for f in x.get("facteurs", []) if f["sens"] in ("off", "on")], "v": climat.ecart_net(x["score"], None if var is None else x["score"] - var)}
    return out


ECHELLE = tuple(zip((m[2] for m in climat.METEO), ("0 à 2", "3 et 4", "5", "6 et 7", "8 à 10")))         # le mot de chaque temps et ses notes


def echelle() -> str:
    """L'axe de l'histogramme : ce que disent le temps et la note. La case du jour est soulignée par rendre() du script de la page."""
    cases = "".join(f'<li data-i="{m[1]}"><span class="mh-i" aria-hidden="true">{dessin_temps(m[1])}</span><b>{nom}</b></li>' for m, (nom, _) in zip(climat.METEO, ECHELLE))
    return f'<svg class="md-relief" id="md-relief" role="group"></svg><ol class="md-ech" id="md-ech">{cases}</ol>'


def meteo_domaines(donnees: dict, histo: dict | None = None) -> str:
    """Les sept jours en tête, la note et l'histogramme du jour choisi, puis les domaines, qui s'ouvrent au toucher."""
    d = donnees_domaines(donnees)
    if not d:
        return ""
    brut = json.dumps(d, ensure_ascii=False).replace("</", "<\\/")
    return ('<div class="wrap" id="meteo-jour"><div class="md-jours" id="md-jours"></div><div class="fil-z">'
            '<section class="md-g" aria-labelledby="t-md"><h2 class="fl-jour" id="t-md">Aujourd’hui</h2><p class="md-gen" id="md-gen"></p>'
            + echelle() +
            '<p class="md-regle">Un trait, une nouvelle. Touchez une colonne pour voir ses nouvelles.</p>'
            '<div id="md-liste" aria-live="polite"><h3 id="md-liste-t"></h3><ul class="md-raisons" id="md-raisons"></ul></div></section>'
            '<section class="cote" id="domaines" aria-labelledby="t-do"><h2 id="t-do">Par domaine</h2><ul class="mh-l md-l" id="md-carte"></ul></section></div>'
            f'<script type="application/json" id="md-donnees" data-domaines="{e(json.dumps(DOMAINES_METEO, ensure_ascii=False))}" '
            f'data-general="{e(json.dumps(generales(histo, list(d), donnees), ensure_ascii=False))}">{brut}</script>'
            '</div>' + JS_DOMAINES.replace("__TEMPS__", json.dumps(TEMPS, ensure_ascii=False).replace("</", "<\\/")))


# Les cinq temps dessinés d'un même trait, pour les pages « journal » : la couleur du texte et l'ocre (assets/journal.css), en clair comme en sombre.
_NUAGE = '<path d="M7 15.5a4.2 4.2 0 0 1 .5-8.3A5.6 5.6 0 0 1 18.2 8.8 3.4 3.4 0 0 1 17.7 15.5z" fill="currentColor"/>'


def _soleil(x: float, y: float, r: float, angles, long: float = 2.4) -> str:
    rayons = "".join(f'<path d="M{x} {y - r - 1.8:.1f}v-{long}" transform="rotate({g} {x} {y})"/>' for g in angles)
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="var(--trait)"/><g stroke="var(--trait)" stroke-width="1.8" stroke-linecap="round">{rayons}</g>'


_TRAITS = '<g stroke="currentColor" stroke-width="1.7" stroke-linecap="round">{}</g>'
TEMPS = {"⛈️": _NUAGE + '<path d="M13 14l-4 5h3l-1.5 4 4.5-6h-3l1.5-3z" fill="var(--trait)"/>',
         "🌧️": _NUAGE + _TRAITS.format('<path d="M8 17.5l-1.5 4M12.5 17.5l-1.5 4M17 17.5l-1.5 4"/>'),
         "⛅": _soleil(16.5, 8, 4, (0, 45, 90), 2) + f'<g transform="translate(-1 4)">{_NUAGE}</g>',
         "🌤️": _soleil(12, 11, 4.6, (-90, -45, 0, 45, 90)) + _TRAITS.format('<path d="M4 17h16M7 21h10"/>'),
         "☀️": _soleil(12, 12, 5, range(0, 360, 45))}


def dessin_temps(ico: str) -> str:
    return f'<svg viewBox="0 0 24 24" focusable="false">{TEMPS[ico]}</svg>'


def bloc_accueil(donnees: dict, histo: dict | None = None) -> str:
    """Bloc de l'accueil (24 décembre 2026, à la place du climat par thème) : « La météo de l'actu », la note générale et
    une ligne par domaine (France, Monde, puis les trois qui pèsent le plus). "" sous MIN_TUILES domaines."""
    jours = donnees_domaines(donnees)
    if not jours:
        return ""
    jour = jours[max(jours)]
    noms = dict(DOMAINES_METEO)
    cles = [c for c in tuiles(jour) if c in jour]
    if len(cles) < MIN_TUILES:
        return ""
    d = climat.dernier(histo)
    general = ""
    if d:
        titre = climat.meteo(d[1]["score"])[1]
        nb = d[1].get("nb")
        general = (f'<p class="mh-gen">{e(titre)}, <b>{climat.note_html(d[1]["score"])}</b>'
                   + (f' · {e(climat.raison(d[1]))} aujourd’hui' if nb else "") + "</p>\n")
    mots = {ico: mot for _, ico, mot, _ in climat.METEO}

    def ligne(c: str) -> str:
        x = jour[c]
        return (f'<li><a class="mh-t" href="climat.html?domaine={c}#domaines"><strong>{e(noms[c])}</strong>'
                f'<span class="mh-i" aria-hidden="true" data-temps="{x["i"]}">{dessin_temps(x["i"])}</span><em>{mots[x["i"]]}</em><b>{climat.note_html(x["s"])}</b></a></li>')
    return (f'{themes.START_ACCUEIL}\n<section class="mh" id="themes-accueil" aria-labelledby="t-thh"><div class="wrap">\n'
            '<div class="bloc-tete"><h2 id="t-thh">La météo de l’actu</h2><a class="suite" href="climat.html#domaines" aria-label="Tout voir : La météo de l’actu">Tout voir</a></div>\n' + general +
            f'<ul class="mh-l">{"".join(map(ligne, cles))}</ul>\n</div></section>\n{themes.END_ACCUEIL}')


def sept_jours(donnees: dict, histo: dict | None = None) -> str:
    """Le graphique du carrousel Instagram, sur le site (ondes.py) : trois ondes sur sept jours, et la note du jour de chacune."""
    zones = ondes.zones(donnees["genere_le"], histo if histo is not None else climat.charger(), donnees_domaines(donnees))
    if not ondes.complete(zones):
        return ""
    teintes = {ondes.COURBES[0][0]: "currentColor", ondes.COURBES[1][0]: "#2f7fdd", "#fff": "currentColor", "#b9c4d4": "var(--gris)", "Inter,": "Archivo,"}
    legende = "".join(f'<div><b>{climat.note(z["points"][-1][1])}</b><span><i style="background:{teintes.get(c, c)}"></i>{nom}</span></div>' for z, (c, nom, _) in zip(zones, ondes.COURBES))
    lu = " ; ".join(f'{z["nom"]}\u00a0: ' + ", ".join(f"{jour} {climat.note(g)}" for jour, g in z["points"]) for z in zones)
    dessin = ondes.dessin(zones, largeur=720, hauteur=480, gauche=66, pas_jour=90, trait=0.8, texte=0.86, fils=40, finesse=12, fond="var(--fond)",
                          attributs=f'class="cl-ondes" role="img" aria-label="Notes sur 10 des sept derniers jours. {e(lu)}"')
    for avant, apres in teintes.items():
        dessin = dessin.replace(avant, apres)
    return f'<div class="cl-jours">{legende}</div>{dessin}'


def contenu(donnees: dict, histo: dict | None = None) -> str:
    semaine = sept_jours(donnees, histo)
    if climat.dernier(histo):
        bloc = f'<section class="wrap cl-sem" id="climat" aria-labelledby="t-cl"><h2 class="fl-jour" id="t-cl">Les sept derniers jours</h2>{semaine}</section>'
    else:
        bloc = ('<section class="wrap" id="climat"><p>Pas assez d\'actualités aujourd\'hui pour calculer une note fiable\u00a0: elle revient dès demain.</p></section>')
    return ("\n".join([
        '<main id="contenu" class="fil meteo">',
        "<section class=\"hero\"><div class=\"wrap\"><h1>La météo de l'actu</h1></div></section>",
        meteo_domaines(donnees, histo),
        bloc,
        '<details class="wrap cl-savoir"><summary><span class="fl-suite">Les dossiers et la méthode</span></summary>',
        par_theme(donnees),
        methode(),
        "</details>",
        "</main>"]))


def json_ld(donnees: dict) -> str:
    data = {"@context": "https://schema.org", "@type": "WebPage", "name": "La météo de l'actu", "url": URL, "inLanguage": "fr",
            "description": DESCRIPTION, "dateModified": donnees["genere_le"],
            "isPartOf": {"@type": "WebSite", "name": "Scénario", "url": "https://lesscenarios.fr/"}}
    return '<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False) + "</script>"


def rendre_page(donnees: dict, histo: dict | None = None) -> str:
    return page_journal.rendre(TITRE, DESCRIPTION, URL, contenu(donnees, histo), json_ld(donnees))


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
