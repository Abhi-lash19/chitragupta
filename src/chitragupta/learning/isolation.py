"""OS-enforced worker isolation for untrusted provider/parser code (plan section 2.3).

Windows only. A worker runs as an AppContainer process with **no capabilities**
(no Internet, private-network or loopback access; no access to files that do not
grant its package SID) inside a job object that allows exactly one process and
caps memory, CPU time and UI access, and that kills the worker when it is closed.
The OS also refuses child-process creation. The worker gets an explicit minimal
environment, exactly three inherited pipe handles and bounded messages.

The interpreter runs from a hash-verified copy of the project's base runtime:
an AppContainer cannot read the administrator-owned base install without an ACL
change this project may not make. Only the new image and scratch directories
grant the package SID access. Plain subprocess/virtualenv isolation is not a
substitute; if this boundary is unavailable, real-provider mode stays disabled.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import dataclass, field
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import threading
import time
import zipfile

from ..contracts import SafeError

IMAGE_VERSION = "1"
RUNTIME_ZIP = f"python{sys.version_info.major}{sys.version_info.minor}.zip"
_EXCLUDED_LIB = {"site-packages", "test", "tests", "idle_test", "idlelib", "tkinter", "turtledemo", "ensurepip",
                 "lib2to3", "venv", "pydoc_data", "__pycache__", "turtle.py"}
_EXCLUDED_DLL = ("_tkinter", "tcl", "tk")

# --- Win32 constants -------------------------------------------------------
_E_ALREADY_EXISTS = -2147024713  # HRESULT_FROM_WIN32(ERROR_ALREADY_EXISTS)
_HANDLE_FLAG_INHERIT = 0x1
_STARTF_USESTDHANDLES = 0x100
_CREATE_SUSPENDED = 0x4
_CREATE_UNICODE_ENVIRONMENT = 0x400
_EXTENDED_STARTUPINFO_PRESENT = 0x80000
_DETACHED_PROCESS = 0x8  # no console: a hidden one would need a conhost child process
_ATTR_HANDLE_LIST = 0x20002
_ATTR_SECURITY_CAPABILITIES = 0x20009
_ATTR_CHILD_PROCESS_POLICY = 0x2000E
_CHILD_PROCESS_RESTRICTED = 0x1
_JOB_LIMIT_PROCESS_TIME = 0x2
_JOB_LIMIT_ACTIVE_PROCESS = 0x8
_JOB_LIMIT_PROCESS_MEMORY = 0x100
_JOB_LIMIT_DIE_ON_UNHANDLED_EXCEPTION = 0x400
_JOB_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
_JOB_UI_ALL = 0xFF
_JOB_BASIC_UI = 4
_JOB_EXTENDED_LIMIT = 9
_WAIT_TIMEOUT = 0x102
_TOKEN_QUERY = 0x8
_TOKEN_INTEGRITY = 25
_TOKEN_IS_APP_CONTAINER = 29
_TOKEN_CAPABILITIES = 30
_LOW_INTEGRITY = "S-1-16-4096"
_FILE_READ_EXECUTE = "0x1200a9"
_SDDL_REVISION_1 = 1


class IsolationUnavailable(SafeError):
    """The OS boundary cannot be established on this host; providers stay disabled."""

    def __init__(self, stage: str = "load", winerror: int | None = None):
        super().__init__("isolation_unavailable")
        # Evidence for reports only (fixed stage name and OS error number, no input).
        self.stage, self.winerror = stage, winerror


class _SecurityAttributes(ctypes.Structure):
    _fields_ = (("length", wintypes.DWORD), ("descriptor", ctypes.c_void_p), ("inherit", wintypes.BOOL))


class _StartupInfo(ctypes.Structure):
    _fields_ = (("cb", wintypes.DWORD), ("reserved", wintypes.LPWSTR), ("desktop", wintypes.LPWSTR),
                ("title", wintypes.LPWSTR), ("x", wintypes.DWORD), ("y", wintypes.DWORD),
                ("x_size", wintypes.DWORD), ("y_size", wintypes.DWORD), ("x_chars", wintypes.DWORD),
                ("y_chars", wintypes.DWORD), ("fill", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("show_window", wintypes.WORD), ("reserved2_size", wintypes.WORD),
                ("reserved2", ctypes.c_void_p), ("stdin", wintypes.HANDLE), ("stdout", wintypes.HANDLE),
                ("stderr", wintypes.HANDLE))


class _StartupInfoEx(ctypes.Structure):
    _fields_ = (("info", _StartupInfo), ("attributes", ctypes.c_void_p))


class _ProcessInformation(ctypes.Structure):
    _fields_ = (("process", wintypes.HANDLE), ("thread", wintypes.HANDLE), ("pid", wintypes.DWORD),
                ("tid", wintypes.DWORD))


class _SecurityCapabilities(ctypes.Structure):
    _fields_ = (("sid", ctypes.c_void_p), ("capabilities", ctypes.c_void_p), ("count", wintypes.DWORD),
                ("reserved", wintypes.DWORD))


class _BasicLimit(ctypes.Structure):
    _fields_ = (("process_time", ctypes.c_int64), ("job_time", ctypes.c_int64), ("flags", wintypes.DWORD),
                ("min_ws", ctypes.c_size_t), ("max_ws", ctypes.c_size_t), ("active", wintypes.DWORD),
                ("affinity", ctypes.c_size_t), ("priority", wintypes.DWORD), ("scheduling", wintypes.DWORD))


class _ExtendedLimit(ctypes.Structure):
    _fields_ = (("basic", _BasicLimit), ("io", ctypes.c_uint64 * 6), ("process_memory", ctypes.c_size_t),
                ("job_memory", ctypes.c_size_t), ("peak_process", ctypes.c_size_t),
                ("peak_job", ctypes.c_size_t))


_api = None


def _load():
    """Bind the Win32 entry points once; any absence means the boundary is unavailable."""
    global _api
    if _api is not None:
        return _api
    if os.name != "nt":
        raise IsolationUnavailable()
    try:
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        adv = ctypes.WinDLL("advapi32", use_last_error=True)
        env = ctypes.WinDLL("userenv", use_last_error=True)
        H, D, B, P = wintypes.HANDLE, wintypes.DWORD, wintypes.BOOL, ctypes.c_void_p
        sigs = {
            (k32, "CreatePipe"): (B, (ctypes.POINTER(H), ctypes.POINTER(H), ctypes.POINTER(_SecurityAttributes), D)),
            (k32, "SetHandleInformation"): (B, (H, D, D)),
            (k32, "CloseHandle"): (B, (H,)),
            (k32, "LocalFree"): (P, (P,)),
            (k32, "InitializeProcThreadAttributeList"): (B, (P, D, D, ctypes.POINTER(ctypes.c_size_t))),
            (k32, "UpdateProcThreadAttribute"): (B, (P, D, ctypes.c_size_t, P, ctypes.c_size_t, P, P)),
            (k32, "DeleteProcThreadAttributeList"): (None, (P,)),
            (k32, "CreateProcessW"): (B, (wintypes.LPCWSTR, wintypes.LPWSTR, P, P, B, D, P, wintypes.LPCWSTR,
                                          ctypes.POINTER(_StartupInfoEx), ctypes.POINTER(_ProcessInformation))),
            (k32, "CreateJobObjectW"): (H, (P, wintypes.LPCWSTR)),
            (k32, "SetInformationJobObject"): (B, (H, ctypes.c_int, P, D)),
            (k32, "AssignProcessToJobObject"): (B, (H, H)),
            (k32, "TerminateJobObject"): (B, (H, wintypes.UINT)),
            (k32, "TerminateProcess"): (B, (H, wintypes.UINT)),
            (k32, "ResumeThread"): (D, (H,)),
            (k32, "WaitForSingleObject"): (D, (H, D)),
            (k32, "GetExitCodeProcess"): (B, (H, ctypes.POINTER(D))),
            (k32, "CreateDirectoryW"): (B, (wintypes.LPCWSTR, ctypes.POINTER(_SecurityAttributes))),
            (adv, "OpenProcessToken"): (B, (H, D, ctypes.POINTER(H))),
            (adv, "GetTokenInformation"): (B, (H, ctypes.c_int, P, D, ctypes.POINTER(D))),
            (adv, "ConvertSidToStringSidW"): (B, (P, ctypes.POINTER(wintypes.LPWSTR))),
            (adv, "ConvertStringSecurityDescriptorToSecurityDescriptorW"): (
                B, (wintypes.LPCWSTR, D, ctypes.POINTER(P), ctypes.POINTER(D))),
            (adv, "FreeSid"): (P, (P,)),
            (env, "CreateAppContainerProfile"): (ctypes.c_long, (wintypes.LPCWSTR, wintypes.LPCWSTR,
                                                                 wintypes.LPCWSTR, P, D, ctypes.POINTER(P))),
            (env, "DeriveAppContainerSidFromAppContainerName"): (ctypes.c_long, (wintypes.LPCWSTR,
                                                                                 ctypes.POINTER(P))),
            (env, "DeleteAppContainerProfile"): (ctypes.c_long, (wintypes.LPCWSTR,)),
        }
        for (dll, name), (restype, argtypes) in sigs.items():
            fn = getattr(dll, name)
            fn.restype, fn.argtypes = restype, argtypes
    except (OSError, AttributeError):
        raise IsolationUnavailable() from None
    _api = (k32, adv, env)
    return _api


def _check(ok):
    if not ok:
        raise ctypes.WinError(ctypes.get_last_error())
    return ok


def _sid_text(sid) -> str:
    k32, adv, _ = _load()
    text = wintypes.LPWSTR()
    _check(adv.ConvertSidToStringSidW(sid, ctypes.byref(text)))
    try:
        return text.value
    finally:
        k32.LocalFree(text)


@dataclass(frozen=True)
class Limits:
    """Per-launch ceilings; every one is enforced by the OS or the broker."""
    wall_seconds: float = 20.0
    cpu_seconds: float = 10.0
    memory_bytes: int = 256 * 2**20
    max_request_bytes: int = 64 * 1024
    max_response_bytes: int = 256 * 1024
    max_stderr_bytes: int = 16 * 1024

    def __post_init__(self):
        if not (0 < self.wall_seconds <= 600 and 0 < self.cpu_seconds <= 600
                and 32 * 2**20 <= self.memory_bytes <= 2**30
                and 0 < self.max_request_bytes <= 16 * 2**20      # a PDF for the extraction worker
                and all(0 < v <= 4 * 2**20 for v in (self.max_response_bytes, self.max_stderr_bytes))):
            raise SafeError("invalid_configuration")


@dataclass(frozen=True)
class TokenEvidence:
    app_container: bool
    capability_count: int
    integrity_sid: str


@dataclass(frozen=True)
class WorkerRun:
    exit_code: int | None
    stdout: bytes = field(repr=False)
    stderr: bytes = field(repr=False)
    timed_out: bool
    oversized: bool
    elapsed: float
    token: TokenEvidence


class AppContainer:
    """A named package identity; profiles created here are deleted on close."""

    def __init__(self, name: str):
        if not (name.replace(".", "").replace("-", "").isalnum() and 1 <= len(name) <= 64):
            raise SafeError("invalid_configuration")
        _, adv, env = _load()
        self.name, self._created = name, False
        sid = ctypes.c_void_p()
        result = env.CreateAppContainerProfile(name, name, "Chitragupta isolated worker", None, 0,
                                               ctypes.byref(sid))
        if result == _E_ALREADY_EXISTS:
            result = env.DeriveAppContainerSidFromAppContainerName(name, ctypes.byref(sid))
        elif result == 0:
            self._created = True
        if result != 0 or not sid.value:
            raise IsolationUnavailable()
        self._sid = sid
        try:
            self.sid = _sid_text(sid)
        except OSError:
            self.close()  # never leak a profile this instance created
            raise IsolationUnavailable("profile") from None

    def close(self):
        _, adv, env = _load()
        if self._sid is not None:
            adv.FreeSid(self._sid)
            self._sid = None
        if self._created:
            env.DeleteAppContainerProfile(self.name)
            self._created = False

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()


def _create_directory(path: Path, sddl: str) -> None:
    k32, adv, _ = _load()
    descriptor = ctypes.c_void_p()
    _check(adv.ConvertStringSecurityDescriptorToSecurityDescriptorW(sddl, _SDDL_REVISION_1,
                                                                    ctypes.byref(descriptor), None))
    try:
        attributes = _SecurityAttributes(ctypes.sizeof(_SecurityAttributes), descriptor, False)
        _check(k32.CreateDirectoryW(str(path), ctypes.byref(attributes)))
    finally:
        k32.LocalFree(descriptor)


def _owner_sddl() -> tuple[str, str]:
    from ..windows_security import current_user_sid
    user = current_user_sid()
    return user, f"O:{user}G:{user}D:P(A;OICI;FA;;;{user})(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)"


def create_scratch(path: Path, container: AppContainer) -> Path:
    """New directory the worker may read and write (low-integrity writes allowed)."""
    _user, sddl = _owner_sddl()
    _create_directory(path, sddl + f"(A;OICI;FA;;;{container.sid})S:(ML;OICI;NW;;;LW)")
    return path


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True)
class RuntimeImage:
    root: Path
    python: Path
    manifest: dict

    def script(self, name: str) -> Path:
        path = self.root / "app" / name
        if name not in self.manifest["scripts"] or not path.is_file():
            raise SafeError("invalid_configuration")
        return path


SITE_ZIP = "site.zip"
# Files a package with extension modules needs at run time (no headers, Cython sources, XSLT or stubs).
_NATIVE_SUFFIXES = (".py", ".pyd")
_bundles: dict[tuple[str, ...], tuple[Path, dict[str, str]]] = {}
_bundles_lock = threading.Lock()


def _package_bundle(packages: tuple[str, ...]) -> tuple[Path, dict[str, str]]:
    """Once per process: the installed (hash-locked) packages, pure-Python ones compiled into one stored zip and
    packages with extension modules reduced to their run-time files. Copying ~70 files per run instead of ~450
    keeps per-file antivirus scanning from dominating each launch. Returns the bundle and each file's digest."""
    import atexit
    import importlib.util
    import tempfile
    with _bundles_lock:
        cached = _bundles.get(packages)
        if cached and all((cached[0] / name).is_file() for name in cached[1]):
            return cached
        root = Path(tempfile.mkdtemp(prefix="chitragupta-site-")).resolve()
        atexit.register(shutil.rmtree, root, True)
        with zipfile.PyZipFile(root / SITE_ZIP, "w", compression=zipfile.ZIP_STORED, optimize=0) as archive:
            for name in packages:
                spec = importlib.util.find_spec(name)        # locates the package without importing it
                if spec is None or not spec.submodule_search_locations:
                    raise IsolationUnavailable()
                source = Path(next(iter(spec.submodule_search_locations)))
                if not any(source.rglob("*.pyd")):
                    archive.writepy(str(source))             # compiled from the installed sources
                    continue
                for file in sorted(source.rglob("*")):
                    keep = file.suffix in _NATIVE_SUFFIXES or (file.parent.name == "__pycache__"
                                                               and file.name.endswith(f".{sys.implementation.cache_tag}.pyc"))
                    if file.is_file() and keep:
                        target = root / "site" / name / file.relative_to(source)
                        target.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(file, target)           # mtimes kept, so the compiled caches stay valid
                        if _sha256(target) != _sha256(file):
                            raise IsolationUnavailable()
        digests = {path.relative_to(root).as_posix(): _sha256(path)
                   for path in sorted(root.rglob("*")) if path.is_file()}
        _bundles[packages] = (root, digests)
        return root, digests


