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
import veille_flux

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
        f'<dt>Périmètre</dt><dd>Les actualités des dernières 24 heures liées aux marchés ou à la géopolitique.</dd>'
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
MIN_24H = 3                # sous ce nombre d'actualités en 24 heures, un thème garde sa température sur 7 jours, et le dit


def _score(its: list[dict]) -> int | None:
    """Même formule que le score général (moyenne pondérée, « on » = 1, « off » = 0), sans minimum d'actualités."""
    p = [(climat.importance(it), it["climat"]["sens"]) for it in its if (it.get("climat") or {}).get("sens") in ("on", "off")]
    total = sum(x for x, _ in p)
    return round(100 * sum(x for x, s in p if s == "on") / total) if total else None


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
    """La barre d'un jour passé : le thème ce jour-là (au moins deux actualités)."""
    du_theme = [it for it in par_jour.get(j, []) if it.get("theme") == lib and it.get("domaine") not in climat.SANS_BANDE]
    return score_domaine(du_theme, par_jour[j]) if len(du_theme) >= 2 and sum(map(_poids, du_theme)) else None


def temperature_theme(donnees: dict, lib: str, score7: int) -> dict:
    """LA température d'un thème, la même sur l'accueil, la page Climat et le dossier (audit du 24 décembre 2026) : les 24 dernières
    heures, ramenées vers le jour quand les sujets sont peu nombreux ; sinon `score7`, annoncé comme tel. La tendance, en degrés,
    est l'écart avec la barre d'hier : ce que le lecteur voit."""
    jour = _sensees(climat.dernieres_24h(donnees))
    ici = [it for it in jour if it.get("theme") == lib and it.get("domaine") not in climat.SANS_BANDE]
    if len(ici) < MIN_24H or not sum(map(_poids, ici)):
        return {"score": score7, "tendance": None, "fenetre": "7j", "n24": len(ici)}
    s = score_domaine(ici, jour)
    hier = (dt.date.fromisoformat(donnees["genere_le"]) - dt.timedelta(days=1)).isoformat()
    avant = _score_du_jour(_par_jour(donnees), hier, lib)
    t = None if avant is None else climat.temperature(s) - climat.temperature(avant)
    return {"score": s, "tendance": t, "fenetre": "24h", "n24": len(ici)}


def scores_par_theme(donnees: dict) -> list[dict]:
    """Les thèmes les plus suivis des 7 derniers jours, chacun avec sa température (voir temperature_theme). Les thèmes surtout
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
        out.append({"theme": th, "nb": r["nb"], **temperature_theme(donnees, th, r["score"])})
    out.sort(key=lambda x: (-x["nb"], x["theme"]))
    out = out[:MAX_THEMES]
    out.sort(key=lambda x: (x["score"], x["theme"]))
    return out


MIN_METEO_THEME = 3        # en dessous, un thème n'a pas de météo


def meteo_theme(donnees: dict, lib: str) -> dict | None:
    """La météo d'un thème sur 7 jours : température, temps, tendance, courbe des jours et ce qui inquiète ou rassure."""
    semaine, _ = _semaine_et_scores(donnees)
    its = [it for it in semaine if it.get("theme") == lib and (it.get("climat") or {}).get("sens") in ("on", "off")]
    r = climat.calculer(its) if its else None
    if not r or r["nb"] < MIN_METEO_THEME:
        return None
    m = temperature_theme(donnees, lib, r["score"])
    par_jour = _par_jour(donnees)
    fin = dt.date.fromisoformat(donnees["genere_le"])
    serie = []                     # les 7 derniers jours, tous présents : None se lit « – » ; le dernier est le chiffre affiché
    for recul in range(6, -1, -1):
        j = (fin - dt.timedelta(days=recul)).isoformat()
        serie.append((j, (m["score"] if m["fenetre"] == "24h" else None) if recul == 0 else _score_du_jour(par_jour, j, lib)))
    its = sorted(its, key=lambda it: -_poids(it))
    return {**m, "nb": r["nb"], "jours": serie,
            **{c: [(it["id"], it.get("titre_court") or it.get("titre_fr") or it["titre"], str(a.date_de(it, donnees["genere_le"]))[:10]) for it in its
                   if it["climat"]["sens"] == c][:3] for c in ("off", "on")}}


