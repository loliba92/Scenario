"""La pépite : le détail étonnant caché dans les articles de la une, publié à part sur Threads (propriétaire, 2 janvier 2027 :
« des informations croustillantes, profondément ancrées dans les résumés »).

Au passage de midi et à celui du soir, au plus une (celle de midi va aussi sur Instagram et Facebook, envoi_buffer.vitrine) : elle prend la place d'une nouvelle (les quinze publications du jour ne changent pas).
Un modèle lit les articles et propose un détail avec la phrase qui le prouve ; le programme vérifie que cette phrase est bien dans l'article et
que chaque chiffre y figure ; un second modèle relit. Au moindre doute, rien : une nouvelle ordinaire prend la place."""
from __future__ import annotations

import datetime as dt
import html
import os
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import actualite as a
import climat
import dates_texte
import pedagogie
import une

CRENEAUX = ("midi", "soir")
LUES = 12                  # nouvelles de la une dont les articles sont lus
SIGNES = 6000              # par article : le détail est souvent vers la fin
TEXTE_MAX = 150
ETIQUETTE = "La pépite"
MODELE_SECOURS = "google/gemini-3.7-flash"      # quand le forfait n'est pas disponible ; DeepSeek relit toujours

CONSIGNE = """Tu cherches LA PÉPITE pour un journal français : un détail caché dans les articles ci-dessous, que le lecteur raconterait à un ami le soir même (« tu savais que… ? »).
Bon détail : un chiffre que l'on n'imagine pas, une comparaison qui saisit, un dessous inattendu, une conséquence concrète dont personne ne parle. Il vient de l'intérieur d'un article, pas de son titre.
Interdit : ce que le titre ou le résumé de la nouvelle disent déjà ; un mort, un blessé, une victime, une violence, un fait divers ; la vie privée ; une rumeur ; un simple avis ou une petite phrase ; un détail technique que seul un spécialiste comprend.
Une accusation reste une accusation : dis qui l'affirme, et le démenti s'il existe.
Une comparaison, une estimation ou un jugement d'une personne interrogée garde son nom et sa fonction (« selon l'expert en énergie Thierry Bros ») : ce n'est pas un fait établi.
Rends au plus 3 propositions, la meilleure d'abord ; aucune si rien n'étonne vraiment.
- "titre" : le détail en une phrase, 70 caractères au plus, compris seul. "texte" : une à deux phrases courtes qui le font comprendre sans redire le titre, 150 caractères au plus.
- "preuve" : la phrase d'un article, recopiée MOT POUR MOT dans sa langue, qui établit le détail.
Réponds en JSON : {"pepites":[{"n":3,"titre":"...","texte":"...","preuve":"..."}]}
""" + pedagogie.REGLE_TITRES

RELECTURE = """Voici une publication proposée et les articles dont elle vient. "juste" vaut true seulement si CHAQUE affirmation du titre et du texte est dans les articles, avec son auteur quand c'est une accusation. "etonnant" vaut true seulement si un lecteur ordinaire ne le savait pas par le titre de la nouvelle et aurait envie de le raconter.
Réponds en JSON : {"juste":true,"etonnant":true,"pourquoi":"dix mots au plus"}"""


def lire_article(page: str, signes: int = SIGNES) -> str:
    """Les paragraphes d'une page (sert aussi au film de la semaine)."""
    page = re.sub(r"(?s)<(script|style|header|nav|footer|aside)\b.*?</\1>", "", page)
    paras = (" ".join(html.unescape(re.sub(r"<[^>]+>", "", x)).split()) for x in re.findall(r"(?s)<p\b[^>]*>(.*?)</p>", page))
    return " ".join(x for x in paras if len(x) > 80 and re.search(r"[.!?…»\"”]$", x))[:signes]


def faits_en_plus(it: dict, lus: int = 2, signes: int = SIGNES) -> str:
    """Le texte des deux articles les plus proches qui se laissent lire ; un site qui refuse est laissé de côté."""
    import reseaux
    textes = []
    for lien in [l for l in reseaux.liens_par_proximite(it) if not reseaux.est_revue_de_presse(l)][:4]:
        try:
            r = urllib.request.Request(lien["url"], headers={"User-Agent": "NewsImageLookup/1.0 (low volume)"})
            textes.append(lire_article(urllib.request.urlopen(r, timeout=8).read(3_000_000).decode("utf-8", "ignore"), signes))
        except Exception:  # noqa: BLE001
            continue
        if sum(map(bool, textes)) == lus:
            break
    return " ".join(filter(None, textes))


def _plat(texte: str) -> str:
    return " ".join(re.sub(r"[\W_]+", " ", str(texte or "").lower()).split())


def _chiffres(texte: str) -> set[str]:
    return set(re.findall(r"\d+", re.sub(r"(?<=\d)[\s\u202f\u00a0.,](?=\d{3}\b)", "", texte or "")))