def _copy_packages(image: Path, packages: tuple[str, ...]) -> dict[str, str]:
    """Copy the package bundle into the image (inheriting its read/execute-only ACL) and hash-compare every
    copied file with the bundle; a missing package or any mismatch refuses the image."""
    if not packages:
        return {}
    root, digests = _package_bundle(packages)
    for relative, digest in digests.items():
        target = image / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(root / relative, target)
        if _sha256(target) != digest:
            raise IsolationUnavailable()
    return digests


def _lib_filter(path: str) -> bool:
    parts = Path(path).parts
    return not any(part in _EXCLUDED_LIB for part in parts)


def create_runtime_image(path: Path, container: AppContainer, scripts: dict[str, Path],
                         packages: tuple[str, ...] = ()) -> RuntimeImage:
    """Copy the project's base CPython runtime into a new read/execute-only directory.

    Binaries are hash-compared with their sources; the standard library is
    compiled into a stored zip; scripts are copied as given. No site-packages,
    no write access and no registry/path configuration. ``packages`` names
    installed top-level packages (hash-locked in requirements-*.lock) to add
    to the image (``site.zip`` and ``site``), every file hash-compared; nothing
    else of the environment is visible.
    """
    base = Path(getattr(sys, "_base_executable", sys.executable)).parent
    if not (base / "python.exe").is_file() or not all(Path(s).is_file() for s in scripts.values()):
        raise IsolationUnavailable()
    _user, sddl = _owner_sddl()
    _create_directory(path, sddl + f"(A;OICI;{_FILE_READ_EXECUTE};;;{container.sid})")
    binaries = {}
    sources = [base / name for name in ("python.exe", "python3.dll", f"python{sys.version_info.major}"
                                        f"{sys.version_info.minor}.dll", "vcruntime140.dll", "vcruntime140_1.dll")]
    sources += [p for p in sorted((base / "DLLs").iterdir())
                if p.suffix.lower() in (".pyd", ".dll") and not p.name.lower().startswith(_EXCLUDED_DLL)]
    for source in sources:
        if source.is_file():
            target = path / source.name
            shutil.copyfile(source, target)
            digest = _sha256(target)
            if digest != _sha256(source):
                raise IsolationUnavailable()
            binaries[source.name] = digest
    with zipfile.PyZipFile(path / RUNTIME_ZIP, "w", compression=zipfile.ZIP_STORED, optimize=0) as archive:
        # writepy adds a plain directory's modules but not its packages; add each package explicitly.
        archive.writepy(str(base / "Lib"), filterfunc=_lib_filter)
        for package in sorted((base / "Lib").iterdir()):
            if package.is_dir() and package.name not in _EXCLUDED_LIB and (package / "__init__.py").is_file():
                archive.writepy(str(package), filterfunc=_lib_filter)
    copied_packages = _copy_packages(path, packages)
    (path / f"python{sys.version_info.major}{sys.version_info.minor}._pth").write_text(
        f"{RUNTIME_ZIP}\n.\n" + (f"{SITE_ZIP}\nsite\n" if packages else ""), encoding="ascii")
    (path / "app").mkdir()
    copied = {}
    for name, source in scripts.items():
        if Path(name).name != name or not name.endswith(".py"):
            raise SafeError("invalid_configuration")
        shutil.copyfile(source, path / "app" / name)
        copied[name] = _sha256(path / "app" / name)
    manifest = {"image_version": IMAGE_VERSION, "python": sys.version.split()[0], "base": str(base),
                "binaries": binaries, "stdlib_zip": _sha256(path / RUNTIME_ZIP), "scripts": copied,
                "packages": copied_packages, "container_sid": container.sid}
    (path / "manifest.json").write_text(json.dumps(manifest, sort_keys=True, indent=1), encoding="utf-8")
    return RuntimeImage(path, path / "python.exe", manifest)


