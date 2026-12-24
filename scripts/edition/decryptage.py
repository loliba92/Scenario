"""« Décryptage » : un article d'information court, écrit à partir de faits vérifiés (demande du propriétaire, 24 décembre 2026).

Brouillon seulement : rien n'est publié tant que le propriétaire n'a pas validé. Le résultat va dans data/decryptages/brouillons/.

Contrôle anti-hallucinations, dans l'ordre :
1. DeepSeek relève les faits dans les articles sources, chacun avec la phrase exacte qui le prouve ;
2. le programme vérifie que cette phrase existe mot pour mot dans la source ;
3. Gemini cherche les confirmations ; un fait n'est gardé que s'il est prouvé par deux médias différents (ou une source officielle),
   et chaque nombre du fait doit se trouver dans ces deux sources ;
4. DeepSeek rédige à partir des seuls faits gardés, en citant ceux de chaque paragraphe ;
5. le programme refuse tout nombre ou nom propre absent des faits cités, et toute citation entre guillemets absente des sources ;
6. Gemini relit phrase par phrase. Au premier problème, une réécriture ; au second, l'article est marqué « refusé ».

Usage : python3 scripts/edition/decryptage.py [--sujet IDENTIFIANT]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import unicodedata
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from generate_daily_edition import call_openrouter, fetch_source_full_text, strip_markdown_json_fence  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent.parent
ACTUALITES = ROOT / "data" / "actualites.json"
BROUILLONS = ROOT / "data" / "decryptages" / "brouillons"

REDACTEUR = "deepseek/deepseek-v4-flash"
CONTROLEUR = "google/gemini-3.7-flash"          # un autre modèle relit : il ne partage pas les erreurs du rédacteur
MEDIAS_MIN = 3                                  # présélection : sujet repris par au moins trois médias
FAITS_MIN = 6                                   # en dessous, pas assez de matière vérifiée pour un article
MOTS_MIN = 120                                  # en dessous, après retraits, il ne reste pas un article
EXCLUS = {"sport", "culture-divertissement"}
DECES = re.compile(r"\b(?:mort|morte|meurt|décès|décédée?|obsèques|hommages?)\b", re.I)
OFFICIELS = ("gouv.fr", "elysee.fr", "legifrance.gouv.fr", "conseil-constitutionnel.fr", "senat.fr", "assemblee-nationale.fr",
             "europa.eu", "insee.fr", "banque-france.fr", "service-public.fr")


# ---------------------------------------------------------------------------
# Contrôles par le programme (aucun modèle)
# ---------------------------------------------------------------------------
def normaliser(texte: str) -> str:
    t = unicodedata.normalize("NFKC", texte or "").lower()
    t = t.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').replace("«", '"').replace("»", '"')
    return re.sub(r'\s*"\s*', '"', re.sub(r"\s+", " ", t)).strip()


def nombres(texte: str) -> set[str]:
    """Les nombres écrits en chiffres, sous une forme comparable : « 1 500 » = « 1,500 » = « 1500 » ; « 1,5 » = « 1.5 »."""
    t = unicodedata.normalize("NFKC", texte or "")
    t = re.sub(r"(?<=\d)[ \u00a0\u202f](?=\d{3}\b)", "", t)
    t = re.sub(r"(?<=\d),(?=\d{3}\b)", "", t)
    return {n.replace(",", ".") for n in re.findall(r"\d+(?:[.,]\d+)?", t)}


def citation_presente(citation: str, texte: str) -> bool:
    c = normaliser(citation).strip(' ."')
    return len(c) >= 15 and c in normaliser(texte)


def noms_propres(texte: str) -> set[str]:
    """Les mots à majuscule qui ne commencent pas une phrase."""
    noms = set()
    for phrase in re.split(r"(?<=[.!?…])\s+|\n", texte or ""):
        mots = re.findall(r"[^\W\d_]+(?:-[^\W\d_]+)*", re.sub(r"\b[ldsnjmtc]['’]|\bqu['’]", " ", phrase, flags=re.I))
        noms |= {m for m in mots[1:] if m[0].isupper() and len(m) > 2}
    return noms


def media(url: str) -> str:
    return ".".join(urlsplit(url).netloc.lower().split(".")[-2:])


def officiel(url: str) -> bool:
    hote = urlsplit(url).netloc.lower()
    return any(hote == d or hote.endswith("." + d) for d in OFFICIELS)


def faits_confirmes(faits: list[dict], sources: list[dict]) -> list[dict]:
    """Garde un fait si des phrases réellement présentes dans les sources le prouvent : deux médias différents, ou une source
    officielle ; et chacun de ses nombres figure dans ces preuves chez deux médias (ou chez la source officielle)."""
    gardes = []
    for f in faits:
        preuves = [(p["source"], p["citation"]) for p in f.get("preuves", [])
                   if isinstance(p.get("source"), int) and 0 <= p["source"] < len(sources)
                   and citation_presente(p.get("citation", ""), sources[p["source"]]["texte"])]
        sur_officiel = [c for i, c in preuves if officiel(sources[i]["url"])]
        medias = {media(sources[i]["url"]) for i, _ in preuves}
        if not sur_officiel and len(medias) < 2:
            continue
        solide = all(
            n in nombres(" ".join(sur_officiel)) or len({media(sources[i]["url"]) for i, c in preuves if n in nombres(c)}) >= 2
            for n in nombres(f["fait"]))
        if solide:
            gardes.append({"id": len(gardes) + 1, "fait": f["fait"], "preuves": [{"source": i, "citation": c} for i, c in preuves]})
    return gardes


def problemes_du_texte(article: dict, faits: list[dict], sources: list[dict]) -> list[str]:
    par_id = {f["id"]: f for f in faits}

    def matiere(ids):
        return " ".join(f["fait"] + " " + " ".join(p["citation"] for p in f["preuves"]) for i, f in par_id.items() if i in ids)

    tout = matiere(set(par_id))
    blocs = [("titre", article.get("titre", ""), set(par_id)), ("en bref", article.get("chapeau", ""), set(par_id))]
    for s in article.get("sections", []):
        blocs.append(("intertitre", s.get("intertitre", ""), set(par_id)))
        blocs += [("paragraphe", p.get("texte", ""), set(p.get("faits", []))) for p in s.get("paragraphes", [])]
    blocs += [("lexique", f'{m.get("terme", "")} : {m.get("definition", "")}', set(par_id)) for m in article.get("lexique", [])]
    soucis = []
    textes_sources = normaliser(" ".join(s["texte"] for s in sources))
    connus = normaliser(tout)
    for nom, texte, ids in blocs:
        if nom == "paragraphe" and not ids & set(par_id):
            soucis.append(f"paragraphe sans fait cité : {texte[:70]}")
            continue
        for n in sorted(nombres(texte) - nombres(matiere(ids))):
            soucis.append(f"nombre « {n} » absent des faits ({nom}) : {texte[:70]}")
        for m in sorted(noms_propres(texte)):
            if nom != "lexique" and normaliser(m) not in connus:
                soucis.append(f"nom « {m} » absent des faits ({nom})")
        appui = normaliser(" ".join(par_id[i]["fait"] for i in ids if i in par_id))
        for phrase in re.split(r"(?<=[.!?…])\s+", texte):
            # « selon X » ajouté après coup : accepté seulement si un fait cité le dit avec les mêmes mots.
            for qui in re.findall(r"\b[Ss]elon ([^,.;:]{2,40})", phrase):
                if "selon " + normaliser(qui) not in appui:
                    soucis.append(f"{phrase} : attribution « selon {qui} » absente des faits")
        for cite in re.findall(r"[«\"]\s*([^«»\"]{8,}?)\s*[»\"]", texte):
            if normaliser(cite) not in textes_sources:
                soucis.append(f"citation introuvable dans les sources : {cite[:60]}")
    return soucis


def elaguer(article: dict, soucis: list[str]) -> dict:
    """Dernier recours : retire les phrases et définitions contestées. Retirer ne peut rien inventer."""
    rejets = [normaliser(re.split(r" : (?!.* : )| - ", x)[0]).strip(' ."\'') for x in soucis]

    def conteste(texte):
        t = normaliser(texte).strip(' ."\'')
        return any(r and (r in t or t in r) for r in rejets if len(r) >= 8)

    a = json.loads(json.dumps(article))
    for sec in a.get("sections", []):
        for p in sec.get("paragraphes", []):
            p["texte"] = " ".join(x for x in re.split(r"(?<=[.!?…])\s+", p.get("texte", "")) if not conteste(x))
        sec["paragraphes"] = [p for p in sec["paragraphes"] if p["texte"]]
    a["sections"] = [x for x in a.get("sections", []) if x["paragraphes"]]
    a["lexique"] = [m for m in a.get("lexique", []) if not conteste(m.get("terme", "") + " " + m.get("definition", ""))
                    and normaliser(m.get("terme", "")) not in rejets]
    return a


def longueur(article: dict) -> int:
    return len(" ".join([article.get("chapeau", "")] + [p["texte"] for s in article.get("sections", []) for p in s["paragraphes"]]).split())


def candidats(items: list[dict], deja: set[str]) -> list[dict]:
    jour = max((x.get("date") or "" for x in items), default="")
    bons = [x for x in items
            if x.get("date") == jour and not x.get("doublon_de") and not x.get("incoherent") and x["id"] not in deja
            and (x.get("importance_note") or 0) >= 4 and x.get("domaine_slug") not in EXCLUS
            and len([m for m in (x.get("source") or "").split(",") if m.strip()]) >= MEDIAS_MIN
            and len({media(u) for u in x.get("liens") or []}) >= 2 and not DECES.search(x.get("titre", ""))]
    return sorted(bons, key=lambda x: (-(x.get("importance_note") or 0), x.get("domaine_slug") == "international"))


def mots_du_titre(x: dict) -> set[str]:
    return {m[:6] for m in re.findall(r"\w+", normaliser(x.get("titre", ""))) if len(m) >= 5 or m.isdigit()}


def liens_du_sujet(sujet: dict, items: list[dict]) -> list[str]:
    """Les liens du sujet, plus ceux des fiches du même événement (elles partagent au moins un article source), un par média d'abord."""
    miens = list(sujet.get("liens") or [])
    for x in items:
        meme = set(x.get("liens") or []) & set(sujet.get("liens") or []) or (
            x.get("date") == sujet.get("date") and len(mots_du_titre(x) & mots_du_titre(sujet)) >= 3)
        if x["id"] != sujet["id"] and meme:
            miens += x.get("liens") or []
    uniques = list(dict.fromkeys(miens))
    premiers = list({media(u): u for u in reversed(uniques)}.values())[::-1]
    return premiers + [u for u in uniques if u not in premiers]


