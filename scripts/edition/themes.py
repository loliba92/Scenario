#!/usr/bin/env python3
"""Thèmes du moment : classe chaque actualité dans un thème, garde le décompte de chaque jour (data/themes.json)
et rend le bloc « Les thèmes du moment » de la page L'actualité.

- Les thèmes sont DYNAMIQUES. Un registre (data/themes-registre.json) garde les thèmes connus, avec leur explication. Le modèle
  (même modèle que les résumés, voir docs/modeles-openrouter.md) range chaque sujet dans un thème du registre ; si aucun ne
  convient et que le sujet est un grand sujet qui peut revenir, il en propose un nouveau (nom court + explication), qui est rapproché
  des thèmes existants avant d'être créé (même nom, nom très proche : on réutilise l'existant). Un fait isolé n'a pas de thème.
- Sans modèle, ou si le modèle n'a pas répondu, un classement par mots-clés (thèmes de départ) prend le relais.
- L'historique garde le décompte par jour pendant 90 jours : c'est lui qui permet de dire qu'un thème monte ou baisse.
- Une tendance n'est annoncée qu'avec assez de recul (MIN_JOURS jours) ; avant, le bloc dit « trop tôt ».
"""
from __future__ import annotations

import datetime as dt
import difflib
import html
import json
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HISTORIQUE = ROOT / "data" / "themes.json"
REGISTRE = ROOT / "data" / "themes-registre.json"
MAX_NOUVEAUX = 30         # thèmes créés au plus par passage (garde-fou contre la prolifération)

FENETRE_JOURS = 7          # jours affichés
MIN_JOURS = 4              # jours de recul minimum avant d'annoncer une tendance
MIN_SUJETS_JOUR = 5        # une journée plus pauvre (veille en panne) ne compte pas dans la tendance
SEUIL_TENDANCE = 4.0       # points de part d'actualité d'écart entre les deux derniers jours et les précédents
MIN_SUJETS_THEME = 3       # un thème n'est montré qu'à partir de ce nombre de sujets
NB_THEMES = 10             # thèmes montrés au plus
CONSERVATION_JOURS = 90
LOT = 25
VERSION_CLASSEMENT = 3     # 3 : le fond l'emporte sur le décor (culture et sport) ; les sujets légers déplacés ou sans thème sont revus une fois
DOMAINES_LARGES = ("culture-divertissement", "sport")
THEMES_LARGES = ("Cinéma et séries", "Jeux vidéo", "Musique", "Livres et théâtre", "Football", "Autres sports")

# Thèmes de départ (libellé, explication, mots-clés de repli sans modèle). Les autres thèmes naissent de l'actualité.
THEMES: list[tuple[str, str, str]] = [
    ("Budget de la France", "Le budget de l'État français, les impôts, la dette et les votes du Parlement qui s'y rapportent. Les budgets des autres pays n'en font pas partie.",
     r"(budget|déficit|dette publique|loi de finances|censure|impôt|taxe).{0,120}(france|français|assemblée|sénat|lecornu|gouvernement|bercy|sécu)"
     r"|(france|français|assemblée|sénat|lecornu|gouvernement|bercy|sécu).{0,120}(budget|déficit|dette publique|loi de finances|impôt|taxe)"),
    ("Ukraine et Russie", "La guerre en Ukraine, ses négociations et ses conséquences en Europe.",
     r"ukrain|russe|russie|poutine|kiev|kyiv|zelensk|otan\b"),
    ("Proche-Orient", "Gaza, Israël, le Liban, l'Iran, la Syrie et les pays voisins.",
     r"gaza|israël|israel|hamas|liban|iran|syrie|palestin|cisjordanie|houthi|yémen"),
    ("Présidentielle 2027", "Les candidats, les sondages et le calendrier de l'élection présidentielle française.",
     r"présidentielle|primaire|bardella|retailleau|lecornu|élysée|marine le pen|mélenchon"),
    ("Extrême droite en Europe", "La montée des partis d'extrême droite et leurs victoires électorales.",
     r"extrême droite|afd|saxe|meloni|orbán|orban|populiste"),
    ("Trump et États-Unis", "Les décisions de la Maison-Blanche et du Congrès américain.",
     r"trump|maison-blanche|congrès américain|washington"),
    ("Intelligence artificielle", "Les machines qui écrivent ou décident, et les grandes entreprises qui les fabriquent.",
     r"\bia\b|intelligence artificielle|openai|nvidia|chatgpt|anthropic|semi-conducteur|puces?\b"),
    ("Asie", "L'actualité de la Chine, des deux Corées, du Japon, de l'Inde et de leurs voisins. Le Proche-Orient et la Russie n'en font pas partie.",
     r"chine|chinois|pékin|hong kong|taïwan|corée|pyongyang|séoul|japon|tokyo|\binde\b|indien|pakistan|bangladesh|birman|myanmar|indonésie|vietnam|philippin"),
    ("Espace et astronomie", "Les télescopes, les sondes, les missions spatiales et les découvertes sur l'univers.",
     r"nasa|télescope|astronomes?\b|astronomie\b|galaxie|trous? noirs?|exoplanète|système solaire|cosmos|\bsonde\b|\bfusée"),
    ("Cybersécurité", "Les piratages, les failles de sécurité, les fuites de données et la protection des échanges en ligne.",
     r"cyber|\bfailles?\b|piratage|fuite de données|zero-day|cryptograph|post-quantique|ransomware|rançongiciel|hacker"),
    ("Réseaux sociaux", "Les réseaux sociaux et les règles qui leur sont imposées : âge minimum, amendes, surveillance des messages.",
     r"réseaux sociaux|tiktok|instagram|facebook|chat control|moins de 1[56] ans|plateformes? numérique"),
    ("Télévision", "Les chaînes, les émissions, leurs règles et leurs polémiques, y compris les décisions de l'Arcom.",
     r"cnews|arcom|télévision|\btv\b|chaîne|émission|journal de \d|miss france|tf1|\bm6\b|canal\+|france 2"),
    ("Énergie et nucléaire", "Les centrales, le pétrole, le gaz et l'électricité.",
     r"nucléaire|epr\d?|réacteur|énergie|pétrole|gaz\b|électricité|edf|renouvelable"),
    ("Climat et météo", "Le réchauffement, les événements extrêmes et leur coût.",
     r"climat|réchauffement|canicule|météo|inondation|sécheresse|cop\d{2}|tempête|incendie"),
    # Thèmes larges de culture et de sport : ils se montrent dès qu'assez de sujets s'y rangent.
    ("Cinéma et séries", "Les films, les séries, leurs créateurs et leurs plateformes.",
     r"\bfilms?\b|cinéma|série|netflix|réalisateur|comédien|comics|bande dessinée|festival de"),
    ("Musique", "Les chanteurs, les concerts, les albums et l'opéra.",
     r"chanson|chanteu|chanteuse|concert|album|opéra|musique|lyrique|rappeu"),
    ("Jeux vidéo", "Les jeux, les consoles, les studios et leurs annonces.",
     r"jeux? vidéo|\bjoueurs?\b|console|playstation|xbox|nintendo|\bsega\b|tomb raider|spyro|\bsteam\b"),
    ("Livres et théâtre", "Les romans, les écrivains, les pièces et le spectacle vivant.",
     r"\blivre|roman|écrivain|autrice|auteur|littérature|goncourt|théâtre|théâtral|pièce de|spectacle"),
    ("Football", "Les championnats, les clubs et les grands matchs de football.",
     r"football|ligue 1|ligue des champions|\bpsg\b|ballon d'or|\bmatch\b"),
    ("Autres sports", "Rugby, tennis, cyclisme, athlétisme et les autres compétitions.",
     r"rugby|tennis|cyclis|tour de france|athlétisme|jeux olympiques|natation|basket|handball|formule 1"),
]
LIBELLES = [t[0] for t in THEMES]


