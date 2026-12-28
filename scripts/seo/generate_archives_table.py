#!/usr/bin/env python3
"""Génère archives.html (« Tous les scénarios ») à partir des éditions publiées, en présentation « journal ».

Idempotent : à relancer après chaque nouvelle édition.
"""
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "edition"))      # à la publication, le script tourne dans une copie : PYTHONPATH donne le vrai dossier
import page_journal  # noqa: E402

ARCHIVES_DIR = ROOT / "archives"
SUIVI_DIR = ROOT / "suivi"
HEBDO_DIR = ROOT / "hebdo"
ARCHIVES_HTML = ROOT / "archives.html"
SITE_URL = "https://lesscenarios.fr"

FRENCH_MONTHS = {
    "janvier": 1, "février": 2, "fevrier": 2, "mars": 3, "avril": 4, "mai": 5,
    "juin": 6, "juillet": 7, "août": 8, "aout": 8, "septembre": 9,
    "octobre": 10, "novembre": 11, "décembre": 12, "decembre": 12,
}
FRENCH_MONTHS_LISTE = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]

# Codes de la file de sujets parfois écrits dans l'édition à la place de la matière : sans cette table, l'édition manquait à sa page (25 décembre 2026).
ANCIENS_CODES = {"geopolitique": "international", "economie": "economie-entreprises", "actualite_francaise": "politique-institutions",
                 "politique": "politique-institutions", "sciences": "sciences-environnement", "culture": "culture-divertissement", "tech": "tech-numerique"}
MATIERE_SHORT = {"economie-entreprises": "Économie", "politique-institutions": "Politique", "international": "International", "sciences-environnement": "Sciences", "tech-numerique": "Tech", "culture-divertissement": "Culture", "sport": "Sport"}

# Anciens slugs de domaine encore produits par certains briefs (« culture », « economie-mondiale », « sciences ») :
# rattachés aux 7 matières officielles pour que ces éditions apparaissent sur la bonne page matière (4 oct. 2026).
LEGACY_DOMAIN_ALIASES = {
    "culture": "culture-divertissement",
    "economie-mondiale": "economie-entreprises",
    "sciences": "sciences-environnement",
}

# Domaine labels
DOMAIN_LABELS = {
    "economie-entreprises": "Économie & entreprises",
    "politique-institutions": "Politique & institutions",
    "international": "International",
    "sciences-environnement": "Sciences & environnement",
    "tech-numerique": "Tech & numérique",
    "culture-divertissement": "Culture & divertissement",
    "sport": "Sport",
}

def extract_title(text):
    """Extrait le titre de l'édition. Le <title> est plafonné à 60 caractères
    pour le SEO (generate_seo_head._build_title, « … » en fin de coupe) : s'il
    est tronqué, on affiche le <h1> de la page, qui porte le titre complet
    (bug du 2 octobre 2026 : « Octobre rose 2026 : le dépistage du cancer du
    sein va-t-il… » dans la liste des archives).

    Le suffixe « — Scénario » est facultatif (titres de 60 à 70 caractères
    publiés sans la marque depuis le 16 octobre 2026), et la fonction ne
    dépend plus d'un seul format : <title>, puis <h1> si le <title> manque.
    Un échec ici avait bloqué la publication du 17 octobre 2026."""
    m = re.search(r"<title>([^<]+?)(?: — Scénario)?</title>", text)
    title = html.unescape(m.group(1)).strip() if m else None
    if not title or title.endswith("…"):
        h1 = re.search(r"<h1[^>]*>(.*?)</h1>", text, re.DOTALL)
        if h1:
            full = html.unescape(re.sub(r"<[^>]+>", "", h1.group(1))).strip()
            if full:
                return full
    return title or None


def extract_question(text):
    """Extrait la problématique du bloc .question-text."""
    m = re.search(r'<p class="question-text(?: sr)?">([^<]+)</p>', text)
    if m:
        return html.unescape(m.group(1))
    return None


