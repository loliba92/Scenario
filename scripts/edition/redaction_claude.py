"""L'édition de demain et les décryptages écrits par Claude depuis GitHub, sur le forfait du propriétaire (ses décisions des 28 et 29 décembre 2026).

Appelé par generate_daily_edition.py et decryptage.py. Claude n'a aucun outil : il reçoit la consigne et le dossier déjà vérifié, et rend le texte.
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
- {limite}
Réponds avec l'objet JSON seul, sans phrase avant ni après."""
LIMITE_EDITION = "rien qui ne soit dans le dossier, sauf un repère historique incontestable et connu de tous dans `enjeu_en_clair`."
LIMITE_DECRYPTAGE = "rien qui ne soit dans les FAITS et les REPÈRES fournis, même si tu le sais par ailleurs : chaque phrase sera comparée à ces listes. Si des points à corriger te sont signalés, ne touche qu'à eux."
MODELE_REDACTION = "sonnet"     # rédaction de l'édition et des décryptages ; Opus vérifie ensuite l'édition, fait par fait (relecture_claude.py) — choix du propriétaire, 29 décembre 2026
_ferme = [False]                      # après un refus ou une panne, le reste du passage va directement au secours


def ecrire(prompt: str, limite: str = LIMITE_EDITION, quoi: str = "Édition", modele: str = MODELE_REDACTION):
    """(texte de la réponse, usage), ou None s'il faut passer par OpenRouter. Ne lève jamais, sauf en essai (SANS_SECOURS)."""
    if _ferme[0] or not os.environ.get("CLAUDE_CODE_OAUTH_TOKEN", "").strip():
        return None
    try:
        part = rc.fenetres(rc.claude("Réponds seulement : OK", rc.MODELE_SONDE, "--tools", "", delai=120))
        ok, motif = dossier.peut_relire(*part, dt.datetime.now(dossier.PARIS))
        if not ok:      # la limite atteinte, jamais le chiffre : le journal est public
            raise RuntimeError("part du forfait illisible" if "illisible" in motif else
                               "forfait à préserver (limite des cinq heures)" if "cinq heures" in motif else "forfait à préserver (limite de la semaine)")
        fin = next(e for e in reversed(rc.claude(prompt + FRANCAIS.replace("{limite}", limite), modele, "--tools", "")) if e.get("type") == "result")
        texte = str(fin.get("result") or "")
        if not texte.strip():
            raise RuntimeError("réponse vide")
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as err:
        _ferme[0] = True
        motif = str(err)[:200] if isinstance(err, RuntimeError) else type(err).__name__
        if os.environ.get("SANS_SECOURS"):      # essai : inutile de payer OpenRouter pour un texte qu'on ne cherche pas
            raise SystemExit(f"::error::Claude n'a pas écrit : {motif}") from None
        print(f"::warning::{quoi} par OpenRouter : {motif}", flush=True)
        return None
    u = fin.get("usage") or {}
    lus = sum(u.get(k) or 0 for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
    print(f"[{quoi.lower()}] écrit par Claude ({modele}), sur le forfait ({lus} jetons lus, {u.get('output_tokens') or 0} écrits)", flush=True)
    return texte, {"cost": 0, "model": "Claude (forfait)", "prompt_tokens": lus, "completion_tokens": u.get("output_tokens") or 0}


# ---------------------------------------------------------------- titres de L'actualité
MODELE_TITRES = "sonnet"     # choix du propriétaire, 29 décembre 2026, dix titres comparés : plus naturels que ceux de Haiku


def pour_titres(secours, journal=print, quoi: str = "titres"):
    """Une fonction consigne → réponse JSON : Sonnet sur le forfait, ou `secours` (Gemini, OpenRouter) dès qu'un appel est refusé ou échoue.
    La part du forfait est lue une fois au début, puis dans chaque réponse : la réserve du propriétaire vaut aussi en cours de passage.
    `appel.etat["claude"]` dit qui a écrit la dernière réponse. Sert aussi aux nouvelles réunies (nouvelles_reunies.py, 30 décembre 2026)."""
    from generate_daily_edition import InvalidModelJSON, lire_json_du_modele
    etat = {"ouvert": bool(os.environ.get("CLAUDE_CODE_OAUTH_TOKEN", "").strip()), "part": None, "claude": False}

    def fermer(motif: str) -> None:
        etat["ouvert"] = False
        journal(f"[{quoi}] la suite par OpenRouter : {motif}")

    def appel(prompt: str):
        etat["claude"] = False
        if etat["ouvert"]:
            try:
                if etat["part"] is None:
                    etat["part"] = rc.fenetres(rc.claude("Réponds seulement : OK", rc.MODELE_SONDE, "--tools", "", delai=60))
                if not dossier.peut_relire(*etat["part"], dt.datetime.now(dossier.PARIS))[0]:      # jamais le chiffre : le journal est public
                    fermer("forfait à préserver")
                    return secours(prompt)
                evenements = rc.claude(prompt, MODELE_TITRES, "--tools", "", "--system-prompt", "Tu réponds uniquement par l'objet JSON demandé.", delai=180)
                etat["part"] = tuple(neuf if neuf is not None else ancien for neuf, ancien in zip(rc.fenetres(evenements), etat["part"]))
                fin = next(e for e in reversed(evenements) if e.get("type") == "result")
                u = fin.get("usage") or {}
                lus = sum(u.get(k) or 0 for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
                journal(f"[{quoi}] écrits par Sonnet, sur le forfait ({lus} jetons lus, {u.get('output_tokens') or 0} écrits)")
                rep = lire_json_du_modele(str(fin.get("result") or ""))
                etat["claude"] = True
                return rep
            except InvalidModelJSON:
                journal(f"[{quoi}] réponse de Sonnet illisible : ce lot passe par OpenRouter")
            except (RuntimeError, OSError, subprocess.TimeoutExpired) as err:
                fermer(str(err)[:200] if isinstance(err, RuntimeError) else type(err).__name__)
        return secours(prompt)
    appel.etat = etat
    return appel