# ---------------------------------------------------------------------------
# Appels aux modèles
# ---------------------------------------------------------------------------
def demander(prompt: str, modele: str, cle: str, temperature: float = 0.1, journal: list | None = None) -> dict:
    texte, usage = call_openrouter(prompt, modele, cle, temperature=temperature, max_tokens=8000, timeout=180)
    if journal is not None:
        journal.append({"modele": usage.get("model"), "cout": usage.get("cost")})
    if isinstance(texte, dict):
        return texte
    return json.loads(strip_markdown_json_fence(texte))


def bloc_sources(sources: list[dict]) -> str:
    return "\n\n".join(f"### SOURCE {i} ({media(s['url'])})\n{s['texte']}" for i, s in enumerate(sources))


def choisir(liste: list[dict], cle: str, journal: list) -> dict:
    lignes = "\n".join(f"{i}. {x['titre']} — {x.get('resume', '')[:160]}" for i, x in enumerate(liste))
    r = demander("Choisis l'actualité qui a le plus besoin d'être EXPLIQUÉE à un lecteur français (règle, mécanisme, termes "
                 "techniques) et qui le concerne le plus. Réponds en JSON {\"numero\": n}.\n\n" + lignes, REDACTEUR, cle, journal=journal)
    n = r.get("numero")
    return liste[n] if isinstance(n, int) and 0 <= n < len(liste) else liste[0]