def _extract_card_judgment(card_content):
    """Extrait le jugement France Impact (favorable/stable/degrade) d'UN card de scénario.

    Lit d'abord l'attribut data-france-impact="..." posé sur la div .france-line
    dans le HTML source (articles récents) — plus robuste que de parser le texte,
    où "favorable" est un sous-mot de "défavorable". Pour les articles plus anciens
    qui n'ont pas cet attribut, retombe sur un parsing du jugement en toutes lettres
    ("Plutôt favorable" / "Neutre" / "Plutôt défavorable"), en testant "défavorable"
    avant "favorable" pour éviter le piège du sous-mot.
    """
    # 1) Attribut data-france-impact (articles récents, fiable)
    attr_m = re.search(r'<div class="france-line" data-france-impact="([^"]+)"', card_content)
    if attr_m:
        return attr_m.group(1)  # "favorable" | "stable" | "degrade"

    # 2) Fallback texte (articles anciens sans l'attribut)
    france_m = re.search(
        r'<div class="france-line"[^>]*>.*?<span class="field-label">(?:Concrètement en|En) France</span>\s*(.*?)</div>',
        card_content,
        re.DOTALL,
    )
    if not france_m:
        return None
    france_text = re.sub(r'<[^>]+>', '', france_m.group(1)).lower()
    if "défavorable" in france_text:
        return "degrade"
    if "favorable" in france_text:
        return "favorable"
    return "stable"  # "Neutre pour la France" et autres formulations stables


def extract_scenarios(text):
    """Extrait les 3 scénarios avec leur pourcentage, leur jugement France Impact
    et leur titre (le <h3>, déjà une phrase courte — sert de conclusion résumée
    pour l'infobulle du badge "Notre scénario", voir render_table_row) respectifs.

    Important : le jugement France Impact d'un card est indépendant de son "kind"
    (ex. le scénario "stable" peut très bien avoir un impact France jugé "degrade") —
    c'est justement ce qui permet de calculer une espérance pondérée plus bas.
    """
    scenarios = []
    for card_match in re.finditer(
        r'<article class="card" data-kind="([^"]+)"[^>]*>(.*?)</article>', text, re.DOTALL
    ):
        kind = card_match.group(1)
        card_content = card_match.group(2)

        pct_m = re.search(r'<div class="gauge-num">(\d+)%</div>', card_content)
        # None (pas 0) quand la gauge est absente — 0 serait ambigu avec un
        # vrai scénario à 0% (render_table_row en ferait alors "Non évalué"
        # à tort ; trouvé en code review le 26 septembre 2026, jamais observé
        # en pratique mais la distinction ne coûte rien).
        percentage = int(pct_m.group(1)) if pct_m else None

        judgment = _extract_card_judgment(card_content)

        title_m = re.search(r'<h3>(.*?)</h3>', card_content, re.DOTALL)
        title = html.unescape(re.sub(r'<[^>]+>', '', title_m.group(1)).strip()) if title_m else None

        scenarios.append((kind, percentage, judgment, title))

    return scenarios


# Valeur numérique de chaque jugement pour le calcul de l'espérance pondérée
_JUDGMENT_VALUE = {"favorable": 1, "stable": 0, "degrade": -1}


def compute_france_esperance(scenarios):
    """Calcule l'espérance (valeur pondérée par les probabilités) de l'impact France.

    Chacun des 3 scénarios a un pourcentage (probabilité) et un jugement France Impact
    propre (favorable=+1, stable=0, degrade=-1). L'espérance = Σ(pct_i/100 × valeur_i),
    un score continu dans [-1, 1] — plus fidèle que de ne retenir que le jugement du
    seul scénario le plus probable, qui ignore les deux autres.
    """
    if not scenarios:
        return None
    # None (pas 0.0) quand aucun scénario n'a de jugement/pourcentage
    # exploitable — 0.0 serait indiscernable d'une vraie espérance neutre
    # (label_esperance(0.0) affiche "Neutre" au lieu du badge "Non évalué"
    # prévu pour ce cas ; trouvé en code review le 26 septembre 2026).
    valid = [
        (pct, judgment) for _kind, pct, judgment, _title in scenarios
        if judgment is not None and pct is not None
    ]
    if not valid:
        return None
    # round() pour éviter le bruit de virgule flottante (ex. 0.4 calculé comme
    # 0.39999999999999997) qui ferait basculer label_esperance() sur le
    # palier du dessous à un seuil exact — repéré le 13 septembre 2026 sur
    # l'édition du 4 septembre (espérance exacte 0,4, tombée à tort en
    # "Plutôt favorable" au lieu d'"Assez favorable").
    return round(
        sum((pct / 100) * _JUDGMENT_VALUE.get(judgment, 0) for pct, judgment in valid),
        6,
    )


