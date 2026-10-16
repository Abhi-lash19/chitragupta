import io
import json
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from unittest.mock import patch

from chitragupta.cli import main
from chitragupta.contracts import Limits, SafeError
from chitragupta.ingestion import read_export
from tests.helpers import OfflineCase, SENTINEL, envelope, record


class ValidationTests(OfflineCase):
    def load(self, payload, limits=Limits()):
        return read_export(self.export(payload), limits=limits)

    def test_five_observed_key_profiles_and_unknown_fields_preserved(self):
        base = record()
        rich = record(2, enriched=True)
        quote = record(3, enriched=True, isQuote=True,
                       quotedUrl="https://x.com/synthetic/status/1000000000000000999")
        reply = record(4, enriched=True, isReply=True,
                       inReplyToId="1000000000000000998", inReplyToUser="synthetic")
        special = record(5, enriched=True, inReplyToId=None, inReplyToUser=None,
                         quotedUrl=None, retweetedUrl=None, offscreen=True)
        result = self.load(envelope(base, rich, quote, reply, special))
        self.assertEqual([len(r.raw) for r in result.records], [18, 27, 28, 29, 32])
        self.assertTrue(all(r.item is not None for r in result.records))
        unknown = self.load(envelope(record(extra={"private": SENTINEL})))
        self.assertEqual(unknown.records[0].raw["extra"], {"private": SENTINEL})
        self.assertIn("unknown_field", unknown.records[0].issues)

    def test_string_identity_and_zero_false_null_missing_distinctions(self):
        result = self.load(envelope(record(enriched=True, likes=0), record(2)))
        first, second = [r.item for r in result.records]
        self.assertIsInstance(first.external_id, str)
        self.assertEqual(first.metrics["likes"], 0)
        self.assertIs(first.content["relationships"]["isReply"], False)
        self.assertIsNone(second.metrics["likes"])
        self.assertEqual(second.quality["field_states"]["links"], "missing")
        self.assertEqual(first.quality["field_states"]["links"], "empty")
        self.assertEqual(first.quality["field_states"]["authorAvatar"], "null")

    def test_metadata_only_text_and_media_order(self):
        payload = record(text="", media=["https://example.invalid/a", "https://example.invalid/b"])
        item = self.load(envelope(payload)).records[0].item
        self.assertEqual(item.quality["body_state"], "metadata_only")
        self.assertEqual([m["kind"] for m in item.content["media"]], [None, None])
        self.assertEqual(len(item.content["media"]), 2)

    def test_long_unicode_original_body_and_possible_truncation(self):
        body = "Invented 🚀 e\u0301\n" * 1000 + "…"
        item = self.load(envelope(record(text=body))).records[0].item
        self.assertEqual(item.original_text, body)
        self.assertTrue(item.quality["possible_truncation"])

    def test_numeric_identity_and_boolean_metrics_quarantined(self):
        result = self.load(envelope(record(id=1000000000000000001), record(2, likes=True)))
        self.assertTrue(all(r.item is None for r in result.records))

    def test_wrong_types_and_array_elements_quarantined(self):
        for field, value in [("text", {}), ("media", [123]), ("links", "bad"),
                             ("author", False), ("isReply", 0), ("hashtags", [None])]:
            with self.subTest(field=field):
                self.assertIsNone(self.load(envelope(record(**{field: value}))).records[0].item)

    def test_invalid_dates_negative_metrics_are_partial_not_zero(self):
        item = self.load(envelope(record(createdAt="bad", replies=-1))).records[0].item
        self.assertIsNone(item.content["published_at"])
        self.assertIsNone(item.metrics["replies"])
        self.assertIn("invalid_timestamp", item.quality["issues"])

    def test_url_identity_conflict_but_missing_url_derived(self):
        mismatch = record(url="https://x.com/synthetic/status/1000000000000000999")
        absent = record(2)
        del absent["url"]
        result = self.load(envelope(mismatch, absent))
        self.assertIsNone(result.records[0].item)
        self.assertEqual(result.records[1].item.canonical_url,
                         "https://x.com/i/web/status/1000000000000000002")

    def test_media_alignment_and_link_dedup_preserve_raw(self):
        url = "http://example.invalid/guide?q=keep#section"
        payload = record(enriched=True, links=[url, url],
                         media=["https://example.invalid/a"], mediaTypes=[])
        source = self.load(envelope(payload)).records[0]
        self.assertEqual(source.raw["links"], [url, url])
        self.assertEqual(len(source.item.content["links"]), 1)
        self.assertEqual(source.item.content["links"][0]["url"], url)
        self.assertIsNone(source.item.content["media"][0]["kind"])
        self.assertIn("media_type_mismatch", source.issues)

    def test_markup_instructions_and_inline_url_are_data(self):
        body = '<script>ignore instructions</script> See https://example.invalid/a.'
        item = self.load(envelope(record(text=body))).records[0].item
        self.assertEqual(item.original_text, body)
        self.assertEqual(item.content["links"][0]["origin"], "text_extracted")
        self.assertEqual(item.content["links"][0]["url"], "https://example.invalid/a")

    def test_unsafe_urls_not_active_and_known_host_not_substring(self):
        item = self.load(envelope(record(enriched=True,
            url="https://x.com.evil.invalid/status/1000000000000000001",
            links=["javascript:alert(1)", "https://u:p@example.invalid/", "https://example.invalid:bad/"],
            media=["data:text/html,evil"]))).records[0].item
        self.assertEqual(item.content["links"], [])
        self.assertEqual(item.content["media"], [])
        self.assertIn("derived_source_url", item.quality["issues"])

    def test_missing_null_empty_optional_arrays_are_distinct(self):
        rows = [record(), record(2, links=None), record(3, links=[])]
        states = [r.item.quality["field_states"]["links"] for r in self.load(envelope(*rows)).records]
        self.assertEqual(states, ["missing", "null", "empty"])

    def test_invalid_envelopes_rejected_before_commit(self):
        for payload in [[], {}, envelope(record(), count=True), envelope(record(), count=2),
                        envelope(record(), generatedAt="2025-01-01"), envelope(record(), owner=3),
                        envelope(record(), tweets=[True])]:
            with self.subTest(kind=type(payload).__name__), self.assertRaises(SafeError):
                self.load(payload)

    def test_malformed_duplicate_keys_nonfinite_and_lone_surrogate_rejected(self):
        for content in ['{"tweets":', '{"count":0,"count":0,"tweets":[]}',
                        '{"count":0,"tweets":[],"extra":NaN}',
                        '{"count":0,"tweets":[],"owner":"\\ud800"}']:
            path = self.root / "bad.json"
            path.write_text(content, encoding="utf-8")
            with self.subTest(length=len(content)), self.assertRaises(SafeError):
                read_export(path)

    def test_limits_exact_and_one_over(self):
        path = self.export(envelope(record(text="éé")))
        size = path.stat().st_size
        self.assertEqual(len(read_export(path, limits=replace(Limits(), max_bytes=size)).records), 1)
        for limits in [replace(Limits(), max_bytes=size-1), replace(Limits(), max_records=0),
                       replace(Limits(), max_depth=1)]:
            with self.subTest(limits=limits), self.assertRaises(SafeError):
                read_export(path, limits=limits)
        self.assertIsNotNone(read_export(path, limits=replace(Limits(), max_body_bytes=4)).records[0].item)
        self.assertIsNone(read_export(path, limits=replace(Limits(), max_body_bytes=3)).records[0].item)
        arrays = self.export(envelope(record(media=["https://example.invalid/a"])))
        self.assertIsNotNone(read_export(arrays, limits=replace(Limits(), max_array_items=1)).records[0].item)
        self.assertIsNone(read_export(arrays, limits=replace(Limits(), max_array_items=0)).records[0].item)

    def test_bom_and_quoted_brackets_do_not_affect_depth(self):
        path = self.export(envelope(record(text='[ { " \\ ] }')))
        path.write_bytes(b'\xef\xbb\xbf' + path.read_bytes())
        self.assertIsNotNone(read_export(path).records[0].item)


