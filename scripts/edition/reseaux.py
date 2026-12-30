#!/usr/bin/env python3
"""Flux RSS pour les réseaux sociaux (Make) : les actualités les plus importantes du jour, chacune avec son image.

- Une image JPEG 1080x1350 par actualité (scripts/social/generate_actualite_image.py), écrite une seule fois dans
  assets/social/actualite/{jour}-{id}.jpg : elle ne change plus, même si la page change ensuite.
- Photo de l'article (grande version quand le média la propose) ; sans photo exploitable, l'image est quand même
  produite (fond sombre, même mise en page) : une entrée du flux a toujours une image.
- Trois créneaux par jour alimentent le flux : le matin (passage de 7 h), le midi (passage de 13 h) et le soir (passage de 18 h). À chacun, les
  NB_PAR_CRENEAU actualités (4 le matin, 3 à midi, 3 l'après-midi, 4 le soir) les plus importantes (voir `importante`) qui n'ont encore jamais été diffusées,
  ni sous le même identifiant ni avec les mêmes articles sources (la page renomme parfois ses actualités), ni sur un sujet déjà publié
  dans les 3 derniers jours sous un autre titre (JOURS_MEMOIRE). Soit 8 par jour au plus depuis le 24 décembre 2026, plus l'édition.
  Le flux ne contient que les entrées du jour (heure de Paris) : rien de la veille ni d'avant n'est relu par Make, publié ou non.
  Le passage de 5 h ne crée rien : la nuit, rien ne bouge et Make n'a rien à publier.
- Une fois par mois, au premier passage du soir (18 h), une publication invite à écouter le podcast sur Spotify (ajouter_pub_spotify) :
  image au même format, lien vers l'émission. Elle ne prend la place d'aucune actualité.
- Chaque entrée du flux garde son titre et son texte (data/reseaux.json), date d'entrée figée. Flux séparé de
  feed-actualite.xml (un par jour, lu par des abonnés).
- Jamais bloquant : une erreur (photo, Chromium) laisse l'actualité sans image du jour, le passage suivant réessaie.
"""
from __future__ import annotations

import datetime as dt
import email.utils
import html
import json
import os
import re
import shutil
import sys
import threading
import unicodedata
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo
from xml.sax.saxutils import escape, quoteattr

sys.path.insert(0, str(Path(__file__).resolve().parent))
import actualite as a  # noqa: E402
import banque_photos  # noqa: E402
import cartes_scenario  # noqa: E402
import decryptage_publication  # noqa: E402
import actualite_diffusion as diff  # noqa: E402
import themes  # noqa: E402

ROOT = a.ROOT
FLUX = ROOT / "feed-reseaux.xml"
FLUX_URL = "https://lesscenarios.fr/feed-reseaux.xml"
ETAT = ROOT / "data" / "reseaux.json"
DOSSIER = ROOT / "assets" / "social" / "actualite"
NB_PAR_CRENEAU = {"matin": 4, "midi": 3, "apres-midi": 3, "soir": 4}    # actualités ajoutées au flux à chaque créneau : 14 par jour au plus sur Threads (demande du propriétaire, 25 décembre 2026 : plus présents, sans lasser), plus l’édition
CRENEAUX = {"matin": range(7, 11), "midi": range(12, 15), "apres-midi": range(15, 17), "soir": range(17, 21)}    # heures de Paris des passages ; l'après-midi est facultatif (cron-job.org)
PARIS = ZoneInfo("Europe/Paris")
NB_FLUX = 20
LARGEUR_MIN = 700          # en dessous, la photo serait floue sur 1080 px : image sans photo
UA = "Mozilla/5.0 (compatible; ScenarioBot/1.0; +https://lesscenarios.fr)"


def photo_grande(url: str) -> str:
    """Adresse de la grande version quand le média la propose (BBC, Le Monde, Japan Times) ; sinon l'adresse telle quelle."""
    if not url:
        return ""
    url = re.sub(r"(ichef\.bbci\.co\.uk/ace/standard/)\d+/", r"\g<1>1024/", url)
    if "img.lemde.fr" in url:
        url = re.sub(r"/\d+/\d+/60/0/", "/1288/644/60/0/", url)
    if "japantimes.co.jp" in url:       # la miniature (400 px) est trop petite : l'original est juste sans « /thumbs/400x400 »
        url = re.sub(r"/thumbs/\d+x\d+/", "/", url)
    return url


def telecharger_photo(url: str, dest: Path) -> Path | None:
    if not url:
        return None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=20) as r:
            octets = r.read(8_000_000)
        dest.write_bytes(octets)
        try:
            from PIL import Image
            with Image.open(dest) as im:
                if im.size[0] < LARGEUR_MIN:
                    dest.unlink(missing_ok=True)
                    return None
        except ImportError:
            pass
        return dest
    except Exception as err:  # noqa: BLE001 — jamais bloquant
        print(f"[reseaux] photo ignorée ({type(err).__name__}) : {url[:70]}")
        dest.unlink(missing_ok=True)
        return None


def nom_image(jour: str, it: dict) -> str:
    return f"{jour}-{re.sub(r'[^a-z0-9-]', '', it['id'])[:60]}.jpg"


def point_focal_de(it: dict) -> list | None:
    """Point focal (x, y en %) de la photo de l'actualité : celui de la page (data/points-focaux.json), calculé s'il manque."""
    src = it.get("image") or ""
    if not src:
        return None
    try:
        import point_focal
        if not point_focal.point(src):
            point_focal.completer([src], limite=1)
        p = point_focal.point(src)
        return list(p) if p else None
    except Exception as err:  # noqa: BLE001 — jamais bloquant : cadrage par défaut
        print(f"[reseaux] point focal ignoré ({type(err).__name__})")
        return None


# Lieux reconnus dans un titre international : (étiquette, motif). Sert à n'envoyer qu'un sujet par lieu à chaque créneau.
LIEUX: list[tuple[str, str]] = [
    ("Israël", r"isra[ëe]l|isra[ée]lien"), ("Gaza", r"\bgaza\b"), ("Cisjordanie", r"cisjordanie"), ("Liban", r"\bliban"),
    ("Iran", r"\biran"), ("Syrie", r"\bsyri"), ("Yémen", r"y[ée]m[ée]n"), ("Irak", r"\birak"), ("Turquie", r"turquie|turc\b|turque"),
    ("Arabie saoudite", r"arabie saoudite|saoudien|riyad"), ("Émirats", r"[ée]mirats|abou dhabi|duba[ïi]"), ("Qatar", r"\bqatar"),
    ("Ukraine", r"ukrain|kiev|kyiv"), ("Russie", r"\brussie|\brusse|kremlin|poutine"), ("Biélorussie", r"bi[ée]lorussie"),
    ("Serbie", r"serbie|serbe|belgrade"), ("Allemagne", r"allemagne|allemand|berlin|saxe"), ("Espagne", r"espagne|espagnol|catalogne|madrid"),
    ("Italie", r"\bitali|meloni"), ("Royaume-Uni", r"royaume-uni|britannique|londres|angleterre|\bprince "), ("Irlande", r"irlande|irlandais"),
    ("Pologne", r"pologne|polonais"), ("Hongrie", r"hongrie|hongrois|orb[áa]n"), ("Belgique", r"belgique|belge|bruxelles"),
    ("Suisse", r"\bsuisse"), ("Grèce", r"gr[èe]ce|grec\b|grecque"), ("Union européenne", r"union europ[ée]enne|commission europ[ée]enne|\bue\b"),
    ("États-Unis", r"[ée]tats-unis|am[ée]ricain|washington|maison-blanche|\btrump|new york|los angeles|milwaukee|\bnasa\b"),
    ("Canada", r"canad|ottawa|carney"), ("Mexique", r"mexi"), ("Colombie", r"colombi"), ("Venezuela", r"v[ée]n[ée]zu[ée]la"),
    ("Brésil", r"br[ée]sil"), ("Argentine", r"argentin"), ("Cuba", r"\bcuba|la havane"), ("Haïti", r"ha[ïi]ti"),
    ("Chine", r"\bchin|p[ée]kin|hong kong|ta[ïi]wan"), ("Japon", r"japon|tokyo"), ("Corée du Nord", r"cor[ée]e du nord|nord-cor[ée]en|pyongyang"),
    ("Corée du Sud", r"cor[ée]e du sud|sud-cor[ée]en|s[ée]oul"), ("Inde", r"\binde\b|indien|new delhi|modi\b"), ("Pakistan", r"pakistan"),
    ("Bangladesh", r"bangladesh"), ("Birmanie", r"birman|myanmar"), ("Indonésie", r"indon[ée]si"), ("Philippines", r"philippin"),
    ("Australie", r"australi"), ("Vietnam", r"vietnam|hano[ïi]"), ("Papouasie", r"papou|bougainville"),
    ("Soudan", r"soudan"), ("Éthiopie", r"[ée]thiopi|addis"), ("Somalie", r"somali"), ("RD Congo", r"\brdc\b|congo"), ("Nigeria", r"nig[ée]ria"),
    ("Afrique du Sud", r"afrique du sud|sud-africain"), ("Maroc", r"\bmaroc|marocain"), ("Algérie", r"alg[ée]ri"), ("Égypte", r"[ée]gypt"),
    ("Mali", r"\bmali\b|sahel"), ("ONU", r"\bonu\b|nations unies|unicef"),
    ("Tchad", r"\btchad"), ("Niger", r"\bniger\b|nig[ée]rien"), ("Burkina Faso", r"burkina"), ("Cameroun", r"cameroun"), ("Sénégal", r"s[ée]n[ée]gal"),
    ("Côte d'Ivoire", r"c[ôo]te d.ivoire|ivoirien"), ("Kenya", r"\bkenya"), ("Ouganda", r"ougand"), ("Rwanda", r"rwand"), ("Mozambique", r"mozambi"),
    ("Madagascar", r"madagascar|malgache"), ("Libye", r"\bliby"), ("Tunisie", r"tunisi"), ("Finlande", r"finland"), ("Suède", r"\bsu[èe]de\b|su[ée]dois"),
    ("Norvège", r"norv[èée]g"), ("Danemark", r"danemark|danois"), ("Groenland", r"gro[ëe]nland"), ("Pays-Bas", r"pays-bas|n[ée]erlandais"),
    ("Portugal", r"portug"), ("Autriche", r"autrich"), ("Roumanie", r"roumani|roumain"), ("Moldavie", r"moldav"), ("Arménie", r"arm[ée]ni"),
    ("Azerbaïdjan", r"azerba[ïi]djan"), ("Équateur", r"\b[ée]quat(?:eur\b|orien)"), ("Pérou", r"\bp[ée]rou|p[ée]ruvien"), ("Chili", r"\bchili"),
    ("Afghanistan", r"afghan|\bkaboul"), ("Thaïlande", r"tha[ïi]land"), ("Malaisie", r"malaisi"), ("Népal", r"\bn[ée]pal"), ("Sri Lanka", r"sri lanka"),
    ("Nouvelle-Zélande", r"nouvelle-z[ée]lande|n[ée]o-z[ée]landais"),
]