def _tend_degres(t: int | None) -> str:
    """L'écart en degrés avec hier."""
    if t is None:
        return ""
    if not t:
        return '<span class="mt-t">= stable</span>'
    return (f'<span class="mt-t {"mt-haut" if t > 0 else "mt-bas"}">{"▲ +" if t > 0 else "▼ −"}{abs(t)}°'
            f'<i> depuis hier</i></span>')


PLUS_TOT_VISIBLES, PLUS_TOT_MAX = 3, 12


def plus_tot(donnees: dict, entrees: list[dict], deja: list[str]) -> list[dict]:
    """Les actualités du dossier qui ne sont plus dans le fil (question du propriétaire, 23 décembre 2026 : l'interdiction
    en Italie, détectée le 17, manquait à la carte). De la plus récente à la plus ancienne, sans redite d'un titre déjà montré."""
    en_ligne = {it["id"] for items in donnees.get("jours", {}).values() for it in items}
    vus = [a._mots_titre({"titre": t}) for t in deja]
    out = []
    for en in sorted(entrees, key=lambda x: x.get("date") or "", reverse=True):
        mots = a._mots_titre(en)
        if en.get("id") in en_ligne or any(len(mots & v) >= 4 for v in vus):
            continue
        vus.append(mots)
        out.append(en)
    return out[:PLUS_TOT_MAX]


def _ligne_datee(url: str, titre: str, jour: str, externe: bool = False) -> str:
    rel = ' rel="noopener" target="_blank"' if externe else ""
    return f'<li><a href="{e(url)}"{rel}><span class="mt-date">{e(climat._jour_court(jour))}</span> {e(titre)}</a></li>'


def _bloc_plus_tot(anciennes: list[dict]) -> str:
    if not anciennes:
        return ""
    lignes = [_ligne_datee((x.get("liens") or [{}])[0].get("url") or "#", x["titre"], x["date"], True) for x in anciennes]
    reste = lignes[PLUS_TOT_VISIBLES:]
    suite = f'<details><summary>Voir {len(reste)} de plus</summary><ul>{"".join(reste)}</ul></details>' if reste else ""
    return f'<div class="mt-tot"><p class="mt-l">Aussi dans ce dossier</p><ul>{"".join(lignes[:PLUS_TOT_VISIBLES])}</ul>{suite}</div>'


def bloc_meteo_theme(donnees: dict, lib: str, entrees: list[dict] = ()) -> str:
    """La carte météo d'un thème, au même dessin que « On rembobine » et la page Climat. "" s'il manque de la matière."""
    m = meteo_theme(donnees, lib)
    if not m:
        return ""
    s = m["score"]
    ico, titre, phrase = climat.meteo(s)
    photo, auteur = climat.photo_meteo(s)
    barres = "".join(
        (f'<li><b>–</b><span>' if v is None else f'<li><b>{climat.temperature(v)}°</b><i style="--v:{v}"></i><span>')
        + f'{"24 h" if j == donnees["genere_le"] else e(climat._jour_court(j))}</span></li>' for j, v in m["jours"])
    pied = (f'{m["n24"]} actualités sur 24 heures' if m["fenetre"] == "24h"
            else f'Moins de {MIN_24H} actualités en 24 heures\u00a0: température des 7 derniers jours')
    listes = "".join(
        f'<div><p class="mt-l mt-{c}">{titre_l}</p><ul>' + "".join(_ligne_datee(f"actualite.html#n-{i}", t, j) for i, t, j in m[c]) + "</ul></div>"
        for c, titre_l in (("off", "▼ Ce qui inquiète"), ("on", "▲ Ce qui rassure")) if m[c])
    return (f'<div class="mt-carte"><div class="mt-haut-c"><img class="mt-fond" src="{photo}" alt="" width="1000" height="1000" decoding="async">'
            f'<span class="mt-ico" aria-hidden="true">{ico}</span><p class="mt-temp">{climat.temperature(s)}°</p>'
            f'<div class="mt-txt"><p class="mt-titre">{e(titre)}</p><p class="mt-phrase">{e(phrase)}</p>{_tend_degres(m["tendance"])}</div>'
            f'<span class="mt-credit">Photo\u00a0: {e(auteur)} / Pexels</span></div>'
            + (f'<ol class="mt-jours" aria-label="Température par jour">{barres}</ol>' if sum(v is not None for _, v in m["jours"]) > 1 else "")
            + f'<div class="mt-listes">{listes}</div>' + _bloc_plus_tot(plus_tot(donnees, list(entrees), [t for c in ("off", "on") for _, t, _ in m[c]])) +
            f'<p class="mt-pied">{pied} · <a href="climat.html">La météo de toute l’actualité</a></p></div>')


