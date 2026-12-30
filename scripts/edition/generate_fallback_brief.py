"""
Repli automatique de la recherche (Étapes 0 à 3bis point 1 de
docs/routine-prompt.md) via OpenRouter — ajouté le 15 septembre 2026,
retour utilisateur explicite : « j'ai trop de pb de token, Claude Code se
bloque et tout le process se bloque ». Jusqu'ici, quand le trigger Claude
Code Remote « Scénario — recherche & brief quotidien » ne produisait pas
`editorial-briefs/{date}.json` à temps (blocage, limite de tokens, panne),
post-edition.yml échouait sèchement (« Brief introuvable ») et AUCUNE
édition ne sortait ce jour-là — pas de filet.

Ce script n'est JAMAIS le chemin principal : la routine Claude Code
Remote reste prioritaire (recherche interactive, WebSearch natif, accès
direct au dépôt). Ce n'est qu'une assurance, déclenchée uniquement quand
le brief du jour n'existe toujours pas au moment où post-edition.yml se
réveille (voir .github/workflows/post-edition.yml) — jamais en
concurrence avec une exécution CCR encore en cours (le vrai brief, une
fois committé sur `main`, prime toujours).

Mécanique :
  1. Rassemble tout le contexte nécessaire depuis le dépôt déjà checkouté
     (sujets-prioritaires.md, docs/sujets-a-suivre.md, les dernières
     éditions d'archives.html pour l'anti-doublon, le schéma exact du
     brief) — le modèle n'a PAS d'accès fichier, seulement la recherche
     web, donc tout ce contexte local doit être injecté dans le prompt.
  2. Un seul appel OpenRouter, avec le server tool `openrouter:web_search`
     (le modèle décide lui-même combien de recherches faire et sur quoi,
     exécutées côté OpenRouter — jamais de cycle tool_calls à gérer ici,
     voir call_openrouter()) — les RÈGLES ÉDITORIALES elles-mêmes sont
     extraites telles quelles de docs/routine-prompt.md (jamais dupliquées
     ici : une seule source de vérité, qui reste modifiable sans jamais
     toucher ce script).
  3. Valide la réponse avec generate_daily_edition.validate_brief() — les
     mêmes règles que pour un brief humain/CCR, aucun passe-droit. Un seul
     retry (même discipline que le reste du pipeline, MAX_RETRIES=1) avec
     le détail des erreurs renvoyé au modèle.
  4. Écrit `editorial-briefs/{date}.json` directement au vrai chemin (pas
     de bac à sable ici : un seul fichier, contrairement à
     generate_post_edition.py qui en écrit beaucoup d'interdépendants) —
     AUCUN commit/push : le workflow appelant s'en charge, exactement
     comme le fait déjà generate_post_edition.py --publish.

Usage :
    export OPENROUTER_API_KEY=sk-or-v1-...
    python3 generate_fallback_brief.py --date 2026-09-15
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path

from generate_daily_edition import (
    GenerationError,
    InvalidModelJSON,
    MAX_RETRIES,
    call_openrouter,
    validate_brief,
)
from source_links import sanitize_brief_sources
import connexes
import pronostic

# Passé de DEFAULT_MODEL (anthropic/claude-sonnet-5) à Opus le 18
# septembre 2026 (décision utilisateur), puis à Sonnet le 20 (retour « opus
# n'apporte rien »), puis à Upstage Solar Pro 4 le 21 (optimisation coût).
# Incident du 22 septembre 2026 à 19:09 : le modèle a choisi un sujet du
# jour (mercredi) plutôt que « Carburants », alors en priorité absolue —
# temporairement basculé à google/gemini-3.7-flash pour investiguer, mais
# le vrai problème n'était pas le modèle : c'est sujets-prioritaires.md qui
# plaçait « Carburants » en Priorité absolue tout en le laissant aussi
# éligible comme sujet normal du mercredi, une ambiguïté qu'aucun modèle ne
# pouvait fiablement trancher. Corrigé à la source le 22 septembre (sujet
# déplacé en section mercredi, plus de Priorité absolue concurrente) —
# revenu à Upstage Solar Pro 4 (optimisation coût, plus besoin de
# contourner un problème qui n'était pas le sien).
FALLBACK_MODEL = "upstage/solar-pro4"  # Phase 1 production (optimisation coût)

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
ROUTINE_PROMPT_PATH = REPO_ROOT / "docs" / "routine-prompt.md"
BRIEF_FORMAT_PATH = REPO_ROOT / "docs" / "routine-brief-format.md"
SUJETS_PRIORITAIRES_PATH = REPO_ROOT / "sujets-prioritaires.md"
SUJETS_A_SUIVRE_PATH = REPO_ROOT / "docs" / "sujets-a-suivre.md"
ARCHIVES_HTML_PATH = REPO_ROOT / "archives.html"
BRIEFS_DIR = REPO_ROOT / "editorial-briefs"

_RECHERCHE_START_MARKER = "## STATUT ACTUEL"
_RECHERCHE_END_MARKER = "## ⚠️ RÉFÉRENCE ÉDITORIALE HISTORIQUE"

_JOURS_FR = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


def extract_recherche_instructions():
    """Extrait la portion active (recherche-only, Étapes 0 à 3bis) de
    docs/routine-prompt.md — jamais recopiée/reformulée ici, pour qu'une
    modification des règles éditoriales (fait par ailleurs, pour la
    routine CCR) se répercute automatiquement sur ce repli sans jamais
    avoir à le maintenir en double. Échoue fort si les deux marqueurs
    disparaissent (signal qu'une restructuration du fichier a cassé cette
    extraction, mieux vaut un crash net qu'un prompt silencieusement
    tronqué)."""
    text = ROUTINE_PROMPT_PATH.read_text(encoding="utf-8")
    start = text.index(_RECHERCHE_START_MARKER)
    end = text.index(_RECHERCHE_END_MARKER, start)
    return text[start:end].strip()


_DC_CHART_START_MARKER = "**Graphique en escalier pour série historique longue"
_DC_CHART_END_MARKER = "- **Placement : juste après `.indicator-strip`"


def extract_dc_chart_instructions():
    """Extrait la grille de décision du graphique en escalier
    (`.dc-chart-box`) — bug réel repéré le 28 septembre 2026 (retour
    utilisateur : plus aucun graphique depuis des jours) : ce passage vit
    APRÈS `_RECHERCHE_END_MARKER` dans docs/routine-prompt.md (il fait
    partie des étapes de rédaction/rendu, pas des étapes 0 à 3bis de
    recherche), donc `extract_recherche_instructions()` ne l'incluait
    JAMAIS dans ce prompt — alors que la ligne 273 du même fichier (elle,
    dans la fenêtre recherche, donc bien reçue par ce script) renvoie
    explicitement vers lui (« § Graphique en escalier plus bas reste la
    grille de décision ») : le modèle recevait un renvoi vers une section
    qu'il n'a jamais reçue. Les 5 premiers critères de décision sont
    extraits ici (jusqu'à juste avant « Placement », qui ne concerne que
    le HTML final, pas le JSON du brief) — le schéma exact de `serie` est
    déjà couvert intégralement par extract_brief_format_doc()."""
    text = ROUTINE_PROMPT_PATH.read_text(encoding="utf-8")
    start = text.index(_DC_CHART_START_MARKER)
    end = text.index(_DC_CHART_END_MARKER, start)
    return text[start:end].strip()


def extract_brief_format_doc():
    return BRIEF_FORMAT_PATH.read_text(encoding="utf-8").strip()


def read_optional(path):
    return path.read_text(encoding="utf-8").strip() if path.exists() else "(fichier absent ou vide)"


def extract_priority_queue(path=SUJETS_PRIORITAIRES_PATH):
    """sujets-prioritaires.md fait plus de 100 Ko (dizaines de sujets déjà
    traités, chacun avec son commentaire de recherche complet, jamais
    purgés) — mais l'Étape 0 n'a jamais besoin que du PREMIER sujet non
    coché et non marqué 🔍 de chaque section (« elle prend le premier sujet
    non coché, en sautant les propositions 🔍 pas encore validées », voir
    l'intro du fichier), jamais de la file entière. Ne garde que le texte
    d'intro + chaque titre de section + ce premier `- [ ]` éligible, avec le
    commentaire de recherche qui l'accompagne s'il y en a un — réduit le
    prompt d'un facteur ~15 sans perdre l'information dont Étape 0 se sert
    réellement. **Doit sauter les lignes 🔍** (propositions automatiques de
    `generate_hot_topics.py`, jamais éligibles tant qu'un humain ne les a
    pas validées à la main, voir docs/routine-prompt.md § Étape 0) — sans
    ça, un premier candidat 🔍 masquerait un vrai candidat validé situé
    juste après lui dans la même section (incident du 19 septembre 2026,
    voir docs/ARCHITECTURE.md)."""
    if not path.exists():
        return "(fichier absent ou vide)"
    import re

    text = path.read_text(encoding="utf-8")
    head, *sections = re.split(r"\n(?=## )", text)
    out = [head.split("\n---\n")[0].strip()]
    for sec in sections:
        title_line, _, body = sec.partition("\n")
        entries = re.findall(r"^- \[ \] .*?(?=\n- \[|\Z)", body, re.S | re.M)
        candidate = next(
            (e for e in entries if not e[len("- [ ] "):].lstrip().startswith("🔍")), None,
        )
        out.append(title_line + "\n" + (candidate.strip() if candidate else
                    "(rien de non coché et validé dans cette section — seulement, le cas échéant, "
                    "des propositions 🔍 non encore validées par l'utilisateur, à ignorer)"))
    return "\n\n".join(out)


def choisir_sujet(date_str):
    """((données, (section, sujet) ou None)) : le sujet que l'Étape 0 retient pour `date_str`,
    choisi PAR LE SCRIPT (déterministe) dans data/sujets.json : d'abord le premier sujet
    éligible de « Priorité absolue », sinon le premier éligible (non publié, non 🔍) de la
    section du registre du jour. Avant, le modèle lisait la file et choisissait lui-même ; il
    pouvait se tromper de ligne ou ne recevoir qu'une phrase."""
    import sys as _sys
    _sys.path.insert(0, str(Path(__file__).resolve().parent))
    import sujets as sj
    data, _ = sj.load_synced()
    return data, sj.sujet_du_jour(data, jour=datetime.strptime(date_str, "%Y-%m-%d").date())


def _candidats_flux(date_str):
    """Candidats issus des flux RSS pour le jour (texte pour le prompt), jamais une recherche web. Le classement est
    global, sans domaine : on prend le sujet le plus fort (couverture, diversité, profondeur, fraîcheur)."""
    try:
        import veille_flux as vf
        import sujets as _sj
        from datetime import datetime as _dt
        jour = _dt.strptime(date_str, "%Y-%m-%d").date()
        doc = vf.veille(jour, limite=40)
        return ("Classement par force (tous domaines confondus).\n" + vf.bloc_prompt(doc, limite=12)) if doc["candidats"] else "(aucun candidat dans les flux)"
    except Exception as e:  # noqa: BLE001
        return f"(flux indisponibles : {e})"


def dossier_du_jour(date_str):
    """Le POINT DE DÉPART du brief, en JSON : le dossier complet du sujet du jour (contexte,
    rationnel, mots-clés pour chercher les articles, scénarios en brouillon, pistes de
    sources, identifiant). Repli sur l'ancienne extraction du Markdown si le JSON est
    illisible (jamais d'édition du jour bloquée pour la file)."""
    import sys as _sys
    try:
        import sujets as sj
        _, choisi = choisir_sujet(date_str)
    except Exception as e:  # noqa: BLE001
        print(f"[fallback-brief] file de sujets structurée illisible ({e}) — repli sur le Markdown", file=_sys.stderr)
        return extract_priority_queue()
    if not choisi:
        return ("(aucun sujet éligible dans la file pour ce jour. Les sujets ne se cherchent PAS sur le web : "
                "voici les seuls candidats autorisés, tirés des flux RSS de médias sélectionnés, par ordre de "
                "priorité. Prends le premier qui a une vraie issue ouverte ; sujet.origine_id = null)\n"
                + _candidats_flux(date_str))
    return (
        "Le script a déjà appliqué l'Étape 0 : voici, en JSON, LE sujet retenu pour aujourd'hui "
        "(priorité absolue d'abord, sinon le sujet le plus fort tous domaines confondus ; le champ « registre » du dossier donne son domaine). C'est le POINT DE DÉPART de ton brief : "
        "traite CE sujet, sauf si une restriction de l'Étape 0 l'interdit explicitement — alors "
        "applique l'Étape 1 et mets sujet.origine_id à null.\n\n"
        + json.dumps(sj.dossier_json(*choisi), ensure_ascii=False, indent=2) + "\n\n"
        "Comment t'en servir :\n"
        "- Lance TES recherches web avec `mots_cles` (puis d'autres si besoin) : ils disent quoi chercher. "
        "Si `dossier_incomplet` liste des champs, compense-les par ta propre recherche.\n"
        "- `contexte`, `rationnel`, `scenarios_brouillon` et `sources_pistes` sont des PISTES à vérifier, "
        "jamais des faits établis : ne recopie aucun chiffre ni aucun fait sans l'avoir confirmé par une "
        "recherche récente, et refais les 3 scénarios sur des faits vérifiés.\n"
        "- `a_verifier` : UNE recherche web dédiée par point cité, avant de décider les probabilités. N'écris « inconnu » qu'après cette recherche. "
        "Pour une élection, cherche toujours les derniers sondages publiés sur la personne et la date officielle du vote : la probabilité en découle "
        "(une personne à 1 ou 2 % des intentions de vote n'a pas 15 % de chances d'arriver parmi les deux premières).\n"
        "- `rationnel` dit pourquoi ce sujet et pourquoi son issue est ouverte : garde cette tension au "
        "cœur de `sujet.angle` et de `question_posee`.\n"
        "- `donnees_graphique` (si présent) : chiffres comparables relevés quand le sujet était en tête de file, "
        "pour le graphique de repli. C'est une PISTE : re-vérifie chaque chiffre et chaque URL par ta recherche "
        "(les chiffres ont pu changer depuis le relevé) ; ceux que tu confirmes alimentent "
        "`graphique_chiffres.barres`, les autres sont écartés, et si moins de 3 restent, cherche-en d'autres.\n"
        "- Recopie `id`, exactement, dans sujet.origine_id ; et dans sujet.origine_prioritaire, le `titre`."
    )


def ajouter_analyse(brief, ident, dossier=REPO_ROOT / "data" / "analyses"):
    """Notre propre analyse d'un sujet (`data/analyses/<identifiant>.json`), faite et vérifiée avant l'écriture : ses faits, ses sources et ses
    graphiques entrent dans le brief par le code (30 décembre 2026, prix des carburants). Le modèle n'a pas à les retrouver dans la presse, qui ne
    les donne pas. Sans fichier, rien ne change."""
    fichier = Path(dossier) / f"{ident}.json"
    if not ident or not fichier.exists():
        return False
    a = json.loads(fichier.read_text(encoding="utf-8"))
    sources = brief.setdefault("sources", [])
    par_url, nom = {s.get("url"): s.get("id") for s in sources}, {}
    for s in a.get("sources") or []:
        nom[s["id"]] = par_url.get(s["url"]) or s["id"]
        if s["url"] not in par_url:
            sources.append(s)
    faits = [dict(f, sources=[nom.get(i, i) for i in f["sources"]]) for f in a.get("faits") or []]
    dits = {f["affirmation"] for f in faits}
    brief["faits_verifies"] = faits + [f for f in brief.get("faits_verifies") or [] if f.get("affirmation") not in dits]
    for cle in ("a_ne_pas_affirmer", "recommandations_redaction"):
        brief[cle] = list(dict.fromkeys((a.get(cle) or []) + (brief.get(cle) or [])))
    for cle in ("graphique_dc_chart", "graphique_chiffres", "scenarios_prospectifs", "pronostic"):      # nos probabilités aussi : sans elles,
        if a.get(cle):                                                                                  # l'édition du 31 décembre 2026 disait 20 %, notre calcul 35 à 55 %
            brief[cle] = a[cle]
    return True


def ancrer_sur_le_sujet(brief, date_str):
    """Après génération : le CODE fixe `sujet.origine_id` (le modèle l'oublie ou le déforme
    parfois) puis inscrit le dossier de départ dans le brief (`sujet.point_de_depart`).
    Si le modèle a cité un identifiant valide de la file, on le garde ; sinon on rattache le
    brief au sujet imposé seulement si son titre en est assez proche (le modèle a traité ce
    sujet sans citer l'identifiant) — s'il a pris l'auto-sélection, rien n'est inscrit.
    Renvoie l'identifiant ou None. Jamais bloquant."""
    import sys as _sys
    try:
        import sujets as sj
        data, choisi = choisir_sujet(date_str)
        sujet = brief.setdefault("sujet", {})
        if not sj.trouver(data, sujet.get("origine_id") or "") and choisi:
            _, e = choisi
            titres = [t for t in (sujet.get("h1"), sujet.get("titre_propose")) if t]
            if any(SequenceMatcher(None, _normalize_title(t), _normalize_title(e["titre"])).ratio() >= 0.6 for t in titres):
                sujet["origine_id"] = e["id"]
        ident = sj.timbrer_brief(brief, data)
        ajouter_analyse(brief, ident)
        return ident
    except Exception as e:  # noqa: BLE001
        print(f"[fallback-brief] point de départ non inscrit ({e}) — non bloquant", file=_sys.stderr)
        return None


def summarize_recent_archives(limit=20):
    """Extrait (date, domaine, titre, question) des `limit` dernières
    éditions d'archives.html — jamais un aller-retour BeautifulSoup sur
    tout le fichier (lecture seule ici, mais même discipline de robustesse
    par regex que generate_archives_table.py sur ce type de fichier).
    Sert de base à l'anti-doublon (Étape 0bis) : le modèle n'a pas accès
    au dépôt, donc ce résumé compact est sa seule fenêtre sur les éditions
    déjà publiées."""
    import re

    text = ARCHIVES_HTML_PATH.read_text(encoding="utf-8")
    row_re = re.compile(
        r'<tr data-domain="([^"]*)"[^>]*data-date="([^"]*)"[^>]*>.*?'
        r'<a href="archives/[^"]*\.html" title="([^"]*)">([^<]*)</a>',
        re.S,
    )
    rows = []
    for m in row_re.finditer(text):
        domain, date, question, title = m.groups()
        rows.append(f"- {date} ({domain}) — {title} : {question}")
        if len(rows) >= limit:
            break
    return "\n".join(rows) if rows else "(aucune édition trouvée dans archives.html)"


def _normalize_title(title):
    return " ".join(title.lower().split())


def check_topic_duplicate(brief, max_check=8, threshold=0.55):
    """Vérifie déterministiquement, en dehors de tout jugement du modèle,
    que le sujet proposé n'est pas un quasi-doublon d'une édition récente
    du même domaine — incident du 25 septembre 2026 : le brief de repli
    avait lui-même écrit noir sur blanc dans anti_doublon.notes « sujet
    déjà traité » (édition du 4 septembre sur le même thème lunaire), tout
    en laissant anti_doublon.meme_registre_ok à true et en produisant un h1
    quasiment identique au titre déjà publié. Se fier au seul jugement en
    prose du modèle ne suffit pas : cette fonction recompare le h1/titre
    proposé à chaque édition récente du MÊME domain dans archives.html par
    similarité de texte (SequenceMatcher, aucune dépendance du jugement du
    modèle), indépendamment de ce qu'il a lui-même déclaré dans
    anti_doublon. Ne regarde que les `max_check` dernières éditions de ce
    domain précis (pas globalement) — un domaine ne revient qu'une fois par
    semaine environ, donc ça couvre plusieurs mois, largement assez pour
    un vrai doublon thématique."""
    import re

    sujet = brief.get("sujet", {})
    domain = sujet.get("domain")
    candidates = [t for t in (sujet.get("h1"), sujet.get("titre_propose")) if t]
    if not domain or not candidates:
        return []
    candidates = [_normalize_title(t) for t in candidates]

    if not ARCHIVES_HTML_PATH.exists():
        return []
    text = ARCHIVES_HTML_PATH.read_text(encoding="utf-8")
    row_re = re.compile(
        r'<tr data-domain="([^"]*)"[^>]*data-date="([^"]*)"[^>]*>.*?'
        r'<a href="archives/[^"]*\.html" title="[^"]*">([^<]*)</a>',
        re.S,
    )

    checked = 0
    errors = []
    for m in row_re.finditer(text):
        row_domain, row_date, row_title = m.groups()
        if row_domain != domain:
            continue
        checked += 1
        if checked > max_check:
            break
        normalized_row_title = _normalize_title(row_title)
        best_ratio = max(
            SequenceMatcher(None, c, normalized_row_title).ratio() for c in candidates
        )
        if best_ratio >= threshold:
            errors.append(
                f"sujet trop proche d'une édition déjà publiée le {row_date} "
                f"({domain}) : « {row_title} » (similarité {best_ratio:.2f} avec le "
                "titre proposé) — choisir un sujet clairement différent, pas une "
                "reformulation du même thème."
            )
    return errors


def build_prompt(date_str):
    dt = datetime.strptime(date_str, "%Y-%m-%d")
    jour = _JOURS_FR[dt.weekday()]

    return f"""Tu remplaces EXCEPTIONNELLEMENT la routine de recherche éditoriale
habituelle (Claude Code Remote) pour « Scénario », un site quotidien de
scénarios chiffrés — uniquement parce qu'elle n'a pas pu produire le
brief du jour à temps (blocage technique). Applique EXACTEMENT les mêmes
règles éditoriales qu'elle, reproduites ci-dessous telles quelles, extraites
de docs/routine-prompt.md.

**Ce que tu dois produire, et RIEN d'autre** : le JSON du brief éditorial
du jour (schéma exact plus bas), pour la date {date_str} ({jour}). Toute
mention dans le texte ci-dessous de committer sur git, de déclencher un
pipeline GitHub Actions, ou de t'arrêter après un résumé ne te concerne
PAS — tu n'as accès à rien de tout ça, un script séparé s'en charge après
toi. Ignore ces instructions, produis uniquement le JSON final.

**Tu n'as PAS accès au dépôt Git ni à ses fichiers** — tout le contexte
nécessaire (sujets prioritaires, suivis actifs, éditions récentes pour
l'anti-doublon) est fourni intégralement ci-dessous. Tu as en revanche un
outil de recherche web réel : utilise-le autant de fois que nécessaire,
pour la sélection du sujet comme pour la vérification factuelle — jamais
une affirmation ou un chiffre depuis ta seule mémoire sans recherche
récente qui le confirme.

=== RÈGLES ÉDITORIALES (docs/routine-prompt.md, extrait textuel) ===
{extract_recherche_instructions()}

=== GRILLE DE DÉCISION DU GRAPHIQUE EN ESCALIER (docs/routine-prompt.md, § « Graphique en escalier », extrait textuel — vit hors de la fenêtre ci-dessus, ajouté séparément) ===
{extract_dc_chart_instructions()}

Applique cette grille à `graphique_dc_chart` à CHAQUE brief, pas seulement
quand un sujet s'y prête visiblement : une fois `indicateurs_kpi` choisis,
évalue lequel des deux a le plus de chances de passer les 3 critères
ci-dessus, vérifie-le réellement par recherche web avant de trancher. La
plupart des briefs n'auront quand même aucun graphique — normal, pas un
échec — mais `raison` doit alors prouver la recherche (requête/source
consultée, période couverte, nombre de points trouvés, quel critère
échoue précisément), jamais une phrase générique du type « pas de série
disponible » sans détail.

GRAPHIQUE DE REPLI `graphique_chiffres` (ajouté le 4 octobre 2026 : le
graphique en escalier est presque toujours refusé, donc aucune édition
n'avait de graphique). Quand `graphique_dc_chart.decision` vaut `non`,
renseigne `graphique_chiffres` : choisis 3 à 6 chiffres RÉELS, comparables
entre eux (même unité), déjà présents dans tes `faits_verifies` et tes
sources lues (jamais tirés de ta mémoire, jamais inventés ni arrondis à
ta guise), puis donne `decision` = `oui` et le bloc `barres` (schéma
exact dans le document ci-dessous). Exemples de comparaisons utiles :
une grandeur à plusieurs dates, plusieurs acteurs sur la même mesure,
plusieurs pays, avant/après. `decision` = `non` seulement si moins de 3
chiffres comparables existent ; `raison` dit alors lesquels manquent.

=== SCHÉMA EXACT DU BRIEF À PRODUIRE (docs/routine-brief-format.md) ===
{extract_brief_format_doc()}

=== RÈGLES DU PRONOSTIC (prioritaires sur tout ce qui précède pour la question et les scénarios) ===
{pronostic.regles()}

Pour appliquer le point 3, fais au moins une recherche sur les cas semblables et sur les délais habituels.

=== SUJET IMPOSÉ PAR LA FILE DE SUJETS (data/sujets.json — Étape 0, choisi par le script) ===
{dossier_du_jour(date_str)}

=== docs/sujets-a-suivre.md (suivis actifs + anti-doublon) ===
{read_optional(SUJETS_A_SUIVRE_PATH)}

=== Éditions récentes, les {20} dernières (archives.html — anti-doublon Étape 0bis) ===
{summarize_recent_archives()}

=== TOUTES LES ÉDITIONS PASSÉES (pour `articles_connexes`, Étape 2bis — sans limite de date) ===
{connexes.toutes_les_editions(exclure={date_str})}

Pour `articles_connexes` : parcours cette liste COMPLÈTE (pas seulement les plus récentes) et choisis les 3 éditions qui ont le
lien le PLUS FORT avec le sujet du jour, classées de la plus à la moins proche. Un lien fort = le même acteur (pays, entreprise,
dirigeant), le même lieu, le même mécanisme ou la même menace, la même échéance. Le même domaine ou le même mois n'est PAS un lien.
Pense aux synonymes et aux langues (Russia = Russie, GPS = navigation par satellite, hybride = sabotage/désinformation). À lien égal,
prends la plus récente. Si moins de 3 éditions ont un vrai lien, n'en mets que 2 ou 1 : jamais un lien artificiel. `titre` = le titre
exact de la liste ; `lien` = une phrase qui nomme précisément ce qui relie les deux éditions.

=== Contexte du jour ===
Date : {date_str} ({jour})

**Liens sources — règle absolue** : chaque `url` de `sources[]` et de
`revue_de_presse[]` doit être l'URL EXACTE d'un résultat renvoyé par ton
outil de recherche web, copiée telle quelle. N'écris JAMAIS une URL
reconstituée à partir d'un titre, d'une date ou d'un nom de site (les liens
inventés mènent à « page introuvable » et sont retirés automatiquement du
brief, avec les faits qui ne reposaient que sur eux). Un fait que tu ne
peux appuyer par aucun résultat de recherche réel n'entre pas dans
`faits_verifies`.

Limite stricte, contrôlée par le script : `sujet.question_posee` tient en 300
caractères au maximum, espaces compris (vise 150). Une seule phrase nette ; le
contexte va dans `sujet.angle`, jamais dans la question. Compte-les avant de répondre :
un brief qui dépasse est rejeté en entier.

Réponds UNIQUEMENT avec le JSON du brief — aucun texte avant ni après,
aucune balise markdown autour, un objet JSON valide et rien d'autre.
"""


def generate_fallback_brief(date_str, model, api_key, timeout=480):
    prompt = build_prompt(date_str)
    tools = [{"type": "openrouter:web_search", "parameters": {"engine": "auto", "max_results": 6}}]

    last_errors = None
    for attempt in range(MAX_RETRIES + 1):
        this_prompt = prompt
        if attempt > 0:
            this_prompt += (
                "\n\n=== CORRECTIONS REQUISES (essai précédent invalide) ===\n"
                + "\n".join(f"- {e}" for e in last_errors)
                + "\nRenvoie le JSON complet du brief, corrigé."
            )
        try:
            brief, usage = call_openrouter(
                this_prompt, model, api_key,
                temperature=0.4, max_tokens=12000, timeout=timeout, tools=tools,
            )
        except InvalidModelJSON as e:
            print(f"[fallback-brief] essai {attempt + 1} : JSON invalide — {e}", file=sys.stderr)
            last_errors = [f"réponse non-JSON : {e}"]
            continue

        # Liens inventés : retirés du brief AVANT la validation, pour que
        # validate_brief() voie l'état réel (sources restantes, ids
        # référencés) et que les faits restés sans source déclenchent le
        # retry avec la correction explicite — voir source_links.py.
        # Strict sur les essais qui laissent une chance de correction ;
        # souple au dernier (jamais d'édition du jour bloquée faute de
        # source vérifiable — le lien reste alors signalé « GARDÉ » dans
        # les logs).
        _, source_errors = sanitize_brief_sources(
            brief, usage.get("cited_urls"), strict=attempt < MAX_RETRIES,
        )
        errors = source_errors + validate_brief(brief)
        errors += check_topic_duplicate(brief)
        if not errors:
            for note in connexes.normaliser_connexes(brief):
                print(f"[fallback-brief] articles connexes : {note}", file=sys.stderr)
            brief, reste, cout = pronostic.trancher(brief, api_key)      # au plus deux appels brefs, seulement si le contrôle refuse
            if cout:
                usage["cost"] = (usage.get("cost") or 0) + cout
            for d in reste:
                print(f"[fallback-brief] pronostic, défaut restant (non bloquant) : {d}", file=sys.stderr)
            ident = ancrer_sur_le_sujet(brief, date_str)
            print(f"[fallback-brief] point de départ : {ident or 'aucun sujet de la file (auto-sélection)'}", file=sys.stderr)
            return brief, usage
        print(f"[fallback-brief] essai {attempt + 1} : brief invalide :", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        last_errors = errors

    raise GenerationError(
        f"brief de repli invalide après {MAX_RETRIES + 1} essai(s), rien n'est écrit :\n  - "
        + "\n  - ".join(last_errors)
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", required=True, help="date du brief à produire, AAAA-MM-JJ")
    parser.add_argument("--model", default=None, help="modèle OpenRouter (défaut : FALLBACK_MODEL/variable OPENROUTER_MODEL)")
    parser.add_argument("--timeout", type=int, default=480, help="délai max de l'appel OpenRouter, en secondes (défaut 480 — plusieurs recherches web côté serveur peuvent prendre du temps)")
    parser.add_argument(
        "--slug", default=None,
        help="Écrit vers editorial-briefs/{date}-{slug}.json au lieu de editorial-briefs/{date}.json — "
             "pour préparer une édition SUPPLÉMENTAIRE le même jour (voir generate_post_edition.py --slug, "
             "chantier multi-éditions/jour du 28 septembre 2026) sans écraser le brief déjà utilisé par "
             "l'édition IA du jour. Minuscules/chiffres/tirets uniquement.",
    )
    args = parser.parse_args()

    if args.slug and not re.fullmatch(r"[a-z0-9-]+", args.slug):
        raise GenerationError(f"--slug {args.slug!r} : minuscules/chiffres/tirets uniquement (voir build_html._ARCHIVE_DATE_RE)")

    api_key = os.environ.get("OPENROUTER_API_KEY")
    if not api_key:
        raise GenerationError("OPENROUTER_API_KEY manquant dans l'environnement")

    model = args.model or os.environ.get("OPENROUTER_MODEL") or FALLBACK_MODEL
    print(f"[fallback-brief] génération du brief du {args.date} — modèle {model}", file=sys.stderr)

    # --date reste la vraie date calendaire (contexte, anti-doublon) même
    # avec --slug : seul l'edition_id (nom de fichier) change, jamais le
    # jour dont s'informe generate_fallback_brief() lui-même.
    brief, usage = generate_fallback_brief(args.date, model, api_key, timeout=args.timeout)

    BRIEFS_DIR.mkdir(parents=True, exist_ok=True)
    edition_id = f"{args.date}-{args.slug}" if args.slug else args.date
    out_path = BRIEFS_DIR / f"{edition_id}.json"
    out_path.write_text(json.dumps(brief, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[fallback-brief] brief écrit : {out_path} (sujet : {brief.get('sujet', {}).get('titre_propose', '?')})", file=sys.stderr)
    print(f"[fallback-brief] coût ≈ {usage.get('cost', '?')} $ (modèle {usage.get('model', model)})", file=sys.stderr)


if __name__ == "__main__":
    try:
        main()
    except (GenerationError, InvalidModelJSON) as e:
        print(f"[fallback-brief] ERREUR : {e}", file=sys.stderr)
        sys.exit(1)
