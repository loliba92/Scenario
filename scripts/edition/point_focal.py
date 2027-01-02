"""Point focal des photos de la page Actualité : où est le sujet (le visage, sinon l'objet principal) dans l'image ?

Le site recadre chaque photo dans un cadre de forme variable (bandeau, vignette, colonne). Un réglage fixe coupe
souvent le visage ; avec le point focal, le navigateur place le sujet au bon endroit de chaque cadre (voir JS_CADRAGE
dans actualite.py).

- Calcul : par défaut, local et gratuit, sans modèle (zone la plus contrastée, plutôt en haut de l'image).
  Avec POINT_FOCAL_MODELE=1, un modèle de vision (OpenRouter) donne le centre du visage, et le calcul local sert de repli.
- Une seule fois par photo : le résultat est gardé dans data/points-focaux.json (clé = adresse de l'image).
  Seules des coordonnées sont conservées : l'image reste chez le média, elle n'est ni enregistrée ni republiée.
- Jamais bloquant : sans point focal, la photo garde le cadrage par défaut.

Modèle, seulement avec POINT_FOCAL_MODELE=1 : google/gemini-3.7-flash (ou OPENROUTER_MODEL_FOCAL), voir docs/modeles-openrouter.md.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import sys
import urllib.request
from pathlib import Path

import openrouter

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "data" / "points-focaux.json"
MODELE = os.environ.get("OPENROUTER_MODEL_FOCAL", "google/gemini-3.7-flash")
URL_API = "https://openrouter.ai/api/v1/chat/completions"
TAILLE_MAX = 512                  # côté le plus long envoyé au modèle (assez pour situer un visage, peu coûteux)
OCTETS_MAX = 4_000_000
PROMPT = ("Image de presse. Donne le point à garder visible si on recadre l'image : le centre du visage de la personne "
          "principale ; à défaut, le centre du sujet principal. Réponds uniquement en JSON : "
          "{\"x\": pourcentage de la largeur (0 à 100), \"y\": pourcentage de la hauteur (0 à 100)}.")

_memoire: dict | None = None


def noter_cout(rep: dict, modele: str = MODELE) -> None:
    """Le coût d'un appel, écrit comme partout ailleurs : sans lui, le total des journaux ne rejoignait pas la facture (28 décembre 2026)."""
    u = (rep or {}).get("usage") or {}
    if u.get("cost") is not None:
        print(f"[openrouter] appel — modèle {modele} · tokens entrée {u.get('prompt_tokens', '?')} · tokens sortie {u.get('completion_tokens', '?')} · coût ≈ {u['cost']} $")


