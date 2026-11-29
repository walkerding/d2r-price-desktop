from __future__ import annotations

import hashlib
import os
import sys
import unittest
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

sys.path.insert(0, str(Path(__file__).resolve().parent / "vendor"))

from edge_cookies import _decrypt_value
from d2rprice.channels.dd373 import parser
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

    def test_rate_limit_page_is_classified_as_rate_limited(self):
        html = (
            "<html><body>您访问页面频次过快，若您有高频次访问请求，"
            "请使用接口访问。</body></html>"
        )
        self.assertTrue(parser.parse_page_state(html).looks_like_captcha)
        self.assertTrue(Fetcher._looks_like_waf(html))


if __name__ == "__main__":
    unittest.main()
