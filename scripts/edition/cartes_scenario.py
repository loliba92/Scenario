"""Les textes des cartes du scénario du jour sur Instagram, Facebook et Threads (choix du propriétaire, 28 décembre 2026) :
la couverture, le contexte, un fait à savoir, puis la question et notre réponse. Les trois scénarios restent sur le site.
Très peu à lire (31 décembre 2026) : un gros titre et une seule phrase courte par carte.

Le modèle simplifie des phrases de l'édition, un second modèle vérifie qu'il n'ajoute rien. En cas d'échec, les phrases de l'édition
elles-mêmes servent de secours : les cartes partent toujours."""
from __future__ import annotations

import html
import json
import os
import re
import sys
from pathlib import Path

import pedagogie

REDACTEUR = "google/gemini-3.7-flash"           # le modèle des titres (décision du propriétaire, 27 décembre 2026)
RELECTEUR = "deepseek/deepseek-v4-flash"
TITRE_MAX, TEXTE_MAX = 45, 85
ESSAIS = 2
RACINE = Path(__file__).resolve().parents[2]
FICHIER = RACINE / "data" / "cartes-scenario.json"          # les textes du jour, écrits une seule fois : le site et les réseaux prennent les mêmes


def propre(x) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", str(x or "")))).strip()


def nombres(texte: str) -> set[str]:
    return set(re.findall(r"\d+(?:,\d+)?", re.sub(r"(?<=\d)[ \u00a0\u202f](?=\d{3}(?!\d))", "", texte)))


def matiere(contenu: dict) -> str:
    """Tout ce que l'édition dit déjà, sans mise en forme : les cartes ne disent rien d'autre."""
    enjeu, r = contenu.get("enjeu_en_clair") or {}, contenu.get("reponse") or {}
    morceaux = [contenu.get("h1"), contenu.get("question_text"), enjeu.get("lead"), enjeu.get("text"), *(contenu.get("dek") or []),
                *[f"{b.get('lead')} {b.get('text')}" for b in contenu.get("comprendre_box") or [] if isinstance(b, dict)],
                *(contenu.get("essentiel_box") or []), contenu.get("phrase_a_retenir"), r.get("raison")]
    return "\n".join(p for p in map(propre, morceaux) if p)


def phrases_jusqua(texte: str, maxi: int) -> str:
    """Les premières phrases entières qui tiennent dans `maxi` signes ; au moins la première."""
    sortie = ""
    for p in re.split(r"(?<=[.!?])\s+", propre(texte)):
        if len(sortie) + len(p) + 1 > maxi:
            break
        sortie = f"{sortie} {p}".strip()
    return sortie or re.split(r"(?<=[.!?])\s+", propre(texte))[0]


def secours(contenu: dict) -> dict:
    """Sans modèle : les phrases de l'édition, telles quelles."""
    enjeu = contenu.get("enjeu_en_clair") or {}
    return {"contexte": {"titre": "", "texte": phrases_jusqua(enjeu.get("text"), 120)},
            "savoir": {"titre": "", "texte": propre(contenu.get("phrase_a_retenir"))},
            "raison": phrases_jusqua((contenu.get("reponse") or {}).get("raison"), 120)}


def lire(r, source: str) -> tuple[dict, dict[str, str]]:
    """Les textes proposés, champ par champ, et les défauts visibles : champ vide, trop long, nombre absent de l'édition."""
    r = r if isinstance(r, dict) else {}
    c, s = (r.get(k) if isinstance(r.get(k), dict) else {} for k in ("contexte", "savoir"))
    t = {"contexte.titre": propre(c.get("titre")).rstrip("."), "contexte.texte": propre(c.get("texte")),
         "savoir.titre": propre(s.get("titre")).rstrip("."), "savoir.texte": propre(s.get("texte")), "raison": propre(r.get("raison"))}
    connus, d = nombres(source), {}
    for nom, texte in t.items():
        maxi = TITRE_MAX if nom.endswith("titre") else TEXTE_MAX
        if not texte:
            d[nom] = "vide"
        elif len(texte) > maxi:
            d[nom] = f"{len(texte)} signes, {maxi} au plus"
        elif nombres(texte) - connus:
            d[nom] = f"nombre absent du texte fourni : {', '.join(sorted(nombres(texte) - connus))}"
    return t, d


