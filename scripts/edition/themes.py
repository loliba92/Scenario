#!/usr/bin/env python3
"""Thèmes du moment : classe chaque actualité dans une liste FIXE de thèmes, garde le décompte de chaque jour
(data/themes.json) et rend le bloc « Les thèmes du moment » de la page L'actualité.

- Le classement est fait par le modèle (même modèle que les résumés, voir docs/modeles-openrouter.md), parmi les thèmes
  de THEMES uniquement. Sans modèle, ou si le modèle n'a pas répondu, un classement par mots-clés prend le relais.
- L'historique garde le décompte par jour pendant 90 jours : c'est lui qui permet de dire qu'un thème monte ou baisse.
- Une tendance n'est annoncée qu'avec assez de recul (MIN_JOURS jours) ; avant, le bloc dit « trop tôt ».
"""
from __future__ import annotations

import datetime as dt
import html
import json
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HISTORIQUE = ROOT / "data" / "themes.json"

FENETRE_JOURS = 7          # jours affichés
MIN_JOURS = 4              # jours de recul minimum avant d'annoncer une tendance
MIN_SUJETS_JOUR = 5        # une journée plus pauvre (veille en panne) ne compte pas dans la tendance
SEUIL_TENDANCE = 4.0       # points de part d'actualité d'écart entre les deux derniers jours et les précédents
MIN_SUJETS_THEME = 3       # un thème n'est montré qu'à partir de ce nombre de sujets
NB_THEMES = 8              # thèmes montrés au plus
CONSERVATION_JOURS = 90
LOT = 25

# (libellé, explication en une phrase pour un lecteur non spécialiste, mots-clés de repli)
THEMES: list[tuple[str, str, str]] = [
    ("Budget et impôts", "Le budget de l'État, les impôts, la dette et les votes qui s'y rapportent.",
     r"budget|déficit|dette publique|finances publiques|impôt|taxe|censure|shutdown|loi de finances"),
    ("Ukraine et Russie", "La guerre en Ukraine, ses négociations et ses conséquences en Europe.",
     r"ukrain|russe|russie|poutine|kiev|kyiv|zelensk|otan\b"),
    ("Proche-Orient", "Gaza, Israël, le Liban, l'Iran, la Syrie et les pays voisins.",
     r"gaza|israël|israel|hamas|liban|iran|syrie|palestin|cisjordanie|houthi|yémen"),
    ("Présidentielle 2027", "Les candidats, les sondages et le calendrier de l'élection présidentielle française.",
     r"présidentielle|primaire|bardella|retailleau|lecornu|élysée|marine le pen|mélenchon"),
    ("Extrême droite en Europe", "La montée des partis d'extrême droite et leurs victoires électorales.",
     r"extrême droite|afd|saxe|meloni|orbán|orban|populiste"),
    ("Trump et États-Unis", "Les décisions de la Maison-Blanche et du Congrès américain.",
     r"trump|maison-blanche|congrès américain|états-unis|washington"),
    ("Intelligence artificielle", "Les machines qui écrivent ou décident, et les grandes entreprises qui les fabriquent.",
     r"\bia\b|intelligence artificielle|openai|nvidia|chatgpt|anthropic|semi-conducteur|puces?\b"),
    ("Énergie et nucléaire", "Les centrales, le pétrole, le gaz et l'électricité.",
     r"nucléaire|epr\d?|réacteur|énergie|pétrole|gaz\b|électricité|edf|renouvelable"),
    ("Climat et météo", "Le réchauffement, les événements extrêmes et leur coût.",
     r"climat|réchauffement|canicule|météo|inondation|sécheresse|cop\d{2}|tempête|incendie"),
    ("Santé", "Les épidémies, les hôpitaux et les médicaments.",
     r"\bsanté\b|vaccin|ebola|épidémie|virus|hôpital|cancer|médicament"),
    ("Espace et sciences", "Les satellites, l'exploration spatiale et la recherche.",
     r"espace|spacex|satellite|nasa|astronom|télescope|starlink|scientifiques"),
    ("Économie et emploi", "L'inflation, l'emploi, les entreprises et les marchés.",
     r"inflation|chômage|croissance|bourse|banque centrale|licenci|faillite|entreprise|salaire"),
    ("Justice et sécurité", "Les procès, la police, les attentats et la justice internationale.",
     r"procès|tribunal|justice|attentat|terroris|police|prison|cour pénale|condamn|mis en examen"),
    ("Société et éducation", "L'école, les mobilisations, le logement et les grands débats de société.",
     r"lycée|lycéen|école|université|grève|retraite|logement|immigration|manifestation|syndicat"),
]
LIBELLES = [t[0] for t in THEMES]