CSS_METEO_THEME = """
  .mt-carte{ background:var(--surface); border:1px solid var(--line,rgba(255,255,255,.08)); border-radius:18px; overflow:hidden; }
  .mt-haut-c{ position:relative; isolation:isolate; display:flex; flex-wrap:wrap; align-items:center; gap:4px 14px; padding:24px 20px 28px; }
  .mt-fond{ position:absolute; inset:0; z-index:-2; width:100%; height:100%; object-fit:cover; }
  .mt-haut-c::before{ content:""; position:absolute; inset:0; z-index:-1; background:linear-gradient(rgba(10,9,7,.45),rgba(10,9,7,.8)); }
  .mt-ico{ font-size:3.4rem; line-height:1; }
  .mt-temp{ margin:0; font:700 5.2rem/1 "Fraunces",Georgia,serif; color:#fff; }
  .mt-txt{ flex:1 1 100%; color:#fff; }
  .mt-titre{ margin:0; font:600 1.4rem/1.2 "Fraunces",Georgia,serif; } .mt-phrase{ margin:2px 0 4px; opacity:.85; }
  .mt-t{ font:700 .85rem "JetBrains Mono",monospace; } .mt-t i{ font-style:normal; font-weight:400; opacity:.75; }
  .mt-haut{ color:#ff6a5e; } .mt-bas{ color:#6fa0ff; }
  .mt-credit{ position:absolute; right:10px; bottom:6px; font:.56rem "JetBrains Mono",monospace; color:rgba(255,255,255,.7); }
  .mt-jours{ display:flex; gap:6px; height:110px; list-style:none; margin:0; padding:14px 16px 0; }
  .mt-jours li{ flex:1; min-width:0; display:flex; flex-direction:column; justify-content:flex-end; align-items:center; gap:3px; font-size:.68rem; color:var(--paper-dim); }
  .mt-jours b{ color:var(--paper); font-size:.8rem; } .mt-jours i{ width:100%; max-width:34px; height:calc(4px + var(--v) * .5px); flex:none; background:color-mix(in srgb,var(--gold) 55%,transparent); border-radius:3px 3px 0 0; } .mt-jours span{ white-space:nowrap; }
  .mt-listes{ display:grid; grid-template-columns:repeat(auto-fit,minmax(260px,1fr)); gap:0 28px; padding:4px 16px 0; }
  .mt-listes ul{ list-style:none; margin:0; padding:0; } .mt-listes li{ padding:9px 0; border-top:1px solid var(--hairline,rgba(255,255,255,.1)); line-height:1.35; }
  .mt-listes a{ color:var(--paper); text-decoration:none; }
  .mt-l{ margin:14px 0 4px; font-weight:700; } .mt-off{ color:#6fa0ff; } .mt-on{ color:#ff6a5e; }
  @media (max-width:639px){ .mt-haut-c{ padding:12px 14px 20px; gap:2px 10px; } .mt-ico{ font-size:2.4rem; } .mt-temp{ font-size:3.6rem; } .mt-titre{ font-size:1.15rem; } .mt-phrase{ margin:0 0 2px; font-size:.9rem; }
    .mt-jours{ height:92px; padding-top:8px; } .mt-jours i{ height:calc(3px + var(--v) * .36px); } }
  .mt-date{ display:inline-block; margin-right:4px; font:.72rem "JetBrains Mono",monospace; color:var(--paper-dim); }
  .mt-tot{ padding:0 16px; } .mt-tot .mt-l{ color:var(--gold); } .mt-tot ul{ list-style:none; margin:0; padding:0; }
  .mt-tot li{ padding:9px 0; border-top:1px solid var(--hairline,rgba(255,255,255,.1)); line-height:1.35; } .mt-tot a{ color:var(--paper); text-decoration:none; }
  .mt-tot summary{ padding:9px 0; cursor:pointer; color:var(--gold); font-size:.9rem; }
  .mt-pied{ margin:0; padding:12px 16px 16px; font-size:.85rem; color:var(--paper-dim); } .mt-pied a{ color:var(--gold); }
"""


