"""Nouvelles réunies sous une même fiche : toutes sont lues, aucune n'est supposée identique aux autres (demande du propriétaire, 30 décembre 2026).

Jusque-là, la fiche gardait le texte de la plus récente et les détails des autres disparaissaient (« Trump menace Cuba » ne disait plus
que des experts contestent la menace). Un modèle lit tout, garde le résumé en place sauf s'il est contredit, nuancé ou dépassé, et ajoute jusqu'à trois faits (`points`), visibles quand on déplie
la carte ; un second appel contrôle chaque phrase. Une phrase refusée, creuse ou redite n'est pas gardée ; sans réponse sûre, le résumé
en place reste. Une fiche n'est relue que si une nouvelle s'y ajoute (`reunis`).
"""
from __future__ import annotations

import hashlib
import os
import re
from concurrent.futures import ThreadPoolExecutor

import actualite as a

MODELE_CONTROLE = "google/gemini-3.7-flash"       # DeepSeek laissait passer des faits d'une autre affaire (essai du 30 décembre 2026)
NOTE_CONTROLE = 3         # Gemini contrôle les nouvelles importantes ; DeepSeek, dix fois moins cher, les autres
JOURS = 2                 # aujourd'hui et hier
FICHES_MAX = 40           # par passage, les plus importantes d'abord
ARTICLES_MAX = 40         # par fiche, les plus récents d'abord
POINTS_MAX, POINT_LONG = 3, 160
RENVOI = re.compile(r",?\s*\b(?:selon|d['’]après)\s+(?:l['’]|les\s+|plusieurs\s+|un\s+|des\s+)?(?:articles?|médias|sources?)\b[\w\s,]*(?=\.$)", re.I)
# La phrase parle des articles au lieu des faits (« aucun article ne conteste… »), ou emploie un sigle que tout le monde ne connaît pas.
INTERNE = re.compile(r"\barticles?\b(?!\s+(?:\d|premier))|\baucune source\b|\bnotre correspondant", re.I)
SIGLES_CONNUS = {"ONU", "IA", "OTAN", "SNCF", "RATP", "CNIL", "INSEE", "SMIC", "TGV", "PSG", "NASA", "FBI", "CIA", "BBC", "HBO", "OMS", "RN", "LFI", "PS", "PCF", "LR", "UE", "EDF", "BHV", "GPS", "ADN", "SUV", "PDG", "ONG", "II", "III", "IV", "VI", "XIV", "XVI"}

REDIGER = """Plusieurs articles ont été réunis sous une seule fiche d'actualité, lue par un public français non spécialiste. Lis-les TOUS : aucun n'est supposé identique aux autres.
Titre de la fiche : « {titre} »
Résumé actuel : « {resume} »

Renvoie un JSON : {{"resume": "...", "faits": ["...", "..."]}}
- resume : le résumé actuel, recopié MOT POUR MOT, sauf si un article le contredit, le nuance (accusation contestée, doute, démenti) ou le dépasse (bilan, décision plus récents). Seulement dans ce cas, réécris-le : deux phrases courtes, 240 caractères au plus EN TOUT, qui gardent ses faits utiles et ajoutent la nuance, sans répéter le titre.
- faits : de 0 à 3 faits importants que ni le titre ni le resume ne disent, une phrase simple de 130 caractères au plus chacun. Par ordre de priorité : 1. un désaccord ou un doute sur ce que dit le titre ; 2. une conséquence concrète pour les gens ; 3. un chiffre ; 4. une réaction importante. Chaque fait porte sur l'événement du titre et apprend quelque chose de précis au lecteur. Pas de remplissage : liste vide si les articles n'ajoutent rien.
Règles :
- Uniquement ce que disent les articles. Une affirmation garde son auteur (« selon des experts », « selon l'ONU »). N'écris jamais « selon un article », « selon plusieurs médias » ni un numéro d'article, et ne parle jamais des articles eux-mêmes.
- Deux chiffres différents pour la même chose : garde celui de l'article le plus récent.
- Ignore un article qui raconte un autre événement que celui du titre.
- Chaque fait se comprend seul. La fonction d'une personne (ministre, président…) n'est écrite que si un article la donne noir sur blanc, jamais de mémoire : dans le doute, le nom seul ; un nom peu connu sans fonction donnée : laisse le fait de côté. Ni sigle ni jargon. Écris « américain », jamais « états-unien ».

ARTICLES (du plus récent au plus ancien) :
{articles}"""