class _Pipe:
    def __init__(self, child_reads: bool):
        k32, _, _ = _load()
        read, write = wintypes.HANDLE(), wintypes.HANDLE()
        attributes = _SecurityAttributes(ctypes.sizeof(_SecurityAttributes), None, True)
        _check(k32.CreatePipe(ctypes.byref(read), ctypes.byref(write), ctypes.byref(attributes), 0))
        self.child, self.parent = (read, write) if child_reads else (write, read)
        _check(k32.SetHandleInformation(self.parent, _HANDLE_FLAG_INHERIT, 0))

    def parent_fd(self, flags: int) -> int:
        import msvcrt
        fd = msvcrt.open_osfhandle(self.parent.value, flags)
        self.parent = None
        return fd

    def close_child(self):
        k32, _, _ = _load()
        if self.child:
            k32.CloseHandle(self.child)
            self.child = None

    def close(self):
        k32, _, _ = _load()
        self.close_child()
        if self.parent:
            k32.CloseHandle(self.parent)
            self.parent = None


def _token_evidence(process) -> TokenEvidence:
    k32, adv, _ = _load()
    token = wintypes.HANDLE()
    _check(adv.OpenProcessToken(process, _TOKEN_QUERY, ctypes.byref(token)))
    try:
        def info(kind):
            size = wintypes.DWORD()
            adv.GetTokenInformation(token, kind, None, 0, ctypes.byref(size))
            buffer = ctypes.create_string_buffer(max(size.value, 4))
            _check(adv.GetTokenInformation(token, kind, buffer, len(buffer), ctypes.byref(size)))
            return buffer
        is_container = ctypes.cast(info(_TOKEN_IS_APP_CONTAINER), ctypes.POINTER(wintypes.DWORD)).contents.value
        capabilities = ctypes.cast(info(_TOKEN_CAPABILITIES), ctypes.POINTER(wintypes.DWORD)).contents.value
        integrity = ctypes.cast(info(_TOKEN_INTEGRITY), ctypes.POINTER(ctypes.c_void_p)).contents.value
        return TokenEvidence(bool(is_container), capabilities, _sid_text(integrity))
    finally:
        k32.CloseHandle(token)


