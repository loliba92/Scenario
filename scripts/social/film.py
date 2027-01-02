#!/usr/bin/env python3
"""« La semaine en six verbes » : le film du dimanche, façon générique de cinéma (propriétaire, 31 décembre 2026).
Chaque belle nouvelle de Monde & Culture devient un verbe : un geste filmé, en plein écran, puis la vraie photo et une légende d'une phrase.
Les gestes (vidéos libres de Pexels) ont été choisis un par un ; ils ne portent ni lieu ni légende, pour que personne ne croie voir l'événement.

Il part sans validation à la main, à condition de passer tous les contrôles (son accord du même jour) :
  1. la légende : comparée aux faits de la nouvelle par un second modèle ; ni drame, ni polémique, ni politique, ni date fausse ;
  2. la photo : celle d'un article de la nouvelle, jugée dans le cadre exact du film (nette, sans texte ni logo, tête entière, en accord) ;
  3. le film fini : chaque écran est regardé une dernière fois, puis la durée et le son sont mesurés.
Un sujet refusé laisse sa place au suivant. À moins de cinq sujets, il n'y a pas de film : le programme s'arrête et l'alerte paraît sur le tableau de bord.

Usage : python3 scripts/social/film.py <dossier de sortie> [--fiche fiche.json]    → reel.mp4, reel.json, fiche.json, planche.jpg
« --fiche » refait le film depuis la fiche corrigée à la main, dans le même dossier (ses photos sont à côté). Gestes et leurs verbes, décors, musiques : assets/social/films/decor.json."""
import argparse
import datetime as dt
import hashlib
import html
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts" / "social"), str(ROOT / "scripts" / "edition")]
import charte  # noqa: E402
from _chromium import chromium_launch_kwargs  # noqa: E402

FILMS = ROOT / "assets" / "social" / "films"
L, H, FPS, PHOTO = 1080, 1920, 30, 1260          # la photo occupe le haut de l'écran, sur PHOTO pixels ; le titre est écrit dedans (propriétaire, 1er janvier 2027)
SIGNATURE = 2.7          # secondes : « Scénario présente », le début de toutes nos vidéos (`encoder`)
FENTE = (560, 1120)          # l'ouverture du film : l'image large d'un cinéma, entre deux bandes noires
MINIMUM, MAXIMUM, LEGENDE_MAX = 5, 6, 105
NOMBRES = {5: "cinq", 6: "six"}
DECOR = json.loads((FILMS / "decor.json").read_text(encoding="utf-8"))
GESTES = {v.lower(): n for n, g in enumerate(DECOR["gestes"]) for v in g["verbes"]}          # chaque verbe a son geste filmé
STYLE = """*{margin:0;box-sizing:border-box}body{width:1080px;height:1920px;background:transparent;color:#fff;font-family:Archivo}
.mid{position:absolute;inset:0;padding:0 70px;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;text-shadow:0 2px 40px rgba(0,0,0,.6)}
.logo{font-family:Fraunces;font-weight:700;font-size:176px;letter-spacing:.01em;line-height:1}.logo em{font-style:normal;color:#e0a040}
i{display:block;width:150px;height:3px;background:#C27C1D;margin:44px 0 40px}.pres{font-stretch:112%;font-size:56px;letter-spacing:.4em;padding-left:.4em;margin-top:34px}
.s1{font-size:82px;font-weight:700;font-stretch:88%}.s2{font-size:82px;font-weight:500;font-stretch:88%;margin-top:26px;line-height:1.12}.adr{font-size:44px;font-weight:500;margin-top:34px}
.titre{position:absolute;left:0;right:0;top:1190px;text-align:center;font-weight:800;font-stretch:80%;font-size:128px;line-height:1.02;text-shadow:0 3px 34px rgba(0,0,0,.5)}.titre small{display:block;font-size:54px;color:#e0a040;margin-bottom:18px}
.v{position:absolute;left:72px;right:72px;top:985px}.v small{display:block;font-size:48px;font-weight:700;color:#f0b557}
.v b{display:block;width:max-content;font-size:190px;font-weight:800;font-stretch:78%;letter-spacing:-.02em;line-height:.98;margin:10px 0 62px}.v small,.v b{text-shadow:0 2px 26px rgba(0,0,0,.45)}.g{text-shadow:0 3px 34px rgba(0,0,0,.55),0 0 6px rgba(0,0,0,.35)}.v p{font-size:59px;font-weight:500;line-height:1.24;text-wrap:balance}"""
LOGO = '<strong class="logo">Scéna<em>rio</em></strong>'

FIN = ["<p class='s1'>Rien n’est écrit à l’avance</p>", "<p class='s2'>La suite, c’est à vous<br>de l’écrire</p>",          # la fin arrive en trois temps
       f"<div><i style='margin:44px auto 40px'></i>{LOGO}<div class='adr'>lesscenarios.fr</div></div>"]