def extraire(sujet: dict, sources: list[dict], cle: str, journal: list) -> list[dict]:
    r = demander(
        f"Sujet : {sujet['titre']}\nRelève au plus 20 faits utiles pour l'expliquer (ce qui s'est passé, pourquoi, qui dit quoi, "
        "ce que cela change), rédigés en français naturel (pas de calque : « front » et non « lignes »). Un fait = une seule affirmation. N'ajoute rien de tes connaissances. Pour chaque "
        "fait, donne la preuve : le numéro de la source et une phrase recopiée EXACTEMENT, caractère pour caractère, dans sa langue "
        "d'origine. Réponds en JSON {\"faits\": [{\"fait\": \"...\", \"preuves\": [{\"source\": 0, \"citation\": \"...\"}]}]}.\n\n"
        + bloc_sources(sources), REDACTEUR, cle, journal=journal)
    return r.get("faits", [])


def confirmer(faits: list[dict], sources: list[dict], cle: str, journal: list) -> list[dict]:
    """Une question par source : interrogé sur toutes à la fois, le modèle oublie des confirmations."""
    liste = "\n".join(f"{i}. {f['fait']}" for i, f in enumerate(faits))
    for n, source in enumerate(sources):
        r = demander(
            "Pour chaque fait numéroté, cherche dans le texte une phrase qui l'établit entièrement (mêmes chiffres, mêmes personnes, "
            "même sens). Recopie-la EXACTEMENT, dans sa langue. Ne réponds rien pour un fait que le texte ne dit pas. Réponds en JSON "
            "{\"faits\": [{\"numero\": 0, \"citation\": \"...\"}]}.\n\nFAITS\n" + liste + "\n\nTEXTE\n" + source["texte"],
            CONTROLEUR, cle, journal=journal)
        for x in r.get("faits", []):
            i = x.get("numero")
            if isinstance(i, int) and 0 <= i < len(faits):
                faits[i]["preuves"] = list(faits[i].get("preuves", [])) + [{"source": n, "citation": x.get("citation", "")}]
    return faits