def e(x) -> str:
    return html.escape(str(x), quote=True)


def slug(libelle: str) -> str:
    t = unicodedata.normalize("NFD", libelle or "").lower()
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")




def _texte(it: dict) -> str:
    return " ".join(str(it.get(c) or "") for c in ("titre_fr", "titre", "en_clair")).lower()


def theme_asie(it: dict) -> bool:
    """Vrai si le TITRE cite un pays d'Asie (mêmes mots que le thème « Asie »). Le résumé ne compte pas : trop de faux positifs."""
    motif = next((m for lib, _e, m in THEMES if lib == "Asie"), None)
    titre = " ".join(str(it.get(c) or "") for c in ("titre_fr", "titre")).lower()
    return bool(motif and re.search(motif, titre))


def theme_local(it: dict) -> str:
    """Repli sans modèle : le premier thème dont un mot-clé figure dans le titre ou le résumé."""
    t = _texte(it)
    for libelle, _expl, motif in THEMES:
        if re.search(motif, t):
            return libelle
    return ""


def charger_registre(chemin: Path = REGISTRE) -> dict[str, dict]:
    """{libellé: {"explication", "cree"}}. Les thèmes de départ y sont toujours présents."""
    try:
        reg = dict((json.loads(chemin.read_text(encoding="utf-8")) or {}).get("themes") or {}) if chemin.exists() else {}
    except (ValueError, OSError):
        reg = {}
    for lib, expl, _ in THEMES:
        reg.setdefault(lib, {"explication": expl, "cree": ""})
    return reg


