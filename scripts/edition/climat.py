#!/usr/bin/env python3
"""Climat des nouvelles : un score de 0 à 100 tiré des actualités du jour (prudence ↔ appétit pour le risque).

Principe : les faits deviennent des nouvelles, les nouvelles sont lues par les investisseurs, qui achètent ou vendent.
On lit donc les nouvelles du jour. Ce n'est PAS une lecture des cours : c'est le climat qui peut les influencer.
Indicateur d'information, jamais un conseil d'investissement. Aucun modèle n'est appelé : tout est calculé par des règles lisibles ci-dessous.

Pour chaque sujet (titre + résumé) :
  sens  : fonction binaire sur les mots-clés. « off » (0) si les mots d'inquiétude l'emportent ou à égalité (guerre, attaque, sanctions, crise, krach…),
          « on » (1) si les mots de détente l'emportent (accord, paix, baisse des taux, reprise…). Aucun mot-clé, ou sujet sans lien avec les marchés ni la géopolitique : il ne compte pas.
  poids : nombre de médias qui reprennent le sujet (plafonné) × 2 si le texte parle des marchés (taux, pétrole, banque centrale…), × 1 s'il parle de géopolitique (guerre, diplomatie…).
Score = 100 × Σ(poids × sens) ÷ Σ(poids), c'est-à-dire la moyenne pondérée. Sous 40 : prudence ; au-dessus de 60 : appétit.
L'historique est dans data/climat.json.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FICHIER = ROOT / "data" / "climat.json"
JOURS_GARDES = 90
MIN_FICHES = 5            # moins de fiches concernées : pas de score (trop fragile)
SEUIL_PRUDENCE, SEUIL_APPETIT = 40, 60
PLAFOND_MEDIAS = 25

AVERTISSEMENT = "Lecture des nouvelles, pas des cours. Pas un conseil d'investissement."


def e(x) -> str:
    return html.escape(str(x), quote=True)


def etiquette(score: int) -> str:
    if score < SEUIL_PRUDENCE:
        return "Prudence"
    if score > SEUIL_APPETIT:
        return "Appétit pour le risque"
    return "Neutre"


def sens(score: int) -> str:
    """Nom courant de la lecture : risk off / neutre / risk on."""
    return {"Prudence": "risk off", "Neutre": "neutre", "Appétit pour le risque": "risk on"}[etiquette(score)]


import re
import unicodedata


def _elements(rep) -> list:
    """Éléments d'une réponse de modèle : {"items": [...]} ou directement une liste."""
    if isinstance(rep, list):
        return [e for e in rep if isinstance(e, dict)]
    if isinstance(rep, dict) and isinstance(rep.get("items"), list):
        return [e for e in rep["items"] if isinstance(e, dict)]
    return []


def _norm(t: str) -> str:
    t = unicodedata.normalize("NFD", (t or "").replace("’", "'").lower())
    return "".join(ch for ch in t if unicodedata.category(ch) != "Mn")


# Expressions lues d'abord (et retirées du texte) : elles contiennent des mots de sens inverse (« fin de la guerre », « baisse de l'inflation »).
EXPRESSIONS_ON = ["fin de la guerre", "fin du conflit", "fin des hostilites", "levee des sanctions", "levee de l'embargo", "baisse des taux", "baisse ses taux",
                  "abaisse ses taux", "reduit ses taux", "recul de l'inflation", "baisse de l'inflation", "inflation en recul", "inflation en baisse",
                  "ralentissement de l'inflation", "inflation ralentit", "inflation recule", "retour au calme", "sortie de crise", "fin de la crise",
                  "fin du shutdown", "eviter un shutdown", "eviter le shutdown", "eviter la paralysie", "retour de la croissance", "recul du chomage",
                  "baisse du chomage", "rate cut", "rate cuts", "cuts interest rates", "cuts rates", "stronger-than-expected", "trade deal", "peace deal"]
EXPRESSIONS_OFF = ["hausse des taux", "releve ses taux", "relevent leurs taux", "relever ses taux", "augmente ses taux", "hausse de l'inflation",
                   "inflation repart", "inflation accelere", "flambee des prix", "hausse des prix", "droits de douane", "tarifs douaniers",
                   "guerre commerciale", "faute d'accord", "sans accord", "pas d'accord", "aucun accord", "rejette l'accord", "echec des negociations", "defaut de paiement", "fermeture de l'etat", "hausse du chomage", "plan social", "trafic de puces", "rate hike", "rate hikes", "raises interest rates", "raises rates", "trade war", "difficult year", "diplomatic row", "faille critique"]
# Débuts de mots (fin ouverte : « sanction » trouve sanctions, sanctionné…).
MOTS_ON = ["accord", "paix", "cessez-le-feu", "treve", "apaisement", "detente", "reprise", "rebond", "croissance", "record", "relance", "feu vert",
           "libere", "reconcili", "normalis", "stabilis", "excedent", "embauche", "bons resultats", "beneficiaire", "se redresse", "dialogue",
           "reouvr", "debloqu",
           "ceasefire", "truce", "breakthrough", "beats!", "surge!", "surges!", "rally!", "rallies!", "stimulus"]
