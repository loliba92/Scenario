"""Alimente la file de sujets UNIQUEMENT à partir des flux RSS sélectionnés (veille_sources.py).

Aucune recherche web, aucune tendance Google : un sujet n'entre dans la file que s'il vient
d'articles de médias de la liste, et chaque sujet garde la trace de ses articles de départ.

Chaîne, entièrement automatique (aucune validation humaine) :
  flux → regroupement → score (veille_flux.py) → dossier par le modèle (problématique) →
  PORTES en code → entrée « validée » dans data/sujets.json, avec sa provenance.

Les portes (un sujet refusé garde son motif dans data/veille-candidats.json) :
  1. au moins deux médias indépendants (une source de fond suffit en sciences et grand futur) ;
  2. le modèle juge l'issue réellement ouverte (`retenu`) ;
  3. dossier complet : accroche, contexte, rationnel « La question : », 4 mots-clés, 3 scénarios ;
  4. aucun doublon avec une édition publiée ni avec un sujet déjà en file ;
  5. variété : pas plus de deux sujets du même thème (éditions des 14 jours + file en attente) ;
  6. stock : une section qui a déjà assez de sujets en attente n'en reçoit pas d'autres.

Usage :
    OPENROUTER_API_KEY=… python3 scripts/edition/alimenter_depuis_flux.py [--dry-run] [--registre sciences]
"""
import argparse
import json
import os
import re
import sys
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import controle_doublon as cd  # noqa: E402
import generate_hot_topics as ht  # noqa: E402
import sujets as sj  # noqa: E402
import veille_flux as vf  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
CANDIDATS_JSON = REPO / "data" / "veille-candidats.json"

# registre de la veille -> (clé de section dans data/sujets.json, libellé)
SECTIONS = {
    vf.GEO: ("geopolitique", "Géopolitique"),
    vf.FRANCE: ("actualite_francaise", "Actu. française"),
    vf.ECO: ("economie", "Économie & finance"),
    vf.SCIENCES: ("sciences", "Sciences"),
    vf.CULTURE: ("culture", "Culture"),
    vf.SPORT: ("sport", "Sport"),
    # Pas de « grand futur » (décision du 30 novembre 2026) : le mardi prend un sujet de ces registres, en rotation
    # (sujets.MARDI_ROTATION), après les suggestions de lecteurs.
}
CANDIDATS_PAR_REGISTRE = 8       # dossiers demandés au modèle par registre
MAX_AJOUTS_PAR_REGISTRE = 2      # sujets ajoutés au plus par passage et par registre
STOCK_MAX_PAR_SECTION = 8        # au-delà, la section a assez de sujets en attente
MAX_PAR_THEME = 2                # éditions des 14 jours + sujets en attente, par thème
MIN_CONTEXTE, MIN_RATIONNEL, MIN_MOTS_CLES = 250, 150, 4
NOTE_ENJEU_MIN = 4              # sur 5, donnée par le modèle avec une consigne sévère
MIN_CHIFFRES = 2                # nombres distincts dans le contexte : sans chiffre, pas de scénario chiffrable
PREFIXE_PROVENANCE = "Origine : flux RSS"
REGISTRES_OU_LE_FOND_SUFFIT = {vf.SCIENCES, vf.FUTUR}


def en_attente(data, cle):
    """Sujets d'une section qui attendent d'être traités ET viennent des flux (note de provenance).
    Les anciens sujets (recherche web) ne comptent pas : ils restent sous les sujets des flux."""
    sec = next(s for s in data["sections"] if s["cle"] == cle)
    return [e for e in sec["entrees"] if e["type"] == "sujet" and e.get("statut") != "publie"
            and e.get("validation") == "valide" and str(e.get("note") or "").startswith(PREFIXE_PROVENANCE)]


def themes_en_attente(data):
    """{thème: nombre de sujets en attente dans TOUTE la file}."""
    compte = {}
    for _, e in sj.sujets(data):
        if e.get("statut") == "publie":
            continue
        t = vf.theme_de(e["titre"])
        if t:
            compte[t] = compte.get(t, 0) + 1
    return compte


