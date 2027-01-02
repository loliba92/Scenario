#!/usr/bin/env python3
"""Envoi direct des publications vers Buffer (Facebook, Threads, Instagram), sans passer par Make.

Il lit feed-reseaux.xml (la même file d'attente que Make), programme chaque entrée nouvelle à la prochaine heure de
publication libre de la journée, et note ce qui est parti dans data/buffer.json. Les images partent en fichiers : rien
n'attend la mise en ligne du site.

data/buffer.json : « actif » (faux par défaut : tant que Make publie, on n'envoie rien, seule la clé est vérifiée),
« depuis » (on n'envoie que les entrées arrivées après), « envois » (par entrée et par réseau).

Variable d'environnement : BUFFER_API_KEY. Jamais bloquant pour le reste du site.

Usage : python3 scripts/social/envoi_buffer.py
        python3 scripts/social/envoi_buffer.py [--retirer "guid…"] [--remplacer "guid…"]
    python3 scripts/social/envoi_buffer.py --reel <dossier> [--heure 19:30]    (vidéo de generate_meteo_reel.py)
"""
import argparse
import base64
import datetime as dt
import email.utils
import json
import os
import re
import sys
import tempfile
import time
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from zoneinfo import ZoneInfo
from typo_fr import fr  # noqa: E402  (même dossier)

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "edition"))
FLUX = ROOT / "feed-reseaux.xml"
ETAT = ROOT / "data" / "buffer.json"
FICHES = ROOT / "data" / "reseaux.json"
EDITION = "Scénario du jour"
DECRYPTAGE = "Décryptage"
ANNONCE = "Nouveauté"
CARROUSEL = ROOT / "carrousel.json"
SITE = "https://lesscenarios.fr/"
PARIS = ZoneInfo("Europe/Paris")
VITRINE = [(11, 15), (17, 30)]      # Instagram et Facebook : une actualité à chacune de ces heures (programme allégé, accord du propriétaire, 1er janvier 2027 ; quatre depuis le 27 décembre)
AVANCE = {(11, 15): dt.timedelta(hours=5), (17, 30): dt.timedelta(hours=3)}      # choisie au passage de 7 h pour la fin de matinée, de 15 h pour la fin d'après-midi
RETARD = dt.timedelta(hours=2)                   # rien de choisi à temps : le passage suivant la rattrape, à la prochaine heure libre (26 décembre 2026)
ATTENTE_MAX = 10                                 # offre gratuite de Buffer : dix publications en attente par réseau
QUOTA_BAS = 300                                  # et 3 000 appels sur trente jours : alerte quand il en reste moins
STORIES = [(10, 10), (14, 10), (16, 40), (20, 40)]      # stories de Facebook et d'Instagram (demandes du propriétaire, 27 décembre 2026) : le scénario, puis des actualités que la page n'a pas montrées
AVANCE_STORY = dt.timedelta(hours=3, minutes=15)        # choisie au passage qui précède
HEURES = [(9, 0), (10, 0), (11, 0), (12, 0), (13, 0), (14, 0), (15, 0), (15, 30), (16, 0), (17, 0), (18, 0), (19, 7), (20, 0),
          (21, 0), (22, 0)]      # édition, 11 actualités, météo et décryptage doivent tenir
DEMI_HEURES = [(h, 30) for h in range(9, 23) if (h, 30) not in HEURES + VITRINE and h != 19]      # Threads seul (19 h 30 : le Reel)
HEURE_EDITION = [(9, 0)]                                 # le scénario du jour, sur les trois réseaux (demande du propriétaire, 25 décembre 2026 ; midi la veille)
HEURES_DECRYPTAGE = [(11, 0), (17, 30)]           # les deux rendez-vous du décryptage (propriétaire, 31 décembre 2026) : il prend la place de la nouvelle de 11 h 15 ou de 17 h 30, sans s'y ajouter
MARGE = dt.timedelta(minutes=5)
RESEAUX = ("facebook", "threads", "instagram")
METADONNEES = {"facebook": {"facebook": {"type": "post"}}, "instagram": {"instagram": {"type": "post", "shouldShareToFeed": True}}}
RESEAUX_STORY = ("facebook", "instagram")
METADONNEES_STORY = {"facebook": {"facebook": {"type": "story"}}, "instagram": {"instagram": {"type": "story", "shouldShareToFeed": False}}}
RESEAUX_REEL = ("facebook", "instagram")
METADONNEES_REEL = {"facebook": {"facebook": {"type": "reel"}}, "instagram": {"instagram": {"type": "reel", "shouldShareToFeed": True}}}
LIMITES = {"facebook": 5000, "threads": 500, "instagram": 2200}
MUTATION = ("mutation C($input: CreatePostInput!) { createPost(input: $input) { __typename "
            "... on PostActionSuccess { post { id } } ... on MutationError { message } } }")

LECTURE = ("query P($input: PostsInput!) { posts(first: 100, input: $input) { edges { node { channelId channelService status dueAt sentAt "
           "schedulingType notificationStatus externalLink text error { message rawError } } } } }")