def e(x) -> str:
    return html.escape(str(x), quote=True)


def slug(libelle: str) -> str:
    t = unicodedata.normalize("NFD", libelle or "").lower()
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


SLUGS = {slug(l): l for l in LIBELLES}


def _texte(it: dict) -> str:
    return " ".join(str(it.get(c) or "") for c in ("titre_fr", "titre", "en_clair")).lower()


def theme_local(it: dict) -> str:
    """Repli sans modèle : le premier thème dont un mot-clé figure dans le titre ou le résumé."""
    t = _texte(it)
    for libelle, _expl, motif in THEMES:
        if re.search(motif, t):
            return libelle
    return ""


def prompt_themes(lot: list[dict]) -> str:
    liste = "\n".join(f"- {l} : {x}" for l, x, _ in THEMES)
    blocs = "\n\n".join(f"[{it['id']}] {it.get('titre_fr') or it['titre']}\n{it.get('en_clair') or ''}".strip() for it in lot)
    return (
        "Tu classes des actualités françaises dans une liste FIXE de thèmes, pour un graphique des thèmes du moment.\n"
        "Pour chaque sujet, choisis UN SEUL thème parmi cette liste, recopié à l'identique :\n" + liste + "\n"
        "Si aucun thème ne convient vraiment (sport, people, fait divers local, culture…), réponds \"aucun\". "
        "N'invente jamais un thème hors de la liste. Choisis le thème le plus précis : un sondage de la présidentielle va dans "
        "« Présidentielle 2027 », pas dans « Société et éducation ».\n\n"
        "Réponds par un JSON : {\"items\": [{\"id\": \"...\", \"theme\": \"...\"}]} avec un élément par sujet, l'id recopié à l'identique.\n\n"
        "SUJETS :\n" + blocs)


def attribuer(items: list[dict], appel=None, journal=print) -> dict:
    """Pose `theme` (libellé ou "") et `theme_origine` ("modele" | "mots-cles") sur chaque sujet. Un sujet déjà classé par le
    modèle n'est pas reclassé. Ne lève jamais. Renvoie {"modele": n, "mots_cles": n}."""
    bilan = {"modele": 0, "mots_cles": 0}
    a_faire = [it for it in items if it.get("theme_origine") != "modele"]
    if appel is not None:
        for debut in range(0, len(a_faire), LOT):
            lot = a_faire[debut:debut + LOT]
            try:
                res = appel(prompt_themes(lot))
            except Exception as err:        # noqa: BLE001 — jamais bloquant
                journal(f"Thèmes : lot ignoré ({type(err).__name__}: {str(err)[:120]})")
                continue
            par_id = {str(x.get("id")): x for x in (res or {}).get("items", []) if isinstance(x, dict)}
            for it in lot:
                v = str((par_id.get(it["id"]) or {}).get("theme") or "").strip()
                if v in LIBELLES or v.lower() == "aucun":
                    it["theme"], it["theme_origine"] = ("" if v.lower() == "aucun" else v), "modele"
                    bilan["modele"] += 1
    for it in a_faire:
        if it.get("theme_origine") != "modele":
            it["theme"], it["theme_origine"] = theme_local(it), "mots-cles"
            bilan["mots_cles"] += 1
    return bilan


