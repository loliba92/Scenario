#!/usr/bin/env python3
"""Climat des nouvelles : une note sur 10 tirée des actualités du jour (de très inquiétantes à très rassurantes).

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
import difflib
import hashlib
import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FICHIER = ROOT / "data" / "climat.json"
JOURS_GARDES = 90
MIN_FICHES = 5            # moins de fiches concernées : pas de score (trop fragile)
# Une seule échelle partout (décision du propriétaire, 25 décembre 2026) : une note de 0 à 10. Sous 5, les nouvelles inquiètent ; au-dessus, elles
# rassurent. Le `score` interne est la note × 10 ; la note montrée est toujours un nombre entier, sans virgule (voir `note`).
NOTES = {"off": {3: 1, 2: 3, 1: 5}, "on": {1: 5, 2: 7, 3: 9}}       # la note d'une nouvelle, d'après le sens et la force lus par le modèle
SEUIL_INQUIET, SEUIL_RASSURE = 45, 55         # note affichée de 4 ou moins : inquiétant ; 5 : mitigé ; 6 ou plus : rassurant
TITRE_LISIBLE = 105        # au-delà, le titre ne tient plus sur une carte ou une image
ECART_NET = 10            # un point : un écart plus petit ne prouve rien (mesuré le 25 décembre 2026) : aucune flèche
PLAFOND_MEDIAS = 25

AVERTISSEMENT = "Lecture des nouvelles, pas des cours. Pas un conseil d'investissement."


def e(x) -> str:
    return html.escape(str(x), quote=True)


def etiquette(score: int) -> str:
    if score < SEUIL_INQUIET:
        return "Inquiétant"
    if score >= SEUIL_RASSURE:
        return "Rassurant"
    return "Mitigé"


def note_de(it: dict) -> int | None:
    """La note d'une nouvelle, de 1 (très inquiétante) à 9 (très rassurante) ; 5 : neutre ou mitigée. None si elle n'est pas classée."""
    c = it.get("climat") or {}
    return NOTES[c["sens"]][_force(c.get("force")) or 2] if c.get("sens") in NOTES else None


def note_montree(it: dict, sens: str | None = None) -> int | None:
    """La note d'où vient l'icône d'une nouvelle, la même partout (fil, « On rembobine », météo, réseaux). None en culture, en sport et sans
    classement. `sens` : le seul repère des jours anciens, dont la fiche n'est plus là."""
    if it.get("domaine") in SANS_BANDE:
        return None
    n = note_de(it) if (it.get("climat") or {}).get("sens") in ("on", "off") else None
    return n if n is not None else {"off": 3, "on": 7}.get(sens or "")


def cote_de(it: dict) -> str:
    """« off » (inquiète), « on » (rassure) ou « n » (neutre, note 5)."""
    n = note_de(it)
    return "n" if n in (None, 5) else "off" if n < 5 else "on"


def moyenne(fiches: list[dict]) -> int | None:
    """Le seul calcul du site : la moyenne des notes (× 10), chaque nouvelle comptant selon sa reprise par les médias."""
    total = sum(map(importance, fiches))
    return round(10 * sum(note_de(it) * importance(it) for it in fiches) / total) if total else None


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
# Culture et sport : jamais de bande ni de note sur la carte, l'image ou la publication (20 décembre 2026 :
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


# --- Chaque actualité reçoit une note (NOTES) et un poids de 0 à 100 (sa reprise par les médias) ; la note d'un jour ou d'un domaine est leur moyenne pondérée. ---
MODELE = "deepseek/deepseek-v4-flash"     # modèle par défaut du dépôt (CLAUDE.md) ; jamais Claude par défaut
CACHE_IA = ROOT / "data" / "climat-ia.json"
VERSION_AVIS = 3                          # les avis d'une version plus ancienne (avant la note sur 10) sont refaits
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
            "mauvaise nouvelle économique). Une seule réponse, \"on\" ou \"off\". Juge l'effet de la nouvelle sur le public, jamais un parti ou une personne ; "
            "une frappe ou une attaque inquiète toujours, quel que soit le camp qui la mène ; un produit, une technologie ou une découverte n'inquiète pas, sauf accident, victime ou interdiction.\n"
            "Donne aussi la \"force\" : 1 = neutre, partagé ou sans effet (nomination, rencontre, annonce, résultat scientifique, et tout ce qui te fait hésiter), "
            "2 = net, 3 = fort (guerre, attentat, catastrophe, crise grave ; ou paix, accord majeur, fin d'une crise).\n\n"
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


