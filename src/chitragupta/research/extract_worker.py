"""Isolated page extraction worker (runs inside the AppContainer or the Linux seccomp sandbox, never in the app).

Input: one JSON header line {"content_type", "charset"} then the raw body bytes. Output: one JSON line
{"title", "text", "truncated", "skipped", "extractor", "extractor_version"}. Page text is untrusted data: no URL
is resolved or fetched, nothing is executed, and markup is only read for text and block boundaries.

- HTML: readability-lxml finds the main content (S0: every citation quote kept, least boilerplate). The
  standard-library parser is the fallback when readability is unavailable, fails, returns nothing or returns
  much less than the page's own text (lxml gives up on deeply nested, hostile markup), and for plain text.
- PDF: pypdf, bounded by pages and time (the sandbox's CPU limit is the hard stop).

Third-party modules are imported, and exercised once on invented input, when this module loads: the sandbox
loads it before arming, so nothing new is imported or listed after the filter is installed.
"""
from html.parser import HTMLParser
import io
import json
import re
import sys
import time

MAX_TEXT = 200_000
SKIP = {"script", "style", "noscript", "template", "svg", "math", "iframe", "object", "embed", "canvas"}
# Elements HTML allows inside <head>. Any other start tag, or non-whitespace text, ends the head implicitly:
# authors may omit </head> (generated W3C/WHATWG specifications do), and parsers then continue in the body.
HEAD_CONTENT = {"title", "base", "link", "meta", "style", "script", "noscript", "template"}
BLOCK = {"p", "div", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "table", "section",
         "article", "header", "footer", "blockquote", "pre", "hr", "dd", "dt", "main", "aside", "nav", "figure"}
VOID = {"br", "hr", "img", "input", "meta", "link", "area", "base", "col", "embed", "source", "track", "wbr"}

STDLIB = ("chitragupta-stdlib-html", "2")              # 2: <head> ends implicitly
READABILITY = ("chitragupta-readability", "1+readability-lxml-0.9")
PDF = ("chitragupta-pypdf", "1+pypdf-6.21.4")
# readability's main text is used unless it is empty or "much shorter" than the whole page's text.
MIN_SHARE = 0.15
MIN_CHARS = 200
MAX_PDF_PAGES = 60
PDF_SECONDS = 12.0          # stop reading further pages after this; the sandbox's 20 s CPU limit is the hard stop

try:                        # absent outside the sandbox image: HTML falls back to the stdlib parser, PDFs fail
    import lxml.html
    import pypdf
    from readability import Document
except ImportError:         # pragma: no cover - depends on the environment
    Document = pypdf = None


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.title, self.skipping, self.in_title, self.skipped = [], [], 0, False, 0
        self.in_head, self.head_seen = False, False

    def handle_starttag(self, tag, attrs):
        if tag == "head":
            if not self.head_seen:                      # a later stray <head> is ignored, as browsers do
                self.in_head = self.head_seen = True
                self.skipped += 1
            return
        if self.in_head and tag not in HEAD_CONTENT and not self.skipping:
            self.in_head = False                        # body content: the head has ended without </head>
        if tag == "title":
            self.in_title = True
        elif tag in SKIP and tag not in VOID:
            self.skipping += 1
            self.skipped += 1
        elif tag in BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag == "head":
            self.in_head = False
        elif tag == "title":
            self.in_title = False
        elif tag in SKIP and self.skipping:
            self.skipping -= 1
        elif tag in BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if self.in_title:
            self.title.append(data)
        elif not self.skipping:
            if self.in_head and data.strip():
                self.in_head = False                    # text cannot be in the head: the body has begun
            if not self.in_head:
                self.parts.append(data)


