#!/usr/bin/env python3
"""Questions du quiz rédigées par un modèle à partir de l'actualité, puis vérifiées par un second modèle.

Pourquoi : les questions fabriquées mécaniquement (phrase à trou, définition à retrouver) étaient sans intérêt
(retour du propriétaire, 22 décembre 2026). Formule retenue le 22 décembre 2026 (« formule A ») : chaque actualité
importante ou majeure de la page « L'actualité » reçoit trois questions, une par niveau :
- 1, facile : le fait principal (qui, quoi, où) ;
- 2, moyen : un autre acteur, lieu ou institution de la même nouvelle ;
- 3, difficile : le contexte (pourquoi, en réaction à quoi, quel enjeu), toujours écrit dans la source.
DeepSeek écrit, Gemini relit chaque question avec sa source et écarte ce qui n'est pas exact, trouvable ou clair.
Jamais de chiffre ni de date à retenir, jamais de prévision ni de scénario : seulement des faits.

À chaque passage, seules les actualités qui n'ont pas encore été traitées partent au modèle : rien n'est payé deux fois.
Les questions sont gardées FENETRE jours dans data/quiz.json. Coût visé : 1,5 à 3 centimes par jour.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
from pathlib import Path

import actualite as a

RACINE = Path(__file__).resolve().parents[2]
FICHIER = RACINE / "data" / "quiz.json"
FENETRE = 7                  # jours de questions gardées (environ 60 par jour : la page reste légère)
JOURS_SOURCES = 2            # actualités du jour et de la veille
NIVEAU_MIN = 2               # importance minimale d'une actualité (2 = importante, 3 = majeure)
MAX_PAR_PASSAGE = 40         # plafond d'actualités envoyées en un passage (garde-fou de coût)
LOT = 10                     # actualités par demande de rédaction
LOT_VERIF = 15               # questions par demande de relecture
NIVEAUX = {1: "facile", 2: "moyen", 3: "difficile"}

PROMPT = """Tu écris le quiz d'un site d'actualité français grand public. Pour CHAQUE source ci-dessous, écris trois questions
à choix multiples, une par niveau, à partir de cette source seulement :
- niveau 1, facile : le fait principal de la nouvelle (qui, quoi, où). Une personne qui a vu passer le titre trouve.
- niveau 2, moyen : un autre acteur connu de la même nouvelle (un pays, un dirigeant, une institution, une entreprise).
- niveau 3, difficile : une connaissance de fond liée à la nouvelle, qu'une personne bien informée peut avoir SANS avoir lu
  l'article : le dirigeant en place, l'organisation concernée, le pays voisin, l'œuvre connue d'un artiste, la cause connue
  d'une crise. Exemples : « Quel secrétaire général Catherine Pollard doit-elle remplacer ? » (António Guterres) ;
  « Pour quel réalisateur Lance Henriksen a-t-il tourné Aliens et Terminator ? » (James Cameron).
Difficile ne veut jamais dire « un détail de l'article » : jamais ce qui est arrivé à une partie des suspects, ce qui
s'est passé après un rassemblement, une mesure secondaire, une déclaration mineure. Si rien de tel n'est possible, saute
ce niveau : mieux vaut deux bonnes questions que trois mauvaises.

