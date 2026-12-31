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

import dates_texte
import actualite as a

MODELE_SECOURS = "google/gemini-3.7-flash"        # écrit quand le forfait n'est pas disponible (choix du propriétaire, 30 décembre 2026) ; DeepSeek contrôle toujours
JOURS = 2                 # aujourd'hui et hier
LOT, LOT_SIGNES = 5, 40_000
FICHES_MAX = 40           # par passage, les plus importantes d'abord
ARTICLES_MAX = 40         # par fiche, les plus récents d'abord
POINTS_MAX, POINT_LONG = 3, 160
RENVOI = re.compile(r",?\s*\b(?:selon|d['’]après)\s+(?:l['’]|les\s+|plusieurs\s+|un\s+|des\s+)?(?:articles?|médias|sources?)\b[\w\s,]*(?=\.$)", re.I)
# La phrase parle des articles au lieu des faits (« aucun article ne conteste… »), ou emploie un sigle que tout le monde ne connaît pas.
INTERNE = re.compile(r"\barticles?\b(?!\s+(?:\d|premier))|\baucune source\b|\bnotre correspondant", re.I)
SIGLES_CONNUS = {"ONU", "IA", "OTAN", "SNCF", "RATP", "CNIL", "INSEE", "SMIC", "TGV", "PSG", "NASA", "FBI", "CIA", "BBC", "HBO", "OMS", "RN", "LFI", "PS", "PCF", "LR", "UE", "EDF", "BHV", "GPS", "ADN", "SUV", "PDG", "ONG", "II", "III", "IV", "VI", "XIV", "XVI"}

REDIGER = """Tu tiens une page d'actualité lue par un public français non spécialiste. Sous chaque fiche ci-dessous, plusieurs articles ont été réunis. Lis-les TOUS : aucun n'est supposé identique aux autres.

Renvoie un JSON, un élément par fiche, l'id recopié à l'identique : {{"items": [{{"id": "...", "resume": "...", "faits": ["...", "..."]}}]}}
- resume : le résumé actuel, recopié MOT POUR MOT, sauf si un article le contredit, le nuance (accusation contestée, doute, démenti) ou le dépasse (bilan, décision plus récents), ou s'il se trompe de date ou d'ordre des événements. Seulement dans ce cas, réécris-le : deux phrases courtes, 240 caractères au plus EN TOUT, qui gardent ses faits utiles et ajoutent la nuance, sans répéter le titre.
- faits : de 0 à 3 faits importants que ni le titre ni le resume ne disent, une phrase simple de 130 caractères au plus chacun. Par ordre de priorité : 1. un désaccord ou un doute sur ce que dit le titre ; 2. une conséquence concrète pour les gens ; 3. un chiffre ; 4. une réaction importante. Chaque fait porte sur l'événement précis du titre (titre sur des arrestations : pas les réactions d'autres pays à la guerre) et apprend quelque chose de précis au lecteur. Pas de remplissage : liste vide si les articles n'ajoutent rien.
Règles :
- Uniquement ce que disent les articles. Une affirmation garde son auteur (« selon des experts », « selon l'ONU »). N'écris jamais « selon un article », « selon plusieurs médias » ni un numéro d'article, et ne parle jamais des articles eux-mêmes.
- Deux chiffres ou deux dates différents pour la même chose : s'il s'agit d'un bilan qui évolue, garde le plus récent ; sinon les articles se contredisent, laisse ce fait de côté.
- Ignore un article qui raconte un autre événement que celui du titre.
- Chaque fait se comprend seul. La fonction d'une personne (ministre, président…) n'est écrite que si un article la donne noir sur blanc, jamais de mémoire : dans le doute, le nom seul ; un nom peu connu sans fonction donnée : laisse le fait de côté. Ni sigle ni jargon. Écris « américain », jamais « états-unien ».

- N'utilise pour une fiche que ses propres articles (du plus récent au plus ancien), jamais ceux d'une autre fiche.

FICHES :

{fiches}"""

