"""Alimente la file de sujets UNIQUEMENT à partir des flux RSS sélectionnés (veille_sources.py).

Aucune recherche web, aucune tendance Google : un sujet n'entre dans la file que s'il vient d'articles de médias de la
liste, et chaque sujet garde la trace de ses articles de départ.

Chaîne, entièrement automatique (aucune validation humaine) :
  1. tous les flux sont lus ensemble, tous domaines mélangés ;
  2. les articles sont regroupés par sujet et classés dans UN SEUL classement (veille_flux.py) ;
  3. pour les meilleurs sujets, le modèle DÉTERMINE LE DOMAINE d'après le contenu du sujet (géopolitique, France, économie,
     sciences, culture, sport, ou aucun) et écrit le dossier ;
  4. des PORTES en code décident, puis le sujet est inséré « validé » dans la section de SON domaine, avec sa provenance.

Les portes (un sujet refusé garde son motif dans data/veille-candidats.json) :
  1. au moins deux médias indépendants (une source de fond suffit en sciences) ;
  2. le modèle range le sujet dans un de nos domaines et juge l'issue réellement ouverte, enjeu d'au moins 4 sur 5 ;
  3. dossier complet : accroche, contexte chiffré, rationnel « La question : », 4 mots-clés, 3 scénarios ;
  4. aucun doublon avec une édition publiée ni avec un sujet déjà en file ;
  5. variété : pas plus de deux sujets du même thème (éditions des 14 jours + file en attente) ;
  6. stock : un domaine qui a déjà assez de sujets en attente n'en reçoit pas d'autres ; au plus 2 ajouts par domaine
     et par passage (ce n'est qu'un plafond de rythme, pas une façon de choisir).

Usage :
    OPENROUTER_API_KEY=… python3 scripts/edition/alimenter_depuis_flux.py [--dry-run]
"""
import argparse
import json
import os
import re
import sys
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import controle_doublon as cd  # noqa: E402
import culture  # noqa: E402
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
CANDIDATS_A_EXAMINER = 60        # meilleurs sujets du classement global dont le modèle écrit le dossier (40 jusqu'au 13 décembre : Miss France, 41e, était restée dehors)
MAX_AJOUTS_PAR_REGISTRE = 2      # sujets ajoutés au plus par passage et par domaine
STOCK_MAX_PAR_SECTION = 8        # au-delà, la section a assez de sujets en attente
MAX_PAR_THEME = 2                # éditions des 14 jours + sujets en attente, par thème
MIN_CONTEXTE, MIN_RATIONNEL, MIN_MOTS_CLES = 250, 150, 4
NOTE_ENJEU_MIN_IMPORTANCE_3 = 2  # importance 3 : on se force, avec un enjeu un peu moins mesurable
MAX_FORCES_PAR_PASSAGE = 6      # garde-fou : sujets d'importance 4-5 ajoutés au plus par passage, hors limites de rythme
NOTE_ENJEU_MIN = 4              # sur 5, donnée par le modèle avec une consigne sévère
MIN_CHIFFRES = 2                # nombres distincts dans le contexte : sans chiffre, pas de scénario chiffrable
PEREMPTION_JOURS = 14             # un sujet des flux non traité depuis ce délai repasse « à valider »
MIN_MOTS_COMMUNS = 3            # mots-clés identiques avec un sujet déjà connu = même sujet
JOURS_AFFAIRE = 3               # une même affaire donne un seul sujet sur cette durée, quelle que soit son importance
NOM_COURANT = 0.02              # nom présent dans plus de 2 % des sujets : trop général pour désigner une affaire
PREFIXE_PROVENANCE = "Origine : flux RSS"
REGISTRES_OU_LE_FOND_SUFFIT = {vf.SCIENCES}



def texte_a_verifier(v):
    """Le modèle répond parfois par une liste de points : le champ « à vérifier » d'une fiche est toujours un texte (la page de la file
    de sujets et l'enrichissement attendent du texte). Une liste devient une suite de points séparés par « ; »."""
    if isinstance(v, (list, tuple)):
        v = " ; ".join(str(x).strip().rstrip(".") for x in v if str(x).strip())
    return v.strip() or None if isinstance(v, str) else None

