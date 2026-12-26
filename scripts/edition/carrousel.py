#!/usr/bin/env python3
"""Carrousel de la semaine, « On rembobine » : le dimanche soir, dans le même style que « La météo de l'actu » (generate_meteo_pub.py).

La couverture montre la grande nouvelle de la semaine ; puis une photo en grand par nouvelle, quatre pour la France et quatre pour le Monde
(couverture comprise), avec le jour de chacune ; enfin le graphique des sept jours. Dix images au plus (limite d'Instagram).
Les images et leur texte vont dans `carrousel.json`, que reseaux.py ajoute aux publications du soir.

Usage : python3 scripts/edition/carrousel.py [--force]   (sans --force, ne fait rien hors du dimanche soir, heure de Paris)
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "social"))
import actualite as a  # noqa: E402
import climat  # noqa: E402
import climat_page  # noqa: E402
import generate_meteo_pub as g  # noqa: E402
import ondes  # noqa: E402
import reseaux  # noqa: E402
from typo_fr import fr  # noqa: E402

ROOT = a.ROOT
PARIS = ZoneInfo("Europe/Paris")
SITE = "https://lesscenarios.fr/"
DOSSIER = ROOT / "assets" / "social" / "carrousel"
SORTIE_JSON = ROOT / "carrousel.json"
NB_MIN = 6                         # en dessous, pas de carrousel ; au plus huit nouvelles (g.MAX_NOUVELLES), quatre par zone
CANDIDATES, MAX_PAR_THEME = 9, 1   # par zone : de quoi remplacer celles qui n'ont pas de bonne photo
SUIVRE = "Suivez Scénario pour la prochaine rétrospective"
JOUR_DE_PUBLICATION = 6            # dimanche (lundi = 0)
HEURE_MIN = 17                     # passage du soir (18 h) : Make publie ensuite, à 19 h 37
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]

def date_courte(iso: str) -> str:
    try:
        d = dt.date.fromisoformat(iso[:10])
    except ValueError:
        return ""
    return f"{d.day}{'er' if d.day == 1 else ''} {MOIS[d.month - 1]}"


def periode(aujourdhui: dt.date) -> str:
    debut = aujourdhui - dt.timedelta(days=a.JOURS_SEMAINE - 1)
    if debut.month == aujourdhui.month:
        return f"du {debut.day} au {aujourdhui.day} {MOIS[aujourdhui.month - 1]}"
    return f"du {debut.day} {MOIS[debut.month - 1]} au {aujourdhui.day} {MOIS[aujourdhui.month - 1]}"


def personnes(titre: str) -> set[str]:
    """Les personnalités de la banque de photos nommées par un titre."""
    banque = json.loads((ROOT / "data" / "banque-photos.json").read_text(encoding="utf-8"))
    return {nom for nom, f in banque.items() if f.get("type") == "personne" and any(re.search(rf"\b{re.escape(m)}\b", titre) for m in f.get("mots") or [])}


def choisir(donnees: dict) -> dict[str, list[dict]]:
    """Les candidates de chaque zone (« france », « international »), de la plus à la moins importante : une affaire n'y est qu'une fois, un dossier aussi
    (MAX_PAR_THEME : pas deux « Trump et États-Unis » de suite). Les nouvelles mineures n'y viennent qu'après les autres."""
    zones: dict[str, list[dict]] = {"france": [], "international": []}
    vus: list[str] = []
    nommees: set[str] = set()                     # une seule nouvelle par personnalité : deux portraits d'Emmanuel Macron se suivaient
    semaine = [it for it in a.la_semaine(donnees) if not a.sans_sujet(it) and not a.hors_actualite(it.get("titre_fr") or it["titre"])]
    for it in sorted(semaine, key=lambda x: a.niveau_importance(x) < 2):
        titre, liste = climat.titre_lisible(it), zones[a.zone_de(it)]
        theme = it.get("theme") or ""
        if (len(liste) >= CANDIDATES or g.ECARTES.search(titre) or theme and sum(x.get("theme") == theme for x in liste) >= MAX_PAR_THEME
                or any(reseaux.meme_affaire(titre, v) for v in vus)):
            continue
        if personnes(titre) & nommees:
            continue
        nommees |= personnes(titre)
        liste.append(it)
        vus.append(titre)
    return zones


def contenu(donnees: dict, histo: dict) -> dict:
    """Les nouvelles dans la forme de « La météo de l'actu », dont le carrousel reprend les pages (demande du propriétaire, 26 décembre 2026)."""
    def nouvelle(it):
        return {"id": it["id"], "sens": {"off": "off", "on": "on"}.get(climat.cote_de(it)), "titre": climat.titre_lisible(it), "deces": reseaux.est_hommage(it),
                "fiche": it, **g._photo_de_presse(it)}
    zones = choisir(donnees)
    jour = donnees["genere_le"]
    return {"tuiles": [{"nom": nom, "titres": [], "reserve": [nouvelle(it) for it in zones[cle]]} for nom, cle in (("France", "france"), ("Monde", "international"))],
            "semaine": ondes.zones(jour, histo, climat_page.donnees_domaines(donnees, nouvelles=60))}


