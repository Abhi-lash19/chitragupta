"""Minimal Windows ACL support for private local database files."""
import ctypes
from ctypes import wintypes
import re


ERROR_FILE_EXISTS = 80
ERROR_ALREADY_EXISTS = 183
ERROR_INSUFFICIENT_BUFFER = 122
TOKEN_QUERY = 0x0008
TOKEN_USER = 1
TOKEN_GROUPS = 2
TOKEN_APPCONTAINER_INFORMATION = 31
SE_GROUP_LOGON_ID = 0xC0000000
SDDL_REVISION_1 = 1
OWNER_SECURITY_INFORMATION = 0x00000001
DACL_SECURITY_INFORMATION = 0x00000004
GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
CREATE_NEW = 1
FILE_ATTRIBUTE_NORMAL = 0x00000080
PROTECTED_DACL_SECURITY_INFORMATION = 0x80000000
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value


class _SidAndAttributes(ctypes.Structure):
    _fields_ = (("sid", ctypes.c_void_p), ("attributes", wintypes.DWORD))


class _TokenUser(ctypes.Structure):
    _fields_ = (("user", _SidAndAttributes),)


class _TokenGroups(ctypes.Structure):
    _fields_ = (("count", wintypes.DWORD), ("groups", _SidAndAttributes * 1))


class _SecurityAttributes(ctypes.Structure):
    _fields_ = (("length", wintypes.DWORD), ("descriptor", ctypes.c_void_p),
                ("inherit_handle", wintypes.BOOL))


_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)

_kernel32.GetCurrentProcess.restype = wintypes.HANDLE
_kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
_kernel32.CloseHandle.restype = wintypes.BOOL
_kernel32.LocalFree.argtypes = (ctypes.c_void_p,)
_kernel32.LocalFree.restype = ctypes.c_void_p
_kernel32.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                  ctypes.POINTER(_SecurityAttributes), wintypes.DWORD,
                                  wintypes.DWORD, wintypes.HANDLE)
_kernel32.CreateFileW.restype = wintypes.HANDLE
_kernel32.CreateDirectoryW.argtypes = (wintypes.LPCWSTR, ctypes.POINTER(_SecurityAttributes))
_kernel32.CreateDirectoryW.restype = wintypes.BOOL
_advapi32.OpenProcessToken.argtypes = (wintypes.HANDLE, wintypes.DWORD,
                                       ctypes.POINTER(wintypes.HANDLE))
_advapi32.OpenProcessToken.restype = wintypes.BOOL
_advapi32.GetTokenInformation.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p,
                                          wintypes.DWORD, ctypes.POINTER(wintypes.DWORD))
_advapi32.GetTokenInformation.restype = wintypes.BOOL
_advapi32.ConvertSidToStringSidW.argtypes = (ctypes.c_void_p,
                                             ctypes.POINTER(wintypes.LPWSTR))
_advapi32.ConvertSidToStringSidW.restype = wintypes.BOOL
_advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = (
    wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p),
    ctypes.POINTER(wintypes.DWORD))
_advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW.restype = wintypes.BOOL
_advapi32.GetFileSecurityW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_void_p,
                                      wintypes.DWORD, ctypes.POINTER(wintypes.DWORD))
_advapi32.GetFileSecurityW.restype = wintypes.BOOL
_advapi32.SetFileSecurityW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_void_p)
_advapi32.SetFileSecurityW.restype = wintypes.BOOL
_advapi32.ConvertSecurityDescriptorToStringSecurityDescriptorW.argtypes = (
    ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(wintypes.LPWSTR),
    ctypes.POINTER(wintypes.DWORD))
_advapi32.ConvertSecurityDescriptorToStringSecurityDescriptorW.restype = wintypes.BOOL


def _raise_last_error():
    raise ctypes.WinError(ctypes.get_last_error())


def _sid_text(sid) -> str:
    text = wintypes.LPWSTR()
    if not _advapi32.ConvertSidToStringSidW(sid, ctypes.byref(text)):
        _raise_last_error()
    try:
        return text.value
    finally:
        _kernel32.LocalFree(text)


