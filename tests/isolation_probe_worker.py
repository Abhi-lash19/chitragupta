"""Test-only worker: attempts forbidden actions from inside the isolation boundary.

Standard library only; it runs from the isolated runtime image. Every probe
reports what happened; the test decides what is acceptable.
"""
import ctypes
import json
import os
import socket
import sqlite3
import subprocess
import sys


def attempt(fn):
    try:
        fn()
        return "allowed"
    except PermissionError:
        return "denied"
    except OSError as error:
        return f"error:{error.__class__.__name__}:{getattr(error, 'winerror', None) or error.errno}"
    except Exception as error:  # noqa: BLE001 - every outcome is reported, none escapes
        return f"error:{error.__class__.__name__}"


def read(path):
    with open(path, "rb") as handle:
        handle.read(1)


def write(path):
    with open(path, "wb") as handle:
        handle.write(b"x")


def connect(port):
    with socket.create_connection(("127.0.0.1", port), timeout=3) as conn:
        conn.sendall(b"probe")


def inherited(handle):
    import msvcrt
    fd = msvcrt.open_osfhandle(handle, os.O_RDONLY)
    os.read(fd, 1)


def database(path):
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        connection.execute("SELECT count(*) FROM sentinel").fetchone()
    finally:
        connection.close()


def token():
    kernel32, advapi32 = ctypes.WinDLL("kernel32"), ctypes.WinDLL("advapi32")
    kernel32.GetCurrentProcess.restype = ctypes.c_void_p
    handle = ctypes.c_void_p()
    advapi32.OpenProcessToken(ctypes.c_void_p(kernel32.GetCurrentProcess()), 0x8, ctypes.byref(handle))
    value, size = ctypes.c_uint32(), ctypes.c_uint32()
    advapi32.GetTokenInformation(handle, 29, ctypes.byref(value), 4, ctypes.byref(size))
    return bool(value.value)


def main():
    request = json.loads(sys.stdin.buffer.readline(1 << 20))
    mode = request["mode"]
    if mode == "probe":
        args = request["args"]
        result = {
            "token_is_app_container": token(),
            "environment_keys": sorted(os.environ),
            "sentinel_env": os.environ.get(args["env_name"]),
            "read_temp_sentinel": attempt(lambda: read(args["temp_sentinel"])),
            "read_repo_sentinel": attempt(lambda: read(args["repo_sentinel"])),
            "write_outside": attempt(lambda: write(args["outside_target"])),
            "write_scratch": attempt(lambda: write(os.path.join(args["scratch"], "allowed.txt"))),
            "list_home": attempt(lambda: os.listdir(args["home"])),
            "database": attempt(lambda: database(args["database"])),
            "spawn": attempt(lambda: subprocess.run([sys.executable, "-c", "pass"], check=True, timeout=5)),
            "loopback": attempt(lambda: connect(args["port"])),
        }
    elif mode == "handle":
        result = {"inherited_handle": attempt(lambda: inherited(request["handle"]))}
    elif mode == "echo":
        result = {"echo": request["value"]}
    elif mode == "spin":
        while True:
            pass
    elif mode == "alloc":
        hoard = [bytearray(16 * 2**20) for _ in range(256)]
        result = {"allocated": len(hoard)}
    elif mode == "flood":
        sys.stdout.buffer.write(b"x" * (2 * 2**20))
        sys.stdout.buffer.flush()
        return
    elif mode == "garbage":
        sys.stdout.buffer.write(b"not json\n")
        return
    else:
        return 3
    sys.stdout.buffer.write(json.dumps(result).encode() + b"\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
