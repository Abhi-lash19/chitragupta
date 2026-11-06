"""Search for the research loop (plan S6 section 6.2; D-78 step 2): official APIs only, no scraping.

- Scholarly, free and keyless: OpenAlex works search (papers with abstracts), arXiv's Atom API (preprints; one
  request per 3 s by its terms), Crossref works (DOIs and metadata).
- General web: Tavily Search (D-78, free tier only). Its key lives in its own Git-ignored file
  ``.env.chitragupta-tavily-local`` (only ``TAVILY_API_KEY=tvly-...``), mounted read-only as a Docker secret; it is
  loaded into a ``Secret`` here, sent only to api.tavily.com and never logged, stored, returned or shown. A local
  counter (``web_search_usage``) stops searches at the free-tier budget: there is no paid fallback.
- Only the app-built query leaves the machine: a few plain keywords (no notes, no library text, no identifiers).
  Results are URLs, titles and snippets only: they are never evidence. Pages are always fetched by the app's own
  SSRF-safe fetcher and extracted in the sandbox before anything is cited.
- One request per call, no retries, no redirects, bounded response size and time. Failures are fixed codes.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import stat
import threading
import time
from urllib.parse import quote, urlsplit

from ..config_paths import REPO_ROOT, configured
from ..contracts import SafeError

PROVIDERS = ("openalex", "arxiv", "crossref", "tavily")
SCHOLARLY = ("openalex", "arxiv", "crossref")
TAVILY_URL = "https://api.tavily.com/search"
TAVILY_ENV_VARIABLE = "CHITRAGUPTA_TAVILY_ENV_FILE"
TAVILY_KEY = "TAVILY_API_KEY"
_TAVILY_KEY_FORMAT = re.compile(r"tvly-[A-Za-z0-9_-]{8,200}")
MAX_ENV_BYTES = 4096
# The free tier gives 1,000 basic searches a month; stay well inside it and never reach a paid plan.
WEB_DAY_CAP = 40
WEB_MONTH_CAP = 800
WEB_QUERY_CHARS = 120
WEB_QUERY_WORDS = 8                # Tavily "basic" is tuned for short, focused lookups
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


_LEADING = frozenset("what how why when which who whom where whether is are was were does do did should can could "
                     "would will shall may might must the a an".split())


def web_phrase(text: str) -> str:
    """A short search phrase for Tavily's basic search: leading question words dropped, at most 8 words.
    Live check 2026-11-06 (8 searches): long questions and keyword lists drifted to one word ("standard",
    "exponential"); short phrases found relevant pages; only the 2-credit advanced depth handled long questions."""
    words = text.replace("?", " ").split()
    while len(words) > 3 and words[0].casefold().strip(",") in _LEADING:
        words = words[1:]
    return " ".join(words[:WEB_QUERY_WORDS])[:WEB_QUERY_CHARS].strip(" ,;:")


def _same_page(link: str, title: str | None) -> tuple[str, str]:
    """One key per page: the site (last two host labels) and its title; the URL itself when there is no title."""
    host = (urlsplit(link).hostname or "").casefold()
    site = ".".join(host.split(".")[-2:])
    return (site, " ".join((title or "").casefold().split()) or link)


def tavily_env() -> Path:
    return configured(TAVILY_ENV_VARIABLE, REPO_ROOT / ".env.chitragupta-tavily-local")


def load_tavily_key(path: Path | None = None):
    """``TAVILY_API_KEY`` from its own key file; any other line is refused. Fixed codes only, never the value."""
    from ..learning.providers import Secret
    path = path or tavily_env()
    try:
        info = path.lstat()
    except FileNotFoundError:
        raise SafeError("web_search_not_configured") from None
    except OSError:
        raise SafeError("web_search_key_invalid") from None
    if (not stat.S_ISREG(info.st_mode) or path.is_symlink() or info.st_size > MAX_ENV_BYTES
            or getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)):
        raise SafeError("web_search_key_invalid")
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeError):
        raise SafeError("web_search_key_invalid") from None
    value = None
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, raw = line.partition("=")
        key, raw = key.strip(), raw.strip()
        if not sep or key != TAVILY_KEY or value is not None:
            raise SafeError("web_search_key_invalid")
        if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "\"'":
            raw = raw[1:-1]
        value = raw
    if not value:
        raise SafeError("web_search_not_configured")
    if not _TAVILY_KEY_FORMAT.fullmatch(value):
        raise SafeError("web_search_key_invalid")
    return Secret(value)


def web_search_issue(path: Path | None = None) -> str | None:
    """None when a well-formed Tavily key is configured, else the fixed reason (nothing is sent)."""
    try:
        load_tavily_key(path)
    except SafeError as error:
        return error.code
    return None


def _usage(repo, provider, at):
    day, month = at.strftime("%Y-%m-%d"), at.strftime("%Y-%m")
    return repo._batch([("SELECT coalesce(sum(CASE WHEN day=? THEN requests END),0), coalesce(sum(requests),0) "
                         "FROM web_search_usage WHERE provider=? AND substr(day,1,7)=?", (day, provider, month))])[0][0]


def reserve_web_search(repo, provider: str = "tavily", *, at: datetime | None = None) -> bool:
    """Count one web search before it is sent (inside the caller's transaction). False at the day or month cap:
    the search is not sent. A request that fails still counts, so the cap is never exceeded."""
    at = at or datetime.now(timezone.utc)
    today, month = _usage(repo, provider, at)
    if today >= WEB_DAY_CAP or month >= WEB_MONTH_CAP:
        return False
    repo._batch([("INSERT INTO web_search_usage VALUES (?,?,1) ON CONFLICT(provider, day) "
                  "DO UPDATE SET requests=requests+1", (provider, at.strftime("%Y-%m-%d")))])
    return True


def web_search_usage(repo, provider: str = "tavily", *, at: datetime | None = None) -> dict:
    today, month = _usage(repo, provider, at or datetime.now(timezone.utc))
    return {"today": today, "month": month, "day_cap": WEB_DAY_CAP, "month_cap": WEB_MONTH_CAP}


class Search:
    """Bounded HTTP access to the providers (tests pass a mock transport). ``tavily``: the loaded key, or None
    when web search is not configured (a Tavily search is then refused without contacting anyone)."""

    def __init__(self, transport=None, tavily=None):
        import httpx
        self._httpx = httpx
        self._tavily = tavily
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
        if provider == "tavily":
            return self.tavily(text, limit)
        raise SafeError("invalid_request")

    def tavily(self, text: str, limit: int) -> list[Result]:
        """One basic Tavily search: titles, URLs and short snippets only (no answer, raw content or images)."""
        if self._tavily is None:
            raise SafeError("web_search_not_configured")
        httpx = self._httpx
        query = web_phrase(text)
        body = {"query": query, "search_depth": "basic", "topic": "general", "max_results": limit,
                "include_answer": False, "include_raw_content": False, "include_images": False}
        try:
            with self._client.stream("POST", TAVILY_URL, json=body,
                                     headers={"Authorization": "Bearer " + self._tavily.reveal(),
                                              "Content-Type": "application/json"}) as response:
                if response.status_code in (401, 403):
                    raise SafeError("search_refused")
                if response.status_code == 429:
                    raise SafeError("search_rate_limited")
                if response.status_code in (402, 432, 433):
                    raise SafeError("web_search_quota_exhausted")      # free credits used up: never paid
                if response.status_code != 200:
                    raise SafeError("search_failed")
                raw = b""
                for chunk in response.iter_bytes():
                    raw += chunk
                    if len(raw) > MAX_BYTES:
                        raise SafeError("search_failed")
        except httpx.HTTPError:
            raise SafeError("search_unreachable") from None
        try:
            results = json.loads(raw)["results"]
        except (ValueError, KeyError, TypeError):
            raise SafeError("search_failed") from None
        out, seen = [], set()
        for item in results if isinstance(results, list) else []:
            if not isinstance(item, dict):
                continue
            link = item.get("url")
            if not isinstance(link, str) or not link.startswith("https://") or len(link) > 2048:
                continue
            title = _clip(item.get("title"), 300)
            same = _same_page(link, title)
            if same in seen:            # ?printable=, ?oldid=, mobile copies of one page (live check 2026-11-06)
                continue
            seen.add(same)
            out.append(Result("tavily", link, title, _clip(item.get("content"), 600)))
        return out[:limit]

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
