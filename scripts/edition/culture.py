#!/usr/bin/env python3
"""« Monde & Culture » (nom choisi par le propriétaire, 31 décembre 2026) : œuvres, patrimoine, traditions, religions, langues et façons de vivre.
Ces nouvelles, peu urgentes, se perdaient en bas de L'actualité ; elles y restent, et cette page réunit les meilleures de la semaine.

À chaque passage de la veille, DeepSeek lit une seule fois chaque nouvelle récente et dit si elle fait découvrir quelque chose. Titre, résumé
et photo sont ceux de L'actualité, jamais réécrits ici. La plus belle ouvre la page et paraît sur l'accueil.

Usage : python3 scripts/edition/culture.py            réécrit la page et l'accueil, sans modèle"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import actualite as a  # noqa: E402
import dates_texte  # noqa: E402
import page_journal  # noqa: E402

ETAT, SORTIE, FILM = a.ROOT / "data" / "culture.json", a.ROOT / "culture.html", a.ROOT / "data" / "film.json"
URL = "https://lesscenarios.fr/culture.html"
NOM, CHAPEAU = "Monde & Culture", "Œuvres, traditions et patrimoine, cette semaine"
DESCRIPTION = "Œuvres, patrimoine, traditions, religions et langues : les nouvelles de la semaine qui font découvrir le monde."
START, END = "<!-- culture:start -->", "<!-- culture:end -->"
DOMAINES = ("culture-divertissement", "societe", "sciences-environnement")
LOT, PAR_JOUR, RANGEES = 25, 3, 6
# Une disparition compte quel que soit son domaine (propriétaire, 31 décembre 2026) ; le modèle écarte ensuite les victimes de faits divers.
DISPARITION = re.compile(r"(?i:\best (?:morte?|décédée?)\b|\bmeurt\b|[’']est éteinte?\b)|(?i:\b(?:mort|décès|disparition)) d(?:e |u |[’'])(?:l[’']ancien|[A-ZÀ-Ý])")
PASSAGER = re.compile(r"\b(?:hier|demain|aujourd['’]hui|ce soir|cette nuit|lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)\b", re.I)

CONSIGNE = """Tu choisis les nouvelles de la page « Monde & Culture » d'un site français. Elle fait découvrir le monde : œuvres, patrimoine, musées, archéologie, traditions, religions, langues, littérature, musique, artisanat, cuisine, façons de vivre d'un peuple.

Pose-toi une question : cette nouvelle fait-elle découvrir ce que des peuples ont créé, transmis, cru ou parlé ? `interet` va de 0 à 5 :
- 5 : événement culturel marquant et rare, qu'on a envie de raconter (un musée détruit par la guerre rouvre, un enfant intronisé chef religieux d'un pays)
- 4 : le lecteur découvre une œuvre, un lieu, une tradition, une langue ou une page d'histoire
- 3 : nouvelle plus modeste ou plus légère sur la culture ou la vie d'une société : ses rites, ses fêtes, ses institutions, ses usages (un chiot accueilli par le pape au Vatican, le débat sur le vrai pain au levain)
- disparition d'une personnalité (artiste, écrivain, sportif, scientifique, dirigeant, figure de la télévision, doyenne des Français…) : 5 si elle est connue dans le monde entier ou de presque tous les Français, 4 si elle a marqué son domaine ou son pays, 3 sinon ; `theme` : « Disparition ». La victime d'un accident, d'un crime ou d'une guerre n'en est pas une, et un anniversaire de mort non plus : 0
- 0 : tout le reste, même si c'est curieux ou touchant. Notamment : fait divers et accident, même avec un animal ; animaux, fossiles et évolution sans rapport avec les hommes ; portrait ou anecdote d'une personne ; politique, discours, guerre, justice ; vie des villes, transports, universités ; économie, classements et chiffres d'audience ; santé ; sport ; télévision, sortie de film, de série ou d'album ; polémique. Dans le doute, 0.
Le lecteur vit en France ou parle français : une petite histoire locale d'un autre pays vaut 0.
`lieu` : le nom du pays, sans sigle (« Mongolie », « République démocratique du Congo »), ou « Monde ». `theme` : un seul mot simple (« Religion », « Patrimoine », « Musique »…).