def dossier_complet(d):
    """Liste des manques du dossier (vide si complet)."""
    m = []
    if not 30 <= len(str(d.get("accroche") or "")) <= 130:
        m.append("accroche (30 à 130 caractères)")
    if len(str(d.get("contexte") or "").strip()) < MIN_CONTEXTE:
        m.append(f"contexte (au moins {MIN_CONTEXTE} caractères)")
    if len(str(d.get("rationnel") or "").strip()) < MIN_RATIONNEL or not str(d["rationnel"]).startswith("La question"):
        m.append(f"rationnel (au moins {MIN_RATIONNEL} caractères, commençant par « La question : »)")
    if len([k for k in d.get("mots_cles") or [] if str(k).strip()]) < MIN_MOTS_CLES:
        m.append(f"mots-clés (au moins {MIN_MOTS_CLES})")
    if len(set(re.findall(r"\d[\d\s.,]*\d|\d", str(d.get("contexte") or "")))) < MIN_CHIFFRES:
        m.append(f"au moins {MIN_CHIFFRES} chiffres ou dates dans le contexte")
    sc = d.get("scenarios") or {}
    if not all(str(sc.get(k) or "").strip() for k in ("favorable", "stable", "degrade")):
        m.append("trois scénarios")
    return m


def sources_de_depart(candidat, maxi=4):
    """Un article par média (le premier), avec son adresse réelle : c'est la preuve d'origine."""
    vus, out = set(), []
    for a in candidat["articles"]:
        media = a["source"].split(" — ")[0]
        if media in vus or not str(a.get("lien") or "").startswith("http"):
            continue
        vus.add(media)
        out.append({"titre": f"{media} — {a['titre']}"[:200], "url": a["lien"]})
        if len(out) >= maxi:
            break
    return out


def appliquer_portes(registre, candidat, ctx):
    """(True, "") si le candidat passe toutes les portes, sinon (False, motif)."""
    d = candidat.get("dossier")
    if not d:
        return False, "pas de dossier (hors des meilleurs candidats demandés)"
    n_medias = len(candidat["medias"])
    de_fond = bool(set(candidat["familles"]) & vf.FAMILLES_PROFONDES)
    if n_medias < 2 and not (de_fond and registre in REGISTRES_OU_LE_FOND_SUFFIT):
        return False, f"porte 1 : {n_medias} média seulement"
    if not d["retenu"]:
        return False, f"porte 2 : {d.get('motif_ecart') or 'issue non ouverte'}"
    if d.get("registre") != registre:
        return False, f"porte 2 : relève du registre « {d.get('registre')} », pas de « {registre} »"
    if registre == vf.FUTUR and d.get("horizon") not in ("moyen", "long"):
        return False, f"porte 2 : horizon « {d.get('horizon')} » : le grand futur demande 1 à 30 ans"
    if int(d.get("note_enjeu") or 0) < NOTE_ENJEU_MIN:
        return False, f"porte 2 : enjeu structurel jugé trop faible ({d.get('note_enjeu')}/5, minimum {NOTE_ENJEU_MIN})"
    manques = dossier_complet(d)
    if manques:
        return False, "porte 3 : dossier incomplet — " + ", ".join(manques)
    sources = sources_de_depart(candidat)
    if len({urlparse(s["url"]).netloc.removeprefix("www.") for s in sources}) < (1 if de_fond and n_medias < 2 else 2):
        return False, "porte 1 : moins de deux adresses d'articles distinctes"
    if candidat["titre_brut"] in ctx["utilises"]:
        return False, "porte 4 : cet article de départ a déjà servi à un autre sujet de ce passage"
    connu = ht.find_near_duplicate(d["accroche"], ctx["connus"] + ctx["publies"]) or ht.find_near_duplicate(candidat["titre_brut"], ctx["publies"])
    if connu:
        return False, f"porte 4 : doublon de « {connu[:90]} »"
    theme = vf.theme_de(d["accroche"] + " " + candidat["titre_brut"])
    deja = ctx["themes_recents"].get(theme, 0) + ctx["themes_file"].get(theme, 0) if theme else 0
    if theme and deja >= MAX_PAR_THEME:
        return False, f"porte 5 : thème « {theme} » déjà présent {deja} fois (éditions des 14 jours + file)"
    return True, ""