THEMES_DURABLES = [t for t in themes.LIBELLES if t not in themes.THEMES_LARGES and t != "Climat et météo"]

def lieu_de(it: dict) -> str:
    """Le lieu cité le plus tôt dans le titre (« Serbie », « Corée du Nord »), sinon rien."""
    titre = (it.get("titre_fr") or it.get("titre") or "").lower()
    trouve = [(m.start(), nom) for nom, motif in LIEUX if (m := re.search(motif, titre))]
    return min(trouve)[1] if trouve else ""


def etiquette_de(it: dict) -> str:
    """Le sujet d'une nouvelle (un seul par créneau) : le thème du sujet quand c'est un vrai thème
    durable de la page (« Proche-Orient », « Ukraine et Russie » : même mot que sur la page), sinon le lieu (« Serbie »). Un fait
    isolé n'est pas un thème : il n'a que son lieu. Les thèmes trop larges (« Climat et météo », culture, sport) ne servent pas."""
    theme = it.get("theme") or ""
    return theme if theme in THEMES_DURABLES else lieu_de(it)


RESUME_IMAGE_MAX = 150     # au-delà, la phrase d'explication de l'image passe sur plus de trois lignes : on ne garde que la première phrase
PHRASE_IMAGE_MAX = 260     # une phrase entière plus longue ne tient pas : l'image garde son titre seul


def sans_redite(titre: str, texte: str) -> str:
    """L'explication sans sa première phrase quand celle-ci ne fait que répéter le titre : sept de ses mots importants sur dix y sont déjà, ou
    six sur dix avec deux mots nouveaux au plus (27 décembre 2026 : « … selon les autorités polonaises » n'apprenait rien). Un nombre
    nouveau apprend toujours quelque chose ; deux nombres ou plus, tous déjà dans le titre, sont une redite. S'il ne reste rien, le titre suffit : rien plutôt qu'une redite."""
    texte = re.sub(r"\s+", " ", texte or "").strip()
    premiere, suite = (re.split(r"(?<=[.!?])\s+", texte, maxsplit=1) + [""])[:2]
    mots = mots_sujet(premiere)
    nouveaux = mots - mots_sujet(titre)
    part = 1 - len(nouveaux) / len(mots) if mots else 0
    nombres = lambda t: set(re.findall(r"\d+", re.sub(r"(?<=\d)[\s\u202f](?=\d{3})", "", t)))
    repris = nombres(premiere)
    if repris - nombres(titre):
        return texte
    if len(repris) >= 2 or part >= .7 or part >= .6 and len(nouveaux) <= 2:
        return suite
    return texte


def resume_de(it: dict) -> str:
    """Phrase d'explication sous le titre de l'image : le « en clair » de la page (deux phrases) s'il tient en trois lignes,
    sinon sa première phrase, entière. Jamais coupée : une phrase raccourcie peut changer de sens (24 décembre 2026)."""
    texte = sans_redite(it.get("titre_fr") or it.get("titre") or "", it.get("en_clair") or "")
    if len(texte) <= RESUME_IMAGE_MAX:
        return texte
    premiere = re.split(r"(?<=[.!?])\s+", texte, maxsplit=1)[0]
    return premiere if len(premiere) <= PHRASE_IMAGE_MAX else ""


def donnees_image(it: dict) -> dict:
    """Données de l'image d'une actualité : titre court (ou titre de la page), phrase d'explication, et au-dessus du titre l'étiquette dorée
    `tag` : toujours la zone et le domaine, « Monde · Politique » (propriétaire, 26 décembre 2026 : elle manquait quand aucun lieu n'était
    reconnu). En blanc en haut à gauche, le type de publication, comme « Décryptage » ou « Scénario du jour »."""
    return {"style": "actu", "title": (None if a.court_trahit(it) else it.get("titre_court")) or it.get("titre_fr") or it["titre"], "resume": resume_de(it),
            "rubrique": RUBRIQUE_ACTU, "tag": a.nom_domaine(it), "credit": it.get("image_source") or "", "focus": point_focal_de(it),
            "deces": est_hommage(it)}


def liens_par_proximite(it: dict) -> list[dict]:
    """Les articles du sujet, du plus proche au moins proche du titre de la fiche (mots significatifs communs / mots du titre
    de l'article : un article long sur un autre angle passe après un article centré sur le sujet). Sert à choisir la photo."""
    cles = a.mots_cles(it.get("titre_fr") or it["titre"])
    def proximite(l):
        t = a.mots_cles(l.get("titre") or "")
        return len(cles & t) / (len(cles | t) or 1)
    return sorted([l for l in it.get("liens") or [] if l.get("url")], key=proximite, reverse=True)


def est_revue_de_presse(lien: dict) -> bool:
    """Site de revue de presse (Eurotopics…) : sa photo illustre un débat, pas le sujet. On ne la prend jamais pour l'image."""
    source = (lien.get("source") or "").lower()
    return "eurotopics" in source or "revue de presse" in source


def photo_de(it: dict, lire=None) -> str:
    """Adresse de la photo de l'image : celle de l'article le plus proche du titre (voir liens_par_proximite), pas forcément le
    premier du groupe. Si cet article n'a pas de photo lisible, on garde la photo déjà trouvée pour la page."""
    deja = it.get("image") or ""
    liens = [l for l in liens_par_proximite(it) if not est_revue_de_presse(l)]
    if not liens or liens[0].get("source") == it.get("image_source"):
        return deja
    if lire is None:
        try:
            from press_images import fetch_og_image
        except Exception:  # noqa: BLE001
            return deja
        lire = lambda u: fetch_og_image(u, timeout=6)    # noqa: E731
    url = (lire(liens[0]["url"]) or "").strip()
    if a.image_valable(url):
        it["image"], it["image_source"] = url, liens[0].get("source") or ""
        return url
    return deja


def creneau_de(quand: dt.datetime) -> str | None:
    """Créneau (« matin », « midi » ou « soir ») d'un passage, d'après l'heure de Paris ; None pour 5 h et la nuit."""
    h = quand.astimezone(PARIS).hour
    return next((nom for nom, heures in CRENEAUX.items() if h in heures), None)


def urls_de(it: dict) -> set[str]:
    return {l["url"] for l in (it.get("liens") or []) if l.get("url")}


JOURS_MEMOIRE = 3          # un sujet déjà publié dans les 3 derniers jours (édition comprise) n'est pas republié sous un autre titre


def titres_recents(donnees: dict, etat: dict) -> list[str]:
    """Titres de ce qui est déjà sorti dans le flux (actualités et édition) pendant les JOURS_MEMOIRE derniers jours."""
    try:
        debut = (a.date_iso(donnees["genere_le"]) - dt.timedelta(days=JOURS_MEMOIRE - 1)).isoformat()
    except (ValueError, TypeError, KeyError):
        return []
    return [e["titre"] for e in etat.values() if e.get("titre") and e.get("vu") and date_paris(e) >= debut] + [n["titre"] for n in nouvelles_meteo(debut)]


