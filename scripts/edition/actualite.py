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
import difflib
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

# Les 7 matières officielles du site (themes/*.html, archives.html) : slug -> libellé court affiché.
DOMAINES = {
    "international": "International",
    "politique-institutions": "Politique",
    "economie-entreprises": "Économie",
    "sciences-environnement": "Sciences",
    "tech-numerique": "Tech",
    "culture-divertissement": "Culture",
    "sport": "Sport",
    "autre": "Autres actualités",
}
ORDRE_DOMAINES = list(DOMAINES)
# La veille range les sujets par registre éditorial ; on les rattache à la matière du site.
VEILLE_VERS_MATIERE = {"geopolitique": "international", "france": "politique-institutions", "economie": "economie-entreprises",
                       "sciences": "sciences-environnement", "culture": "culture-divertissement", "sport": "sport"}
# Anciens slugs encore présents dans archives.html.
ARCHIVES_VERS_MATIERE = {"geopolitique": "international", "economie": "economie-entreprises", "culture": "culture-divertissement",
                         "sciences": "sciences-environnement", "politique": "politique-institutions"}
MAX_PAR_JOUR = 8                         # cartes visibles par jour ; les autres sont repliées
ANCIENNETE_MAX = 30                      # au-delà, une édition ne se rattache plus à une actualité (jours)
RESUME_MAX = 260                         # une explication tient en 2 à 3 lignes
UNE_FORCEE = ROOT / "data" / "actualite-une.json"   # optionnel : {"id": "…"} pour forcer le sujet « À la une »
EXPORT = ROOT / "data" / "actualites.json"          # export à plat, un sujet par entrée