def _tidy(text: str) -> str:
    lines = [" ".join(line.split()) for line in text.splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def _decode(body: bytes, charset: str | None) -> str:
    try:
        return body.decode(charset or "utf-8", errors="replace")
    except LookupError:
        return body.decode("utf-8", errors="replace")


def _parse(markup: str) -> _Text:
    parser = _Text()
    parser.feed(markup)
    parser.close()
    return parser


def _result(title: str, text: str, skipped: int, extractor: tuple[str, str], truncated: bool = False) -> dict:
    return {"title": title[:300], "text": text[:MAX_TEXT], "truncated": truncated or len(text) > MAX_TEXT,
            "skipped": skipped, "extractor": extractor[0], "extractor_version": extractor[1]}


def stdlib(body: bytes, content_type: str, charset: str | None) -> dict:
    """The standard-library extractor: every tag outside the dropped elements contributes its text."""
    text, title, skipped = _decode(body, charset), "", 0
    if content_type == "text/html":
        parser = _parse(text)
        text, title, skipped = "".join(parser.parts), " ".join("".join(parser.title).split()), parser.skipped
    return _result(title, _tidy(text), skipped, STDLIB)


def main_content(markup: str) -> str:
    """readability's main-content HTML, rendered to text by the same block-aware parser ("" on any failure)."""
    if Document is None:
        return ""
    try:
        summary = Document(markup).summary(html_partial=True)
    except Exception:                    # lxml/readability refuse hostile or odd markup: use the fallback
        return ""
    return _tidy("".join(_parse(summary).parts)) if summary.strip() else ""


def html(body: bytes, charset: str | None) -> dict:
    whole = stdlib(body, "text/html", charset)
    main = main_content(_decode(body, charset))
    if not main or len(main) < MIN_SHARE * len(whole["text"]) or (len(main) < MIN_CHARS <= len(whole["text"]) / 2):
        return whole
    return _result(whole["title"], main, whole["skipped"], READABILITY)


def pdf(body: bytes, clock=time.monotonic) -> dict:
    if pypdf is None:
        raise RuntimeError("pdf_unavailable")
    reader = pypdf.PdfReader(io.BytesIO(body), strict=False)
    if reader.is_encrypted:
        raise RuntimeError("pdf_encrypted")
    started, parts, truncated = clock(), [], False
    for number, page in enumerate(reader.pages):
        if number >= MAX_PDF_PAGES or clock() - started > PDF_SECONDS:
            truncated = True
            break
        parts.append(page.extract_text() or "")
    try:
        title = reader.metadata.title if reader.metadata else None
    except Exception:                    # malformed metadata is not worth failing the page for
        title = None
    title = " ".join(title.split()) if isinstance(title, str) else ""
    return _result(title, _tidy("\n\n".join(parts)), 0, PDF, truncated)


def extract(body: bytes, content_type: str, charset: str | None) -> dict:
    if content_type == "application/pdf":
        return pdf(body)
    if content_type == "text/html":
        return html(body, charset)
    return stdlib(body, content_type, charset)


def invented_pdf(text: str) -> bytes:
    """A minimal one-page PDF with one line of text (warm-up and tests only)."""
    stream = f"BT /F1 18 Tf 72 720 Td ({text}) Tj ET".encode("latin-1")
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
               b"/Resources << /Font << /F1 5 0 R >> >> >>",
               b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for number, part in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + part + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


def warm_up():
    """Exercise every code path once on invented input, so lazy imports and data loads happen now."""
    page = ("<html><head><title>Warm-up</title></head><body><nav>Home</nav><article><h1>Invented</h1>"
            + "<p>An invented paragraph about calm caches and small limits.</p>" * 8 + "</article></body></html>")
    html(page.encode(), "utf-8")
    if pypdf is not None:
        pdf(invented_pdf("Invented warm-up text"))


def main():
    header = json.loads(sys.stdin.buffer.readline(1024))
    body = sys.stdin.buffer.read()
    result = extract(body, str(header["content_type"]), header.get("charset"))
    sys.stdout.buffer.write((json.dumps(result, ensure_ascii=False) + "\n").encode("utf-8"))


if __name__ == "__main__":
    main()