def nouvelles_meteo(debut: str, sauf: str = "") -> list[dict]:
    """Les nouvelles montrées dans les carrousels météo depuis `debut` : {"id", "titre", "jour"} (sauf ceux du jour `sauf`)."""
    try:
        fiche = json.loads(METEO_JSON.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    liste = [{"id": "", "titre": t, "jour": fiche.get("date", "")} for t in fiche.get("titres") or []] + (fiche.get("precedentes") or [])
    return [n for n in liste if n["jour"] >= debut and n["jour"] != sauf]


# Mots de 5 lettres et plus qui ne disent rien du sujet (six premières lettres, comme mots_du_titre).
MOTS_VAGUES = {m[:6] for m in ("après avant contre entre selon encore depuis pendant toujours nouveau nouvelle nouveaux nouvelles premier première "
                               "ministre président présidente gouvernement annonce plusieurs personnes journée monde année années décembre janvier "
                               "février mars avril juillet septembre octobre novembre scénario pourquoi comment faire moins autre autres "
                               "trois quatre mille milliers million millions milliard milliards centaines dizaines morts mortes blessés").split()}
# Ni un nombre écrit en lettres ni « morts » : le 29 décembre 2026, « trois morts à Zaporijjia » passait pour une redite de « trois enfants à Lisieux »,
# et le bilan de Gaza (« 75 000 morts ») pour une redite d'Ebola (« 7 000 morts »).


MOTS_VAGUES = {unicodedata.normalize("NFD", m).encode("ascii", "ignore").decode() for m in MOTS_VAGUES} | {"noel", "emmanu", "donald"}      # un prénom et son nom ne comptent pas double
COURTS_VAGUES = {"dans", "pour", "avec", "plus", "cette", "leur", "tout", "tous", "sans", "sous", "vers", "chez", "deux", "trois", "mais", "unis", "elle", "elles", "noel", "vont", "sont"}


def mots_sujet(titre: str) -> set[str]:
    """Les mots qui disent le sujet d'un titre, sans accents : cinq lettres et plus, nombres, et noms propres de quatre lettres (« Kiev »,
    « Cuba », « Iran » étaient ignorés, et « frappée » ne valait pas « frappes » : l'attaque de Kiev revenait, 25 décembre 2026)."""
    plat = unicodedata.normalize("NFD", titre.replace("’", " ")).encode("ascii", "ignore").decode()
    mots = re.findall(r"\w+", re.sub(r"(?<=\d)[ .](?=\d{3}\b)", "", plat))          # « 75 000 » est un seul nombre
    return {m.lower()[:6] for m in mots if len(m) >= 5 or m.isdigit() or len(m) == 4 and m[0].isupper() and m.lower() not in COURTS_VAGUES} - MOTS_VAGUES


def fiche_principale(donnees: dict) -> dict[str, str]:
    """Pour chaque fiche, celle qui raconte le même événement et le représente (`doublon_de`) : publier l'une, c'est avoir publié les autres."""
    vers = {it["id"]: it.get("doublon_de") for items in donnees.get("jours", {}).values() for it in items}
    def tete(i):
        vus = set()
        while vers.get(i) and i not in vus:
            vus.add(i)
            i = vers[i]
        return i
    return {i: tete(i) for i in vers}


def meme_sujet(titre: str, autre: str, communs: int = 3) -> bool:
    """Deux titres racontent la même information, même tournés autrement : très proches, ou trois mots importants en commun
    (« SpaceX a limité Starlink en Ukraine » et « Ukraine : pourquoi SpaceX bride Starlink », publiés tous les deux le 24 décembre 2026)."""
    return a.proche(titre, autre) or len(mots_sujet(titre) & mots_sujet(autre)) >= communs


def meme_affaire(titre: str, autre: str) -> bool:
    """Plus sévère que `meme_sujet`, pour ce qui part sur les réseaux : deux mots du sujet en commun suffisent. Mieux vaut une nouvelle de
    moins qu'une affaire répétée d'un jour à l'autre (demande du propriétaire, 25 décembre 2026)."""
    x, y = mots_sujet(titre), mots_sujet(autre)
    communs = len(x & y)
    return communs >= 2 or bool(communs) and min(len(x), len(y)) >= 2 and communs / min(len(x), len(y)) >= .5 or a.proche(titre, autre)


def meme_recit(titre: str, texte: str, autre: str, autre_texte: str, communs: int = 6) -> bool:
    """Même affaire sous deux titres sans mots communs (« Cyberattaque au ministère de l'Intérieur » puis « Le ministère de l'Intérieur visé par
    deux piratages », 25 décembre 2026) : un mot du sujet partagé par les titres, et six au moins par les titres et leurs résumés."""
    return bool(texte and autre_texte and mots_sujet(titre) & mots_sujet(autre)
                and len(mots_sujet(f"{titre} {texte}") & mots_sujet(f"{autre} {autre_texte}")) >= communs)


def parle_au_public(it: dict) -> int:
    """De quoi départager deux actualités de même note (demande du propriétaire, 25 décembre 2026) : le nombre de médias, avec une avance
    pour ce qui concerne la France."""
    from climat_page import concerne_france
    return len(it.get("medias") or []) + (10 if concerne_france(it) else 0)


MEDIAS_IMPORTANTE, MEDIAS_FRANCE = 8, 3          # Instagram et Facebook : importance qui ne se discute pas
MEDIAS_THREADS, MEDIAS_THREADS_FRANCE = 5, 2     # Threads, où le rythme est plus soutenu (demande du propriétaire, 25 décembre 2026)


def incontestable(it: dict) -> bool:
    """Seules partent sur Instagram et Facebook les nouvelles dont l'importance ne se discute pas (demande du propriétaire, 25 décembre 2026) :
    majeures (note 5), ou importantes (note 4) et confirmées par la presse : huit médias, ou trois si elles concernent la France."""
    return importante(it, MEDIAS_IMPORTANTE, MEDIAS_FRANCE)


def importante(it: dict, medias_monde: int = MEDIAS_THREADS, medias_france: int = MEDIAS_THREADS_FRANCE) -> bool:
    """Ce qui peut partir sur Threads : la même importance (note 4 au moins), confirmée par un peu moins de médias."""
    from climat_page import concerne_france
    note, medias = it.get("note") or 0, len(it.get("medias") or [])
    return note >= 5 or note == 4 and medias >= (medias_france if concerne_france(it) else medias_monde)


def des_24h(donnees: dict) -> list[dict]:
    """Toutes les fiches complètes des dernières 24 heures : une nouvelle majeure peut manquer dans la tête de la page (25 décembre 2026 : la loi
    américaine sur les puces, note 5 et dix-huit médias, n'était jamais partie)."""
    import climat
    return [it for it in climat.dernieres_24h(donnees) if it.get("titre_fr") and it.get("en_clair") and not it.get("doublon_de") and not a.sans_sujet(it)
            and not it.get("titre_a_revoir")]          # titre encore douteux après tous les essais : la nouvelle ne part pas (27 décembre 2026)


MODELE_NOUVEAU = "deepseek/deepseek-v4-flash"      # choix du propriétaire, 29 décembre 2026 (docs/modeles-openrouter.md)
JOURS_LUS = 5                # publications des cinq derniers jours, relues avec les candidates
CONSIGNE_NOUVEAU = """Tu choisis les nouvelles qu'un journal français envoie sur Threads. Le lecteur a déjà lu les publications de la liste DÉJÀ PUBLIÉ.
Pour chaque nouvelle de la liste CANDIDATES, une seule question : apprend-elle à ce lecteur un fait nouveau et important ?
- "nouveau" : un événement qu'aucune publication ne raconte, ou une étape concrète d'une affaire déjà racontée : une décision qui s'applique, une rupture, un vote, une arrestation, un bilan nettement plus lourd, une conséquence directe pour les gens.
- "repetition" : le même événement raconté autrement, même avec un détail ou un chiffre de plus ; et toujours, dans une affaire déjà racontée : une réaction, une condamnation, un soutien, une déclaration, une menace, une justification, une manifestation, une analyse, un rappel.
Si plusieurs candidates racontent le même fait, une seule est "nouveau", la plus claire.
Dans "ordre", classe les "nouveau" : d'abord l'effet sur la vie des gens et le nombre de personnes touchées, la France à égalité devant ; alterne les affaires, jamais deux de suite sur la même.
Réponds en JSON : {"avis":[{"n":1,"avis":"nouveau"|"repetition","raison":"dix mots au plus"}],"ordre":[numéros]}"""


def importantes(donnees: dict, etat: dict) -> list[dict]:
    """Les nouvelles assez importantes dont ni la fiche ni les articles ne sont déjà partis, de la plus à la moins importante."""
    principale = fiche_principale(donnees)
    ids = {i for e in etat.values() for i in (e["id"], principale.get(e["id"], e["id"]))}      # une fiche regroupée depuis compte aussi
    urls = set().union(*(set(e.get("urls") or ()) for e in etat.values())) if etat else set()
    tete = diff.choix_du_jour(donnees, a.NB_TOP)
    vues = {it["id"] for it in tete}
    out = [it for it in tete + [x for x in des_24h(donnees) if x["id"] not in vues]
           if it["id"] not in ids and not urls_de(it) & urls and importante(it) and not a.hors_actualite(it.get("titre_fr") or it["titre"])]
    return sorted(out, key=lambda x: (-(x.get("note") or 0), -parle_au_public(x)))     # les notes 4 et 5 d'abord ; à note égale, ce qui parle le plus au public français


_juge: dict = {}          # le choix du passage : {"passage", "ids" jugés, "ordre" retenu}


def candidates(donnees: dict, etat: dict, appel=None) -> list[dict]:
    """Les actualités à envoyer, dans l'ordre. Une seule règle (propriétaire, 29 décembre 2026) : la nouvelle apprend-elle un fait nouveau par rapport
    à ce que nous avons publié ? Le modèle lit les textes ; comparer des mots bloquait de vraies nouvelles et demandait sans cesse une exception.
    S'il ne répond pas, la comparaison de mots sert de secours : les réseaux ne s'arrêtent pas."""
    liste = importantes(donnees, etat)
    if appel is None and os.environ.get("OPENROUTER_API_KEY"):
        # La question n'est posée qu'une fois par passage : posée deux fois, la seconde réponse a laissé passer une répétition (29 décembre 2026).
        par_id = {it["id"]: it for it in liste}
        if _juge.get("passage") == donnees["genere_le"] and set(par_id) <= _juge["ids"]:
            return [par_id[i] for i in _juge["ordre"] if i in par_id]
        appel = a._appel_modele(MODELE_NOUVEAU, os.environ["OPENROUTER_API_KEY"])
    if liste and appel:
        try:
            choix = faits_nouveaux(liste, donnees, etat, appel)
            _juge.update(passage=donnees["genere_le"], ids={it["id"] for it in liste}, ordre=[it["id"] for it in choix])
            return choix
        except Exception as err:  # noqa: BLE001
            print(f"::warning::Réseaux : fait nouveau ou répétition, le modèle n'a pas répondu ({type(err).__name__}) ; comparaison des mots à la place")
    return sans_mots_communs(liste, donnees, etat)


def faits_nouveaux(liste: list[dict], donnees: dict, etat: dict, appel) -> list[dict]:
    debut = (a.date_iso(donnees["genere_le"]) - dt.timedelta(days=JOURS_LUS - 1)).isoformat()
    publies = [(date_paris(e), e["titre"], e.get("texte") or "") for e in etat.values()
               if e.get("titre") and e.get("vu") and date_paris(e) >= debut and not str(e.get("id", "")).startswith(("meteo-", "carrousel"))]
    publies += [(n["jour"], n["titre"], "") for n in nouvelles_meteo(debut)]
    rep = appel(CONSIGNE_NOUVEAU + "\n\nDÉJÀ PUBLIÉ\n" + "\n".join(f"- ({j}) {t} — {x[:220]}" for j, t, x in sorted(publies))
                + "\n\nCANDIDATES\n" + "\n".join(f"{n}. {it.get('titre_fr') or it['titre']} — {(it.get('en_clair') or '')[:260]}" for n, it in enumerate(liste, 1)))
    avis = {x["n"]: x for x in rep["avis"] if isinstance(x.get("n"), int) and 1 <= x["n"] <= len(liste)}
    if len(avis) < len(liste) / 2:
        raise ValueError("réponse incomplète")
    nouvelles = [n for n, x in avis.items() if x.get("avis") == "nouveau"]
    ordre = [n for n in dict.fromkeys(rep.get("ordre") or []) if n in nouvelles]
    ordre += [n for n in sorted(nouvelles) if n not in ordre]
    for n, x in sorted(avis.items()):
        print(f"[reseaux] {'fait nouveau' if n in ordre else 'répétition'} : {(liste[n - 1].get('titre_fr') or liste[n - 1]['titre'])[:90]} ({x.get('raison', '')})")
    return [liste[n - 1] for n in ordre]


def sans_mots_communs(liste: list[dict], donnees: dict, etat: dict) -> list[dict]:
    """Le secours : jamais un sujet dont les mots ressemblent à ceux d'une publication récente, ni deux nouvelles voisines du même lot."""
    vus = titres_recents(donnees, etat)
    recits = [(e["titre"], e["texte"]) for e in etat.values() if e.get("titre") in vus and e.get("texte")]
    out = []
    for it in liste:
        titre, texte = it.get("titre_fr") or it["titre"], it.get("en_clair") or ""
        if any(meme_affaire(titre, t) for t in vus) or any(meme_recit(titre, texte, t, x) for t, x in recits):
            continue
        vus.append(titre)
        recits.append((titre, texte))
        out.append(it)
    return out


def places(etat: dict, jour: str, creneau: str) -> int:
    """Combien d'actualités ce créneau peut encore ajouter : NB_PAR_CRENEAU moins celles déjà prises à ce créneau. La météo du soir ne
    compte pas : elle s'ajoute aux actualités."""
    return NB_PAR_CRENEAU.get(creneau, 2) - sum(1 for e in etat.values() if e.get("jour") == jour and e.get("creneau") == creneau
                                                and not str(e.get("id", "")).startswith("meteo-"))


def retenues(donnees: dict, etat: dict, jour: str, creneau: str) -> list[dict]:
    """Les actualités à ajouter à ce créneau (avant contrôle de la photo) : les plus importantes, au plus `places`."""
    return candidates(donnees, etat)[:max(places(etat, jour, creneau), 0)]


MODELE_NAISSANCE = "google/gemini-3.7-flash"   # date de naissance pour les cartes de décès
ESSAIS_PHOTO = 8             # articles de la fiche regardés au plus
AGRANDI_ACCEPTABLE = 1.2     # en dessous de cet agrandissement, la photo est nette : inutile de chercher mieux


def agrandissement(photo: Path) -> float:
    """De combien la photo doit être agrandie pour remplir son cadre (1080 x 1150) : plus c'est grand, plus elle est pixelisée."""
    try:
        from PIL import Image
        with Image.open(photo) as im:
            return max(1080 / im.size[0], 1150 / im.size[1])
    except Exception:  # noqa: BLE001 — sans mesure, la première photo reste
        return 1.0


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


def note_photo(photo: Path) -> float:
    """Plus c'est petit, mieux c'est : l'agrandissement nécessaire, doublé quand plusieurs personnes sont au premier plan, triplé
    quand la photo est trop sombre (elle ne sert alors que si aucun autre article n'en a de meilleure)."""
    n = agrandissement(photo)
    if trop_sombre(photo):
        n = max(n, 1.0) * 3
    if floue(photo):
        n = max(n, 1.0) * 3
    try:
        import point_focal
        from PIL import Image
        with Image.open(photo) as im:
            if point_focal.nombre_de_visages(im) > 1:
                return max(n, 1.0) * 2
    except Exception:  # noqa: BLE001
        pass
    return n


def est_hommage(it: dict) -> bool:
    sys.path.insert(0, str(ROOT / "scripts" / "social"))
    import generate_actualite_image as g
    return any(g.est_deces(it.get(c) or "") for c in ("titre_court", "titre_fr", "titre"))


def annees_de(it: dict, jour: str, appel=None) -> str:
    """« 1930 – 2026 » pour un décès. La date de naissance vient du modèle et n'est gardée que si elle donne exactement
    l'âge annoncé par les articles le jour de la fiche ; sinon rien (la carte écrit « Disparition »)."""
    sys.path.insert(0, str(ROOT / "scripts" / "social"))
    import generate_actualite_image as g
    textes = [(it.get(c) or "").replace("\n", " ") for c in ("titre_fr", "titre_court", "titre", "en_clair")]
    age = next((int(m.group(1)) for m in map(g.DECES_AGE.search, textes) if m), None)
    if age is None:
        return ""
    try:
        if appel is None:
            cle = os.environ.get("OPENROUTER_API_KEY")
            if not cle:
                return ""
            appel = a._appel_modele(MODELE_NAISSANCE, cle)
        rep = appel("Ce titre annonce un décès : « " + next(t for t in textes if t) + " » (personne morte à "
                    f"{age} ans, le {jour} environ). Réponds en JSON : {{\"naissance\": \"AAAA-MM-JJ\"}}, la date de "
                    "naissance de cette personne, ou {\"naissance\": null} si tu n'en es pas certain.")
        ne = dt.date.fromisoformat(str(rep["naissance"]))
        mort = dt.date.fromisoformat(jour)
    except Exception:  # noqa: BLE001 : pas de date fiable, pas d'années
        return ""
    calcule = mort.year - ne.year - ((mort.month, mort.day) < (ne.month, ne.day))
    return f"{ne.year} – {mort.year}" if calcule == age else ""


def une_seule_personne(photo: Path) -> bool:
    """Pour un décès : la photo ne montre qu'une personne. Sans réponse du modèle, la détection locale des visages."""
    import point_focal
    n = point_focal.nombre_de_personnes(photo)
    if n is None:
        try:
            from PIL import Image
            with Image.open(photo) as im:
                n = point_focal.nombre_de_visages(im)
        except Exception:  # noqa: BLE001
            return False
    return n == 1


VERROU_BANQUE = threading.Lock()


PART_PORTRAIT = 9            # un visage d'au moins un neuvième de la largeur est un portrait


def photo_refusee(it: dict):
    """Le contrôle d'une photo pour cette nouvelle : ni titre ni logo d'un média dessus, ni scène dure pour une nouvelle rassurante."""
    import climat
    import point_focal
    rassurante = (climat.note_montree(it) or 0) >= 6
    morts = not est_hommage(it) and climat.bilan_morts(it.get("titre_fr") or it.get("titre") or "")

    def portrait(photo) -> bool:
        """Des morts, et une personne en gros plan : le lecteur la prendrait pour la victime ou le coupable (un homme politique pour
        l'explosion d'une mine en Inde, 26 décembre 2026)."""
        try:
            from PIL import Image
            with Image.open(photo) as im:
                return point_focal.visage(im, part=PART_PORTRAIT) is not None
        except Exception:  # noqa: BLE001 — photo illisible : les autres contrôles décident
            return False
    return lambda photo: bool(morts and portrait(photo)) or point_focal.texte_incruste(photo) or rassurante and point_focal.scene_dure(photo)


def meilleure_photo(it: dict, dest: Path, telecharger=None, lire=None, seule=une_seule_personne, prises: set | None = None) -> Path | None:
    """La photo la plus nette parmi celles des articles de la fiche. Celle de l'article le plus proche du titre est gardée
    si elle est assez grande ; sinon on regarde les autres, et le crédit suit la photo choisie.
    Avant tout cela : la photo libre de la banque, si le titre nomme un de ses sujets (jamais pour un décès)."""
    with VERROU_BANQUE:                                       # `prises` : photos déjà montrées dans la même publication
        libre = None if est_hommage(it) else banque_photos.choisir(it.get("titre_fr") or it["titre"], exclues=prises or ())
        if libre and prises is not None:
            prises.add(libre[0].name)
    if libre:
        dest.write_bytes(libre[0].read_bytes())
        it["image"], it["image_source"] = "", libre[1]          # le point focal de la photo du média ne vaut plus
        return dest
    telecharger = telecharger or telecharger_photo
    if lire is None:
        try:
            from press_images import fetch_og_image
            lire = lambda u: fetch_og_image(u, timeout=6)    # noqa: E731
        except Exception:  # noqa: BLE001
            lire = lambda u: ""                              # noqa: E731
    hommage = est_hommage(it)                                # décès : une seule personne sur la photo, sinon pas de photo
    retenue = telecharger(photo_grande(photo_de(it)), dest)
    refusee = photo_refusee(it)
    if retenue and (refusee(dest) or hommage and not seule(dest)):
        retenue = None
        dest.unlink(missing_ok=True)
    note = note_photo(dest) if retenue else 99.0
    if retenue and "overlay" in (it.get("image") or ""):     # logo du journal incrusté (The Guardian) : une autre photo si possible
        note = max(note, 1.0) * 3
    essai = dest.with_suffix(".essai")
    for lien in [l for l in liens_par_proximite(it) if not est_revue_de_presse(l)][:ESSAIS_PHOTO]:
        if note <= AGRANDI_ACCEPTABLE:
            break
        url = (lire(lien["url"]) or "").strip()
        if not a.image_valable(url) or not telecharger(photo_grande(url), essai):
            continue
        n = note_photo(essai) * (3 if "overlay" in url else 1)
        if n < note * 0.8 and not refusee(essai) and (not hommage or seule(essai)):   # il faut un vrai gain pour changer de photo
            essai.replace(dest)
            retenue, note = dest, n
            it["image"], it["image_source"] = url, lien.get("source") or ""
        essai.unlink(missing_ok=True)
    return retenue


def generer_images(donnees: dict, generer=None, etat: dict | None = None, creneau: str = "matin") -> list[tuple[str, dict, Path]]:
    """Image de chaque actualité retenue à ce créneau (créée si absente). Retourne (jour, actualité, fichier).

    Contrôle : une actualité sans photo exploitable n'est pas diffusée (la photo manquante donnerait une image vide sur Facebook et
    Instagram). Elle laisse sa place à la suivante, et sera retentée au passage suivant."""
    if generer is None:
        sys.path.insert(0, str(ROOT / "scripts" / "social"))
        import generate_actualite_image as g
        generer = g.generer
    etat = etat or {}
    jour = a.date_iso(donnees["genere_le"]).isoformat()
    DOSSIER.mkdir(parents=True, exist_ok=True)
    restant = max(places(etat, jour, creneau), 0)
    sortie = []
    for it in candidates(donnees, etat):
        if len(sortie) >= restant:
            break
        fichier = DOSSIER / nom_image(jour, it)
        if not fichier.exists():
            tmp = DOSSIER / (fichier.stem + ".photo")
            photo = meilleure_photo(it, tmp)
            if not photo:
                print(f"[reseaux] sans photo exploitable, non diffusée (retentée au prochain passage) : {it['id'][:50]}")
                continue
            try:
                data = donnees_image(it)
                if data.get("deces"):
                    data["annees"] = annees_de(it, jour)
                generer(data, fichier, photo)
            except Exception as err:  # noqa: BLE001
                print(f"[reseaux] image non produite ({type(err).__name__}) : {it['id'][:50]}")
            finally:
                tmp.unlink(missing_ok=True)
        if fichier.exists():
            sortie.append((jour, it, fichier))
    return sortie


FEED_EDITION = ROOT / "feed.xml"
PHOTOS_EDITION = ROOT / "assets" / "social" / "topic-images"
RUBRIQUE_EDITION = "Scénario du jour"


def lire_edition(feed: Path = FEED_EDITION) -> dict | None:
    """Dernière édition publiée dans feed.xml : titre, question posée, lien, date. None si le flux est illisible."""
    try:
        import xml.etree.ElementTree as ET
        item = ET.parse(feed).getroot().find("channel/item")
        guid = item.findtext("guid") or ""
        jour = guid.removeprefix("scenario-")
        dt.date.fromisoformat(jour)
        return {"jour": jour, "titre": (item.findtext("title") or "").strip(), "question": (item.findtext("comments") or "").strip(),
                "lien": (item.findtext("link") or a.URL).strip(), "quand": email.utils.parsedate_to_datetime(item.findtext("pubDate"))}
    except Exception as err:  # noqa: BLE001 — jamais bloquant : le flux garde ses actualités
        print(f"[reseaux] édition du jour ignorée ({type(err).__name__})")
        return None


APERCUS_EDITION = ROOT / "editorial-previews"
# Matière de l'édition (balise <meta name="domain"> de sa page) → libellé court, le même que sur les cartes et la page Éditions.
MATIERES_EDITION = {"economie-entreprises": "Économie", "economie-mondiale": "Économie", "economie": "Économie", "geopolitique": "Géopolitique", "politique-institutions": "Politique",
                    "international": "International", "sciences-environnement": "Sciences", "sciences": "Sciences",
                    "tech-numerique": "Tech", "culture-divertissement": "Culture", "culture": "Culture", "sport": "Sport"}
ARCHIVES_EDITION = ROOT / "archives"


def matiere_edition(jour: str) -> str:
    """Matière de l'édition (Politique, Économie…), lue dans sa page d'archive ; vide si la page ou la balise manque."""
    try:
        texte = (ARCHIVES_EDITION / f"{jour}.html").read_text(encoding="utf-8")
    except OSError:
        return ""
    m = re.search(r'<meta name="domain" content="([^"]+)"', texte)
    return MATIERES_EDITION.get(m.group(1), "") if m else ""


def contenu_edition(jour: str) -> dict:
    """Contenu de l'édition du jour (editorial-previews/{jour}.content.json) ; vide s'il est absent ou illisible."""
    try:
        return json.loads((APERCUS_EDITION / f"{jour}.content.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def donnees_image_edition(ed: dict) -> tuple[dict, Path | None]:
    """Mêmes données qu'une actualité (même gabarit, même écriture) : rubrique « Scénario du jour », étiquette dorée, titre, phrase
    d'explication de l'édition. C'est la première image du carrousel."""
    photo, credit = PHOTOS_EDITION / f"{ed['jour']}.jpg", ""
    try:
        credit = json.loads((PHOTOS_EDITION / f"{ed['jour']}.json").read_text(encoding="utf-8")).get("photographer") or ""
    except (OSError, ValueError):
        pass
    if not photo.exists():
        photo = None
    contenu = contenu_edition(ed["jour"])
    resume = re.sub(r"\s+", " ", str((contenu.get("enjeu_en_clair") or {}).get("lead") or "")).strip()
    donnees = {"style": "actu", "title": ed["titre"], "rubrique": RUBRIQUE_EDITION, "tag": etiquette_edition(ed, contenu),
               "resume": resume, "credit": f"{credit} / Pexels" if credit else "Pexels"}
    return donnees, photo


def etiquette_edition(ed: dict, contenu: dict) -> str:
    """L'étiquette dorée du scénario : le thème précis de sa question (« Cybersécurité »), sinon sa matière. « Sciences » sert aussi de
    fourre-tout : on y regarde en plus la phrase d'explication (25 décembre 2026 : un piratage était étiqueté « Sciences »)."""
    matiere = matiere_edition(ed["jour"])
    textes = [ed["titre"]] + ([sans_balises((contenu.get("enjeu_en_clair") or {}).get("lead"))] if matiere == "Sciences" else [])
    for texte in textes:
        theme = themes.theme_local({"titre_fr": texte})
        if theme in THEMES_DURABLES:
            return theme
    return matiere


def suites_edition(contenu: dict) -> list[dict]:
    """Les trois scénarios de l'édition, dans l'ordre du site ; vide s'il en manque un ou si une probabilité est illisible."""
    cartes = contenu.get("cards") or {}
    try:
        return [{"pct": int(cartes[b]["pct"]), "titre": sans_balises(cartes[b]["h3"])}
                for b in ("favorable", "stable", "degrade") if sans_balises(cartes[b]["h3"])]
    except (KeyError, TypeError, ValueError):
        return []


def sans_balises(texte) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", str(texte or "")))).strip()


APPEL_EDITION = "Notre réponse en 3 cartes"


def images_suivantes_edition(contenu: dict, textes: dict) -> list[dict]:
    """La suite du carrousel de l'édition (choix du propriétaire, 28 décembre 2026) : le contexte, ce qu'il faut savoir, puis la question et
    notre réponse, sur fond clair comme les décryptages. `textes` : cartes_scenario.ecrire. Vide sans réponse oui ou non : l'image seule."""
    r, c, s = contenu.get("reponse"), textes.get("contexte") or {}, textes.get("savoir") or {}
    if not r or not c.get("texte") or not s.get("faits"):
        return []
    commun = {"style": "actu", "fiche": True, "explique": True, "rubrique": RUBRIQUE_EDITION, "credit": ""}
    return [{**commun, "suivant": True, "tag": "Le contexte", "title": c.get("titre") or "", "resume": c["texte"]},
            {**commun, "suivant": True, "tag": "À savoir", "title": s.get("titre") or "", "resume": "\n".join(s["faits"])},
            {**commun, "tag": "Notre réponse", "title": sans_balises(contenu.get("question_text")), "resume": textes.get("raison") or "",
             "reponse": f"{r['mot'].capitalize()}, à {r['pct']}{NBSP}%"}]


RUBRIQUE_PUB = "Le podcast"
SPOTIFY_URL = "https://open.spotify.com/show/1eycE00I2egdNO50oqeDFQ"
PUB_TITRE = "Écoutez Scénario sur Spotify"
PHOTO_PUB = ROOT / "assets" / "social" / "pub-spotify-photo.jpg"      # photo libre (Pexels, Burst) : une personne qui écoute, casque sur les oreilles
CREDIT_PUB = "Burst / Pexels"
NBSP = "\u00a0"
# Make ajoute lui-même la fin du message : « 👉 Lire : {lien de l'entrée} » sur Facebook (le lien Spotify, cliquable) et
# « Lien en bio pour tout lire sur lesscenarios.fr » sur Instagram. Le texte ne répète donc pas l'adresse.
PUB_TEXTE = ("Chaque jour, une question d'actualité et trois évolutions possibles, racontées en quelques minutes. "
             "🎧 Le podcast Scénario est sur Spotify.")


def ajouter_pub_spotify(etat: dict, quand: dt.datetime, creneau: str | None, generer=None) -> Path | None:
    """Une publication par mois qui invite à écouter le podcast sur Spotify : au premier passage du soir du mois, une seule fois
    (l'état se souvient du mois). Image au même format que les actualités ; elle ne compte dans aucun créneau.
    Renvoie le fichier image ajouté, ou None."""
    if creneau != "soir":
        return None
    local = quand.astimezone(PARIS)
    mois, jour = local.strftime("%Y-%m"), local.date().isoformat()
    if any(e.get("id") == f"spotify-{mois}" for e in etat.values()):
        return None
    fichier = DOSSIER / f"{jour}-ecoutez-scenario-spotify.jpg"
    if not fichier.exists():
        if generer is None:
            sys.path.insert(0, str(ROOT / "scripts" / "social"))
            import generate_actualite_image as g
            generer = g.generer
        DOSSIER.mkdir(parents=True, exist_ok=True)
        try:
            generer({"title": PUB_TITRE, "rubrique": RUBRIQUE_PUB, "tag": "Chaque matin", "icone": "spotify", "credit": CREDIT_PUB,
                     "focus": [50, 33]}, fichier, PHOTO_PUB if PHOTO_PUB.exists() else None)
        except Exception as err:  # noqa: BLE001
            print(f"[reseaux] image Spotify non produite ({type(err).__name__})")
            return None
    etat[fichier.name] = {"id": f"spotify-{mois}", "jour": jour, "vu": quand.isoformat(), "creneau": "pub",
                          "titre": PUB_TITRE, "texte": PUB_TEXTE, "categorie": RUBRIQUE_PUB, "lien": SPOTIFY_URL, "urls": []}
    return fichier


RUBRIQUE_ANNONCE = "Nouveauté"
ANNONCES = [
    {"id": "annonce-design", "jour": "2026-12-30", "fichier": "2026-12-30-nouveau-design.jpg", "titre": "Scénario fait peau neuve",
     "texte": ("Le site se lit maintenant comme un journal, sur téléphone comme sur ordinateur.\n\n"
               "L'actualité : les nouvelles importantes en premier, résumées simplement.\n"
               "Le scénario : chaque jour, une question et notre réponse.\n"
               "On rembobine : sept jours à feuilleter, puis un quiz.\n\n"
               "Bonnes fêtes à tous ! Rien n'est écrit à l'avance… La suite, c'est à vous de l'écrire."),
     "lien": "https://lesscenarios.fr/", "reseaux": ["threads", "facebook", "instagram"],
     "credit": "Fernando Frazão / Agência Brasil (CC BY 2.0), Marina Endzhirgli / Pexels"},
]


def ajouter_annonces(etat: dict, quand: dt.datetime) -> list[Path]:
    """Les annonces du site : chacune une seule fois, le jour prévu (l'état se souvient de l'identifiant). Les images sont faites à part
    (scripts/social/generate_annonce_design.js) ; sans elles, rien n'est ajouté. Suite du carrousel : même nom, « -2 » à « -5 »."""
    ajoutees = []
    for an in ANNONCES:
        fichier = DOSSIER / an["fichier"]
        if quand.astimezone(PARIS).date().isoformat() != an["jour"] or any(e.get("id") == an["id"] for e in etat.values()) or not fichier.exists():
            continue
        etat[fichier.name] = {"vu": quand.isoformat(), "creneau": "pub", "categorie": RUBRIQUE_ANNONCE, "urls": [], **{k: v for k, v in an.items() if k != "fichier"}}
        ajoutees.append(fichier)
    return ajoutees


RUBRIQUE_CARROUSEL = "Carrousel"     # Make reconnaît cette rubrique et publie le carrousel (carrousel.json) au lieu d'une seule photo
CARROUSEL_JSON = ROOT / "carrousel.json"
DOSSIER_CARROUSEL = ROOT / "assets" / "social" / "carrousel"


def ajouter_carrousel(etat: dict, quand: dt.datetime, creneau: str | None) -> Path | None:
    """Le carrousel « On rembobine » du dimanche (fabriqué juste avant par carrousel.py) : une entrée au créneau du soir, la
    plus ancienne du créneau pour que Make la prenne au premier passage du soir. Elle occupe une des places du soir.
    Sa photo est la couverture du carrousel. Renvoie le fichier image, ou None."""
    jour = quand.astimezone(PARIS).date().isoformat()
    if creneau != "soir" or not CARROUSEL_JSON.exists():
        return None
    car = json.loads(CARROUSEL_JSON.read_text(encoding="utf-8"))
    ident = f"carrousel-{jour}"
    if car.get("date") != jour or any(e.get("id") == ident for e in etat.values()):
        return None
    couverture = DOSSIER_CARROUSEL / jour / "00-couverture.jpg"
    if not couverture.exists():
        return None
    fichier = DOSSIER / f"{jour}-carrousel.jpg"
    DOSSIER.mkdir(parents=True, exist_ok=True)
    fichier.write_bytes(couverture.read_bytes())
    texte = car.get("texte") or car.get("legende", "").split(" Lien en bio")[0].strip()
    etat[fichier.name] = {"id": ident, "jour": jour, "vu": (quand - dt.timedelta(seconds=1)).isoformat(), "creneau": creneau,
                          "titre": f"On rembobine\u00a0: les {len(car.get('titres', []))} actus de la semaine", "texte": texte, "suite": car.get("suite", ""), "credit": car.get("credit", ""),
                          "categorie": RUBRIQUE_CARROUSEL, "lien": a.URL, "urls": []}
    return fichier


METEO_JSON = ROOT / "data" / "meteo-pub.json"          # écrit par scripts/social/generate_meteo_pub.py au passage du soir
DOSSIER_METEO = ROOT / "assets" / "social" / "meteo"


def ajouter_meteo(etat: dict, quand: dt.datetime, creneau: str | None) -> Path | None:
    """« La météo de l'actu » du soir : ses images (une par zone) publiées en carrousel. Make réutilise sa branche « Carrousel » : on écrit
    carrousel.json et une entrée de cette rubrique. Pas le dimanche, réservé au carrousel de la semaine. Elle s'ajoute aux
    actualités du soir. Renvoie la première image, ou None."""
    local = quand.astimezone(PARIS)
    jour = local.date().isoformat()
    if creneau != "soir" or local.weekday() == 6 or not METEO_JSON.exists():
        return None
    meteo = json.loads(METEO_JSON.read_text(encoding="utf-8"))
    ident = f"meteo-{jour}"
    images = [DOSSIER_METEO / f"{jour}-{n}.jpg" for n in range(1, meteo.get("images", 3) + 1)]
    if meteo.get("date") != jour or any(e.get("id") == ident for e in etat.values()) or not all(f.exists() for f in images):
        return None
    urls = [f"{diff.SITE}assets/social/meteo/{f.name}" for f in images]
    CARROUSEL_JSON.write_text(json.dumps({
        "date": jour, "legende": f"{meteo['titre']}\n\n{meteo['texte']}\n\nLien en bio\u00a0: lesscenarios.fr", "titres": meteo["titres"],
        "files": [{"media_type": "IMAGE", "image_url": u} for u in urls], "photos": [{"url": u, "type": "url"} for u in urls],
    }, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    fichier = DOSSIER / f"{jour}-meteo.jpg"
    DOSSIER.mkdir(parents=True, exist_ok=True)
    fichier.write_bytes(images[0].read_bytes())
    etat[fichier.name] = {"id": ident, "jour": jour, "vu": (quand - dt.timedelta(seconds=1)).isoformat(), "creneau": creneau,
                          "titre": meteo["titre"], "texte": meteo["texte"], "suite": meteo.get("suite", ""), "credit": meteo.get("credit", ""), "categorie": RUBRIQUE_CARROUSEL,
                          "lien": f"{diff.SITE}climat.html", "urls": []}
    return fichier


AGE_MAX_EDITION = dt.timedelta(hours=5)     # au-delà, l'édition est déjà publiée (Make ignore ce qui a plus de 6 h) : inutile de la remettre dans le flux


def texte_edition(ed: dict, raison: str = "") -> str:
    """Texte de la publication : la question, notre réponse et sa raison, puis une question aux lecteurs (28 décembre 2026). Sans réponse oui
    ou non : l'enjeu et les trois scénarios avec leur probabilité ; sans eux, la question de l'édition."""
    contenu = contenu_edition(ed["jour"])
    r = contenu.get("reponse")
    if r:
        return (f"{sans_balises(contenu.get('question_text')) or ed['question']}\n\nNotre réponse{NBSP}: {r['mot']}, à {r['pct']}{NBSP}%. {raison or r.get('raison') or ''}".rstrip()
                + f"\n\nEt vous, que répondez-vous{NBSP}?")
    suites = suites_edition(contenu)
    if len(suites) != 3:
        return ed["question"]
    enjeu = sans_balises((contenu.get("enjeu_en_clair") or {}).get("lead")) or ed["question"]
    liste = "\n".join(f"{s['pct']}{NBSP}%{NBSP}: {s['titre']}" for s in suites)
    return (f"{enjeu}\n\nTrois suites possibles{NBSP}:\n{liste}\n\nLaquelle de ces trois suites vous paraît la plus probable{NBSP}?\n\n"
            "Estimations de Scénario.")


def ajouter_edition(etat: dict, jour: str, generer=None, feed: Path = FEED_EDITION, quand: dt.datetime | None = None) -> Path | None:
    """Ajoute l'édition du jour au flux des réseaux (une seule fois), avec son image au même format que les actualités.
    Elle garde l'heure de sa publication (6 h) : elle passe donc avant les actualités du matin. Renvoie le fichier image ajouté, ou None."""
    ed = lire_edition(feed)
    if not ed or ed["jour"] != jour or not ed["titre"]:
        return None
    if (quand or maintenant()) - ed["quand"] > AGE_MAX_EDITION:        # plus de 5 h : elle ne servirait qu'à occuper un passage de Make
        return None
    fichier = DOSSIER / f"{jour}-scenario-du-jour.jpg"
    if fichier.name in etat:
        return None
    contenu, textes = contenu_edition(jour), {}
    if not fichier.exists():
        if generer is None:
            sys.path.insert(0, str(ROOT / "scripts" / "social"))
            import generate_actualite_image as g
            generer = g.generer
        d, photo = donnees_image_edition(ed)
        textes = cartes_scenario.ecrire(contenu) if contenu.get("reponse") else {}
        cartes = images_suivantes_edition(contenu, textes)
        if cartes:
            d.update(appel=APPEL_EDITION, avancement=1 / (len(cartes) + 1))
        DOSSIER.mkdir(parents=True, exist_ok=True)
        try:
            for n, carte in enumerate(cartes, 2):      # envoi_buffer.py joint ces images dans l'ordre
                generer({**carte, "avancement": n / (len(cartes) + 1)}, fichier.with_name(f"{fichier.stem}-{n}.jpg"), photo)
            generer(d, fichier, photo)
        except Exception as err:  # noqa: BLE001
            print(f"[reseaux] image de l'édition non produite ({type(err).__name__})")
            return None
    etat[fichier.name] = {"id": f"edition-{jour}", "jour": jour, "vu": ed["quand"].isoformat(), "creneau": "edition",
                          "titre": ed["titre"], "texte": texte_edition(ed, textes.get("raison") or ""), "categorie": RUBRIQUE_EDITION, "lien": ed["lien"], "urls": []}
    return fichier


RUBRIQUE_ACTU = "L'actualité"
RUBRIQUE_DECRYPTAGE = "Décryptage"


def reseaux_servis(nom: str, e: dict) -> set[str]:
    """Les réseaux qui ont reçu (ou vont recevoir) une entrée : ceux de Buffer, sinon ceux prévus pour elle."""
    sys.path.insert(0, str(ROOT / "scripts" / "social"))
    import envoi_buffer
    try:
        envois = json.loads(envoi_buffer.ETAT.read_text(encoding="utf-8")).get("envois", {})
    except (OSError, ValueError):
        envois = {}
    partis = {r for g, f in envois.items() if g.split("#")[0] == f"reseaux-{nom}" for r, i in f["reseaux"].items() if i != "retirée"}
    return partis | set(envoi_buffer.reseaux_de(e, date_iso_de(e)))


def date_iso_de(e: dict) -> dt.date:
    return dt.date.fromisoformat(str(e.get("jour") or date_paris(e))[:10])


def ajouter_decryptage(etat: dict, quand: dt.datetime, generer=None, articles: list[dict] | None = None) -> list[Path]:
    """Les articles « Décryptage » du jour, une fois chacun, même gabarit d'image que les actualités ; en plus de celles du créneau.
    L'article automatique est limité à un par jour ; les autres sont demandés par le propriétaire (24 décembre 2026)."""
    jour = quand.astimezone(PARIS).date().isoformat()
    deja = {e.get("lien") for e in etat.values()}
    debut = (quand.astimezone(PARIS).date() - dt.timedelta(days=JOURS_MEMOIRE - 1)).isoformat()
    recents = [e for e in etat.values() if e.get("vu") and date_paris(e) >= debut]
    faits = []
    for d in (decryptage_publication.index() if articles is None else articles):
        if d["jour"] != jour or diff.SITE + d["chemin"] in deja:
            continue
        # Pas de doublon, réseau par réseau : l'article va seulement là où l'information n'est pas encore partie (propriétaire, 26 décembre 2026 :
        # un sujet passé sur Threads seul manquait aussi à Instagram et à Facebook).
        memes = [e for e in recents if e.get("id") == d.get("sujet") or set(e.get("urls") or ()) & set(d.get("liens") or ())
                 or any(meme_sujet(t, e.get("titre") or "") for t in (d["titre"], d.get("sujet_titre") or "") if t)]
        pris = set().union(*(reseaux_servis(nom, e) for nom, e in etat.items() if e in memes)) if memes else set()
        libres = [r for r in ("facebook", "threads", "instagram") if r not in pris or d.get("demande")]
        if libres and (fichier := _ajouter_un_decryptage(etat, quand, jour, d, generer)):
            etat[fichier.name]["reseaux"] = libres
            faits.append(fichier)
    return faits


def _ajouter_un_decryptage(etat: dict, quand: dt.datetime, jour: str, d: dict, generer) -> Path | None:
    nom = Path(d["chemin"]).stem.removeprefix(f"{jour}-")[:60]
    fichier = DOSSIER / f"{jour}-decryptage-{nom}.jpg"
    if not fichier.exists():
        if generer is None:
            sys.path.insert(0, str(ROOT / "scripts" / "social"))
            import generate_actualite_image as g
            generer = g.generer
        photo = ROOT / d["image"]
        DOSSIER.mkdir(parents=True, exist_ok=True)
        try:
            for n, c in enumerate(d.get("cartes") or [], 2):          # le carrousel explicatif : envoi_buffer.py joint ces images dans l'ordre
                generer({"style": "actu", "fiche": True, "explique": True, "suivant": n <= len(d["cartes"]), "avancement": n / (len(d["cartes"]) + 1), "rubrique": RUBRIQUE_DECRYPTAGE, "tag": f"{n - 1}/{len(d['cartes'])}", "title": c["titre"],
                         "resume": c["texte"], "credit": ""}, fichier.with_name(f"{fichier.stem}-{n}.jpg"), photo if photo.exists() else None)
            generer({"style": "actu", "title": d["titre"], "rubrique": RUBRIQUE_DECRYPTAGE, "tag": d["domaine"], "resume": d["chapeau"],
                     "credit": f"{d['credit']} / Pexels", "appel": f"Comprendre en {len(d['cartes'])} cartes" if d.get("cartes") else "",
                     "avancement": 1 / (len(d["cartes"]) + 1) if d.get("cartes") else 0}, fichier, photo if photo.exists() else None)
        except Exception as err:  # noqa: BLE001
            print(f"[reseaux] image du décryptage non produite ({type(err).__name__})")
            return None
    etat[fichier.name] = {"id": f"decryptage-{jour}-{nom}", "jour": jour, "vu": quand.isoformat(), "creneau": "decryptage", "titre": d["titre"],
                          "texte": d["chapeau"], "categorie": RUBRIQUE_DECRYPTAGE, "lien": diff.SITE + d["chemin"], "urls": sorted(d.get("liens") or [])}
    return fichier


def charger_etat(chemin: Path = ETAT) -> dict:
    try:
        return json.loads(chemin.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def maintenant() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0)


def mettre_a_jour_etat(etat: dict, images: list[tuple[str, dict, Path]], quand: dt.datetime, creneau: str | None = None) -> dict:
    """Date d'entrée dans le flux : la première fois qu'on voit l'image. Ne change plus ensuite."""
    for jour, it, fichier in images:            # de la plus importante à la moins importante
        rang = sum(1 for x in etat.values() if x.get("jour") == jour and x.get("creneau") == creneau and "rang" in x)
        e = etat.setdefault(fichier.name, {"id": it["id"], "jour": jour, "vu": quand.isoformat(), "creneau": creneau, "rang": rang})
        if "titre" not in e:
            e.update(fiche_de(it))
    return etat


def fiche_de(it: dict) -> dict:
    """Ce qu'il faut pour écrire l'entrée du flux, gardé avec l'image : la page regroupe et renomme parfois ses actualités
    d'un passage à l'autre (12 décembre) et l'entrée ne doit pas disparaître avec l'ancien identifiant."""
    titre = it.get("titre_fr") or it["titre"]
    return {"titre": titre, "texte": sans_redite(titre, it.get("en_clair") or ""),
            "phare": incontestable(it), "poids": [it.get("note") or 0, parle_au_public(it)],      # Instagram et Facebook (envoi_buffer.py)
            "categorie": a.DOMAINES.get(it.get("domaine"), ""), "sujet": etiquette_de(it), "lien": a.URL + "#n-" + it["id"],
            "urls": sorted(urls_de(it)), "credit": it.get("image_source") or ""}


def date_paris(e: dict) -> str:
    """Jour (heure de Paris) où l'entrée est arrivée dans le flux."""
    return dt.datetime.fromisoformat(e["vu"]).astimezone(PARIS).date().isoformat()


def rendre_flux(etat: dict, par_id: dict[str, dict], aujourdhui: str | None = None) -> str:
    """Le flux. Avec `aujourdhui` (AAAA-MM-JJ, heure de Paris), seules les entrées du jour y figurent : ce qui est arrivé la
    veille ou avant n'est jamais relu par Make, même s'il n'avait pas encore été publié. L'état, lui, garde tout (pas de doublon)."""
    entrees = [kv for kv in etat.items() if aujourdhui is None or date_paris(kv[1]) == aujourdhui]
    lignes = sorted(entrees, key=lambda kv: kv[1]["vu"], reverse=True)[:NB_FLUX]
    items = []
    for nom, e in lignes:
        fichier = DOSSIER / nom
        it = par_id.get(e["id"])
        fiche = e if "titre" in e else (fiche_de(it) if it else None)    # l'actualité peut avoir été renommée depuis
        if not fiche or not fichier.exists():
            continue
        titre, texte = fiche["titre"], fiche.get("texte", "")
        url_image = f"{diff.SITE}assets/social/actualite/{nom}"
        quand = dt.datetime.fromisoformat(e["vu"])
        items.append(
            "    <item>\n"
            f"      <title>{escape(titre)}</title>\n"
            f"      <link>{escape(fiche.get('lien') or a.URL)}</link>\n"
            f'      <guid isPermaLink="false">reseaux-{escape(nom)}</guid>\n'
            f"      <pubDate>{email.utils.format_datetime(quand)}</pubDate>\n"
            f"      <category>{escape(fiche.get('categorie') or '')}</category>\n"
            f"      <description>{escape(texte)}</description>\n"
            f"      <enclosure url={quoteattr(url_image)} length=\"{fichier.stat().st_size}\" type=\"image/jpeg\"/>\n"
            "    </item>")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">\n  <channel>\n'
            "    <title>Scénario — L'actualité pour les réseaux</title>\n"
            f"    <link>{a.URL}</link>\n"
            f'    <atom:link href="{FLUX_URL}" rel="self" type="application/rss+xml"/>\n'
            "    <description>Les actualités les plus importantes du jour, chacune avec son image prête à publier.</description>\n"
            "    <language>fr</language>\n"
            + "\n".join(items) + "\n  </channel>\n</rss>\n")


JOURS_IMAGES = 7             # une image envoyée aux réseaux y reste ; ici, elle est effacée une semaine après (demande du propriétaire, 25 décembre 2026)


def nettoyer(jour: str, dossiers: tuple = ()) -> int:
    """Efface les images fabriquées pour les réseaux il y a plus de JOURS_IMAGES jours (actualités, météo, carrousel). Seuls les noms qui
    commencent par une date sont concernés. L'état (data/reseaux.json) reste : c'est lui qui empêche les répétitions. Les cartes des éditions
    (assets/social/instagram) ne sont pas touchées : les pages archivées s'en servent comme image de partage."""
    limite = (a.date_iso(jour) - dt.timedelta(days=JOURS_IMAGES)).isoformat()
    vieux = [f for d in dossiers or (DOSSIER, DOSSIER_METEO, DOSSIER_CARROUSEL) if d.exists() for f in d.iterdir()
             if re.match(r"\d{4}-\d\d-\d\d", f.name) and f.name[:10] < limite]
    for f in vieux:
        shutil.rmtree(f) if f.is_dir() else f.unlink()
    return len(vieux)


def main(donnees: dict | None = None, generer=None, creneau_force: str | None = None) -> int:
    donnees = donnees or json.loads((ROOT / "data" / "actualite.json").read_text(encoding="utf-8"))
    etat = charger_etat()
    quand = maintenant()
    creneau = creneau_force or creneau_de(quand)
    carrousel = ajouter_carrousel(etat, quand, creneau)         # avant les actualités : il prend une des places du soir
    ajouter_meteo(etat, quand, creneau)                        # idem
    images = generer_images(donnees, generer, etat, creneau) if creneau else []
    etat = mettre_a_jour_etat(etat, images, quand, creneau)
    try:
        ajoutee = ajouter_edition(etat, a.date_iso(donnees["genere_le"]).isoformat(), generer, quand=quand)
    except Exception as err:  # noqa: BLE001 — une panne ici ne prive pas les réseaux du reste (29 décembre 2026 : rien n'était parti)
        ajoutee = None
        print(f"::error::Scénario du jour non ajouté aux réseaux : {type(err).__name__} : {err}")
    pub = ajouter_pub_spotify(etat, quand, creneau, generer)
    ajouter_annonces(etat, quand)
    ajouter_decryptage(etat, quand, generer)
    par_id = {it["id"]: it for j in donnees["jours"].values() for it in j}
    ETAT.parent.mkdir(parents=True, exist_ok=True)
    ETAT.write_text(json.dumps(etat, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    FLUX.write_text(rendre_flux(etat, par_id, quand.astimezone(PARIS).date().isoformat()), encoding="utf-8")
    print(f"Images de plus de {JOURS_IMAGES} jours effacées : {nettoyer(quand.astimezone(PARIS).date().isoformat())}")
    print(f"Écrit : feed-reseaux.xml ({len(images)} actualité(s) ajoutée(s){", plus l'édition du jour" if ajoutee else ""}{", plus la publication Spotify du mois" if pub else ""}{", plus le carrousel de la semaine" if carrousel else ""}, créneau : {creneau or 'aucun, rien à ajouter'})")
    return 0


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--creneau", choices=sorted(CRENEAUX), help="forcer le créneau (relance manuelle) ; sinon déduit de l'heure de Paris")
    raise SystemExit(main(creneau_force=ap.parse_args().creneau))