def entrees(xml: str) -> list[dict]:
    """Les entrées du flux, de la plus ancienne à la plus récente."""
    liste = []
    for item in ET.fromstring(xml).iter("item"):
        lire = lambda nom: (item.findtext(nom) or "").strip()
        image = item.find("enclosure")
        liste.append({"guid": lire("guid"), "titre": lire("title"), "lien": lire("link"), "texte": lire("description"),
                      "categorie": lire("category"), "quand": email.utils.parsedate_to_datetime(lire("pubDate")),
                      "image": image.get("url") if image is not None else ""})
    return sorted(liste, key=lambda e: e["quand"])


def couper(texte: str, maxi: int) -> str:
    if len(texte) <= maxi:
        return texte
    court = texte[:maxi - 1]
    point = court.rfind(". ")
    return court[:point + 1] if point > maxi // 2 else court[:court.rfind(" ")].rstrip(",;:") + "…"


# Ce que le lecteur trouvera en cliquant (propriétaire, 1er janvier 2027 : « donner envie d'aller sur le site et Spotify »).
INVITATIONS = {"/decryptages/": "Tout comprendre dans notre décryptage", "/archives/": "Nos trois scénarios expliqués", "spotify.com": "Écoutez l'épisode du jour, c'est gratuit",
               "climat.html": "Toutes les notes du jour", "actualite.html": "Les détails et les sources"}


def invitation(e: dict, chrono: bool = False) -> str:
    """Une raison de cliquer, puis le lien de la page dont on parle. `chrono` : une seule carte a été envoyée (Facebook), la suite se lit en « 30 secondes chrono »."""
    page = ROOT / e["lien"].removeprefix(SITE)
    if chrono and e["categorie"] in (DECRYPTAGE, EDITION) and page.is_file() and 'id="chrono"' in page.read_text(encoding="utf-8"):
        return f"À lire en 30 secondes chrono\u00a0: {e['lien']}#30-secondes"
    return f"{next((fr(x) for k, x in INVITATIONS.items() if k in e['lien']), 'La suite à lire ici')}\u00a0: {e['lien']}"


def message(e: dict, reseau: str, credit: str = "", suite: str = "", carrousel: bool = False) -> str:
    """Le texte de la publication. `suite` : la liste des nouvelles de la météo, sur Instagram et Facebook (trop longue pour Threads). Le crédit des photos n'est jamais sur l'image : il ferme le texte, sur sa propre ligne."""
    fin = "Lien en bio pour tout lire sur lesscenarios.fr" if reseau == "instagram" else invitation(e)          # Instagram ne rend pas les adresses cliquables
    if credit:
        fin += "\n\n" + couper(f"Photos\u00a0: {credit}", 160 if reseau == "threads" else 600)
    # La météo du soir ouvre sur ses nouvelles : son titre est déjà dans le texte, on ne l'écrit pas deux fois.
    corps = fr(e["texte"] if f"\n{e['titre']}\u00a0:" in f"\n{e['texte']}" else f"{e['titre']}\n\n{e['texte']}".strip())
    if reseau == "threads" and e["categorie"] == EDITION:          # une réponse en un mot, à donner sur place (accord du propriétaire, 2 janvier 2027)
        corps = re.sub(r"Et vous, que répondez-vous\s\?", "Et vous, oui ou non\u00a0? Donnez votre pronostic en commentaire.", corps)
    if suite and reseau != "threads":
        corps += "\n\n" + fr(suite)
    if e["categorie"] == EDITION and len(corps) + len(fin) + 2 > LIMITES[reseau]:        # Threads : les trois suites se lisent sur les images
        corps = "\n\n".join(p for p in corps.split("\n\n") if not p.startswith(("Trois suites possibles", "Les trois suites possibles")))
    if carrousel and reseau == "facebook":            # une seule carte y part : le lien d'abord, sinon Facebook le cache derrière « plus »
        return "\n\n".join(x for x in (invitation(e, chrono=True), couper(corps, 4000), fin.removeprefix(invitation(e)).strip()) if x)
    return f"{couper(corps, LIMITES[reseau] - len(fin) - 2)}\n\n{fin}"