def _mots(liste):
    return {vf._plier(m) for m in vf.liste_mots_cles(liste)}


def _urls(sources):
    return {str(x.get("url")) for x in (sources or []) if isinstance(x, dict) and x.get("url")}


def fiches_existantes(data):
    """Une fiche par sujet de la file (publié ou non) : titre, mots-clés et adresses d'articles, pour reconnaître un doublon
    même reformulé (les titres seuls ne suffisent pas : « Vox au gouvernement » et « l'Espagne bascule à droite »)."""
    return [{"titre": e["titre"], "mots": _mots(e.get("mots_cles")), "urls": _urls(e.get("sources"))}
            for _, e in sj.sujets(data)]


def doublon_de_fiche(mots_cles, liens, fiches):
    """Titre de la fiche qui partage au moins MIN_MOTS_COMMUNS mots-clés, ou un même article de départ ; None sinon."""
    mots = _mots(mots_cles)
    for f in fiches:
        if len(mots & f["mots"]) >= MIN_MOTS_COMMUNS:
            return f["titre"], "mêmes mots-clés"
        if liens and liens & f["urls"]:
            return f["titre"], "même article de départ"
    return None


def _noms(texte):
    return {m for m in re.findall(r"\b[A-ZÀ-Ý][\w-]{2,}", texte)}


def _texte_fiche(titre, mots_cles):
    return f"{titre} . " + " . ".join(vf.liste_mots_cles(mots_cles))


def noms_courants(data, today):
    """Noms présents dans plus de NOM_COURANT des sujets plus anciens (France, Chine, Trump…) : ils ne désignent pas une affaire."""
    debut = (today - timedelta(days=JOURS_AFFAIRE)).isoformat()
    fiches = [_noms(_texte_fiche(e["titre"], e.get("mots_cles"))) for _, e in sj.sujets(data) if (e.get("ajoute_le") or "") < debut]
    compte = {}
    for f in fiches:
        for n in f:
            compte[n] = compte.get(n, 0) + 1
    return {n for n, c in compte.items() if c > max(3, NOM_COURANT * len(fiches))}


def affaires_recentes(data, today):
    """Sujets ajoutés ou publiés depuis JOURS_AFFAIRE jours, pour ne garder qu'un sujet par affaire."""
    debut = (today - timedelta(days=JOURS_AFFAIRE)).isoformat()
    return [_texte_fiche(e["titre"], e.get("mots_cles")) for _, e in sj.sujets(data)
            if (e.get("ajoute_le") or "") >= debut or (e.get("publie_le") or "") >= debut]


def voisins(titre, mots_cles, recents, courants):
    """Sujets récents qui partagent un nom peu courant et deux autres mots : peut-être la même affaire."""
    texte, out = _texte_fiche(titre, mots_cles), []
    for r in recents:
        noms = (_noms(texte) & _noms(r)) - courants
        if noms and len((ht._racines(texte) & ht._racines(r)) - set().union(*(ht._racines(n) for n in noms))) >= 2:
            out.append(r.split(" . ")[0])
    return out


def meme_affaire(titre, mots_cles, recents, courants, juge):
    """Le sujet récent qui raconte la même affaire, sinon None. Le code repère les voisins, `juge` (un modèle) tranche.
    28 décembre 2026 : neuf sujets sur la même frappe à Cuba, tous « importants », donc hors des limites par thème."""
    proches = voisins(titre, mots_cles, recents, courants)[-12:]
    if not proches or juge is None:
        return None
    try:
        n = juge(titre, proches)
    except Exception as err:  # noqa: BLE001 — sans réponse, on préfère un sujet manquant à une répétition
        print(f"[même affaire] modèle sans réponse ({type(err).__name__}) : sujet écarté pour ce passage")
        n = len(proches)
    return proches[n - 1] if isinstance(n, int) and 1 <= n <= len(proches) else None


