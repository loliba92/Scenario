#!/usr/bin/env python3
"""Page publique « L'actualité » (actualite.html) : tout ce que la veille a détecté, ce que ça veut dire,
et si Scénario en fait une édition (et quand).

Pour chaque sujet détecté (data/veille-candidats.json, réécrit à chaque passage de la veille) :
- le titre, expliqué en français en deux phrases (« En clair ») ;
- les médias et les liens vers les articles ;
- un drapeau : « Scénario prévu le … », « Scénario publié le … », « Scénario à venir » ou « Pas de scénario prévu ».

Ce que le script fait, dans l'ordre :
1. lit la veille : tous les sujets examinés, plus ceux déjà traités par une édition ;
2. demande à DeepSeek (modèle par défaut du dépôt) un titre français et deux phrases d'explication, à partir des seuls
   titres de presse, pour les sujets qui n'en ont pas encore (le résultat est gardé : jamais redemandé) ; sans clé
   ou en cas d'échec, la page reste publiée avec les titres de presse ;
3. range le tout par jour dans data/actualite.json (7 derniers jours) ;
4. met à jour la date de la page dans sitemap.xml, puis écrit actualite.html (cadre : actualite_gabarit.html).

Usage : OPENROUTER_API_KEY=… python3 scripts/edition/actualite.py
        python3 scripts/edition/actualite.py --sans-modele   # pas d'appel au modèle
        python3 scripts/edition/actualite.py --dry-run       # bilan seulement
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
VEILLE = ROOT / "data" / "veille-candidats.json"
HISTORIQUE = ROOT / "data" / "actualite.json"
GABARIT = Path(__file__).with_name("actualite_gabarit.html")
SORTIE = ROOT / "actualite.html"
SITEMAP = ROOT / "sitemap.xml"
URL = "https://lesscenarios.fr/actualite.html"

MODELE = "deepseek/deepseek-v4-flash"   # rédaction : modèle par défaut du dépôt (CLAUDE.md) ; jamais Claude par défaut
MODELE_VERIF = "google/gemini-3.7-flash"  # relecture indépendante (même paire que docs/a-venir.md)
LOT = 12                                # sujets expliqués par appel
JOURS_CONSERVES = 7
MAX_LIENS = 3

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

RAISONS_NON = {
    "theme": "thème déjà très présent",
    "stock": "programme complet",
    "fait": "fait ponctuel",
    "media": "un seul média",
}


# ---------------------------------------------------------------- données

def norm(texte: str) -> str:
    """Texte sans accent, en minuscules, mots séparés par une espace : pour comparer deux titres."""
    t = unicodedata.normalize("NFD", texte or "").lower()
    t = "".join(c for c in t if not unicodedata.combining(c))
    return " ".join(re.findall(r"[a-z0-9]+", t))


def meme_titre(a: str, b: str) -> bool:
    """Deux titres désignent le même sujet : égaux, ou l'un est le début de l'autre (titres coupés dans les motifs)."""
    na, nb = norm(a), norm(b)
    if len(na) < 20 or len(nb) < 20:
        return na == nb and bool(na)
    return na == nb or na.startswith(nb) or nb.startswith(na)


def lien_sur(url: str) -> bool:
    return bool(re.match(r"https?://[^\s\"'<>]+$", url or ""))


def charger_archives() -> list[dict]:
    try:
        import connexes
        return connexes.charger_archives()
    except Exception:        # sans archives, on ne sait pas dire « déjà traité » : on reste prudent
        return []


def charger_json(chemin: Path, defaut):
    try:
        return json.loads(chemin.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defaut


def domaine_du(cand: dict) -> str:
    d = cand.get("domaine")
    return d if d in DOMAINES and d != "autre" else "autre"


DOMAINE_ARCHIVES = (("geopolit", "geopolitique"), ("econom", "economie"), ("politi", "france"), ("scien", "sciences"),
                    ("cultur", "culture"), ("sport", "sport"))


def domaine_archive(libelle: str) -> str:
    n = norm(libelle)
    for debut, cle in DOMAINE_ARCHIVES:
        if debut in n:
            return cle
    return "autre"


def couverture(cand: dict, prochains: list[dict], archives: list[dict]) -> dict:
    """Ce que Scénario fait de ce sujet. etat : prevu | traite | file | non."""
    dossier = cand.get("dossier") or {}
    motif = cand.get("motif") or ""

    def prevu_pour(titre: str):
        for p in prochains:
            if meme_titre(p.get("titre", ""), titre):
                return p.get("date")
        return None

    if cand.get("decision") == "ajouté":
        accroche = (dossier.get("accroche") or dossier.get("question") or "").strip()
        date = prevu_pour(accroche)
        return {"etat": "prevu" if date else "file", "date": date, "titre": accroche}
    m = re.match(r"porte 4\s*:\s*doublon de\s*[«\"]\s*(.*?)\s*[»\"]?\s*$", motif)
    if m:
        ref = m.group(1)
        for e in archives:
            if meme_titre(e.get("titre", ""), ref) or meme_titre(e.get("question", ""), ref):
                return {"etat": "traite", "date": e["date"], "titre": e.get("titre") or ref}
        date = prevu_pour(ref)
        if date:
            return {"etat": "prevu", "date": date, "titre": ref}
        return {"etat": "file", "date": None, "titre": ref}
    if motif.startswith("porte 1"):
        return {"etat": "non", "raison": "media"}
    if motif.startswith("porte 5"):
        return {"etat": "non", "raison": "theme"}
    if motif.startswith(("porte 6", "limite")):
        return {"etat": "non", "raison": "stock"}
    return {"etat": "non", "raison": "fait"}


def construire_item(cand: dict, prochains: list[dict], archives: list[dict] | None = None) -> dict:
    archives = archives or []
    liens, vus = [], set()
    for a in cand.get("articles", []):
        u = a.get("lien")
        if lien_sur(u) and u not in vus:
            vus.add(u)
            liens.append({"source": (a.get("source") or "").split(" — ")[0].strip() or "Article", "url": u,
                          "titre": (a.get("titre") or "").strip()})
    return {
        "id": cand.get("id") or "",
        "titre": (cand.get("titre_brut") or "").strip(),
        "domaine": domaine_du(cand),
        "score": round(float((cand.get("score") or {}).get("total") or 0), 1),
        "medias": list(cand.get("medias") or []),
        "liens": liens[:MAX_LIENS],
        "recent": cand.get("date_la_plus_recente") or "",
        "couverture": couverture(cand, prochains, archives),
    }


def item_deja_traite(entree: dict, archives: list[dict]) -> dict | None:
    """Sujet de la presse déjà couvert par une édition (la veille ne le classe plus : il n'a ni médias ni liens)."""
    titre, ref = (entree.get("titre_brut") or "").strip(), (entree.get("edition_existante") or "").strip()
    if not titre or not ref:
        return None
    for e in archives:
        if meme_titre(e.get("titre", ""), ref) or meme_titre(e.get("question", ""), ref):
            return {"id": norm(titre)[:80].replace(" ", "-"), "titre": titre, "domaine": domaine_archive(e.get("domaine", "")),
                    "score": 0.0, "medias": [], "liens": [], "recent": "",
                    "couverture": {"etat": "traite", "date": e["date"], "titre": e.get("titre") or ref}}
    return None


def fusionner(histo: dict, veille: dict, archives: list[dict] | None = None) -> dict:
    """Ajoute le passage du jour à l'historique (idempotent) et garde les JOURS_CONSERVES derniers jours.
    Un sujet déjà montré un jour précédent n'est pas répété. Les explications déjà obtenues sont conservées."""
    jour = veille.get("genere_le") or ""
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", jour):
        raise ValueError("data/veille-candidats.json : champ « genere_le » absent ou invalide")
    jours = dict(histo.get("jours") or {})
    prochains = veille.get("prochains_sujets") or []
    archives = archives if archives is not None else charger_archives()
    deja = {it["id"] for j, items in jours.items() if j != jour for it in items}
    anciens = {it["id"]: it for it in jours.get(jour, [])}
    items = []
    for c in sorted(veille.get("candidats") or [], key=lambda x: x.get("rang") or 0):
        if not c.get("id") or c["id"] in deja or not (c.get("titre_brut") or "").strip():
            continue
        items.append(construire_item(c, prochains, archives))
    for entree in veille.get("deja_traites") or []:
        it = item_deja_traite(entree, archives)
        if it and it["id"] not in deja and all(x["id"] != it["id"] for x in items):
            items.append(it)
    for it in items:      # garde ce qui a déjà été expliqué lors d'un passage précédent du même jour
        ancien = anciens.get(it["id"])
        if ancien:
            for cle in ("titre_fr", "en_clair"):
                if ancien.get(cle):
                    it[cle] = ancien[cle]
    jours[jour] = items
    gardes = sorted(jours, reverse=True)[:JOURS_CONSERVES]
    return {
        "version": 2,
        "genere_le": jour,
        "sources": veille.get("sources") or {},
        "prochains_sujets": prochains,
        "jours": {j: jours[j] for j in gardes},
    }


# ---------------------------------------------------------------- explications (modèle)

def prompt_explications(lot: list[dict], retours: dict | None = None) -> str:
    retours = retours or {}
    blocs = []
    for it in lot:
        titres = [it["titre"]] + [l["titre"] for l in it["liens"] if l.get("titre") and l["titre"] != it["titre"]]
        lignes = "\n".join(f"  - {t}" for t in titres[:4])
        medias = ", ".join(it["medias"][:4]) or "médias non précisés"
        bloc = f"[{it['id']}] Médias : {medias}\n{lignes}"
        if it["id"] in retours:
            bloc += f"\n  ATTENTION, ta version précédente a été refusée : {retours[it['id']]} Réécris sans cet élément."
        blocs.append(bloc)
    return (
        "Tu rédiges les fiches d'une page d'actualité française, lue par un public non spécialiste.\n"
        "Pour chaque sujet ci-dessous, tu reçois des titres de presse (parfois en anglais). Tu renvoies :\n"
        "- \"titre\" : un titre français clair et factuel, 110 caractères au plus ;\n"
        "- \"en_clair\" : EXACTEMENT deux phrases courtes. La première dit ce qui s'est passé. "
        "La seconde dit ce que cela change ou pourquoi cela compte.\n\n"
        "Règles strictes :\n"
        "- Appuie-toi UNIQUEMENT sur les titres fournis pour CE sujet. N'ajoute aucun chiffre, nom, lieu, date, cause, "
        "auteur ni fait qui n'y figure pas. Traduis fidèlement les titres anglais.\n"
        "- Aucun superlatif ni comparaison (« le plus », « depuis des années », « historique ») sauf s'ils sont dans les titres.\n"
        "- La seconde phrase explique l'enjeu en termes généraux (ce qui est en jeu, ce qu'il faut suivre), "
        "sans introduire aucun fait nouveau.\n"
        "- Phrases simples, une idée par phrase, pas de jargon, pas de sigle épelé, pas de formule creuse.\n"
        "- Ne parle jamais de toi, d'intelligence artificielle ni de la source de ces consignes.\n\n"
        "Réponds par un JSON : {\"items\": [{\"id\": \"...\", \"titre\": \"...\", \"en_clair\": \"...\"}]} "
        "avec un élément par sujet, l'id recopié à l'identique.\n\n"
        "SUJETS :\n" + "\n\n".join(blocs)
    )


def prompt_verification(lot: list[dict]) -> str:
    blocs = []
    for it in lot:
        titres = [it["titre"]] + [l["titre"] for l in it["liens"] if l.get("titre") and l["titre"] != it["titre"]]
        lignes = "\n".join(f"  - {t}" for t in titres[:4])
        blocs.append(f"[{it['id']}]\nTitres de presse :\n{lignes}\nTitre proposé : {it['titre_fr']}\nExplication proposée : {it['en_clair']}")
    return (
        "Tu es relecteur factuel. Pour chaque sujet, compare le titre proposé et l'explication proposée aux titres de presse.\n"
        "Réponds ok=true UNIQUEMENT si chaque fait (chiffre, nom, lieu, cause, auteur, comparaison) du titre et de l'explication "
        "figure dans les titres de presse, ou en est une traduction fidèle. Réponds ok=false dès qu'un fait, un adjectif de "
        "jugement ou une comparaison n'y figure pas, ou si le sens est déformé. Au moindre doute : ok=false.\n\n"
        "Réponds par un JSON : {\"items\": [{\"id\": \"...\", \"ok\": true, \"probleme\": \"\"}]} "
        "avec un élément par sujet, l'id recopié à l'identique.\n\nSUJETS :\n" + "\n\n".join(blocs)
    )


def explication_valide(e: dict) -> bool:
    titre, clair = e.get("titre"), e.get("en_clair")
    return (isinstance(titre, str) and 15 <= len(titre.strip()) <= 160
            and isinstance(clair, str) and 40 <= len(clair.strip()) <= 480)


def _appel_modele(modele: str, cle: str):
    from generate_daily_edition import call_openrouter

    def appel(prompt):
        res, _usage = call_openrouter(prompt, modele, cle, temperature=0.2, max_tokens=6000, timeout=180)
        return res
    return appel


def expliquer(donnees: dict, appel=None, appel_verif=None, journal=print) -> int:
    """Remplit titre_fr / en_clair des sujets qui n'en ont pas, après relecture par un second modèle.
    Renvoie le nombre de sujets expliqués. Ne lève jamais : un échec, ou une explication non confirmée,
    laisse simplement le titre de presse. Rien n'est publié sans la confirmation du second modèle."""
    a_faire = [it for j in donnees["jours"] for it in donnees["jours"][j]
               if not it.get("en_clair") and it.get("liens")]
    if not a_faire:
        return 0
    if appel is None or appel_verif is None:
        cle = os.environ.get("OPENROUTER_API_KEY")
        if not cle:
            journal("Pas de clé OPENROUTER_API_KEY : pas d'explication pour les nouveaux sujets.")
            return 0
        try:
            appel = appel or _appel_modele(MODELE, cle)
            appel_verif = appel_verif or _appel_modele(MODELE_VERIF, cle)
        except Exception as err:        # noqa: BLE001
            journal(f"Modèle indisponible ({type(err).__name__}) : pas d'explication.")
            return 0
    faits = 0
    retours: dict[str, str] = {}
    restants = a_faire
    for tour in (1, 2):                   # un seul nouvel essai, avec le motif du refus
        if not restants:
            break
        suivants = []
        for debut in range(0, len(restants), LOT):
            lot = restants[debut:debut + LOT]
            try:
                res = appel(prompt_explications(lot, retours))
            except Exception as err:        # noqa: BLE001 — jamais bloquant pour la veille
                journal(f"Explications : lot ignoré ({type(err).__name__}: {str(err)[:120]})")
                continue
            par_id = {str(e.get("id")): e for e in (res or {}).get("items", []) if isinstance(e, dict)}
            propositions = []
            for it in lot:
                e = par_id.get(it["id"])
                if e and explication_valide(e):
                    propositions.append((it, re.sub(r"\s+", " ", e["titre"]).strip(), re.sub(r"\s+", " ", e["en_clair"]).strip()))
            if not propositions:
                continue
            essai = [{**it, "titre_fr": t, "en_clair": c} for it, t, c in propositions]   # relue avant d'être écrite
            try:
                ver = appel_verif(prompt_verification(essai))
            except Exception as err:        # noqa: BLE001
                journal(f"Relecture : lot non publié ({type(err).__name__}: {str(err)[:120]})")
                continue
            ok = {str(v.get("id")): v for v in (ver or {}).get("items", []) if isinstance(v, dict)}
            for it, t, c in propositions:
                v = ok.get(it["id"])
                if v and v.get("ok") is True:
                    it["titre_fr"], it["en_clair"] = t, c
                    faits += 1
                else:
                    probleme = str((v or {}).get("probleme") or "fait non présent dans les titres.").strip()[:240]
                    retours[it["id"]] = probleme
                    suivants.append(it)
        restants = suivants
    refuses = len(restants)
    journal(f"Explications confirmées : {faits} · refusées à la relecture : {refuses}")
    return faits


# ---------------------------------------------------------------- rendu

def e(s) -> str:
    return html.escape(str(s if s is not None else ""), quote=True)


def typo(s) -> str:
    """Échappe et colle « ? ! : ; » » à ce qui précède (espace insécable) : jamais seuls en début de ligne."""
    return re.sub(r" (?=[?!:;»])", "&nbsp;", e(s)).replace("« ", "«&nbsp;")


def date_iso(s: str) -> dt.date:
    return dt.date.fromisoformat(s)


def jour_long(d: dt.date) -> str:
    return f"{JOURS[d.weekday()]} {'1er' if d.day == 1 else d.day} {MOIS[d.month - 1]}"


def jour_complet(d: dt.date) -> str:
    return f"{jour_long(d)} {d.year}"


def jour_court(d: dt.date) -> tuple[str, str]:
    return f"{JOURS[d.weekday()][:3]}.", str(d.day)


def etiquette_jour(d: dt.date, aujourdhui: dt.date) -> str:
    ecart = (aujourdhui - d).days
    if ecart == 0:
        return "Aujourd'hui"
    if ecart == 1:
        return "Hier"
    return jour_complet(d)


def heure_paris(iso: str) -> str:
    try:
        d = dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return ""

    def dernier_dimanche(annee, mois):
        x = dt.date(annee, mois, 31)
        return x - dt.timedelta(days=(x.weekday() + 1) % 7)
    u = d.astimezone(dt.timezone.utc).replace(tzinfo=None)
    debut = dt.datetime.combine(dernier_dimanche(u.year, 3), dt.time(1))
    fin = dt.datetime.combine(dernier_dimanche(u.year, 10), dt.time(1))
    local = u + dt.timedelta(hours=2 if debut <= u < fin else 1)
    return f"{local.hour} h {local.minute:02d}"


def verdict(item: dict, aujourdhui: dt.date) -> dict:
    """Le drapeau, résolu à la date du jour : un scénario « prévu » dont le jour est passé devient « publié »."""
    c = dict(item.get("couverture") or {"etat": "non", "raison": "fait"})
    if c.get("etat") == "prevu" and c.get("date") and date_iso(c["date"]) <= aujourdhui:
        c["etat"] = "traite"
    return c


def drapeau(c: dict) -> str:
    etat, titre = c.get("etat"), c.get("titre") or ""
    sous = f'<span class="fl-t">{typo(titre)}</span>' if titre else ""
    if etat == "prevu":
        return f'<p class="fl fl-prevu"><b>Scénario prévu le {e(jour_long(date_iso(c["date"])))}</b>{sous}</p>'
    if etat == "traite":
        lien = f'<a href="archives/{e(c["date"])}.html">Lire</a>'
        return f'<p class="fl fl-traite"><b>Scénario publié le {e(jour_long(date_iso(c["date"])))} · {lien}</b>{sous}</p>'
    if etat == "file":
        return f'<p class="fl fl-file"><b>Scénario à venir · jour à fixer</b>{sous}</p>'
    raison = RAISONS_NON.get(c.get("raison"), RAISONS_NON["fait"])
    return f'<p class="fl fl-non"><b>Pas de scénario prévu</b><span class="fl-t">{e(raison)}</span></p>'


def carte(item: dict, aujourdhui: dt.date, une: bool = False) -> str:
    dom = item["domaine"]
    c = verdict(item, aujourdhui)
    titre = item.get("titre_fr") or item["titre"]
    medias = item["medias"]
    h = [f'<article class="nw{" nw-une" if une else ""}" data-domaine="{e(dom)}" data-etat="{e(c["etat"])}">',
         drapeau(c), '<div class="nw-top">', f'<span class="nw-tag">{e(DOMAINES[dom])}</span>']
    heure = heure_paris(item.get("recent", ""))
    if heure:
        h.append(f'<span class="nw-heure">{e(heure)}</span>')
    h.append("</div>")
    h.append(f'<h3 class="nw-titre">{typo(titre)}</h3>')
    if item.get("en_clair"):
        h.append(f'<p class="nw-clair">{typo(item["en_clair"])}</p>')
    pied = []
    if medias:
        pied.append(f'<span class="nw-medias">{e(len(medias))} média{"s" if len(medias) > 1 else ""} : '
                    f'{e(", ".join(medias[:3]) + (" …" if len(medias) > 3 else ""))}</span>')
    liens = "".join(f'<a href="{e(l["url"])}" target="_blank" rel="noopener noreferrer">{e(l["source"])} ↗</a>'
                    for l in item["liens"])
    if liens:
        pied.append(f'<span class="nw-liens">{liens}</span>')
    if pied:
        h.append(f'<div class="nw-pied">{"".join(pied)}</div>')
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
        dom = {"actualite_francaise": "Actu. française", "geopolitique": "Géopolitique", "economie": "Économie & finance",
               "sciences": "Sciences", "culture": "Culture", "sport": "Sport"}.get(p.get("section"), "Carte blanche")
        lignes.append(
            f'<li><span class="pr-date"><b>{e(num)}</b>{e(jc)}</span>'
            f'<span class="pr-txt"><span class="nw-tag">{e(dom)}</span>{typo(p.get("titre", ""))}</span></li>')
    if not lignes:
        return ""
    return ('<section class="actu-bloc" id="prochainement" aria-labelledby="t-pr"><div class="wrap">'
            '<p class="actu-label" id="t-pr">Prochainement dans Scénario</p>'
            f'<ol class="prochains">{"".join(lignes[:7])}</ol></div></section>')


def rendre_contenu(donnees: dict) -> str:
    aujourdhui = date_iso(donnees["genere_le"])
    jours = sorted(donnees["jours"], reverse=True)
    sources = donnees.get("sources") or {}
    compte = {"prevu": 0, "traite": 0, "file": 0, "non": 0}
    presents = set()
    for j in jours:
        for it in donnees["jours"][j]:
            compte[verdict(it, aujourdhui)["etat"]] += 1
            presents.add(it["domaine"])
    total = sum(compte.values())
    puces = ['<button type="button" class="puce" data-v="tous" aria-pressed="true">Tout</button>']
    for k in ORDRE_DOMAINES:
        if k in presents:
            puces.append(f'<button type="button" class="puce" data-v="{k}" aria-pressed="false">{e(DOMAINES[k])}</button>')

    h = ['<section class="hero actu-hero"><div class="wrap">',
         '<p class="actu-label">L\'actualité</p>',
         "<h1>Tout ce qui a été détecté</h1>",
         f'<p class="actu-maj">{e(jour_complet(aujourdhui))} · '
         f'{e(f"{int(sources.get("articles_lus") or 0):,}".replace(",", " "))} articles lus · {total} sujets</p>',
         "</div></section>",
         bandeau_prochains(donnees.get("prochains_sujets") or [], aujourdhui)]

    h.append('<section class="actu-bloc" id="a-la-une" aria-labelledby="t-un"><div class="wrap">')
    h.append('<p class="actu-label" id="t-un">À la une</p>')
    h.append('<div class="verdicts" role="group" aria-label="Filtrer selon le drapeau Scénario">'
             f'<button type="button" class="vbtn" data-e="tous" aria-pressed="true">Tous <b>{total}</b></button>'
             f'<button type="button" class="vbtn v-prevu" data-e="prevu" aria-pressed="false">Prévus <b>{compte["prevu"]}</b></button>'
             f'<button type="button" class="vbtn v-traite" data-e="traite" aria-pressed="false">Publiés <b>{compte["traite"]}</b></button>'
             f'<button type="button" class="vbtn v-file" data-e="file" aria-pressed="false">À venir <b>{compte["file"]}</b></button>'
             f'<button type="button" class="vbtn v-non" data-e="non" aria-pressed="false">Pas de scénario <b>{compte["non"]}</b></button>'
             '</div>')
    h.append(f'<div class="puces" role="group" aria-label="Filtrer par domaine">{"".join(puces)}</div>')
    if not total:
        h.append('<p class="actu-vide">Aucun sujet pour le moment.</p>')
    ordre_etat = {"prevu": 0, "traite": 1, "file": 2, "non": 3}
    for rang, j in enumerate(jours):
        d = date_iso(j)
        items = sorted(donnees["jours"][j], key=lambda x: (ordre_etat[verdict(x, aujourdhui)["etat"]], -x["score"]))
        if not items:
            continue
        titre_jour = f'{e(etiquette_jour(d, aujourdhui))}<span>{len(items)} sujet{"s" if len(items) > 1 else ""}</span>'
        corps = []
        if rang == 0:
            corps.append(carte(items[0], aujourdhui, une=True))
            items = items[1:]
        corps.append('<div class="nw-grille">' + "".join(carte(it, aujourdhui) for it in items) + "</div>")
        if rang == 0:
            h.append(f'<div class="actu-jour" data-jour="{e(j)}"><h2 class="actu-jour-t">{titre_jour}</h2>{"".join(corps)}</div>')
        else:   # les jours précédents restent repliés : la page garde sa longueur
            h.append(f'<details class="actu-jour actu-ancien" data-jour="{e(j)}"><summary><h2 class="actu-jour-t">{titre_jour}</h2></summary>'
                     f'{"".join(corps)}</details>')
    h.append('<p class="actu-vide" id="filtre-vide" hidden>Aucun sujet pour ces filtres.</p>')
    h.append("</div></section>")
    h.append(JS_FILTRE)
    return "\n".join(x for x in h if x)


def json_ld(donnees: dict) -> str:
    items = []
    jour = sorted(donnees["jours"], reverse=True)[:1]
    n = 0
    for j in jour:
        for it in sorted(donnees["jours"][j], key=lambda x: -x["score"])[:10]:
            n += 1
            items.append({"@type": "ListItem", "position": n, "name": it.get("titre_fr") or it["titre"],
                          "url": it["liens"][0]["url"] if it["liens"] else URL})
    data = {"@context": "https://schema.org", "@type": "CollectionPage", "name": "L'actualité — Scénario",
            "url": URL, "inLanguage": "fr", "dateModified": donnees["genere_le"],
            "isPartOf": {"@type": "WebSite", "name": "Scénario", "url": "https://lesscenarios.fr/"},
            "mainEntity": {"@type": "ItemList", "itemListElement": items}}
    return '<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False).replace("</", "<\\/") + "</script>"


JS_FILTRE = """<script>
(function () {
  var etat = { d: 'tous', e: 'tous' };
  var puces = document.querySelectorAll('.puces .puce'), vbtns = document.querySelectorAll('.verdicts .vbtn');
  if (!puces.length && !vbtns.length) return;
  function filtrer() {
    var visibles = 0;
    Array.prototype.forEach.call(document.querySelectorAll('.actu-jour .nw'), function (c) {
      var ok = (etat.d === 'tous' || c.getAttribute('data-domaine') === etat.d) &&
               (etat.e === 'tous' || c.getAttribute('data-etat') === etat.e);
      c.hidden = !ok; if (ok) visibles++;
    });
    Array.prototype.forEach.call(document.querySelectorAll('.actu-jour'), function (j) {
      j.hidden = !j.querySelector('.nw:not([hidden])');
      if (j.tagName === 'DETAILS' && (etat.d !== 'tous' || etat.e !== 'tous') && !j.hidden) j.open = true;
    });
    var vide = document.getElementById('filtre-vide'); if (vide) vide.hidden = visibles > 0;
  }
  function brancher(liste, cle, attr) {
    Array.prototype.forEach.call(liste, function (b) {
      b.addEventListener('click', function () {
        Array.prototype.forEach.call(liste, function (x) { x.setAttribute('aria-pressed', x === b ? 'true' : 'false'); });
        etat[cle] = b.getAttribute(attr); filtrer();
      });
    });
  }
  brancher(puces, 'd', 'data-v'); brancher(vbtns, 'e', 'data-e');
})();
</script>"""

CSS_PAGE = """
  /* ---- Page « L'actualité » ---- */
  .actu-hero{ padding: 30px 0 6px; }
  .actu-label{ font-family:"JetBrains Mono",monospace; font-size:.76rem; letter-spacing:.1em; text-transform:uppercase; color:var(--gold); font-weight:600; margin:0 0 10px; }
  .actu-hero h1{ font-family:"Fraunces",Georgia,serif; font-weight:600; font-size:2.3rem; line-height:1.14; margin:0 0 10px; text-wrap:balance; }
  .actu-maj{ font-family:"JetBrains Mono",monospace; font-size:.74rem; color:var(--paper-dim); margin:0; }
  .actu-bloc{ padding:22px 0 6px; border-top:1px solid var(--hairline); margin-top:22px; }
  .actu-vide{ color:var(--paper-dim); padding:26px 0; text-align:center; }

  /* Prochainement */
  .prochains{ list-style:none; margin:0; padding:0; display:grid; grid-template-columns:1fr 1fr; gap:8px 14px; }
  .prochains li{ display:flex; gap:12px; align-items:flex-start; background:var(--surface); border:1px solid var(--hairline); border-radius:10px; padding:10px 12px; }
  .pr-date{ flex:none; width:44px; text-align:center; font-family:"JetBrains Mono",monospace; font-size:.66rem; letter-spacing:.06em; text-transform:uppercase; color:var(--paper-dim); line-height:1.15; }
  .pr-date b{ display:block; font-family:"Fraunces",Georgia,serif; font-size:1.45rem; font-weight:600; color:var(--paper); letter-spacing:0; }
  .pr-txt{ font-size:.9rem; line-height:1.4; }
  .pr-txt .nw-tag{ display:block; width:max-content; margin-bottom:3px; }

  /* Filtres */
  .verdicts, .puces{ display:flex; gap:8px; overflow-x:auto; scrollbar-width:none; padding:2px 0 4px; }
  .verdicts::-webkit-scrollbar, .puces::-webkit-scrollbar{ display:none; }
  .puces{ margin-bottom:6px; }
  .vbtn{ flex:none; font:inherit; font-size:.8rem; color:var(--paper); background:var(--surface); border:1px solid var(--hairline); border-radius:8px; padding:7px 13px; cursor:pointer; white-space:nowrap; }
  .vbtn b{ font-family:"JetBrains Mono",monospace; font-size:.72rem; margin-left:6px; color:var(--paper-dim); }
  .vbtn:hover{ border-color:var(--gold); }
  .vbtn[aria-pressed="true"]{ border-color:var(--gold); background:var(--surface-2); }
  .vbtn.v-prevu b{ color:var(--gold); } .vbtn.v-traite b{ color:var(--favorable); } .vbtn.v-file b{ color:var(--stable); }
  .puce{ flex:none; font:inherit; font-size:.78rem; color:var(--paper-dim); background:transparent; border:1px solid var(--hairline); border-radius:99px; padding:5px 12px; cursor:pointer; white-space:nowrap; }
  .puce:hover{ border-color:var(--gold); color:var(--paper); }
  .puce[aria-pressed="true"]{ border-color:var(--gold); color:var(--ink); background:var(--gold); font-weight:600; }

  /* Jours et cartes */
  .actu-jour{ margin-top:20px; }
  .actu-jour[hidden], .nw[hidden]{ display:none; }
  .actu-jour-t{ font-family:"Fraunces",Georgia,serif; font-size:1.3rem; font-weight:600; margin:0 0 12px; display:flex; align-items:baseline; gap:12px; flex-wrap:wrap; }
  .actu-jour-t span{ font-family:"JetBrains Mono",monospace; font-size:.7rem; font-weight:500; color:var(--paper-dim); letter-spacing:.06em; text-transform:uppercase; }
  .actu-ancien > summary{ cursor:pointer; list-style:none; border-top:1px solid var(--hairline); padding-top:14px; }
  .actu-ancien > summary::-webkit-details-marker{ display:none; }
  .actu-ancien > summary .actu-jour-t{ margin:0 0 12px; }
  .actu-ancien > summary .actu-jour-t::after{ content:"+"; margin-left:auto; color:var(--gold); font-family:"JetBrains Mono",monospace; }
  .actu-ancien[open] > summary .actu-jour-t::after{ content:"–"; }
  .nw-grille{ display:grid; grid-template-columns:1fr 1fr; gap:12px; align-items:start; }
  .nw{ background:var(--surface); border:1px solid var(--hairline); border-radius:12px; overflow:hidden; display:flex; flex-direction:column; }
  .nw > :not(.fl){ margin-left:16px; margin-right:16px; }
  .nw-une{ margin-bottom:12px; background:var(--surface-2); }
  .nw-top{ display:flex; align-items:center; gap:8px; margin-top:12px; margin-bottom:6px; }
  .nw-tag{ font-family:"JetBrains Mono",monospace; font-size:.66rem; font-weight:700; letter-spacing:.05em; text-transform:uppercase; color:var(--gold); border:1px solid var(--hairline); border-radius:4px; padding:1px 7px; }
  .nw-heure{ margin-left:auto; font-family:"JetBrains Mono",monospace; font-size:.7rem; color:var(--paper-dim); }
  .nw-titre{ font-family:"Fraunces",Georgia,serif; font-weight:600; font-size:1.1rem; line-height:1.3; margin-top:0; margin-bottom:0; text-wrap:pretty; }
  .nw-une .nw-titre{ font-size:1.6rem; line-height:1.22; }
  .nw-clair{ margin-top:8px; margin-bottom:0; font-size:.92rem; line-height:1.5; color:var(--paper); }
  .nw-pied{ display:flex; flex-wrap:wrap; align-items:center; gap:6px 10px; margin-top:10px; margin-bottom:14px; }
  .nw-medias{ font-size:.78rem; color:var(--paper-dim); }
  .nw-liens{ display:flex; flex-wrap:wrap; gap:6px; }
  .nw-liens a{ font-size:.76rem; text-decoration:none; color:var(--paper); background:var(--ink); border:1px solid var(--hairline); border-radius:99px; padding:2px 10px; white-space:nowrap; }
  .nw-liens a:hover{ border-color:var(--gold); color:var(--gold); }
  .nw > .nw-titre:last-child{ margin-bottom:14px; }
  .nw > .nw-clair:last-child{ margin-bottom:14px; }

  /* Drapeau : Scénario couvre-t-il ce sujet, et quand ? */
  .fl{ margin:0; padding:8px 16px; display:flex; flex-wrap:wrap; align-items:baseline; gap:2px 12px; font-size:.86rem; line-height:1.35; }
  .fl b{ font-family:"JetBrains Mono",monospace; font-size:.72rem; font-weight:700; letter-spacing:.06em; text-transform:uppercase; }
  .fl-t{ font-size:.82rem; }
  .fl a{ color:inherit; }
  .fl-prevu{ background:var(--gold); color:var(--ink); }
  .fl-traite{ background:var(--favorable); color:var(--ink); }
  .fl-file{ background:var(--stable); color:var(--ink); }
  .fl-non{ background:var(--ink); color:var(--paper-dim); border-bottom:1px solid var(--hairline); }
  .fl-non b{ font-weight:600; }
  .vbtn.v-non b{ color:var(--paper-dim); }
  @media (max-width: 720px){
    .actu-hero h1{ font-size:1.75rem; }
    .prochains, .nw-grille{ grid-template-columns:1fr; }
    .nw-une .nw-titre{ font-size:1.35rem; }
  }
"""


def rendre_page(donnees: dict) -> str:
    gabarit = GABARIT.read_text(encoding="utf-8")
    d = date_iso(donnees["genere_le"])
    titre = "L'actualité du jour : tout ce qui a été détecté — Scénario"
    description = (f"Les sujets du moment, expliqués en deux phrases, avec la décision de Scénario : "
                   f"scénario prévu, publié ou non. Mis à jour le {jour_complet(d)}.")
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
    ap.add_argument("--sans-modele", action="store_true", help="n'appelle pas le modèle (titres de presse seulement)")
    args = ap.parse_args(argv)

    veille = charger_json(VEILLE, None)
    if not veille:
        print("data/veille-candidats.json introuvable ou illisible : rien à faire.", file=sys.stderr)
        return 1
    donnees = fusionner(charger_json(HISTORIQUE, {}), veille)
    if not args.sans_modele and not args.dry_run:
        n = expliquer(donnees)
        print(f"Explications obtenues : {n}")
    bilan = ", ".join(f"{j} : {len(v)}" for j, v in sorted(donnees["jours"].items(), reverse=True))
    print(f"Sujets par jour — {bilan}")
    if args.dry_run:
        return 0
    HISTORIQUE.write_text(json.dumps(donnees, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    SORTIE.write_text(rendre_page(donnees), encoding="utf-8")
    if SITEMAP.exists():
        SITEMAP.write_text(maj_sitemap(SITEMAP.read_text(encoding="utf-8"), donnees["genere_le"]), encoding="utf-8")
    print(f"Écrit : {HISTORIQUE.relative_to(ROOT)}, {SORTIE.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
