#!/usr/bin/env python3
"""Photos du site : jamais de texte ni de logo de média dessus (règle du propriétaire, rappelée le 29 décembre 2026 : une vignette de BFM TV
affichait un gros mot en grandes lettres). La règle existait pour les réseaux (reseaux.photo_refusee) ; ici, elle vaut pour les pages.

Le même regard vérifie que la photo va avec le titre (30 décembre 2026 : Donald Trump au-dessus d'une nouvelle du Bangladesh).

Chaque photo affichée est regardée une seule fois par nouvelle (Gemini, environ 0,0016 $ ; réponses gardées dans data/photos-controle.json). Une photo
refusée, ou absente, est remplacée : d'abord par notre photothèque (banque_photos), si le titre nomme un de ses sujets, sans montrer deux fois
la même ni couper une tête ; sinon par la photo d'un autre article du sujet, regardée elle aussi ; sinon une vue
du pays dans la photothèque, sauf pour des morts ; sinon rien. Jamais bloquant.

Notre photothèque passe d'abord, quand elle convient sans aucun doute ; au moindre doute, la photo du journal reste (choix du propriétaire,
30 décembre 2026, « graduel ») : seulement les nouvelles du jour, quelques-unes par passage (`phototheque_dabord`).

Une nouvelle mineure (note 1 ou 2) s'affiche sans photo, et la sienne n'est pas regardée (sa décision, 2 janvier 2027 : 26 regards sur 63 en un jour)."""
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
DEJA_VUES = 15            # dont au plus 15 photos déjà regardées pour le texte, à comparer à leur titre
AUTRES_ARTICLES = 3
NOTE_MINEURE = 2          # une nouvelle notée 1 ou 2 n'a pas de photo, sauf si elle est mise en avant quelque part
ARCHIVES_PAR_PASSAGE = 6  # notre photothèque d'abord : au plus 6 nouvelles du jour essayées par passage, pour avancer pas à pas


