#!/usr/bin/env python3
"""Le Reel du soir, « L'essentiel du jour » : quatre nouvelles en vidéo verticale de trente-huit secondes, dans le style du film du dimanche.

Les quatre nouvelles les plus importantes des deux derniers jours, choisies par DeepSeek (`CONSIGNE`) ; titres et textes sont ceux du site, jamais réécrits. Le montage et l'encodage sont ceux de film.py ;
la musique et ses temps forts sont dans assets/social/films/decor.json (`musique_reel`).

Usage : python3 scripts/social/generate_meteo_reel.py <dossier de sortie>    → reel.mp4, reel.json (texte et date), planche.jpg
"""
import base64
import copy
import datetime as dt
import io
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts" / "social"), str(ROOT / "scripts" / "edition")]
import charte  # noqa: E402
import climat  # noqa: E402
import film  # noqa: E402
import generate_meteo_pub as g  # noqa: E402
import reseaux  # noqa: E402
import une  # noqa: E402
from typo_fr import fr  # noqa: E402

CARTES = 4                         # propriétaire, 31 décembre 2026 : quatre nouvelles qu'on a le temps de lire, plutôt que cinq


def nouvelles(donnees: dict, deja: list[str]) -> list[dict]:
    """Les premières nouvelles de la une (une.py), une par affaire, sans celles du Reel précédent : la vidéo montre ce que le site met en tête (1er janvier 2027)."""
    choix: list[dict] = []
    for it in une.la_une(donnees):
        if not any(reseaux.meme_affaire(it["titre_fr"], t) for t in deja) and not reseaux.a._affaire_complete(it, choix, 1):
            choix.append(it)
    return choix


A_L_HEURE = """Tu es secrétaire de rédaction. Une courte vidéo d'actualité paraîtra {quand}. Chaque nouvelle ci-dessous a été écrite plus tôt, le jour même ou la veille : dis si son titre et son texte seront encore exacts à cette heure-là.
Commence par « moment » : ce que la nouvelle annonce ou décrit, et quand cela se passe (le texte, la date d'écriture et les titres des journaux te le disent).
Puis « avis » :
- « corriger » : le titre reste juste, mais le texte annonce comme à venir ce qui devait avoir lieu plus tôt dans la journée ou la veille (une tempête du vendredi dont les vents « sont attendus », lue le vendredi soir), ou parle comme en cours d'une chose qui s'achève. Récris alors « texte », sans le titre : mêmes faits, même longueur ; seuls changent les temps et les repères de jour. N'affirme jamais qu'un événement annoncé s'est produit : écris « étaient annoncés aujourd'hui », « était prévu ». Une fin se calcule seulement si le début et la durée sont donnés (« doit s'achever ce soir »). Ce qui reste vrai garde son temps.
- « retirer » : le titre lui-même sera faux ou sans intérêt à cette heure-là (il annonce pour plus tard ce qui est déjà passé).
- « ok » : tout le reste, dont les lois, les prix, les décisions et les faits déjà accomplis.
Réponds uniquement en JSON : {{"nouvelles": [{{"n": 1, "moment": "quinze mots au plus", "avis": "ok", "texte": ""}}]}}, une entrée par nouvelle."""
FIDELE = """Une vidéo d'actualité paraît {quand}. Voici des textes récrits pour être justes à cette heure-là. Refuse un texte qui ajoute un fait absent de l'original, change un chiffre, un lieu ou un nom, affirme qu'un événement seulement annoncé a eu lieu, ou se trompe de jour. Un changement de temps (« sont attendus » devenu « étaient annoncés ») et une fin calculée d'après un début et une durée donnés sont acceptés.
Réponds uniquement en JSON : {{"textes": [{{"n": 1, "raison": "douze mots au plus", "fidele": true}}]}}, une entrée par texte."""


def parution(jour: dt.date) -> str:
    """Le moment où la vidéo est vue : 19 h 30, et 20 h le dimanche."""
    return f"{reseaux.a.jour_long(jour)} {jour.year} à {'20 h' if jour.weekday() == 6 else '19 h 30'}"


