#!/usr/bin/env python3
"""Lecture ponctuelle : fréquentation des pages anglaises (/en/) et françaises, d'après GoatCounter (affichage seul, rien n'est écrit)."""
import os
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import update_reads_json as u  # noqa: E402

hits = u.fetch_hits(os.environ["GOATCOUNTER_TOKEN"])["hits"]
today = date.today()
limites = {"7 jours": today - timedelta(days=7), "30 jours": today - timedelta(days=30), "depuis le début": date(2026, 7, 29)}
tot = {k: {"en": 0, "fr": 0} for k in limites}
par_page = defaultdict(int)
for h in hits:
    chemin = h.get("path", "")
    langue = "en" if chemin.startswith("/en/") else "fr"
    for s in h.get("stats", []):
        jour = date.fromisoformat(s["day"])
        n = s.get("daily", 0)
        for k, debut in limites.items():
            if jour >= debut:
                tot[k][langue] += n
        if langue == "en" and jour >= limites["30 jours"]:
            par_page[chemin] += n
print("LECTURES (pages vues) par langue")
for k, v in tot.items():
    t = v["en"] + v["fr"]
    print(f"  {k:16s} anglais {v['en']:5d}   français {v['fr']:5d}   part anglaise {100 * v['en'] / t if t else 0:.0f} %")
print("PAGES ANGLAISES LES PLUS LUES (30 jours)")
for p, n in sorted(par_page.items(), key=lambda kv: -kv[1])[:10]:
    print(f"  {n:4d}  {p}")