VERIFIER = """Contrôle ces phrases numérotées avec les articles. Elles sont affichées sous le titre « {titre} ». Une phrase est FAUSSE si un nom, un chiffre, un lieu, une date, un auteur, la fonction d'une personne (ministre de quoi, président de quoi) ou une affirmation n'est dans aucun article, ou est démenti par un article plus récent.  N'utilise pas ce que tu sais par ailleurs : seuls les articles comptent. Un résumé fidèle ou une traduction n'est pas faux.
Renvoie un JSON : {{"controle": [{{"numero": 1, "juste": true, "utile": true}}]}}, une ligne par phrase. utile vaut false si la phrase raconte une autre affaire que celle du titre (même pays ou mêmes personnes ne suffit pas), répète le titre ou une autre phrase, ou n'apprend rien de précis au lecteur (« l'affaire intrigue », « des divergences sont apparues »).

PHRASES :
{phrases}

ARTICLES :
{articles}"""


def groupes(donnees: dict) -> dict[str, list[dict]]:
    """Fiche gardée → toutes les fiches réunies sous elle, y compris par étapes (A dans B, puis B dans C)."""
    fiches = {it["id"]: it for items in donnees["jours"].values() for it in items}
    sortie: dict[str, list[dict]] = {}
    for it in fiches.values():
        if not it.get("doublon_de") or it.get("depassee") or it.get("incoherent"):
            continue
        cle, vus = it["id"], set()
        while cle in fiches and fiches[cle].get("doublon_de") and cle not in vus:
            if fiches[cle].get("depassee"):          # démentie depuis : ses faits ne remontent pas
                cle = ""
                break
            vus.add(cle)
            cle = fiches[cle]["doublon_de"]
        if cle in fiches and cle not in vus:
            sortie.setdefault(cle, []).append(it)
    return sortie


def empreinte(it: dict, membres: list[dict]) -> str:
    return hashlib.sha1("|".join([it.get("titre_fr") or it["titre"]] + sorted(m["id"] for m in membres)).encode()).hexdigest()[:12]


def textes(it: dict, membres: list[dict]) -> str:
    blocs = []
    toutes = sorted([it] + membres, key=lambda x: str(x.get("texte_du") or x.get("recent") or x.get("date") or ""), reverse=True)
    for n, x in enumerate(toutes[:ARTICLES_MAX], 1):
        lignes = [f"[{n}] {str(x.get('texte_du') or x.get('recent') or x.get('date') or '')[:16]}", f"titre : {x['titre']}"]
        if x.get("en_clair") and not x.get("reunis"):          # jamais notre propre résumé comme source
            lignes.append(f"résumé : {x['en_clair']}")
        lignes += [f"extrait : {e[:350]}" for e in (x.get("extraits") or [])[:2]]
        blocs.append("\n  ".join(lignes))
    return "\n".join(blocs)


def nombres(texte: str) -> set[str]:
    return set(re.findall(r"\d+", re.sub(r"(?<=\d)[\s\u202f\u00a0.,](?=\d{3}\b)", "", texte or "")))


def propre(phrase) -> str:
    t = RENVOI.sub("", re.sub(r"\s+", " ", str(phrase or "")).strip())
    return t if t.endswith((".", "»", "!", "?")) else t + "." if t else ""


def lisible(phrase: str, titre: str) -> bool:
    sigles = set(re.findall(r"\b[A-Z]{2,}\b", phrase)) - SIGLES_CONNUS - set(re.findall(r"\b[A-Z]{2,}\b", titre))
    return not INTERNE.search(phrase) and not sigles and not a.est_anglais(phrase)


def redite(phrase: str, deja: list[str]) -> bool:
    """La phrase n'apprend rien de plus : six de ses mots importants sur dix sont déjà dits, sans nombre nouveau."""
    mots, dits = a._mots_forts(phrase), a._mots_forts(" ".join(deja))
    return not mots or (len(mots & dits) >= .6 * len(mots) and not nombres(phrase) - nombres(" ".join(deja)))


def defaut_resume(titre: str, resume: str, actuel: str) -> str:
    """Ce qui empêche ce nouveau résumé de remplacer l'actuel, ou « » s'il convient."""
    if not 60 <= len(resume) <= a.RESUME_MAX:
        return f"Il fait {len(resume)} caractères : 240 au plus, en deux phrases courtes."
    if nombres(actuel) - nombres(resume) and not nombres(resume) - nombres(actuel):
        return "Il perd un chiffre ou une date du résumé actuel."
    for phrase in re.split(r"(?<=[.!?])\s+", resume):
        mots = a._mots_forts(phrase)
        if phrase not in actuel and len(mots & a._mots_forts(titre)) >= .5 * len(mots) and not nombres(phrase) - nombres(titre):
            return f"La phrase « {phrase} » répète le titre."
    return ""