CONSIGNE = """Tu écris le film du dimanche d'un site d'actualité français : la semaine culturelle du monde, racontée en verbes. Chaque nouvelle devient un verbe, écrit en très grand sur sa photo, avec une légende dessous.

Prends toutes les nouvelles qui conviennent, douze au plus, de la plus belle à la moins belle, puis pour chacune écris :
- `verbe` : un verbe de cette liste, et seulement de cette liste (chacun a son geste filmé), celui qui dit le mieux ce que des gens font vraiment dans cette nouvelle : VERBES. Jamais deux fois le même ;
- `lieu` : le pays, sans sigle, ou « Monde » ;
- `legende` : une phrase complète de 70 à 105 caractères, au présent, comprise par un enfant de douze ans, qui apprend quelque chose : le détail le plus parlant de l'article (un âge, une date, un nombre, un objet, un geste), jamais une généralité. Trop vague : « Des experts réparent les trésors du musée de Mossoul ». Bien : « À Mossoul, Français et Irakiens recollent un lion de pierre de 3 000 ans, brisé par Daesh ». Elle dit d'abord de qui ou de quoi on parle, avec le mot de tout le monde : jamais « À 11 ans, il devient le dixième chef d'une lignée », mais « Un garçon de 11 ans, reconnu par le dalaï-lama, devient le chef des bouddhistes de Mongolie ». Le mot exact : une dent retrouvée n'est pas une tombe, un chien offert au pape mais confié à ses secrétaires n'est pas son chien. Un nom peu connu est expliqué en deux mots (« la peintre Marie Laurencin »). Pas de point à la fin. Rien qui ne soit écrit dans la nouvelle. Un chiffre dit toujours sa référence (« la meilleure année depuis 2019 »), sinon il ne s'écrit pas. Ni « hier » ni « demain » ni jour de la semaine : le film paraît dimanche.

Le film est positif et poétique. Écarte : mort et disparition, guerre en cours, crime, accident, procès, politique d'aujourd'hui, militantisme ou mobilisation (même racontés par un musée ; les personnages de l'Histoire conviennent), polémique, sujet triste, sondage, publicité. Une réparation après un drame est la bienvenue ; un désaccord cité en passant n'écarte pas une belle nouvelle (l'intronisation d'un enfant chef religieux est belle, même si un pays voisin s'en agace). Écarte aussi ce qui ne se voit pas sur une photo, et ne garde qu'une nouvelle par affaire. Varie les pays et les domaines. S'il y en a moins de douze qui conviennent, donnes-en moins.

Réponds par un JSON : {"items": [{"id": "...", "verbe": "...", "lieu": "...", "legende": "..."}]}

"""
VERIFICATION = """Tu contrôles les légendes d'un film diffusé sans autre relecture. Compare chacune aux FAITS de sa nouvelle. `ok` est vrai seulement si :
- tout ce que dit la légende est écrit dans les faits, sans exagération ni raccourci qui change le sens (« va rouvrir » n'est pas « a rouvert ») ; le lieu est le bon ;
- chaque mot est exact (une dent n'est pas une tombe, une intronisation n'est pas une élection) et la phrase apprend au moins un détail précis, pas une généralité ;
- le verbe correspond vraiment à ce qui se passe ;
- un chiffre qui mesure un succès ou une hausse dit sa référence (« la meilleure année depuis 2019 ») ;
- le sujet de la légende n'est ni un décès, ni un drame, ni une polémique, et il ne touche ni à la politique, ni à un parti, ni à une mobilisation militante d'aujourd'hui (le patrimoine et les personnages de l'Histoire, comme la maison du général de Gaulle, conviennent) ;
- un lecteur qui ne connaît rien au sujet sait dès les premiers mots de qui ou de quoi on parle (jamais un « il » sans nom) et comprend la phrase, écrite en bon français.
Sinon `ok` est faux et `pourquoi` dit la faute en une phrase. Réponds par un JSON : {"items": [{"id": "...", "ok": true, "pourquoi": ""}]}

"""
PLANCHE = """Ces photos numérotées pourraient illustrer cette nouvelle dans un film très soigné : « {legende} » ({lieu}). Chacune est montrée deux fois sous son numéro, dans le cadre exact du film : au début, puis à la fin de son lent mouvement. Un logo ou un mot coupé au bord, visible une seule des deux fois, suffit à l'écarter.
Laquelle est la plus belle et la plus juste ? Elle doit montrer au moins un élément réel de la nouvelle (une des personnes, le lieu, l'œuvre, l'animal, l'objet ou la tradition dont on parle ; pas forcément tout à la fois : un gros plan de mains sur une pierre ancienne va très bien pour un musée qu'on restaure, une œuvre du peintre pour une nouvelle sur ce peintre), être nette et bien éclairée, sans tête ni sujet coupé, sans titre, bandeau, logo de média ni bande floutée ou brouillée ajoutés, sans violence, sans slogan, pancarte ni signe politique. Un corps qui dépasse un peu du cadre ne gêne pas si la tête est entière.
Un objet ou un lieu sans rapport, un studio de radio ou un portrait de journaliste ne conviennent pas. Ne réponds 0 que si toutes ont un de ces défauts ; une photo simple mais juste convient.
Réponds uniquement en JSON : {{"vu": "ce que montre chacune, en quelques mots", "numero": 0}}."""
ECRAN = """Voici le même écran d'un film soigné, au début puis à la fin, tel que le public le verra : une photo en haut, avec un verbe écrit en blanc dans le bas de la photo, et une légende dessous sur fond noir. Ce verbe et le pays sont les nôtres, à leur place. Cherche seulement un vrai défaut :
tête ou sujet principal coupé, photo floue ou très sombre, texte, logo de média (même coupé, au bord, d'un seul côté) ou bande floutée ajoutés sur la photo, slogan, pancarte ou signe politique visible, photo sans rapport avec la légende (une main, un corps ou un décor qui dépasse du cadre n'est pas un défaut si la tête est entière), texte coupé ou illisible, image choquante.
Réponds uniquement en JSON : {"vu": "...", "defaut": "le défaut en une phrase, ou vide"}."""


# ---------------------------------------------------------------- les sujets
def lire_article(page: str, signes: int = 1800) -> str:
    """Les premiers paragraphes d'une page. Sans eux, la légende n'avait que deux lignes d'extrait : vague, et deux fois inexacte (1er janvier 2027)."""
    page = re.sub(r"(?s)<(script|style|header|nav|footer|aside)\b.*?</\1>", "", page)
    paras = (" ".join(html.unescape(re.sub(r"<[^>]+>", "", x)).split()) for x in re.findall(r"(?s)<p\b[^>]*>(.*?)</p>", page))
    return " ".join(x for x in paras if len(x) > 80 and re.search(r"[.!?…»\"”]$", x))[:signes]