MOTS_OFF = ["guerre", "conflit", "attaque", "attentat", "bombard", "missile", "frappe", "offensive", "invasion", "sanction", "embargo", "tension",
            "escalade", "otage", "crise", "krach", "effondr", "chute", "plong", "recession", "faillite", "penurie", "cyberattaque",
            "extreme droite", "populiste", "instabilite politique", "licenci", "suppression d'emploi", "deficit", "boycott", "echec", "bloque", "blocage", "paralys",
            "49.3", "censure", "zero-day", "clash", "accusation", "smuggling", "indicted", "fined!", "weapon", "war!", "wars!", "attack", "tariff",
            "recession", "slump", "downgrade", "default!", "breach", "strike", "shutdown", "oust!", "ousted!", "sanctions!"]
# Un sujet ne compte que s'il touche les marchés (poids double) ou la géopolitique (poids simple) : un décès ou un fait divers n'est pas un signal.
MOTS_MARCHE = ["banque centrale", "fed", "reserve federale", "bce", "taux", "bourse", "marche", "petrole", "gaz", "energie", "dollar", "euro",
               "inflation", "croissance", "commerce", "douane", "sanction", "embargo", "matieres premieres", "monnaie", "budget", "milliard",
               "puces", "devise", "obligation", "investisseur", "chomage", "entreprise", "recession", "faillite", "krach",
               "interest rate", "central bank", "wall street", "stock market", "stocks", "tariff", "trade", "oil", "inflation", "currency", "billion",
               "chips", "economy", "economic", "budget", "49.3", "censure", "nvidia", "zero-day", "cyber", "shutdown", "downgrade", "slump", "rally!"]
MOTS_GEO = ["guerre", "conflit", "attaque", "attentat", "bombard", "missile", "frappe", "offensive", "invasion", "otage", "paix", "cessez-le-feu",
            "treve", "escalade", "tension", "extreme droite", "populiste", "instabilite politique", "armee", "militaire", "nucleaire", "diplomat", "accord", "sommet", "otan", "onu",
            "war!", "wars!", "attack", "weapon", "ceasefire", "truce", "military", "nuclear", "sanctions!", "missile", "clash", "strike", "oust!", "ousted!"]


def _compter(texte: str, mots: list[str]) -> tuple[int, list[str]]:
    # Un mot terminé par « ! » doit finir là (« war! » trouve war, pas warming) ; sinon c'est un début de mot (« sanction » trouve sanctions).
    trouves = [m for m in mots if re.search(r"(?<![a-z])" + re.escape(m.strip().rstrip("!")) + (r"(?![a-z])" if m.endswith("!") else ""), texte)]
    return len(trouves), trouves


# Domaines hors périmètre : un sujet de science, de sport ou de culture ne compte que s'il a un ancrage marché ou business clair
# (un télescope : hors score ; une entreprise spatiale qui perd un contrat : comptée). La géopolitique seule ne suffit pas.
DOMAINES_HORS_PERIMETRE = {"sciences-environnement", "culture-divertissement", "sport"}
# Culture et sport : jamais de bande ni de mention risk off / risk on sur la carte, l'image ou la publication (20 décembre 2026 :
# « Risk off » sous le décès d'un dessinateur de bande dessinée n'a pas de sens pour un lecteur).
SANS_BANDE = {"culture-divertissement", "sport"}


# « attaque » et « attentat » ne comptent qu'avec un contexte de violence ou de piratage (« cette attaque attentatoire à la liberté » n'est pas un fait de guerre).
CONTEXTE_VIOLENCE = ["mort", "blesse", "tue", "victime", "drone", "missile", "bombard", "explosi", "otage", "armee", "militaire", "soldat", "kamikaze",
                     "cyber", "pirat", "hacker", "serveur", "donnees"]


def _sans_sens_figure(texte: str) -> str:
    if _compter(texte, CONTEXTE_VIOLENCE)[0]:
        return texte
    return re.sub(r"(?<![a-z])(attaque|attentat)[a-z]*", " ", texte)


def _lire(titre: str, resume: str = "", domaine: str = "") -> dict:
    """Lecture par mots-clés : décomptes « on » / « off », mots trouvés et portée (2 marchés, 1 géopolitique, 0 hors périmètre)."""
    texte = _sans_sens_figure(_norm(f"{titre}. {resume}"))
    if re.search(r"(?<![a-z])adopt", _norm(titre)):      # « le Sénat adopte … » : la censure évoquée plus bas n'est pas le sujet
        texte = re.sub(r"(?<![a-z])censure[a-z]*", " ", texte)
    base = texte                                   # texte complet (pour savoir si le sujet touche les marchés ou la géopolitique)
    n_on = n_off = 0
    mots_on, mots_off = [], []
    for liste, camp in ((EXPRESSIONS_ON, "on"), (EXPRESSIONS_OFF, "off")):
        for ex in liste:
            if ex in texte:
                texte = texte.replace(ex, " ")
                if camp == "on":
                    n_on += 1
                    mots_on.append(ex)
                else:
                    n_off += 1
                    mots_off.append(ex)
    k, t = _compter(texte, MOTS_ON)
    n_on += k
    mots_on += t
    k, t = _compter(texte, MOTS_OFF)
    n_off += k
    mots_off += t
    portee = 2 if _compter(base, MOTS_MARCHE)[0] else 1 if _compter(base, MOTS_GEO)[0] else 0
    if domaine in DOMAINES_HORS_PERIMETRE and portee < 2:
        portee = 0
    return {"n_on": n_on, "n_off": n_off, "mots_on": mots_on, "mots_off": mots_off, "portee": portee}