def charger(chemin: Path = ETAT) -> dict:
    try:
        d = json.loads(chemin.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    return {"texte": d.get("texte") or {}, "choix": d.get("choix") or {}, "accord": d.get("accord") or {},
            "archives": d.get("archives") or {}}


def regarder(url: str, titre: str = "", resume: str = "") -> dict | None:
    """{"texte": du texte ou un logo ajouté, "accord": la photo va avec la nouvelle}. None si elle n'a pas pu être regardée (elle le sera au passage suivant)."""
    if not os.environ.get("OPENROUTER_API_KEY"):
        return None
    try:
        with tempfile.NamedTemporaryFile(suffix=".jpg") as f:
            f.write(point_focal.telecharger(url))
            f.flush()
            rep = point_focal.accord_photo(f.name, titre, resume) or point_focal.accord_photo(f.name, titre, resume)      # une réponse illisible arrive : second essai
        absente = point_focal.personne_absente(rep)
        return {"texte": rep["texte"], "accord": rep.get("accord") is not False and not absente, "seule": bool(absente) and rep.get("accord") is not False and not rep["texte"], "vu": str(rep.get("vu") or "")[:90], "point": (rep.get("x"), rep.get("y"))} if isinstance(rep.get("texte"), bool) else None
    except Exception:  # noqa: BLE001 — photo illisible ou refusée par le média
        return None


def juger_archive(fichier: Path, titre: str, resume: str = "", legende: str = "") -> bool | None:
    """Notre photo convient-elle, telle que le lecteur la verra ? Les défauts mesurables d'abord (gratuit), puis un regard sur les deux
    recadrages du site, l'un au-dessus de l'autre (demande du propriétaire, 30 décembre 2026 : pas de photo laide ni mal cadrée)."""
    from PIL import Image
    try:
        if banque_photos.defaut_de_qualite(fichier):
            return False
        with Image.open(fichier) as f:
            im = f.convert("RGB")
        point = point_focal.point_auto(im)
        vues = [banque_photos.recadrer(im, rapport, point)[0] for rapport in banque_photos.CADRES]
        vues = [v.resize((900, round(900 * v.height / v.width))) for v in vues]
        planche = Image.new("RGB", (900, sum(v.height for v in vues) + 20), "white")
        planche.paste(vues[0], (0, 0))
        planche.paste(vues[1], (0, vues[0].height + 20))
        with tempfile.NamedTemporaryFile(suffix=".jpg") as f:
            planche.save(f.name, "JPEG", quality=88)
            return point_focal.archive_sure(f.name, titre, resume, legende)
    except Exception:  # noqa: BLE001 — photo illisible : celle du journal reste
        return False


def phototheque_dabord(fiches: list[dict], jour: str, archives: dict, choisir=banque_photos.choisir, sure=juger_archive, journal=print) -> int:
    """Nos photos avant celles des journaux, seulement quand elles conviennent sans aucun doute. `archives` garde chaque réponse : une nouvelle
    n'est essayée qu'une fois par titre. Renvoie le nombre de photos mises."""
    prises = {Path(it["image"]).name for it in fiches if (it.get("image") or "").startswith(SITE)}
    essais = mises = 0
    for it in fiches:
        titre, image = it.get("titre_fr") or it["titre"], it.get("image") or ""
        deja = archives.get(it["id"])
        if image.startswith(SITE) or climat.bilan_morts(titre):
            continue
        if not deja or deja["titre"] != titre:
            if it.get("date") != jour or essais >= ARCHIVES_PAR_PASSAGE or not (libre := choisir(titre, exclues=prises, large=True)):
                continue
            essais += 1
            sur = sure(libre[0], titre, it.get("en_clair") or "", libre[0].stem.rsplit("-", 1)[0].replace("-", " "))
            if sur is None:
                continue                                 # pas de réponse : la photo du journal reste, on redemandera
            deja = archives[it["id"]] = {"titre": titre, "image": libre[0].name if sur else "", "credit": libre[1] if sur else ""}
            journal(f"Photothèque {'retenue' if sur else 'écartée, photo du journal gardée'} : {titre[:70]} | {libre[0].name}")
        if deja["image"] and deja["image"] not in prises:
            prises.add(deja["image"])
            it["image"], it["image_source"] = SITE + "assets/banque/" + deja["image"], deja["credit"]
            mises += 1
    return mises


def taire_les_mineures(donnees: dict, etat: dict, en_vue: set[str]) -> int:
    """Marque (`photo_tue`) les nouvelles mineures dont la photo n'a jamais été acceptée : elle ne s'affiche pas. Refait à chaque passage : une nouvelle
    qui prend de l'importance retrouve sa photo, regardée à ce moment-là."""
    n = 0
    for it in (it for l in donnees["jours"].values() for it in l):
        it.pop("photo_tue", None)
        image = (it.get("image") or "").strip()
        if (it.get("note") or 9) <= NOTE_MINEURE and it["id"] not in en_vue and not it.get("choisie") and not image.startswith(SITE) \
                and not (etat["choix"].get(it["id"]) or {}).get("image") and etat["accord"].get(f'{it["id"]} {image}') is not True:
            it["photo_tue"] = True
            n += 1
    return n


def controler(donnees: dict, voir=regarder, lire=None, chemin: Path = ETAT, choisir=banque_photos.choisir, journal=print, sure=juger_archive) -> int:
    """Remplace ou retire les photos refusées des nouvelles affichées. Renvoie le nombre de fiches changées."""
    if lire is None:
        from press_images import fetch_og_image
        lire = lambda u: fetch_og_image(u, timeout=6)    # noqa: E731
    etat = charger(chemin)
    texte, choix, accord, reste = etat["texte"], etat["choix"], etat["accord"], MAX_REGARDS
    titre = lambda it: it.get("titre_fr") or it["titre"]
    marque = lambda it, url: f'{it["id"]} {url}'
    points: dict[str, tuple] = {}        # où est le visage ou le sujet : le cadrage du site et des cartes s'en sert
    passables: set[str] = set()          # seul défaut : la personnalité du titre n'y est pas ; gardée si l'on ne trouve pas de photo d'elle

    def retenir(it: dict, url: str, r: dict | None) -> None:
        if r is not None:
            if r.get("point"):
                points[url] = r["point"]
            texte[url] = r["texte"]
            accord[marque(it, url)] = r["accord"]
            if r.get("seule"):
                passables.add(marque(it, url))
            if not r["accord"]:
                journal(f"Photo sans rapport avec le titre : {titre(it)[:70]} | on y voit : {r.get('vu', '')}")

    def refusee(it: dict, url: str) -> bool:
        return bool(texte.get(url)) or accord.get(marque(it, url)) is False

    def bonne(it: dict, url: str) -> bool:
        nonlocal reste
        if marque(it, url) not in accord and not texte.get(url) and reste > 0:
            reste -= 1
            retenir(it, url, voir(url, titre(it), it.get("en_clair") or ""))
        return accord.get(marque(it, url)) is True and texte.get(url) is False

    import culture
    import une
    de_culture = culture.a_regarder(donnees)
    journal(f"Nouvelles mineures affichées sans photo : {taire_les_mineures(donnees, etat, {it['id'] for it in de_culture + une.la_une(donnees)} | une.envoyees(donnees))}")
    affichees = {it["id"]: it for it in a.fiches_affichees(donnees) + de_culture if not it.get("photo_tue")}
    fiches = sorted(affichees.values(), key=a.date_de, reverse=True)      # les plus récentes d'abord, si le plafond est atteint
    archives = etat["archives"]
    changees = phototheque_dabord(fiches, donnees.get("genere_le") or "", archives, choisir, sure, journal)
    a_voir = [(it, u) for it in fiches if (u := (it.get("image") or "").strip()) and not u.startswith(SITE) and not texte.get(u) and marque(it, u) not in accord]
    neuves = [x for x in a_voir if x[1] not in texte]
    a_voir = (neuves + [x for x in a_voir if x[1] in texte][:DEJA_VUES])[:MAX_REGARDS]
    with ThreadPoolExecutor(8) as ex:
        for (it, u), rep in zip(a_voir, ex.map(lambda x: voir(x[1], titre(x[0]), x[0].get("en_clair") or ""), a_voir)):
            retenir(it, u, rep)
    reste -= len(a_voir)
    prises = {Path(it["image"]).name for it in fiches if (it.get("image") or "").startswith(SITE)} | {Path(c["image"]).name for c in choix.values() if c["image"]}
    for it in fiches:
        url = (it.get("image") or "").strip()
        if url.startswith(SITE) or url and not refusee(it, url):
            continue
        c = choix.get(it["id"])
        if c and c["image"] and not c["image"].startswith(SITE) and refusee(it, c["image"]):
            c = None                                     # refusée depuis (le titre a changé, ou le contrôle est plus exigeant) : un autre choix
        if not c or not c["image"] and c.get("titre") != (it.get("titre_fr") or it["titre"]):
            c = {"image": "", "image_source": "", "titre": it.get("titre_fr") or it["titre"]}
            if libre := choisir(c["titre"], exclues=prises, large=True):
                prises.add(libre[0].name)
                c.update(image=SITE + "assets/banque/" + libre[0].name, image_source=libre[1])
            else:
                for lien in (it.get("liens") or [])[:AUTRES_ARTICLES]:
                    autre = "" if a.est_direct(lien.get("titre") or "") else (lire(lien["url"]) or "").strip()
                    if autre and autre != url and a.image_valable(autre) and bonne(it, autre):
                        c.update(image=autre, image_source=lien.get("source") or "")
                        break
            if not c["image"] and marque(it, url) not in passables and not climat.bilan_morts(c["titre"]) and (libre := choisir(c["titre"], exclues=prises, decor=True, large=True)):
                prises.add(libre[0].name)                # mieux vaut une vue du pays qu'un trou ; jamais pour des morts
                c.update(image=SITE + "assets/banque/" + libre[0].name, image_source=libre[1])
            if marque(it, url) in passables and not c["image"]:
                accord[marque(it, url)] = True
                continue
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
    etat = {"texte": {u: r for u, r in texte.items() if r or u in vues}, "choix": {i: c for i, c in choix.items() if i in ids},
            "accord": {k: r for k, r in accord.items() if k.split(" ")[0] in ids},
            "archives": {i: r for i, r in archives.items() if i in ids}}
    point_focal.retenir(points)
    chemin.write_text(json.dumps(etat, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return changees