def faits_en_plus(it: dict, lus: int = 2) -> str:
    """Le texte des deux articles les plus proches qui se laissent lire ; un site qui refuse est laissé de côté."""
    import reseaux
    textes = []
    for lien in [l for l in reseaux.liens_par_proximite(it) if not reseaux.est_revue_de_presse(l)][:4]:
        try:
            r = urllib.request.Request(lien["url"], headers={"User-Agent": "NewsImageLookup/1.0 (low volume)"})
            textes.append(lire_article(urllib.request.urlopen(r, timeout=8).read(3_000_000).decode("utf-8", "ignore")))
        except Exception:  # noqa: BLE001
            continue
        if sum(map(bool, textes)) == lus:
            break
    return " ".join(filter(None, textes))


def candidates(donnees: dict, jour: dt.date) -> list[dict]:
    """Les nouvelles de Monde & Culture des sept derniers jours et nos décryptages de culture ; jamais une disparition."""
    import culture
    etat = culture.lire()
    liste = [it for it in culture.a_regarder(donnees) if etat[it["id"]].get("theme") != "Disparition" and not culture.DISPARITION.search(it["titre_fr"])
             and it.get("date") and (jour - dt.date.fromisoformat(it["date"])).days <= 7]
    with ThreadPoolExecutor(8) as fils:
        plus = list(fils.map(faits_en_plus, liste))
    sujets = [{"id": it["id"], "faits": f'{it["titre_fr"]}. {it["en_clair"]} ' + " ".join(x[:300] for x in (it.get("extraits") or [])[:3]) + f" ARTICLE : {texte}", "fiche": it} for it, texte in zip(liste, plus)]
    return sujets + [{"id": d["nom"], "faits": f'{d["titre"]}. {d["chapeau"]} ARTICLE : ' + lire_article((ROOT / "decryptages" / f'{d["nom"]}.html').read_text(encoding="utf-8")), "photo": d["image"], "credit": d["credit"]} for d in culture.decryptages(donnees) if d["domaine"] in ("Culture", "culture-divertissement")]


def defaut(x: dict, jour: dt.date, pris: set) -> str:
    """Ce qu'un programme peut vérifier seul, sans modèle."""
    import dates_texte
    if x["verbe"].lower() not in GESTES:
        return "ce verbe n'est pas dans la liste"
    if GESTES[x["verbe"].lower()] in pris:
        return "ce geste est déjà pris par une autre nouvelle, choisis un autre verbe"
    if not 20 <= len(x["legende"]) <= LEGENDE_MAX:
        return f"la légende compte {len(x['legende'])} caractères ; il en faut {LEGENDE_MAX} au plus"
    if not x["lieu"] or len(x["lieu"]) > 34:
        return "le lieu manque ou est trop long"
    return " ".join(dates_texte.defauts(x["legende"], jour))


def ecrire(sujets: list[dict], jour: dt.date, appel, controle) -> list[dict]:
    """Verbes et légendes, écrits par l'un, contrôlés par l'autre ; une seule réécriture, puis ce qui est refusé est retiré."""
    import dates_texte
    from actualite import elements_reponse
    par_id = {s["id"]: s for s in sujets}
    parution = f"Le film paraît le {dates_texte.en_clair(jour)} : juge le présent et le futur à cette date.\n\n"
    bons, pris, texte = [], set(), "NOUVELLES :\n" + "\n".join(f'- id : {s["id"]}\n  {s["faits"]}' for s in sujets)
    ordre: list[str] = []
    for _ in range(2):
        propres, refus = [], {}
        for e in elements_reponse(appel(CONSIGNE.replace("VERBES", ", ".join(v for n, g in enumerate(DECOR["gestes"]) if n not in pris for v in g["verbes"])) + parution + texte)):
            x = {k: " ".join(str(e.get(k) or "").split()) for k in ("id", "verbe", "lieu", "legende")}
            x["legende"], x["verbe"] = x["legende"].rstrip(" ."), x["verbe"][:1].upper() + x["verbe"][1:]
            if x["id"] not in par_id or x["id"] in {b["id"] for b in bons + propres}:
                continue
            ordre += [x["id"]] if x["id"] not in ordre else []
            if souci := defaut(x, jour, pris):
                refus[x["id"]] = (x, souci)
            else:
                pris.add(GESTES[x["verbe"].lower()])
                propres.append(x)
        if propres:
            avis = {str(e.get("id")): e for e in elements_reponse(controle(VERIFICATION + parution + "\n".join(
                f'- id : {x["id"]}\n  écran : {x["lieu"]} / {x["verbe"]} / {x["legende"]}\n  FAITS : {par_id[x["id"]]["faits"]}' for x in propres)))}
            for x in propres:
                if avis.get(x["id"], {}).get("ok") is True:          # sans réponse claire, la légende est refusée
                    bons.append(x)
                else:
                    pris.discard(GESTES[x["verbe"].lower()])
                    refus[x["id"]] = (x, str(avis.get(x["id"], {}).get("pourquoi") or "non vérifiée")[:200])
        for x, souci in refus.values():
            print(f"[film] légende refusée : {x['verbe']} — {x['legende']} : {souci}")
        if not refus:
            break
        texte = ("Réécris seulement ces nouvelles, en corrigeant la faute signalée ; si c'est impossible, ne la rends pas.\n"
                 + "\n".join(f'- id : {i}\n  {par_id[i]["faits"]}\n  REFUSÉ : {x["verbe"]} / {x["legende"]}\n  FAUTE : {souci}' for i, (x, souci) in refus.items()))
    return [par_id[x["id"]] | x for x in sorted(bons, key=lambda x: ordre.index(x["id"]))]


# ---------------------------------------------------------------- les photos
def placer(im: np.ndarray, point: list, u: float, sens: int = 1) -> tuple[float, float, float]:
    """L'échelle de la photo et le coin où commence le cadre, à l'avancement u (0 à 1) : un lent mouvement autour du sujet, et un zoom très doux."""
    h, l = im.shape[:2]
    k = max(PHOTO / h, L / l) * (1.03 + .07 * u)
    x = point[0] / 100 * l * k - L / 2 + (u - .5) * 200 * sens
    y = point[1] / 100 * h * k - PHOTO * .38
    if len(point) == 4:          # un visage : la tête entière, toujours
        y = min(y, point[2] / 100 * h * k - 24)
    x, y = min(max(x, 0), l * k - L), min(max(y, 0), h * k - PHOTO)
    return k, x, y