# Barème officiel de l'espérance France Impact — SOURCE UNIQUE, documentée
# dans docs/routine-prompt.md (garder les deux synchronisés si ce barème change).
# Seuils décroissants ; le premier seuil <= value l'emporte.
FRANCE_ESPERANCE_SCALE = [
    (0.8, "Très favorable", "esp-favorable-extreme"),
    (0.4, "Assez favorable", "esp-favorable-fort"),
    (0.15, "Plutôt favorable", "esp-favorable"),
    (-0.15, "Neutre", "esp-neutre"),
    (-0.4, "Plutôt défavorable", "esp-degrade"),
    (-0.8, "Assez défavorable", "esp-degrade-fort"),
    (float("-inf"), "Très défavorable", "esp-degrade-extreme"),
]


# Ordre d'affichage de la jauge à 7 segments (gauche = pire, droite = mieux),
# dérivé de FRANCE_ESPERANCE_SCALE mais dans l'autre sens (celle-ci va du
# meilleur seuil au pire). 3 rouges (dégradé) | 1 bleu (neutre) | 3 verts (favorable).
def label_esperance(value):
    """Mappe l'espérance (float dans [-1, 1]) à un label nuancé + une classe CSS.

    Applique FRANCE_ESPERANCE_SCALE (7 niveaux symétriques : très / assez /
    plutôt / neutre / plutôt / assez / très — même vocabulaire que les
    mots-repères de probabilité des scénarios, étape 5 de la routine).
    """
    if value is None:
        return None, None
    for threshold, label, css_class in FRANCE_ESPERANCE_SCALE:
        if value >= threshold:
            return label, css_class
    return None, None  # inatteignable : le dernier seuil est -inf


def extract_domain(text):
    """Extrait le domaine de la meta tag."""
    m = re.search(r'<meta name="domain" content="([^"]+)">', text)
    if m:
        return m.group(1)
    return None


def extract_revised(text):
    """Extrait la date de révision de la meta tag, si le sujet a été révisé après publication.

    Convention : <meta name="revised-on" content="AAAA-MM-JJ"> dans le <head>
    de l'archive concernée — posée par la routine de détection/révision au
    moment où elle met à jour un article déjà publié (voir docs/routine-prompt.md).
    Alimente l'étiquette « Révisé » de la liste.
    """
    m = re.search(r'<meta name="revised-on" content="([^"]+)">', text)
    if m:
        return m.group(1)
    return None


def parse_french_date(text):
    """Convertit '21 août 2026' ou '1er août 2026' en 'AAAA-MM-JJ'. None si non reconnu."""
    m = re.match(r"(\d{1,2})(?:er)?\s+(\S+)\s+(\d{4})", text.strip(), re.IGNORECASE)
    if not m:
        return None
    day, month_name, year = m.groups()
    month = FRENCH_MONTHS.get(month_name.lower())
    if not month:
        return None
    return f"{year}-{month:02d}-{int(day):02d}"


def extract_suivi_title(suivi_path):
    """Titre de la page de suivi (son <h1>, plus récent que le titre de l'édition d'origine).

    Affiché à la place du titre de l'édition dans la liste : un lecteur qui clique « Sujet révisé »
    retrouve ainsi le titre qu'il voit sur l'accueil (« Le dernier suivi »), au lieu d'un titre d'août.
    Ajouté le 26 octobre 2026 (retour : l'article FIFA révisé était présent mais introuvable sous son titre d'accueil)."""
    try:
        text = suivi_path.read_text(encoding="utf-8")
    except OSError:
        return None
    m = re.search(r"<h1[^>]*>(.*?)</h1>", text, re.DOTALL)
    if not m:
        return None
    return html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip() or None