Règles pour toutes les questions :
- question courte (moins de 25 mots), claire, qui se comprend seule, sans la source ni les autres questions : nomme toujours
  le sujet (« l'explosion du port de Beyrouth », pas « cette affaire » ni « ces arrestations ») ;
- 4 réponses plausibles du même genre (4 pays, 4 personnes, 4 raisons…), une seule juste ;
- la réponse n'est pas dans l'énoncé ; les trois questions d'une même source ont des réponses différentes ;
- « contexte » : 4 à 10 mots qui disent de quelle nouvelle il s'agit (ex. « Le piratage du Crédit mutuel Arkéa »), affichés
  au-dessus de la question ; ils ne contiennent JAMAIS la réponse. Question et contexte ensemble doivent suffire à comprendre
  ce qu'on demande : jamais « des suspects » ou « l'enquête » sans dire lesquels dans la question ou le contexte.

Interdit :
- un chiffre à deviner (pourcentage, montant, âge, nombre de voix…) ou une date à deviner ;
- une prévision, un scénario, une probabilité, ce qui « pourrait » arriver ;
- un détail sordide, une rumeur.

Typographie française : espace avant « : ; ? ! », guillemets « ».
Réponds en JSON : {{"items": [{{"source": "identifiant", "niveau": 1, "contexte": "…", "question": "…", "choix": ["…", "…", "…", "…"], "bonne": 0, "explication": "une phrase qui donne le fait exact"}}]}}

SOURCES :
{sources}"""

PROMPT_VERIF = """Tu relis les questions d'un quiz d'actualité grand public avant publication. Chaque question a sa SOURCE.
Garde une question seulement si TOUT est vrai :
1. la bonne réponse est exacte d'après la source (ou une connaissance générale certaine et à jour), et aucune autre réponse proposée n'est aussi juste ;
2. c'est un fait (pas une prévision, un scénario ou une probabilité) ;
3. ce n'est ni un chiffre ni une date à deviner ;
4. ce n'est pas un détail qu'on ne connaît qu'en lisant l'article (ce qui est arrivé à une partie des suspects, ce qui
   s'est passé après un rassemblement, une mesure secondaire) : un lecteur bien informé peut répondre ;
5. avec son CONTEXTE, la question est claire sans la source : on sait de quelle nouvelle et de qui ou de quoi elle parle
   (écarte « des suspects », « l'enquête », « ce pont » quand on ne sait pas lesquels) ; le contexte ne donne pas la réponse ; et un lecteur attentif à l'actualité peut la trouver à ce niveau de difficulté.
Réponds en JSON : {{"items": [{{"n": numéro, "ok": true ou false, "raison": "courte raison si false"}}]}}

QUESTIONS :
{questions}"""


def typo(t: str) -> str:
    """Apostrophe typographique et espace insécable avant « ? ! : ; » (règle du site)."""
    t = re.sub(r"\s+([?!:;])", "\u00a0\\1", t.strip().replace("'", "’"))
    return re.sub(r"(?<=\w)([?!])", "\u00a0\\1", t)


def sources(donnees: dict, aujourdhui: dt.date, deja: set[str] | frozenset = frozenset()) -> dict[str, dict]:
    """Actualités importantes et expliquées du jour et de la veille, pas encore traitées, les plus importantes d'abord."""
    candidates = []
    for jour, items in (donnees.get("jours") or {}).items():
        try:
            age = (aujourdhui - dt.date.fromisoformat(jour)).days
        except ValueError:
            continue
        if not 0 <= age < JOURS_SOURCES:
            continue
        for it in items:
            if (it.get("doublon_de") or it.get("incoherent") or not it.get("en_clair") or it["id"] in deja
                    or a.niveau_importance(it) < NIVEAU_MIN):
                continue
            candidates.append((-a.niveau_importance(it), -len(it.get("medias") or []), jour, it))
    candidates.sort(key=lambda c: c[:2])
    s: dict[str, dict] = {}
    for _, _, jour, it in candidates[:MAX_PAR_PASSAGE]:
        extraits = " ".join(x for x in (it.get("extraits") or [])[:3] if isinstance(x, str))[:900]
        s[it["id"]] = {"texte": f'{it.get("titre_fr") or it["titre"]}. {it["en_clair"]} {extraits}'.strip(),
                       "lien": f'actualite.html#n-{it["id"]}', "date": jour}
    return s


VAGUE = re.compile(r"\b(ce|cet|cette|ces)\s", re.I)


def valide(q: dict, srcs: dict) -> bool:
    """Contrôle de forme, sans modèle : quatre choix distincts, une bonne réponse, un niveau, une source connue, pas de chiffre à deviner."""
    choix = q.get("choix")
    if not (isinstance(choix, list) and len(choix) == 4 and all(isinstance(c, str) and c.strip() for c in choix)):
        return False
    if len({c.strip().lower() for c in choix}) != 4 or q.get("bonne") not in (0, 1, 2, 3) or q.get("niveau") not in NIVEAUX:
        return False
    if q.get("source") not in srcs or not (q.get("question") or "").strip() or not (q.get("explication") or "").strip():
        return False
    if sum(bool(re.search(r"\d", c)) for c in choix) >= 3:            # quatre nombres : un chiffre à deviner
        return False
    if re.search(r"sc[ée]nario|probab|pourrait", q["question"], re.I):
        return False
    if VAGUE.search(q["question"]):                                    # « ce pont », « ces tensions » : sujet jamais nommé
        return False
    ctx = (q.get("contexte") or "").strip()
    if not 3 <= len(ctx.split()) <= 14:                                # le rappel du sujet est obligatoire
        return False
    return not donne_reponse(choix[q["bonne"]], q["question"] + " " + ctx)      # ni l'énoncé ni le contexte ne donnent la réponse


def donne_reponse(reponse: str, texte: str) -> bool:
    r = a.norm(re.sub(r"^(le|la|les|l'|l’|un|une|des)\s*", "", reponse.strip(), flags=re.I))
    return len(r) >= 3 and r in a.norm(texte)


def _par_lots(t: list, n: int):
    for i in range(0, len(t), n):
        yield t[i:i + n]


def generer(donnees: dict, aujourdhui: dt.date, appel, appel_verif, journal=print, deja: set[str] | frozenset = frozenset()) -> tuple[list[dict], list[str]]:
    """Renvoie (questions confirmées, identifiants des actualités envoyées au modèle)."""
    srcs = sources(donnees, aujourdhui, deja)
    if not srcs:
        return [], []
    brutes: list[dict] = []
    envoyees: list[str] = []
    for lot in _par_lots(list(srcs), LOT):
        texte = "\n".join(f'[{k}] {srcs[k]["texte"]}' for k in lot)
        try:
            rep = appel(PROMPT.format(sources=texte))
        except Exception as err:                  # noqa: BLE001 — un lot raté sera retenté au passage suivant
            journal(f"Quiz : rédaction impossible pour un lot ({type(err).__name__}).")
            continue
        envoyees += lot
        brutes += [q for q in a.elements_reponse(rep) if q.get("source") in lot and valide(q, srcs)]
    gardees = []
    for lot in _par_lots(brutes, LOT_VERIF):
        liste = "\n\n".join(f'{n}. [niveau {NIVEAUX[q["niveau"]]}] CONTEXTE : {q["contexte"]}\n{q["question"]}\nChoix : ' + " | ".join(q["choix"])
                             + f'\nBonne réponse : {q["choix"][q["bonne"]]}\nSOURCE : {srcs[q["source"]]["texte"]}'
                             for n, q in enumerate(lot, 1))
        try:
            avis = {e.get("n"): e for e in a.elements_reponse(appel_verif(PROMPT_VERIF.format(questions=liste)))}
        except Exception as err:                  # noqa: BLE001 — sans relecture, rien n'est publié
            journal(f"Quiz : relecture impossible pour un lot ({type(err).__name__}).")
            continue
        for n, q in enumerate(lot, 1):
            v = avis.get(n) or {}
            if v.get("ok") is True:
                src = srcs[q["source"]]
                gardees.append({"jour": aujourdhui.isoformat(), "src": q["source"], "n": q["niveau"], "s": typo(q["contexte"]), "q": typo(q["question"]),
                                "c": [typo(c) for c in q["choix"]], "b": q["bonne"], "x": typo(q["explication"]),
                                "lien": src["lien"], "date_fait": src["date"]})
            else:
                journal(f"Quiz : question écartée ({v.get('raison') or 'pas de confirmation'}) : {q['question'][:80]}")
    return gardees, envoyees


def fusionner(ancien: dict, nouvelles: list[dict], envoyees: list[str], aujourdhui: dt.date) -> dict:
    vues = set()
    qs = []
    for q in nouvelles + list(ancien.get("questions") or []):
        cle = a.norm(q.get("q", ""))
        try:
            age = (aujourdhui - dt.date.fromisoformat(q.get("jour", ""))).days
        except ValueError:
            continue
        if cle and cle not in vues and 0 <= age < FENETRE:
            vues.add(cle)
            qs.append({**q, "n": q.get("n") or 1})
    traitees = {k: j for k, j in (ancien.get("traitees") or {}).items()
                if 0 <= (aujourdhui - dt.date.fromisoformat(j)).days < FENETRE}
    traitees.update({i: aujourdhui.isoformat() for i in envoyees})
    return {"version": 2, "maj": aujourdhui.isoformat(), "questions": qs, "traitees": traitees}


def charger() -> dict:
    try:
        return json.loads(FICHIER.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"questions": []}


def mettre_a_jour(donnees: dict, journal=print, appel=None, appel_verif=None) -> int:
    """À chaque passage : questions pour les actualités importantes pas encore traitées. Renvoie le nombre ajouté."""
    aujourdhui = a.date_iso(donnees["genere_le"])
    ancien = charger()
    deja = set(ancien.get("traitees") or {})
    if not sources(donnees, aujourdhui, deja):
        return 0
    if appel is None or appel_verif is None:
        cle = os.environ.get("OPENROUTER_API_KEY")
        if not cle:
            journal("Quiz : pas de clé OPENROUTER_API_KEY.")
            return 0
        appel = appel or a._appel_modele(a.MODELE, cle)
        appel_verif = appel_verif or a._appel_modele(a.MODELE_VERIF, cle)
    nouvelles, envoyees = generer(donnees, aujourdhui, appel, appel_verif, journal, deja)
    FICHIER.write_text(json.dumps(fusionner(ancien, nouvelles, envoyees, aujourdhui), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    journal(f"Quiz : {len(nouvelles)} question(s) ajoutée(s) pour {len(envoyees)} actualité(s).")
    return len(nouvelles)


if __name__ == "__main__":
    mettre_a_jour(json.loads((RACINE / "data" / "actualite.json").read_text(encoding="utf-8")))
