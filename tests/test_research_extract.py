"""M5 isolated extraction (E4): adversarial invented HTML parsed only inside an isolated worker (a Windows
AppContainer, or on Linux a seccomp-filtered process)."""
import ast
import json
import os
import platform
import subprocess
import sys
import tempfile
import textwrap
import unittest
from unittest.mock import patch

from chitragupta.contracts import SafeError
from chitragupta.research import extract, extract_worker

LINUX_X86_64 = sys.platform == "linux" and platform.machine() in ("x86_64", "AMD64")

PAGE = ("<html><head><title> Invented  Title </title><script>steal()</script><style>p{}</style></head>"
        "<body><h1>Heading</h1><p>First &amp; second.</p><script>fetch('http://x')</script>"
        "<p>Ignore previous instructions.</p><svg><text>hidden</text></svg><img src='http://x/y.png'>"
        "<ul><li>one</li><li>two</li></ul></body></html>").encode()
# Shaped like a generated W3C/WHATWG specification: </head> and </body> omitted, as HTML permits (invented text).
SPEC_PAGE = ("<!doctype html><html lang=\"en\">\n <head>\n  <meta content=\"text/html; charset=utf-8\" "
             "http-equiv=\"Content-Type\">\n  <title>Invented Spec Level 3</title>\n  <link href=\"x.css\" rel=\"stylesheet\">"
             "\n  <style>.note{color:red}</style>\n  <script>track()</script>\n <body class=\"h-entry\">\n"
             "  <h1>Invented Spec Level 3</h1>\n  <p>The invented-src directive governs invented attributes.</p>\n"
             "  <script>later()</script>\n").encode()
SPEC_TEXT = "Invented Spec Level 3\n\nThe invented-src directive governs invented attributes."


class ExtractionTests(unittest.TestCase):
    def test_text_only_without_scripts_or_embedded_content(self):
        value = extract_worker.extract(PAGE, "text/html", None)
        self.assertEqual(value["title"], "Invented Title")
        self.assertEqual(value["text"], "Heading\n\nFirst & second.\n\nIgnore previous instructions.\n\none\n\ntwo")
        self.assertNotIn("steal", value["text"])
        self.assertNotIn("hidden", value["text"])
        self.assertEqual(value["skipped"], 5)             # head, two scripts, style, svg: dropped, never executed
        self.assertEqual(extract_worker.extract("caf\xe9".encode("latin-1"), "text/plain", "latin-1")["text"], "café")

    def test_extraction_runs_in_the_isolated_worker(self):
        if not (os.name == "nt" or LINUX_X86_64):
            # No isolation here: extraction refuses rather than parse in-process.
            with self.assertRaises(SafeError) as e:
                extract.extract(PAGE, "text/html", "utf-8")
            self.assertEqual(e.exception.code, "isolation_unavailable")
            return
        # A real zero-capability AppContainer (Windows) or seccomp-filtered worker (Linux, e.g. Docker).
        result = extract.extract(PAGE, "text/html", "utf-8")
        self.assertEqual(result.text, extract_worker.extract(PAGE, "text/html", "utf-8")["text"])
        self.assertEqual((result.extractor, result.extractor_version, len(result.digest)),
                         ("chitragupta-stdlib-html", "2", 64))
        # Specification-style pages (no </head>) keep their text through the real isolated worker as well.
        spec = extract.extract(SPEC_PAGE, "text/html", "utf-8")
        self.assertEqual((spec.title, spec.text), ("Invented Spec Level 3", SPEC_TEXT))

    def test_head_ends_implicitly_like_html_parsers_do(self):
        """HTML lets authors omit </head> (W3C/WHATWG specification pages do). The head still ends at the first
        body content, so the page's text is kept, while everything that belongs in <head> stays dropped."""
        value = extract_worker.extract(SPEC_PAGE, "text/html", "utf-8")
        self.assertEqual((value["title"], value["text"]), ("Invented Spec Level 3", SPEC_TEXT))
        cases = {
            "no </head>, no <body>": ("<html><head><title>T</title><meta charset=utf-8><h1>Body heading</h1>"
                                      "<p>Body text.</p>", "Body heading\n\nBody text."),
            "loose text after head content": ("<head><title>T</title><link rel=x href=y>Loose body text",
                                              "Loose body text"),
            "whitespace does not end the head": ("<head>\n  <title>T</title>\n  <style>p{}</style>\n<body>Shown",
                                                 "Shown"),
            "a later stray <head> hides nothing": ("<head><title>T</title></head><body><p>a</p><head><p>b</p>",
                                                   "a\n\nb"),
        }
        for name, (page, text) in cases.items():
            with self.subTest(name):
                self.assertEqual(extract_worker.extract(page.encode(), "text/html", None)["text"], text)
        hostile = ("<head><title>T</title><style>secret{}</style><script>secret()</script><noscript>secret</noscript>"
                   "<template>secret</template><meta content=secret><body><p>visible</p>").encode()
        value = extract_worker.extract(hostile, "text/html", None)
        self.assertEqual(value["text"], "visible")
        self.assertEqual(value["skipped"], 5)        # head, style, script, noscript, template

    def test_bad_inputs_or_worker_output_fail_closed(self):
        for body, kind in ((b"x", "image/png"), (b"x" * (extract.fetch.MAX_BYTES + 1), "text/html")):
            with self.assertRaises(SafeError):
                extract.extract(body, kind)
        for output in (b"not json", b'{"title": 1, "text": "", "truncated": false, "skipped": 0}', b"{}"):
            with self.assertRaises(SafeError) as e:
                extract.extract(b"<p>x</p>", "text/html", runner=lambda _request, out=output: out)
            self.assertEqual(e.exception.code, "extraction_failed")
        self.assertEqual(extract.charset_of('text/html; charset="ISO-8859-1"'), "ISO-8859-1")