def _barre(score: int) -> str:
    """Barre divergente : part du centre (50, neutre) vers la gauche (risk off) ou la droite (risk on)."""
    ecart = score - 50
    cote = "cl-d-off" if ecart < 0 else "cl-d-on"
    gauche = 50 + min(ecart, 0)
    return (f'<span class="cl-d" aria-hidden="true"><span class="cl-d-m"></span>'
            f'<span class="cl-d-b {cote}" style="left:{gauche}%;width:{abs(ecart)}%"></span></span>')


def _tendance(t: int | None) -> str:
    if t is None:
        return '<span class="cl-t cl-t-0" title="Pas de comparaison avec hier">–</span>'
    if not t:
        return '<span class="cl-t cl-t-0">=</span>'
    return f'<span class="cl-t {"cl-t-on" if t > 0 else "cl-t-off"}">{"▲" if t > 0 else "▼"} {abs(t)}°</span>'


def _tous_les_dossiers(deja: list[str]) -> str:
    """Des liens vers les autres pages de thème : sans eux, Google les trouve mal (demande de référencement, 23 décembre 2026)."""
    montres = {themes.slug(t) for t in deja}
    liens = []
    for f in sorted((a.ROOT / "dossiers").glob("*.html")):
        if f.stem not in montres:
            m = re.search(r"<h1>(.*?)</h1>", f.read_text(encoding="utf-8"), re.S)
            liens.append(f'<li><a href="dossiers/{e(f.name)}">{m.group(1) if m else e(f.stem)}</a></li>')
    return f'<p class="th-tous-t">Tous les autres dossiers</p><ul class="th-tous">{"".join(liens)}</ul>' if liens else ""


def _nb_actus(l: dict) -> str:
    return f'{l["n24"]} actus · 24\u00a0h' if l["fenetre"] == "24h" else f'{l["nb"]} actus · 7\u00a0j'


def par_theme(donnees: dict) -> str:
    lignes = scores_par_theme(donnees)
    if not lignes:
        return ""
    cartes = []
    for l in lignes:
        ico, titre, _ = climat.meteo(l["score"])
        dedans = (f'<span class="th-ico" aria-hidden="true">{ico}</span><strong>{e(l["theme"])}</strong>'
                  f'<b>{climat.temperature(l["score"])}°</b>{_tend_degres(l["tendance"])}<span class="th-nb">{_nb_actus(l)}</span>')
        chemin = f'dossiers/{themes.slug(l["theme"])}.html'
        aria = f'{l["theme"]} : {climat.temperature(l["score"])} degrés, {titre.replace(" sur l’actualité", "").lower()}'
        cartes.append(f'<li><a class="th-c" href="{e(chemin)}" aria-label="{e(aria)}">{dedans}</a></li>' if (a.ROOT / chemin).exists()
                      else f'<li><span class="th-c">{dedans}</span></li>')
    return ('<section class="actu-bloc" id="themes" aria-labelledby="t-th"><div class="wrap">'
            '<h2 class="actu-label" id="t-th">La météo par thème<span class="actu-fen"> · 24 heures</span></h2>'
            f'<p class="actu-regle">Du plus froid au plus chaud. Touchez un thème pour ouvrir sa page. Flèches\u00a0: depuis hier. « 7 j » : moins de {MIN_24H} actualités en 24 heures.</p>'
            f'<ul class="th-grille">{"".join(cartes)}</ul>{_tous_les_dossiers([l["theme"] for l in lignes])}</div></section>')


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
FRANCE = veille_flux.PARLE_DE_FRANCE          # même définition que la sélection des sujets (places réservées à la France)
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


PRUDENCE_DOMAINES = 5       # actualités « moyennes » du jour ajoutées à chaque domaine (voir score_domaine)


def score_domaine(its: list[dict], jour: list[dict]) -> int:
    """Score d'un domaine, ramené vers celui de toute l'actualité du jour quand il repose sur peu de sujets (24 décembre 2026 :
    la France à 35° sur 3 actualités, après -9° la veille de la publication). Culture et sport ne pèsent pas dans ce repère, comme dans
    la température générale."""
    jour = [it for it in jour if it.get("domaine") not in climat.SANS_BANDE] or jour
    total_jour = sum(map(_poids, jour))
    moyen = total_jour / len(jour) * PRUDENCE_DOMAINES
    fond = sum(_poids(it) for it in jour if it["climat"]["sens"] == "on") / total_jour
    on = sum(_poids(it) for it in its if it["climat"]["sens"] == "on")
    return round(100 * (on + moyen * fond) / (sum(map(_poids, its)) + moyen))


