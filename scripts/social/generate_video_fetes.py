#!/usr/bin/env python3
"""Le nouveau site puis la carte de fêtes en vidéo verticale, avec « Vive le vent » (James Pierpont, 1857, domaine public) joué par ce programme façon boîte à musique :
aucun enregistrement, donc aucun droit à payer. Usage : python3 scripts/social/generate_video_fetes.py <adresse du site local> <dossier de sortie>"""
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

FREQ, TEMPS, DEBUT, DUREE = 44100, .5, .5, 35.5          # 120 à la noire
# (note, durée en temps) : le refrain en entier
DEBUT_AIR = [("E5", 1), ("E5", 1), ("E5", 2), ("E5", 1), ("E5", 1), ("E5", 2), ("E5", 1), ("G5", 1), ("C5", 1.5), ("D5", .5), ("E5", 4),
             ("F5", 1), ("F5", 1), ("F5", 1.5), ("F5", .5), ("F5", 1), ("E5", 1), ("E5", 1), ("E5", .5), ("E5", .5)]
AIR = DEBUT_AIR + [("E5", 1), ("D5", 1), ("D5", 1), ("E5", 1), ("D5", 2), ("G5", 2)] + DEBUT_AIR + [("G5", 1), ("G5", 1), ("F5", 1), ("D5", 1), ("C5", 4)]
DO, FA, SOL, RE = ("C3", "E4", "G4"), ("F3", "A4", "C5"), ("G3", "D4", "B4"), ("D3", "F4", "A4")
ACCORDS = [DO, DO, DO, DO, FA, DO, RE, SOL, DO, DO, DO, DO, FA, DO, SOL, DO]
DEMI_TONS = {"C": -9, "D": -7, "E": -5, "F": -4, "G": -2, "A": 0, "B": 2}
hauteur = lambda n: 440 * 2 ** ((DEMI_TONS[n[0]] + 12 * (int(n[1]) - 4)) / 12)


def lame(f: float, force: float, duree: float = 2.6, doux: bool = False) -> np.ndarray:
    """Une lame de boîte à musique : la note, et des harmoniques aigus qui s'éteignent vite."""
    t = np.arange(int(duree * FREQ)) / FREQ
    partiels = [(1, 1, 1.5), (2, .22, 2.6), (3, .1, 4)] if doux else [(1, 1, 1.9), (2.003, .3, 3.2), (3.01, .14, 5), (5.42, .16, 11), (8.9, .05, 20)]
    s = sum(a * np.sin(2 * np.pi * f * r * t) * np.exp(-d * t) for r, a, d in partiels if f * r < 16000)
    return force * s * np.minimum(1, t / (.008 if doux else .0015)) * np.minimum(1, (duree - t) / .1)


def grelots(rng, force: float) -> np.ndarray:
    t = np.arange(int(.2 * FREQ)) / FREQ
    s = sum(np.sin(2 * np.pi * f * t + rng.uniform(0, 6)) for f in rng.uniform(4800, 10500, 14)) / 14
    return force * s * np.exp(-26 * t) * np.minimum(1, t / .002)


def musique(sortie: Path) -> None:
    rng, n = np.random.default_rng(3), int(DUREE * FREQ)
    piste = np.zeros((2, n + 4 * FREQ))

    def poser(son, quand, gauche=.5):
        i = int(quand * FREQ)
        piste[0, i:i + len(son)] += son * np.sqrt(1 - gauche)
        piste[1, i:i + len(son)] += son * np.sqrt(gauche)

    t = DEBUT
    for note, d in AIR:
        poser(lame(hauteur(note) * 2, .5), t + rng.uniform(0, .006), .55)
        poser(lame(hauteur(note), .26, doux=True), t, .45)
        t += d * TEMPS
    for m, (basse, a, b) in enumerate(ACCORDS):
        for k, note in enumerate((basse, a, b, a) if m < len(ACCORDS) - 1 else (basse, a, b, "C5")):
            poser(lame(hauteur(note), .3 if k == 0 else .17, 2.4, doux=True), DEBUT + (4 * m + k) * TEMPS, .3 + .13 * k)
        for k in range(8 if m < len(ACCORDS) - 1 else 1):
            poser(grelots(rng, .3 if k % 2 == 0 else .16), DEBUT + (4 * m + k / 2) * TEMPS, .62)
    for k, note in enumerate(("C6", "E6", "G6", "C7")):          # un dernier scintillement
        poser(lame(hauteur(note), .2), DEBUT + 62.2 * TEMPS + k * .12, .3 + .13 * k)
    # une petite salle autour : écho diffus, différent à gauche et à droite
    r = np.arange(int(1.5 * FREQ)) / FREQ
    for c in range(2):
        salle = rng.normal(0, 1, len(r)) * np.exp(-4.2 * r)
        salle = np.convolve(salle, np.ones(6) / 6, "same")
        taille = 1 << (piste.shape[1] + len(r)).bit_length()
        echo = np.fft.irfft(np.fft.rfft(piste[c], taille) * np.fft.rfft(salle / np.sqrt((salle ** 2).sum()), taille), taille)[:piste.shape[1]]
        piste[c] += .3 * echo
    piste = piste[:, :n] * np.clip((n - np.arange(n)) / (1.2 * FREQ), 0, 1)
    piste *= .82 / np.abs(piste).max()
    with wave.open(str(sortie), "wb") as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(FREQ)
        w.writeframes((piste.T * 32767).astype("<i2").tobytes())


PHOTOS = r"""
const {chromium}=require('playwright'),fs=require('fs');const [,,site,dossier,total]=process.argv;(async()=>{const b=await chromium.launch();
await Promise.all([0,1,2,3].map(async k=>{const p=await b.newPage({viewport:{width:1080,height:1920}});await p.route('**/ecrans/*',r=>r.fulfill({path:dossier+'/../ecrans/'+r.request().url().split('/').pop()}));await p.goto(site+'/assets/social/annonce/video-de-fetes.html');await p.waitForFunction('window.PRET',null,{timeout:60000});
for(let i=k;i<+total;i+=4){const u=await p.evaluate(t=>{dessiner(t);return cv.toDataURL('image/jpeg',.94)},i/30);fs.writeFileSync(`${dossier}/${String(i).padStart(4,'0')}.jpg`,Buffer.from(u.split(',')[1],'base64'))}}));await b.close()})();
"""

if __name__ == "__main__":
    site, sortie = sys.argv[1], Path(sys.argv[2])
    images = sortie / "images"
    images.mkdir(parents=True, exist_ok=True)
    (sortie / "ecrans").mkdir(exist_ok=True)
    subprocess.run(["node", Path(__file__).with_name("generate_annonce_design.js"), site, sortie / "ecrans", "video"], check=True)
    musique(sortie / "musique.wav")
    (sortie / "photos.js").write_text(PHOTOS, encoding="utf-8")
    subprocess.run(["node", sortie / "photos.js", site, images, str(int(DUREE * 30))], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "30", "-i", images / "%04d.jpg", "-i", sortie / "musique.wav", "-c:v", "libx264", "-preset", "medium", "-crf", "23",
                    "-pix_fmt", "yuv420p", "-af", "loudnorm=I=-16:TP=-1.5", "-ar", "44100", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", sortie / "reel.mp4"], check=True)