def a_l_heure(choix: list[dict], quand: str, appel=None, verif=None) -> list[dict]:
    """Les nouvelles encore justes à l'heure de parution (accord du propriétaire, 1er janvier 2027 : des vents « attendus » le soir de leur passage).
    DeepSeek relit, Gemini vérifie chaque texte récrit ; une nouvelle dépassée, ou dont la correction est refusée, laisse sa place. Sans réponse, rien ne change."""
    a = reseaux.a
    journaux = lambda it: " / ".join(l["titre"] for l in (it.get("liens") or [])[:3] if isinstance(l, dict) and l.get("titre"))    # noqa: E731
    fiche = lambda n, it: f"{n}. écrite le {a.date_de(it)}\n   TITRE : {it['titre_fr']}\n   TEXTE : {it['en_clair']}\n   JOURNAUX : {journaux(it)}"    # noqa: E731
    try:
        cle = os.environ.get("OPENROUTER_API_KEY", "")
        appel, verif = appel or a._appel_modele(une.MODELE, cle), verif or a._appel_modele(a.MODELE_TITRES, cle)
        rep = appel(A_L_HEURE.format(quand=quand) + "\n\n" + "\n".join(fiche(n, it) for n, it in enumerate(choix, 1)))
        avis = {x["n"]: x for x in rep["nouvelles"]}
    except Exception as err:  # noqa: BLE001 — un modèle muet n'arrête pas le Reel
        print(f"::warning::Reel : heure de parution non relue ({type(err).__name__})")
        return choix
    corriges = {n: x["texte"].strip() for n, x in avis.items() if x.get("avis") == "corriger" and 0 < n <= len(choix) and (x.get("texte") or "").strip()
                and not x["texte"].strip().startswith(choix[n - 1]["titre_fr"])}
    surs = set()
    if corriges:
        try:
            rep = verif(FIDELE.format(quand=quand) + "\n\n" + "\n".join(f"{fiche(n, choix[n - 1])}\n   RÉCRIT : {t}" for n, t in corriges.items()))
            surs = {x["n"] for x in rep["textes"] if x.get("fidele") is True}
        except Exception as err:  # noqa: BLE001
            print(f"::warning::Reel : textes récrits non vérifiés ({type(err).__name__})")
    garde = []
    for n, it in enumerate(choix, 1):
        x = avis.get(n) or {}
        if x.get("avis") == "retirer" or x.get("avis") == "corriger" and n not in surs:
            print(f"Reel : nouvelle écartée, {it['titre_fr']} ({x.get('moment')})")
            continue
        if n in surs:
            print(f"Reel : texte mis à l'heure, {it['titre_fr']} : {corriges[n]}")
            it = dict(it, en_clair=corriges[n])
        garde.append(it)
    return garde


REGARD = """Cette photo remplira l'écran d'une courte vidéo, pour cette nouvelle :
« {titre} »
{resume}
Réponds dans l'ordre.
« vu » : ce que la photo montre, dix mots au plus.
« ecrit » : les mots en grandes lettres lisibles au premier regard (décor d'un congrès, nom d'un forum, d'une marque, d'une ville), ou « rien ».
« parasite » : true si ces mots attirent l'œil et n'ont aucun rapport avec la nouvelle. Un petit écriteau, une plaque ou un drapeau : false.
« parle » : true si un spectateur qui lit le titre comprend tout de suite pourquoi cette photo est là : la personne nommée, le lieu, la scène, l'objet, ou un symbole évident du sujet. false pour un décor quelconque qui irait à n'importe quelle nouvelle (un arbre, un coucher de soleil, une rue sans rien de reconnaissable).
Réponds uniquement en JSON : {{"vu": "…", "ecrit": "…", "parasite": true ou false, "parle": true ou false}}."""


def photo_juste(photo: Path, it: dict) -> bool:
    """La photo dans le cadre exact de la vidéo : ni grand mot étranger derrière la personne, ni décor quelconque (1er janvier 2027 : « Davos » derrière
    Donald Trump, un arbre pour une trêve). Sans réponse, la photo est gardée : elle a déjà passé les autres contrôles."""
    import point_focal
    try:
        with tempfile.NamedTemporaryFile(suffix=".jpg") as f:
            foyer = charte.foyer(g._data(photo, "image/jpeg"))
            Image.fromarray(film.cadrer(np.asarray(Image.open(photo).convert("RGB")), foyer, .5)).save(f.name, quality=88)
            rep = point_focal._interroger(f.name, REGARD.format(titre=it["titre_fr"], resume=it.get("en_clair") or ""), None) or {}
    except Exception as err:  # noqa: BLE001
        print(f"::warning::Reel : photo non regardée ({type(err).__name__})")
        return True
    bonne = rep.get("parasite") is not True and rep.get("parle") is not False
    if not bonne:
        print(f"Reel : photo refusée pour « {it['titre_fr']} » : {rep.get('vu')} ; écrit : {rep.get('ecrit')}")
    return bonne


