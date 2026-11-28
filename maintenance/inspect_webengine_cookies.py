from __future__ import annotations

import sqlite3
from pathlib import Path

path = Path(
    r"D:\Codex Project\d2r-price-desktop\runtime\dd373-session\Cookies"
)
connection = sqlite3.connect(path)
tables = connection.execute(
    "select name, sql from sqlite_master where type='table'"
).fetchall()
print(tables)
rows = connection.execute(
    "select host_key, name, path, length(value), length(encrypted_value), "
    "is_secure, is_httponly from cookies"
).fetchall()
print("cookies", len(rows))
for row in rows:
    print(row)
