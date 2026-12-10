#!/usr/bin/env python3
"""Climat des nouvelles : un score de 0 à 100 tiré des actualités du jour (prudence ↔ appétit pour le risque).

Principe : les faits deviennent des nouvelles, les nouvelles sont lues par les investisseurs, qui achètent ou vendent.
On lit donc les nouvelles du jour et on mesure leur ton, pondéré par le nombre de médias qui les reprennent.
Ce n'est PAS une lecture des cours : c'est le climat qui peut les influencer. Indicateur d'information, jamais un conseil d'investissement.

Pour chaque fiche, le modèle donne deux nombres :
  effet  : -2 tension grave (guerre, krach, sanctions majeures) … 0 neutre … +2 forte bonne nouvelle (accord de paix, baisse des taux) ;
  portee : 0 sans lien avec les marchés (fait divers, culture) · 1 lien possible · 2 lien direct (banque centrale, énergie, commerce, guerre).
Score = 50 + 25 × moyenne des effets, pondérée par (médias qui reprennent la fiche × portée). Sous 40 : prudence ; au-dessus de 60 : appétit.
Le jugement de chaque fiche est gardé dans la fiche (`climat`) : il n'est demandé qu'une fois. L'historique est dans data/climat.json.
"""
from __future__ import annotations

import html
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FICHIER = ROOT / "data" / "climat.json"
LOT = 20
JOURS_GARDES = 90
MIN_FICHES = 5            # moins de fiches concernées : pas de score (trop fragile)
SEUIL_PRUDENCE, SEUIL_APPETIT = 40, 60
PLAFOND_MEDIAS = 25

AVERTISSEMENT = "Lecture des nouvelles du jour, pas des cours. Indicateur d'information, pas un conseil d'investissement."


def e(x) -> str:
    return html.escape(str(x), quote=True)


def etiquette(score: int) -> str:
    if score < SEUIL_PRUDENCE:
        return "Prudence"
    if score > SEUIL_APPETIT:
        return "Appétit pour le risque"
    return "Neutre"


def sens(score: int) -> str:
    """Nom courant de la lecture : risk off / neutre / risk on."""
    return {"Prudence": "risk off", "Neutre": "neutre", "Appétit pour le risque": "risk on"}[etiquette(score)]


def prompt(lot: list[dict]) -> str:
    lignes = "\n".join(f"{i}. {(it.get('titre_fr') or it['titre'])[:140]} — {(it.get('en_clair') or '')[:240]}" for i, it in enumerate(lot, 1))
    return ("Tu lis des actualités du jour pour mesurer leur climat pour les marchés financiers.\n"
            "Pour chaque numéro, donne :\n"
            "- effet : entier de -2 à 2. -2 tension grave (guerre qui s'étend, krach, sanctions majeures, crise bancaire) ; -1 tension ; 0 neutre ou ambigu ; "
            "+1 apaisement ou bonne nouvelle économique ; +2 forte bonne nouvelle (accord de paix, baisse des taux, reprise nette).\n"
            "- portee : 0 aucun lien avec les marchés (fait divers, culture, sport) ; 1 lien possible ; 2 lien direct (banque centrale, énergie, commerce, "
            "guerre, grandes entreprises, matières premières, monnaies).\n"
            "- facteur : l'idée en 4 mots au plus, sans nom de personne.\n"
            "Ne juge que ce que dit le texte. Au moindre doute : effet 0.\n\n"
            f"{lignes}\n\n"
            'Réponds uniquement par un JSON : {"fiches":[{"n":1,"effet":0,"portee":1,"facteur":"…"}]}')


def _borne(v, bas: int, haut: int):
    try:
        v = int(round(float(v)))
    except (TypeError, ValueError):
        return None
    return max(bas, min(haut, v))