Réponds par un JSON, un élément par nouvelle, l'id recopié : {"items": [{"id": "...", "interet": 0, "lieu": "...", "theme": "..."}]}

NOUVELLES :
"""


def candidates(donnees: dict) -> list[dict]:
    """Les nouvelles de la semaine qui peuvent être montrées : titre, résumé, photo et article ; ni redite ni nouvelle dépassée."""
    vues, sortie = set(), []
    for jour in sorted(donnees["jours"], reverse=True):
        for it in donnees["jours"][jour]:
            if (it["id"] in vues or not (it.get("domaine") in DOMAINES or DISPARITION.search(it.get("titre_fr") or "")) or it.get("doublon_de") or it.get("incoherent") or it.get("depassee")
                    or not (it.get("titre_fr") and it.get("en_clair") and it.get("liens"))):
                continue
            vues.add(it["id"])
            sortie.append(it)
    return sortie


CONSIGNE_REVUES = """Ces titres viennent de revues et de rubriques spécialisées, parfois en anglais. Ne garde que ce qu'on raconterait à des amis qui ne lisent pas ces revues : un fait précis (une découverte, une ouverture, un retour, une première, une disparition). Vaut toujours 0 : critique, classement ou bilan de l'année, sélection, agenda, entretien, conseil, sortie ou promotion, marché de l'art, nomination, querelle interne.
Vaut aussi 0 : ce qui raconte la même chose qu'une nouvelle déjà publiée :
"""

FINALE = """Choisis les six plus belles nouvelles pour la page culture d'un site français grand public, de la meilleure à la moins bonne. Chacune doit :
- annoncer un fait arrivé ces jours-ci et déjà clair dans le titre (découverte, ouverture, retour d'une œuvre, première, fête, disparition d'une personne connue) ; ni émission, ni vidéo, ni portrait, ni explication d'une œuvre ou d'une époque ;
- étonner ou émouvoir quelqu'un qui ne connaît rien au sujet ;
- intéresser un lecteur en France ou francophone, jamais une affaire locale d'un autre pays ;
- parler d'un autre pays et d'un autre domaine que les précédentes (musique, patrimoine, religion, archéologie, livres, société…), sans jamais reprendre une nouvelle déjà publiée.
S'il n'y en a pas six, donnes-en moins. Réponds par un JSON : {"items": [{"id": "..."}]}

