"""Les textes des cartes du scénario du jour sur Instagram, Facebook et Threads (choix du propriétaire, 28 décembre 2026) :
la couverture, le contexte, trois faits à savoir, puis la question et notre réponse. Les trois scénarios restent sur le site.

Le modèle simplifie des phrases de l'édition, un second modèle vérifie qu'il n'ajoute rien. En cas d'échec, les phrases de l'édition
elles-mêmes servent de secours : les cartes partent toujours."""
from __future__ import annotations

import html
import json
import os
import re
import sys

import pedagogie

REDACTEUR = "google/gemini-3.7-flash"           # le modèle des titres (décision du propriétaire, 27 décembre 2026)
RELECTEUR = "deepseek/deepseek-v4-flash"
TITRE_MAX, TEXTE_MAX, FAIT_MAX, RAISON_MAX = 55, 230, 80, 140
ESSAIS, FAITS = 2, 4                          # un fait de plus que nécessaire : celui que la relecture refuse est laissé de côté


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
    """Les premières phrases entières qui tiennent dans `maxi` signes."""
    sortie = ""
    for p in re.split(r"(?<=[.!?])\s+", propre(texte)):
        if len(sortie) + len(p) + 1 > maxi:
            break
        sortie = f"{sortie} {p}".strip()
    return sortie


def secours(contenu: dict) -> dict:
    """Sans modèle : les phrases de l'édition, telles quelles."""
    enjeu = contenu.get("enjeu_en_clair") or {}
    fait = propre(contenu.get("phrase_a_retenir"))
    return {"contexte": {"titre": "", "texte": phrases_jusqua(enjeu.get("text"), 330)},
            "savoir": {"titre": "", "faits": [fait] if fait else []},
            "raison": phrases_jusqua((contenu.get("reponse") or {}).get("raison"), 240)}


def lire(r, source: str) -> tuple[dict, dict[str, str]]:
    """Les textes proposés, champ par champ, et les défauts visibles : champ vide, trop long, nombre absent de l'édition."""
    r = r if isinstance(r, dict) else {}
    c, s = (r.get(k) if isinstance(r.get(k), dict) else {} for k in ("contexte", "savoir"))
    faits = s.get("faits") if isinstance(s.get("faits"), list) else []
    t = {"contexte.titre": propre(c.get("titre")).rstrip("."), "contexte.texte": propre(c.get("texte")),
         "savoir.titre": propre(s.get("titre")).rstrip("."), "raison": propre(r.get("raison")),
         **{f"fait {n}": propre(f) for n, f in enumerate(faits[:FAITS], 1)}}
    maxis, connus, d = {"contexte.texte": TEXTE_MAX, "raison": RAISON_MAX}, nombres(source), {}
    for nom, texte in t.items():
        maxi = maxis.get(nom, FAIT_MAX if nom.startswith("fait") else TITRE_MAX)
        if not texte:
            d[nom] = "vide"
        elif len(texte) > maxi:
            d[nom] = f"{len(texte)} signes, {maxi} au plus"
        elif nombres(texte) - connus:
            d[nom] = f"nombre absent du texte fourni : {', '.join(sorted(nombres(texte) - connus))}"
    return t, d


def consigne(contenu: dict, source: str) -> str:
    r = contenu["reponse"]
    return f"""Tu écris les cartes d'un carrousel pour Instagram, Facebook et Threads. Le lecteur fait défiler son téléphone et ne connaît rien au sujet.
Carte 1, déjà faite : le titre « {propre(contenu.get('h1'))} » et la phrase « {propre((contenu.get('enjeu_en_clair') or {}).get('lead'))} ».
Écris les trois suivantes, en n'utilisant QUE le texte fourni plus bas.

- "contexte" : pourquoi cela arrive. "titre" : un fait, {TITRE_MAX - 5} signes au plus. "texte" : deux ou trois phrases courtes, {TEXTE_MAX - 20} signes au plus en tout.
- "savoir" : "titre" : le fait ou le chiffre le plus frappant, {TITRE_MAX - 5} signes au plus. "faits" : quatre faits différents, du plus important au moins important, une phrase courte chacun, {FAIT_MAX - 10} signes au plus. Aucun ne répète le titre.
- "raison" : pourquoi nous répondons « {r['mot']}, à {r['pct']} % » à la question « {propre(contenu.get('question_text'))} ». Une seule phrase très simple, {RAISON_MAX - 20} signes au plus, sans redire la question, la réponse ni le pourcentage.

Aucune carte ne répète une autre carte ni la carte 1. Un bilan ou un chiffre donné par une seule partie reste attribué (« l'armée annonce 145 blessés »).
Ni sigle, ni nom de loi, ni unité technique, ni nom inconnu sans dire de qui ou de quoi il s'agit. Pas de point-virgule ni de tiret long.

{pedagogie.REGLE}

TEXTE FOURNI
{source}

Réponds en JSON : {{"contexte": {{"titre": "", "texte": ""}}, "savoir": {{"titre": "", "faits": ["", "", "", ""]}}, "raison": ""}}"""


def relecture(t: dict[str, str], source: str) -> str:
    return ("Tu vérifies des cartes écrites d'après un texte de référence. Pour CHAQUE champ, recopie d'abord la phrase du texte qui en parle, puis donne ton "
            "verdict : \"exact\" si le champ dit la même chose, même en plus simple, en plus court ou sans tous les détails ; \"faux\" seulement si le texte ne le "
            "dit nulle part ou dit autre chose, au point de tromper le lecteur.\n\n"
            f"CARTES\n{json.dumps(t, ensure_ascii=False, indent=1)}\n\nTEXTE DE RÉFÉRENCE\n{source}\n\n"
            'Réponds en JSON : {"champs": [{"champ": "le nom exact du champ", "source": "la phrase du texte", "verdict": "exact ou faux", "pourquoi": "si faux, une phrase"}]}')


def ecrire(contenu: dict, demander=None, cle: str | None = None) -> dict:
    """{"contexte": {titre, texte}, "savoir": {titre, faits}, "raison"}. Chaque champ est jugé seul : ce que la relecture refuse deux fois
    reprend la phrase de l'édition, le reste est gardé."""
    cle = os.environ.get("OPENROUTER_API_KEY", "").strip() if cle is None else cle
    fin = secours(contenu)
    if not contenu.get("reponse") or not cle:
        return fin
    if demander is None:
        from decryptage import demander
    source, retour = matiere(contenu), ""
    bons: dict[str, str] = {}
    faits: list[str] = []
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
            if k not in defauts and not k.startswith("fait"):
                bons.setdefault(k, v)
        faits = max(faits, [v for k, v in t.items() if k.startswith("fait") and k not in defauts][:3], key=len)
        if len(bons) == 4 and len(faits) == 3:
            break
        print(f"[cartes] à reprendre : {defauts}", file=sys.stderr)
        retour = ("\n\nTa version précédente :\n" + json.dumps(t, ensure_ascii=False) + "\nÀ corriger, sans toucher au reste :\n"
                  + "\n".join(f"- {k} : {v}" for k, v in defauts.items()))
    if "contexte.texte" in bons:
        fin["contexte"] = {"titre": bons.get("contexte.titre", ""), "texte": bons["contexte.texte"]}
    if len(faits) >= 2:
        fin["savoir"] = {"titre": bons.get("savoir.titre", ""), "faits": faits}
    fin["raison"] = bons.get("raison") or fin["raison"]
    return fin