def consigne(contenu: dict, source: str) -> str:
    r = contenu["reponse"]
    return f"""Tu écris les cartes d'un carrousel pour Instagram, Facebook et Threads. Le lecteur fait défiler son téléphone, ne connaît rien au sujet et lit très peu : des mots de tous les jours, le moins de mots possible.
Carte 1, déjà faite : le titre « {propre(contenu.get('h1'))} ».
Écris les trois suivantes, en n'utilisant QUE le texte fourni plus bas.

- "contexte" : pourquoi cela arrive. "titre" : le fait le plus fort, {TITRE_MAX - 5} signes au plus. "texte" : une seule phrase très courte qui le fait comprendre, {TEXTE_MAX - 15} signes au plus.
- "savoir" : "titre" : le fait dont dépend la réponse, {TITRE_MAX - 5} signes au plus. "texte" : une seule phrase très courte qui donne le point de comparaison (où l'on en est aujourd'hui), {TEXTE_MAX - 15} signes au plus, sans répéter le titre.
- "raison" : pourquoi nous répondons « {r['mot']}, à {r['pct']} % » à la question « {propre(contenu.get('question_text'))} ». Une seule phrase très simple, {TEXTE_MAX - 15} signes au plus, sans redire la question, la réponse ni le pourcentage.

Chaque carte se lit seule : nomme la personne ou le pays, jamais « il », « elle » ou « l'île » sans son nom. La phrase explique son titre, elle ne le contredit pas. Une échéance garde son année (« fin 2027 », jamais « la fin de l'année »). Aucune carte ne répète une autre carte ni la carte 1. Un bilan ou un chiffre donné par une seule partie reste attribué (« l'armée annonce 145 blessés »).
Un exemple du ton attendu : « 26 centimes de moins depuis septembre », puis « Le litre d'essence est passé de 2,15 à 1,89 euro. »
Ni sigle, ni nom de loi, ni unité technique, ni nom inconnu sans dire de qui ou de quoi il s'agit. Pas de point-virgule ni de tiret long.

{pedagogie.REGLE}

TEXTE FOURNI
{source}

Réponds en JSON : {{"contexte": {{"titre": "", "texte": ""}}, "savoir": {{"titre": "", "texte": ""}}, "raison": ""}}"""


def relecture(t: dict[str, str], source: str) -> str:
    return ("Tu vérifies des cartes écrites d'après un texte de référence. Pour CHAQUE champ, recopie d'abord la phrase du texte qui en parle, puis donne ton "
            "verdict : \"exact\" si le champ dit la même chose, même en plus simple, en plus court ou sans tous les détails ; \"faux\" seulement si le texte ne le "
            "dit nulle part ou dit autre chose, au point de tromper le lecteur, ou si un titre et son texte se contredisent.\n\n"
            f"CARTES\n{json.dumps(t, ensure_ascii=False, indent=1)}\n\nTEXTE DE RÉFÉRENCE\n{source}\n\n"
            'Réponds en JSON : {"champs": [{"champ": "le nom exact du champ", "source": "la phrase du texte", "verdict": "exact ou faux", "pourquoi": "si faux, une phrase"}]}')