def _du_domaine(its: list[dict], cle: str) -> list[dict]:
    if cle == "france":
        return [it for it in its if concerne_france(it)]
    # « International » : hors ce qui concerne la France, pour pouvoir comparer
    return [it for it in its if it.get("domaine") == cle and not (cle == "international" and concerne_france(it))]


def _assez(its: list[dict], cle: str) -> bool:
    return len(its) >= (MIN_PAR_THEME if cle == "international" else MIN_FRANCE) and sum(map(_poids, its)) > 0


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
            its = _du_domaine(par_jour[j], cle)
            if not _assez(its, cle):
                continue
            its.sort(key=lambda it: -_poids(it))
            total = sum(map(_poids, its))
            if not total:
                continue
            s = score_domaine(its, par_jour[j])
            ico, titre, _phrase = climat.meteo(s)
            jour[cle] = {"s": s, "g": climat.temperature(s), "i": ico, "t": titre.replace(" sur l’actualité", ""), "n": len(its), "p": total,
                         **{c: [[it["id"], it.get("titre_court") or it.get("titre_fr") or it["titre"]]
                                for it in its if it["climat"]["sens"] == c][:nouvelles] for c in ("off", "on")}}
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
.md-gen[hidden]{display:none}.md-gen{display:flex;align-items:center;gap:12px;margin:2px 0 6px;font-weight:600}.md-gen>span:first-child{font-size:2.4rem;line-height:1}.md-gen b{font:700 3rem/1 "Fraunces",Georgia,serif}.md-gen .md-tend{display:block}
.mt-haut{color:#ff6b5b}.mt-bas{color:#6f9dff}
.md-tu:nth-child(-n+2) strong{font-size:1.1rem}.md-tu:nth-child(-n+2) .md-deg{font-size:3.2rem}
.th-grille{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;list-style:none;margin:12px 0 0;padding:0}@media(min-width:640px){.th-grille{grid-template-columns:repeat(5,minmax(0,1fr))}}
.th-tous{display:flex;flex-wrap:wrap;gap:6px 16px;list-style:none;margin:8px 0 0;padding:0;font-size:.9rem}.th-tous a{color:var(--paper-dim)}.th-tous-t{margin:18px 0 0;font-weight:600}
.th-c{display:flex;flex-direction:column;gap:2px;height:100%;padding:12px;border-radius:16px;background:#2a313c;color:#efe9dc;text-decoration:none;box-sizing:border-box}a.th-c:hover,a.th-c:focus-visible{outline:2px solid var(--gold)}
.th-ico{font-size:2rem;line-height:1.2}.th-c strong{font-size:.95rem;line-height:1.25}.th-c b{font:700 2rem/1.1 "Fraunces",Georgia,serif;margin-top:auto}.th-c .mt-t{font:700 .8rem "JetBrains Mono",monospace}.th-c .mt-t i{font-style:normal;font-weight:400;opacity:.7}.th-nb{font-size:.72rem;opacity:.7}
.md-detail{margin-top:14px;scroll-margin:80px}.md-detail h3{margin:0 0 8px}.md-detail ul{list-style:none;padding:0;margin:0 0 12px}.md-detail li{padding:9px 0;border-top:1px solid rgba(128,128,128,.25)}
.md-detail a{color:inherit;text-decoration:none}.md-leg{font-weight:700;margin:10px 0 2px}.md-off{color:#6f9dff}.md-on{color:#ff6b5b}
/* la météo se voit dès l'ouverture de la page (demande du propriétaire, 23 décembre 2026) */
main#contenu .actu-hero{padding:16px 0 12px}main#contenu .actu-hero h1{margin:0 0 4px;font-size:1.7rem}main#contenu .actu-hero .actu-maj{margin:0}#domaines{padding-top:14px}
@media(max-width:639px){#domaines .actu-regle{display:none}.md-jours{margin:8px 0}.md-jours button{padding:3px 0}.md-gen{margin:0}.md-gen b{font-size:2.6rem}.md-carte{gap:8px}
.md-tu{display:grid;grid-template-columns:auto 1fr;align-content:start;column-gap:6px;padding:9px}.md-tu>*{grid-column:1/-1;min-width:0}
.md-tu>.md-ico{grid-column:1;align-self:center;font-size:1.3rem}.md-tu>.md-deg{grid-column:2;align-self:center;font-size:1.6rem}
.md-tu:nth-child(-n+2)>.md-ico{font-size:2.2rem}.md-tu:nth-child(-n+2)>.md-deg{font-size:2.8rem}
.md-tu:nth-child(n+3)>.md-v,.md-tu:nth-child(n+3)>.md-barres{display:none}.md-tu:nth-child(n+3) strong{font-size:.82rem}.md-barres{height:16px;margin-top:4px}}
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
    var G = JSON.parse(src.getAttribute('data-general') || '{}')[j], gen = document.getElementById('md-gen'), titre = document.getElementById('t-md');
    titre.textContent = j === J[0] ? 'Aujourd’hui' : new Date(j + 'T12:00').toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' });
    gen.textContent = ''; gen.hidden = !G;
    if (G) {
      var ic = el('span', '', G.i); ic.setAttribute('aria-hidden', 'true'); gen.appendChild(ic); gen.appendChild(el('b', '', G.g + '°'));
      var d2 = el('span', '', G.t); if (G.v !== null) d2.appendChild(tendance(G.v)); gen.appendChild(d2);
    }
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


def generales(histo: dict | None, jours: list[str]) -> dict:
    """La température de toute l'actualité pour chaque jour de la frise : elle suit le jour choisi (signalé par le propriétaire, 23 décembre 2026)."""
    garde = (histo or climat.charger()).get("jours") or {}
    out = {}
    for j in jours:
        x = garde.get(j) or {}
        if x.get("score") is None:
            continue
        ico, titre, _ = climat.meteo(x["score"])
        var = x.get("variation")
        out[j] = {"g": climat.temperature(x["score"]), "i": ico, "t": titre,
                  "v": None if var is None else climat.temperature(x["score"]) - climat.temperature(x["score"] - var)}
    return out


def meteo_domaines(donnees: dict, histo: dict | None = None) -> str:
    d = donnees_domaines(donnees)
    if not d:
        return ""
    brut = json.dumps(d, ensure_ascii=False).replace("</", "<\\/")
    return (CSS_DOMAINES + '<section class="actu-bloc" id="domaines" aria-labelledby="t-md"><div class="wrap">'
            '<h2 class="actu-label" id="t-md">Aujourd’hui</h2><p class="md-gen" id="md-gen"></p>'
            '<p class="actu-regle">Touchez un domaine pour voir ses actualités. Flèches\u00a0: depuis hier.</p>'
            '<div class="md-jours" id="md-jours"></div><div class="md-carte" id="md-carte"></div><div class="md-detail" id="md-detail"></div>'
            f'<script type="application/json" id="md-donnees" data-domaines="{e(json.dumps(DOMAINES_METEO, ensure_ascii=False))}" '
            f'data-general="{e(json.dumps(generales(histo, list(d)), ensure_ascii=False))}">{brut}</script>'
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
        f'<span class="clh-nom">{e(l["theme"]).replace("-", "\u2011")}{"<small> · 7\u00a0j</small>" if l.get("fenetre") == "7j" else ""}</span>{_barre(l["score"])}<span class="clh-n">{climat.temperature(l["score"])}°</span>{_tendance(l["tendance"])}</a></li>'
        for l in lignes)
    return (f'{themes.START_ACCUEIL}\n<section class="th-home" id="themes-accueil" aria-labelledby="t-thh"><div class="wrap clh">\n'
            '<h2 class="section-label" id="t-thh">Le climat par thème<span class="thh-sous"> · 24 heures</span></h2>\n' + ensemble +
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
        "<h1>Le climat des nouvelles</h1>",
        f'<p class="actu-maj"><time datetime="{e(donnees["genere_le"])}">{e(a.jour_complet(d))}</time> · de −10° (inquiétant) à 35° (rassurant)</p>',
        "</div></section>",
        meteo_domaines(donnees, histo),
        par_theme(donnees),
        bloc,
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