def defaut(titre: str, texte: str, preuve: str, article: str) -> str:
    """Ce qu'un programme vérifie seul, sans modèle ; « » s'il n'y a rien à redire."""
    if not 20 <= len(titre) <= a.TITRE_MAX or not 30 <= len(texte) <= TEXTE_MAX:
        return "titre ou texte trop court ou trop long"
    if len(_plat(preuve)) < 30 or _plat(preuve) not in _plat(article):
        return "la phrase citée n'est pas dans l'article"
    arrondis = {str(round(float(x.replace(",", ".")))) for x in re.findall(r"\d+[.,]\d+", article)}
    if _chiffres(f"{titre} {texte}") - _chiffres(article) - arrondis:
        return "un chiffre n'est pas dans l'article"
    if climat.bilan_morts(titre) or a.est_anglais(f"{titre} {texte}") or dates_texte.defauts(f"{titre}. {texte}"):
        return "morts, anglais ou date fausse"
    return ""


def chercher(donnees: dict, etat: dict, ecrire=None, controle=None, lire=faits_en_plus) -> tuple[dict, str, str] | None:
    """(nouvelle, titre, texte) de la pépite du passage, ou None."""
    deja = {e.get("id") for e in etat.values()}
    liste = [it for it in une.la_une(donnees) if f"pepite-{it['id']}" not in deja][:LUES]
    if ecrire is None:
        cle = os.environ.get("OPENROUTER_API_KEY")
        if not cle:
            return None
        import redaction_claude
        controle = a._appel_modele(a.MODELE, cle)
        ecrire = redaction_claude.pour_titres(a._appel_modele(MODELE_SECOURS, cle), print, "pépite")
    with ThreadPoolExecutor(8) as fils:
        lus = [(it, t) for it, t in zip(liste, fils.map(lire, liste)) if t]
    if not lus:
        return None
    anciennes = [e["titre"] for e in etat.values() if str(e.get("id", "")).startswith("pepite-") and e.get("titre")]
    rep = ecrire(CONSIGNE + "\n\nPÉPITES DÉJÀ PUBLIÉES\n" + "\n".join(anciennes[-20:]) + "\n\n" + "\n\n".join(
        f"NOUVELLE {n}\nTitre : {it['titre_fr']}\nRésumé : {it.get('en_clair') or ''}\nArticles : {t}" for n, (it, t) in enumerate(lus, 1)))
    for p in (rep.get("pepites") or [])[:3]:
        if not isinstance(p.get("n"), int) or not 1 <= p["n"] <= len(lus):
            continue
        it, article = lus[p["n"] - 1]
        titre, texte = " ".join(str(p.get("titre") or "").split()).rstrip("."), " ".join(str(p.get("texte") or "").split())
        souci = defaut(titre, texte, str(p.get("preuve") or ""), article)
        if not souci:
            avis = controle(RELECTURE + f"\n\nNOUVELLE : {it['titre_fr']}\nTITRE : {titre}\nTEXTE : {texte}\n\nARTICLES : {article}")
            if avis.get("juste") is True and avis.get("etonnant") is True:
                return it, titre, texte
            souci = str(avis.get("pourquoi") or "refusée à la relecture")
        print(f"[pepite] refusée : {titre} ({souci})")
    return None


def entree(it: dict, titre: str, texte: str, credit: str, jour: str, creneau: str, quand: dt.datetime) -> dict:
    """La fiche gardée dans data/reseaux.json. Sans « rang » : elle ne va que sur Threads, jamais dans la vitrine d'Instagram et Facebook."""
    return {"id": f"pepite-{it['id']}", "jour": jour, "creneau": creneau, "vu": quand.isoformat(), "reseaux": ["threads"], "titre": titre, "texte": texte,
            "categorie": a.DOMAINES.get(it.get("domaine"), ""), "lien": a.URL + "#n-" + it["id"], "urls": [], "credit": credit}


def ajouter(donnees: dict, etat: dict, quand: dt.datetime, creneau: str | None, generer=None) -> bool:
    """La pépite du créneau, avec sa photo contrôlée comme celle d'une nouvelle. Jamais bloquant."""
    import reseaux
    jour = a.date_iso(donnees["genere_le"]).isoformat()
    if creneau not in CRENEAUX or any(e.get("jour") == jour and e.get("creneau") == creneau and str(e.get("id", "")).startswith("pepite-") for e in etat.values()):
        return False
    try:
        trouvee = chercher(donnees, etat)
        if not trouvee:
            return False
        it, titre, texte = trouvee
        copie = dict(it, titre_fr=titre, en_clair=texte)
        nom = reseaux.nom_image(jour, {"id": f"pepite-{it['id']}"})
        reseaux.DOSSIER.mkdir(parents=True, exist_ok=True)
        tmp = reseaux.DOSSIER / (nom[:-4] + ".photo")
        photo = reseaux.meilleure_photo(copie, tmp, juge=lambda p: reseaux.photo_juste(p, copie, reseaux.point_focal_de(copie)))
        if not photo:
            return False
        if generer is None:
            import sys
            sys.path.insert(0, str(a.ROOT / "scripts" / "social"))
            import generate_actualite_image as g
            generer = g.generer
        try:
            generer({"style": "actu", "title": titre, "resume": texte, "tag": ETIQUETTE, "focus": reseaux.point_focal_de(copie)}, reseaux.DOSSIER / nom, photo)
        finally:
            tmp.unlink(missing_ok=True)
        etat[nom] = entree(it, titre, texte, copie.get("image_source") or "", jour, creneau, quand)
        print(f"[pepite] {titre}")
        return True
    except Exception as err:  # noqa: BLE001 — une pépite en moins n'arrête pas les réseaux
        print(f"::warning::Pépite non faite ({type(err).__name__} : {err})")
        return False
