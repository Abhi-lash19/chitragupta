"""M1 contract checks: database-free OpenAPI export, fixed errors and snapshot drift."""
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
HAS_API = all(importlib.util.find_spec(name) for name in ("fastapi", "httpx"))
SENTINEL = "SYNTHETIC_PRIVATE_SENTINEL"
ITEM = "0123456789abcdef0123456789abcdef"


@unittest.skipUnless(HAS_API, "optional api/api-test extras are not installed")
class ContractTests(unittest.TestCase):
    def setUp(self):
        # Outbound access fails loudly. The in-process ASGI transport needs no network; asyncio's
        # loopback self-pipe on Windows is created without name resolution, so it stays allowed.
        for target in ("socket.create_connection", "socket.getaddrinfo"):
            patcher = patch(target, side_effect=AssertionError("Outbound access forbidden"))
            patcher.start()
            self.addCleanup(patcher.stop)
        from fastapi.testclient import TestClient
        from chitragupta.api import create_app
        self.client = TestClient(create_app(), raise_server_exceptions=False)

    def test_openapi_snapshot_matches_export_byte_for_byte(self):
        from chitragupta.api.openapi_export import render
        snapshot = (ROOT / "web" / "openapi.json").read_text(encoding="utf-8")
        self.assertEqual(render(), snapshot, "web/openapi.json is stale: rerun chitragupta.api.openapi_export")
        self.assertEqual(render(), render())

    def test_contract_has_no_default_echoing_validation_schema(self):
        from chitragupta.api.openapi_export import render
        document = json.loads(render())
        self.assertNotIn("HTTPValidationError", json.dumps(document))
        operations = [op for path in document["paths"].values() for op in path.values()]
        self.assertTrue(all(op.get("operationId") for op in operations))
        self.assertEqual(len({op["operationId"] for op in operations}), len(operations))

    def test_retired_plan_brainstorm_and_library_connection_routes_are_gone(self):
        # 2026-11-05 legacy cleanup: only item-level connections and research drafts remain.
        from chitragupta.api.openapi_export import render
        document = json.loads(render())
        retired = ("/api/v1/plans", "/api/v1/brainstorms", "/api/v1/connections")
        self.assertEqual([p for p in document["paths"] if p.startswith(retired)], [])
        self.assertIn("/api/v1/items/{item_id}/connections", document["paths"])
        self.assertEqual(document["components"]["schemas"]["DraftCreate"]["properties"]["kind"]["const"],
                         "research_draft")
        for path in retired:
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual((response.status_code, response.json()), (404, {"error": {"code": "not_found"}}))

    def test_app_serves_no_docs_or_schema(self):
        for path in ("/docs", "/redoc", "/openapi.json"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual((response.status_code, response.json()), (404, {"error": {"code": "not_found"}}))

    def test_routes_without_storage_return_fixed_unavailable_error(self):
        csrf = {"X-CSRF-Token": "c" * 32}
        cases = [("get", "/api/v1/health", {}), ("get", "/api/v1/items", {}), ("get", f"/api/v1/items/{ITEM}", {}),
                 ("get", "/api/v1/search?q=sqlite", {}), ("post", f"/api/v1/items/{ITEM}/removal", {"headers": csrf}),
                 ("get", "/api/v1/erasure", {})]
        for method, path, kwargs in cases:
            with self.subTest(path=path):
                response = getattr(self.client, method)(path, **kwargs)
                self.assertEqual((response.status_code, response.json()), (503, {"error": {"code": "database_unavailable"}}))

    def test_validation_failures_never_echo_input(self):
        cases = [("get", f"/api/v1/items?cursor={'x' * 600}{SENTINEL}", {}),
                 ("get", f"/api/v1/items/{SENTINEL}", {}),
                 ("get", f"/api/v1/search?q={'q' * 300}{SENTINEL}", {}),
                 ("put", f"/api/v1/items/{ITEM}/annotation",
                  {"json": {"note": SENTINEL, "unexpected": SENTINEL}, "headers": {"X-CSRF-Token": "c" * 32, "If-Match": "0"}}),
                 ("post", "/api/v1/erasure", {"json": {"confirmation": SENTINEL}})]   # missing CSRF header
        for method, path, kwargs in cases:
            with self.subTest(path=path[:60]):
                response = getattr(self.client, method)(path, **kwargs)
                self.assertIn(response.status_code, (400, 404))
                self.assertNotIn(SENTINEL, response.text)
                self.assertEqual(set(response.json()), {"error"})
                self.assertEqual(set(response.json()["error"]), {"code"})


if __name__ == "__main__":
    unittest.main()
