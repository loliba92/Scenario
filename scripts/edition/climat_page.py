#!/usr/bin/env python3
"""Page « La météo de l'actu » (climat.html) : le score du jour, sa courbe, ce qui pèse, et comment il est calculé.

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
import ondes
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
    return (
        '<section class="actu-bloc" id="methode" aria-labelledby="t-me"><div class="wrap">'
        '<h2 class="actu-label" id="t-me">Méthode</h2>'
        '<dl class="cl-met">'
        '<dt>Périmètre</dt><dd>Les actualités des dernières 24 heures, sans la culture ni le sport.</dd>'
        '<dt>Une nouvelle</dt><dd>Un modèle de langage lui donne sa note\u00a0: 1 très inquiétante, 3 inquiétante, 5 neutre ou mitigée, 7 rassurante, 9 très rassurante.</dd>'
        f'<dt>Un jour, un domaine</dt><dd>La moyenne de ses nouvelles. Les plus reprises par les médias comptent davantage (jusqu’à {climat.PLAFOND_MEDIAS} médias).</dd>'
        f'<dt>Prudence</dt><dd>Moins de {MIN_PAR_THEME} nouvelles\u00a0: pas de note. Moins d’un point d’écart\u00a0: rien à conclure.</dd>'
        '</dl>'
        f'<p class="cl-nb">{e(climat.AVERTISSEMENT)}</p>'
        '</div></section>')


MAX_LUS_VISIBLES = 15       # au-delà, les sujets sont repliés


def actualites_lues(donnees: dict) -> str:
    """Les actualités comptées dans la note du jour, avec leur note, les plus reprises d'abord."""
    lues = [it for it in climat._fenetre(donnees, donnees["genere_le"]) if climat.position_risque(it) is not None and climat.importance(it)]
    lignes = sorted(lues, key=lambda it: -climat.importance(it))
    if not lignes:
        return ""
    li = lambda it: f'<li class="cl-lu">{a.etiquette_climat(it)}<span class="cl-lu-t">{e(it.get("titre_fr") or it["titre"])}</span></li>'
    items = f'<ul class="cl-lues">{"".join(map(li, lignes[:MAX_LUS_VISIBLES]))}</ul>'
    reste = lignes[MAX_LUS_VISIBLES:]
    if reste:
        items += (f'<details class="cl-plus"><summary>Les {len(reste)} autres</summary>'
                  f'<ul class="cl-lues">{"".join(map(li, reste))}</ul></details>')
    return ('<section class="actu-bloc" id="lues" aria-labelledby="t-lu"><div class="wrap">'
            f'<h2 class="actu-label" id="t-lu">Sujets lus<span class="actu-fen"> · {len(lignes)} · aujourd\'hui</span></h2>'
            '<p class="actu-regle">Leur note sur 10. Les plus reprises par les médias viennent en premier.</p>'
            f'{items}</div></section>')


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


def meteo_theme(donnees: dict, lib: str) -> dict | None:
    """La météo d'un thème sur 7 jours : note, temps, tendance, courbe des jours et ce qui inquiète ou rassure."""
    semaine, _ = _semaine_et_scores(donnees)
    its = [it for it in semaine if it.get("theme") == lib and (it.get("climat") or {}).get("sens") in ("on", "off")]
    r = climat.calculer(its) if its else None
    if not r or r["nb"] < MIN_METEO_THEME:
        return None
    m = note_theme(donnees, lib, r["score"])
    par_jour = _par_jour(donnees)
    fin = dt.date.fromisoformat(donnees["genere_le"])
    serie = []                     # les 7 derniers jours, tous présents : None se lit « – » ; le dernier est le chiffre affiché
    for recul in range(6, -1, -1):
        j = (fin - dt.timedelta(days=recul)).isoformat()
        serie.append((j, (m["score"] if m["fenetre"] == "24h" else None) if recul == 0 else _score_du_jour(par_jour, j, lib)))
    its = sorted(its, key=lambda it: -_poids(it))
    return {**m, "nb": r["nb"], "jours": serie,
            **{c: [(it["id"], climat.titre_lisible(it), str(a.date_de(it, donnees["genere_le"]))[:10]) for it in its
                   if climat.cote_de(it) == c][:3] for c in ("off", "on")}}


