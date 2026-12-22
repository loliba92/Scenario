#!/usr/bin/env python3
"""Questions du quiz rédigées par un modèle à partir de l'actualité récente, puis vérifiées par un second modèle.

Pourquoi : les questions fabriquées mécaniquement (phrase à trou, définition à retrouver) étaient sans intérêt
(retour du propriétaire, 22 décembre 2026). Ici, DeepSeek écrit de vraies questions de culture d'actualité à partir
des fiches de la page « L'actualité » et de l'essentiel des éditions récentes ; Gemini relit chaque question avec son
texte source et écarte tout ce qui n'est pas exact, pas trouvable, ambigu ou sans intérêt. Jamais de question sur les
scénarios ni sur une prévision : seulement des faits.

Une fois par jour (passage de 5 h). Les questions sont gardées FENETRE jours dans data/quiz.json.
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
PREVIEWS = RACINE / "editorial-previews"
ARCHIVES = RACINE / "archives"
FENETRE = 21                 # jours de questions gardées
JOURS_SOURCES = 4            # actualités des derniers jours seulement
PAR_JOUR = 12                # questions demandées par jour
EXCLUES = {"2026-10-02"}

PROMPT = """Tu écris le quiz quotidien d'un site d'actualité français grand public.
À partir des SOURCES ci-dessous (et d'elles seulement), écris {n} questions à choix multiples sur l'actualité récente.

Ce qu'on veut : des questions qu'un lecteur qui suit un peu l'actualité peut trouver, et qu'il a plaisir à se poser.
- Sur les faits marquants dont le grand public a entendu parler (ce qui fait la une), avec des personnes, pays,
  entreprises ou institutions connus : qui, où, quoi. Pas de personnage secondaire que presque personne ne connaît.
- Variées : politique, international, économie, société, sciences, culture, sport. Une seule question par sujet.
- Question courte (moins de 25 mots), claire, qui se comprend sans avoir lu la source.
- 4 réponses plausibles du même genre (4 pays, 4 personnes, 4 villes…), une seule juste, sans piège sur un détail.

Interdit :
- un chiffre précis à deviner (pourcentage, montant, nombre de voix…) ;
- une date à deviner ;
- une prévision, un scénario, une probabilité, ce qui « pourrait » arriver ;
- une question dont la réponse est dans l'énoncé, ou qui dépend d'un mot de la source que le lecteur ne connaît pas ;
- un fait divers sordide, un drame individuel, une rumeur.

Typographie française : espace avant « : ; ? ! », guillemets « ».
Réponds en JSON : {{"items": [{{"source": "identifiant de la source", "question": "…", "choix": ["…", "…", "…", "…"], "bonne": 0, "explication": "une phrase qui donne le fait exact"}}]}}

SOURCES :
{sources}"""

PROMPT_VERIF = """Tu relis les questions d'un quiz d'actualité grand public avant publication. Pour chaque question, tu as sa SOURCE.
Garde une question seulement si TOUT est vrai :
1. la bonne réponse indiquée est exacte d'après la source, et aucune autre réponse proposée n'est aussi juste ;
2. c'est un fait (pas une prévision, un scénario ou une probabilité) ;
3. ce n'est ni un chiffre ni une date à deviner ;
4. un lecteur qui suit l'actualité peut la trouver (fait qui a fait la une, personne ou lieu connu), la question est claire
   sans la source, et elle est intéressante ; écarte les personnages secondaires que presque personne ne connaît.
Réponds en JSON : {{"items": [{{"n": numéro, "ok": true ou false, "raison": "courte raison si false"}}]}}

QUESTIONS :
{questions}"""


def sources(donnees: dict, aujourdhui: dt.date) -> dict[str, dict]:
    """Fiches importantes et expliquées des derniers jours, et l'essentiel des éditions publiées de la semaine."""
    s: dict[str, dict] = {}
    for jour, items in (donnees.get("jours") or {}).items():
        try:
            age = (aujourdhui - dt.date.fromisoformat(jour)).days
        except ValueError:
            continue
        if not 0 <= age < JOURS_SOURCES:
            continue
        for it in items:
            if it.get("doublon_de") or it.get("incoherent") or not it.get("en_clair") or a.niveau_importance(it) < 2:
                continue
            s["a-" + it["id"][:40]] = {"texte": f'{it.get("titre_fr") or it["titre"]}. {it["en_clair"]}',
                                       "lien": f'actualite.html#n-{it["id"]}', "date": jour}
    for f in sorted(PREVIEWS.glob("*.content.json")):
        jour = f.name.split(".")[0]
        try:
            age = (aujourdhui - dt.date.fromisoformat(jour)).days
        except ValueError:
            continue
        if jour in EXCLUES or not 0 <= age < 7 or not (ARCHIVES / f"{jour}.html").exists():
            continue
        try:
            c = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        faits = [a.re.sub(r"<[^>]+>", "", p) for p in (c.get("essentiel_box") or [])[1:]
                 if not re.search(r"sc[ée]nario|probab", p, re.I)]
        if faits:
            s["e-" + jour] = {"texte": f'{a.re.sub(r"<[^>]+>", "", c.get("h1", ""))}. ' + " ".join(faits),
                              "lien": f"archives/{jour}.html", "date": jour}
    return s


def valide(q: dict, srcs: dict) -> bool:
    """Contrôle de forme, sans modèle : quatre choix distincts, une bonne réponse, une source connue, pas de chiffre à deviner."""
    choix = q.get("choix")
    if not (isinstance(choix, list) and len(choix) == 4 and all(isinstance(c, str) and c.strip() for c in choix)):
        return False
    if len({c.strip().lower() for c in choix}) != 4 or q.get("bonne") not in (0, 1, 2, 3):
        return False
    if q.get("source") not in srcs or not (q.get("question") or "").strip() or not (q.get("explication") or "").strip():
        return False
    if sum(bool(re.search(r"\d", c)) for c in choix) >= 3:            # quatre nombres : un chiffre à deviner
        return False
    if re.search(r"sc[ée]nario|probab|pourrait", q["question"], re.I):
        return False
    bonne = choix[q["bonne"]].strip().lower()
    return len(bonne) < 3 or bonne not in q["question"].lower()        # la réponse n'est pas dans l'énoncé


def typo(t: str) -> str:
    """Apostrophe typographique et espace insécable avant « ? ! : ; » (règle du site)."""
    t = re.sub(r"\s+([?!:;])", "\u00a0\\1", t.strip().replace("'", "’"))
    return re.sub(r"(?<=\w)([?!])", "\u00a0\\1", t)


def generer(donnees: dict, aujourdhui: dt.date, appel, appel_verif, journal=print) -> list[dict]:
    srcs = sources(donnees, aujourdhui)
    if len(srcs) < 4:
        journal(f"Quiz : trop peu de sources ({len(srcs)}).")
        return []
    texte = "\n".join(f'[{k}] {v["texte"]}' for k, v in srcs.items())
    brutes = [q for q in a.elements_reponse(appel(PROMPT.format(n=PAR_JOUR, sources=texte))) if valide(q, srcs)]
    if not brutes:
        return []
    liste = "\n\n".join(f'{n}. {q["question"]}\nChoix : ' + " | ".join(q["choix"]) + f'\nBonne réponse : {q["choix"][q["bonne"]]}'
                         f'\nSOURCE : {srcs[q["source"]]["texte"]}' for n, q in enumerate(brutes, 1))
    avis = {e.get("n"): e for e in a.elements_reponse(appel_verif(PROMPT_VERIF.format(questions=liste)))}
    gardees = []
    for n, q in enumerate(brutes, 1):
        v = avis.get(n) or {}
        if v.get("ok") is True:
            src = srcs[q["source"]]
            gardees.append({"jour": aujourdhui.isoformat(), "q": typo(q["question"]), "c": [typo(c) for c in q["choix"]],
                            "b": q["bonne"], "x": typo(q["explication"]), "lien": src["lien"], "date_fait": src["date"]})
        else:
            journal(f"Quiz : question écartée ({v.get('raison') or 'pas de confirmation'}) : {q['question'][:80]}")
    return gardees


def fusionner(ancien: dict, nouvelles: list[dict], aujourdhui: dt.date) -> dict:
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
            qs.append(q)
    return {"version": 1, "maj": aujourdhui.isoformat(), "questions": qs}


def charger() -> dict:
    try:
        return json.loads(FICHIER.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"questions": []}


def mettre_a_jour(donnees: dict, journal=print, appel=None, appel_verif=None) -> int:
    """Une fois par jour : ajoute les questions du jour si elles n'existent pas encore. Renvoie le nombre ajouté."""
    aujourdhui = a.date_iso(donnees["genere_le"])
    ancien = charger()
    if any(q.get("jour") == aujourdhui.isoformat() for q in ancien.get("questions") or []):
        return 0
    if appel is None or appel_verif is None:
        cle = os.environ.get("OPENROUTER_API_KEY")
        if not cle:
            journal("Quiz : pas de clé OPENROUTER_API_KEY.")
            return 0
        appel = appel or a._appel_modele(a.MODELE, cle)
        appel_verif = appel_verif or a._appel_modele(a.MODELE_VERIF, cle)
    nouvelles = generer(donnees, aujourdhui, appel, appel_verif, journal)
    FICHIER.write_text(json.dumps(fusionner(ancien, nouvelles, aujourdhui), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    journal(f"Quiz : {len(nouvelles)} question(s) ajoutée(s).")
    return len(nouvelles)


if __name__ == "__main__":
    mettre_a_jour(json.loads((RACINE / "data" / "actualite.json").read_text(encoding="utf-8")))