def sens_du_texte(titre: str, resume: str = "", domaine: str = "") -> dict | None:
    """Fonction binaire : « on » (1) ou « off » (0) d'après les mots-clés du titre et du résumé ; None sans aucun mot-clé.
    En cas d'égalité, « off » l'emporte (par prudence)."""
    lu = _lire(titre, resume, domaine)
    if lu["n_on"] + lu["n_off"] == 0 or lu["portee"] == 0:
        return None
    sens = "on" if lu["n_on"] > lu["n_off"] else "off"
    return {"sens": sens, "portee": lu["portee"], "facteur": ", ".join((lu["mots_on"] if sens == "on" else lu["mots_off"])[:3])}


# --- Règle du propriétaire (11 décembre 2026) : chaque actualité reçoit un poids de 0 à 100 (sa reprise par les médias) et un sens 1 (« risk on »)
# ou 0 (« risk off ») ; le score est la moyenne pondérée de toutes les actualités de la fenêtre. Aucun filtre par rubrique ni par mot. ---
MODELE = "deepseek/deepseek-v4-flash"     # modèle par défaut du dépôt (CLAUDE.md) ; jamais Claude par défaut
CACHE_IA = ROOT / "data" / "climat-ia.json"
VERSION_AVIS = 2                          # les avis d'une version plus ancienne (avec « neutre ») sont refaits
MAX_PAR_PASSAGE = 250                     # garde-fou de coût : au plus 250 sujets soumis au modèle par passage (≈ 0,005 $)
TAILLE_LOT = 20
FENETRE_JOURS = 1                         # « climat du jour » : les actualités du jour seulement (demande du propriétaire, 22 décembre 2026 ; 3 auparavant)
CORRECTIONS = ROOT / "data" / "climat-corrections.json"   # sens imposé à la main : {"id-du-sujet": "on" | "off" | "neutre" (= ne compte pas)}


def importance(it: dict) -> int:
    """Poids de 0 à 100 : la reprise du sujet par les médias (plafonnée à PLAFOND_MEDIAS), ramenée à 100."""
    return round(100 * min(len(it.get("medias") or []), PLAFOND_MEDIAS) / PLAFOND_MEDIAS)


def _empreinte(it: dict) -> str:
    return hashlib.sha1(f"{it.get('titre_fr') or it.get('titre')}|{it.get('en_clair') or ''}".encode()).hexdigest()[:12]


def prompt_ia(lot: list[dict]) -> str:
    blocs = "\n".join(f'- id={it["id"]} | {it.get("titre_fr") or it["titre"]} | {(it.get("en_clair") or "")[:300]}' for it in lot)
    return ("Pour chaque sujet d'actualité ci-dessous, dis si la nouvelle est plutôt rassurante et favorable (\"on\" : appétit pour le risque ; "
            "détente, accord, croissance, bonne nouvelle) ou plutôt inquiétante (\"off\" : prudence ; conflit, tension, crise, violence, deuil, "
            "mauvaise nouvelle économique). Tranche toujours : une seule réponse, \"on\" ou \"off\". En cas de doute, réponds \"off\".\n"
            "Donne aussi la \"force\" du sens choisi : 1 = léger (la nouvelle penche à peine de ce côté), 2 = net, 3 = fort "
            "(la nouvelle est franchement rassurante ou franchement alarmante pour les investisseurs).\n\n"
            "Sujets :\n" + blocs +
            '\n\nRéponds uniquement en JSON : {"items":[{"id":"…","sens":"on|off","force":1}]} avec l\'id recopié à l\'identique.')


def _avis_valide(cache: dict, it: dict) -> bool:
    a = cache.get(it.get("id"), {})
    return a.get("empreinte") == _empreinte(it) and a.get("v") == VERSION_AVIS and a.get("sens") in ("on", "off")


def _force(x) -> int | None:
    try:
        f = int(x)
    except (TypeError, ValueError):
        return None
    return f if f in (1, 2, 3) else None


def trancher(fiches: list[dict], cache: dict, appel, journal=print) -> int:
    """Demande au modèle le sens (« on » ou « off ») et la force (1 à 3) des sujets encore inconnus, une seule fois par sujet : le verdict est
    gardé dans `cache`. Un sujet dont le sens est déjà connu mais sans force est requestionné pour sa seule force (son sens ne change pas : les
    étiquettes de la page restent stables). Les plus récents passent d'abord. Renvoie le nombre de verdicts obtenus. Ne lève jamais : un échec
    laisse la lecture par mots-clés."""
    vus, inconnus, sans_force = set(), [], []
    for it in reversed(fiches):                       # les fiches arrivent du plus ancien au plus récent
        if it["id"] in vus:
            continue
        vus.add(it["id"])
        if not _avis_valide(cache, it):
            inconnus.append(it)
        elif _force(cache[it["id"]].get("force")) is None and not cache[it["id"]].get("force_demandee"):
            sans_force.append(it)
    a_faire = (inconnus + sans_force)[:MAX_PAR_PASSAGE]
    obtenus = 0
    for debut in range(0, len(a_faire), TAILLE_LOT):
        lot = a_faire[debut:debut + TAILLE_LOT]
        try:
            res = appel(prompt_ia(lot))
        except Exception as err:        # noqa: BLE001 — jamais bloquant
            journal(f"Climat : avis du modèle ignoré pour un lot ({type(err).__name__}: {str(err)[:100]})")
            continue
        par_id = {str(x.get("id")): x for x in _elements(res)}
        for it in lot:
            rep = par_id.get(it["id"]) or {}
            sens, force = str(rep.get("sens", "")).lower(), _force(rep.get("force"))
            if _avis_valide(cache, it):                # sens déjà retenu : on n'ajoute que la force
                cache[it["id"]]["force_demandee"] = True       # demandée une seule fois, même sans réponse exploitable (pas de relance à chaque passage)
                if force is not None:
                    cache[it["id"]]["force"] = force
                    obtenus += 1
            elif sens in ("on", "off"):
                cache[it["id"]] = {"empreinte": _empreinte(it), "sens": sens, "v": VERSION_AVIS, "force_demandee": True}
                if force is not None:
                    cache[it["id"]]["force"] = force
                obtenus += 1
    return obtenus


