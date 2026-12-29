"""Essai : les titres de dix nouvelles écrits par Claude Haiku, sur le forfait, dans le vrai circuit de relecture. N'écrit rien sur le site."""
import json, os, re, sys, time, datetime as dt
sys.path.insert(0, "scripts/edition")
import actualite as a, relecture_claude as rc, relecture_edition as dossier
from generate_daily_edition import lire_json_du_modele as lire_json
F = json.load(open("essai-titres/fiches.json"))
debut = rc.fenetres(rc.claude("Réponds seulement : OK", "haiku", "--tools", "", delai=120))
ok, _ = dossier.peut_relire(*debut, dt.datetime.now(dossier.PARIS))
if not ok:
    raise SystemExit("::error::FORFAIT A PRESERVER : essai non fait")
N = []
def haiku(prompt):
    t = time.time()
    ev = rc.claude(prompt, "haiku", "--tools", "", "--system-prompt", "Tu réponds uniquement par l'objet JSON demandé.", delai=300)
    fin = next(e for e in reversed(ev) if e.get("type") == "result"); u = fin["usage"]
    N.append((sum(u.get(k) or 0 for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")), u["output_tokens"], round(time.time() - t)))
    haiku.fin = rc.fenetres(ev)
    return lire_json(fin["result"])
controle = a._appel_modele(a.MODELE_VERIF, os.environ["OPENROUTER_API_KEY"])
d = F["donnees"]; a.relire_titres(d, haiku, controle, haiku)
fiches = d["jours"][d["genere_le"]]
print("RESULTAT " + json.dumps([{"id": f["id"], "note": f.get("note"), "sans_fait": f.get("sans_fait"), "a_revoir": f.get("titre_a_revoir"), "avant": F["avant"][f["id"]], "haiku": {c: f.get(c) for c in ("titre_fr", "titre_court", "en_clair")}} for f in fiches], ensure_ascii=False))
p = lambda i: None if haiku.fin[i] is None or debut[i] is None else round(haiku.fin[i] - debut[i], 2)
print("APPELS", N, "POINTS (semaine, cinq heures)", p(0), p(1))