def _reader(fd: int, limit: int, sink: list, overflow: threading.Event):
    total = 0
    with os.fdopen(fd, "rb", buffering=0) as stream:
        while chunk := stream.read(65536):
            if total + len(chunk) > limit:
                sink.append(chunk[:max(0, limit - total)])
                overflow.set()
                return
            total += len(chunk)
            sink.append(chunk)


def _environment_block(scratch: Path) -> str:
    """The worker's entire environment: nothing inherited from the parent.

    AppContainer process creation rewrites LOCALAPPDATA to the package folder and
    fails with ERROR_ENVVAR_NOT_FOUND without it; it points at the scratch directory.
    """
    values = {"SystemRoot": os.environ.get("SystemRoot", r"C:\Windows"), "LOCALAPPDATA": str(scratch)}
    return "".join(f"{key}={value}\0" for key, value in sorted(values.items())) + "\0"


def run_worker(image: RuntimeImage, script: str, request: bytes, *, container: AppContainer, scratch: Path,
               limits: Limits = Limits()) -> WorkerRun:
    """Launch one isolated worker, send one bounded request and collect bounded output."""
    k32, _, _ = _load()
    if not isinstance(request, bytes) or len(request) > limits.max_request_bytes:
        raise SafeError("input_too_large")
    script_path = image.script(script)
    pipes = [_Pipe(True), _Pipe(False), _Pipe(False)]
    job = attributes = None
    info = _ProcessInformation()
    try:
        job = k32.CreateJobObjectW(None, None)
        _check(job)
        extended = _ExtendedLimit()
        extended.basic.flags = (_JOB_LIMIT_ACTIVE_PROCESS | _JOB_LIMIT_PROCESS_MEMORY | _JOB_LIMIT_PROCESS_TIME
                                | _JOB_LIMIT_KILL_ON_JOB_CLOSE | _JOB_LIMIT_DIE_ON_UNHANDLED_EXCEPTION)
        extended.basic.active = 1
        extended.basic.process_time = int(limits.cpu_seconds * 10_000_000)
        extended.process_memory = limits.memory_bytes
        _check(k32.SetInformationJobObject(job, _JOB_EXTENDED_LIMIT, ctypes.byref(extended),
                                           ctypes.sizeof(extended)))
        ui = wintypes.DWORD(_JOB_UI_ALL)
        _check(k32.SetInformationJobObject(job, _JOB_BASIC_UI, ctypes.byref(ui), ctypes.sizeof(ui)))

        size = ctypes.c_size_t()
        k32.InitializeProcThreadAttributeList(None, 3, 0, ctypes.byref(size))
        attributes = ctypes.create_string_buffer(size.value)
        _check(k32.InitializeProcThreadAttributeList(attributes, 3, 0, ctypes.byref(size)))
        capabilities = _SecurityCapabilities(container._sid, None, 0, 0)
        _check(k32.UpdateProcThreadAttribute(attributes, 0, _ATTR_SECURITY_CAPABILITIES, ctypes.byref(capabilities),
                                             ctypes.sizeof(capabilities), None, None))
        handles = (wintypes.HANDLE * 3)(*(p.child for p in pipes))
        _check(k32.UpdateProcThreadAttribute(attributes, 0, _ATTR_HANDLE_LIST, handles, ctypes.sizeof(handles),
                                             None, None))
        policy = wintypes.DWORD(_CHILD_PROCESS_RESTRICTED)
        _check(k32.UpdateProcThreadAttribute(attributes, 0, _ATTR_CHILD_PROCESS_POLICY, ctypes.byref(policy),
                                             ctypes.sizeof(policy), None, None))

        startup = _StartupInfoEx()
        startup.info.cb = ctypes.sizeof(_StartupInfoEx)
        startup.info.flags = _STARTF_USESTDHANDLES
        startup.info.stdin, startup.info.stdout, startup.info.stderr = (p.child for p in pipes)
        startup.attributes = ctypes.cast(attributes, ctypes.c_void_p)
        environment = ctypes.create_unicode_buffer(_environment_block(scratch))
        command = ctypes.create_unicode_buffer(f'"{image.python}" -I -B -X utf8 "{script_path}"')
        flags = (_EXTENDED_STARTUPINFO_PRESENT | _CREATE_SUSPENDED | _CREATE_UNICODE_ENVIRONMENT
                 | _DETACHED_PROCESS)
        if not k32.CreateProcessW(str(image.python), command, None, None, True, flags, environment, str(scratch),
                                  ctypes.byref(startup), ctypes.byref(info)):
            raise IsolationUnavailable("create_process", ctypes.get_last_error())
        started = time.monotonic()
        try:
            token = _token_evidence(info.process)
        except OSError:
            # The suspended worker is not yet in the job: kill it before failing closed.
            k32.TerminateProcess(info.process, 1)
            raise IsolationUnavailable("token") from None
        if (not token.app_container or token.capability_count != 0 or token.integrity_sid != _LOW_INTEGRITY
                or not k32.AssignProcessToJobObject(job, info.process)):
            k32.TerminateProcess(info.process, 1)
            raise IsolationUnavailable()
        for pipe in pipes:
            pipe.close_child()
        out, err, overflow = [], [], threading.Event()
        readers = [threading.Thread(target=_reader, args=(pipes[1].parent_fd(os.O_RDONLY),
                                                          limits.max_response_bytes, out, overflow), daemon=True),
                   threading.Thread(target=_reader, args=(pipes[2].parent_fd(os.O_RDONLY),
                                                          limits.max_stderr_bytes, err, threading.Event()),
                                    daemon=True)]
        stdin_fd = pipes[0].parent_fd(os.O_WRONLY)

        def feed():
            try:
                with os.fdopen(stdin_fd, "wb", buffering=0) as stream:
                    stream.write(request)
            except OSError:
                pass  # The worker exited or closed stdin; its exit status tells the story.
        writer = threading.Thread(target=feed, daemon=True)
        for thread in (*readers, writer):
            thread.start()
        k32.ResumeThread(info.thread)
        deadline = started + limits.wall_seconds
        timed_out = False
        while True:
            if overflow.is_set():
                k32.TerminateJobObject(job, 1)
                break
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                timed_out = True
                k32.TerminateJobObject(job, 1)
                break
            if k32.WaitForSingleObject(info.process, int(min(remaining, 0.05) * 1000)) != _WAIT_TIMEOUT:
                break
        k32.WaitForSingleObject(info.process, 5000)
        for thread in (*readers, writer):
            thread.join(5)
        code = wintypes.DWORD()
        exit_code = code.value if k32.GetExitCodeProcess(info.process, ctypes.byref(code)) else None
        return WorkerRun(exit_code, b"".join(out), b"".join(err), timed_out, overflow.is_set(),
                         time.monotonic() - started, token)
    finally:
        for pipe in pipes:
            pipe.close()
        if attributes is not None:
            k32.DeleteProcThreadAttributeList(attributes)
        for handle in (info.thread, info.process, job):
            if handle:
                k32.CloseHandle(handle)


