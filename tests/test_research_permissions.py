"""M5 research sessions and permission ledger (invented data; fetcher and extractor are injected fakes).

Invariants: nothing is fetched without a current, unexpired, unrevoked permission bound to the exact
question and resource versions; a revocation that races a fetch prevents saving its text; redirects
become new proposals, never fetches; evidence is immutable outside the controlled deletion path.
"""
from datetime import timedelta
import sqlite3

from chitragupta.contracts import SafeError
from chitragupta.research import fetch, sessions
from chitragupta.research.extract import Extract
from tests.helpers import envelope, record
from tests.test_learning_jobs import LearningCase

URL = "https://example.org/article"


class Fetcher:
    def __init__(self, result=None, on_call=None):
        self.calls, self.result, self.on_call = [], result, on_call

    def __call__(self, url):
        self.calls.append(url)
        if self.on_call:
            self.on_call()
        return self.result or fetch.FetchResult("completed", "ok", 200, "text/html", b"<p>Invented.</p>", "d" * 64,
                                                address="93.184.216.34", charset="utf-8")


def extractor(body, content_type, charset):
    return Extract("Invented title", "Invented examined text.", False, 0, "e" * 64)


class ResearchCase(LearningCase):
    def setUp(self):
        super().setUp()
        self.load(envelope(record(1, enriched=True)))
        self.session = sessions.create_session(self.repo, "alice", question="How do retries work?",
                                               client_operation_id="research-op-1", at=self.clock())
        self.resource = sessions.add_resource(self.repo, "alice", self.session["id"], url=URL, at=self.clock())

    def grant(self, *actions, resource=True, expected=None):
        session = sessions.get_session(self.repo, "alice", self.session["id"], at=self.clock())
        return sessions.set_permissions(
            self.repo, "alice", self.session["id"], at=self.clock(),
            expected_version=session["permission_version"] if expected is None else expected,
            grant=[{"action": a, "resource_id": self.resource["id"] if resource else None} for a in actions])

    def fetch(self, fetcher, owner="alice"):
        return sessions.run_fetch(self.repo, owner, self.session["id"], self.resource["id"], fetcher=fetcher,
                                  extractor=extractor, clock=self.clock)


