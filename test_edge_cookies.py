from __future__ import annotations

import hashlib
import os
import sys
import unittest
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

sys.path.insert(0, str(Path(__file__).resolve().parent / "vendor"))

from edge_cookies import _decrypt_value
from d2rprice.fetch import Fetcher


class EdgeCookieTests(unittest.TestCase):
    def test_chromium_v10_cookie_decryption(self):
        host = ".dd373.com"
        key = os.urandom(32)
        nonce = os.urandom(12)
        value = b"session-cookie-value"
        plaintext = hashlib.sha256(host.encode("utf-8")).digest() + value
        ciphertext = AESGCM(key).encrypt(nonce, plaintext, None)
        encrypted = b"v10" + nonce + ciphertext
        self.assertEqual(
            _decrypt_value(encrypted, key, host),
            value.decode("ascii"),
        )

    def test_waf_page_is_not_written_to_cache(self):
        self.assertTrue(Fetcher._looks_like_waf(
            "<script>window._waf_is_mobile=false</script>"
        ))
        self.assertFalse(Fetcher._looks_like_waf("<html>normal page</html>"))


if __name__ == "__main__":
    unittest.main()