def photos(cartes: list, items: dict, prises: set) -> list:
    """Les premières cartes qui ont une bonne photo, CARTES au plus ; une carte sans photo juste laisse sa place à la suivante. `prises` : une photo ne sert qu'une fois par vidéo."""
    with tempfile.TemporaryDirectory() as d, ThreadPoolExecutor(CARTES) as fils:
        def chercher(n):
            t = cartes[n][1]
            it = copy.deepcopy(items[t["id"]])
            f = reseaux.meilleure_photo(it, Path(d) / f"{n}.photo", prises=prises, juge=lambda p: photo_juste(p, it))
            if f:
                t["photo"], t["source"] = g._data(f, "image/jpeg"), it.get("image_source") or t["source"]
        bonnes: list = []
        for k in range(0, len(cartes), CARTES):          # par petits groupes : on ne paie pas le regard sur des photos inutiles
            list(fils.map(chercher, range(k, min(k + CARTES, len(cartes)))))
            bonnes += [(x, t) for x, t in cartes[k:k + CARTES] if t.get("photo")]
            if len(bonnes) >= CARTES:
                break
    return bonnes[:CARTES]


STYLE = """.n{position:absolute;left:72px;right:72px;bottom:696px;text-shadow:0 2px 26px rgba(0,0,0,.45);display:flex;flex-direction:column;gap:20px}.n .tag{display:flex;align-items:center;gap:30px;font-size:44px;font-weight:700;color:#f0b557}
.tps{display:flex;align-items:center;gap:12px;font-weight:600;color:#fff}.tps svg{width:58px;height:58px;color:#fff}.n h3{font-size:104px;font-weight:800;font-stretch:78%;letter-spacing:-.01em;line-height:1;text-wrap:balance}.r{position:absolute;left:72px;right:72px;top:1306px;font-size:57px;font-weight:500;line-height:1.24;color:#ececec;text-wrap:pretty}
.f{position:absolute;left:72px;right:72px;text-align:center;text-shadow:0 2px 30px rgba(0,0,0,.5)}.f small{display:block;font-size:54px;font-weight:600;color:#f0b557}.f b{display:block;font-size:170px;font-weight:800;font-stretch:78%;letter-spacing:-.01em;line-height:1.05}.f p{font-size:60px;font-weight:500}
.f i{margin:0 auto 44px}.f .logo{display:block;font-size:130px}.f .adr{margin-top:22px}.g{position:absolute;left:0;right:0;top:0;text-align:center}.g .logo{font-size:164px}.g .pres{font-size:56px}.g .date{font-size:46px;font-weight:600;color:#f0b557}.nb{white-space:nowrap}"""


LETTRES = 30                       # « présente » : ses lettres s'écartent à peine, en autant d'images


def ecrans(c: dict, cartes: list, items: dict) -> dict:
    """Les textes, sur fond transparent : le générique, chaque nouvelle (domaine, titre, puis une phrase), et le mot du jour pour finir."""
    monde = next(x for x in c["tuiles"] if x["nom"] == "Monde")
    mot = climat.METEO[g.rang_du_temps(monde["s"])][2]
    textes = {"nom": f'<div class="g">{film.LOGO}</div>', "date": f'<div class="g"><span class="date">L’essentiel du {charte.e(c["jour"])}</span></div>',
              "fin1": f'<div class="f" style="top:640px"><small>Le monde aujourd’hui</small><b>{mot}</b></div>', "fin2": f'<div class="f" style="top:930px"><p>{monde["g"]} sur 10</p></div>',
              "fin3": f'<div class="f" style="top:1130px"><i></i>{film.LOGO}<div class="adr">lesscenarios.fr</div></div>'}
    textes |= {f"pres{k}": f'<div class="g"><span class="pres" style="letter-spacing:{.28 + .12 * film.doux(k / (LETTRES - 1)):.4f}em;padding-left:{.28 + .12 * film.doux(k / (LETTRES - 1)):.4f}em">présente</span></div>' for k in range(LETTRES)}
    for n, (_, t) in enumerate(cartes):
        it = items[t["id"]]
        textes[f"n{n}"] = f'<div class="n"><p class="tag"><b>{charte.e(reseaux.a.nom_domaine(it))}</b></p><h3>{charte.titre(t["titre"])}</h3></div>'
        clair = it.get("en_clair") or ""
        if resume := charte.titre(charte.resume(clair) or charte.resume(clair, 170)):          # une première phrase un peu longue plutôt que rien
            textes[f"r{n}"] = f'<p class="r">{resume}</p>'
    return textes


