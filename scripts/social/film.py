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
« --fiche » refait le film depuis la fiche corrigée à la main, dans le même dossier (ses photos sont à côté). Gestes et leurs verbes, décors, musiques (domaine public) : assets/social/films/decor.json."""
import argparse
import datetime as dt
import html
import json
import os
import re
import subprocess
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts" / "social"), str(ROOT / "scripts" / "edition")]
import charte  # noqa: E402
from _chromium import chromium_launch_kwargs  # noqa: E402

FILMS = ROOT / "assets" / "social" / "films"
L, H, FPS, PHOTO = 1080, 1920, 30, 1090          # la photo occupe le haut de l'écran, sur PHOTO pixels
MINIMUM, MAXIMUM, LEGENDE_MAX = 5, 6, 105
NOMBRES = {5: "cinq", 6: "six"}
DECOR = json.loads((FILMS / "decor.json").read_text(encoding="utf-8"))
GESTES = {v.lower(): n for n, g in enumerate(DECOR["gestes"]) for v in g["verbes"]}          # chaque verbe a son geste filmé
STYLE = """*{margin:0;box-sizing:border-box}body{width:1080px;height:1920px;background:transparent;color:#fff;font-family:Archivo}
.mid{position:absolute;inset:0;padding:0 70px;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;text-shadow:0 2px 40px rgba(0,0,0,.6)}
.logo{font-family:Fraunces;font-weight:700;font-size:176px;letter-spacing:.01em;line-height:1}.logo em{font-style:normal;color:#e0a040}
i{display:block;width:150px;height:3px;background:#C27C1D;margin:44px 0 40px}.pres{font-stretch:112%;font-size:60px;letter-spacing:.4em;padding-left:.4em}
.s1{font-size:82px;font-weight:700;font-stretch:88%}.s2{font-size:82px;font-weight:500;font-stretch:88%;margin-top:26px;line-height:1.12}.adr{font-size:44px;font-weight:500;margin-top:34px}
.titre{position:absolute;left:0;right:0;top:1440px;text-align:center;font-weight:700;font-stretch:84%;font-size:86px;line-height:1.1}.titre small{display:block;font-size:50px;color:#e0a040;margin-bottom:18px}
.v{position:absolute;left:72px;right:72px;top:1130px}.v small{display:block;font-size:46px;font-weight:700;color:#e0a040}
.v b{display:block;width:max-content;font-size:190px;font-weight:800;font-stretch:78%;letter-spacing:-.02em;line-height:.98;margin:10px 0 26px}.g{text-shadow:0 3px 34px rgba(0,0,0,.55),0 0 6px rgba(0,0,0,.35)}.v p{font-size:59px;font-weight:500;line-height:1.24;text-wrap:balance}"""
LOGO = '<strong class="logo">Scéna<em>rio</em></strong>'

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
PLANCHE = """Ces photos numérotées pourraient illustrer cette nouvelle dans un film très soigné : « {legende} » ({lieu}). Elles sont montrées dans le cadre exact du film.
Laquelle est la plus belle et la plus juste ? Elle doit montrer au moins un élément réel de la nouvelle (une des personnes, le lieu, l'œuvre, l'animal, l'objet ou la tradition dont on parle ; pas forcément tout à la fois : un gros plan de mains sur une pierre ancienne va très bien pour un musée qu'on restaure, une œuvre du peintre pour une nouvelle sur ce peintre), être nette et bien éclairée, sans tête ni sujet coupé, sans titre, bandeau, logo de média ni bande floutée ou brouillée ajoutés, sans violence, sans slogan, pancarte ni signe politique. Un corps qui dépasse un peu du cadre ne gêne pas si la tête est entière.
Un objet ou un lieu sans rapport, un studio de radio ou un portrait de journaliste ne conviennent pas. Ne réponds 0 que si toutes ont un de ces défauts ; une photo simple mais juste convient.
Réponds uniquement en JSON : {{"vu": "ce que montre chacune, en quelques mots", "numero": 0}}."""
ECRAN = """Voici un écran d'un film soigné, tel que le public le verra : une photo en haut, un verbe et une légende sur fond noir en bas. Cherche seulement un vrai défaut :
tête ou sujet principal coupé, photo floue ou très sombre, texte, logo de média ou bande floutée ajoutés sur la photo, slogan, pancarte ou signe politique visible, photo sans rapport avec la légende, texte coupé ou illisible, image choquante.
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
        texte = (f"Réécris seulement ces nouvelles, en corrigeant la faute signalée ; si c'est impossible, ne la rends pas.\n"
                 + "\n".join(f'- id : {i}\n  {par_id[i]["faits"]}\n  REFUSÉ : {x["verbe"]} / {x["legende"]}\n  FAUTE : {souci}' for i, (x, souci) in refus.items()))
    return [par_id[x["id"]] | x for x in sorted(bons, key=lambda x: ordre.index(x["id"]))]


# ---------------------------------------------------------------- les photos
def cadrer(im: np.ndarray, point: list, u: float) -> np.ndarray:
    """La photo dans le cadre du film, à l'avancement u (0 à 1) : un lent mouvement autour du sujet, et un zoom très doux."""
    h, l = im.shape[:2]
    k = max(PHOTO / h, L / l) * (1.03 + .07 * u)
    x = point[0] / 100 * l * k - L / 2 + (u - .5) * 200
    y = point[1] / 100 * h * k - PHOTO * .42
    x, y = min(max(x, 0), l * k - L), min(max(y, 0), h * k - PHOTO)
    return cv2.warpAffine(im, np.float32([[k, 0, -x], [0, k, -y]]), (L, PHOTO), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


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
        options.append((fichier, source, point[:2], cadrer(np.asarray(Image.open(fichier).convert("RGB")), point, .5)))
    if not options:
        return None
    planche = Image.new("RGB", (len(options) * 560 - 20, 600))
    for n, (*_, vue) in enumerate(options):
        planche.paste(Image.fromarray(vue).resize((540, 545)), (n * 560, 55))
        ImageDraw.Draw(planche).text((n * 560 + 8, 6), str(n + 1), fill="white", font_size=40)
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
def photographier(textes: dict, dossier: Path) -> dict:
    from playwright.sync_api import sync_playwright
    images = {}
    with sync_playwright() as p:
        nav = p.chromium.launch(**chromium_launch_kwargs())
        vue = nav.new_page(viewport={"width": L, "height": H})
        for nom, contenu in textes.items():
            vue.set_content(f"<style>{charte.polices()}{STYLE}</style>{contenu}")
            vue.evaluate("document.fonts.ready.then(()=>{const b=document.querySelector('.v b');if(b&&b.offsetWidth>930)b.style.fontSize=190*930/b.offsetWidth+'px'})")
            vue.screenshot(path=str(dossier / f"{nom}.png"), omit_background=True)
            k = np.asarray(Image.open(dossier / f"{nom}.png").convert("RGBA")).astype(np.uint16)
            lignes, colonnes = np.where(k[..., 3].any(1))[0], np.where(k[..., 3].any(0))[0]
            if colonnes[0] < 20 or colonnes[-1] > L - 20 or nom != "fin" and lignes[-1] > H - 200:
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


def doux(x: float) -> float:
    x = max(0, min(1, x))
    return x * x * (3 - 2 * x)


def monter(fiche: dict, sortie: Path) -> list[float]:
    """Fabrique reel.mp4 et renvoie le milieu de chaque verbe, en secondes. Un verbe par phrase musicale."""
    from typo_fr import fr
    travail, sujets = sortie / "travail", fiche["sujets"]
    semaine = dt.date.fromisoformat(fiche["jour"]).toordinal() // 7
    tour = lambda liste: liste[semaine % len(liste)]
    musique, n = tour(DECOR["musiques"]), len(sujets)
    reperes = musique["coupes"][:2 * n + 1]                    # pour chaque verbe : le geste, puis la photo ; chaque moment tombe sur une note
    gestes, photos_a, fin = reperes[:-1:2], reperes[1::2], reperes[-1] + 7
    suites = gestes[1:] + reperes[-1:]
    fiche["musique"] = musique["credit"]
    textes = {"ouv": f'<div class="mid">{LOGO}<i></i><span class="pres">présente</span></div>',
              "titre": f'<div class="titre"><small>Monde &amp; Culture</small>La semaine<br>en {NOMBRES[n]} verbes</div>',
              "fin": f'<div class="mid"><p class="s1">Rien n’est écrit à l’avance</p><p class="s2">La suite, c’est à vous<br>de l’écrire</p><i></i>{LOGO}<span class="adr">lesscenarios.fr</span></div>'}
    ech = lambda s: fr(s).replace("'", "’").replace("&", "&amp;").replace("<", "&lt;")
    ecran = lambda s, vu, cache: f'<div class="v"><small style="{vu}">{ech(s["lieu"])}</small><b style="{cache}">{ech(s["verbe"])}</b><p style="{vu}">{ech(s["legende"])}</p></div>'
    for i, s in enumerate(sujets):          # le verbe reste en place quand le geste laisse place à la photo ; pays et légende n'arrivent qu'avec elle
        textes |= {f"g{i}": ecran(s, "visibility:hidden", "").replace('"v"', '"v g"'), f"v{i}": ecran(s, "", "visibility:hidden")}
    images = photographier(textes, travail)
    moments = [("ouv", .4, 3.4, .7), ("titre", 4.2, gestes[0] - .3, .6)] + [(f"g{i}", gestes[i] + .05, suites[i] - .1, .25) for i in range(n)]
    moments += [(f"v{i}", photos_a[i] + .1, suites[i] - .1, .3) for i in range(n)] + [("fin", suites[-1] + .3, fin - .5, .8)]
    photos = [np.asarray(Image.open(sortie / s["photo"]).convert("RGB")) for s in sujets]
    clips = [(tour(DECOR["debut"]), 3.5, 6.6), (tour(DECOR["titre"]), 6.3, gestes[0] + .3), (tour(DECOR["fin"]), suites[-1] - .3, fin)]
    clips += [(DECOR["gestes"][GESTES[s["verbe"].lower()]], gestes[i] - .15, photos_a[i] + .3) for i, s in enumerate(sujets)]
    with ThreadPoolExecutor(6) as fils:
        videos = list(fils.map(lambda c: telecharger(c[0]["video"], travail), clips))

    def ouvrir(video: Path, c: dict, nombre: int):
        lent = "minterpolate=fps=30:mi_mode=blend," if c["vitesse"] < .5 else ""
        filtre = f"setpts=(PTS-STARTPTS)/{c['vitesse']},{lent}fps={FPS},scale={L}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={L}:{H},eq=contrast=1.05:saturation=1.06"
        return subprocess.Popen(["ffmpeg", "-v", "0", "-ss", str(c["debut"]), "-i", str(video), "-an", "-vf", filtre, "-frames:v", str(nombre), "-pix_fmt", "rgb24", "-f", "rawvideo", "-"],
                                stdout=subprocess.PIPE, bufsize=L * H * 3)
    lecteurs, dernieres = {}, {}
    film = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{L}x{H}", "-r", str(FPS), "-i", "-", "-i", str(FILMS / musique["fichier"]),
                             "-t", str(fin), "-af", "afade=t=in:d=0.8,acompressor=threshold=-26dB:ratio=2:attack=80:release=900:makeup=4,loudnorm=I=-15:TP=-1.5:LRA=14,"
                             f"afade=t=out:st={fin - 3.2}:d=3.2", "-ar", "48000", "-c:a", "aac", "-b:a", "192k", "-c:v", "libx264", "-preset", "fast", "-crf", "20",
                             "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(sortie / "reel.mp4")], stdin=subprocess.PIPE)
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
                vue, part = dernieres[j], doux((t - a) / (.35 if j else 1))
                if j < 2:                            # les deux premiers plans restent entre deux bandes noires
                    vue = vue.copy()
                    vue[:560] = vue[1360:] = 0
                im = (im * (1 - part) + vue * part).astype(np.uint8)
        for i in range(n):
            a, z = photos_a[i] - .15, suites[i] + .2
            if a <= t < z:
                part, suite = doux((t - a) / .4), np.zeros_like(im)
                suite[:PHOTO] = cadrer(photos[i], sujets[i]["point"], (t - a) / (z - a))
                im = (im * (1 - part) + suite * part).astype(np.uint8)
        for nom, a, z, fondu in moments:
            if a <= t < z:
                part = int(256 * doux(min((t - a) / fondu, (z - t) / fondu)))
                y0, y1, couleur, alpha = images[nom]
                im = (im * (1 - .42 * part / 256)).astype(np.uint8) if nom == "fin" else im.copy()
                alpha = alpha * part // 256
                im[y0:y1] = ((im[y0:y1].astype(np.uint16) * (255 - alpha) + couleur * alpha) // 255).astype(np.uint8)
        if fin - t < .6:
            im = (im * doux((fin - t) / .6)).astype(np.uint8)
        film.stdin.write(im.tobytes())
    film.stdin.close()
    if film.wait():
        raise SystemExit("Le montage a échoué.")
    return [(photos_a[i] + suites[i]) / 2 for i in range(n)]


# ---------------------------------------------------------------- le contrôle du film fini
def regarder(sortie: Path, milieux: list[float], sujets: list[dict]) -> list[int]:
    """Chaque écran du film fini, vu une dernière fois. Renvoie les numéros des écrans à retirer ; sans réponse, l'écran est retiré."""
    import point_focal

    def voir(i: int) -> str:
        image = sortie / "travail" / f"ecran{i}.jpg"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{milieux[i]:.2f}", "-i", str(sortie / "reel.mp4"), "-frames:v", "1", "-vf", "scale=720:-1", str(image)], check=True)
        rep = point_focal._interroger(image, ECRAN, None)
        return "sans réponse" if rep is None else str(rep.get("defaut") or "")
    with ThreadPoolExecutor(4) as fils:
        defauts = list(fils.map(voir, range(len(milieux))))
    for s, d in zip(sujets, defauts):
        if d:
            print(f"[film] écran retiré : {s['verbe']} : {d[:200]}")
    return [i for i, d in enumerate(defauts) if d]


def mesurer(film: Path) -> str:
    """Durée, image et son du fichier, mesurés. Vide : tout va bien."""
    infos = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(film), "-af", "volumedetect", "-vf", "blackdetect=d=1.5:pix_th=0.06", "-f", "null", "-"], capture_output=True, text=True).stderr
    h, m, s = map(float, re.search(r"Duration: (\d+):(\d+):([\d.]+)", infos).groups())
    volume, noir = float(re.search(r"mean_volume: (-?[\d.]+)", infos)[1]), [float(x) for x in re.findall(r"black_start:([\d.]+)", infos)]
    if not 35 <= h * 3600 + m * 60 + s <= 62:
        return "durée anormale"
    if not -26 <= volume <= -10:
        return f"son anormal ({volume} dB)"
    return "écran noir au milieu du film" if any(4 < x < h * 3600 + m * 60 + s - 3 for x in noir) else ""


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
        milieux = monter(fiche, o.sortie)
        (o.sortie / "fiche.json").write_text(json.dumps(fiche | {"sujets": reserve}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        mauvais = regarder(o.sortie, milieux, fiche["sujets"])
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