def image_story(source: Path) -> Path:
    """L'image déjà faite, posée entière au milieu d'un écran de téléphone (1080 x 1920) : les boutons de Facebook, en haut et en bas, ne couvrent
    rien. Le fond est la même photo, floue et sombre. Aucune nouvelle image à fabriquer ni à garder dans le dépôt."""
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps
    im = Image.open(source).convert("RGB")
    haut = im.crop((0, 0, im.width, im.height // 2))                     # la moitié du bas ne porte que du texte sur du noir
    fond = ImageEnhance.Brightness(ImageOps.fit(haut, (1080, 1920)).filter(ImageFilter.GaussianBlur(60))).enhance(.45)
    carte = ImageOps.contain(im, (972, 1300))
    masque = Image.new("L", (carte.width * 2, carte.height * 2), 0)
    ImageDraw.Draw(masque).rounded_rectangle((0, 0, masque.width - 1, masque.height - 1), 56, fill=255)
    fond.paste(carte, ((1080 - carte.width) // 2, (1920 - carte.height) // 2), masque.resize(carte.size))
    sortie = Path(tempfile.gettempdir()) / f"story-{source.stem}.jpg"
    fond.save(sortie, quality=90)
    return sortie


def images(e: dict) -> list[Path]:
    """Les fichiers à joindre : ceux du carrousel pour cette rubrique, sinon l'image de l'entrée."""
    urls = [e["image"]]
    if e.get("story"):
        source = ROOT / e["image"].removeprefix(SITE)
        return [image_story(source)] if source.is_file() else []
    if e["categorie"] == "Carrousel":
        car = json.loads(CARROUSEL.read_text(encoding="utf-8"))
        if car.get("date") != e["quand"].astimezone(PARIS).date().isoformat():
            return []
        urls = [f["image_url"] for f in car["files"]][:10]
    fichiers = [ROOT / u.removeprefix(SITE) for u in urls if u.startswith(SITE)]
    if e["categorie"] in (EDITION, DECRYPTAGE, ANNONCE) and fichiers:          # la suite du carrousel : même nom, « -2 » à « -5 »
        fichiers += [f for f in (fichiers[0].with_name(f"{fichiers[0].stem}-{n}.jpg") for n in range(2, 6)) if f.is_file()]
        return fichiers if fichiers[0].is_file() else []
    return fichiers if fichiers and len(fichiers) == len(urls) and all(f.is_file() for f in fichiers) else []


def reseaux_de(fiche: dict, jour: dt.date) -> tuple[str, ...]:
    """Les réseaux où va une entrée. Threads reçoit tout ; Instagram et Facebook, quatre publications par jour : le scénario à 9 h,
    deux actualités (`vitrine`) ou décryptages, et le Reel du soir (accord du propriétaire, 1er janvier 2027). Une annonce ou l'article Décryptage du jour s'y ajoute (26 décembre 2026)."""
    meteo = str(fiche.get("id", "")).startswith("meteo-")
    if fiche.get("reseaux"):                        # Décryptage : seulement les réseaux où le sujet n'est pas encore passé
        return tuple(r for r in RESEAUX if r in fiche["reseaux"])
    if "rang" in fiche or meteo:                    # la météo passe en vidéo sur Instagram et Facebook, chaque soir
        return ("threads",)
    return RESEAUX


def heure_threads(maintenant: dt.datetime, envois: dict) -> str | None:
    """Pour Threads seul : la première heure libre à une heure au moins des autres publications ; à défaut, la première heure libre
    (« il ne faut pas lasser », 25 décembre 2026). 19 h 07 reste réservée à la météo, 11 h au décryptage."""
    prises = {f["quand"] for f in envois.values() if "threads" in f["reseaux"]}
    instants = [dt.datetime.fromisoformat(q.replace("Z", "+00:00")) for q in prises]
    libres = sorted(h for h in HEURES + DEMI_HEURES if h != (19, 7) and h not in HEURES_DECRYPTAGE)
    local = maintenant.astimezone(PARIS)
    loin = [(h, m) for h, m in libres if all(abs(local.replace(hour=h, minute=m, second=0, microsecond=0) - i) >= dt.timedelta(hours=1) for i in instants)]
    return prochaine_heure(maintenant, prises, loin) or prochaine_heure(maintenant, prises, libres)


def heure_decryptage(maintenant: dt.datetime, envois: dict) -> str | None:
    """Le prochain rendez-vous du décryptage où rien d'autre ne part sur Instagram et Facebook à moins d'une heure ; sinon, l'heure d'une annonce."""
    local = maintenant.astimezone(PARIS)
    for h, m in HEURES_DECRYPTAGE:
        quand = local.replace(hour=h, minute=m, second=0, microsecond=0)
        if quand - local >= MARGE and all(abs(quand - i) >= dt.timedelta(hours=1) for i in instants_page(envois)):
            return quand.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return heure_annonce(maintenant, envois)


def instants_page(envois: dict) -> list[dt.datetime]:
    """Tout ce qui est prévu sur Instagram ou Facebook, sauf les stories."""
    return [dt.datetime.fromisoformat(f["quand"].replace("Z", "+00:00")) for g, f in envois.items()
            if "#story-" not in g and ("instagram" in f["reseaux"] or "facebook" in f["reseaux"])]


def heure_annonce(maintenant: dt.datetime, envois: dict) -> str | None:
    """Pour les annonces, et un décryptage sans rendez-vous libre : la première heure à une heure au moins des autres publications d'Instagram et Facebook, prévues
    comprises, et jamais à la même minute qu'une nouvelle de Threads."""
    local = maintenant.astimezone(PARIS)
    a = lambda h, m: local.replace(hour=h, minute=m, second=0, microsecond=0)
    instants = instants_page(envois) + [a(h, m) for h, m in HEURE_EDITION + VITRINE + [(19, 30)]]          # 19 h 30 : la météo du soir
    return prochaine_heure(maintenant, {f["quand"] for f in envois.values()}, [(h, m) for h, m in HEURES if all(abs(a(h, m) - i) >= dt.timedelta(hours=1) for i in instants)])


def prochaine_heure(maintenant: dt.datetime, prises: set[str], heures: list = HEURES) -> str | None:
    """La première heure de publication libre aujourd'hui (heure de Paris), en UTC ; None s'il n'y en a plus."""
    local = maintenant.astimezone(PARIS)
    for h, m in heures:
        quand = local.replace(hour=h, minute=m, second=0, microsecond=0)
        iso = quand.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        if quand - local >= MARGE and iso not in prises:
            return iso
    return None


class Buffer:
    def __init__(self, cle: str, organisation: str = ""):
        self.cle, self.organisation = cle, organisation          # l'organisation ne change jamais : la garder épargne un appel par passage
        self.reste = None                        # appels encore permis sur trente jours, lu dans chaque réponse
        self._canaux = None

    def _appel(self, url: str, donnees: bytes, entetes: dict) -> dict:
        r = urllib.request.Request(url, data=donnees, headers={"Authorization": f"Bearer {self.cle}", "User-Agent": "ScenarioBot/1.0", **entetes})
        with urllib.request.urlopen(r, timeout=180) as f:
            for ligne in f.headers.get_all("RateLimit") or []:
                trouve = re.search(r'"30d";\s*r=(\d+)', ligne)
                self.reste = int(trouve.group(1)) if trouve else self.reste
            return json.load(f)

    def graphql(self, requete: str, variables: dict | None = None) -> dict:
        rep = self._appel("https://api.buffer.com", json.dumps({"query": requete, "variables": variables or {}}).encode(), {"Content-Type": "application/json"})
        if rep.get("errors"):
            raise RuntimeError(rep["errors"][0].get("message", "erreur Buffer"))
        return rep["data"]

    def canaux(self) -> tuple[str, dict[str, str]]:
        """L'organisation et les réseaux connectés, demandés une seule fois par passage (chaque appel compte dans le quota)."""
        self._canaux = self._canaux or self._lire_canaux()
        return self._canaux

    def _lire_canaux(self) -> tuple[str, dict[str, str]]:
        org = self.organisation = self.organisation or self.graphql("query { account { organizations { id } } }")["account"]["organizations"][0]["id"]
        liste = self.graphql("query C($input: ChannelsInput!) { channels(input: $input) { id service isDisconnected } }",
                             {"input": {"organizationId": org}})["channels"]
        return org, {c["service"]: c["id"] for c in liste if c["service"] in RESEAUX and not c["isDisconnected"]}

    def publications(self, org: str, debut: dt.datetime) -> list[dict]:
        """Ce que Buffer dit des publications prévues depuis `debut` : parties, en attente ou refusées par le réseau."""
        iso = lambda q: q.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        rep = self.graphql(LECTURE, {"input": {"organizationId": org, "filter": {"dueAt": {"start": iso(debut), "end": iso(debut + dt.timedelta(days=1))}}}})
        return [x["node"] for x in rep["posts"]["edges"] or []]

    def envoyer_fichier(self, org: str, fichier: Path) -> str:
        octets = fichier.read_bytes()
        b64 = lambda s: base64.b64encode(s.encode()).decode()
        return self._appel("https://uploads.buffer.com/uploads", octets, {
            "Tus-Resumable": "1.0.0", "Content-Type": "application/offset+octet-stream", "Upload-Length": str(len(octets)),
            "Upload-Metadata": f"filename {b64(fichier.name)},organizationId {b64(org)}"})["id"]

    def programmer(self, canal: str, reseau: str, texte: str, ids: list[str], quand: str, reel: bool = False, story: bool = False) -> str:
        entree = {"channelId": canal, "text": texte, "assets": [{"video" if reel else "image": {"id": i}} for i in ids], "schedulingType": "automatic",
                  "mode": "customScheduled", "dueAt": quand, "needsApproval": False}
        metadonnees = METADONNEES_REEL if reel else METADONNEES_STORY if story else METADONNEES
        if reseau in metadonnees:
            entree["metadata"] = metadonnees[reseau]
        rep = self.graphql(MUTATION, {"input": entree})["createPost"]
        if rep["__typename"] != "PostActionSuccess":
            raise RuntimeError(rep.get("message", rep["__typename"]))
        return rep["post"]["id"]

    def supprimer(self, ident: str) -> None:
        rep = self.graphql("mutation D($input: DeletePostInput!) { deletePost(input: $input) { __typename ... on VoidMutationError { message } } }",
                           {"input": {"id": ident}})["deletePost"]
        if rep["__typename"] != "DeletePostSuccess":
            raise RuntimeError(rep.get("message", rep["__typename"]))


def retirer(etat: dict, guids: list[str], buffer, maintenant: dt.datetime, remplacer: bool = False) -> int:
    """Retire de Buffer des publications programmées, jamais une publication déjà partie. « remplacer » : la même entrée repart
    ensuite à la même heure, avec l'image et le texte du moment ; sinon elle reste notée comme traitée et n'est pas renvoyée."""
    n = 0
    for guid in guids:
        fiche = etat.get("envois", {}).get(guid)
        if not fiche or dt.datetime.fromisoformat(fiche["quand"].replace("Z", "+00:00")) - maintenant < MARGE:
            print(f"Buffer : rien à retirer (inconnue, déjà partie ou sur le point de partir) : {guid[:70]}")
            continue
        for reseau, ident in list(fiche["reseaux"].items()):
            if ident == "retirée":
                if remplacer:                        # retirée à tort : la remettre en service
                    del fiche["reseaux"][reseau]
                continue
            buffer.supprimer(ident)              # un refus arrête tout : on ne reprogramme jamais par-dessus une publication restée en place
            if remplacer:
                del fiche["reseaux"][reseau]     # manquant : envoyer() le reprogramme, même si le retrait suivant échoue
            else:
                fiche["reseaux"][reseau] = "retirée"
            n += 1
    return n


def devenues_doublons(envois: dict, fiches: dict, principale: dict, maintenant: dt.datetime) -> list[str]:
    """Les publications programmées dont le site a reconnu, depuis, qu'elles racontent une affaire déjà sortie ou prévue plus tôt
    (25 décembre 2026 : la file d'attente n'était jamais relue). Les reprises de la vitrine (« #… ») et les cartes à part ne comptent pas."""
    prises, doublons = set(), []
    for guid, envoi in sorted(envois.items(), key=lambda x: x[1]["quand"]):
        if "#" in guid or all(r == "retirée" for r in envoi["reseaux"].values()):
            continue
        ident = (fiches.get(guid.removeprefix("reseaux-")) or {}).get("id") or ""
        affaire = principale.get(ident)
        if not affaire:
            continue
        if affaire in prises and dt.datetime.fromisoformat(envoi["quand"].replace("Z", "+00:00")) - maintenant >= MARGE:
            doublons.append(guid)
        prises.add(affaire)
    return doublons


def rang_une(fiche: dict) -> int:
    """La place de la nouvelle dans la une (une.py) quand elle est partie : c'est elle qui dit laquelle compte le plus."""
    return fiche.get("rang_une") or 99


def vitrine(envois: dict, liste: list[dict], fiches: dict, maintenant: dt.datetime) -> list[dict]:
    """Les actualités du jour pour Instagram et Facebook : à chaque heure de VITRINE, la plus importante de celles déjà envoyées à Threads ;
    à la dernière, la pépite de midi passe devant, s'il y en a une (propriétaire, 2 janvier 2027).
    Jamais deux fois la même, jamais deux sur le même sujet, jamais celui du scénario. La
    première est la mieux placée dans la une ; si elle est étrangère, la seconde est française dès que possible."""
    from reseaux import meme_affaire
    local = maintenant.astimezone(PARIS)
    fiche_de = lambda e: fiches.get(e["guid"].removeprefix("reseaux-"), {})
    par_guid = {e["guid"]: e for e in liste}
    scenario = [e["titre"] for e in liste if e["categorie"] in (EDITION, DECRYPTAGE)]
    expliques = [dt.datetime.fromisoformat(q.replace("Z", "+00:00")) for e in liste if e["categorie"] == DECRYPTAGE
                 for q in [envois.get(e["guid"], {}).get("quand") or e.get("prevue")] if q]
    choix, prises = [], [par_guid[b] for g in envois for b, _, s in [g.partition("#")] if s.startswith("story-") and b in par_guid and par_guid[b]["categorie"] != EDITION]
    for h, m in VITRINE:
        heure = local.replace(hour=h, minute=m, second=0, microsecond=0)
        quand, suffixe = heure.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), f"#{local:%Y-%m-%d}-{h}h{m}"
        deja = next((g for g in envois if g.endswith(suffixe)), None)
        if deja:                                             # déjà choisie : elle ne revient ici que pour un réseau qui l'a refusée
            e = par_guid.get(deja.removesuffix(suffixe))
        elif any(abs(heure - i) < dt.timedelta(hours=1) for i in expliques):      # le décryptage prend cette place
            continue
        elif -RETARD <= heure - local <= AVANCE[(h, m)] and not any((h, m) < x <= (local.hour, local.minute) for x in VITRINE):      # deux heures manquées : une seule rattrapée
            libres = [e for e in liste if "rang" in fiche_de(e) and e["quand"].astimezone(PARIS).date() == local.date()
                      and not any(e["guid"] == p["guid"] or fiche_de(e).get("sujet") and fiche_de(e).get("sujet") == fiche_de(p).get("sujet")
                                  or meme_affaire(e["titre"], p["titre"]) for p in prises)
                      and not any(meme_affaire(e["titre"], t) for t in scenario)]
            france = not any(fiche_de(p).get("france") for p in prises)          # une nouvelle sur deux, au moins, parle de la vie en France
            tard = (h, m) == VITRINE[-1]
            pepite = next((e for e in liste if tard and str(fiche_de(e).get("id", "")).startswith("pepite-") and fiche_de(e).get("creneau") == "midi"
                           and e["quand"].astimezone(PARIS).date() == local.date()), None)
            e = pepite or min(libres, key=lambda e: (not (tard and france and fiche_de(e).get("france")), rang_une(fiche_de(e))), default=None)
        else:
            continue
        if e:
            prises.append(e)
            choix.append({**e, "guid": e["guid"] + suffixe, "fixe": quand})
    return choix


def stories(envois: dict, liste: list[dict], fiches: dict, maintenant: dt.datetime, vitrines: list[dict]) -> list[dict]:
    """Les stories du jour sur Facebook et Instagram : le scénario le matin, puis à chaque heure de STORIES une actualité que la page n'a pas reçue
    (déjà choisie pour Threads, jamais pour la vitrine). Rien de disponible : pas de story."""
    from reseaux import meme_affaire
    local = maintenant.astimezone(PARIS)
    fiche_de = lambda e: fiches.get(e["guid"].removeprefix("reseaux-"), {})
    jour = [e for e in liste if e["quand"].astimezone(PARIS).date() == local.date()]
    montres = {g.partition("#")[0] for g in envois if f"#{local:%Y-%m-%d}-" in g or f"#story-{local:%Y-%m-%d}-" in g} | {e["guid"].partition("#")[0] for e in vitrines}
    vues = [e["titre"] for e in jour if e["guid"] in montres or e["categorie"] in (EDITION, DECRYPTAGE)]
    choix = []
    for i, (h, m) in enumerate(STORIES):
        suffixe, heure = f"#story-{local:%Y-%m-%d}-{h}h{m}", local.replace(hour=h, minute=m, second=0, microsecond=0)
        prise = next((g for g in envois if g.endswith(suffixe)), None)
        if prise and any(r not in envois[prise]["reseaux"] for r in RESEAUX_STORY):      # à remplacer, ou refusée : la même repart, avec l'image du moment
            if dt.datetime.fromisoformat(envois[prise]["quand"].replace("Z", "+00:00")) - maintenant < MARGE:
                continue                       # son heure est passée : jamais une story en retard
            e = next((e for e in liste if e["guid"] == prise.removesuffix(suffixe)), None)
            choix += [{**e, "guid": prise, "story": True, "fixe": envois[prise]["quand"]}] if e else []
            continue
        if prise or not -RETARD <= heure - local <= AVANCE_STORY:
            continue
        if i == 0:
            e = next((e for e in jour if e["categorie"] == EDITION), None)
        else:                                  # avant la dernière nouvelle de la page, la deuxième de la une : la première est gardée pour elle
            libres = [e for e in jour if "rang" in fiche_de(e) and not any(meme_affaire(e["titre"], t) for t in vues)]
            libres.sort(key=lambda e: rang_une(fiche_de(e)))
            e = libres[1 if len(libres) > 1 and (h, m) < VITRINE[-1] else 0] if libres else None
        if e:
            vues.append(e["titre"])
            quand = max(heure, local + 2 * MARGE)
            choix.append({**e, "guid": e["guid"] + suffixe, "story": True, "fixe": quand.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
    return choix


def envoyer(etat: dict, liste: list[dict], buffer, maintenant: dt.datetime, fiches: dict | None = None) -> int:
    """Programme ce qui ne l'est pas encore. Un réseau refusé est retenté au passage suivant ; l'heure n'est retenue qu'après un
    envoi réussi, et un réseau déconnecté ne retient rien. Les soucis sont notés dans « erreurs ». Renvoie le nombre d'envois."""
    jour = maintenant.astimezone(PARIS).date()
    depuis = dt.datetime.fromisoformat(etat["depuis"]) if etat.get("depuis") else maintenant
    etat.setdefault("depuis", depuis.isoformat())
    envois = etat.setdefault("envois", {})
    etat["erreurs"] = []
    fiche_de = lambda e: (fiches or {}).get(e["guid"].removeprefix("reseaux-").split("#")[0], {})
    prevus = dict(envois)
    for e in liste:                                  # avant de choisir les nouvelles : elles laissent sa place au décryptage
        if e["categorie"] == DECRYPTAGE and e["guid"] not in envois and e["quand"] >= depuis and e["quand"].astimezone(PARIS).date() == jour:
            if q := heure_decryptage(maintenant, prevus):
                e["prevue"] = q
                prevus[e["guid"]] = {"quand": q, "reseaux": dict.fromkeys(RESEAUX, "")}
    vitrines = vitrine(envois, liste, fiches or {}, maintenant)
    liste = liste + vitrines + stories(envois, liste, fiches or {}, maintenant, vitrines)
    permis = {e["guid"]: RESEAUX_STORY if e.get("story") else RESEAUX_REEL if e.get("fixe") else reseaux_de(fiche_de(e), jour) for e in liste}
    en_attente = lambda r: sum(1 for f in envois.values() if f["reseaux"].get(r, "retirée") != "retirée"
                               and dt.datetime.fromisoformat(f["quand"].replace("Z", "+00:00")) > maintenant)
    nouvelles = [e for e in liste if e["quand"] >= depuis and e["quand"].astimezone(PARIS).date() == jour
                 and any(r not in envois.get(e["guid"], {}).get("reseaux", {}) for r in permis[e["guid"]])]
    nouvelles.sort(key=lambda e: (len(permis[e["guid"]]) == 1, e["quand"], fiche_de(e).get("rang", 0)))      # d'abord ce qui va partout
    if not nouvelles:
        return 0
    org, canaux = buffer.canaux()
    n, erreurs = 0, [f"{r} : réseau déconnecté dans Buffer" for r in RESEAUX if r not in canaux]
    for e in nouvelles:
        fiche = envois.get(e["guid"], {})
        partis = dict(fiche.get("reseaux", {}))
        manquants = [r for r in canaux if r in permis[e["guid"]] and r not in partis
                      and en_attente(r) < ATTENTE_MAX]          # au-delà, Buffer refuse : l'entrée attend le passage suivant
        if not manquants:
            continue
        quand = fiche.get("quand") or e.get("fixe") or e.get("prevue")
        if not quand or dt.datetime.fromisoformat(quand.replace("Z", "+00:00")) - maintenant < MARGE:
            prises = {f["quand"] for f in envois.values()}
            if len(permis[e["guid"]]) == 1:
                quand = heure_threads(maintenant, envois)
            else:
                quand = (heure_annonce(maintenant, envois) if e["categorie"] in (DECRYPTAGE, ANNONCE) else None) or (prochaine_heure(maintenant, prises, HEURE_EDITION) if e["categorie"] == EDITION else None) or prochaine_heure(maintenant, prises)
        fichiers = images(e)
        if not quand or not fichiers:
            erreurs.append(f"non envoyée ({'plus d’heure libre' if not quand else 'image absente'}) : {e['titre']}"[:200])
            continue
        try:
            ids = [buffer.envoyer_fichier(org, f) for f in fichiers]
        except Exception as err:  # noqa: BLE001
            erreurs.append(f"image ({type(err).__name__}) : {e['titre']}"[:200])
            continue
        for reseau in manquants:
            try:
                if e.get("story"):               # Facebook n'affiche pas le texte d'une story : le titre sert au suivi
                    partis[reseau] = buffer.programmer(canaux[reseau], reseau, fr(e["titre"]), ids, quand, story=True)
                else:
                    partis[reseau] = buffer.programmer(canaux[reseau], reseau, message(e, reseau, fiche_de(e).get("credit", ""), fiche_de(e).get("suite", ""), len(ids) > 1),
                                                        ids[:1] if reseau == "facebook" else ids, quand)          # Facebook coupe les bords de plusieurs cartes : la première seule (propriétaire, 31 décembre 2026)
                n += 1
                envois[e["guid"]] = {"quand": quand, "reseaux": partis}
            except Exception as err:  # noqa: BLE001
                erreurs.append(f"{reseau} : {err}"[:200])
    etat["erreurs"] = erreurs[:10]
    etat["envois"] = {k: v for k, v in envois.items() if v["quand"][:10] >= (jour - dt.timedelta(days=7)).isoformat()}
    return n


def envoyer_reel(etat: dict, dossier: Path, heure: str, buffer, maintenant: dt.datetime, attente: int = 20) -> int:
    """Programme la vidéo du jour en Reel, une seule fois par réseau et par jour. Une vidéo d'un autre jour est refusée."""
    fiche = json.loads((dossier / "reel.json").read_text(encoding="utf-8"))
    local = maintenant.astimezone(PARIS)
    jour = dt.date.fromisoformat(fiche["jour"])
    if jour != local.date() and not (fiche.get("id") and jour == local.date() + dt.timedelta(days=1)):          # une vidéo à part peut se confier la veille
        raise RuntimeError(f"vidéo du {fiche['jour']}, pas d'aujourd'hui")
    h, m = map(int, heure.split(":"))
    prevu = max(local.replace(year=jour.year, month=jour.month, day=jour.day, hour=h, minute=m, second=0, microsecond=0), local + MARGE)      # heure passée : au plus tôt
    if prevu.date() != jour:
        raise RuntimeError("trop tard pour aujourd'hui")
    quand = prevu.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    org, canaux = buffer.canaux()
    cle = f"reel-{fiche.get('id') or fiche['jour']}"          # « id » : une vidéo à part, en plus du Reel météo du soir
    note = etat.setdefault("envois", {}).get(cle) or {"quand": quand, "reseaux": {}}
    manquants = [r for r in fiche.get("reseaux") or RESEAUX_REEL if note["reseaux"].get(r) in (None, "retirée")]          # retiré puis redemandé : il repart
    if not manquants:
        return 0
    erreurs = [f"Reel {r} : réseau déconnecté dans Buffer" for r in manquants if r not in canaux]
    if all(i == "retirée" for i in note["reseaux"].values()):
        note["quand"] = quand          # tout repart : c'est la nouvelle heure qui compte
    video = buffer.envoyer_fichier(org, dossier / "reel.mp4")
    for r in [r for r in manquants if r in canaux]:
        fin = "lesscenarios.fr" if r != "instagram" else "Lien en bio pour tout lire sur lesscenarios.fr"
        for essai in range(4):
            try:
                note["reseaux"][r] = buffer.programmer(canaux[r], r, f"{couper(fiche['texte'], LIMITES[r] - len(fin) - 2)}\n\n{fin}", [video], quand, reel=True)
                etat["envois"][cle] = note
                break
            except RuntimeError as err:          # refus explicite de Buffer (vidéo encore en préparation…) : rien n'est créé, on retente
                if essai == 3:
                    erreurs.append(f"Reel {r} : {err}"[:200])
                else:
                    time.sleep(attente)
            except Exception as err:  # noqa: BLE001 — réponse perdue : la publication existe peut-être, on ne retente jamais
                erreurs.append(f"Reel {r} : {type(err).__name__}, à vérifier dans Buffer"[:200])
                break
    print(f"Reel : {len(note['reseaux'])} réseau(x), {quand}" + "".join(f"\n  {x}" for x in erreurs))
    return 1 if erreurs else 0


def suivre(etat: dict, posts: list[dict], maintenant: dt.datetime) -> None:
    """Accepté par Buffer ne veut pas dire publié (Instagram, 24 décembre 2026) : on note le sort de chaque publication du jour,
    et celles refusées, ou toujours pas parties quinze minutes après l'heure, deviennent des erreurs (alerte du tableau de bord)."""
    suivi = []
    for p in sorted(posts, key=lambda p: (p.get("dueAt") or "", p["channelService"])):
        prevu = dt.datetime.fromisoformat((p.get("dueAt") or maintenant.isoformat()).replace("Z", "+00:00"))
        ligne = {"quand": p.get("dueAt"), "reseau": p["channelService"], "titre": next((l for l in (p.get("text") or "").split("\n") if l and "https://" not in l), "")[:80], "statut": p["status"]}
        souci = (p.get("error") or {}).get("message") or ""
        if not souci and p["status"] != "sent" and maintenant - prevu > dt.timedelta(minutes=15):
            souci = "pas encore publiée" + (" : Buffer attend une validation sur le téléphone" if p.get("schedulingType") == "notification" else "")
        if souci:
            ligne["erreur"] = souci[:200]
            etat.setdefault("erreurs", []).append(f"{ligne['reseau']} : {souci} ({ligne['titre'][:50]})"[:200])
        if p.get("externalLink"):
            ligne["lien"] = p["externalLink"]
        suivi.append(ligne)
        print("  " + " | ".join(str(v) for v in ligne.values()))
    etat["suivi"] = suivi


def affaires_du_site() -> dict:
    """Pour chaque actualité du site, celle qui représente la même affaire ; {} si le fichier manque (rien n'est alors retiré)."""
    from reseaux import fiche_principale
    try:
        return fiche_principale(json.loads((ROOT / "data" / "actualite.json").read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return {}


def main() -> int:
    etat = json.loads(ETAT.read_text(encoding="utf-8")) if ETAT.exists() else {"actif": False}
    cle = os.environ.get("BUFFER_API_KEY", "").strip()
    maintenant = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    try:
        if not cle:
            raise RuntimeError("clé BUFFER_API_KEY absente")
        buffer = Buffer(cle, etat.get("organisation", ""))
        if etat.get("actif"):
            for option in ("--retirer", "--remplacer"):
                if option in sys.argv:
                    guids = sys.argv[sys.argv.index(option) + 1].split()
                    print(f"Buffer : {retirer(etat, guids, buffer, maintenant, option == '--remplacer')} publication(s) retirée(s)")
            fiches = json.loads(FICHES.read_text(encoding="utf-8"))
            repetees = devenues_doublons(etat.get("envois", {}), fiches, affaires_du_site(), maintenant)
            if repetees:
                print(f"Buffer : {retirer(etat, repetees, buffer, maintenant)} répétition(s) retirée(s) : {', '.join(repetees)[:200]}")
            print(f"Buffer : {envoyer(etat, entrees(FLUX.read_text(encoding='utf-8')), buffer, maintenant, fiches)} envoi(s) programmé(s)")
            minuit = maintenant.astimezone(PARIS).replace(hour=0, minute=0, second=0)
            suivre(etat, buffer.publications(buffer.canaux()[0], minuit), maintenant)
            etat["organisation"] = buffer.organisation
            if buffer.reste is not None:
                etat["quota"] = buffer.reste
                if buffer.reste < QUOTA_BAS:
                    etat["erreurs"].append(f"quota Buffer : plus que {buffer.reste} appels sur trente jours")
        else:
            reseaux = sorted(buffer.canaux()[1])
            if (etat.get("verification") or {}).get("reseaux") != reseaux:        # pas de commit à chaque passage
                etat["verification"] = {"quand": maintenant.isoformat(), "reseaux": reseaux}
            etat.pop("erreurs", None)
            print("Buffer : inactif, clé vérifiée.")
    except Exception as err:  # noqa: BLE001 — jamais bloquant
        etat["erreurs"] = [f"{type(err).__name__} : {err}"[:200]]
        print(f"Buffer : {etat['erreurs'][0]}", file=sys.stderr)
    ETAT.parent.mkdir(parents=True, exist_ok=True)
    ETAT.write_text(json.dumps(etat, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 1 if etat.get("actif") and etat.get("erreurs") else 0     # code 1 : le workflow lève une alerte sur le tableau de bord


def film_a_faire(etat: dict, la: dt.datetime) -> bool:
    demain = la.date() + dt.timedelta(days=1)
    return la.weekday() == 5 and 12 <= la.hour < 17 and f"reel-film-{demain}" not in etat.get("envois", {})


def main_reel(arguments: list[str]) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--reel", type=Path, required=True)
    p.add_argument("--heure", default="19:30")
    a = p.parse_args(arguments)
    etat = json.loads(ETAT.read_text(encoding="utf-8"))
    code = envoyer_reel(etat, a.reel, a.heure, Buffer(os.environ["BUFFER_API_KEY"].strip(), etat.get("organisation", "")), dt.datetime.now(dt.timezone.utc).replace(microsecond=0))
    ETAT.write_text(json.dumps(etat, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return code


if __name__ == "__main__":
    if "--reel-ce-soir" in sys.argv:         # code 0 : c'est l'heure de fabriquer le Reel (hot-topics.yml)
        soir = dt.datetime.now(PARIS)
        actif = json.loads(ETAT.read_text(encoding="utf-8")).get("actif")
        sys.exit(0 if actif and 17 <= soir.hour < 21 else 1)
    if "--film-a-faire" in sys.argv:         # code 0 : samedi après-midi, et le film de demain n'est pas encore confié à Buffer (hot-topics.yml)
        la = dt.datetime.now(PARIS)
        etat = json.loads(ETAT.read_text(encoding="utf-8"))
        sys.exit(0 if etat.get("actif") and film_a_faire(etat, la) else 1)
    sys.exit(main_reel(sys.argv[1:]) if "--reel" in sys.argv else main())