def _sens_mots_cles(it: dict) -> dict | None:
    """Secours sans modèle : le sens donné par les mots-clés (« off » à égalité), sans condition de rubrique ; None s'il n'y a aucun mot-clé."""
    lu = _lire(it.get("titre_fr") or it.get("titre") or "", it.get("en_clair") or "", it.get("domaine") or "")
    if lu["n_on"] + lu["n_off"] == 0:
        return None
    sens = "on" if lu["n_on"] > lu["n_off"] else "off"
    return {"sens": sens, "facteur": ", ".join((lu["mots_on"] if sens == "on" else lu["mots_off"])[:3])}


POSITIONS = {"off": {1: 40, 2: 27, 3: 12}, "on": {1: 60, 2: 73, 3: 88}}     # point de la bande : plus la force est grande, plus il s'éloigne du milieu


def position_risque(it: dict) -> int | None:
    """Où placer le point d'une actualité sur la bande bleue (risk off, 0) → rouge (risk on, 100) de son image : d'après le sens ET la force
    (1 à 3) donnés par le modèle de lecture. None si l'actualité ne compte pas ou si la force n'est pas connue : mieux vaut pas de bande
    qu'un point sans mesure."""
    if it.get("domaine") in SANS_BANDE:
        return None
    c = it.get("climat") or {}
    force = _force(c.get("force"))
    if c.get("sens") not in ("on", "off") or force is None:
        return None
    return POSITIONS[c["sens"]][force]


def classer(fiches: list[dict], cache: dict | None = None, corrections: dict | None = None) -> int:
    """Pose `climat` ({sens, importance, facteur}) sur chaque fiche. Priorité : correction manuelle, puis avis du modèle (`cache`), puis mots-clés
    en secours. Une correction « neutre » retire le sujet du calcul. Renvoie le nombre de fiches classées."""
    n = 0
    for it in fiches:
        it.pop("climat_ia", None)
        it.pop("climat_manuel", None)
        manuel = (corrections or {}).get(it.get("id"))
        if manuel in ("on", "off", "neutre"):
            it["climat_manuel"] = True
            r = None if manuel == "neutre" else {"sens": manuel, "facteur": "correction manuelle"}
        elif _avis_valide(cache or {}, it):
            it["climat_ia"] = True
            r = {"sens": cache[it["id"]]["sens"], "facteur": "avis du modèle"}
            if _force(cache[it["id"]].get("force")):
                r["force"] = cache[it["id"]]["force"]
        else:
            r = _sens_mots_cles(it)
        if r:
            r["importance"] = importance(it)
            it["climat"] = r
            n += 1
        else:
            it.pop("climat", None)
    return n


def calculer(fiches: list[dict]) -> dict | None:
    """Score : moyenne pondérée des actualités (« off » = 0, « on » = 1, poids = importance de 0 à 100 × force de 1 à 3), hors culture
    et sport ; None s'il y en a trop peu."""
    pesees = []
    for it in fiches:
        c = it.get("climat")
        if not c or c.get("sens") not in ("on", "off") or it.get("incoherent") or it.get("doublon_de"):
            continue
        if it.get("domaine") in SANS_BANDE:         # culture et sport ne font pas la météo des marchés (21 décembre 2026 : un décès de chanteur cité en moteur)
            continue
        # Poids : importance (reprise par les médias) × force de l'effet marché (1 à 3, 1 si inconnue). Un fait divers très repris
        # mais sans effet marché ne passe plus devant une frappe sur une infrastructure ou une décision de banque centrale.
        poids = c.get("importance", importance(it)) * (_force(c.get("force")) or 1)
        if poids > 0:
            pesees.append((it, c, poids))
    if len(pesees) < MIN_FICHES:
        return None
    total = sum(p for _, _, p in pesees)
    score = max(0, min(100, round(100 * sum(p for _, c, p in pesees if c["sens"] == "on") / total)))
    # Moteurs cités : les actualités les plus importantes pour les marchés, d'abord par force de l'effet (3 → 1), puis par poids.
    pesees.sort(key=lambda x: (-(_force(x[1].get("force")) or 1), -x[2]))
    # Les sujets qui pèsent le plus dans le sens du résultat : prudence → les « off », appétit → les « on », neutre → les plus lourds de chaque côté.
    cote = "off" if score < SEUIL_PRUDENCE else "on" if score > SEUIL_APPETIT else "les deux"
    if cote == "les deux":
        choisis = [x for x in pesees if x[1]["sens"] == "off"][:2] + [x for x in pesees if x[1]["sens"] == "on"][:2]
        choisis.sort(key=lambda x: (-(_force(x[1].get("force")) or 1), -x[2]))
    else:
        choisis = [x for x in pesees if x[1]["sens"] == cote][:3]
    facteurs = [{"id": it["id"], "titre": it.get("titre_fr") or it["titre"], "sens": c["sens"], "facteur": c.get("facteur", ""),
                 "part": round(100 * p / total)} for it, c, p in choisis]
    # Les deux côtés (les trois plus lourds de chacun), montrés côte à côte sur ordinateur.
    cotes = {k: [it.get("titre_fr") or it["titre"] for it, c, _ in pesees if c["sens"] == k][:3] for k in ("off", "on")}
    return {"score": score, "etiquette": etiquette(score), "nb": len(pesees), "cote": cote, "facteurs": facteurs, "cotes": cotes}


