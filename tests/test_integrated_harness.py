"""The integrated browser harness keeps every Sarvam-host call (chat and Prism) on its loopback stand-in.

Regression for the S7 defect: Prism had its own hard-coded host, so the harness's redirect of
``sarvam.BASE_URL`` did not catch it and two synthetic relevance checks reached the real provider.
"""
import socket
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from chitragupta.ai import prism
from chitragupta.learn import runner, sarvam
from chitragupta.learning.providers import Secret
from tests import integrated_server

LOOPBACK = "http://127.0.0.1:"


class IntegratedHarnessTests(unittest.TestCase):
    def setUp(self):
        saved = sarvam.BASE_URL, runner.AI_ENV
        self.addCleanup(lambda: (setattr(sarvam, "BASE_URL", saved[0]), setattr(runner, "AI_ENV", saved[1])))
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        integrated_server.start_mock_sarvam(Path(folder.name))

    def test_chat_and_prism_both_point_at_the_loopback_stand_in(self):
        self.assertTrue(sarvam.BASE_URL.startswith(LOOPBACK))
        client = prism.PrismClient(Secret(integrated_server.MOCK_KEY))
        self.addCleanup(client.close)
        self.assertTrue(client.url.startswith(LOOPBACK), client.url)
        self.assertTrue(client.url.endswith("/v2/systemone"))

    def test_a_prism_request_is_answered_locally_and_resolves_no_other_host(self):
        real = socket.getaddrinfo

        def loopback_only(host, *args, **kwargs):
            if host not in ("127.0.0.1", "localhost"):
                raise AssertionError(f"a synthetic test tried to resolve {host}")
            return real(host, *args, **kwargs)

        client = prism.PrismClient(Secret(integrated_server.MOCK_KEY))
        self.addCleanup(client.close)
        body = prism.PrismClient.body({"question": "invented?"}, prism.relevance_questions(["a", "b"]))
        with mock.patch("socket.getaddrinfo", loopback_only):
            answers, usage = client.ask(body)
        self.assertEqual(prism.probabilities(answers, 2), [0.04, 0.04])   # the stand-in's fixed "unrelated"
        self.assertEqual(usage, 300)


if __name__ == "__main__":
    unittest.main()