def position_risque(it: dict) -> int | None:
    """Où placer le point d'une actualité sur la bande « inquiète → rassure » (0 à 100) : sa note. None en culture et en sport, ou sans avis."""
    n = None if it.get("domaine") in SANS_BANDE else note_de(it)
    return None if n is None else n * 10


# « L'armée frappe un bateau » : le fait est violent, même si le modèle s'est trompé (25 décembre 2026 : une frappe classée parmi ce qui rassure).
FAIT_VIOLENT = re.compile(r"(?<![a-z])(?:(?:frappe|bombarde)(?:nt)?|(?:a|ont) (?:frappe|bombarde)) (?:l'|(?:un|une|des|du|de|le|la|les|\d+)(?![a-z]))")


def fait_violent(it: dict) -> bool:
    return bool(FAIT_VIOLENT.search(_norm(it.get("titre_fr") or it.get("titre") or "")))


# Bilan humain (règle validée par le propriétaire, 26 décembre 2026) : cinq morts ou plus, toujours « Alarmant » ; d'un à quatre, « Inquiétant »,
# sauf guerre ou attentat, où l'avis du modèle reste. Lu dans le titre seul : un résumé rappelle souvent d'autres bilans.
BILAN_ALARMANT = 5
_UNITES = {m: n for n, m in enumerate("deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize".split(), 2)} | {"un": 1, "une": 1}
_DIZAINES = {"vingt": 20, "trente": 30, "quarante": 40, "cinquante": 50, "soixante": 60, "cent": 100, "cents": 100, "mille": 1000,
             "dizaine": 10, "dizaines": 20, "vingtaine": 20, "trentaine": 30, "cinquantaine": 50, "centaine": 100, "centaines": 200, "millier": 1000, "milliers": 2000}
_MOT_NOMBRE = "|".join(sorted([*_UNITES, *_DIZAINES], key=len, reverse=True))
_NOMBRE = rf"(?<![\w,.-])(\d{{1,3}}(?: \d{{3}})+|\d+|(?:{_MOT_NOMBRE})(?:(?:-| et | )(?:{_MOT_NOMBRE}))*)(?![\w,-])"
_BILANS = [re.compile(_NOMBRE + r"(?: de| d')? (?:morts?|décès)(?! (?:à|a) \d)\b"),
           re.compile(_NOMBRE + r"(?! (?:ans?|mois|jours?|semaines?|heures?)\b)(?: (?!et |après |dans )[\w'-]+){1,4} (?:tuée?s?|meurt|meurent|mort[es]*|décédée?s?)\b(?! (?:à|a) \d)"),
           re.compile(r"\b(?:tue|tuent|tuant|tué|tuer) (?:au moins |plus de |près de |environ |quelque )?" + _NOMBRE)]
_GUERRE = re.compile(r"\b(?:guerre|attentat|terroris|frappe|missile|drone|bombard|soldat|militaire|armee|casques bleus|houthi|kamikaze|otage|cessez-le-feu)")
_RAPPEL = re.compile(r"\b(?:proces|verdict|juges?\b|condamn|hommage|commemor|anniversaire|ans apres|indemnis|rapport\b)")