DÉJÀ PUBLIÉES :
"""


def reperer(sujets: list[dict], appel=None) -> list[str]:
    """Parmi les sujets d'un seul média, ceux qui méritent une place dans la veille : une première lecture garde l'intérêt 4 ou 5, une finale les compare.
    Jamais bloquant : sans modèle, la veille continue sans eux."""
    if appel is None:
        if not os.environ.get("OPENROUTER_API_KEY"):
            return []
        appel = a._appel_modele(a.MODELE, os.environ["OPENROUTER_API_KEY"])
    connues = [it for jour in a.charger_json(a.HISTORIQUE, {"jours": {}})["jours"].values() for it in jour]
    lus, etat = {l["url"] for it in connues for l in it.get("liens") or []}, lire()
    sujets = [s for s in sujets if not lus & set(s["liens"])]
    deja = "\n".join(f'- {it["titre_fr"]}' for it in connues if it.get("titre_fr") and (etat.get(it["id"], {}).get("interet") or DISPARITION.search(it["titre_fr"])))

    def juger(lot: list[dict]) -> list[dict]:
        texte = "\n".join(f'- id : {s["id"]}\n  {s["titre"]}. {s["resume"][:200]}' for s in lot)
        return a.elements_reponse(appel(CONSIGNE_REVUES + deja + "\n\n" + CONSIGNE + texte))

    try:
        with ThreadPoolExecutor(6) as ex:
            notes = {str(x.get("id")): x.get("interet") for rep in ex.map(juger, [sujets[n:n + LOT] for n in range(0, len(sujets), LOT)]) for x in rep}
        bons = {s["id"]: s for s in sujets if notes.get(s["id"]) in (4, 5)}
        liste = "\n".join(f'- id : {i}\n  {s["titre"]}. {s["resume"][:200]}' for i, s in bons.items())
        choisis = [i for x in (a.elements_reponse(appel(FINALE + deja + "\n\nCANDIDATES :\n" + liste)) if bons else []) if (i := str(x.get("id"))) in bons]
    except Exception as err:  # noqa: BLE001 — un service en panne ne doit pas arrêter la veille
        print(f"[culture] choix impossible : {type(err).__name__}", file=sys.stderr)
        return []
    print(f"[culture] {len(sujets)} sujets de revues lus, {len(bons)} intéressants, finale : " + " | ".join(bons[i]["titre"][:80] for i in choisis))
    return choisis


def lire() -> dict:
    return a.charger_json(ETAT, {})


def choisir(donnees: dict, appel=None) -> int:
    """Fait juger les nouvelles jamais lues. Renvoie le nombre de nouvelles retenues à ce passage."""
    etat, liste = lire(), candidates(donnees)
    connues = {it["id"] for jour in donnees["jours"].values() for it in jour}
    etat = {i: x for i, x in etat.items() if i in connues}
    neuves, retenues = [it for it in liste if it["id"] not in etat], 0
    if neuves and appel is None:
        if not os.environ.get("OPENROUTER_API_KEY"):
            return 0
        appel = a._appel_modele(a.MODELE, os.environ["OPENROUTER_API_KEY"])
    lots = [neuves[n:n + LOT] for n in range(0, len(neuves), LOT)]

    def juger(lot: list[dict]) -> dict:
        texte = "\n".join(f'- id : {it["id"]}\n  {it["titre_fr"]}. {it["en_clair"]}' for it in lot)
        return {str(x.get("id")): x for x in a.elements_reponse(appel(CONSIGNE + texte))}

    with ThreadPoolExecutor(6) as ex:
        reponses = list(ex.map(juger, lots))
    for lot, rep in zip(lots, reponses):
        for it in lot:
            if not (x := rep.get(it["id"])):
                continue                                   # pas de réponse : relue au passage suivant
            interet = x.get("interet") if x.get("interet") in (3, 4, 5) else 0
            etat[it["id"]] = {"interet": interet} | ({"lieu": str(x.get("lieu") or "")[:40], "theme": str(x.get("theme") or "")[:20]} if interet else {})
            retenues += bool(interet)
    ETAT.write_text(json.dumps(etat, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    agrandir(donnees)
    return retenues


def agrandir(donnees: dict, lire_page=None) -> None:
    """La vignette du flux de France Info (432 px) est floue en grand et ne s'ouvre pas dans tous les navigateurs : on prend la grande photo de l'article."""
    from press_images import fetch_og_image
    for it in a_regarder(donnees):
        if "/filters:" in (it.get("image") or ""):
            lien = next((l for l in it["liens"] if l.get("source") == it.get("image_source")), None)
            grande = (lire_page or fetch_og_image)(lien["url"]) if lien else None
            if grande and "/filters:" not in grande and a.image_valable(grande):
                it["image"] = grande


def a_regarder(donnees: dict) -> list[dict]:
    """Les nouvelles choisies, dont photos_site.py doit regarder la photo : ici, une photo jamais vérifiée ne s'affiche pas."""
    etat = lire()
    return [it for it in candidates(donnees) if etat.get(it["id"], {}).get("interet")]


def photos_sures() -> object:
    """Dit si la photo d'une nouvelle a été regardée : ni texte ni logo, et en rapport avec le titre."""
    import photos_site
    vues = photos_site.charger()
    return lambda it: it["image"].startswith(photos_site.SITE) or (vues["texte"].get(it["image"]) is False and vues["accord"].get(f'{it["id"]} {it["image"]}') is True)


