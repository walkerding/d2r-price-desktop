"""Read DD373 cookies from a normal Microsoft Edge profile."""
from __future__ import annotations

import base64
import ctypes
import hashlib
import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class DATA_BLOB(ctypes.Structure):
    _fields_ = [
        ("cbData", ctypes.c_uint32),
        ("pbData", ctypes.POINTER(ctypes.c_ubyte)),
    ]


def _dpapi_unprotect(value: bytes) -> bytes:
    buffer = ctypes.create_string_buffer(value)
    data_in = DATA_BLOB(
        len(value),
        ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)),
    )
    data_out = DATA_BLOB()
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    if not crypt32.CryptUnprotectData(
        ctypes.byref(data_in),
        None,
        None,
        None,
        None,
        1,
        ctypes.byref(data_out),
    ):
        raise OSError(ctypes.get_last_error(), "CryptUnprotectData failed")
    try:
        return ctypes.string_at(data_out.pbData, data_out.cbData)
    finally:
        kernel32.LocalFree(data_out.pbData)


def _master_key(profile_dir: Path) -> bytes:
    local_state = json.loads(
        (profile_dir / "Local State").read_text(encoding="utf-8")
    )
    encrypted = base64.b64decode(
        local_state["os_crypt"]["encrypted_key"]
    )
    if not encrypted.startswith(b"DPAPI"):
        raise ValueError("不支持的 Edge Cookie 密钥格式")
    key = _dpapi_unprotect(encrypted[5:])
    if len(key) != 32:
        raise ValueError("Edge Cookie 主密钥长度异常")
    return key


def _decrypt_value(encrypted: bytes, key: bytes, host: str) -> str:
    if not encrypted:
        return ""
    if encrypted.startswith((b"v10", b"v11")):
        payload = encrypted[3:]
        if len(payload) < 28:
            return ""
        plain = AESGCM(key).decrypt(
            payload[:12],
            payload[12:],
            None,
        )
        host_hash = hashlib.sha256(host.encode("utf-8")).digest()
        if plain.startswith(host_hash):
            plain = plain[32:]
        return plain.decode("utf-8")
    if encrypted.startswith(b"v20"):
        raise ValueError("Edge 使用了暂不支持的 App-Bound Cookie 加密")
    return _dpapi_unprotect(encrypted).decode("utf-8")


@dataclass(frozen=True)
class EdgeCookie:
    name: str
    value: str
    domain: str
    path: str
    secure: bool
    http_only: bool


def read_edge_cookies(profile_dir: Path) -> tuple[EdgeCookie, ...]:
    profile_dir = Path(profile_dir)
    cookie_db = profile_dir / "Default" / "Network" / "Cookies"
    if not cookie_db.is_file():
        raise FileNotFoundError(f"找不到 Edge Cookie 数据库：{cookie_db}")
    key = _master_key(profile_dir)
    connection = sqlite3.connect(
        f"file:{cookie_db.as_posix()}?mode=ro",
        uri=True,
    )
    try:
        rows = connection.execute(
            "select host_key, name, value, encrypted_value, path, "
            "is_secure, is_httponly from cookies "
            "where host_key like '%dd373.com' "
            "order by host_key, name"
        ).fetchall()
    finally:
        connection.close()

    result = []
    for host, name, plain, encrypted, path, secure, http_only in rows:
        value = plain or _decrypt_value(encrypted, key, host)
        if value:
            result.append(EdgeCookie(
                name=name,
                value=value,
                domain=host,
                path=path or "/",
                secure=bool(secure),
                http_only=bool(http_only),
            ))
    return tuple(result)