def _tendance(v: float | None) -> str:
    """L'écart avec hier, en points ; rien quand il est trop petit pour vouloir dire quelque chose."""
    if not v:
        return ""
    return f'<span class="mt-t {"mt-haut" if v > 0 else "mt-bas"}">{"+" if v > 0 else "−"}{abs(v)}<i> depuis hier</i></span>'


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
        (f'<li><b>–</b><span>' if v is None else f'<li><b>{climat.note(v)}</b><i style="--v:{v}"></i><span>')
        + f'{"24 h" if j == donnees["genere_le"] else e(climat._jour_court(j))}</span></li>' for j, v in m["jours"])
    pied = (f'{m["n24"]} actualités sur 24 heures' if m["fenetre"] == "24h"
            else f'Moins de {MIN_24H} actualités en 24 heures\u00a0: note des 7 derniers jours')
    listes = "".join(
        f'<div><p class="mt-l mt-{c}">{titre_l}</p><ul>' + "".join(_ligne_datee(f"actualite.html#n-{i}", t, j) for i, t, j in m[c]) + "</ul></div>"
        for c, titre_l in (("off", "Ce qui inquiète"), ("on", "Ce qui rassure")) if m[c])
    return (f'<div class="mt-carte"><div class="mt-haut-c"><img class="mt-fond" src="{photo}" alt="" width="1000" height="1000" decoding="async">'
            f'<span class="mt-ico" aria-hidden="true">{climat.icone(ico)}</span><p class="mt-temp">{climat.note_html(s)}</p>'
            f'<div class="mt-txt"><p class="mt-titre">{e(titre)}</p><p class="mt-phrase">{e(phrase)}</p>{_tendance(m["tendance"])}</div>'
            f'<span class="mt-credit">Photo\u00a0: {e(auteur)} / Pexels</span></div>'
            + (f'<ol class="mt-jours" aria-label="Note sur 10, jour par jour">{barres}</ol>' if sum(v is not None for _, v in m["jours"]) > 1 else "")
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
  .mt-haut{ color:var(--gold); } .mt-bas{ color:#6fa0ff; }
  .mt-credit{ position:absolute; right:10px; bottom:6px; font:.56rem "JetBrains Mono",monospace; color:rgba(255,255,255,.7); }
  .mt-jours{ display:flex; gap:6px; height:110px; list-style:none; margin:0; padding:14px 16px 0; }
  .mt-jours li{ flex:1; min-width:0; display:flex; flex-direction:column; justify-content:flex-end; align-items:center; gap:3px; font-size:.68rem; color:var(--paper-dim); }
  .mt-jours b{ color:var(--paper); font-size:.8rem; } .mt-jours i{ width:100%; max-width:34px; height:calc(4px + var(--v) * .5px); flex:none; background:color-mix(in srgb,var(--gold) 55%,transparent); border-radius:3px 3px 0 0; } .mt-jours span{ white-space:nowrap; }
  .mt-listes{ display:grid; grid-template-columns:repeat(auto-fit,minmax(260px,1fr)); gap:0 28px; padding:4px 16px 0; }
  .mt-listes ul{ list-style:none; margin:0; padding:0; } .mt-listes li{ padding:9px 0; border-top:1px solid var(--hairline,rgba(255,255,255,.1)); line-height:1.35; }
  .mt-listes a{ color:var(--paper); text-decoration:none; }
  .mt-l{ margin:14px 0 4px; font-weight:700; } .mt-off{ color:#6fa0ff; } .mt-on{ color:var(--gold); }
  @media (max-width:639px){ .mt-haut-c{ padding:12px 14px 20px; gap:2px 10px; } .mt-ico{ font-size:2.4rem; } .mt-temp{ font-size:3.6rem; } .mt-titre{ font-size:1.15rem; } .mt-phrase{ margin:0 0 2px; font-size:.9rem; }
    .mt-jours{ height:92px; padding-top:8px; } .mt-jours i{ height:calc(3px + var(--v) * .36px); } }
  .mt-date{ display:inline-block; margin-right:4px; font:.72rem "JetBrains Mono",monospace; color:var(--paper-dim); }
  .mt-tot{ padding:0 16px; } .mt-tot .mt-l{ color:var(--gold); } .mt-tot ul{ list-style:none; margin:0; padding:0; }
  .mt-tot li{ padding:9px 0; border-top:1px solid var(--hairline,rgba(255,255,255,.1)); line-height:1.35; } .mt-tot a{ color:var(--paper); text-decoration:none; }
  .mt-tot summary{ padding:9px 0; cursor:pointer; color:var(--gold); font-size:.9rem; }
  .mt-pied{ margin:0; padding:12px 16px 16px; font-size:.85rem; color:var(--paper-dim); } .mt-pied a{ color:var(--gold); }
"""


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
        dedans = (f'<span class="th-ico" aria-hidden="true">{climat.icone(ico)}</span><strong>{e(l["theme"])}</strong>'
                  f'<b>{climat.note_html(l["score"])}</b>{_tendance(l["tendance"])}<span class="th-nb">{_nb_actus(l)}</span>')
        chemin = f'dossiers/{themes.slug(l["theme"])}.html'
        aria = f'{l["theme"]} : {climat.note(l["score"])} sur 10, {titre.lower()}'
        cartes.append(f'<li><a class="th-c" href="{e(chemin)}" aria-label="{e(aria)}">{dedans}</a></li>' if (a.ROOT / chemin).exists()
                      else f'<li><span class="th-c">{dedans}</span></li>')
    return ('<section class="actu-bloc" id="themes" aria-labelledby="t-th"><div class="wrap">'
            '<h2 class="actu-label" id="t-th">La météo par thème<span class="actu-fen"> · 24 heures</span></h2>'
            f'<p class="actu-regle">Du plus inquiétant au plus rassurant. Touchez un thème pour ouvrir sa page. «\u00a07\u00a0j\u00a0» : moins de {MIN_24H} actualités en 24 heures.</p>'
            f'<ul class="th-grille">{"".join(cartes)}</ul>{_tous_les_dossiers([l["theme"] for l in lignes])}</div></section>')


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


CSS_DOMAINES = '''<style>
.md-jours{display:flex;gap:4px;margin:12px 0}.md-jours button{flex:1;min-width:0;background:transparent;border:2px solid rgba(128,128,128,.25);border-radius:12px;color:inherit;padding:6px 0;font:600 .72rem inherit;cursor:pointer}
.md-jours b{display:block;font-size:.95rem}.md-jours button.ici{border-color:var(--gold);color:var(--gold)}
.md-carte{display:grid;grid-template-columns:repeat(6,1fr);gap:10px}.md-tu{grid-column:span 2;min-width:0}.md-tu:nth-child(-n+2){grid-column:span 3}.md-tu:nth-child(3):last-child{grid-column:span 6}.md-tu:nth-child(3):nth-last-child(2),.md-tu:nth-child(4):last-child{grid-column:span 3}@media(min-width:640px){.md-carte{grid-template-columns:none;grid-auto-flow:column;grid-auto-columns:minmax(0,1fr)}.md-carte .md-tu.md-tu.md-tu{grid-column:auto}}
.md-tu{display:flex;flex-direction:column;text-align:left;border:2px solid transparent;border-radius:18px;padding:14px;color:#efe9dc;background:#2a313c;font:inherit;cursor:pointer}
.md-tu.ici{border-color:var(--gold)}.md-tu strong{font-size:.95rem}.md-ico{font-size:2.6rem;line-height:1.3}.md-deg{font:700 2.4rem "Fraunces",Georgia,serif;line-height:1.1}.md-v{font-size:.75rem;opacity:.8}
.md-tu .md-tend{font-size:.76rem;letter-spacing:-.02em}.md-tend{font:700 .85rem "JetBrains Mono",monospace;white-space:nowrap}.md-haut{color:var(--gold)}.md-bas{color:#6f9dff}.md-eg{opacity:.7}
.md-barres{display:flex;gap:3px;align-items:flex-end;height:22px;margin-top:8px}.md-barres i{flex:1;border-radius:2px;background:rgba(255,255,255,.25)}.md-barres i.ici{background:var(--gold)}
.md-gen[hidden]{display:none}.md-gen{display:flex;align-items:center;gap:12px;margin:2px 0 6px;font-weight:600}.md-gen>span:first-child{font-size:2.4rem;line-height:1}.md-gen b{font:700 3rem/1 "Fraunces",Georgia,serif}.md-gen .md-tu .md-tend{font-size:.76rem;letter-spacing:-.02em}.md-tend{display:block}.md-gen small{display:block;font-weight:400;font-size:.8rem;color:var(--paper-dim)}
.mt-haut{color:var(--gold)}.mt-bas{color:#6f9dff}
.md-tu:nth-child(-n+2) strong{font-size:1.1rem}.md-tu:nth-child(-n+2) .md-deg{font-size:3.2rem}
.th-grille{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;list-style:none;margin:12px 0 0;padding:0}@media(min-width:640px){.th-grille{grid-template-columns:repeat(5,minmax(0,1fr))}}
.th-tous{display:flex;flex-wrap:wrap;gap:6px 16px;list-style:none;margin:8px 0 0;padding:0;font-size:.9rem}.th-tous a{color:var(--paper-dim)}.th-tous-t{margin:18px 0 0;font-weight:600}
.th-c{display:flex;flex-direction:column;gap:2px;height:100%;padding:12px;border-radius:16px;background:#2a313c;color:#efe9dc;text-decoration:none;box-sizing:border-box}a.th-c:hover,a.th-c:focus-visible{outline:2px solid var(--gold)}
.th-ico{font-size:2rem;line-height:1.2}.th-c strong{font-size:.95rem;line-height:1.25}.th-c b{font:700 2rem/1.1 "Fraunces",Georgia,serif;margin-top:auto}.th-c .mt-t{font:700 .8rem "JetBrains Mono",monospace}.th-c .mt-t i{font-style:normal;font-weight:400;opacity:.7}.th-nb{font-size:.72rem;opacity:.7}
.md-detail{margin-top:14px;scroll-margin:80px}.md-detail h3{margin:0 0 8px}.md-detail ul{list-style:none;padding:0;margin:0 0 12px}.md-detail li{padding:9px 0;border-top:1px solid rgba(128,128,128,.25)}
.md-detail a{color:inherit;text-decoration:none}.md-leg{font-weight:700;margin:10px 0 2px}.md-off{color:#6f9dff}.md-on{color:var(--gold)}
.md-raisons{margin:10px 0 12px;font-size:.95rem;line-height:1.4}.md-regle{margin:8px 0 6px;font-size:.85rem;color:var(--paper-dim)}.md-ech{display:grid;grid-template-columns:repeat(5,1fr);gap:4px;list-style:none;margin:0 0 10px;padding:0;text-align:center}
.md-ech li{display:flex;flex-direction:column;padding:5px 0;border:1px solid transparent;border-radius:10px;opacity:.6}.md-ech li.ici{opacity:1;border-color:var(--gold)}.md-ech span{font-size:1.25rem;line-height:1.3}.md-ech b{font-size:.72rem}.md-ech small{font-size:.64rem;white-space:nowrap;color:var(--paper-dim)}
/* les jours restent en haut pendant la lecture (demande du propriétaire, 25 décembre 2026) */
#domaines .md-jours{position:sticky;top:0;z-index:20;margin:4px 0;padding:8px 0;background:var(--ink,#0f141b)}
/* histogramme du jour : même famille que les ondes des sept jours ; la légende sert d'axe */
.md-relief{display:block;width:100%;overflow:visible}.md-relief text{font-family:Inter,sans-serif;text-anchor:middle;fill:var(--paper)}.md-relief .md-rn{font:600 1.3rem "Fraunces",Georgia,serif}.md-relief .md-rx{font-size:.75rem;fill:var(--paper-dim)}.md-relief .md-rx.ici{fill:var(--gold);font-weight:700;font-size:.95rem}
.md-t{fill:none;stroke-linecap:round;animation:md-t .3s ease-out backwards}@keyframes md-t{from{opacity:0;transform:translateY(8px)}}@media(prefers-reduced-motion:reduce){.md-t{animation:none}}
.md-touche{scroll-margin-top:80px}.md-relief,.md-axe li{cursor:pointer}.md-col{transition:opacity .2s;outline:none}.md-col:focus-visible rect{stroke:var(--gold)}.md-axe li.choisi b{color:var(--gold)}.md-suite{background:none;border:0;padding:8px 0;color:var(--gold);font:600 .95rem inherit;cursor:pointer}.md-raisons li[hidden]{display:none}
.md-axe{gap:0}.md-axe li{opacity:.8}.md-axe small{display:none}
/* la météo se voit dès l'ouverture de la page (demande du propriétaire, 23 décembre 2026) */
main#contenu .actu-hero{padding:16px 0 12px}main#contenu .actu-hero h1{margin:0 0 4px;font-size:1.7rem}main#contenu .actu-hero .actu-maj{margin:0}#domaines{padding-top:14px}
@media(max-width:639px){#domaines .md-touche{margin:10px 0 0;font-size:.85rem}.md-jours{margin:8px 0}.md-jours button{padding:3px 0}.md-gen{margin:0}.md-gen b{font-size:2.6rem}.md-carte{gap:8px}
.md-tu{display:grid;grid-template-columns:auto 1fr;align-content:start;column-gap:6px;padding:9px}.md-tu>*{grid-column:1/-1;min-width:0}
.md-tu>.md-ico{grid-column:1;align-self:center;font-size:1.3rem}.md-tu>.md-deg{grid-column:2;align-self:center;font-size:1.6rem}
.md-tu:nth-child(n+3) .md-hier{display:none}.md-tu:nth-child(-n+2)>.md-ico{font-size:2.2rem}.md-tu:nth-child(-n+2)>.md-deg{font-size:2.8rem}
.md-tu:nth-child(n+3)>.md-v,.md-tu:nth-child(n+3)>.md-barres{display:none}.md-tu:nth-child(n+3) strong{font-size:.82rem}.md-barres{height:16px;margin-top:4px}}
</style>'''

JS_DOMAINES = '''<script>
(function () {
  var src = document.getElementById('md-donnees'); if (!src) return;
  var D = JSON.parse(src.textContent), N = JSON.parse(src.getAttribute('data-domaines')), J = Object.keys(D).sort().reverse(), j = J[0], q0 = /[?&]domaine=([a-z-]+)/.exec(location.search), k = q0 && D[J[0]][q0[1]] ? q0[1] : null, niv = null;   // lien direct depuis l'accueil ; sinon aucun domaine ouvert
  function el(t, c, x) { var e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e; }
  function icone(b, i) { b.innerHTML = i === '🌤️' ? '__BRUME__' : i; return b; }          // comme climat.icone
  function note(b, n) { b.textContent = n; b.insertAdjacentHTML('beforeend', '__SUR_10__'); return b; }
  function tendance(v) {
    if (!v) return document.createDocumentFragment();            // moins d'un point d'écart : rien à conclure
    var t = el('span', 'md-tend ' + (v > 0 ? 'md-haut' : 'md-bas'), (v > 0 ? '+' : '−') + Math.abs(v)); t.appendChild(el('span', 'md-hier', ' depuis hier')); return t;
  }
  // L'histogramme du jour : une colonne par temps (notes 1, 3, 5, 7 et 9), un trait ondulé par nouvelle.
  function relief(G) {
    var s = document.getElementById('md-relief'), T = (G && G.n) || []; s.style.display = T.length ? '' : 'none'; if (!T.length) return;
    var L = s.parentNode.clientWidth - parseFloat(getComputedStyle(s.parentNode).paddingLeft) * 2, petit = L < 500, H = petit ? 210 : 270, bas = H - 36, h = '';
    var pas = Math.min((bas - 40) / Math.max.apply(null, T), petit ? 7 : 9), larg = L / 5 * (petit ? .74 : .62), amp = petit ? 2.5 : 5, TEINTES = ['#4f8dfd', '#86aef0', '#c3c8d2', '#e6c27c', '#ffc24d'];
    T.forEach(function (v, q) {
      var cx = L * (q + .5) / 5, x0 = cx - larg / 2, r = function (a) { return Math.round(a * 10) / 10; };
      h += '<g class="md-col" data-q="' + q + '"' + (v ? ' role="button" tabindex="0" aria-label="' + v + (v > 1 ? ' nouvelles, ' : ' nouvelle, ') + document.querySelectorAll('#md-ech li b')[q].textContent.toLowerCase() + '"' : '') + '><rect x="' + r(L * q / 5) + '" y="0" width="' + r(L / 5) + '" height="' + bas + '" fill="transparent"/>';
      for (var k = 0; k < v; k++) {
        var y = bas - k * pas, haut = k === v - 1;
        h += '<path class="md-t" style="animation-delay:' + k * 12 + 'ms" d="M' + r(x0) + ' ' + r(y) + 'c' + [r(larg / 3), -amp * 2, r(larg * 2 / 3), amp * 2, r(larg), 0].join(' ') + '" stroke="' + TEINTES[q] + '" stroke-width="' + (haut ? 3 : 1.3) + '" opacity="' + (haut ? 1 : (.35 + .5 * k / v).toFixed(2)) + '"/>';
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
      var l = el('li', 'cl-f'), s = icone(el('span', 'cl-s'), f[2]), a = el('a', '', f[1]);
      s.setAttribute('role', 'img'); s.setAttribute('aria-label', f[3]); l.hidden = q >= 6;
      if (f[0]) a.href = 'actualite.html#n-' + f[0]; l.appendChild(s); l.appendChild(a); r.appendChild(l);
    });
    if (L.length > 6) {
      var p = el('li', ''), b = el('button', 'md-suite', 'Voir les ' + L.length + ' nouvelles'); b.type = 'button'; p.appendChild(b); r.appendChild(p);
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
    var jours = document.getElementById('md-jours'), carte = document.getElementById('md-carte'), det = document.getElementById('md-detail');
    jours.textContent = ''; carte.textContent = ''; det.textContent = '';
    var G = JSON.parse(src.getAttribute('data-general') || '{}')[j], gen = document.getElementById('md-gen'), titre = document.getElementById('t-md');
    titre.textContent = j === J[0] ? 'Aujourd’hui' : new Date(j + 'T12:00').toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' });
    gen.textContent = ''; gen.hidden = !G;
    if (G) {
      var ic = icone(el('span', ''), G.i); ic.setAttribute('aria-hidden', 'true'); gen.appendChild(ic); gen.appendChild(note(el('b', ''), G.g));
      var d2 = el('span', '', G.t); d2.appendChild(el('small', '', G.p)); d2.appendChild(tendance(G.v)); gen.appendChild(d2);
    }
    if (!G || niv !== null && !G.n[niv]) niv = null;
    Array.prototype.forEach.call(document.querySelectorAll('#md-ech li'), function (c) { c.className = G && c.getAttribute('data-i') === G.i ? 'ici' : ''; });
    relief(G); lister(G);
    J.forEach(function (d) {
      var b = el('button', d === j ? 'ici' : ''), q = new Date(d + 'T12:00'); b.type = 'button';
      b.appendChild(el('b', '', q.getDate())); b.appendChild(el('span', '', q.toLocaleDateString('fr-FR', { weekday: 'short' })));
      b.onclick = function () { j = d; rendre(); }; jours.appendChild(b);
    });
    var vus = N.slice(0, 2).concat(N.slice(2).filter(function (n) { return D[j][n[0]]; })
      .sort(function (a, b) { return D[j][b[0]].p - D[j][a[0]].p; }).slice(0, 3));      // France, International, puis les trois qui pèsent le plus
    if (!D[j][k] || !vus.some(function (n) { return n[0] === k; })) k = null;
    vus.forEach(function (n) {
      var x = D[j][n[0]], b = el('button', 'md-tu' + (n[0] === k ? ' ici' : '')); b.type = 'button'; b.appendChild(el('strong', '', n[1]));
      if (!x) { b.disabled = true; b.appendChild(el('span', 'md-v', 'Trop peu de nouvelles')); carte.appendChild(b); return; }
      b.appendChild(icone(el('span', 'md-ico'), x.i)); b.appendChild(note(el('span', 'md-deg'), x.g)); b.appendChild(tendance(x.v)); b.appendChild(el('span', 'md-v', x.t + ' · ' + x.n + '\u00a0actus'));
      var g = el('span', 'md-barres');
      J.slice().reverse().forEach(function (d) { var y = D[d][n[0]], i = el('i', d === j ? 'ici' : ''); i.style.height = (y ? Math.max(12, y.s) : 6) + '%'; g.appendChild(i); });
      b.appendChild(g); b.onclick = function () { k = k === n[0] ? null : n[0]; rendre(); if (k) det.scrollIntoView({ behavior: 'smooth', block: 'nearest' }); }; carte.appendChild(b);
    });
    var x = D[j][k]; if (!x) return;
    var nom = N.filter(function (n) { return n[0] === k; })[0][1];
    var h = icone(el('h3', ''), x.i); h.appendChild(document.createTextNode(' ' + nom + ' : ' + x.t.toLowerCase() + ', ' + x.g + ' sur 10')); det.appendChild(h);
    [['off', 'Ce qui inquiète'], ['on', 'Ce qui rassure']].forEach(function (c) {
      if (!x[c[0]].length) return;
      det.appendChild(el('p', 'md-leg md-' + c[0], c[1])); var u = el('ul');
      x[c[0]].forEach(function (t) { var l = el('li'), a = el('a', '', t[1]); a.href = 'actualite.html#n-' + t[0]; l.appendChild(a); u.appendChild(l); });
      det.appendChild(u);
    });
  }
  rendre();
  if (k) document.querySelector('.md-touche').scrollIntoView();          // venu d'un domaine de l'accueil : on arrive sur sa carte
  var large = innerWidth; addEventListener('resize', function () { if (innerWidth !== large) { large = innerWidth; rendre(); } });
})();
</script>'''.replace("__SUR_10__", climat.SUR_10).replace("__BRUME__", climat.BRUME)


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


def echelle(icone: str = "", relief: bool = False) -> str:
    """La légende, en une ligne : ce que disent le temps et la note. La case du jour est encadrée (`icone`, ou rendre() du script de la page).
    `relief` : sur la page Météo, elle sert d'axe à l'histogramme du jour, un trait ondulé par nouvelle, de 1 à 10 (demandes du propriétaire,
    25 décembre 2026 : « moins scolaire, plus artistique », puis « un histogramme très design dans le même esprit »). Le dessin est fait par relief() du script de la page."""
    cases = "".join(f'<li data-i="{m[1]}"{" class=" + chr(34) + "ici" + chr(34) if m[1] == icone else ""}><span aria-hidden="true">{climat.icone(m[1])}</span><b>{nom}</b><small>{plage}</small></li>' for m, (nom, plage) in zip(climat.METEO, ECHELLE))
    dessin = '<svg class="md-relief" id="md-relief" role="group"></svg>' if relief else ""
    return f'{dessin}<ol class="md-ech{' md-axe' if relief else ''}" id="md-ech">{cases}</ol>'


def meteo_domaines(donnees: dict, histo: dict | None = None) -> str:
    d = donnees_domaines(donnees)
    if not d:
        return ""
    brut = json.dumps(d, ensure_ascii=False).replace("</", "<\\/")
    return (CSS_DOMAINES + '<section class="actu-bloc" id="domaines" aria-labelledby="t-md"><div class="wrap">'
            '<h2 class="actu-label" id="t-md">Aujourd’hui</h2><div class="md-jours" id="md-jours"></div><p class="md-gen" id="md-gen"></p>'
            '<p class="md-regle">Un trait, une nouvelle. Touchez une colonne pour voir ses nouvelles.</p>'
            + echelle(relief=True) +
            '<div id="md-liste" aria-live="polite"><p class="md-leg" id="md-liste-t"></p><ul class="cl-liste md-raisons" id="md-raisons"></ul></div>'
            '<p class="actu-regle md-touche">Touchez un domaine pour voir ses actualités.</p>'
            '<div class="md-carte" id="md-carte"></div><div class="md-detail" id="md-detail"></div>'
            f'<script type="application/json" id="md-donnees" data-domaines="{e(json.dumps(DOMAINES_METEO, ensure_ascii=False))}" '
            f'data-general="{e(json.dumps(generales(histo, list(d), donnees), ensure_ascii=False))}">{brut}</script>'
            '</div></section>' + JS_DOMAINES)


def _ciel(icone: str) -> str:
    """Photo de ciel qui correspond à l'icône d'une tuile (assets/meteo)."""
    i = next((n for n, m in enumerate(climat.METEO) if m[1] == icone), 2)
    return f"assets/meteo/{climat.PHOTOS_METEO[i][0]}.jpg"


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
            '<h2 id="t-thh">La météo de l’actu</h2>\n' + general +
            f'<ul class="mh-l">{"".join(map(ligne, cles))}</ul>\n<a class="suite" href="climat.html#domaines">Voir la météo</a>\n</div></section>\n{themes.END_ACCUEIL}')


def sept_jours(donnees: dict, histo: dict | None = None) -> str:
    """Le graphique du carrousel Instagram, sur le site (ondes.py) : trois ondes sur sept jours, et la note du jour de chacune."""
    zones = ondes.zones(donnees["genere_le"], histo if histo is not None else climat.charger(), donnees_domaines(donnees))
    if not ondes.complete(zones):
        return ""
    legende = "".join(f'<div><b>{climat.note(z["points"][-1][1])}</b><span><i style="background:{c}"></i>{nom}</span></div>' for z, (c, nom, _) in zip(zones, ondes.COURBES))
    lu = " ; ".join(f'{z["nom"]}\u00a0: ' + ", ".join(f"{jour} {climat.note(g)}" for jour, g in z["points"]) for z in zones)
    dessin = ondes.dessin(zones, largeur=720, hauteur=600, gauche=66, pas_jour=90, trait=0.8, texte=0.86, fils=40, finesse=12, fond="var(--surface)",
                          attributs=f'class="cl-ondes" role="img" aria-label="Notes sur 10 des sept derniers jours. {e(lu)}"')
    return f'<div class="cl-jours">{legende}</div>{dessin}'


def contenu(donnees: dict, histo: dict | None = None) -> str:
    d = a.date_iso(donnees["genere_le"])
    bloc = climat.bloc_html(histo, semaine=sept_jours(donnees, histo))
    if not bloc:
        bloc = ('<section class="actu-bloc" id="climat"><div class="wrap"><p class="actu-regle">'
                'Pas assez d\'actualités concernées aujourd\'hui pour calculer un score fiable : il revient dès demain.</p></div></section>')
    return ("\n".join([
        '<main id="contenu">',
        '<section class="hero actu-hero"><div class="wrap">',
        "<h1>La météo de l'actu</h1>",
        f'<p class="actu-maj"><time datetime="{e(donnees["genere_le"])}">{e(a.jour_complet(d))}</time></p>',
        "</div></section>",
        meteo_domaines(donnees, histo),
        bloc,
        '<details class="cl-savoir"><summary>En savoir plus</summary>',
        par_theme(donnees),
        actualites_lues(donnees),
        methode(),
        "</details>",
        "</main>"]))


def json_ld(donnees: dict) -> str:
    data = {"@context": "https://schema.org", "@type": "WebPage", "name": "La météo de l'actu", "url": URL, "inLanguage": "fr",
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
  .cl-lu{ display:grid; grid-template-columns:auto minmax(0,1fr); align-items:baseline; gap:4px 12px; padding:8px 0; border-top:1px dotted var(--hairline,rgba(255,255,255,.12)); }
  .cl-lu-t{ color:var(--paper); line-height:1.35; }
  .cl-savoir > summary{ width:max-content; margin:26px auto; padding:13px 26px; border:1px solid var(--gold); border-radius:999px; color:var(--gold); font-weight:600; cursor:pointer; list-style:none; }
  .cl-savoir > summary::-webkit-details-marker{ display:none; } .cl-savoir[open] > summary{ display:none; }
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
    SORTIE.write_text(a.typo_page(rendre_page(donnees)), encoding="utf-8")
    if a.SITEMAP.exists():
        a.SITEMAP.write_text(maj_sitemap(a.SITEMAP.read_text(encoding="utf-8"), donnees["genere_le"]), encoding="utf-8")
