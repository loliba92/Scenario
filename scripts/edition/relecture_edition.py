#!/usr/bin/env python3
"""Relecture de l'édition de demain par Claude, sur le forfait du propriétaire (sa décision, 28 décembre 2026).

    python3 scripts/edition/relecture_edition.py --forfait 12 28      a-t-on le droit de relire ? (% utilisés : semaine, tranche de 5 heures)
    python3 scripts/edition/relecture_edition.py                      le dossier : le texte, les articles cités, les nouvelles récentes proches

Aucun appel à un modèle. Procédure : docs/relecture-edition.md."""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
PARIS = ZoneInfo("Europe/Paris")
REMISE_A_ZERO = 10                                  # le forfait repart à zéro le lundi à 10 h
PART_PAR_JOUR = 5                                   # % de la semaine laissés au propriétaire pour chaque jour restant (sa décision, 1er janvier 2027)
TRANCHE_MAX = 50                                    # % utilisés de la tranche de cinq heures
VIDES = {"cette", "leurs", "dans", "pour", "avec", "sont", "vont", "elle", "elles", "nouvelle", "fois", "plus", "entre", "après", "avant", "comment", "pourquoi"}


def peut_relire(semaine: float | None, tranche: float | None, quand: dt.datetime) -> tuple[bool, str]:
    """Le forfait sert d'abord au propriétaire. Pourcentage illisible : on ne relit pas."""
    if semaine is None or tranche is None:
        return False, "pourcentage illisible"
    jours = 7 - quand.weekday() if quand.weekday() or quand.hour >= REMISE_A_ZERO else 1      # jusqu'au lundi, aujourd'hui compris
    mini = PART_PAR_JOUR * jours
    reste = 100 - semaine
    if reste < mini:
        return False, f"il reste {reste:.0f} % de la semaine, il en faut {mini}"
    if tranche >= TRANCHE_MAX:
        return False, f"{tranche:.0f} % de la tranche de cinq heures déjà utilisés"
    return True, f"il reste {reste:.0f} % de la semaine (minimum {mini})"


def en_texte(page: str) -> str:
    page = re.sub(r"<(script|style|nav|header|footer)\b.*?</\1>", " ", page, flags=re.S | re.I)
    page = re.sub(r"</(p|h\d|li|div|section|figcaption)>|<br[^>]*>", "\n", page)
    page = html.unescape(re.sub(r"<[^>]+>", " ", page)).replace("\xa0", " ")
    return "\n".join(l for l in (re.sub(r"\s+", " ", x).strip() for x in page.split("\n")) if l)


def edition(contenu: dict, brut: bool = False) -> str:
    """Tout ce qui sera imprimé, champ par champ, avec son adresse dans le fichier (pour corriger au bon endroit)."""
    lignes = []

    def voir(o, chemin):
        if isinstance(o, dict):
            for k, v in o.items():
                if k not in ("meta", "sources_html"):
                    voir(v, f"{chemin}.{k}" if chemin else k)
        elif isinstance(o, list):
            for i, v in enumerate(o):
                voir(v, f"{chemin}[{i}]")
        elif isinstance(o, (str, int, float)) and str(o).strip():
            lignes.append(f"{chemin} = {o if brut else en_texte(str(o))}")
    voir(contenu, "")
    return "\n".join(lignes)


def lire(url: str) -> str | None:
    """Le texte d'un article ; None s'il refuse les robots (on ne contourne pas)."""
    try:
        r = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; ScenarioBot)"})
        with urllib.request.urlopen(r, timeout=20) as f:
            t = en_texte(f.read(3_000_000).decode("utf-8", "replace"))
    except Exception:  # noqa: BLE001 — page absente ou fermée
        return None
    return "\n".join(l for l in t.split("\n") if len(l) > 80)[:7000] or None


def proches(titre: str, donnees: dict, maxi: int = 40) -> list[str]:
    """Les nouvelles récentes sur le même sujet : c'est là que se voit une question dépassée."""
    def mots(t):
        return {m for m in re.findall(r"[\w-]{4,}", t.lower()) if m not in VIDES}
    cles, trouve = mots(titre), []
    for jour in sorted(donnees.get("jours", {}), reverse=True)[:2]:
        for it in donnees["jours"][jour]:
            commun = len(cles & mots(f"{it.get('titre_fr') or ''} {it.get('en_clair') or ''}"))
            if commun and it.get("titre_fr"):
                trouve.append((commun, it.get("recent") or "", f"{it.get('recent') or jour} · {it['titre_fr']} · {it.get('en_clair') or ''}"))
    lignes = [t for _, _, t in sorted(trouve, key=lambda x: x[:2], reverse=True)]
    return list({l.split(' · ')[1]: l for l in reversed(lignes)}.values())[::-1][:maxi]      # un même titre une seule fois


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--brut", action="store_true", help="texte exact des champs, balises comprises")
    ap.add_argument("--date", default=str(dt.datetime.now(PARIS).date() + dt.timedelta(days=1)))
    ap.add_argument("--forfait", nargs=2, metavar=("SEMAINE", "TRANCHE"), type=float)
    a = ap.parse_args(argv)
    if a.forfait:
        oui, raison = peut_relire(*a.forfait, dt.datetime.now(PARIS))
        print("RELIRE" if oui else "NE PAS RELIRE", ":", raison)
        return 0
    contenu = json.loads((ROOT / "editorial-previews" / f"{a.date}.content.json").read_text(encoding="utf-8"))
    brief = json.loads((ROOT / "editorial-briefs" / f"{a.date}.json").read_text(encoding="utf-8"))
    print(f"=== ÉDITION DU {a.date}\n{edition(contenu, a.brut)}")
    actu = ROOT / "data" / "actualite.json"
    if actu.exists():
        print("\n=== NOUVELLES RÉCENTES PROCHES DU SUJET")
        print("\n".join(proches(contenu.get("h1", ""), json.loads(actu.read_text(encoding="utf-8")))) or "aucune")
    maison = [f["affirmation"] for f in brief.get("faits_verifies") or [] if f.get("analyse")]
    if maison:
        print("\n=== ANALYSE DE LA RÉDACTION, déjà vérifiée : ces chiffres sont nos calculs, ne pas les retirer ; vérifier seulement que le texte les redit exactement\n- " + "\n- ".join(maison))
    sources = [s for s in brief.get("sources", []) if s.get("url")]
    with ThreadPoolExecutor(6) as ex:
        for s, t in zip(sources, ex.map(lambda s: lire(s["url"]), sources)):
            print(f"\n=== SOURCE : {s.get('title')}\n{s['url']}\n{t or 'NON LISIBLE : ce fait doit être confirmé par une autre source.'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