def ecrire_registre(reg: dict[str, dict], chemin: Path = REGISTRE) -> None:
    chemin.write_text(json.dumps({"version": 1, "themes": dict(sorted(reg.items()))}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def explication_de(lib: str, reg: dict[str, dict] | None) -> str:
    return ((reg or {}).get(lib) or {}).get("explication") or next((x for l, x, _ in THEMES if l == lib), "") or "Un sujet suivi dans la presse ces derniers jours."


_MOTS_VIDES = {"les", "des", "une", "dans", "pour", "avec", "sur", "est", "sont", "aux", "par", "que", "qui", "du", "de", "la", "le", "et", "en", "un", "au"}


def _mots(libelle: str) -> set[str]:
    return {m for m in slug(libelle).split("-") if len(m) >= 4 and m not in _MOTS_VIDES}


def rapprocher(nom: str, reg: dict[str, dict]) -> str | None:
    """Thème existant que `nom` désigne déjà : même nom, ou nom très proche (mêmes mots importants, ou texte quasi identique)."""
    sn = slug(nom)
    for lib in reg:
        if slug(lib) == sn:
            return lib
    mn = _mots(nom)
    for lib in reg:
        ml = _mots(lib)
        if mn and ml and len(mn & ml) / min(len(mn), len(ml)) >= 0.99 and len(mn & ml) >= 2:
            return lib
        if difflib.SequenceMatcher(None, slug(lib), sn).ratio() >= 0.85:
            return lib
    return None


def nom_valide(nom: str) -> bool:
    return 3 <= len(nom) <= 48 and len(nom.split()) <= 7 and not re.search(r"[<>{}\[\]\n]", nom)


def prompt_themes(lot: list[dict], reg: dict[str, dict] | None = None) -> str:
    reg = reg if reg is not None else charger_registre()
    liste = "\n".join(f"- {l} : {v.get('explication', '')}" for l, v in reg.items())
    blocs = "\n\n".join(f"[{it['id']}] {it.get('titre_fr') or it['titre']}\n{it.get('en_clair') or ''}".strip() for it in lot)
    return (
        "Tu classes des actualités françaises par THÈME, pour un graphique des thèmes du moment sur un site d'information.\n"
        "THÈMES DÉJÀ CONNUS (à réutiliser en priorité, recopiés à l'identique) :\n" + liste + "\n\n"
        "Pour chaque sujet :\n"
        "1. Si un thème connu correspond précisément, renvoie-le tel quel. Lis son explication : un sujet qui sort de son périmètre "
        "(un autre pays, un autre domaine) n'y entre pas.\n"
        "2. Sinon, si le sujet est un grand sujet d'actualité qui peut revenir plusieurs jours (une affaire, une élection, une guerre, "
        "un mouvement social, une technologie, un événement scientifique…), crée un NOUVEAU thème : un nom court de 2 à 5 mots, précis "
        "(par exemple « Mouvement lycéen » plutôt que « Société »), et ajoute \"explication\" : une phrase simple de 120 caractères au plus, "
        "sans jargon, qui dit de quoi parle ce thème. Un thème désigne UNE histoire ou UN débat précis (par exemple « Mouvement lycéen », « Projet Starmind », « Réacteurs EPR2 », "
        "« Démission de Jensen Huang »), jamais une rubrique : « Santé », « Éducation », « Société », « Sciences » ou « Économie » "
        "sont interdits, tout comme leurs variantes (« Santé publique », « Sciences et société »). Les thèmes déjà connus, eux, se réutilisent toujours. Si tu ne peux pas nommer l'histoire précise, "
        "réponds \"aucun\".\n"
        "3. Culture et sport : si le sujet relève d'un thème large connu (cinéma et séries, jeux vidéo, musique, livres et théâtre, football, autres sports), renvoie ce thème. "
        "Le fond l'emporte sur le décor : un sujet dont le fond est la justice, le racisme, la violence ou la politique (même s'il a lieu dans un stade ou "
        "dans le monde du spectacle) ne va jamais dans ces thèmes de culture ou de sport ; classe-le dans un thème de société ou de politique, ou réponds \"aucun\". "
        "Pour un fait vraiment isolé qui n'entre dans aucun thème (fait divers local, personnalité sans rapport avec ces thèmes), réponds \"aucun\".\n"
        "N'invente pas deux noms pour le même sujet : regarde d'abord les thèmes connus et ceux que tu viens de créer dans cette réponse.\n\n"
        "Réponds par un JSON : {\"items\": [{\"id\": \"...\", \"theme\": \"...\", \"explication\": \"... (seulement pour un nouveau thème)\"}]} "
        "avec un élément par sujet, l'id recopié à l'identique.\n\n"
        "SUJETS :\n" + blocs)


def attribuer(items: list[dict], appel=None, journal=print, registre: dict | None = None, aujourdhui: str = "") -> dict:
    """Pose `theme` (libellé ou "") et `theme_origine` ("modele" | "mots-cles") sur chaque sujet et complète le registre.
    Sont (re)classés : les sujets pas encore vus par le modèle, et ceux dont le thème n'existe plus au registre.
    Ne lève jamais. Renvoie {"modele": n, "mots_cles": n, "nouveaux": n}."""
    reg = registre if registre is not None else charger_registre()
    bilan = {"modele": 0, "mots_cles": 0, "nouveaux": 0}
    a_faire = [it for it in items if it.get("theme_origine") != "modele" or (it.get("theme") and it["theme"] not in reg)
               or (not it.get("theme") and it.get("domaine") in DOMAINES_LARGES and it.get("theme_v") != VERSION_CLASSEMENT)
               or (it.get("theme") in THEMES_LARGES and it.get("domaine") not in DOMAINES_LARGES and it.get("theme_v") != VERSION_CLASSEMENT)]    # rubrique revue : le thème léger ne tient plus
    if appel is not None:
        for debut in range(0, len(a_faire), LOT):
            lot = a_faire[debut:debut + LOT]
            try:
                res = appel(prompt_themes(lot, reg))
            except Exception as err:        # noqa: BLE001 — jamais bloquant
                journal(f"Thèmes : lot ignoré ({type(err).__name__}: {str(err)[:120]})")
                continue
            par_id = {str(x.get("id")): x for x in (res or {}).get("items", []) if isinstance(x, dict)}
            for it in lot:
                r = par_id.get(it["id"])
                if r is None:
                    continue
                nom = re.sub(r"\s+", " ", str(r.get("theme") or "")).strip().strip("«»\"' .")
                it["theme_v"] = VERSION_CLASSEMENT
                if nom.lower() == "aucun":
                    it["theme"], it["theme_origine"] = "", "modele"
                    bilan["modele"] += 1
                    continue
                if nom in reg:
                    cible = nom
                else:
                    cible = rapprocher(nom, reg) if nom_valide(nom) else None
                    if cible is None and nom_valide(nom) and bilan["nouveaux"] < MAX_NOUVEAUX:
                        expl = re.sub(r"\s+", " ", str(r.get("explication") or "")).strip()
                        reg[nom] = {"explication": expl[:160] or "Un sujet suivi dans la presse ces derniers jours.", "cree": aujourdhui}
                        bilan["nouveaux"] += 1
                        cible = nom
                if cible is not None:
                    it["theme"], it["theme_origine"] = cible, "modele"
                    bilan["modele"] += 1
    for it in a_faire:
        if it.get("theme_origine") != "modele" or (it.get("theme") and it["theme"] not in reg):
            if it.get("theme") in reg:         # déjà classé, et le thème existe encore : on garde
                continue
            it["theme"], it["theme_origine"] = theme_local(it), "mots-cles"
            bilan["mots_cles"] += 1
    for it in items:
        if not it.get("theme") and theme_asie(it):
            it["theme"] = "Asie"        # le classement n'a posé aucun thème, mais le titre est dans un pays d'Asie
    return bilan


# ------------------------------------------------------------------ historique

def _jour(it: dict, defaut: str) -> str:
    return it.get("date") or defaut


def compter(items: list[dict], defaut: str) -> dict[str, dict]:
    """{date: {"total": n, "themes": {libellé: n}, "medias": {libellé: m}}} pour des sujets uniques, selon la date de l'actualité.
    `medias` : somme, sur les actualités du thème, du nombre de médias qui les reprennent (le poids réel du thème dans la presse)."""
    out: dict[str, dict] = {}
    for it in items:
        j = _jour(it, defaut)
        d = out.setdefault(j, {"total": 0, "themes": {}, "medias": {}})
        d["total"] += 1
        if it.get("theme"):
            d["themes"][it["theme"]] = d["themes"].get(it["theme"], 0) + 1
            d["medias"][it["theme"]] = d["medias"].get(it["theme"], 0) + len(it.get("medias") or [])
    return out


def maj_historique(items: list[dict], aujourdhui: str, chemin: Path = HISTORIQUE) -> dict:
    """Recompte les jours encore présents dans les données, garde les plus anciens tels quels (90 jours), et écrit le fichier."""
    try:
        histo = json.loads(chemin.read_text(encoding="utf-8")) if chemin.exists() else {}
    except (ValueError, OSError):
        histo = {}
    jours = dict(histo.get("jours") or {})
    for j, d in compter(items, aujourdhui).items():
        if j <= aujourdhui:
            jours[j] = d
    limite = (dt.date.fromisoformat(aujourdhui) - dt.timedelta(days=CONSERVATION_JOURS)).isoformat()
    jours = {j: d for j, d in sorted(jours.items()) if j >= limite}
    histo = {"version": 1, "genere_le": aujourdhui, "jours": jours}
    chemin.write_text(json.dumps(histo, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return histo


def analyse(histo: dict, aujourdhui: str) -> dict | None:
    """Thèmes montrés, du plus présent au moins présent, avec courbe et tendance. None s'il y a trop peu de matière."""
    fin = dt.date.fromisoformat(aujourdhui)
    debut = (fin - dt.timedelta(days=FENETRE_JOURS - 1)).isoformat()
    jours = [j for j, d in sorted((histo.get("jours") or {}).items()) if debut <= j <= aujourdhui and d.get("total", 0) >= MIN_SUJETS_JOUR]
    if not jours:
        return None
    suffisant = len(jours) >= MIN_JOURS
    poids_ok = all("medias" in histo["jours"][j] for j in jours)      # le poids (médias) n'est comparable que si tous les jours l'ont
    libelles = sorted({lib for j in jours for lib in histo["jours"][j]["themes"]})
    lignes = []
    for lib in libelles:
        nb = [(histo["jours"][j]["themes"].get(lib, 0)) for j in jours]
        n = sum(nb)
        if n < MIN_SUJETS_THEME:
            continue
        part = [100 * nb[i] / histo["jours"][j]["total"] for i, j in enumerate(jours)]
        recent, avant = sum(part[-2:]) / 2, sum(part[:-2]) / max(1, len(part) - 2)
        diff = recent - avant
        tend = "tot" if not suffisant else ("monte" if diff >= SEUIL_TENDANCE else "baisse" if diff <= -SEUIL_TENDANCE else "stable")
        m = sum(histo["jours"][j].get("medias", {}).get(lib, 0) for j in jours)
        lignes.append({"libelle": lib, "n": n, "m": m, "part": part, "recent": recent, "avant": avant, "tendance": tend, "diff": diff})
    ordre = {"monte": 0, "stable": 1, "tot": 1, "baisse": 2}
    cle_poids = (lambda x: (-x["m"], -x["n"], x["libelle"])) if poids_ok else (lambda x: (-x["n"], x["libelle"]))
    lignes.sort(key=cle_poids)
    lignes = lignes[:NB_THEMES]
    for rang, t in enumerate(sorted(lignes, key=lambda x: (ordre[x["tendance"]], -x["diff"] if x["tendance"] == "monte" else 0, -x["n"]))):
        t["rang_hausse"] = rang                      # ordre « les plus en hausse » : en hausse d'abord, puis stables, puis en baisse
    if len(lignes) < 3:
        return None
    return {"jours": jours, "themes": lignes, "suffisant": suffisant, "poids_ok": poids_ok}      # themes : du plus gros au plus petit


# ------------------------------------------------------------------ rendu

def poids(t: dict, analyse: dict) -> int:
    """Taille d'un thème : nombre de médias qui le reprennent (sinon, faute de donnée, nombre d'actualités)."""
    return t["m"] if analyse.get("poids_ok") else t["n"]


def _actus(n: int) -> str:
    return "1 actualité" if n == 1 else f"{n}\u00a0actualités"


TENDANCES = {"monte": "↑ En hausse", "baisse": "↓ En baisse", "stable": "→ Stable", "tot": "Trop tôt"}


def courbe(part: list[float], tend: str) -> str:
    if len(part) < 2:
        return ""
    mx, w, h = max(max(part), 1), 110, 30
    pts = [(i * (w - 6) / (len(part) - 1) + 3, h - 3 - (p / mx) * (h - 8)) for i, p in enumerate(part)]
    # courbe lissée : entre deux points, tangentes horizontales (jamais de dépassement des valeurs réelles)
    d = f"M{pts[0][0]:.1f},{pts[0][1]:.1f}"
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        xm = (x0 + x1) / 2
        d += f" C{xm:.1f},{y0:.1f} {xm:.1f},{y1:.1f} {x1:.1f},{y1:.1f}"
    return (f'<svg class="th-sp {tend}" viewBox="0 0 {w} {h}" aria-hidden="true" focusable="false"><path d="{d}" fill="none" '
            f'stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>'
            f'<circle cx="{pts[-1][0]:.1f}" cy="{pts[-1][1]:.1f}" r="3" fill="currentColor"/></svg>')


def _phrase(t: dict, suffisant: bool) -> str:
    """Un chiffre, pas une phrase : la flèche de la ligne dit déjà si le thème monte ou baisse."""
    if not suffisant:
        return "Recul encore trop court pour une tendance."
    r, a = round(t["recent"]), round(t["avant"])
    if t["tendance"] == "stable":
        return f"{r} % des sujets, comme avant ({a} %)."
    return f"{r} % des sujets sur 2 jours, contre {a} % avant."


def lien_dossier(lib: str) -> str:
    """Lien vers la page durable du thème (dossiers/<thème>.html), seulement si elle existe (voir dossiers.py)."""
    if not (ROOT / "dossiers" / f"{slug(lib)}.html").exists():
        return ""
    return (f'<a class="th-dossier" href="dossiers/{slug(lib)}.html">Ouvrir la page du thème <span aria-hidden="true">→</span></a>')


def bloc_html(donnees_analyse: dict | None, items: list[dict], titre_de, registre: dict | None = None, exclus: set | None = None) -> str:
    """Section « Les thèmes du moment ». `titre_de(item)` donne le titre à afficher ; `items` : sujets uniques classés ;
    `exclus` n'est plus utilisé (le filtre par thème couvre aussi les 5 plus importantes) ; il reste pour ne pas casser les appels."""
    if not donnees_analyse:
        return ""
    debut = donnees_analyse["jours"][0]
    items = [it for it in items if (it.get("date") or "") >= debut]      # mêmes jours que la barre : barre, bouton et filtre comptent pareil
    th = donnees_analyse["themes"]
    po = donnees_analyse.get("poids_ok")
    mx = max(poids(t, donnees_analyse) for t in th) or 1
    nb_j = len(donnees_analyse["jours"])
    recents = set(donnees_analyse["jours"][-2:])
    lignes = []
    for i, t in enumerate(th):
        lib = t["libelle"]
        miens = [it for it in items if it.get("theme") == lib]
        miens.sort(key=lambda x: -(x.get("note") or 0))
        medias = {m for it in miens for m in (it.get("medias") or [])}
        if t["tendance"] == "monte":
            tete, choisis = "Ce qui le fait monter", [it for it in miens if it.get("date") in recents]
        elif t["tendance"] == "baisse":
            tete, choisis = "Ce qui dominait avant", [it for it in miens if it.get("date") not in recents]
        else:
            tete, choisis = "Sujets marquants", miens
        choisis = (choisis or miens)[:3]
        titres = "".join(f"<li>{e(titre_de(it))}</li>" for it in choisis)
        if miens:
            mot = "l'actualité" if len(miens) == 1 else f"les {len(miens)} actualités"
            bouton = (f'<button type="button" class="th-voir" data-theme="{slug(lib)}" data-libelle="{e(lib)}">'
                      f'Afficher {mot} de ce thème <span aria-hidden="true">↓</span></button>')
        else:
            bouton = ""
        part_medias = f" Repris par {len(medias)} médias." if medias else ""
        lignes.append(
            f'<li class="th" data-poids="{i}" data-hausse="{t.get("rang_hausse", i)}"><button type="button" class="th-b" aria-expanded="false" aria-controls="th-d{i}" data-theme="{slug(lib)}" data-libelle="{e(lib)}">'
            f'<span class="th-nom">{e(lib)}<small class="th-sub">{_actus(t["n"])}</small></span>'
            f'<span class="th-barre"><i style="--w:{poids(t, donnees_analyse) / mx:.3f}"></i><b>{(str(t["m"]) + "\u00a0médias") if po else t["n"]}</b></span>'
            f'{courbe(t["part"], t["tendance"])}<span class="th-tend {t["tendance"]}">{TENDANCES[t["tendance"]]}</span></button>'
            f'<div class="th-det" id="th-d{i}" hidden><p class="th-sens"><strong>De quoi parle-t-on ?</strong> {e(explication_de(lib, registre))}</p>'
            f'<p class="th-med">{e(_phrase(t, donnees_analyse["suffisant"]))}{part_medias}</p>'
            f'<p class="th-tete">{tete}</p><ul>{titres}</ul>'
            f'<div class="th-actions">{bouton}{lien_dossier(lib)}</div></div></li>')
    visibles_n = 6
    if len(lignes) > visibles_n + 1:
        reste = lignes[visibles_n:]
        lignes = lignes[:visibles_n] + [
            f'<li class="th-plus"><details class="th-reste"><summary>Voir les {len(reste)} autres thèmes</summary><ul class="th-liste">{"".join(reste)}</ul></details></li>']
    mesure = ("la barre mesure le nombre de médias qui reprennent le thème (chaque actualité en regroupe plusieurs articles)"
              if po else "la barre compte les actualités du thème")
    lecture = (f"Lecture : {mesure} ; la courbe montre la part du thème dans l'actualité de chaque jour. « Les plus en hausse » met en tête "
               "les thèmes dont la part des deux derniers jours dépasse nettement celle des jours précédents."
               if donnees_analyse["suffisant"] else
               f"Lecture : {mesure} ; la courbe montre la part du thème dans l'actualité de chaque jour. Les tendances "
               "(hausse, baisse) apparaîtront dès que le suivi couvrira quelques jours de plus.")
    return (f'<section class="actu-bloc actu-themes" id="themes" data-debut="{debut}" aria-labelledby="t-th"><div class="wrap">'
            f'<h2 class="actu-label" id="t-th">Les thèmes du moment<span class="actu-fen"> · {nb_j} derniers jours</span></h2>'
            '<p class="th-intro">Les actualités qui reviennent le plus dans la presse. Touchez un thème pour comprendre de quoi il s\'agit.</p>'
            '<div class="th-tri" role="group" aria-label="Trier les thèmes"><span class="th-tri-l">Trier&nbsp;:</span>'
            '<button type="button" class="th-tri-b" data-tri="poids" aria-pressed="true">Les plus gros</button>'
            '<button type="button" class="th-tri-b" data-tri="hausse" aria-pressed="false">Les plus en hausse</button></div>'
            f'<div class="th-bloc"><div class="th-entete" aria-hidden="true"><span>Thème</span><span>{"Médias" if po else "Actualités"}</span><span>Évolution</span><span>Tendance</span></div>'
            f'<ul class="th-liste">{"".join(lignes)}</ul></div>'
            f'<p class="th-note">{e(lecture)}</p></div></section>')


CSS = """
  /* Thèmes du moment */
  .th-intro{ color:var(--paper-dim); font-size:.95rem; margin:0 0 14px; }
  .th-bloc{ background:var(--surface); border:1px solid var(--hairline); border-radius:14px; overflow:hidden; }
  .th-entete, .th-b{ display:grid; grid-template-columns:250px minmax(0,1fr) 110px 108px; gap:14px; align-items:center; }
  .th-entete{ padding:10px 18px 8px; font:.68rem "JetBrains Mono",monospace; letter-spacing:.08em; text-transform:uppercase; color:var(--paper-dim); }
  .th-liste{ list-style:none; margin:0; padding:0; }
  .th{ border-top:1px solid var(--hairline); }
  .th-b{ appearance:none; background:none; border:0; color:inherit; font:inherit; text-align:left; cursor:pointer; width:100%; padding:12px 18px; }
  .th-b:hover{ background:var(--surface-2); }
  .th-b:focus-visible, .th-voir:focus-visible{ outline:2px solid var(--gold); outline-offset:-2px; }
  .th-nom{ font-family:"Fraunces",Georgia,serif; font-weight:600; font-size:1rem; line-height:1.25; display:flex; align-items:baseline; gap:8px; }
  .th-barre{ position:relative; display:block; height:20px; background:var(--surface-2); border-radius:5px; overflow:hidden; }
  .th-barre i{ position:absolute; inset:0 auto 0 0; width:calc((100% - 92px) * var(--w,1)); min-width:4px; background:color-mix(in srgb,var(--gold) 55%,var(--surface-2)); border-radius:5px; }
  .th-barre b{ position:absolute; right:8px; top:0; line-height:20px; font:700 .78rem "JetBrains Mono",monospace; }
  .th-sp{ width:110px; height:30px; } .th-sp.monte{ color:var(--favorable); } .th-sp.baisse{ color:var(--degrade); } .th-sp.stable, .th-sp.tot{ color:var(--stable); }
  .th-tend{ font:700 .72rem "JetBrains Mono",monospace; letter-spacing:.04em; text-transform:uppercase; padding:4px 8px; border-radius:6px; text-align:center; white-space:nowrap; color:var(--paper); }
  .th-tend.monte{ background:color-mix(in srgb,var(--favorable) 40%,var(--surface)); }
  .th-tend.baisse{ background:color-mix(in srgb,var(--degrade) 40%,var(--surface)); }
  .th-tend.stable, .th-tend.tot{ background:color-mix(in srgb,var(--stable) 35%,var(--surface)); }
  .th-det{ padding:2px 18px 16px; background:var(--surface-2); }
  .th-det p{ margin:10px 0 4px; } .th-med{ color:var(--paper-dim); font-size:.9rem; }
  .th-det ul{ margin:8px 0 12px; padding-left:18px; } .th-det li{ margin:3px 0; font-size:.95rem; }
  .th-det .th-tete{ margin:12px 0 2px; font:700 .72rem "JetBrains Mono",monospace; letter-spacing:.08em; text-transform:uppercase; color:var(--gold); }
  .th-voir{ appearance:none; display:inline-flex; align-items:center; gap:8px; background:var(--gold); color:var(--ink); border:0; border-radius:99px;
    padding:10px 18px; min-height:40px; font:inherit; font-weight:600; font-size:.9rem; cursor:pointer; margin-top:2px; }
  .th-actions{ display:flex; flex-wrap:wrap; gap:10px; margin-top:4px; }
  .th-dossier{ display:inline-flex; align-items:center; gap:8px; border:1px solid var(--gold); color:var(--gold); background:transparent; border-radius:99px;
    padding:9px 18px; min-height:40px; font:inherit; font-weight:600; font-size:.9rem; text-decoration:none; margin-top:2px; }
  .th-dossier:hover{ background:rgba(207,157,76,.14); }
  .th-dossier:focus-visible{ outline:2px solid var(--gold); outline-offset:2px; }
  .th-voir:hover{ background:color-mix(in srgb,var(--gold) 85%,var(--paper)); }
  .th-sous{ margin:10px 0 0; color:var(--paper-dim); font-size:.9rem; font-style:italic; }
  .th-sub{ flex:1 1 100%; order:3; font:400 .72rem "Inter",system-ui,sans-serif; color:var(--paper-dim); }
  .th-nom{ flex-wrap:wrap; }
  .th-tri{ display:flex; align-items:center; gap:8px; flex-wrap:nowrap; margin:0 0 10px; }
  .th-tri-l{ font:.72rem "JetBrains Mono",monospace; letter-spacing:.08em; text-transform:uppercase; color:var(--paper-dim); }
  .th-tri-b{ appearance:none; background:none; border:1px solid var(--hairline); border-radius:999px; color:var(--paper); font:inherit; font-size:.85rem; padding:6px 14px; min-height:36px; cursor:pointer; }
  .th-tri-b[aria-pressed="true"]{ background:var(--gold); border-color:var(--gold); color:var(--ink); font-weight:600; }
  .th-tri-b:focus-visible{ outline:2px solid var(--gold); outline-offset:2px; }
  .th-tri-b{ white-space:nowrap; }
  @media (max-width:480px){ .th-tri{ gap:6px; } .th-tri-b{ font-size:.78rem; padding:6px 10px; } }
  .th-nom::after{ content:"▾"; flex:none; font-size:.8em; color:var(--paper-dim); display:inline-block; transition:transform .15s; }
  .th-b[aria-expanded="true"] .th-nom::after{ transform:rotate(180deg); }
  .th-plus{ border-top:1px solid var(--hairline); }
  .th-reste > summary{ cursor:pointer; list-style:none; padding:12px 18px; font-size:.9rem; font-weight:600; color:var(--gold); }
  .th-reste > summary::-webkit-details-marker{ display:none; }
  .th-reste > summary::before{ content:"+"; display:inline-block; width:1.1em; }
  .th-reste[open] > summary::before{ content:"−"; }
  .th-reste > summary:focus-visible{ outline:2px solid var(--gold); outline-offset:-2px; }
  .th-actif{ flex:1 1 100%; display:flex; align-items:center; gap:10px; flex-wrap:wrap; margin:0 0 4px; padding:10px 14px; font-size:.92rem;
    border:1px solid var(--gold); border-radius:10px; background:color-mix(in srgb,var(--gold) 14%,var(--surface)); }
  .th-actif[hidden]{ display:none; }
  .th-actif{ scroll-margin-top:124px; }
  .th-actif-zone{ padding-top:0; }
  .th-on #a-la-une .actu-label, .th-on #a-la-semaine .actu-label{ display:none; }
  .actu-themes[hidden]{ display:none !important; }
  @media (max-width:720px){ .th-actif{ scroll-margin-top:16px; } }
  .th-actif button{ margin-left:auto; min-height:32px; border-color:var(--gold); }
  .th-actif.flash{ animation:thflash 1.2s ease-out; }
  @keyframes thflash{ from{ background:color-mix(in srgb,var(--gold) 38%,var(--surface)); } to{ background:color-mix(in srgb,var(--gold) 14%,var(--surface)); } }
  @media (prefers-reduced-motion:reduce){ .th-actif.flash{ animation:none; } }
  .th-note{ color:var(--paper-dim); font-size:.82rem; margin:10px 4px 0; }
  .th-actif strong{ color:var(--gold); }
  .th-actif button{ appearance:none; background:none; border:1px solid var(--hairline); border-radius:999px; color:var(--paper); font:inherit; font-size:.8rem; padding:3px 12px; cursor:pointer; }
  @media (max-width:720px){
    .th-entete{ display:none; }
    .th-b{ grid-template-columns:minmax(0,1fr) 96px; grid-template-areas:"nom tend" "barre spark"; gap:8px 12px; padding:12px 16px; }
    .th-nom{ grid-area:nom; } .th-tend{ grid-area:tend; } .th-barre{ grid-area:barre; } .th-sp{ grid-area:spark; width:96px; height:28px; }
    .th-voir, .th-dossier{ width:100%; justify-content:center; }
    .th-reste > summary{ padding:12px 16px; }
  }
"""


# ------------------------------------------------------------------ accueil : barres cliquables

NB_ACCUEIL = 6            # lignes montrées sur l'accueil
MAX_ACCUEIL = 8           # on garde les ex æquo jusqu'à ce nombre, sinon on coupe avant l'égalité
MIN_ACCUEIL = 3           # en dessous, pas de bloc : mieux vaut ne rien montrer qu'un graphique maigre
MIN_TENDANCE = 5          # pas de flèche de tendance pour un thème de moins de 5 actualités (trop fragile)
START_ACCUEIL, END_ACCUEIL = "<!-- themes:start -->", "<!-- themes:end -->"
TENDANCES_ACCUEIL = {"monte": ("↑ en hausse", "hausse"), "baisse": ("↓ en baisse", "baisse"), "stable": ("→ stable", "stable")}


def lignes_accueil(analyse: dict) -> list[dict]:
    """Thèmes de l'accueil : les plus présents d'abord. Les ex æquo à la coupe sont tous gardés (jusqu'à MAX_ACCUEIL), sinon retirés."""
    th = sorted(analyse["themes"], key=lambda x: (-poids(x, analyse), -x["n"], x["libelle"]))
    if len(th) <= NB_ACCUEIL:
        return th
    seuil = poids(th[NB_ACCUEIL - 1], analyse)
    egaux = [t for t in th if poids(t, analyse) >= seuil]
    if len(egaux) <= MAX_ACCUEIL:
        return egaux
    return [t for t in th if poids(t, analyse) > seuil] or th[:NB_ACCUEIL]


def _jour_court(iso: str) -> str:
    d = dt.date.fromisoformat(iso)
    mois = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
    return f"{d.day}\u00a0{mois[d.month - 1]}" if d.day > 1 else f"1er\u00a0{mois[d.month - 1]}"


def bloc_accueil(analyse: dict | None) -> str:
    """Bloc « Les thèmes du moment » de l'accueil : une ligne cliquable par thème (barre = nombre d'actualités), ou "" si la matière manque."""
    if not analyse:
        return ""
    th = lignes_accueil(analyse)
    if len(th) < MIN_ACCUEIL:
        return ""
    po = analyse.get("poids_ok")
    mx = max(poids(t, analyse) for t in th) or 1
    jours = analyse["jours"]
    lis = []
    for t in th:
        lib = t["libelle"]
        tend = TENDANCES_ACCUEIL.get(t["tendance"]) if analyse["suffisant"] and t["n"] >= MIN_TENDANCE else None
        mot = f" ; {tend[0][2:]}" if tend else ""
        reprise = f", reprises par {t['m']} médias" if po else ""
        etiquette = f"{lib}, {t['n']} actualité{'s' if t['n'] > 1 else ''}{reprise} en {len(jours)} jours{mot} : voir ces actualités"
        lis.append(
            f'<li><a class="thh-l" href="actualite.html?theme={slug(lib)}" aria-label="{e(etiquette)}">'
            f'<span class="thh-nom">{e(lib)}<small class="thh-sub">{_actus(t["n"])}</small></span>'
            + (f'<span class="thh-tend {tend[1]}">{tend[0]}</span>' if tend else '<span class="thh-tend"></span>')
            + f'<span class="thh-barre" aria-hidden="true"><i style="width:{poids(t, analyse) / mx * 100:.0f}%"></i></span>'
            f'<span class="thh-n">{(str(t["m"]) + chr(160) + "médias") if po else t["n"]}</span></a></li>')
    plus = len(analyse["themes"]) - len(th)
    suite = f'<a class="thh-suite" href="actualite.html#themes">et {plus} autre{"s" if plus > 1 else ""} thème{"s" if plus > 1 else ""} →</a>' if plus > 0 else ""
    return (f'{START_ACCUEIL}\n<section class="th-home" id="themes-accueil" aria-labelledby="t-thh"><div class="wrap">\n'
            f'<div class="thh-entete"><h2 class="section-label" id="t-thh">Les thèmes du moment<span class="thh-sous"> · {len(jours)} derniers jours</span></h2>'
            '<a class="thh-tout" href="actualite.html#themes">Tout voir →</a></div>\n'
            '<p class="thh-intro">Les actualités qui reviennent le plus dans la presse. Touchez un thème pour les voir.</p>\n'
            f'<ol class="thh-liste">{"".join(lis)}</ol>\n{suite}'
            f'<p class="thh-note">{"Barre : nombre de médias qui reprennent le thème (chaque actualité en regroupe plusieurs articles)" if po else "Barre : nombre d\'actualités du thème"}, du {_jour_court(jours[0])} au {_jour_court(jours[-1])}.</p>\n'
            f'</div></section>\n{END_ACCUEIL}')


CSS_ACCUEIL = """
  /* ---- Accueil : « Les thèmes du moment », barres cliquables ---- */
  #themes-accueil{ scroll-margin-top:124px; }
  section.th-home{ padding:30px 0 12px; border-top:1px solid var(--hairline); }
  .thh-entete{ display:flex; align-items:baseline; justify-content:space-between; gap:12px; margin:0 0 6px; }
  .th-home .section-label{ color:var(--gold); margin:0; font-size:.72rem; }
  .thh-sous{ color:var(--paper-dim); font-weight:400; }
  .thh-tout, .thh-suite{ white-space:nowrap; font-family:"JetBrains Mono",monospace; font-size:.68rem; letter-spacing:.06em; text-transform:uppercase; color:var(--paper-dim); text-decoration:none; }
  .thh-tout:hover, .thh-suite:hover{ color:var(--gold); }
  .thh-suite{ display:inline-block; margin:10px 0 0; }
  .thh-intro{ margin:0 0 12px; color:var(--paper-dim); font-size:.95rem; }
  .thh-liste{ list-style:none; margin:0; padding:0; }
  .thh-liste li{ border-bottom:1px solid var(--hairline); }
  .thh-liste li:first-child{ border-top:1px solid var(--hairline); }
  .thh-l{ display:grid; grid-template-columns:260px minmax(0,1fr) 78px 104px; column-gap:16px; align-items:center; min-height:48px; padding:6px 4px; color:inherit; text-decoration:none; }
  .thh-l:hover, .thh-l:focus-visible{ background:var(--surface); outline:none; }
  .thh-l:focus-visible{ box-shadow:inset 0 0 0 2px var(--gold); }
  .thh-nom{ grid-column:1; grid-row:1; font-family:"Fraunces",Georgia,serif; font-weight:600; font-size:1.02rem; line-height:1.25; }
  .thh-barre{ grid-column:2; grid-row:1; height:12px; border-radius:99px; background:var(--surface); overflow:hidden; }
  .thh-barre i{ display:block; height:100%; border-radius:99px; background:color-mix(in srgb,var(--gold) 55%,var(--surface)); }
  .thh-l:hover .thh-barre i{ background:var(--gold); }
  .thh-sub{ display:block; font:400 .74rem "Inter",system-ui,sans-serif; color:var(--paper-dim); margin-top:1px; }
  .thh-n{ grid-column:3; grid-row:1; text-align:right; white-space:nowrap; font-family:"JetBrains Mono",monospace; font-size:.86rem; font-weight:700; }
  .thh-tend{ grid-column:4; grid-row:1; text-align:right; font-family:"JetBrains Mono",monospace; font-size:.74rem; color:var(--paper-dim); white-space:nowrap; }
  .thh-tend.hausse{ color:var(--gold); font-weight:700; }
  .thh-note{ margin:12px 0 0; color:var(--paper-dim); font-size:.8rem; }
  @media (max-width:720px){
    #themes-accueil{ scroll-margin-top:16px; }
    .thh-entete{ flex-wrap:wrap; }
    .thh-l{ grid-template-columns:minmax(0,1fr) auto; row-gap:6px; padding:10px 2px 12px; }
    .thh-nom{ grid-column:1; grid-row:1; } .thh-tend{ grid-column:2; grid-row:1; }
    .thh-barre{ grid-column:1; grid-row:2; } .thh-n{ grid-column:2; grid-row:2; }
  }
"""