RAISONS_NON = {
    "theme": "thème déjà très présent",
    "stock": "programme complet",
    "fait": "fait ponctuel, sans issue ouverte",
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


def proche(a: str, b: str) -> bool:
    """Deux titres désignent très probablement le même sujet : égaux, début l'un de l'autre, ou assez de mots significatifs
    (5 lettres et plus) en commun, ou textes très proches. Plus souple que meme_titre, pour ne pas rater une édition déjà publiée."""
    if meme_titre(a, b):
        return True
    ka, kb = mots_cles(a), mots_cles(b)
    if ka and kb:
        commun = len(ka & kb)
        if commun >= 3 and commun / min(len(ka), len(kb)) >= 0.6:
            return True
    return difflib.SequenceMatcher(None, norm(a), norm(b)).ratio() >= 0.8


def titres_file() -> list[str]:
    """Titres des sujets de la file pas encore publiés (data/sujets.json)."""
    donnees = charger_json(ROOT / "data" / "sujets.json", {})
    titres = []
    for sec in donnees.get("sections") or []:
        for ent in sec.get("entrees") or []:
            if ent.get("type") == "sujet" and ent.get("statut") != "publie" and ent.get("titre"):
                titres.append(ent["titre"])
    return titres


def lien_sur(url: str) -> bool:
    return bool(re.match(r"https?://[^\s\"'<>]+$", url or ""))


def titre_page(date: str) -> str:
    """Titre exact (« headline ») de la page de l'édition : la veille le cite parfois tel quel, différent de celui de archives.html."""
    try:
        debut = (ROOT / "archives" / f"{date}.html").read_text(encoding="utf-8")[:30000]
    except OSError:
        return ""
    m = re.search(r'"headline"\s*:\s*"((?:[^"\\]|\\.)*)"', debut)
    return html.unescape(json.loads(f'"{m.group(1)}"')) if m else ""


def charger_archives() -> list[dict]:
    try:
        import connexes
        editions = connexes.charger_archives()
        for ed in editions:
            ed["titre_page"] = titre_page(ed["date"])
        return editions
    except Exception:        # sans archives, on ne sait pas dire « déjà traité » : on reste prudent
        return []


def charger_json(chemin: Path, defaut):
    try:
        return json.loads(chemin.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defaut


def domaine_du(cand: dict) -> str:
    d = cand.get("domaine")
    d = VEILLE_VERS_MATIERE.get(d, d)
    return d if d in DOMAINES and d != "autre" else "autre"


def domaine_archive(slug: str) -> str:
    slug = ARCHIVES_VERS_MATIERE.get(slug or "", slug or "")
    return slug if slug in DOMAINES and slug != "autre" else "autre"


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
            if (proche(e.get("titre", ""), ref) or proche(e.get("question", ""), ref)
                    or (e.get("titre_page") and proche(e["titre_page"], ref))):
                return {"etat": "traite", "date": e["date"], "titre": e.get("titre") or ref}
        date = prevu_pour(ref)
        if date:
            return {"etat": "prevu", "date": date, "titre": ref}
        if any(proche(t, ref) for t in titres_file()):
            return {"etat": "file", "date": None, "titre": ref}
        # Le pipeline dit « déjà connu » mais l'édition reste introuvable : jamais « à venir » (faux), on dit « déjà abordé ».
        return {"etat": "deja", "date": None, "titre": ref}
    if motif.startswith("porte 1"):
        return {"etat": "non", "raison": "media"}
    if motif.startswith("porte 5"):
        return {"etat": "non", "raison": "theme"}
    if motif.startswith(("porte 6", "limite")):
        return {"etat": "non", "raison": "stock"}
    return {"etat": "non", "raison": "fait"}


def date_actualite(recent: str, defaut: str) -> str:
    """Jour (heure de Paris) du dernier article du sujet ; à défaut, le jour du passage de la veille."""
    try:
        d = dt.datetime.fromisoformat(recent.replace("Z", "+00:00")).astimezone(dt.timezone.utc).replace(tzinfo=None)
    except (ValueError, AttributeError):
        return defaut
    return (d + dt.timedelta(hours=1)).date().isoformat()   # écart d'une heure : la date locale ne change qu'après 23 h UTC


def mots_cles(titre: str) -> set[str]:
    """Mots significatifs d'un titre (5 lettres et plus, sans accent) : de quoi reconnaître un même sujet."""
    return {m for m in norm(titre).split() if len(m) >= 5}


def articles_du_sujet(cand: dict) -> list[dict]:
    """La veille regroupe parfois deux événements sans rapport : on ne garde que l'article d'origine du titre
    et les articles qui partagent au moins un mot significatif (nom propre, lieu…) avec lui."""
    brut = (cand.get("titre_brut") or "").strip()
    cles = mots_cles(brut)
    gardes = []
    for a in cand.get("articles", []):
        t = (a.get("titre") or "").strip()
        if t == brut or (cles & mots_cles(t)):
            gardes.append(a)
    return gardes


def construire_item(cand: dict, prochains: list[dict], archives: list[dict] | None = None, jour: str = "") -> dict:
    archives = archives or []
    liens, vus, extraits = [], set(), []
    for a in articles_du_sujet(cand):
        u = a.get("lien")
        r = re.sub(r"\s+", " ", a.get("resume") or "").strip()
        if r and r not in extraits and not meme_titre(r, a.get("titre") or ""):
            extraits.append(r[:220])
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
        "extraits": extraits[:3],
        "contexte": re.sub(r"\s+", " ", str((cand.get("dossier") or {}).get("contexte") or "")).strip()[:RESUME_MAX],
        "recent": cand.get("date_la_plus_recente") or "",
        "date": date_actualite(cand.get("date_la_plus_recente") or "", jour),
        "couverture": couverture(cand, prochains, archives),
        "note": note_importance(cand),
    }


def note_importance(cand: dict) -> int:
    """Importance de 1 à 5 donnée par la veille (0 si le passage n'en contient pas : ancien format)."""
    try:
        n = int((cand.get("dossier") or {}).get("importance") or 0)
    except (TypeError, ValueError):
        return 0
    return n if 1 <= n <= 5 else 0


def item_deja_traite(entree: dict, archives: list[dict], jour: str = "") -> dict | None:
    """Sujet de la presse déjà couvert par une édition (la veille ne le classe plus : il n'a ni médias ni liens)."""
    titre, ref = (entree.get("titre_brut") or "").strip(), (entree.get("edition_existante") or "").strip()
    if not titre or not ref:
        return None
    for e in archives:
        if meme_titre(e.get("titre", ""), ref) or meme_titre(e.get("question", ""), ref):
            return {"id": norm(titre)[:80].replace(" ", "-"), "titre": titre, "domaine": domaine_archive(e.get("domaine", "")),
                    "score": 0.0, "medias": [], "liens": [], "recent": "", "date": jour,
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
        items.append(construire_item(c, prochains, archives, jour))
    for entree in veille.get("deja_traites") or []:
        it = item_deja_traite(entree, archives, jour)
        if it and it["id"] not in deja and all(x["id"] != it["id"] for x in items):
            items.append(it)
    for it in items:      # garde ce qui a déjà été expliqué lors d'un passage précédent du même jour
        ancien = anciens.get(it["id"])
        if ancien:
            memes_liens = [l["url"] for l in ancien.get("liens", [])] == [l["url"] for l in it["liens"]]
            if ancien.get("resume_source"):      # résumé de secours : on laisse le modèle retenter au prochain passage
                if ancien.get("titre_fr") and not it.get("titre_fr"):
                    it["titre_fr"] = ancien["titre_fr"]
            elif ancien.get("en_clair") and len(ancien["en_clair"]) <= RESUME_MAX and memes_liens:
                for cle in ("titre_fr", "en_clair", "matiere_modele"):
                    if ancien.get(cle):
                        it[cle] = ancien[cle]
            elif ancien.get("titre_fr") and not it.get("titre_fr"):     # titre traduit seul, sans explication
                it["titre_fr"] = ancien["titre_fr"]
            if it.get("domaine") == "autre" and ancien.get("domaine") in DOMAINES and ancien["domaine"] != "autre":
                it["domaine"] = ancien["domaine"]       # rubrique déjà attribuée par le modèle
    marquer_importance(items, une_forcee())
    jours[jour] = items
    gardes = sorted(jours, reverse=True)[:JOURS_CONSERVES]
    return {
        "version": 2,
        "genere_le": jour,
        "sources": veille.get("sources") or {},
        "prochains_sujets": prochains,
        "jours": {j: jours[j] for j in gardes},
    }


def marquer_importance(items: list[dict], forcee: str | None = None) -> None:
    """Pose `importance` ("haute" | "normale") et `une` (un seul sujet) sur les sujets d'un passage.
    Haute : bien noté par la veille (80 et plus) ou lié à un scénario prévu ou publié. Un sujet nommé dans
    data/actualite-une.json passe « À la une » sans toucher au HTML."""
    def poids(it):
        etat = (it.get("couverture") or {}).get("etat")
        return (it.get("note", 0), etat in ("prevu", "traite") and bool(it.get("liens")), it.get("score", 0))
    for it in items:
        etat = (it.get("couverture") or {}).get("etat")
        it["importance"] = "haute" if (it.get("note", 0) >= 4 or it.get("score", 0) >= 80
                                       or (etat in ("prevu", "traite") and it.get("liens"))) else "normale"
        it["une"] = False
    candidats = [it for it in items if it.get("liens")]
    choisi = next((it for it in candidats if forcee and it["id"] == forcee), None)
    if not choisi and candidats:
        choisi = max(candidats, key=lambda it: (it["importance"] == "haute", poids(it)))
    if choisi:
        choisi["une"], choisi["importance"] = True, "haute"


def une_forcee() -> str | None:
    d = charger_json(UNE_FORCEE, {})
    return d.get("id") if isinstance(d, dict) and isinstance(d.get("id"), str) else None


# ---------------------------------------------------------------- explications (modèle)

def textes_sources(it: dict) -> str:
    """Tout ce que la presse dit de ce sujet (titres, puis extraits des articles) : seule matière permise au modèle."""
    titres = [it["titre"]] + [l["titre"] for l in it["liens"] if l.get("titre") and l["titre"] != it["titre"]]
    lignes = [f"  - {t}" for t in titres[:4]] + [f"  · extrait : {x}" for x in (it.get("extraits") or [])[:3]]
    return "\n".join(lignes)


def prompt_explications(lot: list[dict], retours: dict | None = None, prudent: bool = False) -> str:
    retours = retours or {}
    blocs = []
    for it in lot:
        lignes = textes_sources(it)
        medias = ", ".join(it["medias"][:4]) or "médias non précisés"
        bloc = f"[{it['id']}] Médias : {medias}\n{lignes}"
        if it["id"] in retours:
            bloc += f"\n  ATTENTION, ta version précédente a été refusée : {retours[it['id']]} Réécris sans cet élément."
        blocs.append(bloc)
    forme = ("- \"en_clair\" : UNE seule phrase courte (180 caractères au plus) qui reformule fidèlement le titre et les extraits, "
             "sans rien ajouter ;\n" if prudent else
             "- \"en_clair\" : EXACTEMENT deux phrases courtes, 250 caractères au plus en tout. La première dit ce qui s'est passé. "
             "La seconde dit ce que cela change ou pourquoi cela compte ;\n")
    return (
        "Tu rédiges les fiches d'une page d'actualité française, lue par un public non spécialiste.\n"
        "Pour chaque sujet ci-dessous, tu reçois des titres de presse (parfois en anglais) et, souvent, des extraits d'articles. Tu renvoies :\n"
        "- \"titre\" : un titre français clair et factuel, 110 caractères au plus ;\n" + forme +
        "- \"matiere\" : la rubrique du sujet, UNE valeur parmi : international, politique-institutions, economie-entreprises, "
        "sciences-environnement, tech-numerique, culture-divertissement, sport.\n\n"
        "Règles strictes :\n"
        "- Le sujet est celui du PREMIER titre de chaque bloc : ignore tout titre ou extrait qui parle d'un autre événement.\n"
        "- Appuie-toi UNIQUEMENT sur les titres et extraits fournis pour CE sujet. N'ajoute aucun chiffre, nom, lieu, date, cause, "
        "auteur ni fait qui n'y figure pas. Traduis fidèlement les titres anglais.\n"
        "- Aucun superlatif ni comparaison (« le plus », « depuis des années », « historique ») sauf s'ils sont dans les titres.\n"
        "- La seconde phrase explique l'enjeu en termes généraux (ce qui est en jeu, ce qu'il faut suivre), "
        "sans introduire aucun fait nouveau.\n"
        "- Phrases simples, une idée par phrase, pas de jargon, pas de sigle épelé, pas de formule creuse.\n"
        "- Ne parle jamais de toi, d'intelligence artificielle ni de la source de ces consignes.\n\n"
        "Réponds par un JSON : {\"items\": [{\"id\": \"...\", \"titre\": \"...\", \"en_clair\": \"...\", \"matiere\": \"...\"}]} "
        "avec un élément par sujet, l'id recopié à l'identique.\n\n"
        "SUJETS :\n" + "\n\n".join(blocs)
    )


def prompt_verification(lot: list[dict]) -> str:
    blocs = []
    for it in lot:
        lignes = textes_sources(it)
        blocs.append(f"[{it['id']}]\nTitres de presse et extraits :\n{lignes}\nTitre proposé : {it['titre_fr']}\nExplication proposée : {it['en_clair']}")
    return (
        "Tu es relecteur factuel. Pour chaque sujet, compare le titre proposé et l'explication proposée aux titres de presse.\n"
        "Réponds ok=true UNIQUEMENT si chaque fait (chiffre, nom, lieu, cause, auteur, comparaison) du titre et de l'explication "
        "figure dans les titres ou extraits de presse, ou en est une traduction fidèle. Réponds ok=false dès qu'un fait, un adjectif de "
        "jugement ou une comparaison n'y figure pas, ou si le sens est déformé, ou si l'explication parle d'un autre événement "
        "que celui du premier titre. Au moindre doute : ok=false.\n\n"
        "Réponds par un JSON : {\"items\": [{\"id\": \"...\", \"ok\": true, \"probleme\": \"\"}]} "
        "avec un élément par sujet, l'id recopié à l'identique.\n\nSUJETS :\n" + "\n\n".join(blocs)
    )


def explication_valide(e: dict) -> bool:
    titre, clair = e.get("titre"), e.get("en_clair")
    return (isinstance(titre, str) and 15 <= len(titre.strip()) <= 160
            and isinstance(clair, str) and 40 <= len(clair.strip()) <= RESUME_MAX)


MOTS_EN = {"the", "of", "in", "to", "and", "for", "on", "with", "by", "at", "after", "as", "from", "is", "are", "was", "new",
           "its", "that", "this", "over", "into", "about", "what", "how", "why", "who", "has", "have", "will", "says", "say"}
MOTS_FR = {"le", "la", "les", "des", "du", "de", "un", "une", "et", "en", "pour", "dans", "qui", "que", "sur", "au", "aux",
           "est", "sont", "par", "avec", "ce", "cette", "ses", "son", "sa", "pas", "plus", "il", "elle", "ou", "à"}


def est_anglais(titre: str) -> bool:
    """Heuristique simple : plus de mots courants anglais que français (les titres de presse sont courts)."""
    mots = re.findall(r"[a-zà-ÿ']+", (titre or "").lower().replace("’", "'"))
    mots = [m.split("'")[-1] for m in mots]
    en = sum(m in MOTS_EN for m in mots)
    fr = sum(m in MOTS_FR for m in mots)
    return en > fr


def prompt_traduction(lot: list[dict]) -> str:
    blocs = "\n".join(f'- id={it["id"]} | {it["titre"]}' for it in lot)
    return ("Traduis en français ces titres de presse. Règles : traduction fidèle et naturelle, sans rien ajouter ni retirer, "
            "sans commentaire ; garde les noms propres ; mets les unités et les chiffres tels quels ; une seule phrase, "
            "sans point final inutile.\n\nTitres :\n" + blocs +
            '\n\nRéponds uniquement en JSON : {"items":[{"id":"…","titre":"…"}]}')


def traduire_titres(donnees: dict, appel=None, journal=print) -> int:
    """Donne un titre français à chaque sujet dont le titre de presse est anglais. Titre seul, sans explication."""
    a_faire = [it for it in sujets_du_jour(donnees) if not it.get("titre_fr") and est_anglais(it["titre"])]
    if not a_faire:
        return 0
    if appel is None:
        cle = os.environ.get("OPENROUTER_API_KEY")
        if not cle:
            journal("Pas de clé OPENROUTER_API_KEY : titres anglais non traduits.")
            return 0
        try:
            appel = _appel_modele(MODELE, cle)
        except Exception as err:        # noqa: BLE001
            journal(f"Modèle indisponible ({type(err).__name__}) : titres anglais non traduits.")
            return 0
    faits = 0
    for debut in range(0, len(a_faire), 20):
        lot = a_faire[debut:debut + 20]
        try:
            res = appel(prompt_traduction(lot))
        except Exception as err:        # noqa: BLE001 — jamais bloquant
            journal(f"Traduction : lot ignoré ({type(err).__name__}: {str(err)[:120]})")
            continue
        par_id = {str(x.get("id")): x for x in (res or {}).get("items", []) if isinstance(x, dict)}
        for it in lot:
            t = par_id.get(it["id"], {}).get("titre")
            if isinstance(t, str):
                t = re.sub(r"\s+", " ", t).strip()
                if 10 <= len(t) <= 200 and not est_anglais(t):
                    it["titre_fr"] = t
                    faits += 1
    journal(f"Titres traduits : {faits} sur {len(a_faire)}")
    return faits


def sujets_du_jour(donnees: dict) -> list[dict]:
    """Seuls les sujets du jour passent par le modèle : ceux des jours précédents sont figés (pas de nouvel appel payant)."""
    return list(donnees["jours"].get(donnees["genere_le"], []))


def prompt_domaines(lot: list[dict]) -> str:
    blocs = "\n".join(f'- id={it["id"]} | {it.get("titre_fr") or it["titre"]}' for it in lot)
    return ("Classe chaque titre de presse dans la rubrique la plus proche, parmi : international, politique-institutions, "
            "economie-entreprises, sciences-environnement, tech-numerique, culture-divertissement, sport. "
            "Choisis toujours UNE rubrique, même pour un fait divers : prends la plus proche "
            "(un attentat ou une guerre : international ; une affaire judiciaire française : politique-institutions ; "
            "un accident, une santé publique, la météo : sciences-environnement).\n\nTitres :\n" + blocs +
            '\n\nRéponds uniquement en JSON : {"items":[{"id":"…","matiere":"…"}]}')


def classer_domaines(donnees: dict, appel=None, journal=print) -> int:
    """Donne une rubrique du site à chaque sujet resté sans rubrique (« Autres actualités »)."""
    a_faire = [it for it in sujets_du_jour(donnees) if it.get("domaine") == "autre"]
    if not a_faire:
        return 0
    if appel is None:
        cle = os.environ.get("OPENROUTER_API_KEY")
        if not cle:
            journal("Pas de clé OPENROUTER_API_KEY : sujets sans rubrique laissés en « Autres actualités ».")
            return 0
        try:
            appel = _appel_modele(MODELE, cle)
        except Exception as err:        # noqa: BLE001
            journal(f"Modèle indisponible ({type(err).__name__}) : rubriques non attribuées.")
            return 0
    faits = 0
    for debut in range(0, len(a_faire), 25):
        lot = a_faire[debut:debut + 25]
        try:
            res = appel(prompt_domaines(lot))
        except Exception as err:        # noqa: BLE001 — jamais bloquant
            journal(f"Rubriques : lot ignoré ({type(err).__name__}: {str(err)[:120]})")
            continue
        par_id = {str(x.get("id")): x for x in (res or {}).get("items", []) if isinstance(x, dict)}
        for it in lot:
            m = par_id.get(it["id"], {}).get("matiere")
            if m in DOMAINES and m != "autre":
                it["domaine"] = m
                faits += 1
    journal(f"Rubriques attribuées : {faits} sur {len(a_faire)}")
    return faits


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
    a_faire = [it for it in sujets_du_jour(donnees) if not it.get("en_clair") and (it.get("liens") or it.get("couverture", {}).get("etat") in ("traite", "deja"))]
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
    for tour in (1, 2, 3):                # nouvel essai avec le motif du refus ; le dernier, en une phrase prudente
        if not restants:
            break
        suivants = []
        for debut in range(0, len(restants), LOT):
            lot = restants[debut:debut + LOT]
            try:
                res = appel(prompt_explications(lot, retours, prudent=(tour == 3)))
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
                    m = (par_id.get(it["id"]) or {}).get("matiere")
                    if m in DOMAINES and m != "autre":
                        it["matiere_modele"] = m
                        if it.get("domaine") == "autre":      # le modèle ne tranche que les sujets sans rubrique
                            it["domaine"] = m
                    faits += 1
                else:
                    probleme = str((v or {}).get("probleme") or "fait non présent dans les titres.").strip()[:240]
                    retours[it["id"]] = probleme
                    suivants.append(it)
        restants = suivants
    refuses = len(restants)
    journal(f"Explications confirmées : {faits} · refusées à la relecture : {refuses}")
    return faits


def resume_de_secours(it: dict) -> str:
    """Dernier recours, sans modèle : le début de l'extrait de l'article (texte du média lui-même, jamais réécrit),
    coupé à la fin d'une phrase. Vide s'il n'y a aucun extrait exploitable."""
    for x in it.get("extraits") or []:
        t = re.sub(r"\s+", " ", x).strip()
        if len(t) < 40:
            continue
        if len(t) > RESUME_MAX:
            coupe = max(t.rfind(". ", 0, RESUME_MAX), t.rfind("? ", 0, RESUME_MAX), t.rfind("! ", 0, RESUME_MAX))
            t = t[:coupe + 1] if coupe >= 40 else t[:RESUME_MAX].rsplit(" ", 1)[0] + "…"
        return t
    ctx = re.sub(r"\s+", " ", it.get("contexte") or "").strip()       # contexte écrit par la veille à partir des mêmes articles
    if len(ctx) >= 40:
        return ctx if len(ctx) <= RESUME_MAX else ctx[:RESUME_MAX].rsplit(" ", 1)[0] + "…"
    if (it.get("couverture") or {}).get("etat") in ("traite", "deja") and not it.get("liens"):
        return "Une édition de Scénario traite déjà ce sujet de fond."
    return ""


def toujours_un_resume(donnees: dict, journal=print) -> int:
    """Chaque carte du jour doit porter un résumé. Après les essais du modèle, on retombe sur l'extrait du média ;
    à défaut, sur la question ou le contexte du dossier de la veille. Renvoie le nombre de sujets encore sans résumé."""
    sans = 0
    for it in sujets_du_jour(donnees):
        if it.get("en_clair"):
            continue
        t = resume_de_secours(it)
        if t:
            it["en_clair"], it["resume_source"] = t, True
        else:
            sans += 1
    journal(f"Sujets du jour sans résumé : {sans}")
    return sans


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
    if c.get("etat") == "traite" and c.get("date"):
        try:
            jour = date_iso(item.get("date") or "")
        except (ValueError, TypeError):
            jour = aujourdhui
        if (jour - date_iso(c["date"])).days > ANCIENNETE_MAX:     # édition trop ancienne : une nouvelle actualité, pas la même
            c = {"etat": "ancien", "date": c["date"], "titre": c.get("titre", "")}
    return c


STATUTS = {"traite": "publie", "deja": "publie", "prevu": "prevu", "file": "veille", "non": "veille", "ancien": "veille"}
SANS_SCENARIO = ("non", "ancien")        # états sans scénario associé (filtre « Sans scénario »)


def date_longue(iso: str) -> str:
    try:
        d = date_iso(iso)
    except (ValueError, TypeError):
        return ""
    return f"{'1er' if d.day == 1 else d.day} {MOIS[d.month - 1]} {d.year}"     # ex. « 6 décembre 2026 »


def statut_scenario(c: dict) -> str:
    """Pied de fiche : le sujet va-t-il sur Scénario (déjà publié, prévu un jour précis, ou à venir) ou non ?"""
    etat, titre = c.get("etat"), c.get("titre") or ""
    sous = f'<span class="st-t">{typo(titre)}</span>' if titre else ""
    if etat == "traite":
        quand = jour_long(date_iso(c["date"]))
        return ('<div class="st st-publie"><div class="st-corps"><b>Sur Scénario · publié</b>'
                f'<span class="st-q">Édition du {e(quand)}</span>{sous}</div>'
                f'<a class="st-btn" href="archives/{e(c["date"])}.html">Lire le scénario</a></div>')
    if etat == "deja":
        return ('<div class="st st-publie"><div class="st-corps"><b>Sur Scénario · déjà abordé</b>'
                f'<span class="st-q">Sujet déjà traité dans une édition</span>{sous}</div></div>')
    if etat == "prevu":
        return ('<div class="st st-prevu"><div class="st-corps">'
                f'<b>Sur Scénario · prévu le {e(jour_long(date_iso(c["date"])))}</b>{sous}</div></div>')
    if etat == "file":
        return f'<div class="st st-file"><div class="st-corps"><b>Sur Scénario · à venir</b><span class="st-q">Date pas encore fixée</span>{sous}</div></div>'
    if etat == "ancien":
        quand = date_longue(c["date"])
        return ('<div class="st st-veille"><div class="st-corps"><b>Nouveau développement · pas encore de scénario</b>'
                f'<span class="st-q">Notre dernière édition sur ce sujet date du {e(quand)}.</span></div>'
                f'<a class="st-btn st-btn-sec" href="archives/{e(c["date"])}.html">Relire cette édition</a></div>')
    raison = RAISONS_NON.get(c.get("raison"), RAISONS_NON["fait"])
    return f'<div class="st st-veille"><div class="st-corps"><b>Pas de scénario pour l\'instant</b><span class="st-q">{e(raison)}</span></div></div>'


def carte(item: dict, aujourdhui: dt.date, une: bool = False) -> str:
    dom = item["domaine"]
    c = verdict(item, aujourdhui)
    titre = item.get("titre_fr") or item["titre"]
    medias = item["medias"]
    date = item.get("date") or ""
    h = [f'<article class="nw{" nw-une" if une else ""}" data-domaine="{e(dom)}" data-etat="{e(c["etat"])}" '
         f'data-statut="{STATUTS[c["etat"]]}" data-sc="{"non" if c["etat"] in SANS_SCENARIO else "oui"}" data-id="{e(item["id"])}" id="n-{e(item["id"])}">',
         '<div class="nw-meta">', f'<span class="nw-tag">{e(DOMAINES[dom])}</span>']
    if date and date_longue(date):
        h.append(f'<time class="nw-date" datetime="{e(date)}">{e(date_longue(date))}</time>')
    note = item.get("note") or 0
    if note:
        h.append(f'<span class="nw-imp" title="Importance {note} sur 5" aria-label="Importance {note} sur 5">'
                 f'<span class="nw-imp-n">Importance</span>{"●" * note}<i>{"●" * (5 - note)}</i></span>')
    h.append("</div>")
    h.append(f'<h3 class="nw-titre">{typo(titre)}</h3>')
    if item.get("en_clair"):
        h.append(f'<p class="nw-resume">{typo(item["en_clair"])}</p>')
    pied = []
    if medias:
        pied.append(f'<span class="nw-source">Source : {e(", ".join(medias[:3]) + (" …" if len(medias) > 3 else ""))}</span>')
    liens = "".join(f'<a href="{e(l["url"])}" target="_blank" rel="noopener noreferrer">{e(l["source"])} ↗</a>'
                    for l in item["liens"])
    if liens:
        pied.append(f'<span class="nw-liens">{liens}</span>')
    if pied:
        h.append(f'<div class="nw-pied">{"".join(pied)}</div>')
    h.append(statut_scenario(c))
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
        dom = {"actualite_francaise": "Politique", "geopolitique": "International", "economie": "Économie", "sciences": "Sciences",
               "culture": "Culture", "sport": "Sport"}.get(p.get("section"), "Carte blanche")
        lignes.append(
            f'<li><time class="pr-date" datetime="{e(p["date"])}"><b>{e(num)}</b>{e(jc)}</time>'
            f'<span class="pr-txt"><span class="nw-tag">{e(dom)}</span>{typo(p.get("titre", ""))}</span></li>')
    if not lignes:
        return ""
    return ('<section class="actu-bloc" id="prochainement" aria-labelledby="t-pr"><div class="wrap">'
            '<h2 class="actu-label" id="t-pr">Prochainement dans Scénario</h2>'
            f'<ol class="prochains">{"".join(lignes[:7])}</ol></div></section>')


def tri_chrono(items: list[dict]) -> list[dict]:
    """Du plus récent au plus ancien (heure du dernier article), puis par note de la veille."""
    return sorted(items, key=lambda x: (x.get("recent") or "", x.get("score", 0)), reverse=True)


def tri_jour(items: list[dict]) -> list[dict]:
    """Ordre d'un jour : les plus importantes d'abord (note de 5 à 1), puis celles qui ont un scénario, puis les plus récentes."""
    return sorted(tri_chrono(items), key=lambda x: (-(x.get("note") or 0), x.get("couverture", {}).get("etat") in ("non", "ancien")))


def texte_compteur(total: int, avec: int) -> str:
    """Compteur sans ambiguïté : le total, puis combien ont un scénario (le libellé « Scénario » est juste à côté)."""
    pl = "s" if total > 1 else ""
    return f"{total} actualité{pl}, dont {avec} avec scénario"


def rendre_contenu(donnees: dict) -> str:
    aujourdhui = date_iso(donnees["genere_le"])
    jours = sorted(donnees["jours"], reverse=True)
    sources = donnees.get("sources") or {}
    une = next((it for it in donnees["jours"][jours[0]] if it.get("une")), None) if jours else None
    presents = {it["domaine"] for j in jours for it in donnees["jours"][j] if not (it is une)}
    total = sum(len(donnees["jours"][j]) for j in jours) - (1 if une else 0)
    avec = sum(1 for j in jours for it in donnees["jours"][j]
               if it is not une and verdict(it, aujourdhui)["etat"] not in SANS_SCENARIO)

    options_dom = '<option value="tous">Tous les domaines</option>' + "".join(
        f'<option value="{k}">{e(DOMAINES[k])}</option>' for k in ORDRE_DOMAINES if k in presents)
    h = ['<main id="contenu">',
         '<section class="hero actu-hero"><div class="wrap">',
         '<p class="actu-label">Ce que dit la presse</p>',
         "<h1>L'actualité</h1>",
         '<p class="actu-sous">Ce que la presse raconte, expliqué en deux phrases, et ce que Scénario en fait : '
         'un scénario publié, prévu, ou pas encore.</p>',
         f'<p class="actu-maj">Mise à jour le <time datetime="{e(donnees["genere_le"])}">{e(jour_complet(aujourdhui))}</time> · '
         f'{e(f"{int(sources.get("articles_lus") or 0):,}".replace(",", " "))} articles lus</p>',
         "</div></section>"]
    if une:
        h.append('<section class="actu-bloc actu-une" id="a-la-une" aria-labelledby="t-un"><div class="wrap">'
                 '<h2 class="actu-label" id="t-un">À la une</h2>' + carte(une, aujourdhui, une=True) + "</div></section>")

    h.append('<section class="actu-bloc" id="le-fil" aria-labelledby="t-fil"><div class="wrap">')
    h.append('<h2 class="actu-label" id="t-fil">Toutes les actualités</h2>')
    h.append('<div class="filtres" role="search" aria-label="Filtrer les actualités">'
             f'<label class="ff"><span>Domaine</span><select id="f-domaine">{options_dom}</select></label>'
             '<div class="ff"><span>Scénario</span><div class="seg" role="group" aria-label="Filtrer selon Scénario">'
             '<button type="button" class="seg-b" data-sc="tous" aria-pressed="true">Toutes</button>'
             '<button type="button" class="seg-b" data-sc="oui" aria-pressed="false">Avec scénario</button>'
             '<button type="button" class="seg-b" data-sc="non" aria-pressed="false">Sans scénario</button></div></div>'
             f'<p class="compteur" id="compteur" aria-live="polite" data-total="{total}">{e(texte_compteur(total, avec))}</p></div>')
    if not total:
        h.append('<p class="actu-vide">Aucune actualité pour le moment.</p>')
    for rang, j in enumerate(jours):
        d = date_iso(j)
        items = tri_jour([it for it in donnees["jours"][j] if it is not une])
        if not items:
            continue
        titre_jour = f'{e(etiquette_jour(d, aujourdhui))}<span>{len(items)} actualité{"s" if len(items) > 1 else ""}</span>'
        grille = '<div class="nw-grille">' + "".join(carte(it, aujourdhui) for it in items[:MAX_PAR_JOUR]) + "</div>"
        reste = items[MAX_PAR_JOUR:]
        if reste:
            grille += (f'<details class="nw-reste"><summary>Voir les {len(reste)} autre{"s" if len(reste) > 1 else ""} '
                       f'actualité{"s" if len(reste) > 1 else ""} du jour</summary><div class="nw-grille">'
                       + "".join(carte(it, aujourdhui) for it in reste) + "</div></details>")
        h.append(f'<section class="actu-jour" data-jour="{e(j)}"><h3 class="actu-jour-t">{titre_jour}</h3>{grille}</section>')
    h.append('<p class="actu-vide" id="filtre-vide" hidden>Aucune actualité pour ces filtres.</p>')
    h.append("</div></section></main>")
    h.append(JS_FILTRE)
    return "\n".join(x for x in h if x)


def export_plat(donnees: dict) -> list[dict]:
    """data/actualites.json : un sujet par entrée, du plus récent au plus ancien, champs stables pour tout autre usage."""
    aujourdhui = date_iso(donnees["genere_le"])
    sortie = []
    for j in sorted(donnees["jours"], reverse=True):
        for it in tri_chrono(donnees["jours"][j]):
            c = verdict(it, aujourdhui)
            existe = c["etat"] == "traite"
            ancien = c["etat"] == "ancien"
            entree = {
                "id": it["id"], "titre": it.get("titre_fr") or it["titre"], "titre_presse": it["titre"],
                "domaine": DOMAINES[it["domaine"]], "domaine_slug": it["domaine"], "date": it.get("date") or j,
                "resume": it.get("en_clair") or "", "source": ", ".join(it["medias"][:3]),
                "liens": [l["url"] for l in it["liens"]],
                "une": bool(it.get("une")) and j == donnees["genere_le"], "importance": it.get("importance", "normale"), "importance_note": it.get("note") or None,
                "scenario_existe": existe, "scenario_url": f"archives/{c['date']}.html" if existe else None,
                "scenario_statut": STATUTS[c["etat"]], "scenario_date": None if ancien else c.get("date"),
            }
            if ancien:
                entree["scenario_precedent_url"] = f"archives/{c['date']}.html"
            if it.get("trajectoire_impactee"):
                entree["trajectoire_impactee"] = it["trajectoire_impactee"]
            sortie.append(entree)
    return sortie


def json_ld(donnees: dict) -> str:
    items = []
    jour = sorted(donnees["jours"], reverse=True)[:1]
    n = 0
    for j in jour:
        for it in tri_chrono(donnees["jours"][j])[:10]:
            n += 1
            items.append({"@type": "ListItem", "position": n, "name": it.get("titre_fr") or it["titre"],
                          "url": it["liens"][0]["url"] if it["liens"] else URL})
    page = {"@type": "CollectionPage", "name": "L'actualité — Scénario", "url": URL, "inLanguage": "fr",
            "dateModified": donnees["genere_le"],
            "isPartOf": {"@type": "WebSite", "name": "Scénario", "url": "https://lesscenarios.fr/"},
            "mainEntity": {"@type": "ItemList", "itemListElement": items}}
    fil = {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Accueil", "item": "https://lesscenarios.fr/"},
        {"@type": "ListItem", "position": 2, "name": "L'actualité", "item": URL}]}
    data = {"@context": "https://schema.org", "@graph": [page, fil]}
    return '<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False).replace("</", "<\\/") + "</script>"


JS_FILTRE = """<script>
(function () {
  var sd = document.getElementById('f-domaine'), cpt = document.getElementById('compteur');
  var boutons = Array.prototype.slice.call(document.querySelectorAll('.seg-b'));
  if (!sd || !boutons.length) return;
  var sc = 'tous';
  cpt.setAttribute('data-initial', cpt.textContent);
  function filtrer() {
    var n = 0;
    Array.prototype.forEach.call(document.querySelectorAll('#le-fil .nw'), function (c) {
      var ok = (sd.value === 'tous' || c.getAttribute('data-domaine') === sd.value) &&
               (sc === 'tous' || c.getAttribute('data-sc') === sc);
      c.hidden = !ok; if (ok) n++;
    });
    var filtre = sd.value !== 'tous' || sc !== 'tous';
    Array.prototype.forEach.call(document.querySelectorAll('#le-fil .actu-jour'), function (j) {
      j.hidden = !j.querySelector('.nw:not([hidden])');
    });
    Array.prototype.forEach.call(document.querySelectorAll('#le-fil details.nw-reste'), function (d) {
      d.hidden = !d.querySelector('.nw:not([hidden])');
      if (filtre && !d.hidden) d.open = true;
    });
    var pl = n > 1 ? 's' : '';
    if (!filtre) cpt.textContent = cpt.getAttribute('data-initial');
    else cpt.textContent = n + ' actualité' + pl + (sc === 'oui' ? ' avec scénario' : sc === 'non' ? ' sans scénario' : ' affichée' + pl);
    var vide = document.getElementById('filtre-vide'); if (vide) vide.hidden = n > 0;
  }
  boutons.forEach(function (b) {
    b.addEventListener('click', function () {
      sc = b.getAttribute('data-sc');
      boutons.forEach(function (x) { x.setAttribute('aria-pressed', x === b ? 'true' : 'false'); });
      filtrer();
    });
  });
  sd.addEventListener('change', filtrer);
})();
</script>"""

CSS_PAGE = """
  /* ---- Page « L'actualité » ---- */
  .actu-hero{ padding: 30px 0 6px; }
  .actu-label{ font-family:"JetBrains Mono",monospace; font-size:.76rem; letter-spacing:.1em; text-transform:uppercase; color:var(--gold); font-weight:600; margin:0 0 10px; }
  .actu-hero h1{ font-family:"Fraunces",Georgia,serif; font-weight:600; font-size:2.3rem; line-height:1.14; margin:0 0 10px; text-wrap:balance; }
  .actu-sous{ font-size:1rem; line-height:1.5; max-width:60ch; margin:0 0 10px; color:var(--paper-dim); text-wrap:pretty; }
  .actu-maj{ font-family:"JetBrains Mono",monospace; font-size:.74rem; color:var(--paper-dim); margin:0; }
  .actu-bloc{ padding:22px 0 6px; border-top:1px solid var(--hairline); margin-top:22px; scroll-margin-top:70px; }
  .actu-vide{ color:var(--paper-dim); padding:26px 0; text-align:center; }

  /* Prochainement */
  .prochains{ list-style:none; margin:0; padding:0; display:grid; grid-template-columns:1fr 1fr; gap:8px 14px; }
  .prochains li{ display:flex; gap:12px; align-items:flex-start; background:var(--surface); border:1px solid var(--hairline); border-radius:10px; padding:10px 12px; }
  .pr-date{ flex:none; width:44px; text-align:center; font-family:"JetBrains Mono",monospace; font-size:.66rem; letter-spacing:.06em; text-transform:uppercase; color:var(--paper-dim); line-height:1.15; }
  .pr-date b{ display:block; font-family:"Fraunces",Georgia,serif; font-size:1.45rem; font-weight:600; color:var(--paper); letter-spacing:0; }
  .pr-txt{ font-size:.9rem; line-height:1.4; }
  .pr-txt .nw-tag{ display:block; width:max-content; margin-bottom:3px; }

  /* Filtres */
  .filtres{ display:flex; flex-wrap:wrap; align-items:flex-end; gap:12px 14px; margin:0 0 6px; }
  .ff{ display:flex; flex-direction:column; gap:4px; min-width:0; }
  .ff span{ font-family:"JetBrains Mono",monospace; font-size:.66rem; letter-spacing:.08em; text-transform:uppercase; color:var(--paper-dim); }
  .ff select{ font:inherit; font-size:.88rem; color:var(--paper); background:var(--surface); border:1px solid var(--hairline); border-radius:8px; padding:9px 12px; min-height:40px; max-width:100%; }
  .ff select:focus-visible{ outline:2px solid var(--gold); outline-offset:2px; }
  .seg{ display:inline-flex; border:1px solid var(--hairline); border-radius:8px; overflow:hidden; background:var(--surface); max-width:100%; }
  .seg-b{ font:inherit; font-size:.84rem; color:var(--paper-dim); background:none; border:0; border-right:1px solid var(--hairline); padding:9px 14px; min-height:40px; cursor:pointer; white-space:nowrap; }
  .seg-b:last-child{ border-right:0; }
  .seg-b[aria-pressed="true"]{ color:var(--ink); background:var(--gold); font-weight:600; }
  .seg-b:focus-visible{ outline:2px solid var(--gold); outline-offset:-2px; }
  .compteur{ margin:0 0 0 auto; font-family:"JetBrains Mono",monospace; font-size:.76rem; color:var(--paper-dim); align-self:center; }

  /* Jours et fiches */
  .actu-jour{ margin-top:20px; }
  .actu-jour[hidden], .nw[hidden]{ display:none; }
  .actu-jour-t{ font-family:"Fraunces",Georgia,serif; font-size:1.3rem; font-weight:600; margin:0 0 12px; display:flex; align-items:baseline; gap:12px; flex-wrap:wrap; }
  .actu-jour-t span{ font-family:"JetBrains Mono",monospace; font-size:.7rem; font-weight:500; color:var(--paper-dim); letter-spacing:.06em; text-transform:uppercase; }
  .actu-ancien > summary{ cursor:pointer; list-style:none; border-top:1px solid var(--hairline); padding-top:14px; }
  .actu-ancien > summary::-webkit-details-marker{ display:none; }
  .actu-ancien > summary:focus-visible{ outline:2px solid var(--gold); outline-offset:2px; }
  .actu-ancien > summary .actu-jour-t::after{ content:"+"; margin-left:auto; color:var(--gold); font-family:"JetBrains Mono",monospace; }
  .actu-ancien[open] > summary .actu-jour-t::after{ content:"–"; }
  .nw-grille{ display:grid; grid-template-columns:1fr 1fr; gap:14px; align-items:stretch; }
  .nw{ background:var(--surface); border:1px solid var(--hairline); border-radius:12px; overflow:hidden; display:flex; flex-direction:column; }
  .nw > :not(.st){ margin-left:18px; margin-right:18px; }
  .nw-meta{ display:flex; align-items:center; gap:10px; margin-top:16px; margin-bottom:8px; flex-wrap:wrap; }
  .nw-tag{ font-family:"JetBrains Mono",monospace; font-size:.66rem; font-weight:700; letter-spacing:.05em; text-transform:uppercase; color:var(--gold); border:1px solid var(--hairline); border-radius:4px; padding:1px 7px; white-space:nowrap; }
  .nw-date{ font-family:"JetBrains Mono",monospace; font-size:.72rem; color:var(--paper-dim); }
  .nw-titre{ font-family:"Fraunces",Georgia,serif; font-weight:600; font-size:1.12rem; line-height:1.3; margin-top:0; margin-bottom:0; text-wrap:pretty; }
  .nw-resume{ margin-top:8px; margin-bottom:0; font-size:.92rem; line-height:1.5; }
  .nw-pied{ display:flex; flex-wrap:wrap; align-items:center; gap:6px 10px; margin-top:12px; margin-bottom:16px; }
  .nw-source{ font-size:.76rem; color:var(--paper-dim); }
  .nw-liens{ display:flex; flex-wrap:wrap; gap:6px; }
  .nw-liens a{ font-size:.74rem; text-decoration:none; color:var(--paper-dim); border:1px solid var(--hairline); border-radius:99px; padding:2px 10px; white-space:nowrap; }
  .nw-liens a:hover{ border-color:var(--gold); color:var(--gold); }
  .nw > .nw-titre:last-of-type{ margin-bottom:16px; }
  .nw-une{ background:var(--surface-2); border-color:var(--gold); }
  /* Ce qui va sur Scénario ressort : liseré de couleur, pastille, bandeau plein. Le reste est plus discret. */
  .nw[data-sc="oui"]{ border-width:2px; }
  .nw[data-statut="publie"]{ border-color:var(--favorable); }
  .nw[data-statut="prevu"]{ border-color:var(--gold); }
  .nw[data-etat="file"]{ border-color:var(--stable); }
  .nw[data-sc="non"]:not(.nw-une){ background:transparent; }
  .nw[data-sc="non"] .nw-titre{ color:var(--paper-dim); font-size:1.02rem; }
  .nw[data-sc="non"] .nw-resume{ font-size:.88rem; color:var(--paper-dim); }
  .nw{ scroll-margin-top:84px; }
  .nw-reste{ margin-top:14px; }
  .nw-reste[hidden]{ display:none; }
  .nw-reste > summary{ cursor:pointer; list-style:none; font-size:.86rem; font-weight:600; color:var(--gold); border:1px solid var(--hairline); border-radius:8px; padding:10px 14px; text-align:center; margin-bottom:14px; }
  .nw-reste > summary::-webkit-details-marker{ display:none; }
  .nw-reste > summary:focus-visible{ outline:2px solid var(--gold); outline-offset:2px; }
  .nw-reste[open] > summary{ color:var(--paper-dim); }
  .nw-imp{ font-size:.62rem; letter-spacing:.12em; color:var(--gold); white-space:nowrap; }
  .nw-imp i{ font-style:normal; color:var(--hairline); }
  .nw-imp-n{ font-family:"JetBrains Mono",monospace; font-size:.62rem; letter-spacing:.06em; text-transform:uppercase; color:var(--paper-dim); margin-right:6px; }
  .nw-flag{ margin-left:auto; font-family:"JetBrains Mono",monospace; font-size:.68rem; font-weight:700; letter-spacing:.05em; text-transform:uppercase; border-radius:99px; padding:3px 10px; color:var(--ink); white-space:nowrap; }
  .nw-flag-publie{ background:var(--favorable); }
  .nw-flag-prevu{ background:var(--gold); }
  .nw-flag-file{ background:var(--stable); }
  .nw-une > :not(.st){ margin-left:26px; margin-right:26px; }
  .nw-une .nw-meta{ margin-top:24px; }
  .nw-une .nw-titre{ font-size:1.9rem; line-height:1.2; max-width:30ch; }
  .nw-une .nw-resume{ font-size:1.02rem; max-width:62ch; margin-top:12px; }
  .nw-une .nw-pied{ margin-bottom:22px; }

  /* Statut du scénario : existe-t-il, est-il prévu, ou le sujet reste-t-il en veille ? */
  .st{ margin-top:auto; padding:11px 18px; display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:8px 14px; border-top:1px solid var(--hairline); }
  .nw-une .st{ padding:14px 26px; }
  .st-corps{ display:flex; flex-direction:column; gap:1px; min-width:0; }
  .st b{ font-family:"JetBrains Mono",monospace; font-size:.72rem; font-weight:700; letter-spacing:.06em; text-transform:uppercase; }
  .st-q{ font-size:.82rem; }
  .st-t{ font-size:.78rem; opacity:.85; }
  .st-btn{ font-size:.82rem; font-weight:600; text-decoration:none; color:var(--ink); background:var(--ink); border-radius:6px; padding:7px 14px; white-space:nowrap; }
  .st-btn:hover{ opacity:.88; }
  .st-btn:focus-visible{ outline:2px solid var(--ink); outline-offset:2px; }
  .st-publie{ background:var(--favorable); color:var(--ink); }
  .st-publie .st-btn{ color:var(--paper); }
  .st-prevu{ background:var(--gold); color:var(--ink); }
  .st-file{ background:var(--stable); color:var(--ink); }
  .st-btn-sec{ background:transparent; color:var(--paper-dim); border:1px solid var(--hairline); }
  .st-veille{ background:transparent; color:var(--paper-dim); }
  .st-veille .st-btn{ color:var(--paper-dim); }
  .st-veille b{ font-weight:600; }
  @media (max-width: 720px){
    .actu-hero h1{ font-size:1.8rem; }
    .prochains, .nw-grille{ grid-template-columns:1fr; }
    .compteur{ margin-left:0; width:100%; }
    .ff{ flex:1 1 100%; }
    .ff select{ width:100%; }
    .seg{ display:grid; grid-template-columns:repeat(3,1fr); width:100%; }
    .seg-b{ padding:9px 6px; font-size:.82rem; white-space:normal; line-height:1.2; }
    .nw-une > :not(.st){ margin-left:18px; margin-right:18px; }
    .nw-une .nw-titre{ font-size:1.45rem; }
    .nw-une .st{ padding:12px 18px; }
  }
"""


def rendre_page(donnees: dict) -> str:
    gabarit = GABARIT.read_text(encoding="utf-8")
    d = date_iso(donnees["genere_le"])
    titre = "L'actualité du jour expliquée, avec les scénarios associés — Scénario"
    description = (f"Les actualités du moment par domaine, expliquées en deux phrases, avec pour chacune le scénario associé : publié, prévu ou pas encore. "
                   f"Mise à jour le {jour_complet(d)}.")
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
        traduire_titres(donnees)
        classer_domaines(donnees)
        n = expliquer(donnees)
        print(f"Explications obtenues : {n}")
    toujours_un_resume(donnees)
    for j in donnees["jours"].values():
        for it in j:
            if (it.get("couverture") or {}).get("etat") == "deja":
                print(f"ATTENTION : doublon sans édition retrouvée — « {it['couverture'].get('titre', '')[:90]} » (à rapprocher à la main)")
    bilan = ", ".join(f"{j} : {len(v)}" for j, v in sorted(donnees["jours"].items(), reverse=True))
    print(f"Sujets par jour — {bilan}")
    if args.dry_run:
        return 0
    HISTORIQUE.write_text(json.dumps(donnees, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    SORTIE.write_text(rendre_page(donnees), encoding="utf-8")
    EXPORT.write_text(json.dumps(export_plat(donnees), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if SITEMAP.exists():
        SITEMAP.write_text(maj_sitemap(SITEMAP.read_text(encoding="utf-8"), donnees["genere_le"]), encoding="utf-8")
    print(f"Écrit : {HISTORIQUE.relative_to(ROOT)}, {SORTIE.relative_to(ROOT)}")
    try:                                   # flux RSS et encadré de l'accueil : jamais bloquants
        import actualite_diffusion as diffusion
        diffusion.ecrire_flux(donnees)
        diffusion.mettre_a_jour_accueil(donnees)
        print("Écrit : feed-actualite.xml, encadré « L'actualité » de l'accueil")
    except Exception as err:        # noqa: BLE001
        print(f"Diffusion (flux, accueil) ignorée : {type(err).__name__}: {err}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