def build_suivi_mapping():
    """Scanne suivi/*.html (hors _gabarit) et retourne {edition_id origine: Path du suivi},
    où edition_id est le nom de fichier d'archive sans ".html"
    ("{date}" pour l'édition IA, "{date}-{slug}" pour une édition
    supplémentaire du même jour — chantier multi-éditions/jour du
    28 septembre 2026). Clé sur l'edition_id complet, jamais la seule date
    (regex élargie le même jour) : parse_article() ci-dessous cherche déjà
    par `file_path.stem`, qui est l'edition_id complet — une clé
    tronquée à la date ne matcherait jamais pour une édition au nom
    suffixé, et pire, ferait silencieusement collision entre deux
    origines différentes publiées le même jour si elle avait été laissée
    telle quelle.

    Le lien de retour (.origin-link vers archives/{edition_id}.html) posé sur
    chaque page de suivi sert d'index inverse — aucun fichier séparé à
    maintenir.
    """
    mapping = {}
    if not SUIVI_DIR.exists():
        return mapping
    for f in SUIVI_DIR.glob("*.html"):
        if f.stem == "_gabarit":
            continue
        text = f.read_text(encoding="utf-8")
        m = re.search(r'class="origin-link" href="\.\./archives/(\d{4}-\d{2}-\d{2}(?:-[a-z0-9-]+)?)\.html"', text)
        if m:
            mapping[m.group(1)] = f
    return mapping


def discover_weekly_recaps():
    """Scanne hebdo/*.html (hors hebdo/fragments/) et retourne {AAAA-MM-JJ du
    dimanche: intitulé de la période}, ex. {"2026-08-30": "24 août au 30 août 2026"}.

    Chaque page hebdo est nommée par le dimanche qu'elle clôt — la ligne
    "Récap de la semaine" correspondante est insérée juste avant la ligne de
    l'édition de ce même dimanche (voir render_page()), pour que le récap
    introduise la semaine qu'il résume plutôt que de la clore : on lit le
    récap, puis en dessous les articles du jour au jour de cette semaine.
    L'intitulé de période est repris tel quel du <title> de la page hebdo,
    jamais reformulé.
    """
    recaps = {}
    if not HEBDO_DIR.exists():
        return recaps
    for f in HEBDO_DIR.glob("*.html"):
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", f.stem):
            continue
        text = f.read_text(encoding="utf-8")
        m = re.search(r"<title>On refait le scénario de la semaine — (.+?) — Scénario</title>", text)
        recaps[f.stem] = m.group(1) if m else f.stem
    return recaps


MOIS_ABREGES = {
    "janvier": "janv.", "février": "févr.", "avril": "avr.", "juillet": "juil.", "septembre": "sept.",
    "octobre": "oct.", "novembre": "nov.", "décembre": "déc.",
}


def abreger_mois(texte):
    """« 28 septembre au 4 octobre 2026 » → « 28 sept. au 4 oct. 2026 » : la ligne tient sur un écran de téléphone."""
    return re.sub(r"\b(" + "|".join(MOIS_ABREGES) + r")\b", lambda m: MOIS_ABREGES[m.group(1)], texte)


def extract_latest_suivi_version(suivi_path):
    """Extrait la dernière version d'une page de suivi : date de mise à jour +
    pourcentage courant de chacun des 3 scénarios (kind -> pct).

    "Chaque mise à jour s'ajoute à la précédente, rien n'est réécrit" (convention
    du site, voir docs/routine-detection-prompt.md) : le dernier bloc .version du
    fichier est donc toujours le plus récent, par construction — pas besoin de
    comparer des dates pour le savoir, juste prendre le dernier.
    """
    text = suivi_path.read_text(encoding="utf-8")
    # (?:\s+[^"]*)? évite de matcher class="version-head"/"version-content"/etc. —
    # seul class="version" ou class="version is-update" doit compter comme un bloc
    blocks = re.split(r'<div class="version(?:\s+[^"]*)?">', text)
    if len(blocks) < 2:
        return None, {}
    last_block = blocks[-1]

    date_m = re.search(r'<span class="version-date">([^<]+)</span>', last_block)
    version_date = parse_french_date(date_m.group(1)) if date_m else None

    pcts = {}
    for card_m in re.finditer(
        r'<div class="mini-scenario" data-kind="([^"]+)">(.*?)</div>', last_block, re.DOTALL
    ):
        kind, card_content = card_m.groups()
        # V1+ (mise à jour) : <span class="evo-current">45%</span>
        pct_m = re.search(r'<span class="evo-current">(\d+)%</span>', card_content)
        if not pct_m:
            # V0 (jamais mise à jour, cas où le fichier n'a qu'une version) :
            # <span class="mini-scenario-pct">25%</span>
            pct_m = re.search(r'<span class="mini-scenario-pct">(\d+)%</span>', card_content)
        if pct_m:
            pcts[kind] = int(pct_m.group(1))

    return version_date, pcts


