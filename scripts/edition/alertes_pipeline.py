"""Alertes de la chaîne automatique de la page « L'actualité ».

Le workflow `hot-topics` se termine « réussi » même quand une étape du script a été ignorée (réponse inattendue
d'un modèle, panne…). Pour que le propriétaire le voie, chaque passage écrit `data/alertes-pipeline.json` ;
le tableau de bord privé (dashboard.html, bloc « Points de vérification ») le lit et affiche une ligne.

  {"genere_le": "2026-12-12T04:05:16Z", "alertes": [{"etape": "Explications", "detail": "AttributeError: …"}]}

Une liste vide veut dire « passage sans incident ».
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHEMIN = ROOT / "data" / "alertes-pipeline.json"
DETAIL_MAX = 160                       # on garde le type d'erreur et le début du message, jamais plus


def alerte(etape: str, err: BaseException | str) -> dict:
    detail = f"{type(err).__name__}: {err}" if isinstance(err, BaseException) else str(err)
    return {"etape": etape, "detail": detail.replace("\n", " ")[:DETAIL_MAX]}


def ecrire(alertes: list[dict], chemin: Path | None = None, maintenant: dt.datetime | None = None) -> dict:
    """Écrit le bilan du passage (liste vide = tout va bien) et le renvoie."""
    chemin = chemin or CHEMIN
    maintenant = maintenant or dt.datetime.now(dt.timezone.utc)
    bilan = {"genere_le": maintenant.strftime("%Y-%m-%dT%H:%M:%SZ"), "alertes": list(alertes)}
    chemin.write_text(json.dumps(bilan, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return bilan


def main(argv=None) -> int:
    """Appel depuis le workflow quand le script entier a échoué : `alertes_pipeline.py "Page actualité"`."""
    argv = sys.argv[1:] if argv is None else argv
    nom = argv[0] if argv else "Page actualité"
    ecrire([alerte(nom, "le script s'est arrêté avant la fin (voir le journal du workflow hot-topics)")])
    print(f"Alerte écrite : {nom}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