def juge_affaire(modele, cle):
    import enrich_sujets as en

    def juger(titre, proches):
        prompt = ("Un site publie un scénario par jour et ne veut pas proposer deux fois la même affaire en trois jours.\n"
                  f"NOUVEAU SUJET : {titre}\nSUJETS DÉJÀ PRÉSENTS :\n" + "\n".join(f"{i}. {p}" for i, p in enumerate(proches, 1))
                  + "\nMême affaire = la même crise en cours ou le même événement, quel que soit l'angle : l'annonce, les raisons, les réactions, les suites possibles, "
                    "les conséquences dans un autre pays, l'escalade ou la négociation. Exemple : « Séisme au Japon : le pays peut-il se relever ? » et "
                    "« Le Japon annonce un séisme de magnitude 8 » sont la même affaire. Deux événements sans lien du même pays, de la même personne ou de la même "
                    "entreprise (une élection et une explosion, par exemple) ne le sont PAS.\n"
                    'Réponds en JSON : {"meme": numéro du sujet déjà présent le plus proche, ou 0 si aucun}')
        rep = en._appeler_avec_reprises(prompt, modele, cle, temperature=0, max_tokens=2000, timeout=90)
        return int(((rep[0] if isinstance(rep, tuple) else rep) or {}).get("meme") or 0)
    return juger


def perimer(data, today, jours=PEREMPTION_JOURS):
    """Un sujet issu des flux, validé mais non traité depuis plus de `jours` jours, repasse « à valider » : l'actualité qui
    l'a fait naître est probablement dépassée (cas du rugby, 1er décembre 2026). La routine ne le prend plus ; il reste
    visible sur la page de la file, où l'on peut le valider de nouveau ou le retirer. Ne touche ni aux anciens sujets,
    ni aux sujets publiés, ni à ceux déjà « à valider ». Renvoie la liste des (identifiant, titre) périmés."""
    limite = (today - timedelta(days=jours)).isoformat()
    perimes = []
    for _, e in sj.sujets(data):
        if (e.get("statut") == "a_traiter" and e.get("validation") == "valide"
                and str(e.get("note") or "").startswith(PREFIXE_PROVENANCE)
                and e.get("ajoute_le") and e["ajoute_le"] < limite):
            e["validation"] = "a_valider"
            e["note"] = (f"{e['note']} Repassé « à valider » le {today.isoformat()} : plus de {jours} jours sans être traité, "
                         "l'actualité d'origine est peut-être dépassée.")
            perimes.append((e["id"], e["titre"]))
    return perimes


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
    if len(vf.liste_mots_cles(d.get("mots_cles"))) < MIN_MOTS_CLES:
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
        # Le « ; » sépare les sources dans la vue Markdown de la file : un titre d'article qui en contient couperait la source
        # en deux à la relecture (incident du 30 novembre 2026). On le remplace par une virgule.
        titre = re.sub(r"\s*;\s*", ", ", f"{media} — {a['titre']}")
        out.append({"titre": titre[:200], "url": a["lien"]})
        if len(out) >= maxi:
            break
    return out