def provenance(candidat, registre, today):
    """Note de méthode : d'où vient le sujet, pour qu'on puisse le retracer."""
    sc = candidat["score"]
    liens = " | ".join(s["url"] for s in sources_de_depart(candidat))
    return (f"{PREFIXE_PROVENANCE} du {today.isoformat()} (aucune recherche web), ajouté automatiquement par "
            f"scripts/edition/alimenter_depuis_flux.py. {len(candidat['medias'])} média(s) : "
            f"{', '.join(candidat['medias'][:8])}. Pays : {', '.join(candidat['pays'])}. Registre de veille : {registre}. "
            f"Score de priorité {sc['total']:.0f}/100 (rang {candidat['rang']}). Titre d'origine : "
            f"« {candidat['titre_brut'][:140]} ». Articles de départ : {liens}. "
            "Les faits restent à recouper avant rédaction (champ « à vérifier »).")


def registre_verifie(registre, dossier):
    """Vérification de l'affectation par le modèle. La rubrique propose un registre ; si le modèle juge que le sujet
    relève clairement d'un autre domaine de la liste, c'est ce domaine qui compte (le sujet est déplacé, pas perdu).
    Le grand futur ne reçoit et ne donne jamais de sujet : il a ses propres règles (horizon long)."""
    propose = (dossier or {}).get("registre")
    if registre != vf.FUTUR and propose in SECTIONS and propose != vf.FUTUR:
        return propose
    return registre


def traiter_registre(data, doc, registre, today, modele, cle_api, dry_run, ctx):
    """Les candidats affectés à un registre : dossiers, vérification du domaine, portes, insertion.
    `doc` vient de veille_flux.veille_jour(). Chaque candidat reçoit sa décision (« ajouté » ou « écarté ») et son motif.
    Un sujet que le modèle range dans un autre domaine y est inséré (stock et limites de CE domaine)."""
    stocks, ajouts = ctx["stocks"], ctx["ajouts"]
    stocks.setdefault(registre, len(en_attente(data, SECTIONS[registre][0])))
    if doc["candidats"] and stocks[registre] < STOCK_MAX_PAR_SECTION:
        vf.problematiser(doc, CANDIDATS_PAR_REGISTRE, modele, cle_api, today)
    journal, ajoutes = [], []
    for c in doc["candidats"]:
        final = registre_verifie(registre, c.get("dossier"))
        cle, libelle = SECTIONS[final]
        stocks.setdefault(final, len(en_attente(data, cle)))
        if stocks[final] >= STOCK_MAX_PAR_SECTION:
            ok, motif = False, f"porte 6 : section « {libelle} » déjà approvisionnée ({stocks[final]} sujets en attente)"
        elif ajouts.get(final, 0) >= MAX_AJOUTS_PAR_REGISTRE:
            ok, motif = False, f"limite de {MAX_AJOUTS_PAR_REGISTRE} ajout(s) par passage atteinte pour « {libelle} »"
        else:
            ok, motif = appliquer_portes(final, c, ctx)
        entree = {"registre": registre, "registre_verifie": final, "rang": c["rang"], "titre_brut": c["titre_brut"],
                  "score": c["score"]["total"], "medias": c["medias"], "decision": "ajouté" if ok else "écarté", "motif": motif}
        c["decision"], c["motif"], c["registre_verifie"] = entree["decision"], motif, final
        if ok:
            d = c["dossier"]
            if not dry_run:
                e = sj.ajouter(data, cle, d["accroche"].strip(), tag=libelle, validation="valide", origine="veille",
                               ajoute_le=today.isoformat(), note=provenance(c, final, today),
                               question=d.get("question") or None, contexte=d["contexte"].strip(),
                               rationnel=d["rationnel"].strip(), a_verifier=d.get("a_verifier") or None,
                               mots_cles=[str(k).strip() for k in d["mots_cles"] if str(k).strip()],
                               scenarios=d["scenarios"], sources=sources_de_depart(c))
                entree["id"] = e["id"]
            ajoutes.append({"date": today.isoformat(), "registre": libelle, "section": libelle,
                            "accroche": d["accroche"].strip(), "tag": libelle})
            ctx["connus"].append(d["accroche"])
            ctx["utilises"].add(c["titre_brut"])
            theme = vf.theme_de(d["accroche"] + " " + c["titre_brut"])
            if theme:
                ctx["themes_file"][theme] = ctx["themes_file"].get(theme, 0) + 1
            stocks[final] += 1
            ajouts[final] = ajouts.get(final, 0) + 1
        journal.append(entree)
    return ajoutes, journal