def juger(fiches: list[dict], appel=None, journal=print) -> int:
    """Demande au modèle le jugement des fiches qui n'en ont pas encore. Renvoie le nombre de fiches jugées ; ne lève jamais."""
    a_faire = [it for it in fiches if not it.get("climat")]
    if not a_faire:
        return 0
    if appel is None:
        cle = os.environ.get("OPENROUTER_API_KEY")
        if not cle:
            return 0
        try:
            import actualite as a
            appel = a._appel_modele(a.MODELE, cle)        # modèle de rédaction par défaut du dépôt (DeepSeek), voir docs/modeles-openrouter.md
        except Exception as err:        # noqa: BLE001
            journal(f"Climat des nouvelles ignoré ({type(err).__name__})")
            return 0
    jugees = 0
    for debut in range(0, len(a_faire), LOT):
        lot = a_faire[debut:debut + LOT]
        rep = None
        for essai in (1, 2):
            try:
                rep = appel(prompt(lot))
                break
            except Exception as err:        # noqa: BLE001 — jamais bloquant
                if essai == 2:
                    journal(f"Climat : lot ignoré ({type(err).__name__}: {str(err)[:80]})")
        for r in (rep or {}).get("fiches", []) if isinstance(rep, dict) else []:
            try:
                it = lot[int(r["n"]) - 1]
            except (KeyError, ValueError, TypeError, IndexError):
                continue
            effet, portee = _borne(r.get("effet"), -2, 2), _borne(r.get("portee"), 0, 2)
            if effet is None or portee is None:
                continue
            it["climat"] = {"effet": effet, "portee": portee, "facteur": str(r.get("facteur") or "")[:60]}
            jugees += 1
    return jugees


def calculer(fiches: list[dict]) -> dict | None:
    """Score du jour à partir des fiches jugées ; None quand il y a trop peu de fiches liées aux marchés."""
    pesees = []
    for it in fiches:
        c = it.get("climat")
        if not c or it.get("incoherent") or it.get("doublon_de") or not c.get("portee"):
            continue
        poids = min(len(it.get("medias") or []), PLAFOND_MEDIAS) * c["portee"]
        if poids > 0:
            pesees.append((it, c, poids))
    if len(pesees) < MIN_FICHES:
        return None
    moyenne = sum(c["effet"] * p for _, c, p in pesees) / sum(p for _, _, p in pesees)
    score = max(0, min(100, round(50 + 25 * moyenne)))
    pesees.sort(key=lambda x: -abs(x[1]["effet"]) * x[2])
    facteurs = [{"id": it["id"], "titre": it.get("titre_fr") or it["titre"], "effet": c["effet"], "facteur": c.get("facteur", "")}
                for it, c, _ in pesees if c["effet"] != 0][:3]
    return {"score": score, "etiquette": etiquette(score), "nb": len(pesees), "facteurs": facteurs}


def charger(chemin: Path | None = None) -> dict:
    try:
        d = json.loads((chemin or FICHIER).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) and isinstance(d.get("jours"), dict) else {"version": 1, "jours": {}}
    except (OSError, ValueError):
        return {"version": 1, "jours": {}}


