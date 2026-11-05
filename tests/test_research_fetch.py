"""M5 exact-URL fetch contract (E4): URL rules, address policy, connected-peer binding, no redirects.

Loopback only: the resolver is injected (no real DNS) and the connector reaches a local test server
while claiming a documentation-range public address, so the policy sees what production would.
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import socket
import ssl
import threading
import unittest

from chitragupta.contracts import SafeError
from chitragupta.research import fetch

PUBLIC = "93.184.216.34"


class Server:
    def __init__(self, status=200, headers=None, body=b"<html><body><p>Invented page.</p></body></html>"):
        seen = self.seen = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append((self.path, dict(self.headers)))
                self.send_response(status)
                for name, value in (headers or {"Content-Type": "text/html; charset=utf-8"}).items():
                    self.send_header(name, value)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def connector(self, claimed=PUBLIC):
        port = self.httpd.server_address[1]

        class Claimed(socket.socket):
            def getpeername(self):
                return (claimed, 80)

        def connect(address, _port, timeout):
            raw = socket.create_connection(("127.0.0.1", port), timeout=timeout)
            return Claimed(fileno=raw.detach()) if claimed else socket.socket(fileno=raw.detach())
        return connect


def resolver(*answers):
    calls = []

    def resolve(host, port):
        calls.append(host)
        return list(answers)
    resolve.calls = calls
    return resolve


class UrlAndAddressTests(unittest.TestCase):
    def test_exact_url_rules(self):
        for url in ("ftp://example.org/", "http://user:pw@example.org/", "http://example.org:8080/",
                    "https://example.org:80/", "http://exa mple.org/", "http://example.org/a\\b", "http://ex%41.org/",
                    "http://example.org/%zz", "http:///nohost", "http://example.org/\x01", "x" * 3000, "",
                    "http://exa..mple.org/"):
            with self.subTest(url=url), self.assertRaises(SafeError):
                fetch.parse_target(url)
        target = fetch.parse_target("https://Example.org/a/b?q=1#frag")
        self.assertEqual((target.host, target.port, target.request_path), ("example.org", 443, "/a/b?q=1"))
        self.assertEqual(fetch.parse_target("http://bücher.example/").host, "xn--bcher-kva.example")

    def test_only_public_unicast_addresses(self):
        for address in ("127.0.0.1", "10.1.2.3", "172.16.0.1", "192.168.1.1", "169.254.169.254", "100.64.0.1",
                        "0.0.0.0", "224.0.0.1", "255.255.255.255", "::1", "fd00:ec2::254", "fe80::1", "::ffff:10.0.0.1",
                        "::ffff:127.0.0.1", "2002:c0a8:0101::1", "2001:0000:4136:e378:8000:63bf:3fff:fdd2", "::"):
            with self.subTest(address=address):
                self.assertFalse(fetch.public_address(address))
        for address in (PUBLIC, "2606:4700:4700::1111", "::ffff:93.184.216.34"):
            self.assertTrue(fetch.public_address(address))

    def test_any_private_answer_refuses_the_name_and_literals_are_checked(self):
        target = fetch.parse_target("http://example.org/")
        with self.assertRaises(SafeError) as e:
            fetch.validated_address(target, resolver(PUBLIC, "10.0.0.5"))
        self.assertEqual(e.exception.code, "address_refused")
        with self.assertRaises(SafeError):
            fetch.validated_address(fetch.parse_target("http://169.254.169.254/latest/meta-data"), resolver())
        with self.assertRaises(SafeError) as e:
            fetch.validated_address(target, resolver())
        self.assertEqual(e.exception.code, "dns_failed")


class FetchTests(unittest.TestCase):
    def serve(self, **kw):
        server = Server(**kw)
        self.addCleanup(server.close)
        return server

    def test_one_plain_get_bound_to_the_validated_address(self):
        server = self.serve()
        result = fetch.fetch("http://Example.org/page?x=1#section", resolve=resolver(PUBLIC),
                             connect=server.connector())
        self.assertEqual((result.outcome, result.status, result.content_type, result.address),
                         ("completed", 200, "text/html", PUBLIC))
        self.assertEqual(len(result.digest), 64)
        [(path, headers)] = server.seen
        self.assertEqual(path, "/page?x=1")                                    # fragment never sent
        self.assertEqual((headers["Host"], headers["Accept-Encoding"]), ("example.org", "identity"))
        self.assertFalse({"Cookie", "Authorization", "Proxy-Authorization"} & set(headers))

    def test_redirects_are_proposals_not_followed(self):
        server = self.serve(status=302, headers={"Location": "/next", "Content-Type": "text/html"})
        result = fetch.fetch("http://example.org/start", resolve=resolver(PUBLIC), connect=server.connector())
        self.assertEqual((result.outcome, result.redirect_to), ("redirect", "http://example.org/next"))
        self.assertEqual(len(server.seen), 1)

    def test_unexpected_content_is_refused(self):
        cases = (({"Content-Type": "image/png"}, b"x", "unsupported_content"),
                 ({"Content-Type": "text/html", "Content-Encoding": "gzip"}, b"x", "unsupported_encoding"),
                 ({"Content-Type": "text/plain"}, b"a" * (fetch.MAX_BYTES + 1), "too_large"))
        for headers, body, reason in cases:
            with self.subTest(reason=reason):
                server = self.serve(headers=headers, body=body)
                result = fetch.fetch("http://example.org/", resolve=resolver(PUBLIC), connect=server.connector())
                self.assertEqual((result.outcome, result.reason, result.body), ("refused", reason, b""))

    def test_pdfs_have_their_own_size_cap(self):
        """Papers are larger than pages: a PDF may exceed the HTML cap, but not its own."""
        for size, outcome in ((fetch.MAX_BYTES + 1, "completed"), (fetch.MAX_PDF_BYTES + 1, "refused")):
            with self.subTest(size=size):
                server = self.serve(headers={"Content-Type": "application/pdf"}, body=b"%" * size)
                result = fetch.fetch("http://example.org/paper.pdf", resolve=resolver(PUBLIC),
                                     connect=server.connector())
                self.assertEqual((result.outcome, result.content_type, len(result.body)),
                                 (outcome, "application/pdf", size if outcome == "completed" else 0))

    def test_a_connection_to_any_other_peer_sends_nothing(self):
        for claimed in (None, "10.0.0.7"):        # actual loopback peer, or a different private peer
            with self.subTest(claimed=claimed):
                server = self.serve()
                result = fetch.fetch("http://example.org/", resolve=resolver(PUBLIC),
                                     connect=server.connector(claimed=claimed))
                self.assertEqual((result.outcome, result.reason), ("refused", "address_changed"))
                self.assertEqual(server.seen, [])

    def test_tls_verifies_certificate_and_hostname(self):
        context = fetch.tls_context()
        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertGreaterEqual(context.minimum_version, ssl.TLSVersion.TLSv1_2)


if __name__ == "__main__":
    unittest.main()
