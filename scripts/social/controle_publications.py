#!/usr/bin/env python3
"""Double contrôle des publications, indépendant de leur fabrication (demande du propriétaire, 24 décembre 2026).

Ce programme ne réutilise aucune fonction qui fabrique ou envoie les publications : il part du résultat, comme un relecteur extérieur.

Contrôle 1, des règles fixes (gratuit), sur ce que Buffer contient réellement :
  sujet en double sur un même réseau, publication refusée ou en retard, texte vide ou abîmé, émoji, rendez-vous du soir absent,
  image absente, au mauvais format ou presque vide.
Contrôle 2, un modèle regarde chaque image finie (Gemini, une seule fois par image) :
  logo ou bannière à la place d'une photo, photo sans rapport avec le titre, texte coupé ou illisible, image choquante.
  Un problème n'est retenu que si une seconde lecture, sans connaître la première, le confirme.

Suites : un doublon certain, pas encore parti, est retiré de Buffer ; tout le reste est signalé, la décision reste humaine.
Bilan : data/controle-publications.json. Alerte : le fichier /tmp/controle.md, transformé en « issue » par controle-publications.yml.

Variables : BUFFER_API_KEY, OPENROUTER_API_KEY. Usage : python3 scripts/social/controle_publications.py
"""
import base64
import datetime as dt
import hashlib
import io
import json
import os
import re
import sys
import unicodedata
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
BILAN = ROOT / "data" / "controle-publications.json"
ALERTE = Path("/tmp/controle.md")
A_RETIRER = Path("/tmp/controle-retirer.txt")
PARIS = ZoneInfo("Europe/Paris")
MODELE = os.environ.get("OPENROUTER_MODEL_CONTROLE", "google/gemini-3.7-flash")
IMAGES_PAR_PASSAGE = 30
JOURS_COMPARES = 3
METEO = "la météo de l’actu"
EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF]")
ABIME = re.compile(r"\b(None|null|undefined|NaN)\b|\{\{|\}\}|\{[a-z_]+\}|&(amp|nbsp|#\d+);|</?[a-z]+>|\ufffd")
VIDES = set("avec dans pour plus sans sous leur leurs cette entre apres avant contre selon elle elles nous vous sont etre fait depuis deux trois".split())
QUESTION = """Voici une image prête à être publiée par un média, avec le ou les titres qu'elle doit illustrer :
{titres}

Tu es le relecteur final. Signale seulement un défaut net, visible par n'importe quel lecteur :
- "logo" : un logo, une bannière publicitaire ou un visuel de site à la place de la photo d'une nouvelle (le logo « Scénario » est normal) ;
- "hors_sujet" : une photo qui contredit clairement son titre (une photo d'ambiance ou d'archive en rapport avec le sujet est normale) ;
- "texte" : un mot coupé, un texte qui déborde, se chevauche ou ne se lit pas ;
- "choquante" : un corps, du sang, une personne humiliée ;
- "vide" : un emplacement de photo vide ou cassé.
Une nouvelle sans photo, un simple graphique ou une date récente ne sont pas des défauts. N'identifie personne d'après son visage.
Réponds en JSON : {{"defauts": [{{"type": "...", "titre": "le titre concerné", "detail": "ce que tu vois, en une phrase"}}]}}. Liste vide si tout va bien."""


def mots(texte: str) -> set[str]:
    plat = unicodedata.normalize("NFD", texte.lower()).encode("ascii", "ignore").decode()
    return {m.rstrip("s") for m in re.findall(r"[a-z0-9]{4,}", plat)} - VIDES


def est_meteo(p: dict) -> bool:
    """La météo du soir : son texte s'ouvre sur les nouvelles, son nom vient à la ligne suivante."""
    return any(l.strip().lower().startswith(METEO) for l in (p.get("text") or "").split("\n"))


def est_scenario(guid: str) -> bool:
    """Le scénario du jour est le rendez-vous quotidien : il part toujours, même si une actualité du même sujet est passée la veille
    (27 décembre 2026 : celui du Tchad avait été retiré des trois réseaux). L'inverse reste un doublon : une actualité qui le répète."""
    return re.search(r"-scenario-du-jour\b", guid) is not None


def est_edition(p: dict) -> bool:
    """Le scénario du jour part à 9 h : seul dans la matinée, il ne vaut pas une nouvelle."""
    local = heure(p).astimezone(PARIS)
    return (local.hour, local.minute) == (9, 0)