def mettre_a_jour(donnees: dict, appel=None, journal=print, ecrire: bool = True, chemin: Path | None = None) -> dict | None:
    """Juge les fiches du jour, calcule le score, l'ajoute à l'historique (data/climat.json). Ne lève jamais."""
    try:
        jour = donnees["genere_le"]
        fiches = [it for it in donnees["jours"].get(jour, []) if not it.get("incoherent") and not it.get("doublon_de")]
        n = juger(fiches, appel=appel, journal=journal)
        res = calculer(fiches)
        histo = charger(chemin)
        if res is None:
            journal(f"Climat des nouvelles : trop peu de sujets liés aux marchés ({n} jugés)")
            return None
        veille = [j for j in sorted(histo["jours"]) if j < jour]
        res["variation"] = res["score"] - histo["jours"][veille[-1]]["score"] if veille else None
        histo["jours"][jour] = res
        histo["jours"] = {j: histo["jours"][j] for j in sorted(histo["jours"])[-JOURS_GARDES:]}
        if ecrire:
            (chemin or FICHIER).write_text(json.dumps(histo, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        journal(f"Climat des nouvelles : {res['score']}/100 — {res['etiquette']} ({res['nb']} sujets liés aux marchés, {n} jugés)")
        return res
    except Exception as err:        # noqa: BLE001 — jamais bloquant
        journal(f"Climat des nouvelles ignoré : {type(err).__name__}: {err}")
        return None


def dernier(histo: dict | None = None) -> tuple[str, dict] | None:
    histo = histo if histo is not None else charger()
    if not histo["jours"]:
        return None
    j = sorted(histo["jours"])[-1]
    return j, histo["jours"][j]


def bloc_html(histo: dict | None = None) -> str:
    """Bloc de la page Actualité : jauge, sens, trois facteurs, avertissement. Vide s'il n'y a pas de score."""
    d = dernier(histo)
    if not d:
        return ""
    _, r = d
    s = r["score"]
    var = r.get("variation")
    texte_var = "" if var in (None, 0) else f' · {"+" if var > 0 else "−"}{abs(var)} depuis la veille'
    fac = "".join(
        f'<li class="cl-f"><span class="cl-s {"cl-bas" if f["effet"] < 0 else "cl-haut"}" aria-hidden="true">{"▼" if f["effet"] < 0 else "▲"}</span>'
        f'<a href="#n-{e(f["id"])}">{e(f["titre"])}</a></li>' for f in r.get("facteurs", []))
    return ('<section class="actu-bloc cl-bloc" id="climat" aria-labelledby="t-cl"><div class="wrap">'
            '<h2 class="actu-label" id="t-cl">Le climat des nouvelles<span class="actu-fen"> · aujourd\'hui</span></h2>'
            '<div class="cl-carte">'
            f'<div class="cl-tete"><span class="cl-note"><b>{s}</b><span>/100</span></span>'
            f'<span class="cl-sens"><strong>{e(r["etiquette"])}</strong> <span class="cl-ro">({e(sens(s))})</span>{e(texte_var)}</span></div>'
            f'<div class="cl-jauge" role="img" aria-label="Score {s} sur 100 : {e(r["etiquette"])}"><span class="cl-zone cl-z1"></span><span class="cl-zone cl-z2"></span>'
            f'<span class="cl-zone cl-z3"></span><span class="cl-repere" style="left:{s}%"></span></div>'
            '<div class="cl-echelle"><span>Prudence</span><span>Neutre</span><span>Appétit</span></div>'
            + (f'<p class="cl-q">Ce qui pèse le plus</p><ul class="cl-liste">{fac}</ul>' if fac else "")
            + f'<p class="cl-avert">{e(AVERTISSEMENT)} Calculé à partir de {r["nb"]} sujets liés aux marchés.</p>'
            '</div></div></section>')


def ligne_accueil(histo: dict | None = None) -> str:
    """Ligne de l'encadré « L'actualité » de l'accueil, ou ""."""
    d = dernier(histo)
    if not d:
        return ""
    _, r = d
    return (f'<a class="ach-climat" href="actualite.html#climat"><span class="ach-cl-l">Climat des nouvelles</span> '
            f'<strong>{e(r["etiquette"])}</strong> <span class="ach-cl-n">{r["score"]}/100</span></a>')


CSS = """  /* ---- Climat des nouvelles ---- */
  .cl-carte{ background:var(--surface); border:1px solid var(--line,rgba(255,255,255,.08)); border-radius:14px; padding:18px 20px 16px; max-width:760px; }
  .cl-tete{ display:flex; align-items:baseline; gap:14px; flex-wrap:wrap; }
  .cl-note b{ font-family:"Fraunces",Georgia,serif; font-size:2.4rem; font-weight:600; line-height:1; color:var(--paper); }
  .cl-note span{ font-family:"JetBrains Mono",monospace; font-size:.8rem; color:var(--paper-dim); margin-left:3px; }
  .cl-sens{ color:var(--paper); font-size:1rem; }
  .cl-ro{ color:var(--paper-dim); }
  .cl-jauge{ position:relative; display:flex; height:10px; margin:14px 0 6px; border-radius:6px; overflow:hidden; }
  .cl-zone{ display:block; height:100%; }
  .cl-z1{ width:40%; background:color-mix(in srgb,var(--paper-dim) 35%,var(--surface-2)); }
  .cl-z2{ width:20%; background:color-mix(in srgb,var(--paper-dim) 18%,var(--surface-2)); }
  .cl-z3{ width:40%; background:color-mix(in srgb,var(--gold) 42%,var(--surface-2)); }
  .cl-repere{ position:absolute; top:-3px; bottom:-3px; width:4px; margin-left:-2px; background:var(--paper); border-radius:2px; box-shadow:0 0 0 2px var(--surface); }
  .cl-echelle{ display:flex; justify-content:space-between; font-family:"JetBrains Mono",monospace; font-size:.62rem; letter-spacing:.06em; text-transform:uppercase; color:var(--paper-dim); }
  .cl-q{ font-family:"JetBrains Mono",monospace; font-size:.66rem; letter-spacing:.08em; text-transform:uppercase; color:var(--gold); margin:16px 0 6px; }
  .cl-liste{ list-style:none; margin:0; padding:0; display:grid; gap:6px; }
  .cl-f{ display:flex; gap:8px; align-items:baseline; }
  .cl-f a{ color:var(--paper); text-decoration:none; }
  .cl-f a:hover{ color:var(--gold); }
  .cl-s{ font-size:.7rem; color:var(--paper-dim); flex:none; }
  .cl-avert{ margin:14px 0 0; font-size:.78rem; color:var(--paper-dim); line-height:1.45; }
  @media (max-width:520px){ .cl-carte{ padding:16px 14px 14px; } .cl-note b{ font-size:2rem; } }
"""
