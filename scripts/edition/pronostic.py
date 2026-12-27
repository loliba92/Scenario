#!/usr/bin/env python3
"""Le pronostic de l'édition : une question qui se tranche, un scénario favori assumé, plus de « 25 / 50 / 25 » par défaut.

Constat du 25 décembre 2026 : le scénario « stable » arrivait en tête de 138 éditions sur 155, presque toujours entre 45 et 55 %.
Règles : docs/regles-pronostic.md (lues par la recherche et par la rédaction).
- controle(brief) : ce qui ne va pas, en clair (aucun appel).
- trancher(brief, …) : si le contrôle refuse, un seul appel bref, sans recherche web, corrige la question et les scénarios à partir des
  faits déjà vérifiés. Jamais bloquant : en cas d'échec, le brief d'origine est gardé.

Essai : python3 scripts/edition/pronostic.py --brief editorial-briefs/AAAA-MM-JJ.json --out /tmp/brief.json
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
REGLES = RACINE / "docs" / "regles-pronostic.md"
CLES = ("favorable", "stable", "degrade")
MODELE = "google/gemini-3.7-flash"
FLOU = re.compile(r"statu quo|compromis partiel|tensions? persist|situation incertaine|reste(?:nt)? (?:fragile|incertain)", re.I)
QUESTION_FLOUE = re.compile(r"\b(?:peut|peuvent|pourra|pourrait)-(?:il|elle|on|ils|elles)\b|quel avenir", re.I)


def regles():
    return REGLES.read_text(encoding="utf-8").strip()


def reponse(brief):
    """La réponse nette à la question : « oui » ou « non », avec la somme des scénarios qui y mènent. None si le brief ne permet pas de la dire."""
    sp = brief.get("scenarios_prospectifs") or {}
    camps = {"oui": 0, "non": 0}
    for k in CLES:
        s = sp.get(k) or {}
        if s.get("reponse") not in camps or not isinstance(s.get("probabilite_suggeree"), (int, float)):
            return None
        camps[s["reponse"]] += s["probabilite_suggeree"]
    if not camps["oui"] or not camps["non"] or camps["oui"] == camps["non"]:
        return None
    mot = max(camps, key=camps.get)
    return {"mot": mot, "pct": camps[mot], "raison": str((brief.get("pronostic") or {}).get("raison") or "").strip()}


def scenarios_de(brief, mot):
    """Les scénarios qui mènent à cette réponse (« oui » ou « non »)."""
    sp = brief.get("scenarios_prospectifs") or {}
    return [k for k in CLES if (sp.get(k) or {}).get("reponse") == mot]


def trop_proches(brief, appel, modele, api_key):
    """Second regard, sans les chiffres : deux scénarios peuvent-ils être vrais le même jour ? (25 décembre 2026 : deux des trois issues de la
    présidentielle annonçaient le même second tour.) Renvoie (défauts, coût) ; muet en cas d'échec."""
    sp = brief["scenarios_prospectifs"]
    demande = (f"Question : {brief['sujet']['question_posee']}\n\n" + "\n".join(f"{k} (réponse annoncée : {sp[k].get('reponse')}) : {sp[k].get('resume')}" for k in CLES)
               + "\n\nTu contrôles ces trois scénarios. 1) À l'échéance, deux d'entre eux pourraient-ils être vrais en même temps, ou décrivent-ils au fond "
               "le même résultat ? 2) La réponse annoncée (oui ou non) est-elle bien celle que donne chaque scénario à la question ? 3) La question "
               f"garde-t-elle l'enjeu du sujet « {brief['sujet'].get('h1')} », ou a-t-elle été adoucie au point que sa réponse est presque acquise d'avance ? "
               'Réponds uniquement en JSON : {"defauts": ["une phrase précise par défaut réel"]}, liste vide si tout va bien.')
    try:
        r, usage = appel(demande, modele, api_key, temperature=0, max_tokens=1200, timeout=90)
        return [f"scénarios : {x}" for x in (r.get("defauts") or [])[:3] if isinstance(x, str)], (usage or {}).get("cost") or 0
    except Exception as e:  # noqa: BLE001
        print(f"[pronostic] second regard indisponible ({type(e).__name__})", file=sys.stderr)
        return [], 0.0