def _token_sid(information_class: int) -> str | None:
    token = wintypes.HANDLE()
    if not _advapi32.OpenProcessToken(_kernel32.GetCurrentProcess(), TOKEN_QUERY, ctypes.byref(token)):
        _raise_last_error()
    try:
        size = wintypes.DWORD()
        _advapi32.GetTokenInformation(token, information_class, None, 0, ctypes.byref(size))
        error = ctypes.get_last_error()
        if error != ERROR_INSUFFICIENT_BUFFER:
            if information_class == TOKEN_APPCONTAINER_INFORMATION:
                return None
            _raise_last_error()
        buffer = ctypes.create_string_buffer(size.value)
        if not _advapi32.GetTokenInformation(token, information_class, buffer, size, ctypes.byref(size)):
            _raise_last_error()
        if information_class == TOKEN_USER:
            sid = ctypes.cast(buffer, ctypes.POINTER(_TokenUser)).contents.user.sid
        else:
            sid = ctypes.cast(buffer, ctypes.POINTER(ctypes.c_void_p)).contents.value
            if not sid:
                return None
        return _sid_text(sid)
    finally:
        _kernel32.CloseHandle(token)


def current_user_sid() -> str:
    return _token_sid(TOKEN_USER)


def app_container_sid() -> str | None:
    return _token_sid(TOKEN_APPCONTAINER_INFORMATION)


def current_logon_sids() -> set[str]:
    token = wintypes.HANDLE()
    if not _advapi32.OpenProcessToken(_kernel32.GetCurrentProcess(), TOKEN_QUERY, ctypes.byref(token)):
        _raise_last_error()
    try:
        size = wintypes.DWORD()
        _advapi32.GetTokenInformation(token, TOKEN_GROUPS, None, 0, ctypes.byref(size))
        if ctypes.get_last_error() != ERROR_INSUFFICIENT_BUFFER:
            _raise_last_error()
        buffer = ctypes.create_string_buffer(size.value)
        if not _advapi32.GetTokenInformation(token, TOKEN_GROUPS, buffer, size, ctypes.byref(size)):
            _raise_last_error()
        groups = ctypes.cast(buffer, ctypes.POINTER(_TokenGroups)).contents
        result = set()
        start = ctypes.addressof(buffer) + _TokenGroups.groups.offset
        for index in range(groups.count):
            entry = _SidAndAttributes.from_address(start + index * ctypes.sizeof(_SidAndAttributes))
            if entry.attributes & SE_GROUP_LOGON_ID == SE_GROUP_LOGON_ID:
                result.add(_sid_text(entry.sid))
        return result
    finally:
        _kernel32.CloseHandle(token)


def _private_sddl():
    sid = current_user_sid()
    container = app_container_sid()
    # Protected DACL: current user, LocalSystem, and local Administrators only.
    trustees = f"(A;;FA;;;{sid})(A;;FA;;;SY)(A;;FA;;;BA)"
    if container:
        # A packaged/AppContainer process is restricted by both the user and
        # package SIDs. Grant only this process's exact package SID and permit
        # low-integrity writes; ordinary desktop processes add neither entry.
        trustees += f"(A;;FA;;;{container})"
    sddl = f"O:{sid}G:{sid}D:P{trustees}" + ("S:(ML;;NW;;;LW)" if container else "")
    return sid, sddl


def _private_descriptor():
    sid, sddl = _private_sddl()
    descriptor = ctypes.c_void_p()
    if not _advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW(
            sddl, SDDL_REVISION_1, ctypes.byref(descriptor), None):
        _raise_last_error()
    return sid, descriptor


