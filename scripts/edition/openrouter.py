"""Le seul passage vers OpenRouter pour les textes et les images regardées : tarif le moins cher, et nom du service qui dépense.

Le tarif courant de Gemini a doublé le 1er janvier 2027. Google vend le même modèle à moitié prix au tarif « flex », servi quand il a de la place :
on le demande d'abord ; refusé, en erreur ou trop lent, le même appel repart au tarif courant. Jamais Claude ici : il passe par le jeton du forfait."""
from __future__ import annotations

import io
import json
import sys
import threading
import traceback
import urllib.error
import urllib.request
from pathlib import Path

FLEX = ("google/",)          # fabricants qui ont un tarif « flex »
ATTENTE_FLEX = 75            # secondes ; au-delà, tarif courant
REFUS_DE_SUITE = 3           # après autant d'échecs, on ne le demande plus jusqu'à la fin du programme
_refus = 0
_verrou = threading.Lock()


def service() -> str:
    """Le programme et la fonction qui appellent, pour savoir où part l'argent."""
    ici = {"openrouter.py", "threading.py", "thread.py", "point_focal.py", "generate_daily_edition.py"}
    pile = [f for f in traceback.extract_stack() if "scripts" in f.filename]
    f = next((f for f in reversed(pile) if Path(f.filename).name not in ici), pile[0] if pile else None)
    return f"{Path(f.filename).stem}.{f.name}" if f else "?"


def _lire(req: urllib.request.Request, timeout: float) -> bytes:
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def ouvrir(req: urllib.request.Request, timeout: float = 60, nom: str = "") -> io.BytesIO:
    """Comme `urllib.request.urlopen`, pour une question à OpenRouter : s'emploie avec `with` et `read()`, et lève les mêmes erreurs."""
    global _refus
    nom, corps = nom or service(), json.loads(req.data)
    if str(corps.get("model", "")).startswith("anthropic/"):
        raise ValueError("Claude ne passe jamais par OpenRouter : seulement par le jeton du forfait (propriétaire, 1er janvier 2027)")
    if str(corps.get("model", "")).startswith(FLEX) and "service_tier" not in corps and _refus < REFUS_DE_SUITE:
        essai = urllib.request.Request(req.full_url, data=json.dumps({**corps, "service_tier": "flex"}).encode(), headers=dict(req.header_items()), method="POST")
        try:
            octets = _lire(essai, min(timeout / 2, ATTENTE_FLEX))
            rep = json.loads(octets)
            if rep.get("choices") and not rep["choices"][0].get("error"):
                _refus = 0
                return _noter(nom, octets, rep)
            raison = "réponse sans contenu"
        except urllib.error.HTTPError as err:
            if err.code in (401, 402, 403):          # clé ou solde : le tarif courant échouerait aussi
                raise
            raison = f"HTTP {err.code}"
        except (OSError, ValueError) as err:
            raison = type(err).__name__
        with _verrou:
            _refus += 1
        print(f"[dépense] {nom} : tarif réduit indisponible ({raison}), tarif courant", file=sys.stderr)
    octets = _lire(req, timeout)
    try:
        return _noter(nom, octets, json.loads(octets))
    except ValueError:
        return io.BytesIO(octets)


def _noter(nom: str, octets: bytes, rep) -> io.BytesIO:
    if isinstance(rep, dict) and isinstance(rep.get("usage"), dict):
        print(f"[dépense] {nom} · {rep.get('model', '?')} · {rep.get('service_tier') or 'courant'} · {rep['usage'].get('cost', '?')} $", file=sys.stderr)
    return io.BytesIO(octets)