class PermissionTests(ResearchCase):
    def test_no_fetch_without_exact_current_permission(self):
        fetcher = Fetcher()
        with self.assertRaises(SafeError) as e:
            self.fetch(fetcher)
        self.assertEqual(e.exception.code, "permission_required")
        self.grant("save_evidence")                                     # saving text alone is not a fetch permission
        with self.assertRaises(SafeError):
            self.fetch(fetcher)
        self.grant("fetch_exact_url")
        session = sessions.update_question(self.repo, "alice", self.session["id"], question="Retries, refined?",
                                           expected_version=1, at=self.clock())
        self.assertFalse(any(p["active"] for p in session["permissions"]))   # old question version
        with self.assertRaises(SafeError):
            self.fetch(fetcher)
        self.assertEqual(fetcher.calls, [])
        with self.assertRaises(SafeError) as e:
            self.grant("fetch_exact_url", expected=0)
        self.assertEqual(e.exception.code, "version_mismatch")
        with self.assertRaises(SafeError):
            sessions.set_permissions(self.repo, "alice", self.session["id"], expected_version=2,
                                     grant=[{"action": "fetch_exact_url", "resource_id": None}], at=self.clock())
        with self.assertRaises(SafeError):                              # other owner sees nothing
            self.fetch(fetcher, owner="bob")

    def test_approved_fetch_records_metadata_and_saves_text_only_when_permitted(self):
        self.grant("fetch_exact_url")
        result = self.fetch(Fetcher())
        self.assertEqual((result["outcome"], result["reason"], result["body_digest"]), ("completed", "ok", "d" * 64))
        self.assertEqual(sessions.get_session(self.repo, "alice", self.session["id"], at=self.clock())["evidence"], [])
        self.grant("save_evidence")
        self.fetch(Fetcher())
        [evidence] = sessions.get_session(self.repo, "alice", self.session["id"], at=self.clock())["evidence"]
        full = sessions.get_evidence(self.repo, "alice", self.session["id"], evidence["id"])
        self.assertEqual((full["text"], full["requested_url"], full["extractor"]),
                         ("Invented examined text.", URL, "chitragupta-stdlib-html/2"))
        with self.assertRaises(sqlite3.DatabaseError):
            self.repo.connection.execute("UPDATE research_evidence SET text='changed'")
        with self.assertRaises(sqlite3.DatabaseError):
            self.repo.connection.execute("DELETE FROM research_evidence")
        sessions.delete_evidence(self.repo, "alice", self.session["id"], evidence["id"])
        self.assertEqual(sessions.get_session(self.repo, "alice", self.session["id"], at=self.clock())["evidence"], [])

    def test_revocation_during_dispatch_prevents_saving_text(self):
        permissions = self.grant("fetch_exact_url", "save_evidence")["permissions"]

        def revoke():
            sessions.set_permissions(self.repo, "alice", self.session["id"], expected_version=1,
                                     revoke=[p["id"] for p in permissions], at=self.clock())
        result = self.fetch(Fetcher(on_call=revoke))
        self.assertEqual((result["outcome"], result["reason"]), ("completed", "revoked_before_commit"))
        self.assertEqual(sessions.get_session(self.repo, "alice", self.session["id"], at=self.clock())["evidence"], [])

    def test_redirects_become_proposals_with_a_hop_limit(self):
        self.grant("fetch_exact_url")
        redirect = fetch.FetchResult("redirect", "redirect_needs_approval", 302, redirect_to="https://example.org/next")
        self.assertEqual(self.fetch(Fetcher(redirect))["outcome"], "redirect")
        resources = sessions.get_session(self.repo, "alice", self.session["id"], at=self.clock())["resources"]
        self.assertEqual([(r["url"], r["origin"], r["hop"]) for r in resources],
                         [(URL, "user", 0), ("https://example.org/next", "redirect", 1)])

    def test_expiry_closing_and_failures_are_recorded_without_retry(self):
        self.grant("fetch_exact_url")
        refused = self.fetch(Fetcher(fetch.FetchResult("refused", "address_refused")))
        self.assertEqual((refused["outcome"], refused["reason"]), ("refused", "address_refused"))

        def boom(_url):
            raise RuntimeError("socket dropped after send")
        self.assertEqual(self.fetch(boom)["outcome"], "uncertain")
        self.clock.at += timedelta(hours=sessions.SESSION_HOURS + 1)
        with self.assertRaises(SafeError) as e:
            self.fetch(Fetcher())
        self.assertEqual(e.exception.code, "session_closed")

    def test_resources_are_validated_exact_urls_and_saved_item_links_only(self):
        for url in ("http://example.org:8080/", "file:///etc/passwd", "http://user@example.org/"):
            with self.assertRaises(SafeError):
                sessions.add_resource(self.repo, "alice", self.session["id"], url=url, at=self.clock())
        item = self.repo.list_items("alice")["items"][0]["id"]
        with self.assertRaises(SafeError) as e:
            sessions.add_resource(self.repo, "alice", self.session["id"], url=URL, item_id=item, at=self.clock())
        self.assertEqual(e.exception.code, "resource_not_in_item")
        canonical = self.repo.get_item("alice", item)["canonical_url"]
        added = sessions.add_resource(self.repo, "alice", self.session["id"], url=canonical, item_id=item,
                                      at=self.clock())
        self.assertEqual(added["origin"], "saved_item")
        again = sessions.create_session(self.repo, "alice", question="How do retries work?",
                                        client_operation_id="research-op-1", at=self.clock())
        self.assertEqual(again["id"], self.session["id"])
        with self.assertRaises(SafeError):
            sessions.create_session(self.repo, "alice", question="Different", client_operation_id="research-op-1",
                                    at=self.clock())

    def test_erasure_removes_every_research_row(self):
        self.grant("fetch_exact_url", "save_evidence")
        self.fetch(Fetcher())
        self.repo.erase_library("alice", "erase my library")
        for table in ("research_sessions", "research_resources", "research_permissions", "research_fetches",
                      "research_evidence"):
            self.assertEqual(self.rows(f"SELECT count(*) FROM {table}")[0][0], 0, table)
