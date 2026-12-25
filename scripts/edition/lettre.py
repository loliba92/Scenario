"""Contenu de la lettre quotidienne : le scénario du jour, la question posée, puis les principales actualités
(demande du propriétaire, 25 décembre 2026).

Buttondown envoie tel quel le champ <description> du dernier article de feed.xml : tout se règle donc ici, sans rien changer chez lui.
Uniquement des balises simples (img, br, strong, a), les seules dont le rendu est éprouvé dans ses emails."""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
from pathlib import Path

import actualite as a

DONNEES = a.ROOT / "data" / "actualite.json"
NB_NOUVELLES = 5
NB_MIN = 2                   # une seule nouvelle ne fait pas une rubrique
NOTE_MIN = 4                 # « principales actualités » : importantes (4) ou majeures (5)
NB_LETTRES_MEMOIRE = 3       # une nouvelle des trois dernières lettres ne revient pas
ORDRE = ("favorable", "stable", "degrade")
LIEN_NOUVELLE = re.compile(r'<a href="[^"]*actualite\.html#n-([^"]+)">(.*?)</a>')


def deja_envoyees(flux: str) -> tuple[set[str], list[str]]:
    """Identifiants et titres des nouvelles des dernières lettres, relus dans le flux lui-même."""
    trouves = [m for bloc in flux.split("<item>")[1:NB_LETTRES_MEMOIRE + 1] for m in LIEN_NOUVELLE.findall(bloc)]
    import html
    return {i for i, _ in trouves}, [html.unescape(t).replace("\u00a0", " ") for _, t in trouves]


def _premiere_date(it: dict, donnees: dict) -> str:
    """Première apparition de la nouvelle, doublons absorbés compris : une affaire de plusieurs jours n'est plus une nouvelle."""
    dates = [d for d in [a.date_de(it)] + [a.date_de(x) or j for j, l in donnees["jours"].items() for x in l if x.get("doublon_de") == it["id"]] if d]
    return min(dates, default="")


def nouvelles(donnees: dict, flux: str = "", sujet: str = "") -> list[dict]:
    """Les principales actualités des dernières 24 heures, sans le sujet du scénario, sans répétition entre elles ni avec les dernières lettres."""
    import reseaux
    ids, vus = deja_envoyees(flux)
    vus = vus + ([sujet] if sujet else [])
    out = []
    importance = lambda x: (-(x.get("note") or 0), -reseaux.parle_au_public(x))
    tete = a.tete_du_jour(donnees, a.NB_TOP)              # celles de l'accueil d'abord : les plus fraîches
    pris = {it["id"] for it in tete}
    veille = (a.date_iso(donnees["genere_le"]) - dt.timedelta(days=1)).isoformat()
    suite = [it for it in reseaux.des_24h(donnees) if it["id"] not in pris and _premiere_date(it, donnees) >= veille]
    for it in sorted(tete, key=importance) + sorted(suite, key=importance):
        titre = it.get("titre_fr") or ""
        if (not titre or not it.get("en_clair") or (it.get("note") or 0) < NOTE_MIN or it["id"] in ids or a.hors_actualite(titre)
                or any(reseaux.meme_affaire(titre, t) or reseaux.meme_sujet(titre, t, 2) for t in vus)):      # deux mots porteurs communs : même sujet
            continue
        vus.append(titre)
        out.append(it)
        if len(out) == NB_NOUVELLES:
            break
    return out if len(out) >= NB_MIN else []


def premiere_phrase(texte: str) -> str:
    return re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Ý«])", texte.strip(), maxsplit=1)[0]


def _typo(s: str) -> str:
    """Espaces insécables, en caractères et non en entités : le texte peut contenir des balises et passe ensuite par un flux XML."""
    s = re.sub(r"(?<=\d) (?=\d{3}(?!\d))", "\u00a0", s)
    return re.sub(r" (?=[?!:;»%])", "\u00a0", s).replace("« ", "«\u00a0")


def _nouvelle(it: dict) -> str:
    lien = f'https://lesscenarios.fr/actualite.html#n-{a.e(it["id"])}'
    return f'<strong><a href="{lien}">{_typo(a.e(it["titre_fr"]))}</a></strong><br>{_typo(a.e(premiere_phrase(it["en_clair"])))}'


def bloc_nouvelles(flux: str, sujet: str, donnees: dict | None = None) -> str:
    """Rubrique des actualités, ou "" : une panne ici ne doit jamais empêcher la publication de l'édition."""
    try:
        choix = nouvelles(donnees or json.loads(DONNEES.read_text(encoding="utf-8")), flux, sujet)
    except Exception as err:  # noqa: BLE001
        print(f"[lettre] actualités absentes de la lettre : {type(err).__name__} {err}", file=sys.stderr)
        return ""
    if not choix:
        return ""
    return ("<strong>LES PRINCIPALES ACTUALITÉS</strong><br><br>" + "<br><br>".join(_nouvelle(it) for it in choix)
            + '<br><br><a href="https://lesscenarios.fr/actualite.html">Toute l\'actualité du jour</a><br><br>')


def description(content: dict, lien: str, minutes: int, image: str, flux: str = "", donnees: dict | None = None) -> str:
    cartes = content["cards"]
    haut = max(ORDRE, key=lambda k: int(cartes[k]["pct"]))
    seul = [int(cartes[k]["pct"]) for k in ORDRE].count(int(cartes[haut]["pct"])) == 1
    titre = content["h1"]
    lignes = "<br>".join(
        (f'<strong>{cartes[k]["pct"]} % : {cartes[k]["h3"]}</strong>' + " (le plus probable)" if seul and k == haut else f'{cartes[k]["pct"]} % : {cartes[k]["h3"]}')
        for k in ORDRE)
    return (
        (f'<img src="{image}" alt="{a.e(titre)}" style="max-width:100%;width:100%;height:auto;"><br><br>' if image else "")
        + "<strong>LE SCÉNARIO DU JOUR</strong><br><br>"
        + f'<strong>La question posée</strong><br>{_typo(content["question_text"])}<br><br>'
        + f'<strong>Les faits</strong><br>{_typo(content["essentiel_box"][1])}<br><br>'
        + f"<strong>Nos trois scénarios</strong><br>{_typo(lignes)}<br><br>"
        + f'<a href="{lien}">Lire l\'analyse complète ({minutes} min)</a><br><br><br>'
        + bloc_nouvelles(flux, f'{titre} {content["question_text"]}', donnees)
        + "Une question, une remarque\u00a0? Répondez simplement à cet email.")