def lire(it: dict, membres: list[dict], appel, appel_controle) -> tuple[str, list[str]] | None:
    """(résumé ou « », faits) confirmés ; None si le modèle n'a pas répondu comme il faut (la fiche sera relue au passage suivant)."""
    titre, articles = it.get("titre_fr") or it["titre"], textes(it, membres)
    actuel = it.get("en_clair") or ""
    demande = REDIGER.format(titre=titre, resume=actuel or "(aucun : écris-le)", articles=articles)
    for essai in (1, 2):
        rep = appel(demande)
        if not isinstance(rep, dict) or not isinstance(rep.get("faits"), list):
            return None
        resume = propre(rep.get("resume"))
        defaut = "" if resume == actuel else defaut_resume(titre, resume, actuel)
        if not defaut:
            break
        if essai == 1:
            demande += f"\n\nATTENTION, ton resume précédent a été refusé : « {resume} » {defaut} Réécris-le."
    phrases = [resume] + [propre(f if not isinstance(f, dict) else f.get("texte")) for f in rep["faits"][:POINTS_MAX + 2]]
    controle = appel_controle(VERIFIER.format(titre=titre, phrases="\n".join(f"{n}. {p}" for n, p in enumerate(phrases, 1)), articles=articles))
    lignes = controle.get("controle") if isinstance(controle, dict) else None
    if not isinstance(lignes, list):
        return None
    justes = {str(x.get("numero")) for x in lignes if isinstance(x, dict) and x.get("juste") is True and (x.get("utile") is not False or str(x.get("numero")) == "1")}
    connus = nombres(articles + " " + titre)
    sur = [str(n) in justes and nombres(p) <= connus and lisible(p, titre) for n, p in enumerate(phrases, 1)]
    if defaut or not sur[0] or resume == actuel:
        resume = ""
    deja, points = [titre, resume or actuel], []
    for p, ok in list(zip(phrases, sur))[1:]:
        if ok and len(points) < POINTS_MAX and 25 <= len(p) <= POINT_LONG and not redite(p, deja):
            points.append(p)
            deja.append(p)
    return resume, points


def mettre_a_jour(donnees: dict, appel=None, appel_controle=None, journal=print) -> int:
    """Relit les fiches d'aujourd'hui et d'hier qui réunissent plusieurs nouvelles. Renvoie le nombre de fiches relues."""
    par_fiche, a_lire = groupes(donnees), []
    for j in sorted(donnees["jours"], reverse=True)[:JOURS]:
        for it in donnees["jours"][j]:
            membres = par_fiche.get(it["id"])
            if membres and not it.get("doublon_de") and not it.get("incoherent") and it.get("reunis") != empreinte(it, membres):
                a_lire.append((it, membres))
    a_lire = sorted(a_lire, key=lambda x: x[0].get("note") or 0, reverse=True)[:FICHES_MAX]
    if not a_lire:
        return 0
    if appel is None:
        cle = os.environ.get("OPENROUTER_API_KEY")
        if not cle:
            journal("Pas de clé OPENROUTER_API_KEY : nouvelles réunies non relues.")
            return 0
        appel, appel_controle = a._appel_modele(a.MODELE, cle), appel_controle or a._appel_modele(MODELE_CONTROLE, cle)

    def essai(couple):
        try:
            return lire(*couple, appel, appel_controle if appel_controle and (couple[0].get("note") or 0) >= NOTE_CONTROLE else appel)
        except Exception as err:        # noqa: BLE001 — jamais bloquant : la fiche garde son texte
            journal(f"Nouvelles réunies : fiche ignorée, relue au prochain passage ({type(err).__name__})")
            return None

    with ThreadPoolExecutor(6) as ex:
        resultats = list(ex.map(essai, a_lire))
    faites = 0
    for (it, membres), res in zip(a_lire, resultats):
        if res is None:
            continue
        resume, points = res
        relue = it.get("coherence") == a.empreinte_coherence(it)
        if resume:
            it["en_clair"] = resume
            it.pop("resume_source", None)
            # Le texte est aussi récent que le dernier article lu : un doublon plus ancien ne le remplace pas au passage suivant.
            dates = [x["texte_du"] for x in [it] + membres if a._instant(x.get("texte_du"))]
            if dates:
                it["texte_du"] = max(dates, key=a._instant)
        it["points"], it["reunis"] = points, empreinte(it, membres)
        if relue:
            it["coherence"] = a.empreinte_coherence(it)
        faites += 1
    journal(f"Nouvelles réunies : {faites} fiche(s) relue(s) en entier, {sum(bool(r and r[0]) for r in resultats)} résumé(s) refait(s), "
            f"{sum(len(r[1]) for r in resultats if r)} fait(s) ajouté(s)")
    return faites
