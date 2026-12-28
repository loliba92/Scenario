#!/usr/bin/env python3
"""Présentation « journal » des pages de suivi (suivi/*.html), même cadre que le reste du site.

Une page encore à l'ancien style est convertie : en-tête, menu, pied de page et feuille de style communs
(scripts/edition/page_journal.py), même texte, même graphique, mêmes versions. Une page déjà convertie
reçoit seulement le script à jour : il écrit la date de mise à jour, met la version la plus récente en
premier et remplace « V0, V1… » par les dates. Rien à retoucher à la main quand une version est ajoutée
par `scripts/detection/generate_suivi_update.py`, dont ce script ne modifie aucune balise.

Usage :
    python3 scripts/seo/align_suivi_design.py          # applique à suivi/*.html
    python3 scripts/seo/align_suivi_design.py --check  # code 1 si une page n'est pas à jour
"""
import argparse
import html
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SUIVI_DIR = ROOT / "suivi"
sys.path.insert(0, str(ROOT / "scripts" / "edition"))
import page_journal  # noqa: E402

JS_START, JS_END = "<!-- suivi-statut:js:start -->", "<!-- suivi-statut:js:end -->"
EMOJI = re.compile("[\U0001F000-\U0001FAFF\u23E9-\u23FA\u2600-\u27BF\u2B00-\u2BFF][\uFE0F\u200D]*\\s*")

JS = f"""{JS_START}
<script>
  (function(){{
    function txt(n){{ return n ? n.textContent.replace(/\\s+/g, ' ').trim() : ''; }}
    function tous(sel, f){{ Array.prototype.forEach.call(document.querySelectorAll(sel), f); }}
    var versions = Array.prototype.slice.call(document.querySelectorAll('.version'));
    if(!versions.length) return;
    var n = versions.length - 1;
    var origine = txt(versions[0].querySelector('.version-date')), derniere = txt(versions[n].querySelector('.version-date'));

    var meta = document.getElementById('suivi-meta');
    if(meta) meta.textContent = n ? 'Mis à jour le ' + derniere : 'Première analyse, le ' + origine;

    // « 92% » devient « 92 % », « (vs. 75% en V2) » devient « 75 % avant ».
    tous('.evo-current, .mini-scenario-pct', function(e){{ e.textContent = txt(e).replace(/\\s*%/, '\\u00a0%'); }});
    tous('.evo-prev', function(e){{
      var m = txt(e).match(/\\d+/);
      if(m) e.textContent = m[0] + '\\u00a0% avant';
    }});
    tous('.version-tag', function(e){{ e.textContent = txt(e).replace(/^V\\d+\\s*—\\s*/, ''); }});
    tous('.is-update .conclusion-label', function(e){{ e.textContent = 'En clair'; }});

    // La version la plus récente se lit en premier.
    var liste = versions[0].parentNode;
    versions.slice().reverse().forEach(function(v){{ liste.appendChild(v); }});

    // Graphique : des dates au lieu de « V0, V1 », et des pourcentages qui ne se chevauchent pas.
    var svg = document.getElementById('evo-svg'), bloc = document.querySelector('section.evolution');
    if(!svg || !svg.children.length){{ if(bloc) bloc.hidden = true; return; }}
    svg.setAttribute('viewBox', '0 0 650 210');
    var points = (typeof evoData !== 'undefined' && evoData) || [];
    var bas = svg.querySelectorAll('.evo-axis-label[text-anchor="middle"]');
    var etroit = window.matchMedia('(max-width: 799px)').matches;
    Array.prototype.forEach.call(bas, function(l, i){{
      if(points[i] && points[i].date) l.textContent = points[i].date;
      if(i === 0) l.setAttribute('text-anchor', 'start');
      // Téléphone : la première et la dernière date suffisent, les autres se toucheraient.
      if(etroit && i > 0 && i < bas.length - 1) l.textContent = '';
    }});
    var labels = Array.prototype.slice.call(svg.querySelectorAll('.evo-pct-label'));
    var ecart = (parseFloat(getComputedStyle(labels[0] || svg).fontSize) || 15) * 1.15;
    function y(l){{ return parseFloat(l.getAttribute('y')); }}
    labels.forEach(function(l){{ l.textContent = l.textContent.replace(/\\s*%/, '\\u00a0%'); }});
    labels.sort(function(a, b){{ return y(a) - y(b); }});
    for(var i = 1; i < labels.length; i++) if(y(labels[i]) - y(labels[i - 1]) < ecart) labels[i].setAttribute('y', y(labels[i - 1]) + ecart);
    var trop = labels.length ? y(labels[labels.length - 1]) - 182 : 0;
    if(trop > 0) labels.forEach(function(l){{ l.setAttribute('y', y(l) - trop); }});
  }})();
</script>
{JS_END}
"""


def _un(motif: str, texte: str, defaut: str | None = None) -> str:
    m = re.search(motif, texte, re.S)
    if m:
        return m.group(1).strip()
    if defaut is None:
        raise ValueError(f"introuvable : {motif}")
    return defaut


