"""L'image d'aperçu (og:image) de la page d'un article. Servait d'abord à la revue de presse (arrêtée le 31 décembre 2026) ; L'actualité, les
réseaux et le contrôle des photos s'en servent. L'image reste chez le média, jamais copiée. Jamais bloquant : un site qui refuse les robots, un
délai dépassé ou une page sans image donnent None ; un logo ou une image par défaut est écarté."""

import html
import re
import urllib.request
from urllib.parse import quote, urljoin

USER_AGENT = "Mozilla/5.0 (compatible; ScenarioBot/1.0; +https://lesscenarios.fr)"
_META = re.compile(r"<meta\b[^>]*>", re.I)
_KEY = re.compile(r"""(?:property|name)\s*=\s*["'](og:image(?::secure_url)?|twitter:image(?::src)?)["']""", re.I)
_CONTENT = re.compile(r"""content\s*=\s*["']([^"']+)["']""", re.I)
_GENERIC = re.compile(r"logo|placeholder|default|trading-news|favicon|sprite", re.I)


def extract_og_image(page_html, base_url):
    """Première image og:image/twitter:image exploitable de la page, ou None."""
    for meta in _META.findall(page_html):
        if not _KEY.search(meta):
            continue
        found = _CONTENT.search(meta)
        if not found:
            continue
        url = urljoin(base_url, html.unescape(found.group(1).strip()))
        if url.startswith("http") and not _GENERIC.search(url):
            return url
    return None


def fetch_og_image(url, timeout=15):
    try:
        req = urllib.request.Request(quote(url, safe=":/?&=%#+~@!,;"), headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            page = resp.read(400000).decode("utf-8", "ignore")
    except Exception as exc:  # noqa: BLE001 — jamais bloquant, quelle que soit la cause
        print(f"[press-images] {url[:70]} : pas d'image ({type(exc).__name__})")
        return None
    return extract_og_image(page, url)
