#!/usr/bin/env python3
"""Page publique « L'actualité » (actualite.html), nourrie par les sujets détectés par la veille.

Même logique que la page privée « Sujets détectés » : aucune recherche web, aucun appel à un modèle,
aucun texte réécrit. On reprend ce que la veille a déjà trié (data/veille-candidats.json) :
le titre de presse, les médias, les liens vers les articles, la note. Quand la veille retient un
sujet pour Scénario, la page ajoute notre question et le jour prévu de l'édition.

Ce que le script fait, dans l'ordre :
1. lit data/veille-candidats.json (réécrit à chaque passage de la veille) ;
2. garde les sujets repris par au moins deux médias (porte 1 de la veille), avec un titre en français ;
3. les range par jour dans data/actualite.json, qui conserve les 7 derniers jours
   (le fichier de la veille, lui, ne garde que le dernier passage) ;
4. met à jour la date de la page dans sitemap.xml ;
5. écrit actualite.html à partir de scripts/edition/actualite_gabarit.html (même cadre que le reste du site),
   avec le bandeau « Prochainement dans Scénario » (les 7 prochains jours, repris de la file).

Les sujets de la file ne sont jamais annoncés autrement que par leur question et leur jour.

Usage : python3 scripts/edition/actualite.py            # met à jour les données et la page
        python3 scripts/edition/actualite.py --dry-run  # affiche le bilan sans écrire
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VEILLE = ROOT / "data" / "veille-candidats.json"
HISTORIQUE = ROOT / "data" / "actualite.json"
GABARIT = Path(__file__).with_name("actualite_gabarit.html")
SORTIE = ROOT / "actualite.html"
SITEMAP = ROOT / "sitemap.xml"
URL = "https://lesscenarios.fr/actualite.html"

JOURS_CONSERVES = 7          # historique visible sur la page
MAX_PAR_JOUR = {0: 16}       # aujourd'hui : 16 sujets ; les jours précédents : MAX_JOUR_ANCIEN
MAX_JOUR_ANCIEN = 8
MAX_LIENS = 3                # liens vers les articles par sujet

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]

# Mêmes noms de domaines que le tableau de bord et la file de sujets.
DOMAINES = {
    "geopolitique": "Géopolitique",
    "france": "Actu. française",
    "economie": "Économie & finance",
    "sciences": "Sciences",
    "culture": "Culture",
    "sport": "Sport",
    "autre": "Autres actualités",
}
ORDRE_DOMAINES = list(DOMAINES)

MOTS_FR = {"le", "la", "les", "des", "du", "un", "une", "et", "en", "est", "pour", "sur", "dans", "que", "qui",
           "au", "aux", "ce", "ses", "son", "sa", "par", "pas", "plus", "avec", "contre", "après", "entre", "il"}
MOTS_EN = {"the", "of", "to", "in", "and", "is", "for", "on", "with", "that", "at", "by", "as", "from", "are",
           "has", "was", "after", "over", "its", "his", "her", "new", "how", "why"}


# ---------------------------------------------------------------- données

def mots(texte: str) -> list[str]:
    return re.findall(r"[a-zàâäçéèêëîïôöùûüÿœ']+", (texte or "").lower())


def score_francais(texte: str) -> int:
    m = mots(texte)
    return sum(w in MOTS_FR for w in m) - sum(w in MOTS_EN for w in m)


def est_francais(texte: str) -> bool:
    return score_francais(texte) > 0


def lien_sur(url: str) -> bool:
    return bool(re.match(r"https?://[^\s\"'<>]+$", url or ""))


def choisir_titre(cand: dict) -> tuple[str, bool]:
    """(titre, en_francais). On préfère le titre français le mieux formé parmi les articles du sujet."""
    titres = [cand.get("titre_brut") or ""] + [a.get("titre") or "" for a in cand.get("articles", [])]
    titres = [t.strip() for t in titres if t and t.strip()]
    francais = [t for t in titres if est_francais(t)]
    if francais:
        # le plus lisible : ni trop court, ni démesuré
        francais.sort(key=lambda t: (abs(len(t) - 85), -score_francais(t)))
        return francais[0], True
    return (titres[0] if titres else ""), False


def domaine_du(cand: dict) -> str:
    d = cand.get("domaine")
    return d if d in DOMAINES and d != "autre" else "autre"


def eligible(cand: dict) -> bool:
    """Un sujet est publié s'il est repris par au moins deux médias (porte 1 de la veille) et a des articles à lire."""
    if (cand.get("motif") or "").startswith("porte 1"):
        return False
    if len(cand.get("medias") or []) < 2:
        return False
    return any(lien_sur(a.get("lien")) for a in cand.get("articles", []))