def create_private_file(path) -> bool:
    """Atomically create a new file with a protected private DACL.

    Return False when the path already exists; other failures are surfaced as
    OSError so the repository can emit its fixed safe diagnostic.
    """
    _sid, descriptor = _private_descriptor()
    try:
        attributes = _SecurityAttributes(ctypes.sizeof(_SecurityAttributes), descriptor, False)
        handle = _kernel32.CreateFileW(str(path), GENERIC_READ | GENERIC_WRITE, 0,
                                       ctypes.byref(attributes), CREATE_NEW,
                                       FILE_ATTRIBUTE_NORMAL, None)
        if handle == INVALID_HANDLE_VALUE:
            error = ctypes.get_last_error()
            if error in (ERROR_FILE_EXISTS, ERROR_ALREADY_EXISTS):
                return False
            raise ctypes.WinError(error)
        _kernel32.CloseHandle(handle)
        return True
    finally:
        _kernel32.LocalFree(descriptor)


def create_private_directory(path) -> bool:
    """Atomically create a directory with the same protected private DACL."""
    _sid, descriptor = _private_descriptor()
    try:
        attributes = _SecurityAttributes(ctypes.sizeof(_SecurityAttributes), descriptor, False)
        if _kernel32.CreateDirectoryW(str(path), ctypes.byref(attributes)):
            return True
        error = ctypes.get_last_error()
        if error in (ERROR_FILE_EXISTS, ERROR_ALREADY_EXISTS):
            return False
        raise ctypes.WinError(error)
    finally:
        _kernel32.LocalFree(descriptor)


def protect_private_path(path) -> None:
    """Replace an owned test/path DACL with the private protected boundary."""
    _sid, descriptor = _private_descriptor()
    try:
        requested = DACL_SECURITY_INFORMATION | PROTECTED_DACL_SECURITY_INFORMATION
        if not _advapi32.SetFileSecurityW(str(path), requested, descriptor):
            _raise_last_error()
    finally:
        _kernel32.LocalFree(descriptor)


def _security_descriptor(path) -> str:
    requested = OWNER_SECURITY_INFORMATION | DACL_SECURITY_INFORMATION
    size = wintypes.DWORD()
    _advapi32.GetFileSecurityW(str(path), requested, None, 0, ctypes.byref(size))
    if ctypes.get_last_error() != ERROR_INSUFFICIENT_BUFFER:
        _raise_last_error()
    buffer = ctypes.create_string_buffer(size.value)
    if not _advapi32.GetFileSecurityW(str(path), requested, buffer, size, ctypes.byref(size)):
        _raise_last_error()
    text = wintypes.LPWSTR()
    if not _advapi32.ConvertSecurityDescriptorToStringSecurityDescriptorW(
            buffer, SDDL_REVISION_1, requested, ctypes.byref(text), None):
        _raise_last_error()
    try:
        return text.value
    finally:
        _kernel32.LocalFree(text)


def private_path_permissions(path, *, require_protected=True) -> bool:
    """Accept only the private trustee boundary used at creation/inheritance."""
    sid = current_user_sid()
    descriptor = _security_descriptor(path)
    # The owner token must be exactly the current SID: a prefix match would
    # accept another account whose SID extends it (…-1001 vs …-10011).
    owner = f"O:{sid}"
    if (not descriptor.startswith(owner) or descriptor[len(owner):][:2] not in ("G:", "D:", "S:", "")
            or (require_protected and "D:P" not in descriptor)):
        return False
    allowed = {sid, "SY", "BA", "S-1-5-18", "S-1-5-32-544"}
    if container := app_container_sid():
        allowed.add(container)
    allowed.update(current_logon_sids())
    current_user_full_access = False
    for ace in re.findall(r"\(([^()]*)\)", descriptor):
        fields = ace.split(";")
        if len(fields) < 6:
            return False
        if fields[0] in {"D", "OD", "XD", "ZD"}:
            continue
        if fields[0] not in {"A", "OA", "XA", "ZA"}:
            return False
        trustee = fields[-1]
        # SQLite's Windows VFS adds the exact current logon-session SID to
        # journal files. Other logon sessions are not accepted.
        if trustee not in allowed:
            return False
        if trustee == sid and fields[2] == "FA":
            current_user_full_access = True
    return current_user_full_access