def ecrire(contenu: dict, demander=None, cle: str | None = None) -> dict:
    """{"contexte": {titre, texte}, "savoir": {titre, texte}, "raison"}. Chaque champ est jugé seul : ce que la relecture refuse deux fois
    reprend la phrase de l'édition, le reste est gardé."""
    cle = os.environ.get("OPENROUTER_API_KEY", "").strip() if cle is None else cle
    fin = secours(contenu)
    if not contenu.get("reponse") or not cle:
        return fin
    if demander is None:
        from decryptage import demander
    source, retour = matiere(contenu), ""
    bons: dict[str, str] = {}
    for _ in range(ESSAIS):
        try:
            t, defauts = lire(demander(consigne(contenu, source) + retour, REDACTEUR, cle), source)
            a_relire = {k: v for k, v in t.items() if k not in defauts}
            champs = demander(relecture(a_relire, source), RELECTEUR, cle).get("champs")
            verdicts = {x.get("champ"): x for x in champs if isinstance(x, dict)} if isinstance(champs, list) else {}
            if not a_relire.keys() <= verdicts.keys():
                raise ValueError("relecture incomplète")
        except Exception as err:  # noqa: BLE001 — les cartes partent toujours
            print(f"[cartes] modèle indisponible ({type(err).__name__})", file=sys.stderr)
            continue
        defauts.update({k: str(verdicts[k].get("pourquoi") or "absent du texte")[:200] for k in a_relire if verdicts[k].get("verdict") != "exact"})
        for k, v in t.items():
            if k not in defauts:
                bons.setdefault(k, v)
        if len(bons) == 5:
            break
        print(f"[cartes] à reprendre : {defauts}", file=sys.stderr)
        retour = ("\n\nTa version précédente :\n" + json.dumps(t, ensure_ascii=False) + "\nÀ corriger, sans toucher au reste :\n"
                  + "\n".join(f"- {k} : {v}" for k, v in defauts.items()))
    for carte in ("contexte", "savoir"):
        if f"{carte}.texte" in bons:
            fin[carte] = {"titre": bons.get(f"{carte}.titre", ""), "texte": bons[f"{carte}.texte"]}
    fin["raison"] = bons.get("raison") or fin["raison"]
    return fin


def lire_jour(jour: str) -> dict:
    try:
        return json.loads(FICHIER.read_text(encoding="utf-8")).get(jour) or {}
    except (OSError, ValueError):
        return {}


def chrono(page: str, contenu: dict, textes: dict, courte: dict, cadrage: str = "") -> str:
    """« 30 secondes chrono » sur la page du scénario (propriétaire, 31 décembre 2026) : la question, le contexte, un fait, notre réponse."""
    from decryptage_publication import BOUTON_CHRONO, poser_chrono
    r, c, s = contenu.get("reponse"), textes.get("contexte") or {}, textes.get("savoir") or {}
    if not (r and c.get("texte") and s.get("texte") and textes.get("raison")):
        return page
    chapeau = re.search(r'<p class="sous-titre">(.*?)</p>', page, re.S)
    pages = [{"label": " · ".join(x for x in ("Scénario du jour", courte.get("echeance")) if x), "titre": courte.get("question") or propre(contenu.get("h1")),
              "texte": propre(chapeau[1]) if chapeau else ""},
             {"label": "Le contexte", "titre": c.get("titre") or "", "texte": c["texte"]},
             {"label": "À savoir", "titre": s.get("titre") or "", "texte": s["texte"]},
             {"label": "Notre réponse", "titre": f"{r['mot'].capitalize()}, à {r['pct']}\u00a0%", "texte": textes["raison"]}]
    return poser_chrono(page, {"pages": pages, "fin": "Lire le scénario", **({"cadrage": cadrage} if cadrage else {})}, r'<p class="eyebrow">(\w+, )?(.*?)</p>',
                        lambda m: f'<div class="ed-ligne"><p class="eyebrow"><span class="ed-jour">{m[1] or ""}</span>{m[2]}</p>{BOUTON_CHRONO}</div>')      # sur téléphone, le jour s'efface : il est déjà en haut de page


def publier(jour: str, courte: dict) -> None:
    """Après la parution : écrit les textes des cartes une seule fois, puis les pose sur la page. Ne lève jamais : sans eux, la page reste telle quelle."""
    try:
        import build_html
        contenu = json.loads((RACINE / "editorial-previews" / f"{jour}.content.json").read_text(encoding="utf-8"))
        if not contenu.get("reponse"):
            return
        if not (textes := lire_jour(jour)):
            textes = ecrire(contenu)
            tous = json.loads(FICHIER.read_text(encoding="utf-8")) if FICHIER.exists() else {}
            FICHIER.write_text(json.dumps({**tous, jour: textes}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        f = RACINE / "archives" / f"{jour}.html"
        avant = f.read_text(encoding="utf-8")
        apres = chrono(avant, contenu, textes, courte, build_html.cadrage(f"assets/social/topic-images/{jour}.jpg")["large"])
        if apres != avant:
            f.write_text(apres, encoding="utf-8")
        print(f"[chrono] {jour} : {'en place' if 'id=\"chrono\"' in apres else 'non posé'}")
    except Exception as err:  # noqa: BLE001
        print(f"::warning::30 secondes chrono non posé sur le scénario ({type(err).__name__})")