# ------------------------------------------------------------------ historique

def _jour(it: dict, defaut: str) -> str:
    return it.get("date") or defaut


def compter(items: list[dict], defaut: str) -> dict[str, dict]:
    """{date: {"total": n, "themes": {libellé: n}}} pour des sujets uniques, selon la date de l'actualité."""
    out: dict[str, dict] = {}
    for it in items:
        j = _jour(it, defaut)
        d = out.setdefault(j, {"total": 0, "themes": {}})
        d["total"] += 1
        if it.get("theme"):
            d["themes"][it["theme"]] = d["themes"].get(it["theme"], 0) + 1
    return out


def maj_historique(items: list[dict], aujourdhui: str, chemin: Path = HISTORIQUE) -> dict:
    """Recompte les jours encore présents dans les données, garde les plus anciens tels quels (90 jours), et écrit le fichier."""
    try:
        histo = json.loads(chemin.read_text(encoding="utf-8")) if chemin.exists() else {}
    except (ValueError, OSError):
        histo = {}
    jours = dict(histo.get("jours") or {})
    for j, d in compter(items, aujourdhui).items():
        if j <= aujourdhui:
            jours[j] = d
    limite = (dt.date.fromisoformat(aujourdhui) - dt.timedelta(days=CONSERVATION_JOURS)).isoformat()
    jours = {j: d for j, d in sorted(jours.items()) if j >= limite}
    histo = {"version": 1, "genere_le": aujourdhui, "jours": jours}
    chemin.write_text(json.dumps(histo, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return histo


def analyse(histo: dict, aujourdhui: str) -> dict | None:
    """Thèmes montrés, du plus présent au moins présent, avec courbe et tendance. None s'il y a trop peu de matière."""
    fin = dt.date.fromisoformat(aujourdhui)
    debut = (fin - dt.timedelta(days=FENETRE_JOURS - 1)).isoformat()
    jours = [j for j, d in sorted((histo.get("jours") or {}).items()) if debut <= j <= aujourdhui and d.get("total", 0) >= MIN_SUJETS_JOUR]
    if not jours:
        return None
    suffisant = len(jours) >= MIN_JOURS
    lignes = []
    for lib in LIBELLES:
        nb = [(histo["jours"][j]["themes"].get(lib, 0)) for j in jours]
        n = sum(nb)
        if n < MIN_SUJETS_THEME:
            continue
        part = [100 * nb[i] / histo["jours"][j]["total"] for i, j in enumerate(jours)]
        recent, avant = sum(part[-2:]) / 2, sum(part[:-2]) / max(1, len(part) - 2)
        diff = recent - avant
        tend = "tot" if not suffisant else ("monte" if diff >= SEUIL_TENDANCE else "baisse" if diff <= -SEUIL_TENDANCE else "stable")
        lignes.append({"libelle": lib, "n": n, "part": part, "recent": recent, "avant": avant, "tendance": tend})
    lignes.sort(key=lambda x: -x["n"])
    lignes = lignes[:NB_THEMES]
    if len(lignes) < 3:
        return None
    return {"jours": jours, "themes": lignes, "suffisant": suffisant}


# ------------------------------------------------------------------ rendu

TENDANCES = {"monte": "↑ En hausse", "baisse": "↓ En baisse", "stable": "→ Stable", "tot": "Trop tôt"}


def courbe(part: list[float], tend: str) -> str:
    if len(part) < 2:
        return ""
    mx, w, h = max(max(part), 1), 110, 30
    pts = [(i * (w - 6) / (len(part) - 1) + 3, h - 3 - (p / mx) * (h - 8)) for i, p in enumerate(part)]
    d = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    return (f'<svg class="th-sp {tend}" viewBox="0 0 {w} {h}" aria-hidden="true" focusable="false"><polyline points="{d}" fill="none" '
            f'stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>'
            f'<circle cx="{pts[-1][0]:.1f}" cy="{pts[-1][1]:.1f}" r="3" fill="currentColor"/></svg>')


def _phrase(t: dict, suffisant: bool) -> str:
    if not suffisant:
        return "Le recul est encore trop court pour dire si ce thème monte ou baisse : le suivi se construit jour après jour."
    r, a = round(t["recent"]), round(t["avant"])
    if t["tendance"] == "monte":
        return f"Il occupe {r} % des sujets ces deux derniers jours, contre {a} % avant : le thème prend de la place."
    if t["tendance"] == "baisse":
        return f"Il occupe {r} % des sujets ces deux derniers jours, contre {a} % avant : le thème perd de la place."
    return f"Il occupe {r} % des sujets, à peu près autant qu'avant ({a} %)."


def bloc_html(donnees_analyse: dict | None, items: list[dict], titre_de) -> str:
    """Section « Les thèmes du moment ». `titre_de(item)` donne le titre à afficher ; `items` : sujets uniques classés."""
    if not donnees_analyse:
        return ""
    th = donnees_analyse["themes"]
    mx = max(t["n"] for t in th)
    nb_j = len(donnees_analyse["jours"])
    lignes = []
    for i, t in enumerate(th):
        lib = t["libelle"]
        miens = [it for it in items if it.get("theme") == lib]
        miens.sort(key=lambda x: -(x.get("note") or 0))
        medias = {m for it in miens for m in (it.get("medias") or [])}
        titres = "".join(f"<li>{e(titre_de(it))}</li>" for it in miens[:3])
        expl = next(x for l, x, _ in THEMES if l == lib)
        part_medias = f'<p class="th-med">Repris par {len(medias)} médias différents.</p>' if medias else ""
        lignes.append(
            f'<li class="th"><button type="button" class="th-b" aria-expanded="false" aria-controls="th-d{i}">'
            f'<span class="th-nom">{e(lib)}</span>'
            f'<span class="th-barre"><i style="width:{t["n"] / mx * 100:.0f}%"></i><b>{t["n"]}</b></span>'
            f'{courbe(t["part"], t["tendance"])}<span class="th-tend {t["tendance"]}">{TENDANCES[t["tendance"]]}</span></button>'
            f'<div class="th-det" id="th-d{i}" hidden><p class="th-sens"><strong>De quoi parle-t-on ?</strong> {e(expl)} {e(_phrase(t, donnees_analyse["suffisant"]))}</p>'
            f'{part_medias}<ul>{titres}</ul>'
            f'<button type="button" class="th-voir" data-theme="{slug(lib)}" data-libelle="{e(lib)}">Voir ces actualités ↓</button></div></li>')
    lecture = ("Lecture : la barre compte les sujets, la courbe montre la part du thème dans l'actualité de chaque jour. « En hausse » : "
               "sa part des deux derniers jours dépasse nettement celle des jours précédents."
               if donnees_analyse["suffisant"] else
               "Lecture : la barre compte les sujets, la courbe montre la part du thème dans l'actualité de chaque jour. Les tendances "
               "(hausse, baisse) apparaîtront dès que le suivi couvrira quelques jours de plus.")
    return ('<section class="actu-bloc actu-themes" id="themes" aria-labelledby="t-th"><div class="wrap">'
            f'<h2 class="actu-label" id="t-th">Les thèmes du moment<span class="actu-fen"> · {nb_j} derniers jours</span></h2>'
            '<p class="th-intro">Les sujets qui reviennent le plus dans la presse. Touchez un thème pour comprendre de quoi il s\'agit.</p>'
            '<div class="th-bloc"><div class="th-entete" aria-hidden="true"><span>Thème</span><span>Sujets recensés</span><span>Évolution</span><span>Tendance</span></div>'
            f'<ul class="th-liste">{"".join(lignes)}</ul></div>'
            f'<p class="th-note">{e(lecture)}</p></div></section>')


CSS = """
  /* Thèmes du moment */
  .th-intro{ color:var(--paper-dim); font-size:.95rem; margin:0 0 14px; }
  .th-bloc{ background:var(--surface); border:1px solid var(--hairline); border-radius:14px; overflow:hidden; }
  .th-entete, .th-b{ display:grid; grid-template-columns:190px minmax(0,1fr) 110px 108px; gap:14px; align-items:center; }
  .th-entete{ padding:10px 18px 8px; font:.68rem "JetBrains Mono",monospace; letter-spacing:.08em; text-transform:uppercase; color:var(--paper-dim); }
  .th-liste{ list-style:none; margin:0; padding:0; }
  .th{ border-top:1px solid var(--hairline); }
  .th-b{ appearance:none; background:none; border:0; color:inherit; font:inherit; text-align:left; cursor:pointer; width:100%; padding:12px 18px; }
  .th-b:hover{ background:var(--surface-2); }
  .th-b:focus-visible, .th-voir:focus-visible{ outline:2px solid var(--gold); outline-offset:-2px; }
  .th-nom{ font-family:"Fraunces",Georgia,serif; font-weight:600; font-size:1rem; line-height:1.25; }
  .th-barre{ position:relative; display:block; height:20px; background:var(--surface-2); border-radius:5px; overflow:hidden; }
  .th-barre i{ position:absolute; inset:0 auto 0 0; background:color-mix(in srgb,var(--gold) 55%,var(--surface-2)); border-radius:5px; }
  .th-barre b{ position:absolute; right:8px; top:0; line-height:20px; font:700 .78rem "JetBrains Mono",monospace; }
  .th-sp{ width:110px; height:30px; } .th-sp.monte{ color:var(--favorable); } .th-sp.baisse{ color:var(--degrade); } .th-sp.stable, .th-sp.tot{ color:var(--stable); }
  .th-tend{ font:700 .72rem "JetBrains Mono",monospace; letter-spacing:.04em; text-transform:uppercase; padding:4px 8px; border-radius:6px; text-align:center; white-space:nowrap; color:var(--paper); }
  .th-tend.monte{ background:color-mix(in srgb,var(--favorable) 40%,var(--surface)); }
  .th-tend.baisse{ background:color-mix(in srgb,var(--degrade) 40%,var(--surface)); }
  .th-tend.stable, .th-tend.tot{ background:color-mix(in srgb,var(--stable) 35%,var(--surface)); }
  .th-det{ padding:2px 18px 16px; background:var(--surface-2); }
  .th-det p{ margin:10px 0 4px; } .th-med{ color:var(--paper-dim); font-size:.9rem; }
  .th-det ul{ margin:8px 0 12px; padding-left:18px; } .th-det li{ margin:3px 0; font-size:.95rem; }
  .th-voir{ appearance:none; background:none; border:0; padding:0; color:var(--gold); font:inherit; font-weight:600; font-size:.9rem; cursor:pointer; }
  .th-voir:hover{ text-decoration:underline; }
  .th-note{ color:var(--paper-dim); font-size:.82rem; margin:10px 4px 0; }
  .th-actif{ margin:0; font-size:.9rem; } .th-actif strong{ color:var(--gold); }
  .th-actif button{ appearance:none; background:none; border:1px solid var(--hairline); border-radius:999px; color:var(--paper); font:inherit; font-size:.8rem; padding:3px 10px; margin-left:8px; cursor:pointer; }
  @media (max-width:720px){
    .th-entete{ display:none; }
    .th-b{ grid-template-columns:1fr auto; grid-template-areas:"nom tend" "barre barre" "spark spark"; gap:8px 12px; padding:14px 16px; }
    .th-nom{ grid-area:nom; } .th-tend{ grid-area:tend; } .th-barre{ grid-area:barre; } .th-sp{ grid-area:spark; width:130px; height:34px; justify-self:start; }
  }
"""