def etalonner(im: np.ndarray) -> np.ndarray:
    """Des photos venues de partout, une seule lumière : les plus claires sont adoucies, les couleurs criardes calmées, les ombres un peu froides, les clairs un peu chauds."""
    f = im.astype(np.float32) / 255
    gris = f @ np.float32([.299, .587, .114])
    f = f ** min(max(np.log(.4) / np.log(min(max(float(np.median(gris)), .05), .95)), 1), 1.35)
    gris = (f @ np.float32([.299, .587, .114]))[..., None]
    couleur = float((f.max(2) - f.min(2)).mean() / max(float(f.max(2).mean()), .01))
    f = gris + (f - gris) * min(max(.3 / max(couleur, .01), .65), .9)
    f += (1 - gris) * np.float32([-.01, 0, .015]) + gris * np.float32([.015, 0, -.02])
    return (np.clip(f * .96, 0, .95) * 255).astype(np.uint8)


def vignettage() -> np.ndarray:
    """Les bords de la photo un peu plus sombres : l'œil va au sujet."""
    y, x = np.mgrid[0:film.PHOTO, 0:film.L].astype(np.float32)
    rayon = np.hypot((x / film.L - .5) / .62, (y / film.PHOTO - .38) / .72)
    return cv2.merge([((1 - .22 * np.clip((rayon - .55) / .6, 0, 1) ** 1.5) * 255).astype(np.uint8)] * 3)


def ombre(texte: int) -> np.ndarray:
    """L'ombre progressive derrière le titre, qui commence à la hauteur `texte` : l'étiquette ocre se lit même sur une photo blanche."""
    ligne = np.interp(np.arange(film.PHOTO), [texte - 260, texte - 110, texte, film.PHOTO], [1, .75, .35, .28])
    return cv2.merge([np.repeat((ligne * 255).astype(np.uint8)[:, None], film.L, 1)] * 3)


def flouter(im: np.ndarray, force: float) -> np.ndarray:
    """Un flou d'objectif ; un grand flou se calcule sur une image réduite, sans différence à l'œil."""
    k = 4 if force > 10 else 2 if force > 5 else 1
    petit = cv2.resize(im, None, fx=1 / k, fy=1 / k, interpolation=cv2.INTER_AREA) if k > 1 else im
    return cv2.resize(cv2.GaussianBlur(petit, (0, 0), force / k + .01), im.shape[1::-1], interpolation=cv2.INTER_LINEAR)


