"""Scholarly search for the research loop (plan S6, section 6.2): official, free APIs only, no keys, no scraping.

- OpenAlex works search (papers with abstracts), arXiv's Atom API (preprints; one request per 3 s by its terms),
  Crossref works (DOIs and metadata). General web search (decision O4) is not configured.
- Only the app-built query leaves the machine (no email, no identifiers). Results are URLs, titles and snippets
  only: they are never evidence. Pages are always fetched by the app's own SSRF-safe fetcher and extracted in the
  sandbox before anything is cited.
- One request per call, no retries, no redirects, bounded response size and time. Failures are fixed codes.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
import threading
import time
from urllib.parse import quote

from ..contracts import SafeError

PROVIDERS = ("openalex", "arxiv", "crossref")
MAX_BYTES = 2 * 1024 * 1024
TIMEOUT = 20.0
USER_AGENT = "Chitragupta/0.1 (private research assistant; single user)"
ARXIV_GAP = 3.1                          # arXiv terms: at most one request every 3 seconds
_arxiv_lock = threading.Lock()
_arxiv_last = [0.0]


@dataclass(frozen=True)
class Result:
    provider: str
    url: str
    title: str
    snippet: str
    year: int | None = None


def _clip(text, limit) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def query_text(query: str) -> str:
    """A search query: plain words only, bounded (the provider sees nothing else)."""
    words = re.findall(r"[\w.+#-]+", query or "", re.UNICODE)
    text = " ".join(words)[:200].strip()
    if not text:
        raise SafeError("invalid_request")
    return text


class Search:
    """Bounded HTTP access to the three providers (tests pass a mock transport)."""

    def __init__(self, transport=None):
        import httpx
        self._httpx = httpx
        self._client = httpx.Client(transport=transport or httpx.HTTPTransport(retries=0, trust_env=False),
                                    timeout=httpx.Timeout(TIMEOUT, connect=10.0), follow_redirects=False,
                                    trust_env=False, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity"})

    def close(self):
        self._client.close()

    def _get(self, url: str) -> bytes:
        httpx = self._httpx
        try:
            with self._client.stream("GET", url) as response:
                if response.status_code in (401, 403):
                    raise SafeError("search_refused")
                if response.status_code == 429:
                    raise SafeError("search_rate_limited")
                if response.status_code != 200:
                    raise SafeError("search_failed")
                body = b""
                for chunk in response.iter_bytes():
                    body += chunk
                    if len(body) > MAX_BYTES:
                        raise SafeError("search_failed")
                return body
        except httpx.HTTPError:
            raise SafeError("search_unreachable") from None

    def run(self, provider: str, query: str, limit: int = 5) -> list[Result]:
        text = query_text(query)
        limit = max(1, min(int(limit), 8))
        if provider == "openalex":
            return self.openalex(text, limit)
        if provider == "arxiv":
            return self.arxiv(text, limit)
        if provider == "crossref":
            return self.crossref(text, limit)
        raise SafeError("invalid_request")

    def openalex(self, text: str, limit: int) -> list[Result]:
        import json
        url = (f"https://api.openalex.org/works?search={quote(text)}&per-page={limit}"
               "&select=id,doi,display_name,publication_year,primary_location,open_access,abstract_inverted_index")
        try:
            data = json.loads(self._get(url))
            works = data["results"]
        except (ValueError, KeyError, TypeError):
            raise SafeError("search_failed") from None
        out = []
        for work in works if isinstance(works, list) else []:
            if not isinstance(work, dict):
                continue
            location = work.get("primary_location") or {}
            access = work.get("open_access") or {}
            link = access.get("oa_url") or location.get("landing_page_url") or work.get("doi")
            if not isinstance(link, str) or not link.startswith("https://"):
                continue
            out.append(Result("openalex", link, _clip(work.get("display_name"), 300),
                              _clip(_abstract(work.get("abstract_inverted_index")), 600),
                              work.get("publication_year") if isinstance(work.get("publication_year"), int) else None))
        return out

    def arxiv(self, text: str, limit: int) -> list[Result]:
        import xml.etree.ElementTree as ET
        with _arxiv_lock:                                    # their terms: one request per 3 seconds
            wait = _arxiv_last[0] + ARXIV_GAP - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            _arxiv_last[0] = time.monotonic()
            body = self._get(f"https://export.arxiv.org/api/query?search_query=all:{quote(text)}"
                             f"&start=0&max_results={limit}")
        ns = {"a": "http://www.w3.org/2005/Atom"}
        try:
            root = ET.fromstring(body)
        except ET.ParseError:
            raise SafeError("search_failed") from None
        out = []
        for entry in root.findall("a:entry", ns):
            link = (entry.findtext("a:id", default="", namespaces=ns) or "").strip().replace("http://", "https://", 1)
            if not link.startswith("https://arxiv.org/abs/"):
                continue
            year = (entry.findtext("a:published", default="", namespaces=ns) or "")[:4]
            out.append(Result("arxiv", link, _clip(entry.findtext("a:title", default="", namespaces=ns), 300),
                              _clip(entry.findtext("a:summary", default="", namespaces=ns), 600),
                              int(year) if year.isdigit() else None))
        return out

    def crossref(self, text: str, limit: int) -> list[Result]:
        import json
        url = f"https://api.crossref.org/works?query={quote(text)}&rows={limit}&select=DOI,title,URL,abstract,published"
        try:
            items = json.loads(self._get(url))["message"]["items"]
        except (ValueError, KeyError, TypeError):
            raise SafeError("search_failed") from None
        out = []
        for item in items if isinstance(items, list) else []:
            if not isinstance(item, dict):
                continue
            link = item.get("URL")
            if not isinstance(link, str) or not link.startswith(("https://", "http://dx.doi.org/", "http://doi.org/")):
                continue
            link = "https://doi.org/" + link.split("doi.org/", 1)[1] if "doi.org/" in link else link
            title = item.get("title")
            year = ((item.get("published") or {}).get("date-parts") or [[None]])[0][0]
            out.append(Result("crossref", link, _clip(title[0] if isinstance(title, list) and title else title, 300),
                              _clip(re.sub(r"<[^>]{0,200}>", " ", str(item.get("abstract") or "")), 600),
                              year if isinstance(year, int) else None))
        return out


def _abstract(index) -> str:
    """OpenAlex abstracts arrive as an inverted index (word → positions)."""
    if not isinstance(index, dict):
        return ""
    words: dict[int, str] = {}
    for word, positions in index.items():
        if isinstance(word, str) and isinstance(positions, list):
            for position in positions[:200]:
                if isinstance(position, int) and 0 <= position < 2000:
                    words[position] = word
    return " ".join(words[k] for k in sorted(words))
