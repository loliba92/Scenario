"""La une : la seule liste des nouvelles les plus importantes, pour tous les écrans (propriétaire, 1er janvier 2027 : « l'ensemble n'est pas logique »).

Avant, l'accueil et L'actualité, les réseaux et le Reel choisissaient chacun avec leur règle : le 1er janvier, aucune des cinq nouvelles envoyées le matin sur les
réseaux n'était dans les dix premières de L'actualité. Désormais un seul choix, fait à chaque passage et gardé dans data/actualite.json (`la_une`) :
l'accueil et L'actualité commencent par lui, les réseaux le suivent dans l'ordre, le Reel en prend les premières, la lettre aussi.
Si le choix est mauvais, corriger CONSIGNE ; ne pas ajouter de tri ailleurs."""
from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor

import actualite as a
import climat
import dates_texte

NB = 20                            # nouvelles de la une : le site en montre douze en tête (actualite.NB_UNE), les réseaux descendent plus bas pour tenir leurs douze du jour (2 janvier 2027)
HEURES = 48                        # les deux derniers jours : mieux vaut une nouvelle majeure d'hier qu'une petite d'aujourd'hui
NOTE_MIN, MEDIAS_MIN = 3, 2
VOTES, DEMANDEES = 3, 24
MODELE = "deepseek/deepseek-v4-flash"      # choix du propriétaire, 1er janvier 2027 (docs/modeles-openrouter.md)
CONSIGNE = """Tu composes la une d'un journal français : les nouvelles les plus importantes des deux derniers jours, de la plus à la moins importante. Quelqu'un qui n'a rien suivi doit, en la lisant, savoir l'essentiel.
Une nouvelle importante change la vie de beaucoup de gens, ou restera dans les mémoires : guerre ou paix, décision qui s'applique à des millions de personnes, prix, santé, sécurité, catastrophe, mort d'une personnalité connue de tous.
Écarte : une tribune, une opinion, une réaction, une déclaration sans effet, un démenti, des vœux, un bilan ou une rétrospective, un procès entre riches, une étude encore incertaine, une mesure locale, une nouvelle dépassée par une plus récente de la liste.
- Une seule nouvelle par affaire (un pays en crise, un conflit, un homme politique) : celle qui raconte le fait ou sa conséquence la plus concrète, jamais ce que les autres en disent (« le monde condamne », « un dirigeant appelle à »).
- Au moins une qui touche directement les Français dans les quatre premières, et trois en tout, s'il y en a de vraiment importantes.
- À importance égale, celle d'aujourd'hui passe avant celle d'hier.
Donne vingt-quatre numéros.
Réponds en JSON : {"ordre":[{"n":12,"raison":"dix mots au plus"}]}"""


def parle_au_public(it: dict) -> int:
    """De quoi départager deux nouvelles de même note (propriétaire, 25 décembre 2026) : le nombre de médias, avec une avance pour ce qui concerne la France."""
    from climat_page import concerne_france
    return len(it.get("medias") or []) + (10 if concerne_france(it) else 0)


def eligibles(donnees: dict) -> list[dict]:
    """Les nouvelles assez importantes des deux derniers jours, au texte relu et à la date juste, les mieux notées d'abord."""
    liste = [it for it in climat.dernieres_24h(donnees, HEURES) if (it.get("note") or 0) >= NOTE_MIN and len(it.get("medias") or []) >= MEDIAS_MIN and it.get("liens")
             and it.get("titre_fr") and it.get("en_clair") and a.texte_relu(it) and it.get("annonce_passee") != a.marque_titre(it) and not a.sans_sujet(it) and not a.hors_actualite(it["titre_fr"])
             and not dates_texte.defauts(f'{it["titre_fr"]}. {it["en_clair"]}')]
    return sorted(liste, key=lambda it: (-it["note"], -parle_au_public(it)))