def ecrire_candidats(docs, today, pannes, data, maxi=12):
    """Écrit le JSON lisible de la veille du jour : par registre, les meilleurs candidats avec leurs articles de départ,
    leur dossier et la décision prise. C'est la trace complète « flux RSS → sujet »."""
    sortie = {"version": vf.SCHEMA_VERSION, "genere_le": today.isoformat(), "sources_en_panne": sorted(pannes),
              "prochains_sujets": sj.prochains(data, today, 7), "registres": {}}
    for registre, doc in docs.items():
        cands = []
        for c in doc["candidats"][:maxi]:
            c = dict(c)
            c["articles"] = [{k: a[k] for k in ("source", "titre", "lien")} for a in c["articles"][:3]]
            cands.append(c)
        sortie["registres"][registre] = {"candidats": cands, "deja_traites": doc["deja_traites"][:5]}
    CANDIDATS_JSON.write_text(json.dumps(sortie, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def ajouter_prochains_au_resume(data, today):
    """Ajoute au récapitulatif de l'issue GitHub les 7 prochains sujets et leur origine : on voit si les sujets
    des flux remplacent les anciens."""
    lignes = ["", "### Prochains sujets (origine : flux RSS ou ancien sujet)"]
    for p_ in sj.prochains(data, today, 7):
        lignes.append(f"- {p_['date']} ({p_['jour']}) [{p_['origine'] or '-'}] {p_['titre'] or 'aucun sujet : auto-sélection'}")
    with open(ht.RUN_SUMMARY, "a", encoding="utf-8") as f:
        f.write("\n".join(lignes) + "\n")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--registre", choices=list(SECTIONS), default=None)
    p.add_argument("--dry-run", action="store_true", help="n'écrit rien dans la file")
    p.add_argument("--model", default=vf.MODELE_PAR_DEFAUT)
    args = p.parse_args(argv)
    cle_api = os.environ.get("OPENROUTER_API_KEY")
    if not cle_api:
        print("ERREUR : OPENROUTER_API_KEY absent de l'environnement.", file=sys.stderr)
        return 1
    today = date.today()
    data, _ = sj.load_synced()
    editions = cd.editions_publiees()
    ctx = {
        "publies": [t for _, t in editions],
        "connus": [e["titre"] for _, e in sj.sujets(data)] + [t for _, t in editions],
        "themes_recents": vf.themes_recents(editions, today),
        "themes_file": themes_en_attente(data),
        "utilises": set(),
        "stocks": {}, "ajouts": {},
    }
    ajoutes, journal = [], []
    docs = vf.veille_jour(today, limite=25)
    pannes = next(iter(docs.values()))["sources"]["en_panne"]
    for registre in ([args.registre] if args.registre else list(SECTIONS)):
        try:
            a, j = traiter_registre(data, docs[registre], registre, today, args.model, cle_api, args.dry_run, ctx)
        except Exception as e:  # un registre en erreur n'arrête pas les autres
            print(f"[{registre}] ERREUR : {type(e).__name__}: {e}", file=sys.stderr)
            continue
        ajoutes += a
        journal += j
        print(f"{registre} : {len(a)} ajouté(s), {sum(1 for x in j if x['decision'] == 'écarté')} écarté(s)")
        for x in j:
            if x["decision"] == "ajouté" or x["motif"].startswith("porte"):
                print(f"   {'+' if x['decision'] == 'ajouté' else '-'} {x['titre_brut'][:80]} → {x['motif'] or 'OK'}")
    if not args.dry_run:
        ecrire_candidats(docs, today, pannes, data)
    if args.dry_run:
        print(f"\n--dry-run : {len(ajoutes)} sujet(s) auraient été ajoutés.")
        return 0
    if ajoutes:
        sj.save_both(data)
        ht.write_run_summary(ajoutes, today)
        ajouter_prochains_au_resume(data, today)
    history = ht.update_hot_topics_history(ajoutes)
    ht.update_dashboard_card(today, history, data)
    print(f"\n{len(ajoutes)} sujet(s) ajouté(s) depuis les flux ; décisions détaillées : data/veille-candidats.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
