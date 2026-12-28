"""L'édition de demain écrite par Claude depuis GitHub, sur le forfait du propriétaire (sa décision du 28 décembre 2026).

Appelé par generate_daily_edition.py. Claude n'a aucun outil : il reçoit la consigne et le dossier déjà vérifié, et rend le texte.
Jeton absent ou refusé, forfait à préserver, panne : `ecrire` renvoie None et le programme écrit par OpenRouter, comme avant.
Le dépôt est public : la part restante du forfait n'est jamais affichée."""
from __future__ import annotations

import datetime as dt
import os
import subprocess

import relecture_claude as rc
import relecture_edition as dossier

FRANCAIS = """

---

DERNIÈRE ÉTAPE, LA PLUS IMPORTANTE : LE FRANÇAIS
Le propriétaire du site refuse un texte qui « sonne IA ». Avant de répondre, relis tout à voix haute, comme un rédacteur en chef exigeant, et réécris ce qui sonne faux :
- chaque phrase s'enchaîne avec la précédente ; « il », « cette », « ce » renvoient à un mot déjà écrit ;
- un verbe précis plutôt qu'une tournure abstraite ; jamais deux idées collées par une virgule ou un « alors que » artificiel ;
- aucune formule passe-partout, aucune phrase qu'on pourrait retirer sans perdre un fait ;
- rien qui ne soit dans le dossier, sauf un repère historique incontestable et connu de tous dans `enjeu_en_clair`.
Réponds avec l'objet JSON seul, sans phrase avant ni après."""
_ferme = [False]                      # après un refus ou une panne, le reste du passage va directement au secours


def ecrire(prompt: str):
    """(texte de la réponse, usage), ou None s'il faut passer par OpenRouter. Ne lève jamais."""
    if _ferme[0] or not os.environ.get("CLAUDE_CODE_OAUTH_TOKEN", "").strip():
        return None
    try:
        part = rc.fenetres(rc.claude("Réponds seulement : OK", rc.MODELE_SONDE, "--tools", "", delai=120))
        if not dossier.peut_relire(*part, dt.datetime.now(dossier.PARIS))[0]:
            raise RuntimeError("le forfait est à préserver")
        fin = next(e for e in reversed(rc.claude(prompt + FRANCAIS, rc.MODELE, "--tools", "")) if e.get("type") == "result")
        texte = str(fin.get("result") or "")
        if not texte.strip():
            raise RuntimeError("réponse vide")
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as err:
        _ferme[0] = True
        print(f"::warning::Édition écrite par OpenRouter : {str(err)[:200] if isinstance(err, RuntimeError) else type(err).__name__}", flush=True)
        return None
    u = fin.get("usage") or {}
    print("[edition] écrit par Claude, sur le forfait", flush=True)
    return texte, {"cost": 0, "model": "Claude (forfait)", "prompt_tokens": sum(u.get(k) or 0 for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")),
                   "completion_tokens": u.get("output_tokens") or 0}