def cadrer(im: np.ndarray, point: list, u: float, sens: int = 1) -> np.ndarray:
    """La photo dans le cadre du film (voir placer)."""
    k, x, y = placer(im, point, u, sens)
    return cv2.warpAffine(im, np.float32([[k, 0, -x], [0, k, -y]]), (L, PHOTO), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


RELIEF = ("https://github.com/fabio-sim/Depth-Anything-ONNX/releases/download/v2.0.0/depth_anything_v2_vits.onnx", "d2b11a11c1d4a12b47608fa65a17ee9a4c605b55ee1730c8e3b526304f2562be")


@lru_cache
def lecteur_de_relief():
    """Le petit modèle libre (Depth Anything V2, licence Apache 2.0) qui dit ce qui est proche et ce qui est loin dans une photo. Il tourne ici, gratuitement, et ne crée aucune image."""
    import onnxruntime
    fichier = Path.home() / ".cache" / "scenario" / "relief.onnx"
    if not fichier.exists():
        fichier.parent.mkdir(parents=True, exist_ok=True)
        telecharger(RELIEF[0], fichier.parent).rename(fichier)
    if hashlib.sha256(fichier.read_bytes()).hexdigest() != RELIEF[1]:
        fichier.unlink()
        raise ValueError("fichier du modèle de relief inattendu")
    return onnxruntime.InferenceSession(str(fichier), providers=["CPUExecutionProvider"])


def relief(im: np.ndarray) -> np.ndarray:
    """Pour chaque point de la photo, de 0 (au loin) à 1 (tout près)."""
    x = (cv2.resize(im, (518, 518), interpolation=cv2.INTER_AREA).astype(np.float32) / 255 - np.float32([.485, .456, .406])) / np.float32([.229, .224, .225])
    d = lecteur_de_relief().run(None, {"l_x_": x.transpose(2, 0, 1)[None]})[0][0]
    a, b = np.percentile(d, (2, 98))
    d = cv2.resize(np.clip((d - a) / max(b - a, 1e-6), 0, 1).astype(np.float32), im.shape[1::-1], interpolation=cv2.INTER_CUBIC)
    k = max(3, int(im.shape[1] * .008)) | 1
    return cv2.GaussianBlur(cv2.dilate(d, np.ones((k, k))), (0, 0), k * .6)          # les contours débordent un peu : ils ne se déchirent pas


class Camera:
    """Une photo filmée par une caméra qui se déplace (propriétaire, 2 janvier 2027 : « pas un clip de photos, un vrai film ») : le premier plan et le décor ne bougent
    pas à la même vitesse, avec un mouvement différent à chaque photo. Sans le modèle de relief, le mouvement simple d'avant (`cadrer`) : la vidéo part toujours."""
    MOUVEMENTS = [(30, 0, .15), (125, 0, .05), (0, -80, .12), (-115, 16, .05)]          # de côté et en hauteur (pixels), puis en avant (part)

    def __init__(self, im: np.ndarray, point: list, numero: int):
        self.im, self.point, self.sens = im, point, -1 if numero % 2 else 1
        self.dx, self.dy, self.avance = self.MOUVEMENTS[numero % len(self.MOUVEMENTS)]
        try:
            d = relief(im)
        except Exception as err:  # noqa: BLE001
            print(f"::warning::Photo sans relief, mouvement simple : {err}")
            self.proche = None
            return
        k, x, y = placer(im, point, .5, 0)
        k, x, y = k * 1.05, x * 1.05 + L * .025, y * 1.05
        m = np.float32([[k, 0, -x], [0, k, -y]])
        self.vue = cv2.warpAffine(im, m, (L, PHOTO), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
        self.proche = cv2.warpAffine(d, m, (L, PHOTO), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        self.centre = PHOTO * .42
        if len(point) == 4:          # un visage : la caméra avance vers le haut de la tête, qui ne sort donc jamais du cadre
            self.centre, self.dy = min(max(point[2] / 100 * im.shape[0] * k - y, 0), PHOTO * .42), 0
        self.y, self.x = np.mgrid[0:PHOTO, 0:L].astype(np.float32)

    def __call__(self, u: float) -> np.ndarray:
        """L'image à l'avancement u (0 à 1)."""
        if self.proche is None:
            return cadrer(self.im, self.point, u, self.sens)
        d, v = self.proche, u - .5
        e = 1.03 * (1 + self.avance * u * (.25 + d))          # en avançant, ce qui est proche grandit plus que ce qui est loin
        x = L / 2 + (self.x - L / 2) / e - self.dx * v * (d - .35)
        y = self.centre + (self.y - self.centre) / e - self.dy * v * (d - .35)
        return cv2.remap(self.vue, x.astype(np.float32), y.astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def photos_de(sujet: dict, dossier: Path) -> list[tuple[Path, str]]:
    """Les photos des articles de la nouvelle, en grand, sans doublon : (fichier, journal)."""
    if sujet.get("photo"):
        return [(ROOT / sujet["photo"], sujet["credit"])]
    import banque_photos
    import press_images
    import reseaux
    it, trouvees, vues = sujet["fiche"], [], []
    adresses = [(it.get("image"), it.get("image_source"))]
    for lien in [l for l in reseaux.liens_par_proximite(it) if not reseaux.est_revue_de_presse(l)][:4]:
        try:
            adresses.append((press_images.fetch_og_image(lien["url"], timeout=8), lien.get("source")))
        except Exception:  # noqa: BLE001 — un article qui ne répond pas n'arrête rien
            continue
    for n, (url, source) in enumerate(adresses):
        fichier = dossier / f"{re.sub(r'[^a-z0-9]', '', sujet['id'].lower())[:40]}-{n}.photo"
        url = str(ROOT / url).replace(str(ROOT), "https://lesscenarios.fr") if url and not url.startswith("http") else url
        if not url or not reseaux.telecharger_photo(reseaux.photo_grande(url), fichier):
            continue
        try:
            with Image.open(fichier) as im:
                petite = np.asarray(im.convert("L").resize((16, 16))).astype(int)
                assez = max(PHOTO / im.height, L / im.width) <= 2.2          # au-delà, l'agrandissement se voit
        except Exception:  # noqa: BLE001
            continue
        if assez and all(np.abs(petite - v).mean() > 9 for v in vues):
            vues.append(petite)
            trouvees.append((fichier, source or ""))
    with reseaux.VERROU_BANQUE:
        libre = banque_photos.choisir(it["titre_fr"])          # notre photothèque, en dernier : le modèle dira si elle convient
    return trouvees[:4] + ([(Path(libre[0]), libre[1])] if libre else [])


def choisir_photo(sujet: dict, dossier: Path) -> dict | None:
    """La plus belle photo juste, choisie par le modèle qui la voit dans le cadre du film ; None si aucune ne convient ou s'il ne répond pas."""
    import point_focal
    options = []
    for fichier, source in photos_de(sujet, dossier):
        point = point_focal.calculer(str(fichier), os.environ.get("OPENROUTER_API_KEY"), lire=lambda f: Path(f).read_bytes()) or [50, 42]
        point = list(charte.foyer(Path(fichier), tuple(point[:2])))          # un visage trouvé : sa tête restera entière
        options.append((fichier, source, point, np.hstack([cadrer(np.asarray(Image.open(fichier).convert("RGB")), point, u) for u in (0, 1)])))
    if not options:
        return None
    planche = Image.new("RGB", (len(options) * 1100 - 20, 600))
    for n, (*_, vue) in enumerate(options):
        planche.paste(Image.fromarray(vue).resize((1080, 545)), (n * 1100, 55))
        ImageDraw.Draw(planche).text((n * 1100 + 8, 6), str(n + 1), fill="white", font_size=40)
    feuille = dossier / f"choix-{options[0][0].stem}.jpg"
    planche.save(feuille, quality=88)
    rep = point_focal._interroger(feuille, PLANCHE.format(**{k: sujet[k] for k in ("legende", "lieu")}), None) or {}
    n = rep.get("numero")
    if not isinstance(n, int) or not 1 <= n <= len(options):
        print(f"[film] {sujet['verbe']} : aucune photo ne convient ({str(rep.get('vu') or 'sans réponse')[:160]})")
        return None
    gardee = dossier.parent / "photos" / (options[n - 1][0].stem + ".jpg")          # à côté de la fiche, pour pouvoir refaire le film
    Image.open(options[n - 1][0]).convert("RGB").save(gardee, quality=95)
    return {k: sujet[k] for k in ("id", "verbe", "lieu", "legende")} | {"photo": f"photos/{gardee.name}", "credit": options[n - 1][1], "point": options[n - 1][2]}


def preparer(sortie: Path, jour: dt.date) -> dict:
    import actualite as a
    import redaction_claude
    cle = os.environ["OPENROUTER_API_KEY"]
    sujets = candidates(json.loads((ROOT / "data" / "actualite.json").read_text(encoding="utf-8")), jour)
    ecrits = ecrire(sujets, jour, redaction_claude.pour_titres(a._appel_modele(a.MODELE_TITRES, cle), quoi="film"), a._appel_modele(a.MODELE_TITRES, cle))
    with ThreadPoolExecutor(4) as fils:
        choisis = [x for x in fils.map(lambda s: choisir_photo(s, sortie / "travail"), ecrits) if x]
    print(f"[film] {len(sujets)} nouvelles, {len(ecrits)} légendes sûres, {len(choisis)} belles photos")
    return {"jour": jour.isoformat(), "sujets": choisis}


# ---------------------------------------------------------------- le montage
def photographier(textes: dict, dossier: Path, style: str = "") -> dict:
    from playwright.sync_api import sync_playwright
    images = {}
    with sync_playwright() as p:
        nav = p.chromium.launch(**chromium_launch_kwargs())
        vue = nav.new_page(viewport={"width": L, "height": H})
        for nom, contenu in textes.items():
            vue.set_content(f"<style>{charte.polices()}{STYLE}{style}</style>{contenu}")
            vue.evaluate("document.fonts.ready.then(()=>{const b=document.querySelector('.v b');if(b&&b.offsetWidth>930)b.style.fontSize=190*930/b.offsetWidth+'px';const v=document.querySelector('.n'),h=document.querySelector('.n h3');if(v)for(let x=parseFloat(getComputedStyle(h).fontSize);v.offsetHeight>470&&x>70;)h.style.fontSize=--x+'px'})")
            vue.screenshot(path=str(dossier / f"{nom}.png"), omit_background=True)
            k = np.asarray(Image.open(dossier / f"{nom}.png").convert("RGBA")).astype(np.uint16)
            lignes, colonnes = np.where(k[..., 3].any(1))[0], np.where(k[..., 3].any(0))[0]
            if colonnes[0] < 20 or colonnes[-1] > L - 20 or not nom.startswith("fin") and lignes[-1] > H - 200:
                raise SystemExit(f"Texte trop grand pour l'écran : {nom}")
            y0, y1 = lignes[0], lignes[-1] + 1
            images[nom] = (y0, y1, k[y0:y1, :, :3], k[y0:y1, :, 3:])
        nav.close()
    return images


def telecharger(adresse: str, dossier: Path) -> Path:
    fichier = dossier / adresse.rsplit("/", 1)[-1]
    if not fichier.exists():
        r = urllib.request.Request(adresse, headers={"User-Agent": "NewsImageLookup/1.0 (low volume)"})
        fichier.write_bytes(urllib.request.urlopen(r, timeout=120).read())
    return fichier


def fenetre(vue: np.ndarray, y: float, haut: int, bas: int, zoom: float = 1) -> np.ndarray:
    """Un plan filmé, vu entre deux bandes noires : les lignes haut à bas, autour de la hauteur y (en %) tant que la fenêtre est petite. Grande ouverte, c'est tout le plan."""
    ferme = 1 - (bas - haut) / H
    k = zoom + .0001
    decale = (y / 100 * H - (haut + bas) / 2) * min(1, ferme * 1.6)
    decale = min(max(decale, -haut), H - bas)
    m = np.float32([[k, 0, L / 2 * (1 - k)], [0, k, H / 2 * (1 - k) - decale * k]])
    sortie = np.zeros_like(vue)
    if bas > haut:
        m[1, 2] -= haut
        sortie[haut:bas] = cv2.warpAffine(vue, m, (L, bas - haut), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return sortie


DOUCEUR = "acompressor=threshold=-26dB:ratio=1.4:attack=80:release=900"          # à peine : les passages doux restent doux, l'élan se sent


def volume(musique: Path, niveau: float = -15) -> float:
    """Le gain qui amène le morceau au volume voulu (-15 : celui des réseaux), sans écraser ses élans."""
    mesure = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(musique), "-t", "60", "-af", DOUCEUR + ",ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
    return niveau - float(re.findall(r"I:\s+(-?[\d.]+) LUFS", mesure)[-1])


def doux(x: float) -> float:
    x = max(0, min(1, x))
    return x * x * (3 - 2 * x)


@lru_cache
def ombre(texte: int, fond: float) -> tuple[int, np.ndarray]:
    return texte - 260, np.interp(np.arange(texte - 260, H), [texte - 260, texte - 130, texte + 20, PHOTO], [1, .85, fond + .2, fond]).astype(np.float32)[:, None, None]


def ombrer(im: np.ndarray, texte: int, fond: float = .3) -> None:
    """Une ombre progressive derrière le titre, qui commence à la hauteur `texte` : du blanc se lit sur n'importe quelle photo."""
    debut, voile = ombre(texte, fond)
    im[debut:] = (im[debut:] * voile).astype(np.uint8)


def ouvrir(video: Path, c: dict, nombre: int) -> subprocess.Popen:
    """Un plan filmé, image par image, au format de l'écran."""
    lent = "minterpolate=fps=30:mi_mode=blend," if c["vitesse"] < .5 else ""
    filtre = f"setpts=(PTS-STARTPTS)/{c['vitesse']},{lent}fps={FPS},scale={L}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={L}:{H},eq=contrast=1.05:saturation=1.06"
    return subprocess.Popen(["ffmpeg", "-v", "0", "-ss", str(c["debut"]), "-i", str(video), "-an", "-vf", filtre, "-frames:v", str(nombre), "-pix_fmt", "rgb24", "-f", "rawvideo", "-"],
                            stdout=subprocess.PIPE, bufsize=L * H * 3)


def fente(t: float, elan: float) -> tuple[int, int]:
    """L'ouverture, juste après la signature : une fente de cinéma qui s'élargit ; puis, sur l'élan de la musique, les bandes noires s'ouvrent jusqu'au plein écran."""
    entre, o = 150 * (1 - doux(t / 1.6)), doux((t - elan) / 1.3)
    return int((FENTE[0] + entre) * (1 - o)), int((FENTE[1] - entre) + (H - FENTE[1]) * o)


def encoder(musique: dict, fin: float, sortie: Path, niveau: float = -15) -> subprocess.Popen:
    """Le fichier vidéo, qui attend ses images une par une. Toutes nos vidéos s'ouvrent sur la même signature : « Scénario », « présente », sur fond noir,
    avec notre jingle (propriétaire, 2 janvier 2027) ; puis la musique du jour arrive en fondu, et s'éteint avec la dernière image."""
    son, retard = FILMS / musique["fichier"], f"adelay={SIGNATURE * 1000:.0f}:all=1"
    mixage = (f"[1:a]aresample=48000,volume=-2dB[j];[2:a]aresample=48000,afade=t=in:d=0.9,{DOUCEUR},volume={volume(son, niveau):.1f}dB,{retard}[m];"
              f"[j][m]amix=2:duration=longest:normalize=0,alimiter=limit=0.84:level=0,afade=t=out:st={SIGNATURE + fin - 3.2:.3f}:d=3.2[s]")
    video = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{L}x{H}", "-r", str(FPS), "-i", "-", "-i", str(FILMS / "jingle.mp3"), "-i", str(son),
                              "-filter_complex", mixage, "-map", "0:v", "-map", "[s]", "-t", f"{SIGNATURE + fin:.3f}", "-ar", "48000", "-c:a", "aac", "-b:a", "192k",
                              "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(sortie)], stdin=subprocess.PIPE)
    page = '<div class="mid"><div style="visibility:{}">' + LOGO + '</div><span class="pres" style="visibility:{}">présente</span></div>'
    with tempfile.TemporaryDirectory() as d:
        images = photographier({"nom": page.format("visible", "hidden"), "pres": page.format("hidden", "visible")}, Path(d))
    noir = np.zeros((H, L, 3), np.uint8)
    for k in range(round(SIGNATURE * FPS)):          # le nom sur le choc grave du jingle, « présente » sur la note de piano
        video.stdin.write(ecrire_sur(noir, [("nom", .55, 2.4, .35), ("pres", 1.15, 2.4, .35)], images, k / FPS).tobytes())
    return video


def ecrire_sur(im: np.ndarray, moments: list[tuple], images: dict, t: float) -> np.ndarray:
    """Pose sur l'image les textes du moment : (nom, début, fin, durée du fondu)."""
    for nom, a, z, fondu in moments:
        if a <= t < z:
            part = int(256 * doux(min((t - a) / fondu, (z - t) / fondu)))
            y0, y1, couleur, alpha = images[nom]
            if nom == "titre":          # le titre du film avance à peine vers nous, comme un vrai générique
                k = 1 + .045 * (t - a) / (z - a)
                m = np.float32([[k, 0, L / 2 * (1 - k)], [0, k, (y1 - y0) / 2 * (1 - k) + 14]])
                couleur, alpha = (cv2.warpAffine(x.astype(np.uint8), m, (L, y1 - y0 + 28), flags=cv2.INTER_LINEAR).reshape(y1 - y0 + 28, L, -1).astype(np.uint16) for x in (couleur * (alpha > 0), alpha))
                y0, y1 = y0 - 14, y1 + 14
            im = (im * (1 - .42 * part / 256)).astype(np.uint8) if nom == "fin0" else im.copy()
            alpha = alpha * part // 256
            im[y0:y1] = ((im[y0:y1].astype(np.uint16) * (255 - alpha) + couleur * alpha) // 255).astype(np.uint8)
    return im


def monter(fiche: dict, sortie: Path) -> list[tuple]:
    """Fabrique reel.mp4 et renvoie le début et la fin de chaque photo, en secondes. Un verbe par phrase musicale."""
    from typo_fr import fr
    travail, sujets = sortie / "travail", fiche["sujets"]
    semaine = dt.date.fromisoformat(fiche["jour"]).toordinal() // 7
    tour = lambda liste: liste[semaine % len(liste)]
    musique, n = DECOR["musique_film"], len(sujets)
    reperes = musique["coupes"][:2 * n + 1]                    # pour chaque verbe : le geste, puis la photo ; chaque moment tombe sur une note
    gestes, photos_a, fin = reperes[:-1:2], reperes[1::2], reperes[-1] + 7
    suites = gestes[1:] + reperes[-1:]
    fiche["musique"] = musique["credit"]
    textes = {"titre": f'<div class="titre"><small>Monde &amp; Culture</small>La semaine<br>en {NOMBRES[n]} verbes</div>',
              **{f"fin{k}": f'<div class="mid">{"".join(x if j == k else x.replace(">", " style=\'visibility:hidden\'>", 1) for j, x in enumerate(FIN))}</div>' for k in range(3)}}
    ech = lambda s: fr(s).replace("'", "’").replace("&", "&amp;").replace("<", "&lt;")
    ecran = lambda s, vu, cache: f'<div class="v"><small style="{vu}">{ech(s["lieu"])}</small><b style="{cache}">{ech(s["verbe"])}</b><p style="{vu}">{ech(s["legende"])}</p></div>'
    for i, s in enumerate(sujets):          # le verbe reste en place quand le geste laisse place à la photo ; pays et légende n'arrivent qu'avec elle
        textes |= {f"g{i}": ecran(s, "visibility:hidden", "").replace('"v"', '"v g"'), f"v{i}": ecran(s, "", "visibility:hidden")}
    images = photographier(textes, travail)
    ouverture, coupe = musique["ouverture"], [0, 2.4, 3.3, 4.2]          # la fente de cinéma, puis les bandes s'ouvrent sur l'élan de la musique
    moments = [("titre", 4.4, gestes[0] - .1, .5)] + [(f"g{i}", gestes[i], suites[i] - .02, .01) for i in range(n)]
    moments += [(f"v{i}", photos_a[i] + .1, suites[i] - .02, .3) for i in range(n)] + [(f"fin{k}", suites[-1] + d, fin, .6) for k, d in enumerate((.5, 1.7, 3))]
    cameras = [Camera(np.asarray(Image.open(sortie / s["photo"]).convert("RGB")), s["point"], i) for i, s in enumerate(sujets)]
    geste = lambda i: DECOR["gestes"][GESTES[sujets[i]["verbe"].lower()]]
    clips = [(tour(DECOR["debut"]), coupe[0], coupe[1]), (geste(1), coupe[1], coupe[2]), (geste(3), coupe[2], coupe[3]), (tour(DECOR["titre"]), coupe[3], gestes[0])]
    clips += [(geste(i), gestes[i], photos_a[i]) for i in range(n)] + [(tour(DECOR["fin"]), suites[-1], fin)]

    def bandes(j: int, t: float) -> tuple[int, int]:
        """Haut et bas de l'image au moment t : la même idée du début à la fin, des bandes noires qui s'ouvrent et se ferment."""
        a, z = clips[j][1:]
        if j < 4:
            return fente(t, ouverture)
        bas = PHOTO + (H - PHOTO) * (doux((t - a) / .45) if j > 4 else 1)
        if j == 4 + n:
            f = doux((t - (fin - 1.5)) / 1.1)
            return int(H / 2 * f), int(bas - H / 2 * f)
        return 0, int(min(bas, PHOTO + (H - PHOTO) * doux((z - t) / .45)))
    with ThreadPoolExecutor(6) as fils:
        videos = list(fils.map(lambda c: telecharger(c[0]["video"], travail), clips))

    lecteurs, dernieres = {}, {}
    film = encoder(musique, fin, sortie / "reel.mp4")
    for k in range(int(fin * FPS)):
        t, im = k / FPS, np.zeros((H, L, 3), np.uint8)
        for j, (_, a, z) in enumerate(clips):
            if a <= t < z:
                if j not in lecteurs:
                    lecteurs[j] = ouvrir(videos[j], clips[j][0], int((z - a) * FPS) + 3)
                brut = lecteurs[j].stdout.read(L * H * 3)
                if len(brut) == L * H * 3:
                    dernieres[j] = np.frombuffer(brut, np.uint8).reshape(H, L, 3)
                elif j not in dernieres:
                    raise SystemExit(f"Décor illisible : {videos[j].name}")
                haut, bas = bandes(j, t)
                im = fenetre(dernieres[j], clips[j][0].get("y", 50), haut, bas, 1 + .05 * (t - a) / (z - a))
                if t < .8:          # la première image sort du noir avec la musique
                    im = cv2.convertScaleAbs(im, alpha=doux(t / .8))
                if 3 <= j < 4 + n:          # une ombre en bas, pour lire le titre ou le verbe sur l'image
                    ombrer(im, int(images["titre" if j == 3 else f"v{j - 4}"][0]), .45)
        for i in range(n):
            a, z = photos_a[i], suites[i]
            if a <= t < z:          # coupe franche, sur la note
                im = np.zeros((H, L, 3), np.uint8)
                im[:PHOTO] = cameras[i]((t - a) / (z - a))
                ombrer(im, int(images[f"v{i}"][0]))
        film.stdin.write(ecrire_sur(im, moments, images, t).tobytes())
    film.stdin.close()
    if film.wait():
        raise SystemExit("Le montage a échoué.")
    return [(SIGNATURE + photos_a[i] + .5, SIGNATURE + suites[i] - .5) for i in range(n)]


# ---------------------------------------------------------------- le contrôle du film fini
def regarder(sortie: Path, instants: list[tuple], sujets: list[dict]) -> list[int]:
    """Chaque écran du film fini, vu une dernière fois. Renvoie les numéros des écrans à retirer ; sans réponse, l'écran est retiré."""
    import point_focal

    def voir(i: int) -> str:
        image = sortie / "travail" / f"ecran{i}.jpg"
        subprocess.run(["ffmpeg", "-v", "error", "-y", *[x for t in instants[i] for x in ("-ss", f"{t:.2f}", "-i", str(sortie / "reel.mp4"))], "-filter_complex",
                        "[0]scale=720:-1[a];[1]scale=720:-1[b];[a][b]hstack", "-frames:v", "1", str(image)], check=True)
        rep = point_focal._interroger(image, ECRAN, None)
        return "sans réponse" if rep is None else str(rep.get("defaut") or "")
    with ThreadPoolExecutor(4) as fils:
        defauts = list(fils.map(voir, range(len(instants))))
    for s, d in zip(sujets, defauts):
        if d:
            print(f"[film] écran retiré : {s['verbe']} : {d[:200]}")
    return [i for i, d in enumerate(defauts) if d]


def mesurer(film: Path) -> str:
    """Durée, image et son du fichier, mesurés. Vide : tout va bien."""
    infos = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(film), "-af", "volumedetect", "-vf", "blackdetect=d=1.5:pix_th=0.06", "-f", "null", "-"], capture_output=True, text=True).stderr
    h, m, s = map(float, re.search(r"Duration: (\d+):(\d+):([\d.]+)", infos).groups())
    volume, noir = float(re.search(r"mean_volume: (-?[\d.]+)", infos)[1]), [float(x) for x in re.findall(r"black_start:([\d.]+)", infos)]
    if not 35 <= h * 3600 + m * 60 + s <= 65:
        return "durée anormale"
    if not -26 <= volume <= -10:
        return f"son anormal ({volume} dB)"
    return "écran noir au milieu du film" if any(6 < x < h * 3600 + m * 60 + s - 3 for x in noir) else ""


def fiche_reseaux(fiche: dict) -> dict:
    """Le texte de la publication. Sa clé (« id ») la distingue du Reel du soir : elle part une seule fois, et le Synopsis du site ne change pas."""
    verbes, n = [s["verbe"].lower() for s in fiche["sujets"]], len(fiche["sujets"])
    credits = ", ".join(dict.fromkeys(s["credit"] for s in fiche["sujets"] if s["credit"]))
    return {"id": f"film-{fiche['jour']}", "jour": fiche["jour"], "titre": f"La semaine en {NOMBRES[n]} verbes", "reseaux": ["instagram", "facebook", "threads"],
            "texte": f"La semaine en {NOMBRES[n]} verbes\u00a0: {', '.join(verbes[:-1])} et {verbes[-1]}.\n\n{NOMBRES[n].capitalize()} belles nouvelles du monde, à retrouver dans Monde & Culture.\n\n"
                     f"Musique\u00a0: {fiche['musique']}\nPhotos\u00a0: {credits}"}


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("sortie", type=Path)
    p.add_argument("--fiche", type=Path)
    p.add_argument("--jour", type=dt.date.fromisoformat, help="dimanche de parution (par défaut : le prochain)")
    o = p.parse_args()
    for nom in ("travail", "photos"):
        (o.sortie / nom).mkdir(parents=True, exist_ok=True)
    import dates_texte
    ce_jour = dates_texte.aujourdhui()
    fiche = json.loads(o.fiche.read_text(encoding="utf-8")) if o.fiche else preparer(o.sortie, o.jour or ce_jour + dt.timedelta(days=(6 - ce_jour.weekday()) % 7))
    reserve = fiche["sujets"]
    for _ in range(3):
        fiche["sujets"] = reserve[:MAXIMUM]
        if len(fiche["sujets"]) < MINIMUM:
            raise SystemExit(f"Pas de film : {len(reserve)} sujet(s) seulement ont passé les contrôles, il en faut {MINIMUM}.")
        instants = monter(fiche, o.sortie)
        (o.sortie / "fiche.json").write_text(json.dumps(fiche | {"sujets": reserve}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        mauvais = regarder(o.sortie, instants, fiche["sujets"])
        if not mauvais:
            break
        reserve = [s for i, s in enumerate(reserve) if i not in mauvais]
    else:
        raise SystemExit("Pas de film : des écrans restent refusés après trois montages.")
    if souci := mesurer(o.sortie / "reel.mp4"):
        raise SystemExit(f"Pas de film : {souci}.")
    (o.sortie / "reel.json").write_text(json.dumps(fiche_reseaux(fiche), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(o.sortie / "reel.mp4"), "-vf", "fps=1/1.6,scale=180:-1,tile=12x3", "-frames:v", "1", str(o.sortie / "planche.jpg")], check=True)
    print("[film] tous les contrôles sont passés : " + ", ".join(s["verbe"] for s in fiche["sujets"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