def bilan_morts(titre: str) -> int:
    """Le nombre de morts annoncé par un titre ; 0 s'il n'en donne pas (« mort à 96 ans », « condamnée à mort »)."""
    t = re.sub(r"[\u00a0\u202f]", " ", (titre or "").replace("’", "'")).lower()
    def valeur(m: str) -> int:
        if m[0].isdigit():
            return int(m.replace(" ", ""))
        return sum(_UNITES.get(x) or _DIZAINES.get(x, 0) for x in re.split(r"-| et | ", m))
    return max((valeur(m) for motif in _BILANS for m in motif.findall(t)), default=0)


def force_du_bilan(it: dict, force: int | None) -> int | None:
    """La force d'une nouvelle inquiétante, corrigée par son bilan humain."""
    titre = it.get("titre_fr") or it.get("titre") or ""
    n = bilan_morts(titre)
    if not n or _RAPPEL.search(_norm(titre)):
        return force
    if n >= BILAN_ALARMANT:
        return 3
    return 2 if force == 3 and not _GUERRE.search(_norm(f"{titre} {it.get('en_clair') or ''}")) else force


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
            if r["sens"] == "on" and fait_violent(it):
                r = {**r, "sens": "off", "facteur": "fait violent"}
        else:
            r = _sens_mots_cles(it)
        if r and r["sens"] == "off" and not it.get("climat_manuel"):
            force = force_du_bilan(it, _force(r.get("force")))
            r = {**r, "force": force} if force else r
        if r:
            r["importance"] = importance(it)
            it["climat"] = r
            n += 1
        else:
            it.pop("climat", None)
    return n


def repartition(fiches: list[dict]) -> list[int]:
    """Combien de nouvelles pour chacun des cinq temps, d'alarmant à excellent (l'histogramme de la page Météo)."""
    icones = [meteo(note_de(it) * 10)[0] for it in fiches]
    return [icones.count(m[1]) for m in METEO]


def pesees_de(fiches: list[dict]) -> list[dict]:
    """Les nouvelles qui font la note : ni doublon, ni culture, ni sport (21 décembre 2026 : un décès de chanteur cité en moteur)."""
    return [it for it in fiches if note_de(it) is not None and importance(it) and not it.get("incoherent") and not it.get("doublon_de")
            and it.get("domaine") not in SANS_BANDE]