def charger(chemin: Path | None = None) -> dict:
    try:
        d = json.loads((chemin or FICHIER).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) and isinstance(d.get("jours"), dict) else {"version": 1, "jours": {}}
    except (OSError, ValueError):
        return {"version": 1, "jours": {}}


def _instant(it: dict) -> dt.datetime | None:
    try:
        d = dt.datetime.fromisoformat(it.get("recent") or "")
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)


def dernieres_24h(donnees: dict) -> list[dict]:
    """Les actualités datées des 24 heures qui précèdent la plus récente (question du propriétaire, 24 décembre 2026 : par jour
    calendaire, le matin ne reposait que sur la nuit et la France passait à 35°). Liste vide si les fiches n'ont pas d'heure."""
    par_id = {it["id"]: it for j in sorted(donnees.get("jours") or {}) for it in donnees["jours"][j]}
    datees = [(t, it) for it in par_id.values() if not it.get("incoherent") and not it.get("doublon_de") and (t := _instant(it))]
    if not datees:
        return []
    # Une date future (flux mal réglé) viderait la journée : on l'ignore.
    limite = str(donnees.get("genere_le") or "9999")[:10]
    datees = [(t, it) for t, it in datees if t.date().isoformat() <= limite] or datees
    fin = max(t for t, _ in datees)
    return [it for t, it in datees if fin - t <= dt.timedelta(hours=24)]


def _fenetre(donnees: dict, jour: str) -> list[dict]:
    """Les actualités du jour et des FENETRE_JOURS - 1 jours précédents, chacune une seule fois (la plus récemment vue), sans écartées ni doublons."""
    fin = dt.date.fromisoformat(jour)
    if jour == donnees.get("genere_le"):         # le jour en cours : 24 heures glissantes ; les jours passés restent calendaires
        recentes = dernieres_24h(donnees)
        if recentes:
            return recentes
    par_id: dict[str, dict] = {}
    for j in sorted(donnees["jours"]):
        try:
            age = (fin - dt.date.fromisoformat(j)).days
        except ValueError:
            continue
        if 0 <= age < FENETRE_JOURS:
            for it in donnees["jours"][j]:
                if not it.get("incoherent") and not it.get("doublon_de"):
                    par_id[it["id"]] = it
    return list(par_id.values())


