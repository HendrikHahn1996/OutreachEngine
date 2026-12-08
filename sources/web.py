"""Website-Abruf: Startseite plus bis zu drei inhaltlich relevante Unterseiten.

Bewusst einfach: keine JavaScript-Ausführung, kein Crawling über die Domain hinaus.
Seiten, die nur per JavaScript Inhalte laden, liefern hier wenig Text – für die Demo
vorher testen und Ergebnisse zwischenspeichern.
"""

from __future__ import annotations

import hashlib
import json
import re
import warnings
from pathlib import Path
from urllib.parse import urljoin, urlparse

import httpx

# trafilatura zieht urllib3 nach, das ohne PySocks eine harmlose Warnung ausgibt
warnings.filterwarnings("ignore", message="SOCKS support in urllib3")
import trafilatura  # noqa: E402

from core.models import Source

CACHE_DIR = Path(__file__).resolve().parent.parent / "cache" / "web"
USER_AGENT ="Mozilla/5.0 (compatible; OutreachEngine/0.1; demo project)"
MAX_SUBPAGES = 3
# Obergrenze pro Seite, damit der Prompt auch für lokale Modelle handhabbar bleibt.
# Wird eine Seite gekürzt, ist das an `Source.truncated` sichtbar.
MAX_CHARS_PER_PAGE = 12_000

# Unterseiten, die typischerweise belastbare Fakten enthalten (Reihenfolge = Priorität)
SUBPAGE_KEYWORDS = [
    "ueber-uns", "uber-uns", "about", "unternehmen", "company",
    "news", "presse", "press", "blog", "aktuelles",
    "karriere", "career", "jobs",
    "produkt", "product", "loesung", "solution", "leistungen", "services",
]
# Rechtstexte und Technikseiten enthalten keine verwertbaren Fakten
EXCLUDE_KEYWORDS = ["impressum", "imprint", "datenschutz", "privacy", "agb", "cookie", "login", "kontakt"]


class FetchError(RuntimeError):
    pass


def _get(client: httpx.Client, url: str) -> str:
    resp = client.get(url)
    resp.raise_for_status()
    if "html" not in resp.headers.get("content-type", ""):
        raise FetchError(f"Keine HTML-Seite: {url}")
    return resp.text


def _extract(html: str, url: str) -> tuple[str, str]:
    text = trafilatura.extract(html, url=url, include_comments=False, include_tables=True) or ""
    meta = trafilatura.extract_metadata(html)
    title = (meta.title if meta and meta.title else urlparse(url).path) or url
    return title.strip(), text.strip()


def _find_subpages(html: str, base_url: str) -> list[str]:
    host = urlparse(base_url).netloc
    links: dict[str, int] = {}
    for href in re.findall(r'href=["\']([^"\'#]+)', html, flags=re.I):
        url = urljoin(base_url, href).split("?")[0].rstrip("/")
        parsed = urlparse(url)
        if parsed.netloc != host or parsed.scheme not in ("http", "https"):
            continue
        if re.search(r"\.(pdf|jpg|jpeg|png|svg|zip|css|js)$", parsed.path, re.I):
            continue
        segments = [s for s in parsed.path.lower().split("/") if s]
        if any(seg.startswith(ex) for seg in segments for ex in EXCLUDE_KEYWORDS):
            continue
        for rank, kw in enumerate(SUBPAGE_KEYWORDS):
            # Segment-Anfang statt Teilstring: sonst passt "press" auf "impressum"
            if any(seg.startswith(kw) for seg in segments):
                links[url] = min(rank, links.get(url, rank))
                break
    # Kurze Pfade zuerst (/about statt /about/team/max-mustermann)
    ordered = sorted(links, key=lambda u: (links[u], urlparse(u).path.count("/"), len(u)))
    return ordered[:MAX_SUBPAGES]


def _to_source(index: int, url: str, title: str, text: str) -> Source:
    truncated = len(text) > MAX_CHARS_PER_PAGE
    return Source(
        id=f"Q{index}", url=url, title=title, text=text[:MAX_CHARS_PER_PAGE], truncated=truncated
    )


def _cache_path(url: str) -> Path:
    return CACHE_DIR / (hashlib.sha1(url.encode()).hexdigest()[:16] + ".json")


def fetch_site(url: str, start_index: int = 1, use_cache: bool = True) -> list[Source]:
    """Ruft die Website ab. Mit use_cache wird ein früherer Abruf aus cache/web/ verwendet –
    so läuft die Demo ohne Netz und mit identischen Quellen."""
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    path = _cache_path(url)
    if use_cache and path.exists():
        cached = [Source.model_validate(s) for s in json.loads(path.read_text(encoding="utf-8"))]
        return [s.model_copy(update={"id": f"Q{start_index + i}"}) for i, s in enumerate(cached)]

    sources = _fetch(url, start_index)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps([s.model_dump() for s in sources], ensure_ascii=False, indent=1), encoding="utf-8")
    return sources


def _fetch(url: str, start_index: int) -> list[Source]:
    sources: list[Source] = []
    with httpx.Client(headers={"User-Agent": USER_AGENT}, follow_redirects=True, timeout=20) as client:
        try:
            home_html = _get(client, url)
        except (httpx.HTTPError, FetchError) as e:
            raise FetchError(f"Startseite nicht abrufbar ({url}): {e}") from e

        title, text = _extract(home_html, url)
        if text:
            sources.append(_to_source(start_index, url, title, text))

        for sub in _find_subpages(home_html, url):
            try:
                sub_title, sub_text = _extract(_get(client, sub), sub)
            except (httpx.HTTPError, FetchError):
                continue  # einzelne Unterseite darf fehlen
            if len(sub_text) > 200:
                sources.append(_to_source(start_index + len(sources), sub, sub_title, sub_text))

    if not sources:
        raise FetchError(f"Kein lesbarer Text auf {url} gefunden (evtl. reine JavaScript-Seite).")
    return sources