STYLE = """Tu es journaliste dans un quotidien français et tu écris la rubrique « Décryptage » : expliquer clairement à un lecteur
curieux qui n'a pas suivi l'affaire.

STYLE
- Titre court (12 mots au plus), informatif, qui donne envie, sans sensationnalisme.
- Chapeau de 2 phrases : l'information principale, puis ce que l'article aide à comprendre. Jamais « Voici les faits ».
- L'important d'abord. Puis le contexte, puis les positions de chacun, puis ce qui reste ouvert.
- 3 intertitres précis et parlants (pas « Ce qui s'est passé » ni « Pourquoi cela compte »).
- Paragraphes de 2 ou 3 phrases, une idée par paragraphe, reliés par des transitions (« Mais », « En face », « Reste que »).
- Phrases de longueur variée, voix active, français naturel : aucun calque de l'anglais.
- Explique chaque mot technique à sa première apparition, en quelques mots.
- Attribue les affirmations en variant les verbes (affirme, assure, conteste, précise), sans répéter « a déclaré que ».

RIGUEUR
- Utilise UNIQUEMENT les faits fournis : aucun autre nombre, nom, date, cause ou conséquence.
- Une déclaration n'est pas une vérité établie : garde son auteur, tel qu'il figure dans le fait, et n'en ajoute aucun.
- Pas de scénarios, de prévisions ni d'avis. N'utilise pas tous les faits s'ils se répètent.
- Écris les nombres en chiffres, tels qu'ils figurent dans les faits. Espace avant « : ».
- 300 à 450 mots. Lexique de 3 termes employés dans l'article, définitions d'une phrase, sans chiffres."""


def rediger(sujet: dict, faits: list[dict], cle: str, journal: list, corrections: list[str], modele: str = REDACTEUR) -> dict:
    prompt = (
        STYLE + "\n\nRéponds en JSON {\"titre\": \"...\", \"chapeau\": \"...\", \"sections\": [{\"intertitre\": \"...\", "
        "\"paragraphes\": [{\"texte\": \"...\", \"faits\": [1, 2]}]}], \"lexique\": [{\"terme\": \"...\", \"definition\": \"...\"}], "
        "\"image\": \"2 à 4 mots anglais pour chercher une photo d'illustration sans personnalité\"}.\n\n"
        f"Sujet : {sujet['titre']}\nFAITS\n" + "\n".join(f"{f['id']}. {f['fait']}" for f in faits))
    if corrections:
        prompt += "\n\nTa version précédente a été refusée. Corrige ces points :\n- " + "\n- ".join(corrections[:15])
    return demander(prompt, modele, cle, temperature=0.5, journal=journal)


