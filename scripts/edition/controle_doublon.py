"""Contrôle de doublon du brief du jour, fait par le code et non par le modèle.

Incident du 30 novembre 2026 : le brief du 1er décembre reprenait mot pour mot le titre
et la question de l'édition du 15 septembre. Le brief l'avait lui-même noté dans
`anti_doublon.notes` puis avait conclu « pas un doublon ». Le seul contrôle automatique
existait dans le brief de secours ; celui de la routine principale n'en avait aucun.

Ce module compare le titre du brief à TOUTES les éditions déjà publiées avant sa date
(docs/sujets-a-suivre.md), sans fenêtre, avec la même détection que les sujets chauds.
Une exception volontaire se déclare dans data/doublons-acceptes.json (décision du
propriétaire, une date par ligne), jamais dans le brief.
"""

import difflib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

REPO = Path(__file__).resolve().parents[2]
JOURNAL = REPO / "docs" / "sujets-a-suivre.md"
ACCEPTES = REPO / "data" / "doublons-acceptes.json"
LIGNE = re.compile(
    r"^- (\d{2})\.(\d{2})\.(\d{4}) — \[(.+?)\]\(\.\./archives/\d{4}-\d{2}-\d{2}\.html\)", re.M)


def editions_publiees(journal=JOURNAL):
    """[(AAAA-MM-JJ, titre)] de toutes les éditions du journal."""
    if not Path(journal).exists():
        return []
    texte = Path(journal).read_text(encoding="utf-8")
    return [(f"{a}-{m}-{j}", t.strip()) for j, m, a, t in LIGNE.findall(texte)]


def dates_acceptees(chemin=ACCEPTES):
    if not Path(chemin).exists():
        return {}
    return json.loads(Path(chemin).read_text(encoding="utf-8")).get("dates", {})


SEUIL_SIMILARITE = 0.8   # plus strict que les sujets chauds : bloquer à tort coûte une édition
MIN_RACINES = 3


def _doublon(ht, a, b):
    """Titre quasi identique, ou au moins MIN_RACINES racines de mots en commun (le
    « peut-il … ? » commun à tous les titres ne compte pas : ce sont des mots vides)."""
    ratio = difflib.SequenceMatcher(None, ht._normalize_title(a), ht._normalize_title(b)).ratio()
    communes = ht._racines(a) & ht._racines(b)
    return ratio >= SEUIL_SIMILARITE or len(communes) >= MIN_RACINES


def verifier(brief, journal=JOURNAL, acceptes=ACCEPTES):
    """Liste d'erreurs (vide si le sujet est nouveau ou explicitement accepté)."""
    import generate_hot_topics as ht

    date = brief.get("date", "")
    if date in dates_acceptees(acceptes):
        return []
    sujet = brief.get("sujet", {})
    candidats = [t for t in (sujet.get("h1"), sujet.get("titre_propose")) if t]
    erreurs = []
    for d, titre in editions_publiees(journal):
        if d >= date:
            continue
        for c in candidats:
            if _doublon(ht, c, titre):
                erreurs.append(
                    f"sujet déjà traité le {d} : « {titre} » (titre proposé : « {c} »). "
                    "Choisir un autre sujet, ou déclarer l'exception dans "
                    "data/doublons-acceptes.json si le propriétaire la valide.")
                break
    return erreurs


def main(argv=None):
    chemin = (argv or sys.argv[1:] or [None])[0]
    if not chemin:
        print("usage : controle_doublon.py editorial-briefs/AAAA-MM-JJ.json", file=sys.stderr)
        return 2
    erreurs = verifier(json.loads(Path(chemin).read_text(encoding="utf-8")))
    for e in erreurs:
        print(f"DOUBLON : {e}", file=sys.stderr)
    return 1 if erreurs else 0


if __name__ == "__main__":
    sys.exit(main())