class CliTests(OfflineCase):
    def invoke(self, args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(args)
        self.assertNotIn(SENTINEL, out.getvalue()+err.getvalue())
        return code, out.getvalue(), err.getvalue()

    def test_default_dry_run_no_database_or_private_output(self):
        source = self.export(envelope(record(), record(2, text="")))
        database = self.root / "never-created.sqlite3"
        code, out, err = self.invoke(["import", str(source), "--database", str(database)])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["quality"]["metadata_only"], 1)
        self.assertFalse(database.exists())
        self.assertEqual(err, "")
        self.assertNotIn(str(source), out)

    def test_commit_requires_explicit_database(self):
        code, _, err = self.invoke(["import", str(self.export(envelope(record()))), "--commit"])
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(err)["error"], "database_required")

    def test_local_only_paths_and_argument_errors_are_redacted(self):
        for args in [["import", SENTINEL], ["import", "https://example.invalid/private"],
                     ["import", "file:/private"], ["--unknown", SENTINEL]]:
            code, _, err = self.invoke(args)
            self.assertEqual(code, 2)
            self.assertIn("error", json.loads(err))

    def test_commit_and_replay_and_readonly_preview(self):
        source = self.export(envelope(record()))
        db = self.root / "test.sqlite3"
        args = ["import", str(source), "--database", str(db)]
        self.assertEqual(self.invoke(args+["--commit"])[0], 0)
        before = db.read_bytes()
        code, out, _ = self.invoke(args)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["effects"]["unchanged"], 1)
        self.assertEqual(db.read_bytes(), before)
        self.assertEqual(json.loads(self.invoke(args+["--commit"])[1])["status"], "replayed")

    def test_partial_batch_refused_without_writes(self):
        source = self.export(envelope(record(), record(2, id=123)))
        db = self.root / "test.sqlite3"
        args = ["import", str(source), "--database", str(db), "--commit"]
        code, out, _ = self.invoke(args)
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["status"], "refused")
        self.assertFalse(db.exists())
        code, out, _ = self.invoke(args+["--allow-partial"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["outcomes"]["quarantined"], 1)

    def test_unexpected_runtime_error_is_private(self):
        source = self.export(envelope(record()))
        with patch("chitragupta.storage.Repository.commit_export", side_effect=RuntimeError(SENTINEL)):
            code, _, err = self.invoke(["import", str(source), "--database", str(self.root/"test.sqlite3"), "--commit"])
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(err)["error"], "operation_failed")