def titre(p: dict) -> str:
    return (p.get("text") or "").split("\n")[0].strip()


def meme_sujet(a: str, b: str) -> bool:
    """Deux titres qui racontent la même chose : au moins quatre mots forts en commun, et les six dixièmes du plus court."""
    x, y = mots(a), mots(b)
    communs = len(x & y)
    return communs >= 4 and communs / min(len(x), len(y)) >= 0.6


def heure(p: dict) -> dt.datetime:
    return dt.datetime.fromisoformat((p.get("dueAt") or p.get("sentAt") or "1970-01-01T00:00:00Z").replace("Z", "+00:00"))


def lire_buffer(cle: str, maintenant: dt.datetime) -> list[dict]:
    def demander(requete, variables=None):
        r = urllib.request.Request("https://api.buffer.com", data=json.dumps({"query": requete, "variables": variables or {}}).encode(),
                                   headers={"Authorization": f"Bearer {cle}", "Content-Type": "application/json", "User-Agent": "ControleBot/1.0"})
        with urllib.request.urlopen(r, timeout=60) as f:
            rep = json.load(f)
        if rep.get("errors"):
            raise RuntimeError(rep["errors"][0].get("message", "erreur Buffer"))
        return rep["data"]
    org = demander("query { account { organizations { id } } }")["account"]["organizations"][0]["id"]
    minuit = maintenant.astimezone(PARIS).replace(hour=0, minute=0, second=0, microsecond=0)
    def lire(debut, jours):
        iso = [(debut + dt.timedelta(days=k)).astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") for k in (0, jours)]
        rep = demander("query P($input: PostsInput!) { posts(first: 100, input: $input) { edges { node { id channelService status dueAt sentAt text "
                       "error { message } } } } }", {"input": {"organizationId": org, "filter": {"dueAt": {"start": iso[0], "end": iso[1]}}}})
        return [x["node"] for x in rep["posts"]["edges"] or []]
    posts = lire(minuit - dt.timedelta(days=JOURS_COMPARES - 1), JOURS_COMPARES)      # un seul appel : chacun compte dans le quota de Buffer
    if len(posts) < 100:
        return posts
    return [p for n in range(JOURS_COMPARES) for p in lire(minuit - dt.timedelta(days=n), 1)]      # cent publications au plus par réponse


def doublons(posts: list[dict]) -> list[tuple[dict, dict]]:
    """(la première, la répétition) pour chaque réseau. La météo du jour a deux formes prévues, la vidéo et le carrousel : ce n'est pas un doublon."""
    paires = []
    for reseau in sorted({p["channelService"] for p in posts}):
        vus = []
        for p in sorted((p for p in posts if p["channelService"] == reseau and titre(p)), key=heure):
            if est_meteo(p):
                continue
            avant = next((v for v in vus if meme_sujet(titre(v), titre(p))), None)
            if avant:
                paires.append((avant, p))
            else:
                vus.append(p)
    return paires


def regles(posts: list[dict], maintenant: dt.datetime) -> list[str]:
    local = maintenant.astimezone(PARIS)
    jour = [p for p in posts if heure(p).astimezone(PARIS).date() == local.date()]
    soucis = []
    for p in jour:
        ou = f"{p['channelService']}, {heure(p).astimezone(PARIS):%H h %M}, « {titre(p)[:70]} »"
        if (p.get("error") or {}).get("message"):
            soucis.append(f"Refusée par le réseau : {ou} ({p['error']['message'][:120]})")
        elif p["status"] != "sent" and maintenant - heure(p) > dt.timedelta(minutes=20):
            soucis.append(f"Pas partie à l'heure : {ou}")
        if len(titre(p)) < 12:
            soucis.append(f"Texte vide ou trop court : {ou}")
        if ABIME.search(p.get("text") or ""):
            soucis.append(f"Texte abîmé (« {ABIME.search(p['text']).group(0)} ») : {ou}")
        if p["status"] != "sent" and EMOJI.search(p.get("text") or ""):          # déjà partie : trop tard pour corriger
            soucis.append(f"Émoji dans le texte : {ou}")
    if 12 <= local.hour < 19 and not any(p["channelService"] == "threads" and heure(p).astimezone(PARIS).hour < 12 and not est_edition(p) for p in jour):
        soucis.append("Aucune nouvelle sur Threads ce matin, à part le scénario")      # 29 décembre 2026 : une panne à 7 h était passée inaperçue
    if local.hour * 60 + local.minute >= 19 * 60 and jour:       # à 19 h, le rendez-vous du soir doit être programmé (sauf le dimanche : carrousel de la semaine)
        meteo = {p["channelService"] for p in jour if est_meteo(p)}
        attendus = {"facebook", "instagram", "threads"} if local.weekday() != 6 else set()
        soucis += [f"La météo de l'actu n'est pas programmée ce soir sur {r}" for r in sorted(attendus - meteo)]
    return soucis


def sans_decryptage(maintenant: dt.datetime) -> list[str]:
    """Après le passage de 18 h : un jour sans décryptage est signalé, avec sa raison (demande du propriétaire, 30 décembre 2026)."""
    local = maintenant.astimezone(PARIS)
    if local.hour < 18:
        return []
    try:
        sys.path.insert(0, str(ROOT / "scripts" / "edition"))
        import decryptage
        raison = decryptage.absence(local.date().isoformat())
    except Exception as err:  # noqa: BLE001 — un contrôle muet est un problème en soi
        raison = f"contrôle impossible, {type(err).__name__}"
    return [f"Pas de décryptage aujourd'hui : {raison}"] if raison else []


def images_du_jour(jour: str) -> list[tuple[Path, list[str]]]:
    """Les images finies du jour et les titres qu'elles portent."""
    lire = lambda f: json.loads((ROOT / f).read_text(encoding="utf-8")) if (ROOT / f).exists() else {}
    envois = lire("data/buffer.json").get("envois", {})
    retirees = {g.removeprefix("reseaux-") for g, f in envois.items() if set(f["reseaux"].values()) == {"retirée"}}
    liste = [(ROOT / "assets/social/actualite" / nom, [f.get("titre", "")]) for nom, f in lire("data/reseaux.json").items()
             if f.get("jour") == jour and nom not in retirees and not str(f.get("id", "")).startswith(("meteo-", "carrousel"))]
    meteo = lire("data/meteo-pub.json")
    if meteo.get("date") == jour:
        liste += [(ROOT / "assets/social/meteo" / f"{jour}-{n}.jpg", meteo.get("titres", [])) for n in range(1, meteo.get("images", 0) + 1)]
    return liste


def image_saine(chemin: Path) -> str | None:
    from PIL import Image, ImageStat
    if not chemin.exists():
        return "image absente"
    try:
        im = Image.open(chemin).convert("RGB")
    except Exception:  # noqa: BLE001
        return "image illisible"
    if im.width < 1080 or not 0.74 <= im.width / im.height <= 1.92:              # formats acceptés par Instagram : 4/5 à 1,91
        return f"format {im.width} x {im.height}"
    return "image presque vide" if max(ImageStat.Stat(im).stddev) < 8 else None


def regarder(chemin: Path, titres: list[str], cle: str) -> list[dict] | None:
    """Les défauts vus par le modèle, None s'il n'a pas répondu."""
    from PIL import Image
    im = Image.open(chemin).convert("RGB")
    im.thumbnail((900, 1130))
    tampon = io.BytesIO()
    im.save(tampon, "JPEG", quality=82)
    corps = {"model": MODELE, "temperature": 0, "max_tokens": 900, "response_format": {"type": "json_object"}, "messages": [{"role": "user", "content": [
        {"type": "text", "text": QUESTION.format(titres="\n".join(f"- {t}" for t in titres))},
        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(tampon.getvalue()).decode()}}]}]}
    try:
        r = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", data=json.dumps(corps).encode(),
                                   headers={"Content-Type": "application/json", "Authorization": f"Bearer {cle}"})
        sys.path.insert(0, str(ROOT / "scripts" / "edition"))
        import openrouter
        with openrouter.ouvrir(r) as f:
            rep = json.load(f)
        print(f"[openrouter] appel — modèle {MODELE} · coût ≈ {(rep.get('usage') or {}).get('cost', '?')} $")
        return [d for d in json.loads(rep["choices"][0]["message"]["content"])["defauts"] if d.get("type") in ("logo", "hors_sujet", "texte", "choquante", "vide")]
    except Exception as err:  # noqa: BLE001
        print(f"  {chemin.name} : non relue ({type(err).__name__})")
        return None