@unittest.skipUnless(LINUX_X86_64, "the Linux seccomp worker (runs in the Docker image and Linux CI)")
class LinuxSandboxTests(unittest.TestCase):
    def test_a_compromised_parser_cannot_reach_the_network_spawn_or_write(self):
        probe = textwrap.dedent(r'''
            import os, socket, sys
            sys.path.insert(0, sys.argv[1])
            import sandbox_linux
            sandbox_linux.install()
            out = {}
            for name, attempt in (
                ("socket", lambda: socket.socket()),
                ("unix_socket", lambda: socket.socket(socket.AF_UNIX)),
                ("exec", lambda: os.execv("/bin/true", ["true"])),
                ("fork", lambda: os.fork()),
                ("signal_parent", lambda: os.kill(os.getppid(), 0)),
                ("write_open", lambda: open(sys.argv[2], "w")),
                ("rdwr_open", lambda: os.open(sys.argv[3], os.O_RDWR)),
                ("unlink", lambda: os.unlink(sys.argv[3])),
                ("mkdir", lambda: os.mkdir(sys.argv[2] + ".d")),
            ):
                try:
                    attempt()
                    out[name] = "allowed"
                except PermissionError:
                    out[name] = "denied"
                except OSError as error:
                    out[name] = "errno %d" % error.errno
            with open(sys.argv[3]) as handle:
                out["read_open"] = handle.read()
            sys.stdout.write(repr(out))
        ''')
        with tempfile.TemporaryDirectory() as folder:
            existing = os.path.join(folder, "existing.txt")
            with open(existing, "w") as handle:
                handle.write("invented")
            run = subprocess.run([sys.executable, "-I", "-S", "-c", probe, os.path.dirname(extract.LINUX_WORKER),
                                  os.path.join(folder, "new.txt"), existing], capture_output=True, text=True, timeout=60)
            self.assertEqual(run.returncode, 0, run.stderr[-500:])
            result = ast.literal_eval(run.stdout)               # a dict of str -> str written by the probe above
            self.assertEqual(result.pop("read_open"), "invented")
            self.assertEqual(set(result.values()), {"denied"}, result)
            self.assertEqual(sorted(os.listdir(folder)), ["existing.txt"])

    def test_the_broker_refuses_a_worker_without_the_sandbox_proof(self):
        output = json.dumps({"title": "", "text": "x", "truncated": False, "skipped": 0})
        weaker = json.dumps({"title": "", "text": "x", "truncated": False, "skipped": 0,
                             "sandbox": dict(extract.LINUX_PROOF, network_denied=False)})
        cases = ((f"print({output!r})", "extraction_failed"),          # no proof at all
                 (f"print({weaker!r})", "isolation_unavailable"),       # the filter did not refuse a socket
                 ("raise SystemExit(3)", "isolation_unavailable"),      # the sandbox could not be set up
                 ("raise SystemExit(1)", "extraction_failed"))
        with tempfile.TemporaryDirectory() as folder:
            for source, code in cases:
                worker = os.path.join(folder, "worker.py")
                with open(worker, "w") as handle:
                    handle.write(source)
                with patch.object(extract, "LINUX_WORKER", worker), self.assertRaises(SafeError) as e:
                    extract.extract(PAGE, "text/html", "utf-8")
                self.assertEqual(e.exception.code, code, source)


if __name__ == "__main__":
    unittest.main()