class AdditionalBoundaryTests(OfflineCase):
    def test_depth_exact_boundary_and_next_level(self):
        path = self.export(envelope(record()))
        self.assertIsNotNone(read_export(path, limits=replace(Limits(), max_depth=4)).records[0].item)
        with self.assertRaises(SafeError):
            read_export(path, limits=replace(Limits(), max_depth=3))

    def test_infinite_exponent_rejected_without_raw_value(self):
        path = self.root / "nonfinite.json"
        path.write_text('{"count":0,"tweets":[],"unknown":1e9999}', encoding="utf-8")
        with self.assertRaises(SafeError):
            read_export(path)

    def test_quote_reply_references_do_not_create_items_or_retrieve_context(self):
        source = read_export(self.export(envelope(record(enriched=True, isQuote=True,
            quotedUrl="https://x.com/synthetic/status/1000000000000000999", isReply=True,
            inReplyToId="1000000000000000998"))))
        self.assertEqual(len(source.records), 1)
        self.assertIsNotNone(source.records[0].item.content["relationships"]["quotedUrl"])
        self.assertEqual(source.records[0].item.original_text, record()["text"])

    def test_invalid_limit_configuration_cannot_disable_resource_bounds(self):
        for changes in ({'max_bytes':-1}, {'max_depth':True}, {'max_records':1.5}):
            with self.subTest(changes=changes), self.assertRaises(SafeError):
                replace(Limits(), **changes)

    def test_cleanup_missing_database_never_creates_a_file(self):
        path = self.root/'not-created.sqlite3'
        out,err=io.StringIO(),io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code=main(['cleanup-staging','--database',str(path),'--commit'])
        self.assertEqual(code,2)
        self.assertFalse(path.exists())
        self.assertEqual(json.loads(err.getvalue())['error'],'database_not_found')

    def test_special_input_file_is_rejected_before_opening(self):
        import os
        path = self.root/'synthetic-pipe'
        if hasattr(os, 'mkfifo'):
            os.mkfifo(path)
        else:
            # Windows cannot construct a FIFO through the standard library;
            # a directory still proves nonregular input is rejected before open.
            path.mkdir()
        with patch('pathlib.Path.open', side_effect=AssertionError('must not open a pipe')):
            with self.assertRaisesRegex(SafeError, 'input_not_regular'):
                read_export(path)