def relire_images(jour: str, bilan: dict, cle: str, voir=regarder) -> list[str]:
    soucis, a_voir = [], []
    relues = bilan.setdefault("images", {})
    for chemin, titres in images_du_jour(jour):
        defaut = image_saine(chemin)
        if defaut:
            soucis.append(f"Image {chemin.name} : {defaut}")
            continue
        empreinte = hashlib.sha256(chemin.read_bytes()).hexdigest()[:16]
        if cle and relues.get(chemin.name, {}).get("empreinte") != empreinte:
            a_voir.append((chemin, titres, empreinte))
    a_voir = a_voir[:IMAGES_PAR_PASSAGE]

    def deux_lectures(x):
        premier = voir(x[0], x[1], cle)
        return premier, voir(x[0], x[1], cle) if premier else []
    with ThreadPoolExecutor(5) as groupe:
        lectures = list(groupe.map(deux_lectures, a_voir))
    faites, muettes = len(a_voir), 0
    for (chemin, _, empreinte), (premier, second) in zip(a_voir, lectures):
        if premier is None or second is None:
            muettes += 1
            continue
        confirmes = [d for d in premier if d["type"] in {s["type"] for s in second}]
        relues[chemin.name] = {"empreinte": empreinte, "jour": jour, "defauts": [d["type"] for d in confirmes]}
        soucis += [f"Image {chemin.name}, {d['type'].replace('_', ' ')} : {str(d.get('detail', ''))[:180]}" for d in confirmes]
    print(f"Images : {faites} relue(s), {muettes} sans réponse")
    if muettes and muettes == faites and faites > 2:
        soucis.append("La relecture des images ne répond plus (OpenRouter)")
    return soucis