def importance_de(candidat):
    return int((candidat.get("dossier") or {}).get("importance") or 1)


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
    imp = importance_de(candidat)
    if imp >= vf.IMPORTANCE_FORCE:
        minimum = 0           # importance 4-5 : l'enjeu mesurable ne bloque pas, la problématique doit exister
    elif imp == vf.IMPORTANCE_SOUPLE:
        minimum = NOTE_ENJEU_MIN_IMPORTANCE_3
    else:
        minimum = NOTE_ENJEU_MIN
    if int(d.get("note_enjeu") or 0) < minimum:
        return False, f"porte 2 : enjeu structurel jugé trop faible ({d.get('note_enjeu')}/5, minimum {minimum})"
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
    ref = d.get("doublon_de") and ht.find_near_duplicate(d["doublon_de"], ctx["connus"] + ctx["publies"])
    if ref:
        return False, f"porte 4 : le modèle y voit un doublon de « {ref[:90]} »"
    liens = {a["lien"] for a in candidat["articles"] if a.get("lien")}
    trouve = doublon_de_fiche(d.get("mots_cles"), liens, ctx.get("fiches", []))
    if trouve:
        return False, f"porte 4 : {trouve[1]} que « {trouve[0][:90]} »"
    affaire = meme_affaire(d["accroche"], d.get("mots_cles"), ctx.get("affaires", []), ctx.get("noms_courants", set()), ctx.get("juge"))
    if affaire:
        return False, f"porte 4 : même affaire que « {affaire[:90]} »"
    theme = vf.theme_de(d["accroche"] + " " + candidat["titre_brut"])
    deja = ctx["themes_recents"].get(theme, 0) + ctx["themes_file"].get(theme, 0) if theme else 0
    if theme and deja >= MAX_PAR_THEME and imp < vf.IMPORTANCE_FORCE:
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


# Formes que le modèle peut écrire pour un domaine (accents, majuscules, variantes) -> clé de SECTIONS.
ALIAS_DOMAINES = {
    "geopolitique": vf.GEO, "geopolitics": vf.GEO, "international": vf.GEO,
    "france": vf.FRANCE, "actualite francaise": vf.FRANCE, "actualite-francaise": vf.FRANCE, "actualite_francaise": vf.FRANCE,
    "politique": vf.FRANCE, "politique francaise": vf.FRANCE,
    "economie": vf.ECO, "economie et finance": vf.ECO, "finance": vf.ECO,
    "sciences": vf.SCIENCES, "science": vf.SCIENCES,
    "culture": vf.CULTURE, "sport": vf.SPORT, "sports": vf.SPORT,
}


def domaine_du_dossier(dossier):
    """Domaine déterminé par le modèle d'après le contenu du sujet ; None si « aucun » ou inconnu.
    Tolère les accents et les variantes d'écriture (« géopolitique », « Économie »…)."""
    brut = str((dossier or {}).get("registre") or "").strip()
    return ALIAS_DOMAINES.get(vf._plier(brut))


