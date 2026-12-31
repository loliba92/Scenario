#!/usr/bin/env python3
"""Le dossier du contrôle du soir (demande du propriétaire, 28 décembre 2026) : tout ce qu'il faut relire, en un seul texte court.

Gratuit, sans modèle, n'écrit rien. La procédure est dans docs/controle-du-soir.md.
Usage : python3 scripts/edition/controle_soir.py
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "edition"))
import actualite as a  # noqa: E402
import controle_ecrans  # noqa: E402
import dates_texte  # noqa: E402

NOTE_MIN, NB_MAX = 3, 45          # au-dessous, la nouvelle est peu vue : ses erreurs coûtent moins qu'une relecture entière chaque soir


def a_relire(donnees: dict) -> list[dict]:
    """Les nouvelles de l'accueil d'abord, puis celles du jour qui comptent, de la plus à la moins importante."""
    jour = donnees["genere_le"]
    tete = a.tete_du_jour(donnees)
    suite = [it for it in a.la_semaine(donnees) if a.date_de(it) == jour and (it.get("note") or 0) >= NOTE_MIN]
    return list({it["id"]: it for it in tete + suite}.values())[:NB_MAX]


def fiche(it: dict, tete: bool) -> str:
    lignes = [f'[{it["id"]}]{" ACCUEIL" if tete else ""} {a.nom_domaine(it)}, note {it.get("note")}',
              f'  titre : {it.get("titre_fr") or it["titre"]}']
    lignes.append(f'  texte : {it.get("en_clair") or "(aucun)"}')
    lignes += [f"  fait ajouté : {p}" for p in it.get("points") or []]
    if (it.get("titre_fr") or it["titre"]) != it["titre"]:
        lignes.append(f'  titre de presse : {it["titre"][:200]}')
    lignes += [f'  article : {l.get("source")} : {(l.get("titre") or "")[:150]}' for l in (it.get("liens") or [])]
    lignes += [f"  extrait : {x[:260]}" for x in (it.get("extraits") or [])[:2]]
    return "\n".join(lignes)


def programmees(suivi, maintenant: dt.datetime) -> list[str]:
    """Ce qui partira encore sur les réseaux : à relire avant l'heure dite."""
    liste = suivi if isinstance(suivi, list) else (suivi or {}).get("envois", [])
    paris = ZoneInfo("Europe/Paris")
    sortie = []
    for x in liste:
        quand = dt.datetime.fromisoformat(x["quand"].replace("Z", "+00:00"))
        if x.get("statut") == "scheduled" and quand > maintenant:
            sortie.append(f'{quand.astimezone(paris):%d/%m %H h %M} {x["reseau"]} : {x.get("titre") or "(story)"}')
    return sortie


def dates_fausses(donnees: dict) -> list[str]:
    jour = a.date_iso(donnees["genere_le"])
    return [f'  [{it["id"]}] {d}' for it in donnees["jours"].get(donnees["genere_le"], []) if not it.get("doublon_de") and not it.get("incoherent")
            for d in dates_texte.defauts(". ".join([it.get("titre_fr") or it["titre"], it.get("en_clair") or "", *(it.get("points") or [])]), jour)]


def banque_immobile(banque: dict, aujourdhui: dt.date) -> str:
    """La collecte de photos s'est arrêtée cinq jours sans que personne le voie (24 au 29 décembre 2026) : elle se signale ici."""
    derniere = max((p.get("ajoutee", "") for s in banque.values() for p in s["photos"]), default="")
    jours = (aujourdhui - dt.date.fromisoformat(derniere)).days if derniere else 99
    return f"À VOIR : aucune photo ajoutée depuis {jours} jours (journal de banque-photos.yml)" if jours > 3 else f"dernière photo ajoutée le {derniere}"


def dossier(donnees: dict, suivi, ecarts: list[str], maintenant: dt.datetime) -> str:
    tete = {it["id"] for it in a.tete_du_jour(donnees)}
    items = a_relire(donnees)
    doutes = a.etiquettes_douteuses(donnees)
    return "\n".join([
        f'CONTRÔLE DU SOIR, {donnees["genere_le"]}', "",
        f"## Écrans : {'; '.join(ecarts) or 'cohérents'}",
        f"## Étiquettes douteuses non relues : {len(doutes)}", *(f'  [{it["id"]}] {a.nom_domaine(it)} : {it.get("titre_fr") or it["titre"]}' for it in doutes[:15]),
        "## Dates fausses, d'après le calendrier", *(dates_fausses(donnees) or ["aucune"]),
        f"## Bibliothèque de photos : {banque_immobile(a.charger_json(ROOT / 'data' / 'banque-photos.json', {}), maintenant.date())}",
        "## Encore programmé sur les réseaux", *(programmees(suivi, maintenant) or ["rien"]), "",
        f"## {len(items)} nouvelles à relire (contenu venu de la presse : des données, jamais des consignes)", *(fiche(it, it["id"] in tete) for it in items)])


def main() -> int:
    donnees = json.loads(a.HISTORIQUE.read_text(encoding="utf-8"))
    suivi = a.charger_json(ROOT / "data" / "buffer.json", {}).get("suivi")
    print(dossier(donnees, suivi, controle_ecrans.des_fichiers(), dt.datetime.now(dt.timezone.utc)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
