"""Linux isolation for untrusted page extraction (the Docker counterpart of the Windows AppContainer worker).

Run by ``extract.py`` as ``python -I -S -B sandbox_linux.py [site-packages]`` with the request on stdin. Before it
reads a byte of the untrusted page it:

1. imports everything it will need, including the extractors (readability-lxml, pypdf) from the given
   hash-installed site-packages directory, and runs them once on invented input (nothing is imported later);
2. lowers its own resource limits: CPU 20 s, 512 MiB address space, 4 MiB output files, 32 descriptors, no core;
3. installs a seccomp filter (no_new_privs, x86-64 only, x32 calls kill the process) that allows only the
   memory/IO/signal calls a running Python needs, lets ``open``/``openat`` through only for reading, and makes
   everything else fail with EPERM: no sockets (so no network), no exec/fork/clone, no kill/ptrace, no
   file creation, writing, renaming or deletion;
4. proves the filter works (a socket and a write-open must both be refused) and reports that evidence.

Then it parses with the same ``extract_worker.extract`` the Windows worker uses. Any failure to set up the
sandbox exits non-zero, which the broker turns into a fixed refusal; there is no fallback.
"""
import ctypes
import errno
import importlib.util
import json
import os
from pathlib import Path
import platform
import resource
import socket
import struct
import sys



def load(site: str | None):
    """The extraction worker, with its third-party extractors imported and warmed up (before arming: after the
    filter no new module should be imported, and directory listings are refused)."""
    if site:
        sys.path.append(site)
    spec = importlib.util.spec_from_file_location("extract_worker", Path(__file__).with_name("extract_worker.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.warm_up()
    return module

AUDIT_ARCH_X86_64 = 0xC000003E
X32_BIT = 0x40000000
RET_KILL_PROCESS = 0x80000000
RET_ERRNO_EPERM = 0x00050000 | errno.EPERM
RET_ALLOW = 0x7FFF0000
PR_SET_NO_NEW_PRIVS, PR_SET_SECCOMP, SECCOMP_MODE_FILTER = 38, 22, 2
LD_W_ABS, JEQ_K, JGE_K, JSET_K, RET_K = 0x20, 0x15, 0x35, 0x45, 0x06
# open flags that create, write or truncate (O_WRONLY, O_RDWR, O_CREAT, O_TRUNC, O_APPEND, O_TMPFILE)
WRITE_FLAGS = 0o1 | 0o2 | 0o100 | 0o1000 | 0o2000 | 0o20200000
OPEN, OPENAT = 2, 257
# x86-64 system calls a running interpreter needs for reading, computing, writing stdout and exiting.
ALLOWED = sorted({
    0, 1, 3, 4, 5, 6, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 19, 20, 21, 25, 28, 39, 60, 63, 72, 79, 89, 96, 97, 98,
    99, 102, 104, 107, 108, 131, 158, 186, 202, 217, 228, 229, 230, 231, 262, 269, 273, 302, 318, 332, 334, 439,
})


def _filter() -> tuple[bytes, int]:
    program = [(LD_W_ABS, 0, 0, 4),                       # architecture
               (JEQ_K, 1, 0, AUDIT_ARCH_X86_64),
               (RET_K, 0, 0, RET_KILL_PROCESS),
               (LD_W_ABS, 0, 0, 0),                       # system call number
               (JGE_K, 0, 1, X32_BIT),
               (RET_K, 0, 0, RET_KILL_PROCESS)]
    for number, flags_offset in ((OPENAT, 32), (OPEN, 24)):   # args[2] / args[1]: read-only opens only
        program += [(JEQ_K, 0, 4, number),
                    (LD_W_ABS, 0, 0, flags_offset),
                    (JSET_K, 1, 0, WRITE_FLAGS),
                    (RET_K, 0, 0, RET_ALLOW),
                    (RET_K, 0, 0, RET_ERRNO_EPERM)]
    for number in ALLOWED:
        program += [(JEQ_K, 0, 1, number), (RET_K, 0, 0, RET_ALLOW)]
    program.append((RET_K, 0, 0, RET_ERRNO_EPERM))
    return b"".join(struct.pack("HBBI", *instruction) for instruction in program), len(program)


def install():
    """Limits, no_new_privs and the seccomp filter for this process (irreversible)."""
    if sys.platform != "linux" or platform.machine() not in ("x86_64", "AMD64"):
        raise OSError("unsupported platform")
    for limit, value in ((resource.RLIMIT_CPU, 20), (resource.RLIMIT_AS, 512 * 1024 * 1024),
                         (resource.RLIMIT_FSIZE, 4 * 1024 * 1024), (resource.RLIMIT_NOFILE, 32),
                         (resource.RLIMIT_CORE, 0)):
        resource.setrlimit(limit, (value, value))
    libc = ctypes.CDLL(None, use_errno=True)          # the C library already loaded into this interpreter
    libc.prctl.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
    if libc.prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), "no_new_privs")
    code, length = _filter()
    buffer = ctypes.create_string_buffer(code)

    class Program(ctypes.Structure):
        _fields_ = [("len", ctypes.c_ushort), ("filter", ctypes.c_void_p)]
    program = Program(length, ctypes.addressof(buffer))
    if libc.prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, ctypes.addressof(program), 0, 0) != 0:
        raise OSError(ctypes.get_errno(), "seccomp")


def evidence() -> dict:
    """What the kernel says about this process, plus two refusals the filter must produce."""
    status = {}
    with open("/proc/self/status", encoding="ascii", errors="replace") as handle:
        for line in handle:
            key, _, value = line.partition(":")
            status[key] = value.strip()
    try:
        socket.socket(socket.AF_INET, socket.SOCK_STREAM).close()
        network_denied = False
    except PermissionError:
        network_denied = True
    try:
        os.close(os.open("/tmp/sandbox-write-probe", os.O_WRONLY | os.O_CREAT, 0o600))
        write_denied = False
    except PermissionError:
        write_denied = True
    return {"seccomp": int(status.get("Seccomp", "0") or 0), "no_new_privs": int(status.get("NoNewPrivs", "0") or 0),
            "network_denied": network_denied, "write_denied": write_denied}


def main():
    worker = load(sys.argv[1] if len(sys.argv) > 1 else None)
    try:
        install()
        proof = evidence()
    except OSError:
        sys.exit(3)
    header = json.loads(sys.stdin.buffer.readline(1024))
    body = sys.stdin.buffer.read()
    result = worker.extract(body, str(header["content_type"]), header.get("charset"))
    result["sandbox"] = proof
    sys.stdout.buffer.write((json.dumps(result, ensure_ascii=False) + "\n").encode("utf-8"))
    sys.stdout.buffer.flush()


if __name__ == "__main__":
    main()