def monter(c: dict, cartes: list, items: dict, sortie: Path) -> list[float]:
    """Comme un film (propriétaire, 1er janvier 2027 : « quelque chose de plus cinéma », revu par un monteur). Rien ne se déplace : « Scénario », « présente »
    sur une image encore floue ; les bandes noires forment la fente, la mise au point se fait, le titre de la nouvelle la plus forte paraît avant trois secondes, à sa place
    définitive ; les bandes noires s'ouvrent derrière lui quand l'orchestre part. Ensuite, des fondus brefs posés sur les temps forts."""
    n, doux = len(cartes), film.doux
    musique = film.DECOR["musique_reel"]
    elan, t_ = musique["ouverture"], [0, *musique["coupes"], musique["fin"]]          # le départ de l'orchestre, puis le début de chaque écran et la fin
    images = film.photographier(ecrans(c, cartes, items), sortie, STYLE)
    sources = [base64.b64decode(t["photo"].split(",")[1]) for _, t in cartes]
    vues = [etalonner(np.asarray(Image.open(io.BytesIO(x)).convert("RGB"))) for x in sources]
    foyers = [charte.foyer(t["photo"]) for _, t in cartes]
    bords = vignettage()
    lumieres = [cv2.multiply(bords, ombre(int(images[f"n{i}"][0])), scale=1 / 255) for i in range(n)]
    fente, s_ouvre = (130, int(images["n0"][0]) - 40), (elan, 1.2)      # la photo s'arrête au-dessus du titre, qui naît à sa place
    if len(foyers[0]) == 4:          # un visage trop grand pour la fente n'y est jamais coupé : la photo reste entière, le titre se lit dedans
        k, _, y = film.placer(vues[0], foyers[0], .5, 0)
        crane, menton = (foyers[0][j] / 100 * vues[0].shape[0] * k - y for j in (2, 3))
        if crane - 24 < fente[0] or menton + 30 > fente[1]:
            fente, s_ouvre = (0, film.PHOTO), (1.7, .7)
    milieu = film.H // 2 - 40
    for nom, y in [("nom", milieu - 130), ("date", milieu + 150)] + [(f"pres{k}", milieu + 50) for k in range(LETTRES)]:
        haut, bas, *calque = images[nom]
        images[nom] = (y, y + bas - haut, *calque)
    moments = [("nom", -1, 2.3, .4), ("pres", .6, 2.3, .4), ("date", 1.1, 2.3, .4)]
    for i in range(n):          # jamais deux textes l'un sur l'autre pendant un fondu
        moments += [(f"n{i}", t_[i] + .3 if i else 2.5, t_[i + 1] - .5, .45), (f"r{i}", t_[i] + .7 if i else 3.4, t_[i + 1] - .5, .45)]
    moments = [m for m in moments if m[0] in images or m[0] == "pres"] + [("fin1", t_[n] + .5, t_[-1] - .3, .6), ("fin2", t_[n] + 1.4, t_[-1] - .3, .6), ("fin3", t_[n] + 2.4, t_[-1] - .3, .6)]
    plan = film.DECOR["fin"][0]
    decor = film.ouvrir(film.telecharger(plan["video"], sortie), plan, int((t_[-1] - t_[n] + 1) * film.FPS))
    reflet = cv2.merge([np.repeat([[255 * (1 - doux(y / 300))] for y in range(film.H - film.PHOTO)], film.L, 1).astype(np.uint8)] * 3)          # le bas se perd dans le noir
    noir = np.zeros((film.H, film.L, 3), np.uint8)
    vue = [noir]

    def lumiere(i: int, t: float) -> np.ndarray:          # sur la première photo, l'ombre vient avec le titre
        o = 1 if i else doux((t - s_ouvre[0]) / s_ouvre[1])
        return lumieres[i] if o >= 1 else cv2.addWeighted(lumieres[i], o, bords, 1 - o, 0)

    def plan_de(i: int, t: float) -> np.ndarray:
        im = noir.copy()
        if i == n:          # les lanternes, dans la nuit
            brut = decor.stdout.read(im.size)
            if len(brut) == im.size:
                vue[0] = cv2.convertScaleAbs(np.frombuffer(brut, np.uint8).reshape(im.shape), alpha=.5)
            return vue[0].copy()
        im[:film.PHOTO] = cv2.multiply(film.cadrer(vues[i], foyers[i], (t - t_[i] + .5) / (t_[i + 1] - t_[i] + 1), 0), lumiere(i, t), scale=1 / 255)
        if not i and t < elan + 1.2:
            o = doux((t - s_ouvre[0]) / s_ouvre[1])
            net, serre = doux((t - 1.9) / 1.2), doux((t - 1.5) / 1.1)
            if serre < 1:          # au tout début, la photo floue remplit l'écran ; puis les bandes noires viennent former la fente
                im = cv2.copyMakeBorder(im[:film.PHOTO], 0, film.H - film.PHOTO, 0, 0, cv2.BORDER_REFLECT)
                im[film.PHOTO:] = cv2.multiply(im[film.PHOTO:], reflet, scale=1 / 255)
            if net < 1:
                im = cv2.convertScaleAbs(flouter(im, 28 * (1 - net)), alpha=.45 + .55 * net)
            im[:int(fente[0] * serre * (1 - o))] = 0
            im[int(fente[1] + (film.H - fente[1]) * (1 - serre) + (film.PHOTO - fente[1]) * o):] = 0
        return im

    video = film.encoder(musique, t_[-1], sortie / "reel.mp4", niveau=-17)
    for k in range(int(t_[-1] * film.FPS)):
        t = k / film.FPS
        images["pres"] = images[f"pres{min(max(int((t - .6) / 1.5 * LETTRES), 0), LETTRES - 1)}"]
        i = min(sum(t >= x - .3 for x in t_[:-1]) - 1, n)
        im = plan_de(i, t)
        if i and t < t_[i] + .3:          # un fondu bref, centré sur le temps fort ; les deux photos continuent d'avancer
            o = doux((t - t_[i] + .3) / .6)
            im = cv2.addWeighted(im, o, plan_de(i - 1, t), 1 - o, 0)
        if (ferme := doux((t - t_[-1] + 1.5) / 1.2)) > 0:          # la fin : les bandes se referment avec la musique
            im[:int(film.H / 2 * ferme)] = im[film.H - int(film.H / 2 * ferme):] = 0
        video.stdin.write(film.ecrire_sur(im, moments, images, t).tobytes())
    decor.kill()
    video.stdin.close()
    if video.wait():
        raise SystemExit("Le montage du Reel a échoué.")
    return t_