def call_worker(image: RuntimeImage, script: str, message: dict, **kwargs) -> dict:
    """One strict JSON request/response exchange; anything else is a fixed protocol error."""
    run = run_worker(image, script, (json.dumps(message, separators=(",", ":")) + "\n").encode(), **kwargs)
    if run.timed_out:
        raise SafeError("worker_timeout")
    if run.oversized:
        raise SafeError("worker_output_too_large")
    lines = run.stdout.split(b"\n")
    if run.exit_code != 0 or len(lines) != 2 or lines[1] != b"":
        raise SafeError("worker_failed")
    try:
        response = json.loads(lines[0].decode("utf-8"), parse_constant=_reject_constant)
    except (UnicodeDecodeError, ValueError):
        raise SafeError("worker_protocol_error") from None
    if not isinstance(response, dict):
        raise SafeError("worker_protocol_error")
    return response


def _reject_constant(_name):
    raise ValueError("non-finite JSON number")


def preflight() -> TokenEvidence:
    """Prove the boundary on this host now: one real zero-capability launch echoing a nonce.

    Real-provider activation calls this first; any failure leaves real providers disabled.
    Every artifact is created here and removed afterwards (profile, image, scratch).
    """
    import tempfile
    from uuid import uuid4
    nonce = uuid4().hex
    expected = (json.dumps({"nonce": nonce}) + "\n").encode()
    base = Path(tempfile.mkdtemp()).resolve()
    try:
        with AppContainer("chitragupta.preflight." + nonce[:16]) as container:
            image = create_runtime_image(base / "image", container,
                                         {"echo.py": Path(__file__).with_name("isolation_echo_worker.py")})
            run = run_worker(image, "echo.py", expected, container=container,
                             scratch=create_scratch(base / "scratch", container))
    except IsolationUnavailable:
        raise
    except (OSError, SafeError):
        raise IsolationUnavailable("preflight") from None
    finally:
        shutil.rmtree(base, ignore_errors=True)
    if (run.timed_out or run.oversized or run.exit_code != 0 or run.stdout != expected
            or run.token != TokenEvidence(True, 0, _LOW_INTEGRITY)):
        raise IsolationUnavailable("preflight")
    return run.token