def controle(brief):
    """Liste des défauts ; vide si le brief tranche."""
    sp, p = brief.get("scenarios_prospectifs") or {}, brief.get("pronostic")
    q = (brief.get("sujet") or {}).get("question_posee") or ""
    if not all(isinstance(sp.get(k), dict) for k in CLES):
        return ["scenarios_prospectifs incomplet"]
    pct = {k: sp[k].get("probabilite_suggeree") for k in CLES}
    if not all(isinstance(v, (int, float)) for v in pct.values()):
        return ["probabilite_suggeree : un nombre par scénario"]
    d = []
    if sum(pct.values()) != 100:
        d.append(f"la somme des trois probabilités fait {sum(pct.values())}, pas 100")
    if QUESTION_FLOUE.search(q):
        d.append("question_posee ne se tranche pas : demander si un fait précis aura lieu avant une date")
    for k in CLES:
        m = FLOU.search(sp[k].get("resume") or "")
        if m:
            d.append(f"scénario {k} : « {m.group(0)} » ne dit pas ce qui se passe")
    if reponse(brief) is None:
        d.append("chaque scénario doit répondre « oui » ou « non » à la question (champ reponse), avec au moins un scénario de chaque côté et sans égalité")
    if not isinstance(p, dict):
        return d + ["pronostic manquant"]
    favori = max(CLES, key=lambda k: pct[k])
    if p.get("favori") not in CLES or pct[p["favori"]] != pct[favori]:
        d.append(f"pronostic.favori doit être le scénario le plus probable ({favori})")
    for champ in ("echeance", "raison", "second", "contraire"):
        if not str(p.get(champ) or "").strip():
            d.append(f"pronostic.{champ} vide")
    autres = sorted(pct[k] for k in CLES if k != favori)
    if (autres[0] == autres[1] or (pct[favori] <= 50 and autres[1] - autres[0] <= 10)) and len(str(p.get("indecision") or "")) < 40:
        d.append(f"répartition {pct['favorable']} / {pct['stable']} / {pct['degrade']} : les deux autres issues ne sont pas départagées. "
                 "Comparer les trois à partir des faits, ou expliquer dans pronostic.indecision quel fait précis manque")
    ids = {s.get("id") for s in brief.get("sources") or []}
    for c in p.get("precedents") or []:
        if not isinstance(c, dict) or c.get("source") not in ids:
            d.append("pronostic.precedents : chaque cas cite l'id d'une source du brief, sinon le retirer")
            break
    return d


CREUX = re.compile(r"^((?:<[^>]+>|\s)*)Dans ce (?:premier|deuxième|second|troisième|dernier) scénario(?: prospectif)?,?\s+(\w)", re.I)
ANNONCE = re.compile(r"((?:Notre réponse|Ce qui nous donnerait tort)\s?:(?:</strong>)?\s)(L'|Le |La |Les |Un |Une |Des )")


CALCUL = re.compile(r"(Notre réponse\s?:(?:</strong>)?\s(?:oui|non), à \d+\s?%)\s\([^)]*%[^)]*\)")   # « (en cumulant … à 55 % et … à 20 %) »


def nettoyer(content):
    """Retire l'entrée en matière creuse des cartes ; minuscule après « Le plus probable : »."""
    for k in CLES:
        c = (content.get("cards") or {}).get(k)
        if isinstance(c, dict) and isinstance(c.get("pct"), (int, float)):      # le mot-repère suit toujours le chiffre
            c["gauge_word"] = "Peu probable" if c["pct"] <= 25 else "Probable" if c["pct"] <= 50 else "Assez probable" if c["pct"] <= 75 else "Très probable"
        if isinstance(c, dict) and isinstance(c.get("why"), list):
            c["why"] = [CREUX.sub(lambda m: m.group(1) + m.group(2).upper(), w) if isinstance(w, str) else w for w in c["why"]]
    if isinstance(content.get("essentiel_box"), list):
        content["essentiel_box"] = [CALCUL.sub(r"\1", ANNONCE.sub(lambda m: m.group(1) + m.group(2).lower(), t)) if isinstance(t, str) else t for t in content["essentiel_box"]]
    return content