def texte(c: dict, cartes: list, items: dict) -> str:
    """Le texte sous la vidéo : les nouvelles montrées, la météo du jour, l'auteur de la musique et l'origine des photos."""
    zones = {x["nom"]: x for x in c["tuiles"]}
    lignes = "\n".join(f"• {t['titre']}" for _, t in cartes)
    sources = ", ".join(dict.fromkeys(t["source"] for _, t in cartes))
    return fr(f"L'essentiel du {c['jour']}\n\n{lignes}\n\nLa météo de l'actu : {zones['Monde']['g']}/10 dans le monde, {zones['France']['g']}/10 en France (sous 5, les nouvelles inquiètent ; au-dessus, elles rassurent)\n\n"
              f"Musique : {film.DECOR['musique_reel']['credit']}\nPhotos : {sources}").replace("'", "’")


def main(sortie: Path) -> int:
    donnees = json.loads((ROOT / "data" / "actualite.json").read_text(encoding="utf-8"))
    c = g.contenu(donnees, json.loads((ROOT / "data" / "climat.json").read_text(encoding="utf-8")))
    if not c:
        print("Reel : pas assez de matière aujourd'hui.")
        return 1
    items = {it["id"]: it for liste in donnees["jours"].values() for it in liste}
    deja = json.loads((ROOT / "data" / "video.json").read_text(encoding="utf-8")).get("nouvelles") or []
    jour = dt.date.fromisoformat(donnees["genere_le"])
    retenues = a_l_heure(nouvelles(donnees, deja), parution(jour))
    items |= {it["id"]: it for it in retenues}          # leur texte, mis à l'heure de la vidéo
    choix = [({"nom": it.get("zone")}, {"id": it["id"], "titre": climat.titre_lisible(it), "source": it.get("image_source") or ""}) for it in retenues]
    cartes = photos(choix, items, set())
    if len(cartes) < CARTES:
        print("Reel : pas assez d'actualités avec une photo.")
        return 1
    sortie = sortie.resolve()
    sortie.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        travail = Path(d)
        temps = monter(c, cartes, items, travail)
        (sortie / "reel.mp4").write_bytes((travail / "reel.mp4").read_bytes())
    if souci := film.mesurer(sortie / "reel.mp4"):
        print(f"Reel : {souci}.")
        return 1
    # Planche de contrôle : chaque écran juste avant qu'il change.
    vues = "+".join(f"eq(n\\,{round(t * film.FPS) - 15})" for t in temps)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(sortie / "reel.mp4"), "-vf", f"select='{vues}',scale=360:-1,tile=3x2", "-frames:v", "1", str(sortie / "planche.jpg")], check=True)
    (sortie / "reel.json").write_text(json.dumps({"jour": jour.isoformat(), "texte": texte(c, cartes, items), "nouvelles": [t["titre"] for _, t in cartes]}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Reel : {len(cartes)} actualités, {temps[-1]} secondes.")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
