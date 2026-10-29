"""M6 assessments and reports over examined evidence (invented data; injected fetch/extraction fakes)."""
import sqlite3

from chitragupta.contracts import SafeError
from chitragupta.research import reports, sessions
from tests.test_research_permissions import Fetcher, ResearchCase

TEXT = "Invented examined text."


class EvidenceCase(ResearchCase):
    def setUp(self):
        super().setUp()
        self.grant("fetch_exact_url", "save_evidence")
        self.fetch(Fetcher())
        [self.evidence] = sessions.get_session(self.repo, "alice", self.session["id"], at=self.clock())["evidence"]

    def cite(self, start=0, end=8, quote=None):
        return {"evidence_id": self.evidence["id"], "start": start, "end": end, "quote": TEXT[start:end] if quote is None else quote}


class AssessmentTests(EvidenceCase):
    def test_citations_must_quote_examined_evidence_exactly(self):
        for citations, label in (([self.cite(quote="Invented")], "supported"),
                                 ([self.cite(0, 9, "Invented ")], "supported")):
            made = reports.assess(self.repo, "alice", self.session["id"], claim="Retries exist.", label=label,
                                  citations=citations, at=self.clock())
            self.assertEqual((made["label"], made["independent_extracts"], made["weakened"]), (label, 1, False))
        for citations, label in (([self.cite(quote="Invented!")], "supported"),      # not the exact text
                                 ([self.cite(0, 999, TEXT)], "supported"),            # span outside the extract
                                 ([], "supported"),                                    # a verdict needs evidence
                                 ([{**self.cite(), "evidence_id": "f" * 32}], "qualified")):
            with self.subTest(label=label), self.assertRaises(SafeError):
                reports.assess(self.repo, "alice", self.session["id"], claim="x", label=label, citations=citations,
                               at=self.clock())
        insufficient = reports.assess(self.repo, "alice", self.session["id"], claim="Unknown.", label="insufficient",
                                      at=self.clock())
        self.assertEqual(insufficient["citations"], [])

    def test_corrections_append_versions_and_evidence_deletion_weakens(self):
        first = reports.assess(self.repo, "alice", self.session["id"], claim="Retries exist.", label="supported",
                               citations=[self.cite()], at=self.clock())
        with self.assertRaises(SafeError) as e:
            reports.assess(self.repo, "alice", self.session["id"], claim="Retries exist?", label="qualified",
                           citations=[self.cite()], claim_key=first["claim_key"], expected_version=7, at=self.clock())
        self.assertEqual(e.exception.code, "version_mismatch")
        second = reports.assess(self.repo, "alice", self.session["id"], claim="Retries exist, sometimes.",
                                label="qualified", citations=[self.cite()], claim_key=first["claim_key"],
                                expected_version=1, at=self.clock())
        self.assertEqual((second["version"], second["claim_key"]), (2, first["claim_key"]))
        self.assertEqual(len(reports.assessments(self.repo, "alice", self.session["id"])), 1)
        with self.assertRaises(sqlite3.DatabaseError):
            self.repo.connection.execute("UPDATE research_assessments SET label='supported'")
        sessions.delete_evidence(self.repo, "alice", self.session["id"], self.evidence["id"])
        [weakened] = reports.assessments(self.repo, "alice", self.session["id"])
        self.assertEqual((weakened["citations"], weakened["weakened"]), ([], True))


class ReportTests(EvidenceCase):
    def test_reports_need_permission_are_versioned_reviewed_once_and_go_stale(self):
        with self.assertRaises(SafeError) as e:
            reports.save_report(self.repo, "alice", self.session["id"], body="Draft.", expected_number=0,
                                at=self.clock())
        self.assertEqual(e.exception.code, "permission_required")
        self.grant("save_report", resource=False)
        report = reports.save_report(self.repo, "alice", self.session["id"], body="Draft one.", expected_number=0,
                                     at=self.clock())
        [v1] = report["versions"]
        self.assertEqual((v1["number"], v1["stale"], v1["review"]), (1, False, None))
        with self.assertRaises(SafeError):
            reports.save_report(self.repo, "alice", self.session["id"], body="Race.", expected_number=0, at=self.clock())
        reviewed = reports.review_report(self.repo, "alice", self.session["id"], v1["id"], decision="accepted",
                                         at=self.clock())
        self.assertEqual(reviewed["versions"][0]["review"]["decision"], "accepted")
        with self.assertRaises(SafeError):
            reports.review_report(self.repo, "alice", self.session["id"], v1["id"], decision="changes_requested",
                                  at=self.clock())
        reports.assess(self.repo, "alice", self.session["id"], claim="New.", label="insufficient", at=self.clock())
        self.assertTrue(reports.get_report(self.repo, "alice", self.session["id"])["versions"][0]["stale"])
        v2 = reports.save_report(self.repo, "alice", self.session["id"], body="Draft two.", expected_number=1,
                                 at=self.clock())["versions"]
        self.assertEqual([(v["number"], v["body"]) for v in v2], [(1, "Draft one."), (2, "Draft two.")])
        self.repo.erase_library("alice", "erase my library")
        for table in reports.ERASE_TABLES:
            self.assertEqual(self.rows(f"SELECT count(*) FROM {table}")[0][0], 0, table)

    def test_session_deletion_removes_derived_rows_and_denies_a_late_fetch(self):
        self.grant("save_report", resource=False)
        reports.assess(self.repo, "alice", self.session["id"], claim="Retries exist.", label="supported",
                       citations=[self.cite()], at=self.clock())
        reports.save_report(self.repo, "alice", self.session["id"], body="Draft.", expected_number=0, at=self.clock())
        other = sessions.create_session(self.repo, "alice", question="Keep me", client_operation_id="research-op-2",
                                        at=self.clock())

        def delete_during_dispatch():
            sessions.delete_session(self.repo, "alice", self.session["id"])
        with self.assertRaises(SafeError) as e:
            self.fetch(Fetcher(on_call=delete_during_dispatch))          # the in-flight result has nowhere to land
        self.assertEqual(e.exception.code, "not_found")
        for table in (*reports.ERASE_TABLES, "research_evidence", "research_fetches", "research_permissions",
                      "research_resources"):
            self.assertEqual(self.rows(f"SELECT count(*) FROM {table}")[0][0], 0, table)
        self.assertEqual([s["id"] for s in sessions.list_sessions(self.repo, "alice", at=self.clock())], [other["id"]])