def traiter(data, doc, today, dry_run, ctx):
    """Passe les candidats du classement global, du meilleur au moins bon : domaine fixé par le modèle, portes, insertion.
    Chaque candidat reçoit sa décision (« ajouté » ou « écarté »), son domaine et son motif."""
    stocks, ajouts = ctx["stocks"], ctx["ajouts"]
    journal, ajoutes = [], []
    forces = 0
    # Les sujets importants d'abord (5, 4, puis 3), à rang égal dans l'ordre du classement.
    ordre = sorted(doc["candidats"], key=lambda c: (-importance_de(c) if importance_de(c) >= vf.IMPORTANCE_SOUPLE else 0, c["rang"]))
    for c in ordre:
        imp = importance_de(c)
        force = imp >= vf.IMPORTANCE_FORCE and forces < MAX_FORCES_PAR_PASSAGE
        final = domaine_du_dossier(c.get("dossier"))
        if final is None:
            ok = False
            motif = ("porte 2 : pas de dossier (hors des sujets examinés)" if not c.get("dossier")
                     else f"porte 2 : ne relève d'aucun de nos domaines (« {c['dossier'].get('registre') or 'aucun'} »)")
        else:
            cle, libelle = SECTIONS[final]
            stocks.setdefault(final, len(en_attente(data, cle)))
            if not force and stocks[final] >= STOCK_MAX_PAR_SECTION:
                ok, motif = False, f"porte 6 : section « {libelle} » déjà approvisionnée ({stocks[final]} sujets en attente)"
            elif not force and ajouts.get(final, 0) >= MAX_AJOUTS_PAR_REGISTRE:
                ok, motif = False, f"limite de {MAX_AJOUTS_PAR_REGISTRE} ajout(s) par passage atteinte pour « {libelle} »"
            else:
                ok, motif = appliquer_portes(final, c, ctx)
        entree = {"rang": c["rang"], "titre_brut": c["titre_brut"], "score": c["score"]["total"], "domaine": final,
                  "medias": c["medias"], "importance": imp, "decision": "ajouté" if ok else "écarté", "motif": motif}
        c["decision"], c["motif"], c["domaine"] = entree["decision"], motif, final
        if ok:
            if force:
                forces += 1
            d = c["dossier"]
            if not dry_run:
                e = sj.ajouter(data, cle, d["accroche"].strip(), tag=libelle, validation="valide", origine="veille",
                               ajoute_le=today.isoformat(), note=provenance(c, final, today),
                               question=d.get("question") or None, contexte=d["contexte"].strip(),
                               rationnel=d["rationnel"].strip(), a_verifier=texte_a_verifier(d.get("a_verifier")),
                               mots_cles=vf.liste_mots_cles(d["mots_cles"]),
                               scenarios=d["scenarios"], sources=sources_de_depart(c))
                entree["id"] = e["id"]
            ajoutes.append({"date": today.isoformat(), "registre": libelle, "section": libelle,
                            "accroche": d["accroche"].strip(), "tag": libelle})
            ctx["connus"].append(d["accroche"])
            ctx["fiches"].append({"titre": d["accroche"], "mots": _mots(d["mots_cles"]),
                                  "urls": {a["lien"] for a in c["articles"] if a.get("lien")}})
            ctx.setdefault("affaires", []).append(_texte_fiche(d["accroche"], d["mots_cles"]))
            ctx["utilises"].add(c["titre_brut"])
            theme = vf.theme_de(d["accroche"] + " " + c["titre_brut"])
            if theme:
                ctx["themes_file"][theme] = ctx["themes_file"].get(theme, 0) + 1
            stocks[final] += 1
            ajouts[final] = ajouts.get(final, 0) + 1
        journal.append(entree)
    return ajoutes, journal


