"""Isolated HTML/text extraction worker (standard library only; runs inside the AppContainer).

Input: one JSON header line {"content_type", "charset"} then the raw body bytes. Output: one JSON line
{"title", "text", "truncated", "skipped"}. Scripts, styles and embedded content are dropped; no URL is
resolved or fetched and no markup is interpreted beyond block boundaries. Page text is untrusted data.
"""
from html.parser import HTMLParser
import json
import re
import sys

MAX_TEXT = 200_000
SKIP = {"script", "style", "noscript", "template", "svg", "math", "iframe", "object", "embed", "canvas", "head"}
BLOCK = {"p", "div", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "table", "section",
         "article", "header", "footer", "blockquote", "pre", "hr", "dd", "dt", "main", "aside", "nav", "figure"}
VOID = {"br", "hr", "img", "input", "meta", "link", "area", "base", "col", "embed", "source", "track", "wbr"}


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.title, self.skipping, self.in_title, self.skipped = [], [], 0, False, 0

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self.in_title = True
        elif tag in SKIP and tag not in VOID:
            self.skipping += 1
            self.skipped += 1
        elif tag in BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        elif tag in SKIP and self.skipping:
            self.skipping -= 1
        elif tag in BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if self.in_title:
            self.title.append(data)
        elif not self.skipping:
            self.parts.append(data)


def extract(body: bytes, content_type: str, charset: str | None) -> dict:
    try:
        text = body.decode(charset or "utf-8", errors="replace")
    except LookupError:
        text = body.decode("utf-8", errors="replace")
    title, skipped = "", 0
    if content_type == "text/html":
        parser = _Text()
        parser.feed(text)
        parser.close()
        text, title, skipped = "".join(parser.parts), " ".join("".join(parser.title).split()), parser.skipped
    lines = [" ".join(line.split()) for line in text.splitlines()]
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    return {"title": title[:300], "text": text[:MAX_TEXT], "truncated": len(text) > MAX_TEXT, "skipped": skipped}


def main():
    header = json.loads(sys.stdin.buffer.readline(1024))
    body = sys.stdin.buffer.read()
    result = extract(body, str(header["content_type"]), header.get("charset"))
    sys.stdout.buffer.write((json.dumps(result, ensure_ascii=False) + "\n").encode("utf-8"))


if __name__ == "__main__":
    main()