VERIFIER = """Contrôle ces phrases numérotées avec les articles. Elles sont affichées sous le titre « {titre} ». Une phrase est FAUSSE si un nom, un chiffre, un lieu, une date, un auteur, la fonction d'une personne (ministre de quoi, président de quoi) ou une affirmation n'est dans aucun article, ou est démenti par un article plus récent, ou si les articles donnent des dates ou des chiffres différents pour ce même fait (hors bilan qui évolue). N'utilise pas ce que tu sais par ailleurs : seuls les articles comptent. Un résumé fidèle ou une traduction n'est pas faux.
Renvoie un JSON : {{"controle": [{{"numero": 1, "juste": true, "utile": true}}]}}, une ligne par phrase. utile vaut false si la phrase raconte une autre affaire que celle du titre (même pays ou mêmes personnes ne suffit pas ; titre sur des arrestations : les réactions d'autres pays à la guerre sont une autre affaire), répète le titre ou une autre phrase, ou n'apprend rien de précis au lecteur (« l'affaire intrigue », « des divergences sont apparues »).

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


def bloc(it: dict, membres: list[dict], refus: str = "") -> str:
    return (f"=== id : {it['id']}\nTitre de la fiche : « {it.get('titre_fr') or it['titre']} »\nRésumé actuel : « {it.get('en_clair') or '(aucun : écris-le)'} »\n"
            + (f"ATTENTION, {refus} Réécris-le.\n" if refus else "") + f"Articles :\n{textes(it, membres)}")


def lots(couples: list) -> list[list]:
    """Cinq fiches au plus par demande, et jamais trop de texte à la fois."""
    sortie, taille = [[]], 0
    for couple in couples:
        poids = len(textes(*couple))
        if sortie[-1] and (len(sortie[-1]) >= LOT or taille + poids > LOT_SIGNES):
            sortie.append([])
            taille = 0
        sortie[-1].append(couple)
        taille += poids
    return [lot for lot in sortie if lot]


def rediger(couples: list, ecrire, journal=print) -> dict[str, dict]:
    """id → {"resume", "faits"} ; un résumé refusé est redemandé une fois, puis laissé (l'actuel reste)."""
    recus: dict[str, dict] = {}
    refus: dict[str, str] = {}
    a_faire = couples
    for _ in range(2):
        for lot in lots(a_faire):
            try:
                rep = {str(x.get("id")): x for x in a.elements_reponse(ecrire(REDIGER.format(fiches="\n\n".join(bloc(*c, refus.get(c[0]["id"], "")) for c in lot))))}
            except Exception as err:        # noqa: BLE001 — jamais bloquant : ces fiches seront relues au prochain passage
                journal(f"Nouvelles réunies : lot ignoré, relu au prochain passage ({type(err).__name__})")
                continue
            for it, _membres in lot:
                x = rep.get(it["id"])
                if not x or not isinstance(x.get("faits"), list):
                    continue
                resume, actuel = propre(x.get("resume")), it.get("en_clair") or ""
                defaut = "" if resume == actuel else defaut_resume(it.get("titre_fr") or it["titre"], resume, actuel)
                refus[it["id"]] = f"ton résumé précédent a été refusé : « {resume} » {defaut}" if defaut else ""
                recus[it["id"]] = {"resume": "" if defaut or resume == actuel else resume, "faits": [propre(f) for f in x["faits"][:POINTS_MAX + 2]]}
        a_faire = [c for c in couples if refus.get(c[0]["id"])]
        if not a_faire:
            break
    return recus


def controler(it: dict, membres: list[dict], ecrit: dict, controle) -> tuple[str, list[str]] | None:
    """(nouveau résumé ou « », faits) confirmés ; None si le contrôle n'a pas répondu (la fiche sera relue au passage suivant)."""
    titre, articles, resume = it.get("titre_fr") or it["titre"], textes(it, membres), ecrit["resume"]
    phrases = [resume or it.get("en_clair") or ""] + ecrit["faits"]
    if not resume and not ecrit["faits"]:
        return "", []
    rep = controle(VERIFIER.format(titre=titre, phrases="\n".join(f"{n}. {p}" for n, p in enumerate(phrases, 1)), articles=articles))
    lignes = rep.get("controle") if isinstance(rep, dict) else None
    if not isinstance(lignes, list):
        return None
    justes = {str(x.get("numero")) for x in lignes if isinstance(x, dict) and x.get("juste") is True and (x.get("utile") is not False or str(x.get("numero")) == "1")}
    connus = nombres(articles + " " + titre)
    sur = [str(n) in justes and nombres(p) <= connus and lisible(p, titre) and not dates_texte.defauts(p) for n, p in enumerate(phrases, 1)]
    if not sur[0]:
        resume = ""
    deja, points = [titre, resume or it.get("en_clair") or ""], []
    for p, ok in list(zip(phrases, sur))[1:]:
        if ok and len(points) < POINTS_MAX and 25 <= len(p) <= POINT_LONG and not redite(p, deja):
            points.append(p)
            deja.append(p)
    return resume, points


def mettre_a_jour(donnees: dict, ecrire=None, controle=None, journal=print) -> int:
    """Relit les fiches d'aujourd'hui et d'hier qui réunissent plusieurs nouvelles. Renvoie le nombre de fiches relues.
    Sonnet écrit, sur le forfait (choix du propriétaire, 30 décembre 2026) ; forfait à préserver ou panne : Gemini, par OpenRouter.
    DeepSeek contrôle chaque phrase dans les deux cas."""
    par_fiche, a_lire = groupes(donnees), []
    for j in sorted(donnees["jours"], reverse=True)[:JOURS]:
        for it in donnees["jours"][j]:
            membres = par_fiche.get(it["id"])
            if membres and not it.get("doublon_de") and not it.get("incoherent") and it.get("reunis") != empreinte(it, membres):
                a_lire.append((it, membres))
    a_lire = sorted(a_lire, key=lambda x: x[0].get("note") or 0, reverse=True)[:FICHES_MAX]
    if not a_lire:
        return 0
    if ecrire is None:
        cle = os.environ.get("OPENROUTER_API_KEY")
        if not cle:
            journal("Pas de clé OPENROUTER_API_KEY : nouvelles réunies non relues.")
            return 0
        import redaction_claude
        controle = a._appel_modele(a.MODELE, cle)
        ecrire = redaction_claude.pour_titres(a._appel_modele(MODELE_SECOURS, cle), journal, "nouvelles réunies")
    controle = controle or ecrire
    ecrits = rediger(a_lire, ecrire, journal)

    def essai(couple):
        it, membres = couple
        ecrit = ecrits.get(it["id"])
        if not ecrit:
            return None
        try:
            return controler(it, membres, ecrit, controle)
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


def essai(combien: int) -> None:
    """Essai sans rien enregistrer : relit les fiches les plus importantes et montre avant et après (workflow « Essai de rédaction par Claude »)."""
    donnees = a.charger_json(a.HISTORIQUE, {})
    par_fiche = groupes(donnees)
    fiches = [it for j in sorted(donnees["jours"], reverse=True)[:JOURS] for it in donnees["jours"][j] if it["id"] in par_fiche and not it.get("doublon_de") and not it.get("incoherent")]
    fiches = sorted(fiches, key=lambda it: it.get("note") or 0, reverse=True)[:combien]
    donnees["jours"] = {donnees["genere_le"]: fiches + [m for it in fiches for m in par_fiche[it["id"]]]}
    avant = {it["id"]: (it.get("en_clair"), it.get("points")) for it in fiches}
    for it in fiches:
        it.pop("reunis", None)
    mettre_a_jour(donnees)
    for it in fiches:
        resume, points = avant[it["id"]]
        print(f"\n# {it.get('titre_fr') or it['titre']}\n  avant : {resume}\n  après : {'(gardé)' if it.get('en_clair') == resume else it.get('en_clair')}")
        print("\n".join([f"    avant - {p}" for p in points or []] + [f"    APRÈS - {p}" for p in it.get("points") or []]))


if __name__ == "__main__":
    import sys
    essai(int(sys.argv[1]) if len(sys.argv) > 1 else 10)