def ecrire_candidats(doc, today, data, maxi=CANDIDATS_A_EXAMINER + vf.PLACES_FRANCE + vf.PLACES_CULTURE):
    """Écrit le JSON lisible de la veille du jour : le classement global avec, pour chaque sujet, ses articles de départ,
    son domaine déterminé par le modèle, son dossier et la décision prise. C'est la trace complète « flux RSS → sujet »."""
    cands = []
    for c in doc["candidats"][:maxi]:
        c = dict(c)
        c["articles"] = [{**{k: a[k] for k in ("source", "titre", "lien")}, "date": a.get("date"), "resume": (a.get("resume") or "")[:220],
                          **({"image": a["image"]} if a.get("image") else {})}       # photo du flux : page « L'actualité »
                         for a in sorted(c["articles"], key=lambda x: x.get("titre") != c.get("titre_brut"))[:3]]      # l'article du titre d'abord : il reste
        cands.append(c)
    sortie = {"version": vf.SCHEMA_VERSION, "genere_le": today.isoformat(), "sources": doc["sources"],
              "prochains_sujets": sj.prochains(data, today, 7), "fusions_du_modele": doc.get("fusions", []), "candidats": cands, "deja_traites": doc["deja_traites"][:5]}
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
    p.add_argument("--dry-run", action="store_true", help="n'écrit rien dans la file")
    p.add_argument("--page-seulement", action="store_true",
                   help="passage de rafraîchissement de la page « L'actualité » : relit les flux et met à jour data/veille-candidats.json, "
                        "sans toucher à la file de sujets, à l'historique, au tableau de bord ni à l'issue récapitulative")
    p.add_argument("--model", default=vf.MODELE_PAR_DEFAUT)
    args = p.parse_args(argv)
    cle_api = os.environ.get("OPENROUTER_API_KEY")
    if not cle_api:
        print("ERREUR : OPENROUTER_API_KEY absent de l'environnement.", file=sys.stderr)
        return 1
    today = date.today()
    data, _ = sj.load_synced()
    editions = cd.editions_publiees()
    perimes = perimer(data, today)
    for ident, titre in perimes:
        print(f"[péremption] repassé « à valider » (plus de {PEREMPTION_JOURS} jours) : {titre[:90]}")
    ctx = {
        "publies": [t for _, t in editions],
        "connus": [e["titre"] for _, e in sj.sujets(data)] + [t for _, t in editions] + sj.titres_retires(),
        "themes_recents": vf.themes_recents(editions, today),
        "themes_file": themes_en_attente(data),
        "utilises": set(),
        "stocks": {}, "ajouts": {},
        "fiches": fiches_existantes(data),
        "affaires": affaires_recentes(data, today), "noms_courants": noms_courants(data, today),
        "juge": juge_affaire(args.model, cle_api),
    }
    # Titres donnés au modèle pour qu'il repère lui-même les doublons : file, éditions publiées, sujets retirés.
    existants = list(dict.fromkeys(t[:110] for t in ctx["connus"]))
    doc = vf.veille(today, limite=CANDIDATS_A_EXAMINER, france=vf.PLACES_FRANCE, culture=culture.reperer,
                    fusion=lambda items: vf.demander_fusions(items, args.model, cle_api))
    for f in doc.get("fusions", []):
        print(f"[fusion] {len(f)} sujets réunis : {f[0][:70]}")
    s = doc["sources"]
    print(f"{s['articles_lus']} article(s) lus, {len(s['en_panne'])} source(s) en panne sur {s['configurees']}, "
          f"{len(doc['candidats'])} sujet(s) classés.")
    precedent = {}
    try:        # dossiers du passage précédent : un sujet déjà examiné n'est pas redemandé au modèle (coût)
        for c in json.loads(CANDIDATS_JSON.read_text(encoding="utf-8")).get("candidats", []):
            if c.get("id") and c.get("dossier"):
                precedent[c["id"]] = c["dossier"]
    except (OSError, ValueError):
        pass
    vf.problematiser(doc, len(doc["candidats"]), args.model, cle_api, today, existants=existants, connus=precedent)
    print(f"{doc.get('dossiers_reutilises', 0)} dossier(s) repris du passage précédent (pas de nouvel appel au modèle).")
    ajoutes, journal = traiter(data, doc, today, args.dry_run or args.page_seulement, ctx)
    par_domaine = {}
    for x in journal:
        par_domaine.setdefault(x["domaine"] or "aucun", []).append(x)
    for domaine, xs in par_domaine.items():
        print(f"{domaine} : {sum(1 for x in xs if x['decision'] == 'ajouté')} ajouté(s) sur {len(xs)} examiné(s)")
    for x in journal:
        if x["decision"] == "ajouté" or x["motif"].startswith("porte"):
            print(f"   {'+' if x['decision'] == 'ajouté' else '-'} [{x['domaine'] or 'aucun'}] (importance {x['importance']}) {x['titre_brut'][:75]} → {x['motif'] or 'OK'}")
    if ajoutes:
        print("\nSujets retenus :")
        for a in ajoutes:
            print(f"  • [{a['section']}] {a['accroche']}")
    if args.dry_run:
        print(f"\n--dry-run : {len(ajoutes)} sujet(s) auraient été ajoutés.")
        return 0
    ecrire_candidats(doc, today, data)
    if args.page_seulement:
        print("\nMode « page seulement » : veille relue, file de sujets, historique et tableau de bord inchangés.")
        return 0
    if perimes and not ajoutes:
        sj.save_both(data)
    if ajoutes:
        sj.save_both(data)
        ht.write_run_summary(ajoutes, today)
        ajouter_prochains_au_resume(data, today)
    history = ht.update_hot_topics_history(ajoutes)
    ht.update_dashboard_card(today, history, data)
    if perimes:
        print(f"{len(perimes)} sujet(s) repassé(s) « à valider » par péremption.")
    print(f"\n{len(ajoutes)} sujet(s) ajouté(s) depuis les flux ; décisions détaillées : data/veille-candidats.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