def nettoyer(versions: str) -> str:
    """Ni émojis ni flèches dans les versions, un signe plus ou moins pour les ouvrir."""
    versions = EMOJI.sub("", versions).replace(" ↗</a>", "</a>")
    return re.sub(r'Détails <span class="version-toggle-icon"[^>]*>.*?</span>',
                  '<span class="fl-ch" aria-hidden="true"></span><span class="sr">Lire cette mise à jour</span>', versions)


def convertir(text: str) -> str:
    """L'ancienne page, dans le cadre « journal » ; le texte des versions ne change pas."""
    titre = html.unescape(_un(r"<title>(.*?)</title>", text))
    h1 = re.sub(r"(?<=\w)-(?=\w)", "-\u2060", _un(r"<h1>(.*?)</h1>", text))   # « tient-elle » reste entier
    photo = ""
    m = re.search(r'<img class="article-image-photo" src="\.\./([^"]+)" alt="([^"]*)"', text)
    if m:
        legende = _un(r'<figcaption class="article-image-caption">(.*?)</figcaption>', text, "").replace(" ↗", "")
        legende = legende.replace("Photo d'illustration. ", "Photo : ")
        photo = (f'<figure class="suivi-photo"><img src="{m.group(1)}" alt="{m.group(2)}" width="1200" height="675" decoding="async">'
                 f"<figcaption>{legende}</figcaption></figure>")
    lien, date = re.search(r'class="origin-link" href="\.\./([^"]+)">Voir l\'édition d\'origine du (.*?)\s*→?</a>', text).groups()
    versions = _un(r'<section class="timeline"[^>]*>\s*<div class="wrap">(.*?)</div>\s*</section>', text)
    versions = versions.replace('src="../', 'src="').replace('href="../', 'href="')
    contenu = f"""<main class="suivi">
<section class="hero"><div class="wrap{' avec-photo' if photo else ''}">
  <div><h1>{h1}</h1>
  <p class="dek">Notre scénario du {date}, et ce qui a changé depuis.</p>
  <p class="suivi-meta" id="suivi-meta">Suivi d'un sujet</p>
  <a class="suite" href="{lien}">Lire le scénario d'origine</a></div>
  {photo}
</div></section>
<section class="evolution" id="evolution"><div class="wrap">
  <h2>Comment les probabilités ont bougé</h2>
  <svg id="evo-svg" viewBox="0 0 600 210" preserveAspectRatio="xMidYMid meet" role="img" aria-label="Probabilité de chaque scénario au fil des mises à jour"></svg>
  <p class="evo-legend"><span data-kind="favorable">Favorable</span><span data-kind="stable">Stable</span><span data-kind="degrade">Dégradé</span></p>
</div></section>
<section class="timeline">
  <div class="wrap">

    {versions}

  </div>
</section>
</main>"""
    scripts = [s for s in re.findall(r"<script>.*?</script>", text, re.S)
               if "suivi-meta" not in s and ("evoData" in s or "version-toggle" in s)]
    if len(scripts) != 2:
        raise ValueError(f"{len(scripts)} script(s) de page trouvés au lieu de 2")
    page = page_journal.rendre(titre, html.unescape(_un(r'<meta name="description" content="([^"]*)"', text)),
                               _un(r'<link rel="canonical" href="([^"]+)"', text, "https://lesscenarios.fr/suivi/{sujet}.html"), contenu, sous_dossier=True)
    image = _un(r'<meta property="og:image" content="([^"]+)"', text, "")
    if image:
        page = re.sub(r'(<meta property="og:image" content=")[^"]+', lambda m: m.group(1) + image, page, count=1)
    # Les scripts de la page restent tels quels : le générateur des mises à jour y ajoute ses points.
    return page.replace("</body>", "\n".join(scripts) + "\n</body>", 1)


def apply(text: str) -> str:
    if 'class="journal' not in text:
        text = convertir(text)
    text = re.sub(r'<section class="timeline">.*?</section>', lambda m: nettoyer(m.group(0)), text, count=1, flags=re.S)
    text = re.sub(r"[ \t]*" + re.escape(JS_START) + r".*?" + re.escape(JS_END) + r"\n?", "", text, flags=re.S)
    if "</body>" not in text:
        raise ValueError("</body> introuvable")
    return text.replace("</body>", JS + "</body>", 1)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="ne rien écrire ; code 1 si une page n'est pas à jour")
    args = ap.parse_args(argv)
    retard = []
    # _gabarit.html garde ses repères : la page qu'il produit est convertie à sa création.
    for path in sorted(p for p in SUIVI_DIR.glob("*.html") if not p.name.startswith("_")):
        old = path.read_text(encoding="utf-8")
        new = apply(old)
        if new != old:
            retard.append(path.name)
            if not args.check:
                path.write_text(new, encoding="utf-8")
    print(f"{'À mettre à jour' if args.check else 'Mis à jour'} : {len(retard)} page(s)" + (f" — {', '.join(retard)}" if retard else ""))
    return 1 if (args.check and retard) else 0


if __name__ == "__main__":
    sys.exit(main())
