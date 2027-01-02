#!/usr/bin/env python3
"""Nos vidéos sur le site : celle du soir à côté d'« On rembobine » et du quiz, et le film du dimanche en tête de Monde & Culture
(propriétaire, 31 décembre 2026). Une copie légère remplace la précédente : le site n'en garde qu'une de chaque. Les pages sont remises à jour.

Usage : python3 scripts/social/video_site.py <dossier contenant reel.mp4 et reel.json>"""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "edition"))
import build_html  # noqa: E402

DOSSIER, FICHE = ROOT / "assets" / "video", ROOT / "data" / "video.json"
BLOC = re.compile(r'<div class="home-jeux">.*?</div>', re.S)


def poser(pages=("index.html", "actualite.html")) -> None:
    for nom in pages:
        f = ROOT / nom
        avant = f.read_text(encoding="utf-8")
        apres = BLOC.sub(lambda m: build_html.jeux(), avant)
        if apres != avant:
            f.write_text(apres, encoding="utf-8")


def main(dossier: Path) -> int:
    fiche = json.loads((dossier / "reel.json").read_text(encoding="utf-8"))
    film = str(fiche.get("id") or "").startswith("film-")
    if fiche.get("id") and not film:         # une vidéo à part (vœux…) : la place est réservée à l'actualité du soir
        print("Vidéo à part : le site garde la dernière vidéo du soir.")
        return 0
    source, nom = dossier / "reel.mp4", "film" if film else "derniere"
    duree = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(source)], check=True, capture_output=True, text=True).stdout)
    DOSSIER.mkdir(parents=True, exist_ok=True)
    ff = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(source)]
    subprocess.run(ff + ["-vf", "scale=600:-2,fps=30", "-c:v", "libx264", "-preset", "slow", "-crf", "29", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k",
                         "-movflags", "+faststart", str(DOSSIER / f"{nom}.mp4")], check=True)
    subprocess.run(ff + ["-ss", "11.4" if film else "8", "-frames:v", "1", "-vf", "scale=600:-2", "-q:v", "5", str(DOSSIER / f"{nom}.jpg")], check=True)
    credits = re.search(r"^Photos\s*: (.+)$", fiche["texte"], re.M)
    note = {"jour": fiche["jour"], "duree": round(duree), "credits": credits[1] if credits else ""}
    if film:
        import culture
        note["jour"] = min(note["jour"], build_html.dates_texte.aujourdhui().isoformat())          # confié la veille : il se lit tout de suite sur le site, sans trou
        culture.FILM.write_text(json.dumps(note | {"fichier": nom, "titre": fiche.get("titre") or ""}, ensure_ascii=False) + "\n", encoding="utf-8")
        culture.ecrire(json.loads(culture.a.HISTORIQUE.read_text(encoding="utf-8")))
    else:
        note["nouvelles"] = fiche.get("nouvelles") or []          # le prochain Reel n'y revient pas
        FICHE.write_text(json.dumps(note, ensure_ascii=False) + "\n", encoding="utf-8")
        poser()
    print(f"Vidéo du {fiche['jour']} sur le site : {(DOSSIER / f'{nom}.mp4').stat().st_size / 1e6:.1f} Mo, {round(duree)} secondes.")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
