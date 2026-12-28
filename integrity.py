"""Account-local authentication for snapshots and completed sessions."""
import ctypes as c
import hmac
import json
import os
import secrets
from pathlib import Path


class Blob(c.Structure):
    _fields_ = [("size", c.c_uint32), ("data", c.c_void_p)]


def protect(raw, decrypt=False):
    buf = c.create_string_buffer(raw)
    src = Blob(len(raw), c.addressof(buf))
    dest = Blob()
    api = c.WinDLL("crypt32", use_last_error=True)
    fn = api.CryptUnprotectData if decrypt else api.CryptProtectData
    if not fn(c.byref(src), None, None, None, None, 1, c.byref(dest)):
        raise c.WinError(c.get_last_error())
    try:
        return c.string_at(dest.data, dest.size)
    finally:
        c.windll.kernel32.LocalFree(c.c_void_p(dest.data))


def get_key(create=False):
    path = Path(os.environ["LOCALAPPDATA"]) / "CipherVale" / "FileGuard" / "v3.key"
    if create and not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        wrapped = protect(secrets.token_bytes(32))
        with path.open("xb") as out:
            out.write(wrapped)
    if not path.exists():
        raise ValueError("Missing FileGuard key. Use the original Windows profile and key.")
    key = protect(path.read_bytes(), True)
    if len(key) != 32:
        raise ValueError("Invalid FileGuard key.")
    return key


def tag(key, context, item):
    raw = json.dumps(item, sort_keys=True, separators=(",", ":")).encode()
    return hmac.digest(key, context.encode() + b"\0" + raw, "sha256").hex()


def verify(key, context, item):
    supplied = item.pop("mac", None)
    if not isinstance(supplied, str) or not supplied.isascii() or not hmac.compare_digest(supplied, tag(key, context, item)):
        raise ValueError("Authentication failed. Check for edits or a different Windows key.")
    return supplied


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON fields.")
    return result


def read_session(path, key=None):
    if key is None:
        key = get_key()
    previous = "session-v3"
    items = []
    with path.open(encoding="utf8") as stream:
        for line in stream:
            item = json.loads(line, object_pairs_hook=unique)
            if not isinstance(item, dict) or (items and items[-1].get("finished")):
                raise ValueError("Invalid session record.")
            previous = verify(key, previous, item)
            items.append(item)
    if len(items) < 2 or not items[-1].get("finished"):
        raise ValueError("Session incomplete. Stop monitoring or check for truncation.")
    return items
