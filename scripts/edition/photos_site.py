#!/usr/bin/env python3
"""Photos du site : jamais de texte ni de logo de média dessus (règle du propriétaire, rappelée le 29 décembre 2026 : une vignette de BFM TV
affichait un gros mot en grandes lettres). La règle existait pour les réseaux (reseaux.photo_refusee) ; ici, elle vaut pour les pages.

Chaque photo affichée est regardée une seule fois (Gemini, environ 0,0016 $ ; réponses gardées dans data/photos-controle.json). Une photo
refusée, ou absente, est remplacée : d'abord par notre photothèque (banque_photos), si le titre nomme un de ses sujets, sans montrer deux fois
la même ; sinon par la photo d'un autre article du sujet, regardée elle aussi ; sinon une vue
du pays dans la photothèque, sauf pour des morts ; sinon rien. Jamais bloquant."""
from __future__ import annotations

import json
import os
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import actualite as a
import banque_photos
import climat
import point_focal

ROOT = Path(__file__).resolve().parents[2]
ETAT = ROOT / "data" / "photos-controle.json"
SITE = "https://lesscenarios.fr/"
MAX_REGARDS = 60          # garde-fou de coût : au plus 60 photos regardées par passage (environ 0,10 $)
AUTRES_ARTICLES = 3


def charger(chemin: Path = ETAT) -> dict:
    try:
        d = json.loads(chemin.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    return {"texte": d.get("texte") or {}, "choix": d.get("choix") or {}}


def regarder(url: str) -> bool | None:
    """Du texte ou un logo ajouté sur cette photo ? None si elle n'a pas pu être regardée (elle le sera au passage suivant)."""
    if not os.environ.get("OPENROUTER_API_KEY"):
        return None
    try:
        with tempfile.NamedTemporaryFile(suffix=".jpg") as f:
            f.write(point_focal.telecharger(url))
            f.flush()
            rep = point_focal._regard(f.name).get("texte")
        return rep if isinstance(rep, bool) else None
    except Exception:  # noqa: BLE001 — photo illisible ou refusée par le média
        return None


def controler(donnees: dict, voir=regarder, lire=None, chemin: Path = ETAT, choisir=banque_photos.choisir, journal=print) -> int:
    """Remplace ou retire les photos refusées des nouvelles affichées. Renvoie le nombre de fiches changées."""
    if lire is None:
        from press_images import fetch_og_image
        lire = lambda u: fetch_og_image(u, timeout=6)    # noqa: E731
    etat = charger(chemin)
    texte, choix, reste = etat["texte"], etat["choix"], MAX_REGARDS

    def lue(url: str) -> bool | None:
        nonlocal reste
        if url not in texte and reste > 0:
            reste -= 1
            if (r := voir(url)) is not None:
                texte[url] = r
        return texte.get(url)

    fiches = sorted(a.fiches_affichees(donnees), key=a.date_de, reverse=True)      # les plus récentes d'abord, si le plafond est atteint
    nouvelles = [u for u in dict.fromkeys((it.get("image") or "").strip() for it in fiches)
                 if u and not u.startswith(SITE) and u not in texte][:MAX_REGARDS]
    with ThreadPoolExecutor(8) as ex:
        texte.update({u: r for u, r in zip(nouvelles, ex.map(voir, nouvelles)) if r is not None})
    reste -= len(nouvelles)
    prises = {Path(it["image"]).name for it in fiches if (it.get("image") or "").startswith(SITE)} | {Path(c["image"]).name for c in choix.values() if c["image"]}
    changees = 0
    for it in fiches:
        url = (it.get("image") or "").strip()
        if url.startswith(SITE) or url and not texte.get(url):
            continue
        c = choix.get(it["id"])
        if not c or not c["image"] and c.get("titre") != (it.get("titre_fr") or it["titre"]):
            c = {"image": "", "image_source": "", "titre": it.get("titre_fr") or it["titre"]}
            if libre := choisir(c["titre"], exclues=prises):
                prises.add(libre[0].name)
                c.update(image=SITE + "assets/banque/" + libre[0].name, image_source=libre[1])
            else:
                for lien in (it.get("liens") or [])[:AUTRES_ARTICLES]:
                    autre = "" if a.est_direct(lien.get("titre") or "") else (lire(lien["url"]) or "").strip()
                    if autre and autre != url and a.image_valable(autre) and lue(autre) is False:
                        c.update(image=autre, image_source=lien.get("source") or "")
                        break
            if not c["image"] and not climat.bilan_morts(c["titre"]) and (libre := choisir(c["titre"], exclues=prises, decor=True)):
                prises.add(libre[0].name)                # mieux vaut une vue du pays qu'un trou ; jamais pour des morts
                c.update(image=SITE + "assets/banque/" + libre[0].name, image_source=libre[1])
            choix[it["id"]] = c
        if not url and not c["image"]:
            continue
        changees += 1
        for cle in ("image", "image_source"):
            it.pop(cle, None)
            if c["image"]:
                it[cle] = c[cle]
        journal(f"Photo {'remplacée' if c['image'] else 'retirée'} : {c['titre'][:70]} | {c['image_source']}")
    ids = {it["id"] for l in donnees["jours"].values() for it in l}
    vues = {(it.get("image") or "").strip() for l in donnees["jours"].values() for it in l}
    etat = {"texte": {u: r for u, r in texte.items() if r or u in vues}, "choix": {i: c for i, c in choix.items() if i in ids}}
    chemin.write_text(json.dumps(etat, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return changees