def get_most_probable_scenario(scenarios):
    """Retourne le scénario avec le pourcentage le plus élevé."""
    if not scenarios:
        return (None, None, None)
    best = max(scenarios, key=lambda x: x[1])
    return best[:2]  # Retourne juste (kind, pct), pas france_impact


def parse_article(file_path, suivi_mapping=None):
    """Parse un fichier d'article.

    Si un suivi actif existe pour cette date (suivi_mapping), les pourcentages
    des 3 scénarios sont remplacés par ceux de la DERNIÈRE version du suivi —
    le tableau doit refléter la dernière évaluation d'un sujet mis à jour, pas
    les chiffres figés de l'édition d'origine. Le jugement France Impact de
    chaque scénario (favorable/stable/degrade), lui, reste celui de l'édition
    d'origine : les pages de suivi ne le réestiment pas (voir extract_latest_suivi_version).
    """
    text = file_path.read_text(encoding="utf-8")

    iso_date = file_path.stem
    title = extract_title(text)
    question = extract_question(text)
    scenarios = extract_scenarios(text)
    domain = extract_domain(text)
    domain = LEGACY_DOMAIN_ALIASES.get(domain, domain)
    revised_on = extract_revised(text)

    suivi_path = (suivi_mapping or {}).get(iso_date)
    suivi_title = extract_suivi_title(suivi_path) if suivi_path else None
    if suivi_path:
        suivi_date, updated_pcts = extract_latest_suivi_version(suivi_path)
        if updated_pcts:
            # Seul le pourcentage change avec un suivi — le titre du scénario
            # (conclusion courte) reste celui de l'édition d'origine, jamais
            # réestimé par une page de suivi.
            scenarios = [
                (kind, updated_pcts.get(kind, pct), judgment, title)
                for kind, pct, judgment, title in scenarios
            ]
        # La date de suivi prime sur un meta revised-on posé à la main : c'est
        # elle qui reflète la vraie dernière mise à jour des chiffres affichés.
        if suivi_date:
            revised_on = suivi_date

    # Extrait le scénario le plus probable (pour le badge "Notre scénario") —
    # sur les pourcentages à jour (suivi appliqué ci-dessus le cas échéant)
    best_scenario = get_most_probable_scenario(scenarios)
    kind, pct = best_scenario if best_scenario[0] else (None, None)
    scenario_title = next((t for k, _p, _j, t in scenarios if k == kind), None)

    # Impact France : espérance pondérée sur les 3 scénarios (pondération à jour,
    # jugement d'origine), pas juste le plus probable
    esperance = compute_france_esperance(scenarios)
    france_label, france_css_class = label_esperance(esperance)
    # Groupe large (favorable/neutre/degrade) pour le filtre — les 7 niveaux fins
    # restent affichés sur le badge, mais 7 chips de filtre serait illisible
    if france_css_class and france_css_class.startswith("esp-favorable"):
        france_group = "favorable"
    elif france_css_class and france_css_class.startswith("esp-degrade"):
        france_group = "degrade"
    elif france_css_class == "esp-neutre":
        france_group = "neutre"
    else:
        france_group = None

    return {
        "iso_date": iso_date,
        "title": title,
        "question": question,
        "scenario_kind": kind,
        "scenario_pct": pct,
        "scenario_title": scenario_title,
        "probas": {k: int(p) for k, p, _j, _t in scenarios},
        "france_esperance": esperance,
        "france_label": france_label,
        "france_css_class": france_css_class,
        "france_group": france_group,
        "domain": ANCIENS_CODES.get(domain, domain),
        "revised_on": revised_on,
        "suivi_slug": suivi_path.stem if suivi_path else None,
        "suivi_title": suivi_title,
    }


def format_date_display_plain(iso_date):
    """Convertit AAAA-MM-JJ en JJ.MM.AAAA, texte brut (pour un attribut title=)."""
    parts = iso_date.split("-")
    return f"{parts[2]}.{parts[1]}.{parts[0]}"


def get_scenario_label(kind):
    """Retourne le label lisible du scénario."""
    labels = {
        "favorable": "Favorable",
        "stable": "Stable",
        "degrade": "Dégradé",
    }
    return labels.get(kind, kind)