def main() -> int:
    maintenant = dt.datetime.now(dt.timezone.utc)
    jour = maintenant.astimezone(PARIS).date().isoformat()
    bilan = json.loads(BILAN.read_text(encoding="utf-8")) if BILAN.exists() else {}
    avant = json.dumps(bilan, sort_keys=True)
    bilan = {k: ({n: v for n, v in d.items() if v["jour"] >= (maintenant - dt.timedelta(days=4)).date().isoformat()} if isinstance(d, dict) else d)
             for k, d in bilan.items()}
    soucis, retraits = [], []
    try:
        posts = lire_buffer(os.environ["BUFFER_API_KEY"].strip(), maintenant)
        soucis += regles(posts, maintenant)
        etat = json.loads((ROOT / "data/buffer.json").read_text(encoding="utf-8"))
        envois, republiees = etat.get("envois", {}), set(etat.get("republiees", []))
        guid_de = {i: g for g, f in envois.items() for i in f["reseaux"].values()}
        for premiere, copie in doublons(posts):
            if est_scenario(guid_de.get(copie["id"], "")) or "-decryptage-" in guid_de.get(copie["id"], "") or guid_de.get(copie["id"]) in republiees:
                continue          # « republiees » : renvoyée à la demande du propriétaire, qui a supprimé la première (Buffer la croit toujours en ligne)
            ligne = f"Doublon sur {copie['channelService']} : « {titre(copie)[:70]} » répète « {titre(premiere)[:70]} »"
            guid = guid_de.get(copie["id"])
            if copie["status"] != "sent" and guid and heure(copie) - maintenant > dt.timedelta(minutes=10) and guid not in bilan.get("retraits", {}):
                bilan.setdefault("retraits", {})[guid] = {"jour": jour}          # demandé une seule fois : jamais de boucle
                retraits.append(guid)
                ligne += ". Retrait demandé."
            soucis.append(ligne)
        print(f"Buffer : {len(posts)} publication(s) relue(s)")
    except Exception as err:  # noqa: BLE001 — un contrôle muet est un problème en soi
        soucis.append(f"Buffer n'a pas pu être relu ({type(err).__name__})")
    soucis += sans_decryptage(maintenant)
    soucis += relire_images(jour, bilan, os.environ.get("OPENROUTER_API_KEY", "").strip())

    connus = bilan.setdefault("signales", {})
    nouveaux = [s for s in dict.fromkeys(soucis) if s not in connus]
    connus.update({s: {"jour": jour} for s in nouveaux})
    for s in dict.fromkeys(soucis):
        print(("NOUVEAU  " if s in nouveaux else "déjà dit ") + s)
    if not soucis:
        print("Rien à signaler.")
    if nouveaux:
        ALERTE.write_text("\n".join(f"- {s}" for s in nouveaux) + "\n", encoding="utf-8")
    if retraits:
        A_RETIRER.write_text(" ".join(retraits), encoding="utf-8")
    if json.dumps(bilan, sort_keys=True) != avant:
        BILAN.write_text(json.dumps(bilan, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