def titre_rubrique(n: int) -> str:
    return f"On rembobine\u00a0: les {n} actus de la semaine"


def pages(c: dict, aujourdhui: dt.date) -> list[str]:
    """La couverture (la grande nouvelle de la semaine), une photo en grand par nouvelle, avec son jour, puis le graphique des sept jours."""
    premiere, montrees = g.vedette(c), g.a_montrer(c)
    sous = f'<p style="margin-top:8px;font:700 40px Inter;text-shadow:0 2px 14px rgba(0,0,0,.7)">{fr(f"Les {len(montrees)} actus de la semaine")}</p>'
    return [g.couverture(periode(aujourdhui), "On <em>rembobine</em>", sous, premiere, '<div style="height:30px"></div>', g.sources(premiere or {})),
            *(g.page_nouvelle(nom, t, date_courte(t["fiche"].get("date") or "")) for nom, t in montrees if t is not premiere),
            *g.page_semaine(c.get("semaine"), periode(aujourdhui), SUIVRE)]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="fabriquer même hors du dimanche")
    args = ap.parse_args(argv)
    maintenant = dt.datetime.now(PARIS)
    if not args.force and (maintenant.weekday() != JOUR_DE_PUBLICATION or maintenant.hour < HEURE_MIN):
        print("Carrousel : hors du dimanche soir, rien à faire.")
        return 0
    donnees = json.loads((ROOT / "data" / "actualite.json").read_text(encoding="utf-8"))
    c = contenu(donnees, climat.charger())
    with tempfile.TemporaryDirectory() as tmp:
        g.telecharger(c, Path(tmp))
    montrees = g.a_montrer(c)
    if len(montrees) < NB_MIN:
        print(f"Carrousel : seulement {len(montrees)} actualités avec une bonne photo, pas de carrousel cette semaine.")
        return 0
    jour = maintenant.date()
    dossier = DOSSIER / jour.isoformat()
    if dossier.exists():
        shutil.rmtree(dossier)
    contenus = pages(c, jour)
    noms = ["00-couverture.jpg"] + [f"{k:02d}.jpg" for k in range(1, len(contenus))]
    dossier.mkdir(parents=True)
    g.fabriquer(contenus, jour.isoformat(), [dossier / nom for nom in noms])
    for ancien in DOSSIER.iterdir():            # on ne garde que les 4 dernières semaines
        if ancien.is_dir() and ancien.name < (jour - dt.timedelta(days=28)).isoformat():
            shutil.rmtree(ancien)
    url = f"{SITE}assets/social/carrousel/{jour.isoformat()}/"
    SORTIE_JSON.write_text(json.dumps({
        "date": jour.isoformat(), "legende": f"{titre_rubrique(len(montrees))}. Lien en bio pour tout lire sur lesscenarios.fr",
        "titres": [t["titre"] for _, t in montrees],
        "texte": g.en_tete(c), "suite": g.liste_des_nouvelles(c, g.en_tete(c)), "credit": g.credits(c),
        "files": [{"media_type": "IMAGE", "image_url": url + nom} for nom in noms],
        "photos": [{"url": url + nom, "type": "url"} for nom in noms],          # même liste au format de Facebook
    }, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Carrousel du {jour.isoformat()} : {len(noms)} images.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