def relire(article: dict, faits: list[dict], cle: str, journal: list) -> list[str]:
    r = demander(
        "Relis l'article phrase par phrase. Signale chaque affirmation que les faits ne prouvent pas (cause ajoutée, exagération, "
        "généralisation, parti pris, propos attribué à la mauvaise personne) et chaque définition du lexique inexacte. Ne signale pas le style, "
        "les transitions ni les reformulations fidèles. Réponds en JSON "
        "{\"problemes\": [\"phrase : raison\"]}.\n\nFAITS\n" + "\n".join(f"{f['id']}. {f['fait']}" for f in faits)
        + "\n\nARTICLE\n" + json.dumps(article, ensure_ascii=False), CONTROLEUR, cle, journal=journal)
    return [str(p) for p in r.get("problemes", [])]


def produire(sujet: dict, cle: str, liens: list[str] | None = None, lire=fetch_source_full_text) -> dict:
    journal: list = []
    fiche = {"sujet": sujet["id"], "titre_sujet": sujet["titre"], "cree_le": dt.datetime.now(dt.timezone.utc).isoformat(),
             "statut": "refusé", "couts": journal}
    sources = [{"url": u, "texte": t} for u in (liens or sujet.get("liens", []))[:12] if (t := lire(u, max_chars=7000))]
    fiche["sources"] = [s["url"] for s in sources]
    if len({media(s["url"]) for s in sources}) < 2:
        return dict(fiche, motif="moins de deux médias lisibles")
    releves = extraire(sujet, sources, cle, journal)
    faits = faits_confirmes(confirmer(releves, sources, cle, journal), sources)
    fiche.update(faits=faits, faits_releves=[f.get("fait") for f in releves])
    if len(faits) < FAITS_MIN:
        return dict(fiche, motif=f"{len(faits)} faits confirmés seulement (minimum {FAITS_MIN})")
    soucis: list[str] = []
    for _ in range(3):
        article = rediger(sujet, faits, cle, journal, soucis)
        soucis = problemes_du_texte(article, faits, sources) or relire(article, faits, cle, journal)
        fiche.update(article=article, problemes=soucis)
        if not soucis:
            return dict(fiche, statut="brouillon")
    article = elaguer(article, soucis)
    soucis = problemes_du_texte(article, faits, sources) or relire(article, faits, cle, journal)
    fiche.update(article=article, problemes=soucis)
    if not soucis and longueur(article) >= MOTS_MIN:
        return dict(fiche, statut="brouillon")
    return dict(fiche, motif="contrôle non passé après trois rédactions et retrait des phrases contestées")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sujet")
    args = ap.parse_args()
    cle = os.environ.get("OPENROUTER_API_KEY", "")
    if not cle:
        print("OPENROUTER_API_KEY absente.", file=sys.stderr)
        return 1
    items = json.loads(ACTUALITES.read_text(encoding="utf-8"))
    BROUILLONS.mkdir(parents=True, exist_ok=True)
    deja = {json.loads(f.read_text(encoding="utf-8")).get("sujet") for f in BROUILLONS.glob("*.json")}
    if args.sujet:
        sujet = next(x for x in items if x["id"] == args.sujet)
    else:
        liste = candidats(items, deja)[:10]
        if not liste:
            print("Aucun sujet ne remplit les critères.")
            return 0
        sujet = choisir(liste, cle, [])
    fiche = produire(sujet, cle, liens_du_sujet(sujet, items))
    sortie = BROUILLONS / f"{dt.date.today().isoformat()}-{sujet['id'][:50].strip('-')}.json"
    sortie.write_text(json.dumps(fiche, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    cout = sum(float(c.get("cout") or 0) for c in fiche["couts"])
    print(f"{fiche['statut']} : {sujet['titre']}\n{fiche.get('motif', '')}\n{len(fiche.get('faits', []))} faits confirmés, "
          f"coût {cout:.4f} $\n{sortie}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