def consigne(brief, defauts):
    faits = {k: brief.get(k) for k in ("date", "sujet", "faits_verifies", "acteurs", "chronologie_cle", "indicateurs_kpi",
                                      "sources", "a_ne_pas_affirmer", "scenarios_prospectifs", "pronostic") if brief.get(k)}
    faits["sujet"] = {k: v for k, v in (brief.get("sujet") or {}).items() if k in ("h1", "question_posee", "angle", "domain")}
    return (f"Tu es prévisionniste pour un site d'actualité français. Applique ces règles à la lettre.\n\n{regles()}\n\n"
            "=== CE QUI NE VA PAS DANS LA VERSION ACTUELLE ===\n" + "\n".join(f"- {x}" for x in defauts) +
            f"\n\n=== LE DOSSIER VÉRIFIÉ ===\n{json.dumps(faits, ensure_ascii=False, indent=1)}\n\n"
            "Réécris seulement la question, les trois scénarios et le pronostic. La question appelle une réponse par oui ou par non ; chaque scénario "
            "y répond (`reponse`). `raison` explique cette réponse, celle que donnent les scénarios additionnés. N'ajoute aucun fait, aucun chiffre, aucun nom absent "
            "du dossier. Un bilan ou une affirmation donnés par un seul camp gardent leur source (« l'armée dit avoir… »). Français simple, phrases courtes. Commence par décider quel scénario est le plus probable et pourquoi, puis "
            "donne les chiffres. Réponds uniquement avec cet objet JSON :\n"
            '{"question_posee": "≤ 150 caractères", "scenarios_prospectifs": {"favorable": {"resume": "≤ 45 mots", '
            '"reponse": "oui|non", "probabilite_suggeree": 0}, "stable": {…}, "degrade": {…}}, "pronostic": {"favori": "favorable|stable|degrade", '
            '"echeance": "date ou saison précise", "raison": "une phrase", "second": "une phrase", "contraire": "une phrase", '
            '"precedents": [{"cas": "…", "issue": "…", "source": "id de sources[]"}], "indecision": ""}}')


def trancher(brief, api_key, modele=MODELE, appel=None):
    """Renvoie (brief, défauts restants, coût). Le brief n'est changé que si la réécriture passe le contrôle ou l'améliore."""
    if appel is None:
        from generate_daily_edition import call_openrouter as appel
    defauts, cout = controle(brief), 0.0
    if not defauts:
        defauts, cout = trop_proches(brief, appel, modele, api_key)
    if not defauts:
        return brief, [], cout
    meilleur, reste, courant = brief, defauts, defauts
    for _ in range(2):
        try:
            r, usage = appel(consigne(meilleur, courant), modele, api_key, temperature=0.3, max_tokens=3000, timeout=120)
        except Exception as e:  # noqa: BLE001
            print(f"[pronostic] appel en échec ({type(e).__name__}) : version précédente gardée", file=sys.stderr)
            break
        cout += (usage or {}).get("cost") or 0
        if not isinstance(r, dict) or not isinstance(r.get("scenarios_prospectifs"), dict) or not 20 <= len(r.get("question_posee") or "") <= 300:
            continue
        essai = {**brief, "sujet": {**brief["sujet"], "question_posee": r["question_posee"]},
                 "scenarios_prospectifs": r["scenarios_prospectifs"], "pronostic": r.get("pronostic")}
        courant = controle(essai)
        if not courant:
            courant, c = trop_proches(essai, appel, modele, api_key)
            cout += c
        if len(courant) < len(reste) or controle(meilleur) and not controle(essai) or reponse(essai) and not reponse(meilleur):
            meilleur, reste = essai, courant
        if not reste:
            break
    return meilleur, reste, cout


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--brief", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", default=MODELE)
    a = ap.parse_args()
    b = json.loads(Path(a.brief).read_text(encoding="utf-8"))
    n, reste, cout = trancher(b, os.environ.get("OPENROUTER_API_KEY") or "", a.model)
    Path(a.out).write_text(json.dumps(n, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"avant": controle(b), "reste": reste, "question": n["sujet"]["question_posee"],
                      "scenarios": n["scenarios_prospectifs"], "pronostic": n.get("pronostic"), "cout": cout}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
