#!/usr/bin/env python3
"""Relecture de cohérence d'une édition rédigée : dates et faits qui se contredisent d'un passage à l'autre.

Constat du 25 décembre 2026 (essai « usine de Barić ») : deux usines ouvertes « d'ici fin 2027 » dans un scénario, aucune « avant 2028 »
dans un autre ; des réserves vidées « avant 2027 » alors que l'édition paraissait cinq jours avant 2027. Aucun contrôle ne le voyait.
Un seul appel bref. Une correction n'est appliquée que si le passage existe mot pour mot et si elle n'apporte aucun nombre absent du
dossier. Jamais bloquant : en cas d'échec, le texte d'origine est gardé.
"""
import difflib
import json
import re
import sys

MODELE = "google/gemini-3.7-flash"
CHAMPS = ("enjeu_en_clair", "dek", "intertitres", "comprendre_box", "cards", "essentiel_box", "delta_france", "phrase_a_retenir")
NOMBRE = re.compile(r"\d+(?:[ \u00a0\u202f]\d{3})*(?:[.,]\d+)?")


def _nombres(t):
    return {re.sub(r"[ \u00a0\u202f]", "", n) for n in NOMBRE.findall(t)}


def _remplacer(x, avant, apres):
    if isinstance(x, str):
        return x.replace(avant, apres)
    if isinstance(x, list):
        return [_remplacer(y, avant, apres) for y in x]
    if isinstance(x, dict):
        return {k: _remplacer(v, avant, apres) for k, v in x.items()}
    return x


def consigne(content, brief):
    dossier = {k: brief.get(k) for k in ("date", "faits_verifies", "chronologie_cle", "indicateurs_kpi") if brief.get(k)}
    texte = {k: content.get(k) for k in ("h1", "question_text", *CHAMPS) if content.get(k)}
    return ("Tu relis une édition d'un site d'actualité avant parution. Tu ne juges pas le style. Cherche seulement :\n"
            f"1. les dates impossibles (l'édition paraît le {brief.get('date')} ; l'échéance de la question est celle de question_text) ;\n"
            "2. deux passages qui se contredisent (dates, quantités, ce qui est ouvert, fermé ou détruit) ;\n"
            "3. une date ou une quantité contraire au dossier vérifié. Un fait simplement absent du dossier n'est PAS un problème : ne le signale pas.\n"
            "Les trois scénarios (cards) décrivent des futurs différents : ils ont le droit de ne pas finir pareil. Mais aucun ne contredit un fait établi, "
            "par exemple un délai de construction.\n\n"
            f"=== DOSSIER VÉRIFIÉ ===\n{json.dumps(dossier, ensure_ascii=False)}\n\n=== ÉDITION ===\n{json.dumps(texte, ensure_ascii=False)}\n\n"
            'Réponds uniquement en JSON : {"problemes": [{"passage": "la phrase fautive entière, recopiée mot pour mot", "correction": "la même phrase, en ne changeant que '
            'les mots fautifs, sans fait ni nombre nouveau", "raison": "quelques mots"}]}. Cinq au plus ; liste vide si tout est cohérent.')


def appliquer(content, brief, problemes):
    """(contenu corrigé, lignes de journal)."""
    connus = _nombres(json.dumps(brief, ensure_ascii=False)) | _nombres(json.dumps(content, ensure_ascii=False))
    journal = []
    for p in problemes[:5]:
        avant, apres = (str((p or {}).get(k) or "").strip() for k in ("passage", "correction")) if isinstance(p, dict) else ("", "")
        if len(avant) < 15 or not apres or avant == apres:
            continue
        texte = {k: content.get(k) for k in CHAMPS}
        neuf = _remplacer(texte, avant, apres)
        if neuf == texte:
            refus = "passage introuvable"
        elif _nombres(apres) - connus:
            refus = "nombre absent du dossier"
        elif difflib.SequenceMatcher(None, avant.split(), apres.split()).ratio() < 0.6 or re.findall(r"<[^>]+>", avant) != re.findall(r"<[^>]+>", apres):
            refus = "phrase trop changée"
        else:
            content = {**content, **{k: v for k, v in neuf.items() if k in content}}
            refus = ""
        journal.append(f"{'NON corrigé (' + refus + ')' if refus else 'corrigé'} : « {avant[:110]} » → « {apres[:110]} » ({str(p.get('raison') or '')[:90]})")
    return content, journal


def relire(content, brief, api_key, appel=None, modele=MODELE):
    """(contenu, journal, coût)."""
    if appel is None:
        from generate_daily_edition import call_openrouter as appel
    try:
        r, usage = appel(consigne(content, brief), modele, api_key, temperature=0, max_tokens=3000, timeout=120)
        neuf, journal = appliquer(content, brief, (r or {}).get("problemes") or [])
        return neuf, journal, (usage or {}).get("cost") or 0
    except Exception as e:  # noqa: BLE001
        print(f"[coherence] relecture indisponible ({type(e).__name__}) : texte gardé", file=sys.stderr)
        return content, [], 0.0
