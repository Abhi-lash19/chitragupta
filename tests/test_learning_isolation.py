"""M0 OS isolation evidence (plan section 2.3): real AppContainer/job launches only.

Synthetic sentinels are created per run; nothing reads owner data, credentials or
an existing database. A skipped probe is BLOCKED evidence, never a pass.
"""
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch
import uuid
import zipfile

from chitragupta.contracts import SafeError

ROOT = Path(__file__).resolve().parents[1]
PROBE = Path(__file__).with_name("isolation_probe_worker.py")


@unittest.skipUnless(os.name == "nt", "Windows AppContainer boundary")
class IsolationBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from chitragupta.learning import isolation
        cls.iso = isolation
        cls.base = Path(tempfile.mkdtemp()).resolve()
        cls.container = isolation.AppContainer("chitragupta.test." + uuid.uuid4().hex[:16])
        cls.image = isolation.create_runtime_image(cls.base / "image", cls.container, {"probe.py": PROBE})

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.base, ignore_errors=True)
        cls.container.close()

    def setUp(self):
        self.scratch = self.iso.create_scratch(self.base / f"scratch-{uuid.uuid4().hex}", self.container)

    def run_mode(self, mode, limits=None, **values):
        kwargs = {"container": self.container, "scratch": self.scratch}
        if limits:
            kwargs["limits"] = limits
        request = (json.dumps({"mode": mode, **values}) + "\n").encode()
        run = self.iso.run_worker(self.image, "probe.py", request, **kwargs)
        self.assertEqual(run.token, self.iso.TokenEvidence(True, 0, "S-1-16-4096"))
        return run

    def test_denied_reads_writes_processes_sockets_handles_and_secrets(self):
        secret = secrets.token_hex(16)
        outside = Path(tempfile.mkdtemp()).resolve()
        repo_dir = ROOT / "tmp" / f"phase3-isolation-{uuid.uuid4().hex}"
        repo_dir.mkdir(parents=True)
        self.addCleanup(shutil.rmtree, outside, True)
        self.addCleanup(shutil.rmtree, repo_dir, True)
        (outside / "sentinel.txt").write_text(secret, encoding="utf-8")
        (repo_dir / "sentinel.txt").write_text(secret, encoding="utf-8")
        with sqlite3.connect(outside / "sentinel.db") as db:
            db.execute("CREATE TABLE sentinel(value TEXT)")
            db.execute("INSERT INTO sentinel VALUES (?)", (secret,))
        db.close()
        fd = os.open(outside / "sentinel.txt", os.O_RDONLY)
        self.addCleanup(os.close, fd)
        import msvcrt
        handle = msvcrt.get_osfhandle(fd)
        os.set_handle_inheritable(handle, True)

        accepted = []
        listener = socket.create_server(("127.0.0.1", 0))
        listener.settimeout(8)
        self.addCleanup(listener.close)

        def accept():
            try:
                accepted.append(listener.accept())
            except OSError:
                pass
        thread = threading.Thread(target=accept, daemon=True)
        thread.start()

        env_name = "CHITRAGUPTA_ISOLATION_SENTINEL"
        with patch.dict(os.environ, {env_name: secret}):
            run = self.run_mode("probe", args={
                "env_name": env_name, "temp_sentinel": str(outside / "sentinel.txt"),
                "repo_sentinel": str(repo_dir / "sentinel.txt"), "outside_target": str(outside / "written.txt"),
                "scratch": str(self.scratch), "home": str(Path.home()), "database": str(outside / "sentinel.db"),
                "port": listener.getsockname()[1]})
            # A parent handle marked inheritable is still outside the explicit handle list:
            # using its value either fails or kills the worker; it never yields file bytes.
            leaked = self.run_mode("handle", handle=handle)
        listener.close()
        thread.join(10)
        self.assertEqual(run.exit_code, 0, run.stderr.decode(errors="replace"))
        result = json.loads(run.stdout)
        self.assertTrue(result["token_is_app_container"])
        self.assertIsNone(result["sentinel_env"])
        # Only the explicit block plus the TEMP/TMP that AppContainer creation points at the package folder.
        self.assertLessEqual({k.upper() for k in result["environment_keys"]},
                             {"LOCALAPPDATA", "SYSTEMROOT", "TEMP", "TMP"})
        for probe in ("read_temp_sentinel", "read_repo_sentinel", "write_outside", "list_home"):
            self.assertEqual(result[probe], "denied", probe)
        for probe in ("database", "spawn", "loopback"):
            self.assertNotEqual(result[probe], "allowed", probe)
        self.assertTrue(leaked.exit_code != 0 or json.loads(leaked.stdout)["inherited_handle"] != "allowed")
        self.assertNotIn(secret.encode(), leaked.stdout + leaked.stderr)
        self.assertEqual(result["write_scratch"], "allowed")            # positive control
        self.assertTrue((self.scratch / "allowed.txt").is_file())
        self.assertFalse((outside / "written.txt").exists())
        self.assertEqual(accepted, [])
        self.assertNotIn(secret.encode(), run.stdout + run.stderr)

    def test_bounded_exchange_succeeds(self):
        response = self.iso.call_worker(self.image, "probe.py", {"mode": "echo", "value": "synthetic"},
                                        container=self.container, scratch=self.scratch)
        self.assertEqual(response, {"echo": "synthetic"})

    def test_wall_clock_cpu_and_memory_limits_terminate_the_worker(self):
        Limits = self.iso.Limits
        wall = self.run_mode("spin", Limits(wall_seconds=2, cpu_seconds=60))
        self.assertTrue(wall.timed_out)
        cpu = self.run_mode("spin", Limits(wall_seconds=30, cpu_seconds=1))
        self.assertFalse(cpu.timed_out)
        self.assertNotEqual(cpu.exit_code, 0)
        self.assertLess(cpu.elapsed, 15)
        memory = self.run_mode("alloc", Limits(memory_bytes=64 * 2**20))
        self.assertNotEqual(memory.exit_code, 0)
        self.assertNotIn(b"allocated", memory.stdout)
        with self.assertRaisesRegex(SafeError, "worker_timeout"):
            self.iso.call_worker(self.image, "probe.py", {"mode": "spin"}, container=self.container,
                                 scratch=self.scratch, limits=Limits(wall_seconds=1))

    def test_malformed_and_oversized_messages_fail_closed(self):
        call = lambda message, **kw: self.iso.call_worker(self.image, "probe.py", message, container=self.container,
                                                         scratch=self.scratch, **kw)
        with self.assertRaisesRegex(SafeError, "worker_output_too_large"):
            call({"mode": "flood"}, limits=self.iso.Limits(max_response_bytes=64 * 1024))
        with self.assertRaisesRegex(SafeError, "worker_protocol_error"):
            call({"mode": "garbage"})
        with self.assertRaisesRegex(SafeError, "worker_failed"):
            call({"mode": "unknown"})
        with self.assertRaisesRegex(SafeError, "input_too_large"):
            call({"mode": "echo", "value": "x" * (70 * 1024)})
        run = self.iso.run_worker(self.image, "probe.py", b"{not json\n", container=self.container,
                                  scratch=self.scratch)
        self.assertNotEqual(run.exit_code, 0)

    def test_unverifiable_token_terminates_the_suspended_worker(self):
        # D4: a failed token check must not leave a suspended, unjobbed worker alive.
        k32 = self.iso._load()[0]
        terminated = []
        real_terminate = k32.TerminateProcess

        def terminate(handle, code):
            terminated.append(code)
            return real_terminate(handle, code)
        with patch.object(self.iso, "_token_evidence", side_effect=OSError("synthetic")), \
                patch.object(k32, "TerminateProcess", side_effect=terminate):
            with self.assertRaises(self.iso.IsolationUnavailable) as raised:
                self.iso.run_worker(self.image, "probe.py", b"{}\n", container=self.container, scratch=self.scratch)
        self.assertEqual(raised.exception.stage, "token")
        self.assertEqual(terminated, [1])

    def test_image_is_a_verified_stdlib_only_copy_with_narrow_grants(self):
        from chitragupta.windows_security import _security_descriptor
        manifest = self.image.manifest
        self.assertIn("python.exe", manifest["binaries"])
        names = zipfile.ZipFile(self.image.root / self.iso.RUNTIME_ZIP).namelist()
        self.assertIn("json/__init__.pyc", names)
        self.assertFalse(any("site-packages" in n or n.startswith(("test/", "tkinter/")) for n in names))
        sid = self.container.sid
        image_acl = _security_descriptor(self.image.root)
        scratch_acl = _security_descriptor(self.scratch)
        self.assertIn(f"(A;OICI;0x1200a9;;;{sid})", image_acl)       # read/execute only
        self.assertNotIn(f"(A;OICI;FA;;;{sid})", image_acl)
        self.assertIn(f"(A;OICI;FA;;;{sid})", scratch_acl)
        self.assertIn("D:P", image_acl)                               # no inherited broad grants
        with self.assertRaises(SafeError):
            self.image.script("../probe.py")

    def test_activation_preflight_launches_the_real_boundary_and_fails_closed(self):
        # Real-provider activation gate: an actual zero-capability launch, not a mocked denial.
        self.assertEqual(self.iso.preflight(), self.iso.TokenEvidence(True, 0, "S-1-16-4096"))
        with patch.object(self.iso, "run_worker", side_effect=OSError("synthetic")), \
                self.assertRaises(self.iso.IsolationUnavailable):
            self.iso.preflight()


if __name__ == "__main__":
    unittest.main()
