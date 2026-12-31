#!/usr/bin/env python3
"""La question du scénario en grand titre sur l'accueil (choix du propriétaire, 28 décembre 2026) : la même question que l'édition, en une
dizaine de mots, l'échéance à part. Un modèle raccourcit, un second vérifie que le sens et la réponse ne changent pas. En cas d'échec,
l'accueil garde le titre de l'édition et la question entière dessous.

Usage : python3 scripts/edition/question_accueil.py --derniere     (écrit data/questions-accueil.json, puis refait l'accueil)"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_html  # noqa: E402
import cartes_scenario as cs  # noqa: E402

RACINE = Path(__file__).resolve().parents[2]
FICHIER = RACINE / "data" / "questions-accueil.json"
MAXI, ECHEANCE_MAX, ESSAIS = 70, 40, 3


def consigne(question: str) -> str:
    return ("Tu écris le grand titre de l'accueil d'un site d'actualité français : la question du jour, à laquelle on répond par oui ou par non.\n"
            f"Question complète : {question}\n\n"
            f"Réécris-la en une dizaine de mots, {MAXI} signes au plus. Garde exactement le même sens : la même personne ou le même pays, la même action, la "
            "même réponse, le même sens du oui et du non. Tout le monde la comprend à la première lecture : ni sigle inconnu, ni jargon. "
            "Retire la date de la question et donne-la à part, telle qu'on la lit sous un titre, avec une majuscule (exemple : « D'ici à la fin de 2027 ») ; "
            "chaîne vide s'il n'y a pas de date.\n"
            'Réponds uniquement en JSON : {"question": "… ?", "echeance": "…"}')


def relecture(question: str, courte: str, echeance: str) -> str:
    lue = f"{echeance}, {courte[0].lower()}{courte[1:]}" if echeance else courte
    return (f"Question complète : {question}\nGrand titre, avec sa date : {lue}\n\n"
            "Le grand titre raccourcit la question complète, qui reste écrite dans l'article. Une personne qui répondrait « non » à la question complète "
            "répondrait-elle aussi « non » au grand titre ? "
            "Sont permis : retirer un rappel du contexte, une cause, un lieu plus précis, un adjectif, ou dire la date autrement (« fin 2027 », « d'ici à la fin de 2027 »). "
            "Est interdit : changer de personne, de pays ou d'action, inverser le oui et le non, changer la date, attribuer un acte à quelqu'un d'autre, ajouter une information, promettre plus que la question. "
            'Réponds uniquement en JSON : {"fidele": true ou false, "pourquoi": "quelques mots"}')


def defaut(r, question: str) -> str:
    """Ce qui ne va pas à première vue ; chaîne vide si tout va."""
    if not isinstance(r, dict):
        return "réponse illisible"
    q, e = cs.propre(r.get("question")), cs.propre(r.get("echeance"))
    if not q.endswith("?") or q.count("?") != 1:
        return "une seule question, terminée par un point d'interrogation"
    if not 20 <= len(q) <= MAXI:
        return f"{len(q)} signes, {MAXI} au plus"
    if len(e) > ECHEANCE_MAX:
        return f"échéance trop longue ({len(e)} signes)"
    if cs.nombres(f"{q} {e}") - cs.nombres(question):
        return "nombre absent de la question"
    limite = re.findall(r"(?:d['’]ici|avant|fin|en)\b[^,?]{0,30}?\b(20\d\d)\b", question, re.I)[-1:]      # l'échéance, pas la date d'un fait rappelé
    if limite and limite[0] not in f"{q} {e}":
        return "l'année de l'échéance manque"
    return ""


def raccourcir(question: str, demander=None, cle: str | None = None) -> dict | None:
    """{"question", "echeance"}, ou None si aucune version n'est sûre. Ne lève jamais."""
    if demander is None:
        from generate_daily_edition import call_openrouter
        cle = cle or os.environ.get("OPENROUTER_API_KEY")
        if not cle:
            return None
        demander = lambda p, m: call_openrouter(p, m, cle, temperature=0.3, max_tokens=1500, timeout=60)[0]  # noqa: E731
    p = consigne(question)
    for _ in range(ESSAIS):
        try:
            r = demander(p, cs.REDACTEUR)
            d = defaut(r, question)
            if not d:
                t = {"question": cs.propre(r["question"]), "echeance": cs.propre(r.get("echeance")).rstrip(".")}
                v = demander(relecture(question, t["question"], t["echeance"]), cs.RELECTEUR)
                if isinstance(v, dict) and v.get("fidele") is True:
                    return t
                d = f"sens changé : {(v or {}).get('pourquoi') if isinstance(v, dict) else 'relecture illisible'}"
        except Exception as err:  # noqa: BLE001 — jamais bloquant
            d = type(err).__name__
        print(f"[question] refusée : {d}", file=sys.stderr)
        p = consigne(question) + f"\n\nTa version précédente a été refusée : {d}."
    return None


def lire(jour: str) -> dict:
    """{"question", "echeance"} déjà faite pour ce jour, ou {}."""
    try:
        return json.loads(FICHIER.read_text(encoding="utf-8")).get(jour) or {}
    except (OSError, ValueError):
        return {}


def preparer(jour: str, question: str) -> dict:
    """La question courte du jour, écrite une seule fois : l'accueil, la première carte des réseaux et l'image de la lettre prennent la même."""
    if (deja := lire(jour)).get("origine") == question:
        return deja
    if not (courte := raccourcir(question)):
        return {}
    toutes = json.loads(FICHIER.read_text(encoding="utf-8")) if FICHIER.exists() else {}
    toutes[jour] = {**courte, "origine": question}
    FICHIER.write_text(json.dumps(toutes, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return toutes[jour]


def main() -> None:
    jour = max(m.group(1) for f in (RACINE / "archives").glob("*.html") if (m := re.fullmatch(r"(\d{4}-\d\d-\d\d)", f.stem)))
    page = (RACINE / "archives" / f"{jour}.html").read_text(encoding="utf-8")
    question = build_html.extract_problematique(page)
    # sans réponse par oui ou par non, une question seule n'éclaire rien : l'accueil garde le titre
    faite = preparer(jour, question) if question and build_html.extract_reponse(page) else {}
    print(f"Question de l'accueil, {jour} : {faite.get('question') or 'titre de l’édition gardé'}")
    cs.publier(jour, faite)                     # avant l'accueil, qui montre le lien « 30 secondes chrono »
    import refaire_accueil
    refaire_accueil.main()


if __name__ == "__main__":
    main()