def sans_emoji(t):
    """Les éditions de l'été portaient des émojis devant la question et les conclusions : les listes s'en passent."""
    return re.sub(r"^[^\w«\"'(]+", "", re.sub(r"[\u2600-\u27bf\u2b00-\u2bff\ufe0f\u200d\U0001f000-\U0001faff]", "", t or "")).strip()


def insecables(t):
    """Jamais de « : » ou de « ? » seul en début de ligne ; « États-Unis » et « perd-il » ne se coupent pas (caractère invisible après le trait d'union)."""
    t = re.sub(r" (?=[:;?!»])", "\u00a0", t)
    return re.sub(r"(?<=\w)-(?=(?:t-)?(?:ils?|elles?|on)\b)|(?<=\b[A-ZÉ]\w)-(?=[A-ZÉ])|(?<=États)-(?=Unis)|(?<=-t)-", "-\u2060", t)


def date_courte(iso_date):
    """« 28 décembre » (l'année se lit dans le titre du mois)."""
    m, d = int(iso_date[5:7]), int(iso_date[8:10])
    return f"{'1er' if d == 1 else d} {FRENCH_MONTHS_LISTE[m - 1]}"


def render_table_row(article, featured=False, matiere=True):
    """Une édition : photo, date et matière sur la même ligne, titre, question, réponse.

    D'autres programmes relisent ces lignes (assets/site-search.js, connexes.py, generate_fallback_brief.py, build_html.py) :
    garder <tr data-domain … data-date …>, le lien « archives/… » avec sa question en title, et les classes col-title / col-domain."""
    domaine = MATIERE_SHORT.get(article["domain"], DOMAIN_LABELS.get(article["domain"], article["domain"]))
    kind, pct, d = article["scenario_kind"], article["scenario_pct"], article["iso_date"]
    reponse = ""
    if kind and pct is not None:
        conclusion = insecables(html.escape(sans_emoji(article.get("scenario_title")) or get_scenario_label(kind)))
        reponse = (f'<p class="col-eval" data-kind="{kind}">Notre réponse\u00a0: <b>{conclusion}, à\u00a0{pct}\u00a0%</b></p>')
    revise = ""
    if article["suivi_slug"]:
        revise = f' · <a href="suivi/{article["suivi_slug"]}.html">Suivi</a>'
    lien_matiere = ""
    if matiere and domaine:
        lien_matiere = ' · <span class="col-domain">' + (f'<a href="themes/{article["domain"]}.html">{domaine}</a>' if article["domain"] in DOMAIN_LABELS else domaine) + "</span>"
    question = insecables(html.escape(sans_emoji(article["question"])))
    redite = (article["question"] or "").strip(" ?").lower() == article["title"].strip(" ?").lower()
    return f"""<tr data-domain="{article["domain"] or ''}" data-scenario="{kind or ''}" data-date="{d}" data-item{' class="une"' if featured else ''}>
<td class="col-thumb"><img src="assets/social/theme-wide/{d[:10]}.jpg" alt="" width="720" height="405" {'decoding="async"' if featured else 'loading="lazy" decoding="async"'} onerror="this.parentNode.remove()"></td>
<td class="col-title"><p class="col-date">{date_courte(d)}{lien_matiere}{revise}</p>
<h3><a href="archives/{d}.html" title="{html.escape(article["question"] or "")}">{insecables(html.escape(article["suivi_title"] or article["title"]))}</a></h3>
{f'<p class="card-q">{question}</p>' if question and not redite else ''}{reponse}</td>
</tr>"""


def liste(articles, une=True, matiere=True):
    """Les éditions, sans tableau visible : la mise en forme vient de assets/journal.css (« Listes d'éditions »)."""
    lignes = "\n".join(render_table_row(a, featured=une and i == 0, matiere=matiere) for i, a in enumerate(articles))
    return f'<table class="eds" role="presentation"><tbody>\n{lignes}\n</tbody></table>'


def par_mois(articles):
    """Un mois par bloc : le plus récent est ouvert, les autres se déplient."""
    mois = {}
    for a in articles:
        mois.setdefault(a["iso_date"][:7], []).append(a)
    h = []
    for i, (cle, arts) in enumerate(mois.items()):
        nom = f"{FRENCH_MONTHS_LISTE[int(cle[5:]) - 1].capitalize()} {cle[:4]}"
        h.append(f'<details class="mois" data-groupe{" open" if i == 0 else ""}><summary class="fl-jour"><span class="fl-jour-b"><span class="fl-jour-d" role="heading" aria-level="2">{nom}</span>'
                 f'<span class="fl-nb"><span data-nb>{len(arts)}</span></span><span class="fl-ch" aria-hidden="true"></span></span></summary>\n{liste(arts, une=i == 0)}\n</details>')
    return "\n".join(h)