def construire_item(cand: dict, prochains: list[dict]) -> dict:
    titre, fr = choisir_titre(cand)
    liens, vus = [], set()
    for a in cand.get("articles", []):
        u = a.get("lien")
        if lien_sur(u) and u not in vus:
            vus.add(u)
            liens.append({"source": (a.get("source") or "").split(" — ")[0].strip() or "Article", "url": u})
    item = {
        "id": cand.get("id") or "",
        "titre": titre,
        "francais": fr,
        "domaine": domaine_du(cand),
        "score": round(float((cand.get("score") or {}).get("total") or 0), 1),
        "medias": list(cand.get("medias") or []),
        "liens": liens[:MAX_LIENS],
        "recent": cand.get("date_la_plus_recente") or "",
    }
    if cand.get("decision") == "ajouté":
        dossier = cand.get("dossier") or {}
        question = (dossier.get("accroche") or dossier.get("question") or "").strip()  # l'accroche = le titre dans la file
        if question:
            item["scenario"] = {"question": question}
            for p in prochains:
                if p.get("titre", "").strip() == question:
                    item["scenario"]["date"] = p.get("date")
                    break
    return item


def charger_json(chemin: Path, defaut):
    try:
        return json.loads(chemin.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defaut


def fusionner(histo: dict, veille: dict) -> dict:
    """Ajoute le passage du jour à l'historique (idempotent), garde les JOURS_CONSERVES derniers jours,
    sans jamais montrer deux fois le même sujet : un sujet déjà vu un jour précédent est ignoré."""
    jour = veille.get("genere_le") or ""
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", jour):
        raise ValueError("data/veille-candidats.json : champ « genere_le » absent ou invalide")
    jours = dict(histo.get("jours") or {})
    prochains = veille.get("prochains_sujets") or []
    deja = {it["id"] for j, items in jours.items() if j != jour for it in items}
    items = []
    for c in sorted(veille.get("candidats") or [], key=lambda x: x.get("rang") or 0):
        if not eligible(c) or (c.get("id") or "") in deja:
            continue
        item = construire_item(c, prochains)
        if item["francais"] and item["titre"]:   # page en français : pas de titre anglais seul
            items.append(item)
    jours[jour] = items
    gardes = sorted(jours, reverse=True)[:JOURS_CONSERVES]
    return {
        "version": 1,
        "genere_le": jour,
        "sources": veille.get("sources") or {},
        "prochains_sujets": prochains,
        "jours": {j: jours[j] for j in gardes},
    }


# ---------------------------------------------------------------- rendu

def e(s) -> str:
    return html.escape(str(s if s is not None else ""), quote=True)


def typo(s) -> str:
    """Échappe et colle « ? ! : ; » » à ce qui précède (espace insécable) : jamais seuls en début de ligne."""
    return re.sub(r" (?=[?!:;»])", "&nbsp;", e(s)).replace("« ", "«&nbsp;")


def date_iso(s: str) -> dt.date:
    return dt.date.fromisoformat(s)


def jour_long(d: dt.date) -> str:
    return f"{JOURS[d.weekday()]} {'1er' if d.day == 1 else d.day} {MOIS[d.month - 1]} {d.year}"


def jour_court(d: dt.date) -> str:
    return f"{JOURS[d.weekday()][:3]}.", str(d.day)


def etiquette_jour(d: dt.date, aujourdhui: dt.date) -> str:
    ecart = (aujourdhui - d).days
    if ecart == 0:
        return "Aujourd'hui"
    if ecart == 1:
        return "Hier"
    return jour_long(d)


def heure_paris(iso: str) -> str:
    try:
        d = dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return ""
    # Heure de Paris sans dépendre de tzdata : été UTC+2, hiver UTC+1 (dernier dimanche de mars à octobre).
    def dernier_dimanche(annee, mois):
        x = dt.date(annee, mois, 31)
        return x - dt.timedelta(days=(x.weekday() + 1) % 7)
    u = d.astimezone(dt.timezone.utc).replace(tzinfo=None)
    debut = dt.datetime.combine(dernier_dimanche(u.year, 3), dt.time(1))
    fin = dt.datetime.combine(dernier_dimanche(u.year, 10), dt.time(1))
    local = u + dt.timedelta(hours=2 if debut <= u < fin else 1)
    return f"{local.hour} h {local.minute:02d}"


def carte(item: dict, aujourdhui: dt.date, une: bool = False) -> str:
    dom = item["domaine"]
    sc = item.get("scenario")
    medias = item["medias"]
    liste_medias = ", ".join(medias[:3]) + (f" et {len(medias) - 3} autres" if len(medias) > 3 else "")
    h = [f'<article class="nw{" nw-une" if une else ""}{" nw-sc" if sc else ""}" data-domaine="{e(dom)}">']
    h.append('<div class="nw-top">')
    h.append(f'<span class="nw-tag">{e(DOMAINES[dom])}</span>')
    if sc:
        h.append('<span class="nw-badge">Sujet Scénario</span>')
    heure = heure_paris(item.get("recent", ""))
    if heure:
        h.append(f'<span class="nw-heure">{e(heure)}</span>')
    h.append("</div>")
    h.append(f'<h3 class="nw-titre">{typo(item["titre"])}</h3>')
    h.append(f'<p class="nw-medias">Repris par {e(len(medias))} médias : {e(liste_medias)}</p>')
    if item["liens"]:
        h.append('<p class="nw-liens">' + "".join(
            f'<a href="{e(l["url"])}" target="_blank" rel="noopener noreferrer">{e(l["source"])}<span aria-hidden="true"> ↗</span></a>'
            for l in item["liens"]) + "</p>")
    if sc:
        quand = ""
        if sc.get("date"):
            quand = f' <span class="nw-quand">Prévu le {e(jour_long(date_iso(sc["date"])))}.</span>'
        h.append(f'<p class="nw-sc-q"><strong>Dans Scénario</strong> {typo(sc["question"])}{quand}</p>')
    h.append("</article>")
    return "".join(h)


def bandeau_prochains(prochains: list[dict], aujourdhui: dt.date) -> str:
    lignes = []
    for p in prochains:
        try:
            d = date_iso(p["date"])
        except (KeyError, ValueError):
            continue
        if d <= aujourdhui:      # l'édition du jour est déjà publiée : on annonce seulement la suite
            continue
        jc, num = jour_court(d)
        dom = DOMAINES.get(p.get("section") or "", None)
        dom = {"actualite_francaise": "Actu. française", "geopolitique": "Géopolitique", "economie": "Économie & finance",
               "sciences": "Sciences", "culture": "Culture", "sport": "Sport"}.get(p.get("section"), dom or "Carte blanche")
        lignes.append(
            f'<li><span class="pr-date"><b>{e(num)}</b>{e(jc)}</span>'
            f'<span class="pr-txt"><span class="nw-tag">{e(dom)}</span>{typo(p.get("titre", ""))}</span></li>')
    if not lignes:
        return ""
    return ('<section class="actu-bloc" id="prochainement" aria-labelledby="t-pr"><div class="wrap">'
            '<p class="actu-label" id="t-pr">Prochainement dans Scénario</p>'
            '<p class="actu-note">Les prochaines éditions de la semaine. Chacune pose une question et y répond par trois scénarios chiffrés : favorable, stable, dégradé.</p>'
            f'<ol class="prochains">{"".join(lignes[:7])}</ol></div></section>')


def rendre_contenu(donnees: dict) -> str:
    aujourdhui = date_iso(donnees["genere_le"])
    jours = sorted(donnees["jours"], reverse=True)
    sources = donnees.get("sources") or {}
    nb_total = sum(len(donnees["jours"][j]) for j in jours)

    # filtres : seulement les domaines présents
    presents = {it["domaine"] for j in jours for it in donnees["jours"][j]}
    puces = ['<button type="button" class="puce" data-v="tous" aria-pressed="true">Tout</button>']
    for k in ORDRE_DOMAINES:
        if k in presents:
            puces.append(f'<button type="button" class="puce" data-v="{k}" aria-pressed="false">{e(DOMAINES[k])}</button>')

    h = ['<section class="hero actu-hero"><div class="wrap">',
         '<p class="actu-label">L\'actualité</p>',
         "<h1>L'actualité du jour, avant nos scénarios</h1>",
         '<p class="actu-lead">Chaque matin, Scénario parcourt la presse française et internationale et repère ce qui compte. '
         "Voici les sujets du moment, avec les articles pour les lire. Ceux qui méritent trois scénarios deviennent une édition.</p>",
         f'<p class="actu-maj">Mis à jour le {e(jour_long(aujourdhui))} · '
         f'{e(f"{int(sources.get("articles_lus") or 0):,}".replace(",", " "))} articles lus</p>',
         "</div></section>"]
    h.append(bandeau_prochains(donnees.get("prochains_sujets") or [], aujourdhui))

    h.append('<section class="actu-bloc" id="a-la-une" aria-labelledby="t-un"><div class="wrap">')
    h.append('<div class="actu-entete"><p class="actu-label" id="t-un">À la une</p>'
             f'<div class="puces" role="group" aria-label="Filtrer par domaine">{"".join(puces)}</div></div>')
    if not nb_total:
        h.append('<p class="actu-vide">Aucun sujet pour le moment. La page se remplit à chaque passage de la veille.</p>')
    for rang, j in enumerate(jours):
        d = date_iso(j)
        items = sorted(donnees["jours"][j], key=lambda x: -x["score"])
        cap = MAX_PAR_JOUR.get(rang, MAX_JOUR_ANCIEN)
        items = items[:cap]
        if not items:
            continue
        h.append(f'<div class="actu-jour" data-jour="{e(j)}"><h2 class="actu-jour-t">{e(etiquette_jour(d, aujourdhui))}'
                 f'<span>{e(len(items))} sujet{"s" if len(items) > 1 else ""}</span></h2>')
        if rang == 0:
            h.append(carte(items[0], aujourdhui, une=True))
            items = items[1:]
        h.append('<div class="nw-grille">' + "".join(carte(it, aujourdhui) for it in items) + "</div></div>")
    h.append('<p class="actu-vide" id="filtre-vide" hidden>Aucun sujet dans ce domaine pour le moment.</p>')
    h.append("</div></section>")

    h.append('<section class="actu-bloc actu-pied" aria-label="Comment lire cette page"><div class="wrap">'
             '<p class="actu-label">Comment lire cette page</p>'
             "<p>Nous ne republions aucun texte de presse : seulement le titre, le nom des médias et le lien vers l'article. "
             "Un sujet n'apparaît que s'il est repris par au moins deux médias différents. "
             'Pour savoir d\'où viennent nos informations, voyez nos <a href="sources.html">sources</a>. '
             'Pour retrouver nos éditions, rendez-vous dans les <a href="archives.html">archives</a>.</p>'
             "</div></section>")

    h.append(JS_FILTRE)
    return "\n".join(x for x in h if x)


def json_ld(donnees: dict) -> str:
    items = []
    jours = sorted(donnees["jours"], reverse=True)
    n = 0
    for j in jours[:1]:
        for it in sorted(donnees["jours"][j], key=lambda x: -x["score"])[:10]:
            n += 1
            items.append({"@type": "ListItem", "position": n, "name": it["titre"],
                          "url": it["liens"][0]["url"] if it["liens"] else URL})
    data = {"@context": "https://schema.org", "@type": "CollectionPage", "name": "L'actualité — Scénario",
            "url": URL, "inLanguage": "fr", "dateModified": donnees["genere_le"],
            "isPartOf": {"@type": "WebSite", "name": "Scénario", "url": "https://lesscenarios.fr/"},
            "mainEntity": {"@type": "ItemList", "itemListElement": items}}
    return '<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False).replace("</", "<\\/") + "</script>"


JS_FILTRE = """<script>
(function () {
  var puces = document.querySelectorAll('.puces .puce');
  if (!puces.length) return;
  function filtrer(v) {
    var cartes = document.querySelectorAll('.actu-jour .nw'), visibles = 0;
    Array.prototype.forEach.call(cartes, function (c) {
      var ok = v === 'tous' || c.getAttribute('data-domaine') === v;
      c.hidden = !ok; if (ok) visibles++;
    });
    Array.prototype.forEach.call(document.querySelectorAll('.actu-jour'), function (j) {
      j.hidden = !j.querySelector('.nw:not([hidden])');
    });
    var vide = document.getElementById('filtre-vide'); if (vide) vide.hidden = visibles > 0;
  }
  Array.prototype.forEach.call(puces, function (b) {
    b.addEventListener('click', function () {
      Array.prototype.forEach.call(puces, function (x) { x.setAttribute('aria-pressed', x === b ? 'true' : 'false'); });
      filtrer(b.getAttribute('data-v'));
    });
  });
})();
</script>"""

CSS_PAGE = """
  /* ---- Page « L'actualité » ---- */
  .actu-hero{ padding: 34px 0 14px; }
  .actu-label{ font-family:"JetBrains Mono",monospace; font-size:.76rem; letter-spacing:.1em; text-transform:uppercase; color:var(--gold); font-weight:600; margin:0 0 10px; }
  .actu-hero h1{ font-family:"Fraunces",Georgia,serif; font-weight:600; font-size:2.3rem; line-height:1.14; margin:0 0 12px; max-width:20ch; text-wrap:balance; }
  .actu-lead{ color:var(--paper-dim); max-width:62ch; margin:0 0 10px; }
  .actu-maj{ font-family:"JetBrains Mono",monospace; font-size:.74rem; color:var(--paper-dim); margin:0; }
  .actu-bloc{ padding:26px 0 6px; border-top:1px solid var(--hairline); margin-top:24px; }
  .actu-note{ color:var(--paper-dim); font-size:.9rem; margin:0 0 14px; max-width:64ch; }
  .actu-entete{ display:flex; align-items:center; justify-content:space-between; gap:16px; flex-wrap:wrap; margin-bottom:6px; }
  .actu-entete .actu-label{ margin:0; }
  .actu-vide{ color:var(--paper-dim); padding:26px 0; text-align:center; }

  /* Prochainement */
  .prochains{ list-style:none; margin:0; padding:0; display:grid; grid-template-columns:1fr 1fr; gap:8px 14px; }
  .prochains li{ display:flex; gap:12px; align-items:flex-start; background:var(--surface); border:1px solid var(--hairline); border-radius:10px; padding:10px 12px; }
  .pr-date{ flex:none; width:44px; text-align:center; font-family:"JetBrains Mono",monospace; font-size:.66rem; letter-spacing:.06em; text-transform:uppercase; color:var(--paper-dim); line-height:1.15; }
  .pr-date b{ display:block; font-family:"Fraunces",Georgia,serif; font-size:1.45rem; font-weight:600; color:var(--paper); letter-spacing:0; }
  .pr-txt{ font-size:.9rem; line-height:1.4; }
  .pr-txt .nw-tag{ display:block; width:max-content; margin-bottom:3px; }

  /* Filtres */
  .puces{ display:flex; gap:6px; overflow-x:auto; max-width:100%; scrollbar-width:none; padding:2px 0; }
  .puces::-webkit-scrollbar{ display:none; }
  .puce{ flex:none; font:inherit; font-size:.78rem; color:var(--paper-dim); background:transparent; border:1px solid var(--hairline); border-radius:99px; padding:5px 12px; cursor:pointer; white-space:nowrap; }
  .puce:hover{ border-color:var(--gold); color:var(--paper); }
  .puce[aria-pressed="true"]{ border-color:var(--gold); color:var(--ink); background:var(--gold); font-weight:600; }

  /* Jours et cartes */
  .actu-jour{ margin-top:22px; }
  .actu-jour-t{ font-family:"Fraunces",Georgia,serif; font-size:1.3rem; font-weight:600; margin:0 0 12px; display:flex; align-items:baseline; gap:12px; flex-wrap:wrap; }
  .actu-jour-t span{ font-family:"JetBrains Mono",monospace; font-size:.7rem; font-weight:500; color:var(--paper-dim); letter-spacing:.06em; text-transform:uppercase; }
  .nw-grille{ display:grid; grid-template-columns:1fr 1fr; gap:12px; }
  .nw{ background:var(--surface); border:1px solid var(--hairline); border-radius:12px; padding:14px 16px 15px; display:flex; flex-direction:column; gap:7px; }
  .nw[hidden], .actu-jour[hidden]{ display:none; }
  .nw-sc{ border-color:var(--gold); }
  .nw-une{ margin-bottom:12px; padding:20px 22px 20px; background:var(--surface-2); }
  .nw-top{ display:flex; align-items:center; gap:8px; flex-wrap:wrap; }
  .nw-tag{ font-family:"JetBrains Mono",monospace; font-size:.66rem; font-weight:700; letter-spacing:.05em; text-transform:uppercase; color:var(--gold); border:1px solid var(--hairline); border-radius:4px; padding:1px 7px; }
  .nw-badge{ font-family:"JetBrains Mono",monospace; font-size:.66rem; font-weight:700; letter-spacing:.05em; text-transform:uppercase; color:var(--ink); background:var(--gold); border-radius:4px; padding:1px 7px; }
  .nw-heure{ margin-left:auto; font-family:"JetBrains Mono",monospace; font-size:.7rem; color:var(--paper-dim); }
  .nw-titre{ font-family:"Fraunces",Georgia,serif; font-weight:600; font-size:1.1rem; line-height:1.3; margin:0; text-wrap:pretty; }
  .nw-une .nw-titre{ font-size:1.65rem; line-height:1.22; }
  .nw-medias{ margin:0; font-size:.82rem; color:var(--paper-dim); }
  .nw-liens{ margin:2px 0 0; display:flex; flex-wrap:wrap; gap:6px; }
  .nw-liens a{ font-size:.78rem; text-decoration:none; color:var(--paper); background:var(--ink); border:1px solid var(--hairline); border-radius:99px; padding:3px 11px; }
  .nw-liens a:hover{ border-color:var(--gold); color:var(--gold); }
  .nw-sc-q{ margin:6px 0 0; padding:10px 12px; background:var(--ink); border-left:3px solid var(--gold); border-radius:0 8px 8px 0; font-size:.88rem; line-height:1.45; }
  .nw-sc-q strong{ display:block; font-family:"JetBrains Mono",monospace; font-size:.66rem; letter-spacing:.08em; text-transform:uppercase; color:var(--gold); margin-bottom:2px; }
  .nw-quand{ display:block; margin-top:3px; color:var(--paper-dim); font-size:.8rem; }
  .actu-pied p{ color:var(--paper-dim); font-size:.9rem; max-width:66ch; margin:0 0 20px; }
  .actu-pied a{ color:var(--gold); }
  @media (max-width: 720px){
    .actu-hero h1{ font-size:1.75rem; }
    .prochains, .nw-grille{ grid-template-columns:1fr; }
    .nw-une{ padding:16px 16px 17px; }
    .nw-une .nw-titre{ font-size:1.35rem; }
  }
"""


def rendre_page(donnees: dict) -> str:
    gabarit = GABARIT.read_text(encoding="utf-8")
    d = date_iso(donnees["genere_le"])
    titre = "L'actualité du jour : les sujets du moment — Scénario"
    description = (f"Les sujets du moment dans la presse, repérés chaque matin par Scénario, "
                   f"et les prochaines éditions annoncées. Mis à jour le {jour_long(d)}.")
    page = gabarit
    for cle, val in (("{{TITRE}}", titre), ("{{DESCRIPTION}}", description), ("{{URL}}", URL)):
        page = page.replace(cle, e(val))
    page = page.replace("{{CSS_PAGE}}", CSS_PAGE).replace("{{JSONLD}}", json_ld(donnees))
    return page.replace("{{CONTENU}}", rendre_contenu(donnees))


def maj_sitemap(texte: str, jour: str) -> str:
    """Met la date de modification de actualite.html à jour dans le plan du site (rien si l'entrée est absente)."""
    return re.sub(r"(<loc>" + re.escape(URL) + r"</loc>\s*<lastmod>)[^<]*(</lastmod>)",
                  lambda m: m.group(1) + jour + m.group(2), texte, count=1)


# ---------------------------------------------------------------- programme

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dry-run", action="store_true", help="affiche le bilan sans rien écrire")
    args = ap.parse_args(argv)

    veille = charger_json(VEILLE, None)
    if not veille:
        print("data/veille-candidats.json introuvable ou illisible : rien à faire.", file=sys.stderr)
        return 1
    donnees = fusionner(charger_json(HISTORIQUE, {}), veille)
    bilan = ", ".join(f"{j} : {len(v)}" for j, v in sorted(donnees["jours"].items(), reverse=True))
    print(f"Sujets publiés par jour — {bilan}")
    if args.dry_run:
        return 0
    HISTORIQUE.write_text(json.dumps(donnees, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    SORTIE.write_text(rendre_page(donnees), encoding="utf-8")
    if SITEMAP.exists():
        plan = SITEMAP.read_text(encoding="utf-8")
        SITEMAP.write_text(maj_sitemap(plan, donnees["genere_le"]), encoding="utf-8")
    print(f"Écrit : {HISTORIQUE.relative_to(ROOT)}, {SORTIE.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