def decryptages(donnees: dict) -> list[dict]:
    """Nos décryptages de la semaine sur un sujet de culture ou de société : ils vont aussi sur cette page (propriétaire, 31 décembre 2026)."""
    import decryptage_publication
    jour, noms = a.date_iso(donnees["genere_le"]), {s for d in DOMAINES[:2] for s in (d, a.DOMAINES[d])}
    return [d for d in reversed(decryptage_publication.index()) if d.get("domaine") in noms and 0 <= (jour - a.date_iso(d["jour"])).days < 7]


def retenues(donnees: dict, places: int = 0) -> list[dict]:
    """De la plus marquante à la moins marquante (règle du propriétaire), une récente en ouverture ; toujours des rangées complètes de trois,
    `places` cartes de décryptage comprises."""
    etat, jour = lire(), a.date_iso(donnees["genere_le"])
    par_jour, images, titres, sure = {}, set(), [], photos_sures()
    interet = lambda it: (etat[it["id"]]["interet"], it.get("note") or 0, a.date_de(it))
    for it in sorted(a_regarder(donnees), key=interet, reverse=True):
        texte, du = f'{it["titre_fr"]}. {it["en_clair"]}', a.date_de(it) or donnees["genere_le"]
        if not a.image_valable(it.get("image") or "") or it["image"] in images or not sure(it) or dates_texte.defauts(texte, jour):
            continue
        if (jour - a.date_iso(du)).days > 1 and PASSAGER.search(texte):      # « vendredi » ne veut plus dire la même chose trois jours après
            continue
        mots = a._mots_forts(it["titre_fr"])
        if any(len(mots & m) >= .6 * min(len(mots), len(m)) for m in titres if mots and m):      # la même nouvelle, racontée par deux médias
            continue
        disparu = etat[it["id"]].get("theme") == "Disparition"        # une disparition ne prend la place de personne
        du_jour = par_jour.setdefault(du, [])
        if disparu or sum(etat[x["id"]].get("theme") != "Disparition" for x in du_jour) < PAR_JOUR:
            titres.append(mots)
            images.add(it["image"])
            du_jour.append(it)
    if not par_jour:
        return []
    jours = sorted(par_jour, reverse=True)
    une = max((it for j in jours[:2] for it in par_jour[j]), key=interet)
    suite = sorted((it for l in par_jour.values() for it in l if it is not une), key=interet, reverse=True)
    return [une] + suite[:max(min((len(suite) + places) // 3, RANGEES) * 3 - places, 0)]


def carte(it: dict, une: bool = False) -> str:
    from reseaux import photo_grande
    x, lien = lire()[it["id"]], a.lien_principal([l for l in it["liens"] if l.get("url")])
    src, source = photo_grande(it["image"].strip()), lien.get("source") or "le site du média"
    tag = " · ".join(t for t in (x["lieu"], x["theme"]) if t)
    credit = f'<figcaption>Photo\u00a0: {a.e(it["image_source"])}</figcaption>' if it.get("image_source") else ""
    jour = dates_texte.en_clair(a.date_iso(a.date_de(it))).split(" ", 1)[1][:-5] if a.date_de(it) else ""
    return (f'<li{" class=une" if une else ""}><a href="{a.e(lien["url"])}" target="_blank" rel="noopener noreferrer">'
            f'<figure class="nw-fig"><img src="{a.e(src)}" alt="" loading="{"eager" if une else "lazy"}" decoding="async" referrerpolicy="no-referrer"{a.attr_focal(it["image"].strip())} '
            f'onerror="this.parentNode.remove()">{credit}</figure>'
            f'<div><span class="ach-tag">{a.e(tag)}</span><h2>{a.typo(a.guillemets(it["titre_fr"]))}</h2><p>{a.typo(it["en_clair"])}</p>'
            f'<span class="mc-lire">Lire sur {a.e(source)}{a.langue_source(source, ", ")}{" · " + jour if jour else ""}</span></div></a></li>')


def carte_decryptage(d: dict) -> str:
    return (f'<li class="mc-dec"><a href="{a.e(d["chemin"])}"><figure class="nw-fig"><img src="{a.e(d["image"])}" alt="" loading="lazy" decoding="async"{a.attr_focal(d["image"])}>'
            f'<figcaption>Photo\u00a0: {a.e(d["credit"])}</figcaption></figure><div><span class="ach-tag">Notre décryptage · {a.e(a.DOMAINES.get(d["domaine"], d["domaine"]))}</span>'
            f'<h2>{a.typo(a.guillemets(d["titre"]))}</h2><p>{a.typo(d["chapeau"])}</p><span class="mc-lire"><span class="suite">Lire le décryptage</span></span></div></a></li>')


def contenu(donnees: dict) -> str:
    """La nouvelle d'ouverture, nos décryptages, puis les autres nouvelles, de la plus marquante à la moins marquante."""
    notres = decryptages(donnees)
    liste = retenues(donnees, len(notres))
    cartes = "".join([carte(it, True) for it in liste[:1]] + [carte_decryptage(d) for d in notres] + [carte(it) for it in liste[1:]]) or "<li><p>Les nouvelles arrivent bientôt.</p></li>"
    from build_html import lien_video
    film = lien_video(FILM, 7)                  # le film du dimanche, toute la semaine (propriétaire, 31 décembre 2026)
    film = film and f'<div class="mc-film">{film}</div><script defer src="assets/video.js"></script>'
    return (f'<div class="wrap"><div class="mc-tete"><div><h1>{a.e(NOM)}</h1><p>{CHAPEAU}</p></div>{film}</div><ul class="mc">{cartes}</ul></div>\n{a.JS_CADRAGE}')


def bloc_accueil(donnees: dict) -> str:
    """Une seule nouvelle, entre L'actualité et les scénarios précédents ; jamais une nouvelle déjà montrée plus haut."""
    import actualite_diffusion as diffusion
    deja = {it["id"] for it in diffusion.choix_du_jour(donnees, diffusion.NB_ACCUEIL)}
    libre = next((it for it in retenues(donnees) if it["id"] not in deja), None)
    if not libre:
        return f"{START}\n{END}"
    return (f'{START}\n<section class="home-culture" aria-labelledby="t-mc"><div class="wrap"><div class="bloc-tete"><h2 id="t-mc">{a.e(NOM)}</h2>'
            f'<a class="suite" href="culture.html" aria-label="Tout voir\u00a0: {a.e(NOM)}">Tout voir</a></div><ul class="mc">{carte(libre, True)}</ul></div></section>\n{END}')


def bloc_depuis_fichier() -> str:
    return bloc_accueil(json.loads(a.HISTORIQUE.read_text(encoding="utf-8")))


def ecrire(donnees: dict) -> None:
    """La page, sa place sur l'accueil et dans le plan du site."""
    SORTIE.write_text(page_journal.rendre(f"{NOM} — Scénario", DESCRIPTION, URL, contenu(donnees), scripts='<script defer src="assets/clics-presse.js"></script>'), encoding="utf-8")
    accueil = a.ROOT / "index.html"
    page = accueil.read_text(encoding="utf-8")
    accueil.write_text(re.sub(re.escape(START) + ".*?" + re.escape(END), lambda _: bloc_accueil(donnees), page, count=1, flags=re.S), encoding="utf-8")
    plan = a.SITEMAP.read_text(encoding="utf-8")
    if f"<loc>{URL}</loc>" not in plan:
        plan = plan.replace("</urlset>", f"  <url>\n    <loc>{URL}</loc>\n    <lastmod></lastmod>\n    <changefreq>daily</changefreq>\n    <priority>0.6</priority>\n  </url>\n</urlset>")
    a.SITEMAP.write_text(re.sub(rf"(<loc>{re.escape(URL)}</loc>\s*<lastmod>)[^<]*", rf"\g<1>{donnees['genere_le'][:10]}", plan), encoding="utf-8")


if __name__ == "__main__":
    ecrire(json.loads(a.HISTORIQUE.read_text(encoding="utf-8")))