def mettre_a_jour(donnees: dict, journal=print, ecrire: bool = True, chemin: Path | None = None, appel=None, chemin_ia: Path | None = None) -> dict | None:
    """Classe toutes les actualités (modèle, mots-clés en secours), puis recalcule le score de chaque jour en mémoire avec la même méthode
    (courbe cohérente) et l'ajoute à l'historique (data/climat.json). Renvoie le score du jour ; ne lève jamais."""
    try:
        jour = donnees["genere_le"]
        histo = charger(chemin)
        fichier_ia = chemin_ia or CACHE_IA
        try:
            cache = json.loads(fichier_ia.read_text(encoding="utf-8")) if fichier_ia.exists() else {}
        except (OSError, ValueError):
            cache = {}
        try:
            corrections = json.loads(CORRECTIONS.read_text(encoding="utf-8")) if chemin_ia is None and CORRECTIONS.exists() else {}
        except (OSError, ValueError):
            corrections = {}
        tous = [it for j in sorted(donnees["jours"]) for it in donnees["jours"][j] if not it.get("incoherent") and not it.get("doublon_de")]
        if appel is not None:                           # avis du modèle sur chaque actualité, une seule fois par sujet
            n_ia = trancher(tous, cache, appel, journal)
            if n_ia:
                journal(f"Climat des nouvelles : avis du modèle sur {n_ia} sujet(s)")
                if ecrire:
                    fichier_ia.write_text(json.dumps(cache, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        for j in donnees["jours"]:                      # l'étiquette « risk on / risk off » de chaque carte
            classer([it for it in donnees["jours"][j] if not it.get("incoherent") and not it.get("doublon_de")], cache, corrections)
        du_jour = None
        for j in sorted(donnees["jours"]):
            res = calculer(_fenetre(donnees, j))
            if res is None:
                if j == jour:
                    journal("Climat des nouvelles : trop peu d'actualités pour un score")
                continue
            histo["jours"][j] = res
            if j == jour:
                du_jour = res
                journal(f"Climat des nouvelles : {res['score']}/100 — {res['etiquette']} ({res['nb']} actualités pondérées, fenêtre de {FENETRE_JOURS} jours)")
        precedent = None
        for j in sorted(histo["jours"]):         # variation d'un jour sur l'autre, recalculée sur tout l'historique
            histo["jours"][j]["variation"] = None if precedent is None else histo["jours"][j]["score"] - histo["jours"][precedent]["score"]
            precedent = j
        histo["jours"] = {j: histo["jours"][j] for j in sorted(histo["jours"])[-JOURS_GARDES:]}
        if ecrire and histo["jours"]:
            (chemin or FICHIER).write_text(json.dumps(histo, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        return du_jour
    except Exception as err:        # noqa: BLE001 — jamais bloquant
        journal(f"Climat des nouvelles ignoré : {type(err).__name__}: {err}")
        return None


def dernier(histo: dict | None = None) -> tuple[str, dict] | None:
    histo = histo if histo is not None else charger()
    if not histo["jours"]:
        return None
    j = sorted(histo["jours"])[-1]
    return j, histo["jours"][j]


MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]


TITRES_LISTE = {"off": "Moteurs du jour", "on": "Moteurs du jour", "les deux": "Moteurs du jour"}


def _jour_court(iso: str) -> str:
    return f"{int(iso[8:10])} {MOIS[int(iso[5:7]) - 1]}"


def graphique(histo: dict | None = None) -> str:
    """Courbe du score jour après jour, sur les trois zones (prudence, neutre, appétit). Vide avec moins de deux jours."""
    import datetime as dt
    histo = histo if histo is not None else charger()
    jours = sorted(histo["jours"])[-30:]
    if len(jours) < 2:
        return '<p class="cl-vide">La courbe se construit jour après jour : elle apparaîtra dès le deuxième jour de mesure.</p>'
    W, H, G, D, B, T = 360, 190, 30, 14, 26, 10          # largeur, hauteur, marges gauche, droite, bas, haut
    d0 = dt.date.fromisoformat(jours[0])
    etendue = max(1, (dt.date.fromisoformat(jours[-1]) - d0).days)
    x = lambda j: G + (dt.date.fromisoformat(j) - d0).days / etendue * (W - G - D)      # noqa: E731 — position réelle dans le temps
    y = lambda v: T + (100 - v) / 100 * (H - T - B)                                       # noqa: E731
    haut = H - B
    zones = (f'<rect x="{G}" y="{y(100):.1f}" width="{W-G-D}" height="{y(60)-y(100):.1f}" class="cl-g3"/>'
             f'<rect x="{G}" y="{y(60):.1f}" width="{W-G-D}" height="{y(40)-y(60):.1f}" class="cl-g2"/>'
             f'<rect x="{G}" y="{y(40):.1f}" width="{W-G-D}" height="{haut-y(40):.1f}" class="cl-g1"/>')
    reperes = "".join(f'<line x1="{G}" x2="{W-D}" y1="{y(v):.1f}" y2="{y(v):.1f}" class="cl-gl"/>'
                      f'<text x="{G-5}" y="{y(v)+3.5:.1f}" class="cl-gt" text-anchor="end">{temperature(v)}°</text>' for v in (0, 40, 60, 100))
    pts = [(x(j), y(histo["jours"][j]["score"]), j, histo["jours"][j]["score"]) for j in jours]
    ligne = " ".join(f"{px:.1f},{py:.1f}" for px, py, _, _ in pts)
    ECART = 62                                            # espace minimal entre deux dates affichées (sinon elles se chevauchent)
    gardes, dernier_x = [], None
    for i, (px, _, _, _) in enumerate(pts):
        if i == 0 or i == len(pts) - 1:
            if i == len(pts) - 1 and gardes and px - pts[gardes[-1]][0] < ECART and gardes[-1] != 0:
                gardes.pop()                              # la dernière date prime sur la précédente trop proche
            gardes.append(i)
        elif len(pts) <= 6 and px - pts[gardes[-1]][0] >= ECART:
            gardes.append(i)
    dates = "".join(f'<text x="{pts[i][0]:.1f}" y="{H-8}" class="cl-gt" text-anchor="{"start" if i == 0 else "end" if i == len(pts)-1 else "middle"}">{e(_jour_court(pts[i][2]))}</text>'
                    for i in gardes)
    ronds = "".join(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{4.5 if i == len(pts)-1 else 3}" class="cl-pt{" cl-der" if i == len(pts)-1 else ""}"/>' for i, (px, py, _, _) in enumerate(pts))
    px, py, _, sc = pts[-1]
    note = f'<text x="{min(px, W-D-12):.1f}" y="{max(py-10, T+9):.1f}" class="cl-val" text-anchor="end">{temperature(sc)}°</text>'
    resume = ", ".join(f"{_jour_court(j)} : {temperature(histo['jours'][j]['score'])}°" for j in jours)
    return (f'<svg class="cl-svg" viewBox="0 0 {W} {H}" role="img" aria-label="Score de la météo de l’actu par jour. {e(resume)}">'
            f'{zones}{reperes}<polyline points="{ligne}" class="cl-ligne"/>{ronds}{note}{dates}</svg>')


# Bulletin météo des marchés, même découpage que la carte « Climat du jour » de On rembobine (actualite.py, METEO du lecteur).
METEO = [(20, "⛈️", "Tempête sur l’actualité", "Les investisseurs courent aux abris."),
         (40, "🌧️", "Averses sur l’actualité", "Les nouvelles inquiètent, on se protège."),
         (61, "⛅", "Temps variable", "Ni panique, ni euphorie."),
         (81, "🌤️", "Éclaircies sur l’actualité", "Les nouvelles rassurent, l’appétit revient."),
         (101, "☀️", "Grand soleil", "Les investisseurs foncent.")]


# Photo de fond de chaque temps (assets/meteo, photos Pexels libres de droits) : fichier et photographe, dans l'ordre de METEO.
PHOTOS_METEO = [("tempete", "Salem Raju"), ("pluie", "Onur Kara"), ("partage", "Devyn Breslin"),
                ("eclaircies", "Bejan Adrian"), ("soleil", "Lisa Simpson")]


def photo_meteo(score: int) -> tuple[str, str]:
    """(chemin de la photo, photographe) du temps qui correspond au score."""
    s = max(0, min(100, int(score)))
    k = next(i for i, m in enumerate(METEO) if s < m[0])
    fichier, auteur = PHOTOS_METEO[k]
    return f"assets/meteo/{fichier}.jpg", auteur


def temperature(score: int) -> int:
    """Le score en degrés : 0 donne -10°, 100 donne 35° (demande du propriétaire, 23 décembre 2026)."""
    return round(max(0, min(100, int(score))) * 0.45 - 10)


def ecart_degres(ecart: int) -> int:
    """Une variation de score exprimée en degrés (même règle que la carte de On rembobine)."""
    return max(1, int(abs(ecart) * 0.45 + 0.5)) if ecart else 0


def meteo(score: int) -> tuple[str, str, str]:
    """(icône, titre, phrase) du bulletin météo pour un score de 0 à 100."""
    s = max(0, min(100, int(score)))
    return next((ico, titre, phrase) for borne, ico, titre, phrase in METEO if s < borne)


def bloc_html(histo: dict | None = None, prefixe: str = "") -> str:
    """Bloc de la page Climat : jauge, sens, trois facteurs, avertissement. Vide s'il n'y a pas de score.
    `prefixe` précède les liens vers les actualités (« actualite.html » quand le bloc est sur une autre page)."""
    d = dernier(histo)
    if not d:
        return ""
    _, r = d
    s = r["score"]
    var = r.get("variation")
    texte_var = "=" if var in (None, 0) else f'{"▲" if var > 0 else "▼"} {ecart_degres(var)}°'
    fac = "".join(
        f'<li class="cl-f"><span class="cl-s {"cl-bas" if f["sens"] == "off" else "cl-haut"}">{"risk off" if f["sens"] == "off" else "risk on"}</span>'
        f'<a href="{e(prefixe)}#n-{e(f["id"])}">{e(f["titre"])}</a></li>' for f in r.get("facteurs", []))
    return ('<section class="actu-bloc cl-bloc" id="climat" aria-labelledby="t-cl"><div class="wrap">'
            '<h2 class="actu-label" id="t-cl">La température du jour<span class="actu-fen"> · toutes les actualités</span></h2>'
            '<div class="cl-carte">'
            f'<div class="cl-meteo cl-photo"><img class="cl-fond" src="{photo_meteo(s)[0]}" alt="" width="1000" height="1000" decoding="async">'
            f'<span class="cl-ico" aria-hidden="true">{meteo(s)[0]}</span><p class="cl-temp" title="Indice {s} sur 100">{temperature(s)}°</p><div class="cl-txt"><p class="cl-mt">{e(meteo(s)[1])}</p>'
            f'<p class="cl-mp">{e(meteo(s)[2])}</p></div><span class="cl-credit">Photo\u00a0: {e(photo_meteo(s)[1])} / Pexels</span></div>'
            f'<div class="cl-tete">'
            f'<span class="cl-sens cl-sens-{"off" if s < SEUIL_PRUDENCE else "on" if s > SEUIL_APPETIT else "n"}">{e(sens(s).capitalize())}</span>'
            f'<span class="cl-var" title="Variation depuis la veille">{texte_var} <i>24 h</i></span></div>'
            f'<div class="cl-jauge" role="img" aria-label="{temperature(s)} degrés, {e(sens(s))}"><span class="cl-zone cl-z1"></span><span class="cl-zone cl-z2"></span>'
            f'<span class="cl-zone cl-z3"></span><span class="cl-repere" style="left:{s}%"></span></div>'
            '<div class="cl-echelle"><span>Risk off</span><span>Neutre</span><span>Risk on</span></div>'
            f'<p class="cl-q">Évolution</p>{graphique(histo)}'
            + (f'<p class="cl-q">{e(TITRES_LISTE.get(r.get("cote"), TITRES_LISTE["off"]))}</p><ul class="cl-liste">{fac}</ul>' if fac else "")
            + f'<p class="cl-avert">{e(AVERTISSEMENT)}</p>'
            '</div></div></section>')


def ligne_accueil(histo: dict | None = None) -> str:
    """Ligne de l'encadré « L'actualité » de l'accueil, ou ""."""
    d = dernier(histo)
    if not d:
        return ""
    _, r = d
    return (f'<a class="ach-climat" href="climat.html"><span class="ach-cl-l">La météo de l’actu</span> '
            f'<span class="ach-cl-ico" aria-hidden="true">{meteo(r["score"])[0]}</span> <strong>{e(sens(r["score"]).capitalize())}</strong> <span class="ach-cl-n">{temperature(r["score"])}°</span></a>')


CSS = """  /* ---- Climat des nouvelles ---- */
  .cl-carte{ background:var(--surface); border:1px solid var(--line,rgba(255,255,255,.08)); border-radius:14px; padding:18px 20px 16px; max-width:760px; }
  .cl-meteo{ display:flex; align-items:center; gap:14px; margin:0 0 12px; }
  .cl-meteo{ flex-wrap:wrap; row-gap:6px; } .cl-txt{ flex:1 0 100%; }
  .cl-temp{ margin:0; font:700 5.2rem/1 "Fraunces",Georgia,serif; color:#fff; font-variant-numeric:tabular-nums; text-shadow:0 2px 14px rgba(0,0,0,.6); }
  .cl-photo{ position:relative; overflow:hidden; isolation:isolate; margin:-18px -20px 14px; padding:34px 20px 30px; border-radius:14px 14px 0 0; min-height:150px; }
  .cl-fond{ position:absolute; inset:0; z-index:-2; width:100%; height:100%; object-fit:cover; }
  .cl-photo::before{ content:""; position:absolute; inset:0; z-index:-1; background:linear-gradient(90deg,rgba(10,9,7,.82),rgba(10,9,7,.45) 70%,rgba(10,9,7,.3)); }
  .cl-photo .cl-mt{ color:#fff; } .cl-photo .cl-mp{ color:rgba(255,255,255,.85); }
  .cl-credit{ position:absolute; right:10px; bottom:6px; font-family:"JetBrains Mono",monospace; font-size:.56rem; color:rgba(255,255,255,.7); }
  .cl-ico{ font-size:3rem; line-height:1; filter:drop-shadow(0 4px 14px rgba(0,0,0,.35)); animation:cl-flotte 6s ease-in-out infinite; }
  @keyframes cl-flotte{ 50%{ transform:translateY(-4px); } }
  @media (prefers-reduced-motion:reduce){ .cl-ico{ animation:none; } }
  .cl-mt{ margin:0; font-family:"Fraunces",Georgia,serif; font-size:1.35rem; font-weight:600; color:var(--paper); line-height:1.2; }
  .cl-mp{ margin:2px 0 0; color:var(--paper-dim); }
  .cl-tete{ display:flex; align-items:baseline; gap:14px; flex-wrap:wrap; }
  .cl-note b{ font-family:"Fraunces",Georgia,serif; font-size:2.4rem; font-weight:600; line-height:1; color:var(--paper); }
  .cl-note span{ font-family:"JetBrains Mono",monospace; font-size:.8rem; color:var(--paper-dim); margin-left:3px; }
  .cl-sens{ font-size:1.15rem; font-weight:700; letter-spacing:-.01em; }
  .cl-sens-off{ color:#7fa9dc; } .cl-sens-on{ color:var(--gold); } .cl-sens-n{ color:var(--paper); }
  .cl-var{ font-family:"JetBrains Mono",monospace; font-size:.8rem; color:var(--paper-dim); } .cl-var i{ font-style:normal; font-size:.66rem; letter-spacing:.08em; }
  .cl-ro{ color:var(--paper-dim); }
  .cl-jauge{ position:relative; display:flex; height:10px; margin:14px 0 6px; border-radius:6px; overflow:hidden; }
  .cl-zone{ display:block; height:100%; }
  .cl-z1{ width:40%; background:color-mix(in srgb,var(--paper-dim) 35%,var(--surface-2)); }
  .cl-z2{ width:20%; background:color-mix(in srgb,var(--paper-dim) 18%,var(--surface-2)); }
  .cl-z3{ width:40%; background:color-mix(in srgb,var(--gold) 42%,var(--surface-2)); }
  .cl-repere{ position:absolute; top:-3px; bottom:-3px; width:4px; margin-left:-2px; background:var(--paper); border-radius:2px; box-shadow:0 0 0 2px var(--surface); }
  .cl-echelle{ display:flex; justify-content:space-between; font-family:"JetBrains Mono",monospace; font-size:.62rem; letter-spacing:.06em; text-transform:uppercase; color:var(--paper-dim); }
  .cl-q{ font-family:"JetBrains Mono",monospace; font-size:.66rem; letter-spacing:.08em; text-transform:uppercase; color:var(--gold); margin:16px 0 6px; }
  .cl-svg{ display:block; width:100%; max-width:560px; height:auto; }
  .cl-g1{ fill:color-mix(in srgb,var(--paper-dim) 22%,transparent); } .cl-g2{ fill:color-mix(in srgb,var(--paper-dim) 10%,transparent); }
  .cl-g3{ fill:color-mix(in srgb,var(--gold) 20%,transparent); }
  .cl-gl{ stroke:var(--paper-dim); stroke-width:.5; stroke-dasharray:2 3; opacity:.5; }
  .cl-gt{ fill:var(--paper-dim); font-family:"JetBrains Mono",monospace; font-size:8.5px; }
  .cl-ligne{ fill:none; stroke:var(--gold); stroke-width:2; stroke-linejoin:round; stroke-linecap:round; }
  .cl-pt{ fill:var(--surface); stroke:var(--gold); stroke-width:2; } .cl-der{ fill:var(--gold); }
  .cl-val{ fill:var(--paper); font-family:"Fraunces",Georgia,serif; font-size:13px; font-weight:600; }
  .cl-vide{ margin:0; font-size:.85rem; color:var(--paper-dim); }
  .cl-liste{ list-style:none; margin:0; padding:0; display:grid; gap:6px; }
  .cl-f{ display:flex; gap:8px; align-items:baseline; }
  .cl-f a{ color:var(--paper); text-decoration:none; }
  .cl-f a:hover{ color:var(--gold); }
  .cl-s{ font-family:"JetBrains Mono",monospace; font-size:.6rem; letter-spacing:.04em; text-transform:uppercase; padding:1px 0; width:4.6rem; text-align:center; border-radius:4px; flex:none; border:1px solid var(--paper-dim); color:var(--paper-dim); }
  .cl-haut{ border-color:var(--gold); color:var(--gold); }
  .cl-avert{ margin:14px 0 0; font-size:.78rem; color:var(--paper-dim); line-height:1.45; }
  @media (max-width:520px){ .cl-carte{ padding:16px 14px 14px; } .cl-note b{ font-size:2rem; } }
"""
