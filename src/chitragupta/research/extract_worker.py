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
SKIP = {"script", "style", "noscript", "template", "svg", "math", "iframe", "object", "embed", "canvas"}
# Elements HTML allows inside <head>. Any other start tag, or non-whitespace text, ends the head implicitly:
# authors may omit </head> (generated W3C/WHATWG specifications do), and parsers then continue in the body.
HEAD_CONTENT = {"title", "base", "link", "meta", "style", "script", "noscript", "template"}
BLOCK = {"p", "div", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "table", "section",
         "article", "header", "footer", "blockquote", "pre", "hr", "dd", "dt", "main", "aside", "nav", "figure"}
VOID = {"br", "hr", "img", "input", "meta", "link", "area", "base", "col", "embed", "source", "track", "wbr"}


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