def charger() -> dict:
    global _memoire
    if _memoire is None:
        try:
            _memoire = json.loads(CACHE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _memoire = {}
    return _memoire


def recharger() -> None:
    global _memoire
    _memoire = None


def point(src: str) -> tuple[int, int] | None:
    """Point focal connu pour cette image (x, y en %), ou None."""
    v = charger().get(src)
    if isinstance(v, list) and len(v) >= 2 and all(isinstance(n, (int, float)) for n in v[:2]):
        return int(v[0]), int(v[1])
    return None


def _valide(x, y) -> tuple[int, int] | None:
    try:
        x, y = float(x), float(y)
    except (TypeError, ValueError):
        return None
    if not (0 <= x <= 100 and 0 <= y <= 100):
        return None
    return round(x), round(y)


def _ouvrir(octets: bytes):
    from PIL import Image
    im = Image.open(io.BytesIO(octets))
    im.load()
    im = im.convert("RGB")
    im.thumbnail((TAILLE_MAX, TAILLE_MAX))
    return im


def nombre_de_visages(im) -> int:
    """Combien de visages de face comptent sur la photo (0 sans OpenCV)."""
    try:
        import cv2
        import numpy as np
        g = im.convert("L")
        g.thumbnail((640, 640))
        cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        cote = max(32, g.width // 12)
        return len(cascade.detectMultiScale(np.asarray(g), 1.1, 7, minSize=(cote, cote)))
    except Exception:  # noqa: BLE001
        return 0


def visage(im, part: int = 12) -> tuple[int, int] | None:
    """Centre (x, y en %) du plus grand visage de face, détecté en local et gratuitement (OpenCV). None sans visage ou sans OpenCV.
    `part` : le visage occupe au moins un douzième (ou un neuvième…) de la largeur."""
    tete = tete_et_visage(im, part)
    return tete[:2] if tete else None


def tete_et_visage(im, part: int = 12) -> tuple[int, int, int, int] | None:
    """Le centre du visage, puis le haut de la tête et le bas du menton (y en %) : un cadrage ne doit pas les couper."""
    try:
        import cv2
        import numpy as np
        g = im.convert("L")
        g.thumbnail((640, 640))
        cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        cote = max(32, g.width // part)                        # un tout petit visage dans une foule ne dirige pas le cadrage
        trouves = cascade.detectMultiScale(np.asarray(g), 1.1, 7, minSize=(cote, cote))
    except Exception:  # noqa: BLE001 — jamais bloquant
        return None
    if len(trouves) == 0:
        return None
    x, y, w, h = max(trouves, key=lambda f: f[2] * f[3])
    return round((x + w / 2) / g.width * 100), round((y + h / 2) / g.height * 100), max(0, round((y - .3 * h) / g.height * 100)), min(100, round((y + 1.05 * h) / g.height * 100))


def point_auto(im) -> tuple[int, int]:
    """Repli sans modèle : zone la plus détaillée de l'image, avec une préférence pour le haut et le centre
    (là où se trouvent le plus souvent les visages)."""
    trouve = visage(im)
    if trouve:
        return trouve
    import numpy as np
    g = np.asarray(im.convert("L").resize((48, 32)), dtype=float)
    gx = np.abs(np.diff(g, axis=1, prepend=g[:, :1]))
    gy = np.abs(np.diff(g, axis=0, prepend=g[:1, :]))
    e = gx + gy
    for _ in range(2):                                   # flou léger : on cherche une zone, pas un pixel
        e = (e + np.roll(e, 1, 0) + np.roll(e, -1, 0) + np.roll(e, 1, 1) + np.roll(e, -1, 1)) / 5
    ys, xs = np.mgrid[0:32, 0:48]
    prior = np.exp(-(((xs - 23.5) / 22) ** 2 + ((ys - 11) / 12) ** 2))
    iy, ix = np.unravel_index(np.argmax(e * prior), e.shape)
    return round((ix + .5) / 48 * 100), round((iy + .5) / 32 * 100)


PROMPT_PERSONNES = ("Combien de personnes voit-on sur cette photo ? Compte toute personne reconnaissable, même de profil ou coupée "
                    "par le bord, sans compter une foule floue au loin. Réponds uniquement en JSON : {\"n\": nombre}.")


PROMPT_TEXTE = ("Un média a-t-il AJOUTÉ du texte ou un logo sur cette photo : titre, bandeau de télévision, logo de chaîne, sous-titre, infographie, "
                "capture d'écran, montage ? Ce qui se trouve vraiment dans la scène ne compte pas : enseigne, pancarte, maillot, panneau, écran filmé, "
                "ni une petite signature d'agence dans un coin. Exception : un gros mot ou une insulte lisible, dans n'importe quelle langue, compte toujours comme du texte. "
                "Seconde question : la scène est-elle dure (incendie, explosion, ruines, affrontement, arme pointée, blessé, corps) ? "
                "Réponds uniquement en JSON : {\"texte\": true ou false, \"dure\": true ou false}.")
PROMPT_ACCORD = ("Cette photo est affichée au-dessus de cette nouvelle :\n« {titre} »\n{resume}\nRéponds dans l'ordre. "
                 "« vu » : qui ou quoi la photo montre, dix mots au plus, avec le nom d'une personnalité très connue si tu la reconnais. "
                 "« lien » : dix mots au plus, le rapport entre ce qu'on voit et la nouvelle, ou « aucun ». "
                 "« accord » : la photo va-t-elle avec la nouvelle ? "
                 "Une personnalité que tu reconnais : true si la nouvelle la nomme, ou nomme le pays ou l'organisation qu'elle dirige ; sinon false, même si elle s'est exprimée sur le même sujet "
                 "(Donald Trump au-dessus d'une nouvelle sur le Bangladesh, un dirigeant allemand au-dessus d'une manifestation à Cuba : false). "
                 "Un lieu, une scène ou un objet : false seulement s'il s'agit clairement d'un autre pays ou d'un autre événement. "
                 "Une personne que tu ne reconnais pas, une simple illustration du thème, ou un doute : true. "
                 "« texte » : ")
PROMPT_PHOTOTHEQUE = ("Un site d'actualité hésite entre deux photos pour cette nouvelle : celle du journal, et cette photo d'archive, montrée dans ses deux recadrages.\n« {titre} »\n{resume}\n"
                      "La photo d'archive ne sert que si elle convient sans aucun doute. Réponds dans l'ordre. "
                      "« sujet » : de qui ou de quoi parle d'abord la nouvelle, huit mots au plus. « vu » : ce que montre la photo, huit mots au plus{legende}. "
                      "« beau » : les deux recadrages montrés l'un sous l'autre sont-ils tous deux dignes d'un grand journal ? "
                      "false si l'un coupe une tête, un visage ou le sujet, laisse le sujet collé au bord ou minuscule, ou si la photo est floue, terne, ridicule ou démodée. "
                      "« sur » : true seulement si la photo montre ce sujet principal : la personne qui agit ou parle, le lieu ou l'institution où tout se passe, ou l'objet même de la nouvelle. "
                      "false si la personne photographiée n'est que citée, si la photo ne montre que le décor ou un thème voisin, "
                      "si la nouvelle raconte un événement précis dont les lecteurs attendent l'image (accident, incendie, attaque, manifestation, match, cérémonie, découverte), ou au moindre doute. "
                      'Réponds uniquement en JSON : {{"sujet": "…", "vu": "…", "beau": true ou false, "sur": true ou false}}.')
_TEXTES: dict[str, dict] = {}       # une même photo n'est regardée qu'une fois par passage


def _interroger(chemin, consigne: str, cle: str | None, bref: bool = False) -> dict | None:
    """La réponse JSON du modèle de vision sur une photo ; None sans clé ou sans réponse (jamais bloquant). `bref` : réflexion au minimum."""
    cle = cle or os.environ.get("OPENROUTER_API_KEY")
    if not cle:
        return None
    try:
        with open(chemin, "rb") as f:
            im = _ouvrir(f.read())
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=80)
        corps = {"model": MODELE, "temperature": 0, "max_tokens": 1200, "response_format": {"type": "json_object"},
                 "messages": [{"role": "user", "content": [
                     {"type": "text", "text": consigne},
                     {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()}}]}],
                 **({"reasoning": {"effort": "minimal"}} if bref else {})}
        req = urllib.request.Request(URL_API, data=json.dumps(corps).encode(),
                                     headers={"Content-Type": "application/json", "Authorization": f"Bearer {cle}"})
        with openrouter.ouvrir(req) as r:
            rep = json.load(r)
        noter_cout(rep)
        res = json.loads(rep["choices"][0]["message"]["content"])
        return res if isinstance(res, dict) else None
    except Exception as err:  # noqa: BLE001 — jamais bloquant
        print(f"[point-focal] photo non regardée ({type(err).__name__})")
        return None


def nombre_de_personnes(chemin, cle: str | None = None) -> int | None:
    """Nombre de personnes sur une photo, demandé au modèle de vision (les visages de profil échappent à la détection
    locale). None si le modèle n'a pas pu répondre."""
    n = (_interroger(chemin, PROMPT_PERSONNES, cle) or {}).get("n")
    return int(n) if isinstance(n, (int, float)) or str(n).isdigit() else None


def _regard(chemin, cle: str | None = None) -> dict:
    """Les deux réponses du modèle sur une photo (texte ajouté, scène dure), demandées en un seul appel ; {} sans réponse."""
    empreinte = hashlib.sha1(Path(chemin).read_bytes()).hexdigest()
    if empreinte not in _TEXTES:
        _TEXTES[empreinte] = _interroger(chemin, PROMPT_TEXTE, cle) or {}
        if _TEXTES[empreinte].get("texte") is True:
            print("[point-focal] photo écartée : texte ou logo ajouté par un média")
    return _TEXTES[empreinte]


def scene_dure(chemin, cle: str | None = None) -> bool:
    """Feu, ruines, affrontement : jamais pour illustrer une nouvelle rassurante (Reel du 25 décembre 2026 : « Rassurant » sur un immeuble en feu)."""
    return _regard(chemin, cle).get("dure") is True


def texte_incruste(chemin, cle: str | None = None) -> bool:
    """Un média a posé un titre, un bandeau ou son logo sur la photo (25 décembre 2026 : une capture de France 24 est partie sur les réseaux,
    son titre derrière le nôtre). Sans réponse du modèle, la photo est acceptée."""
    return _regard(chemin, cle).get("texte") is True


def demander_au_modele(im, cle: str) -> tuple[int, int] | None:
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=80)
    corps = {"model": MODELE, "temperature": 0, "max_tokens": 1200, "response_format": {"type": "json_object"},
             "messages": [{"role": "user", "content": [
                 {"type": "text", "text": PROMPT},
                 {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()}}]}]}
    req = urllib.request.Request(URL_API, data=json.dumps(corps).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {cle}"})
    with openrouter.ouvrir(req) as r:
        rep = json.load(r)
    noter_cout(rep)
    res = json.loads(rep["choices"][0]["message"]["content"])
    return _valide(res.get("x"), res.get("y"))


def telecharger(src: str) -> bytes:
    if src.startswith(("http://", "https://")):
        req = urllib.request.Request(src, headers={"User-Agent": "Mozilla/5.0 (compatible; ScenarioBot)"})
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.read(OCTETS_MAX)
    return (ROOT / src).read_bytes()


def calculer(src: str, cle: str | None = None, lire=telecharger, demander=demander_au_modele) -> list | None:
    """[x, y, origine] pour une image, ou None si elle est illisible."""
    try:
        im = _ouvrir(lire(src))
    except Exception as err:  # noqa: BLE001 — image absente, trop lourde, format inconnu…
        print(f"[point-focal] image illisible ({type(err).__name__}) : {src[:80]}", file=sys.stderr)
        return None
    if cle:
        try:
            p = demander(im, cle)
            if p:
                return [p[0], p[1], "modele"]
        except Exception as err:  # noqa: BLE001
            print(f"[point-focal] modèle indisponible ({type(err).__name__}) : repli local", file=sys.stderr)
    try:
        p = point_auto(im)
    except Exception:  # noqa: BLE001
        return None
    return [p[0], p[1], "auto"]


def retenir(points: dict) -> None:
    """Garde les positions données par le modèle qui vient de regarder ces photos (photos_site) : il voit un visage de profil, pas le calcul local
    (Sébastien Lecornu coupé, le sac d'un soldat au milieu de la carte, 1er janvier 2027)."""
    bons = {src: [*p, "modele"] for src, (x, y) in points.items() if (p := _valide(x, y)) and p != (0, 0)}
    if bons:
        charger().update(bons)
        CACHE.write_text(json.dumps(charger(), ensure_ascii=False, indent=0, sort_keys=True) + "\n", encoding="utf-8")


def completer(sources: list[str], limite: int = 60, cle: str | None = None, **kw) -> int:
    """Calcule le point focal des images qui n'en ont pas (ou seulement un point de repli, si une clé est disponible)
    et écrit le cache. Renvoie le nombre d'images traitées."""
    if cle is None and os.environ.get("POINT_FOCAL_MODELE") == "1":      # modèle sur demande seulement (20 décembre 2026 : calcul local
        cle = os.environ.get("OPENROUTER_API_KEY")                        # gratuit par défaut, le modèle coûtait 0,15 à 0,25 $ par jour)
    memoire = charger()
    faits = 0
    for src in dict.fromkeys(sources):
        if faits >= limite:
            break
        connu = memoire.get(src)
        if connu and (connu[2:3] == ["modele"] or not cle):
            continue
        r = calculer(src, cle, **kw)
        if r:
            memoire[src] = r
            faits += 1
    if faits:
        CACHE.write_text(json.dumps(memoire, ensure_ascii=False, indent=0, sort_keys=True) + "\n", encoding="utf-8")
    return faits


CLARTE_MIN = 80              # sur 255 : sous ce niveau, même les zones les plus claires sont sombres et on ne distingue plus rien


def trop_sombre(photo: Path) -> bool:
    """Photo où l'on ne distingue presque rien. On regarde les zones claires (le dixième le plus lumineux), pas la moyenne : une scène
    de nuit avec un visage, un écran ou un feu bien visible reste acceptée (mesuré sur 30 photos publiées en décembre 2026)."""
    try:
        from PIL import Image
        with Image.open(photo) as im:
            points = sorted(im.convert("L").resize((160, 120)).tobytes())
        return points[len(points) * 9 // 10] < CLARTE_MIN
    except Exception:  # noqa: BLE001 — sans mesure, la photo reste
        return False


NETTETE_MIN = 5              # mesuré sur les photos du 26 décembre 2026 : un incendie filmé de loin donne 1, les photos nettes 10 à 400


def floue(photo: Path) -> bool:
    """Photo sans aucun contour franc (image tirée d'une vidéo, trop agrandie) : en grand, elle ferait négligé."""
    try:
        import cv2
        import numpy as np
        from PIL import Image
        with Image.open(photo) as im:
            g = np.asarray(im.convert("L").resize((max(1, round(im.width * 1350 / im.height)), 1350)))
        return cv2.Laplacian(g, cv2.CV_64F).var() < NETTETE_MIN
    except Exception:  # noqa: BLE001 — sans mesure, la photo reste
        return False


def archive_sure(chemin, titre: str, resume: str = "", legende: str = "", cle: str | None = None) -> bool | None:
    """Notre photo d'archive convient-elle sans aucun doute à cette nouvelle ? None sans réponse : on redemandera."""
    legende = f" (légende : {legende})" if legende else ""
    rep = _interroger(chemin, PROMPT_PHOTOTHEQUE.format(titre=titre, resume=resume, legende=legende), cle) or {}
    return rep["sur"] and rep.get("beau") is True if isinstance(rep.get("sur"), bool) else None


# Une personnalité dans le titre : c'est elle que l'on montre, avant le lieu (propriétaire, 1er janvier 2027 : des soldats en Guyane pour une phrase de Sébastien Lecornu).
PERSONNE = """
« personne » : la personnalité dont parle d'abord la nouvelle, parce que le titre rapporte ses mots, sa visite, sa santé, son procès, sa candidature ou son portrait. Si le titre parle surtout d'une chose que l'on peut montrer (des voitures interdites, une frappe, une loi, un pays), ou si personne n'est nommé : « aucune ».
« visage » : true si une personne seule ou nettement au centre, visage bien visible, peut être cette personne. false si l'on voit le lieu, des anonymes, des gens de dos ou un bâtiment.
"""


def personne_absente(rep: dict) -> str:
    """La personnalité du titre que la photo ne montre pas ; vide si tout va bien."""
    nom = str(rep.get("personne") or "").strip()
    return nom if rep.get("visage") is False and nom.lower() not in ("", "aucune", "rien") else ""


def accord_photo(chemin, titre: str, resume: str = "", cle: str | None = None) -> dict:
    """La photo va-t-elle avec la nouvelle, et porte-t-elle du texte ajouté ? Un seul regard pour les deux (30 décembre 2026 : Donald Trump
    illustrait une nouvelle du Bangladesh, prise à une émission de radio qui parlait des deux). Vide sans réponse.
    Réflexion au minimum (2 janvier 2027) : 22 % de moins, 23 réponses identiques sur 26 ; les réseaux gardent leur contrôle complet."""
    question = PROMPT_ACCORD.format(titre=titre, resume=resume) + PROMPT_TEXTE.split(" Seconde question")[0] + PERSONNE + \
        "« x », « y » : le centre du visage de la personne principale, à défaut le centre du sujet, en pourcentage de la largeur et de la hauteur (0 à 100)." + ' Réponds uniquement en JSON : {"vu": "…", "lien": "…", "accord": true ou false, "personne": "…", "visage": true ou false, "texte": true ou false, "x": nombre, "y": nombre}.'
    return _interroger(chemin, question, cle, bref=True) or {}