ICI = ' aria-current="page"'


def cote(articles, weekly_recaps, courant=""):
    """La colonne de droite (sous la liste sur téléphone) : les matières, puis les récaps de la semaine."""
    n = {}
    for a in articles:
        n[a["domain"]] = n.get(a["domain"], 0) + 1
    matieres = "".join(f'<li><a href="themes/{s}.html"{ICI if s == courant else ""}><span>{MATIERE_SHORT[s]}</span><i>{n[s]}</i></a></li>'
                       for s in DOMAIN_LABELS if n.get(s))
    h = f'<h2>Par matière</h2><ul class="cote-l">{matieres}</ul>'
    recaps = [f'<li><a href="hebdo/{d}.html">{html.escape(re.sub(r" [0-9]{4}$", "", abreger_mois(p)).replace(" au ", " – "))}</a></li>' for d, p in sorted(weekly_recaps.items(), reverse=True)]
    if recaps:
        h += f'<h2>Les récaps de la semaine</h2><ul class="cote-l">{"".join(recaps[:4])}</ul>'
        if recaps[4:]:
            h += f'<details class="cote-plus"><summary>Les semaines précédentes</summary><ul class="cote-l">{"".join(recaps[4:])}</ul></details>'
    return f'<aside class="cote">{h}</aside>'


def donnees_page(nom, description, url):
    return ('<script type="application/ld+json">' + json.dumps({"@context": "https://schema.org", "@type": "CollectionPage", "name": nom, "description": description, "url": url,
            "isPartOf": {"@type": "WebSite", "name": "Scénario", "url": f"{SITE_URL}/"}}, ensure_ascii=False) + "</script>")


def render_page(articles, weekly_recaps):
    """La page « Tous les scénarios »."""
    title = "Toutes les éditions : l'actualité en scénarios — Scénario"
    description = f"Archives complètes de Scénario : {len(articles)} éditions avec chacune 3 scénarios chiffrés (favorable, stable, dégradé)."
    url = f"{SITE_URL}/archives.html"
    presentes = {a["domain"] for a in articles}
    contenu = f"""<main id="contenu" class="fil">
<section class="hero"><div class="wrap"><h1>Tous les scénarios</h1>
{page_journal.outils("Rechercher dans les scénarios", [(s, MATIERE_SHORT[s]) for s in DOMAIN_LABELS if s in presentes], "Toutes les matières", "Rechercher")}</div></section>
<div class="wrap fil-z"><div class="fil-liste">
<p id="liste-etat" class="liste-etat" aria-live="polite"></p>
{par_mois(articles)}
<p id="liste-rien" hidden>Aucun scénario ne correspond. <a class="suite" data-suite href="recherche.html">Chercher dans tout le site</a></p>
</div>
{cote(articles, weekly_recaps)}
</div>
</main>"""
    return page_journal.rendre(title, description, url, contenu, donnees_page(title, description, url), scripts=page_journal.SCRIPT_LISTE)


def main():
    """Génère archives.html."""
    print(f"Parsing {len(list(ARCHIVES_DIR.glob('*.html')))} articles...")

    suivi_mapping = build_suivi_mapping()
    if suivi_mapping:
        print(f"✓ {len(suivi_mapping)} suivi actif(s) trouvé(s) : {', '.join(sorted(suivi_mapping))}")

    weekly_recaps = discover_weekly_recaps()
    if weekly_recaps:
        print(f"✓ {len(weekly_recaps)} récap(s) hebdo trouvé(s) : {', '.join(sorted(weekly_recaps))}")

    articles = []
    for file_path in sorted(ARCHIVES_DIR.glob("*.html"), reverse=True):
        data = parse_article(file_path, suivi_mapping)
        articles.append(data)

    print(f"✓ Parsed {len(articles)} articles")

    # Génère la page
    page = render_page(articles, weekly_recaps)

    # Écrit le fichier
    ARCHIVES_HTML.write_text(page, encoding="utf-8")
    print(f"✓ Generated {ARCHIVES_HTML.name}")


if __name__ == "__main__":
    main()