def choisir(donnees: dict, appel=None) -> list[str]:
    """Fait la une de ce passage : VOTES lectures indépendantes, additionnées (une seule changeait l'ordre d'un essai à l'autre, et pouvait oublier la nouvelle
    la plus forte). Sans réponse du modèle, les notes décident : la une existe toujours."""
    liste = eligibles(donnees)
    points: dict[int, int] = {}
    try:
        appel = appel or a._appel_modele(MODELE, os.environ["OPENROUTER_API_KEY"])
        texte = (CONSIGNE + f"\n\nAUJOURD'HUI : {donnees['genere_le']}\n\nNOUVELLES\n"
                 + "\n".join(f"{n}. ({a.date_de(it)}, {it.get('zone')}) {it['titre_fr']} — {it['en_clair'][:220]}" for n, it in enumerate(liste, 1)))

        def lire(_):
            try:
                rangs = [x["n"] for x in appel(texte)["ordre"] if isinstance(x.get("n"), int) and 1 <= x["n"] <= len(liste)]
                return list(dict.fromkeys(rangs))[:DEMANDEES]
            except Exception as err:  # noqa: BLE001 — une lecture manquée n'empêche pas les autres
                print(f"[une] une lecture sans réponse ({type(err).__name__})")
                return []
        with ThreadPoolExecutor(VOTES) as fils:
            for ordre in fils.map(lire, range(VOTES)):
                for rang, n in enumerate(ordre):
                    points[n] = points.get(n, 0) + DEMANDEES - rang
        if len(points) < min(NB, len(liste)) / 2:
            raise ValueError("réponse incomplète")
    except Exception as err:  # noqa: BLE001 — un modèle muet n'arrête pas le site
        print(f"::warning::La une : le modèle n'a pas choisi ({type(err).__name__}), les notes décident")
        points = {}
    ordre = [liste[n - 1] for n in sorted(points, key=lambda n: -points[n])] or liste
    choix: list[dict] = []
    for it in a.sans_repetition(ordre):
        if len(choix) < NB and not a._affaire_complete(it, choix):
            choix.append(it)
            print(f"[une] {len(choix)}. {it['titre_fr']}")
    donnees["la_une"] = [it["id"] for it in choix]
    return donnees["la_une"]


def la_une(donnees: dict) -> list[dict]:
    """Les nouvelles de la une, dans l'ordre. Une fiche regroupée depuis laisse la place à celle qui la remplace."""
    par_id = {it["id"]: it for j in sorted(donnees.get("jours") or {}) for it in donnees["jours"][j]}
    ids = [(par_id.get(i) or {}).get("doublon_de") or i for i in donnees.get("la_une") or []]
    return [par_id[i] for i in dict.fromkeys(ids) if i in par_id and not any(par_id[i].get(c) for c in ("doublon_de", "incoherent", "depassee"))]


def _publiees() -> list[dict]:
    try:
        return list(json.loads((a.ROOT / "data" / "reseaux.json").read_text(encoding="utf-8")).values())
    except (OSError, ValueError):
        return []


def anciennes_adresses(donnees: dict) -> dict[str, list[str]]:
    """Une nouvelle envoyée sur les réseaux, puis réunie avec une autre : son lien doit mener à celle qui reste (1er janvier 2027, deux liens sur douze
    arrivaient en haut de la page). {nouvelle gardée : adresses d'avant}."""
    vers = {it["id"]: it["doublon_de"] for l in donnees["jours"].values() for it in l if it.get("doublon_de")}
    sortie: dict[str, list[str]] = {}
    for i in sorted({e["id"] for e in _publiees() if e.get("id") in vers}):
        garde, vus = i, set()
        while garde in vers and garde not in vus:
            vus.add(garde)
            garde = vers[garde]
        sortie.setdefault(garde, []).append(i)
    return sortie


def envoyees(donnees: dict) -> set[str]:
    """Les nouvelles parties sur les réseaux aujourd'hui : elles restent visibles dans L'actualité toute la journée (propriétaire, 1er janvier 2027)."""
    ids = {e.get("id") for e in _publiees() if e.get("jour") == donnees.get("genere_le")}
    return ids | {it["doublon_de"] for l in donnees["jours"].values() for it in l if it["id"] in ids and it.get("doublon_de")}