def par_niveau(donnees: dict, jour: str) -> list[list[list[str]]]:
    """Les nouvelles d'un jour rangées dans les cinq temps, la plus importante d'abord : ce qu'ouvre chaque colonne de l'histogramme."""
    out = [[] for _ in METEO]
    for it in sorted(pesees_de(_fenetre(donnees, jour)), key=lambda it: -importance(it)):
        out[(note_de(it) - 1) // 2].append([it["id"], titre_lisible(it)])
    return out


def _chiffres(titre: str) -> set[str]:
    """Les nombres d'un titre, espaces et points des milliers retirés ; pas les années."""
    return {n for x in re.findall(r"\d+(?:[ \u00a0\u202f.]\d{3})*", titre) if not re.fullmatch(r"(?:19|20)\d\d", n := re.sub(r"\D", "", x))}


def deja_paru(it: dict, ancienne: dict) -> bool:
    """Le même fait, déjà donné par une autre fiche plus ancienne : un titre presque mot pour mot, ou trois mots importants et les mêmes chiffres
    (« plus de 7 000 morts »). Deux drames semblables (21 morts dans un naufrage, puis dans une bousculade) restent deux faits."""
    from actualite import mots_cles
    x, y = (f.get("titre_fr") or f["titre"] for f in (it, ancienne))
    if it["id"] == ancienne["id"]:                    # la fiche suivie d'un jour à l'autre : c'est son contenu d'alors qu'il faudrait comparer
        return False
    if (n := _chiffres(x)) and n <= _chiffres(y) and len(mots_cles(x) & mots_cles(y)) >= 3:
        return True
    m = difflib.SequenceMatcher(None, _norm(x), _norm(y))
    return m.real_quick_ratio() >= .85 and m.quick_ratio() >= .85 and m.ratio() >= .85


def calculer(fiches: list[dict], une: str | None = None, veille: list[dict] | None = None,
             anciennes: list[dict] | None = None) -> dict | None:
    """Score : la moyenne des notes (voir `moyenne`), hors culture et sport ; None s'il y a trop peu d'actualités.
    `une` : l'actualité de tête de l'accueil, toujours citée parmi les moteurs si elle compte dans le score.
    `veille` : les moteurs du jour précédent. Leur affaire compte encore dans la note, mais laisse sa place à la suivante parmi les
    moteurs cités (demande du propriétaire, 25 décembre 2026 : Starlink était en tête deux jours de suite).
    `anciennes` : les fiches parues avant la veille. Un fait qu'elles donnaient déjà n'est plus une nouvelle du jour, même repris hier par un
    autre média : il passe aussi après les autres (29 décembre 2026 : un bilan d'Ebola du 26 cité en premier le 29)."""
    pesees = pesees_de(fiches)
    if len(pesees) < MIN_FICHES:
        return None
    total, score = sum(map(importance, pesees)), moyenne(pesees)
    # Moteurs cités : les nouvelles les plus tranchées d'abord, puis les plus reprises. Les nouvelles neutres ne font pas la météo.
    pesees.sort(key=lambda it: (-abs(note_de(it) - 5), -importance(it)))
    deja: set[str] = set()
    if veille or anciennes:
        from reseaux import meme_affaire
        deja = {it["id"] for it in pesees if any(it["id"] == v["id"] or meme_affaire(it.get("titre_fr") or it["titre"], v["titre"]) for v in veille or [])
                or any(deja_paru(it, x) for x in anciennes or [])}
        pesees.sort(key=lambda it: it["id"] in deja)      # tri stable : les affaires de la veille passent après les autres
        une = None if une in deja else une
    de = {k: [it for it in pesees if cote_de(it) == k] for k in ("off", "on")}
    cote = "off" if score < SEUIL_INQUIET else "on" if score >= SEUIL_RASSURE else "les deux"
    if cote == "les deux":
        choisis = [it for it in pesees if it in de["off"][:2] + de["on"][:2]]
    else:
        # Deux moteurs dans le sens du résultat et le plus repris en face : la météo dit aussi ce qui la retient (25 décembre 2026 : la prière du
        # pape, première à l'accueil, n'apparaissait nulle part). Rien en face : trois dans le même sens.
        en_face = sorted(de["on" if cote == "off" else "off"], key=lambda it: (it["id"] in deja, -importance(it)))[:1]
        choisis = de[cote][:3 - len(en_face)] + en_face
    tete = next((it for it in pesees if it["id"] == une), None)
    if tete and tete not in choisis:                  # elle prend la place du dernier moteur de son sens
        rang = max((n for n, it in enumerate(choisis) if cote_de(it) == cote_de(tete)), default=len(choisis) - 1)
        choisis = choisis[:max(rang, 0)] + [tete] + choisis[max(rang, 0) + 1:]
    facteurs = [{"id": it["id"], "titre": it.get("titre_fr") or it["titre"], "sens": cote_de(it), "facteur": it["climat"].get("facteur", ""),
                 "part": round(100 * importance(it) / total)} for it in choisis]
    # Les deux côtés (les trois premiers de chacun), montrés côte à côte sur ordinateur ; les moteurs cités sur téléphone viennent en premier.
    cotes = {k: [it.get("titre_fr") or it["titre"] for it in choisis + [x for x in pesees if x not in choisis] if cote_de(it) == k][:3] for k in de}
    return {"score": score, "etiquette": etiquette(score), "nb": len(pesees), "cote": cote, "facteurs": facteurs, "cotes": cotes, "sur": 10,
            "inquietent": len(de["off"]), "rassurent": len(de["on"]), "temps": repartition(pesees)}


def raison(jour: dict) -> str:
    """Sous la note : combien de nouvelles la font, rien de plus (demande du propriétaire, 25 décembre 2026 ; l'histogramme montre le détail).
    La phrase du temps la remplace si le compte manque."""
    nb = jour.get("nb")
    return f"{nb} nouvelle{'s' if nb > 1 else ''}" if nb else meteo(jour["score"])[2]


def titre_lisible(it: dict) -> str:
    """Le titre entier s'il tient (une vraie phrase, avec ses articles), sinon le titre court, plus télégraphique."""
    entier = it.get("titre_fr") or it["titre"]
    return entier if len(entier) <= TITRE_LISIBLE else it.get("titre_court") or entier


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


def _une(donnees: dict) -> str | None:
    """Identifiant de la première actualité de l'accueil."""
    try:
        import actualite                  # actualite importe ce module : import au moment de l'appel
        return next((it["id"] for it in actualite.tete_du_jour(donnees, 1)), None)
    except Exception:       # noqa: BLE001 — la météo ne dépend jamais de ce choix
        return None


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
        for j in donnees["jours"]:                      # la note de chaque carte
            classer([it for it in donnees["jours"][j] if not it.get("incoherent") and not it.get("doublon_de")], cache, corrections)
        du_jour = None
        for j in sorted(donnees["jours"]):
            veille = (dt.date.fromisoformat(j) - dt.timedelta(days=1)).isoformat()
            res = calculer(_fenetre(donnees, j), _une(donnees) if j == jour else None, (histo["jours"].get(veille) or {}).get("facteurs"),
                           [it for k in donnees["jours"] if k < veille for it in donnees["jours"][k] if not it.get("incoherent")])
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
            avant, ici = histo["jours"].get(precedent), histo["jours"][j]          # jamais d'écart entre l'ancienne échelle et la note sur 10
            ici["variation"] = None if avant is None or avant.get("sur") != ici.get("sur") else ici["score"] - avant["score"]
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


def _jour_court(iso: str) -> str:
    return f"{int(iso[8:10])} {MOIS[int(iso[5:7]) - 1]}"


# Le temps est l'image de la note affichée : 0 à 2 tempête, 3 et 4 averses, 5 variable, 6 et 7 soleil voilé, 8 à 10 grand soleil.
# Même découpage dans « On rembobine » (actualite.py, METEO du lecteur).
# Un seul mot par temps, partout (demande du propriétaire, 25 décembre 2026 : la légende disait « Mitigé », les cases « Temps variable »).
METEO = [(25, "⛈️", "Alarmant", "Les nouvelles sont très inquiétantes."),
         (45, "🌧️", "Inquiétant", "Les nouvelles inquiètent plus qu’elles ne rassurent."),
         (55, "⛅", "Mitigé", "Les nouvelles sont mitigées, entre inquiétude et espoir."),
         (75, "🌤️", "Rassurant", "Les nouvelles rassurent plus qu’elles n’inquiètent."),
         (101, "☀️", "Excellent", "Les nouvelles sont très rassurantes.")]


# Photo de fond de chaque temps (assets/meteo, photos Pexels libres de droits) : fichier et photographe, dans l'ordre de METEO.
PHOTOS_METEO = [("tempete", "Salem Raju"), ("pluie", "Onur Kara"), ("partage", "Devyn Breslin"),
                ("eclaircies", "Bejan Adrian"), ("soleil", "Lisa Simpson")]


def photo_meteo(score: int) -> tuple[str, str]:
    """(chemin de la photo, photographe) du temps qui correspond au score."""
    s = max(0, min(100, int(score)))
    k = next(i for i, m in enumerate(METEO) if s < m[0])
    fichier, auteur = PHOTOS_METEO[k]
    return f"assets/meteo/{fichier}.jpg", auteur


# « Rassurant » : un soleil dans la brume, dessiné ici car aucun émoji ne le montre (demande du propriétaire, 25 décembre 2026 : 🌤️ et ⛅ se
# confondaient). Dans les données et les contrôles, ce temps garde son émoji 🌤️ ; seul l'affichage passe par `icone`.
BRUME = ('<svg class="brume" viewBox="0 0 24 24" width="1.2em" height="1.2em" style="display:inline-block;vertical-align:-.22em;overflow:visible" aria-hidden="true" focusable="false">'
         '<g stroke="#ffb82e" stroke-width="2" stroke-linecap="round"><path d="M12 1v2.2M4.2 4.2l1.6 1.6M19.8 4.2l-1.6 1.6M1 12h2.2M20.8 12H23"/></g>'
         '<path d="M5.9 14a6.3 6.3 0 1 1 12.2 0z" fill="#ffb82e"/><g stroke="#c9d3df" stroke-width="2.1" stroke-linecap="round"><path d="M3 17h18M6 20.4h12M9.5 23.6h5"/></g></svg>')


def icone(ico: str) -> str:
    """L'icône d'un temps telle qu'elle s'affiche."""
    return BRUME if ico == "🌤️" else ico


SUR_10 = '<i style="font:500 max(.4em,.66rem) Inter,sans-serif;letter-spacing:0;opacity:.65">/10</i>'        # petit rappel de l'échelle, après chaque note


def note(score: int | None) -> int | str:
    """La note montrée : un nombre entier de 0 à 10 (demande du propriétaire : pas de virgule), même arrondi que les pages ; un tiret sans mesure."""
    return "–" if score is None else (score + 5) // 10


def note_html(score: int) -> str:
    return f"{note(score)}{SUR_10}"


def ecart_net(score: int, avant: int | None) -> int | None:
    """L'écart entre deux notes affichées, en points ; 0 s'il est trop petit pour vouloir dire quelque chose ; None sans point de comparaison."""
    if avant is None:
        return None
    return note(score) - note(avant) if abs(score - avant) >= ECART_NET else 0


def meteo(score: int) -> tuple[str, str, str]:
    """(icône, titre, phrase) du bulletin météo pour un score de 0 à 100."""
    s = max(0, min(100, int(score)))
    return next((ico, titre, phrase) for borne, ico, titre, phrase in METEO if s < borne)


def bloc_html(histo: dict | None = None, semaine: str = "") -> str:
    """Second bloc de la page Climat : le graphique des 7 jours. Vide sans score."""
    d = dernier(histo)
    if not d:
        return ""
    return ('<section class="actu-bloc cl-bloc" id="climat" aria-labelledby="t-cl"><div class="wrap">'
            '<h2 class="actu-label" id="t-cl">7 jours d’actu</h2><div class="cl-carte">'
            + semaine + "</div></div></section>")


CSS = """  /* ---- Climat des nouvelles ---- */
  .cl-carte{ background:var(--surface); border:1px solid var(--line,rgba(255,255,255,.08)); border-radius:14px; padding:18px 20px 16px; max-width:760px; }
  .cl-q{ font-family:"JetBrains Mono",monospace; font-size:.66rem; letter-spacing:.08em; text-transform:uppercase; color:var(--gold); margin:16px 0 6px; }
  .cl-jours{ display:flex; margin:2px 0 4px; } .cl-jours > div{ flex:1 1 auto; }
  .cl-jours b{ display:block; font:700 2.5rem/1.1 "Fraunces",Georgia,serif; color:var(--paper); }
  .cl-jours span{ display:flex; align-items:center; gap:7px; font-size:.82rem; font-weight:600; white-space:nowrap; color:var(--paper); }
  .cl-jours i{ flex:none; width:16px; height:5px; border-radius:3px; }
  .cl-ondes{ display:block; width:100%; max-width:580px; height:auto; margin:4px auto 0; }
  .cl-liste{ list-style:none; margin:0; padding:0; display:grid; gap:6px; }
  .cl-f{ display:flex; gap:8px; align-items:baseline; }
  .cl-f a{ color:var(--paper); text-decoration:none; }
  .cl-f a:hover{ color:var(--gold); }
  .cl-s{ flex:none; color:var(--paper-dim); }
  .cl-avert{ margin:14px 0 0; font-size:.78rem; color:var(--paper-dim); line-height:1.45; }
  @media (max-width:520px){ .cl-carte{ padding:16px 14px 14px; } }
"""
