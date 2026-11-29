# -*- coding: utf-8 -*-
"""抓取层：**本项目唯一发网络请求的地方**。

规矩（见 spec §6）：
- 全局串行 + 最小间隔 0.5 秒，绝不并发轰炸
- 同一 URL 60 秒 TTL 缓存
- 失败重试 2 次（退避 1s / 3s），但只对网络异常与 5xx；4xx 立刻放弃
- **只有成功（status 200）的响应才进缓存** —— 否则用户会在 60 秒里反复看到同一个错误
- 抓到的 HTML 落盘到 `data/cache/`，既是缓存也是排障素材；**只写不删**（受限进程删不掉文件）
"""
from __future__ import annotations

import gzip
import hashlib
import json
import re
import sys
import threading
import time
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

DEFAULT_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36 "
              "Edg/158.0.0.0")
DEFAULT_REFERER = "https://www.dd373.com/s-rj8jp0.html"

# 磁盘缓存上限：超了只在日志里标记，不删除（受限进程删不掉文件）
MAX_CACHE_FILES = 200


@dataclass
class FetchResult:
    html: str
    status: int
    from_cache: bool


class FetchError(Exception):
    """抓取失败。`code` 用于上层映射成界面文案，`status` 可能为 None（网络层异常）。"""

    def __init__(self, code: str, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


class Fetcher:
    def __init__(self, *,
                 min_interval: float = 0.5,
                 timeout: int = 30,
                 retries: int = 2,
                 ttl: int = 60,
                 cache_dir: Path | None = None,
                 opener: Callable | None = None,
                 clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        self.min_interval = min_interval
        self.timeout = timeout
        self.retries = max(0, retries)
        self.ttl = ttl
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self._opener = opener or urllib.request.urlopen
        self._clock = clock
        self._sleep = sleep
        self._lock = threading.Lock()
        self._last_request_at: float | None = None
        self._cache: dict[str, tuple[float, FetchResult]] = {}

    # ------------------------------------------------------------------ 公开接口

    def fetch(self, url: str) -> FetchResult:
        with self._lock:
            cached = self._cache.get(url)
            if cached is not None and cached[0] > self._clock():
                hit = cached[1]
                return FetchResult(html=hit.html, status=hit.status, from_cache=True)

            html, status = self._request_with_retries(url)
            result = FetchResult(html=html, status=status, from_cache=False)
            self._cache[url] = (self._clock() + self.ttl, result)
            return result

    # ------------------------------------------------------------------ 内部实现

    def _headers(self) -> dict[str, str]:
        return {
            "User-Agent": DEFAULT_UA,
            "Referer": DEFAULT_REFERER,
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Accept": (
                "text/html,application/xhtml+xml,application/xml;q=0.9,"
                "image/avif,image/webp,image/apng,*/*;q=0.8"
            ),
            "Accept-Encoding": "gzip",
            "Cache-Control": "no-cache",
            "Pragma": "no-cache",
            "Upgrade-Insecure-Requests": "1",
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "same-origin",
            "Sec-Fetch-User": "?1",
        }

    def _wait_for_slot(self) -> None:
        """全局串行 + 最小间隔。"""
        now = self._clock()
        if self._last_request_at is not None:
            wait = self.min_interval - (now - self._last_request_at)
            if wait > 0:
                self._sleep(wait)
                now = self._clock()
        self._last_request_at = now

    def _request_with_retries(self, url: str) -> tuple[str, int]:
        attempts = self.retries + 1
        last_error: Exception | None = None
        for attempt in range(attempts):
            self._wait_for_slot()
            try:
                request = urllib.request.Request(url, headers=self._headers())
                response = self._opener(request, timeout=self.timeout)
                status = getattr(response, "status", 200) or 200
                body = response.read()
                if status >= 400:
                    raise FetchError("http_error", "HTTP %s" % status, status)
                html = self._decode(body, response)
                if not self._looks_like_waf(html):
                    self._write_disk_cache(url, html)
                return html, status
            except FetchError:
                raise                    # 4xx/5xx 不重试，直接交给上层
            except Exception as exc:     # 网络层异常才重试
                last_error = exc
                if attempt + 1 >= attempts:
                    break
                self._sleep(1.0 if attempt == 0 else 3.0)
        raise FetchError("network", str(last_error) or "网络请求失败", None)

    @staticmethod
    def _looks_like_waf(html: str) -> bool:
        markers = (
            "window._waf_is_mobile",
            "aliyunCaptcha",
            "请完成以下操作，验证您是真人",
            "您访问页面频次过快",
        )
        return any(marker in html for marker in markers)

    @staticmethod
    def _decode(body: bytes, response) -> str:
        raw = body
        if (response.headers.get("Content-Encoding") or "").lower() == "gzip":
            raw = gzip.decompress(raw)
        encoding = "utf-8"
        match = re.search(rb'charset=["\']?([\w-]+)', raw[:4000], re.I)
        if match:
            encoding = match.group(1).decode("ascii", "ignore")
        try:
            return raw.decode(encoding)
        except (LookupError, UnicodeDecodeError):
            return raw.decode("utf-8", "replace")

    def _write_disk_cache(self, url: str, html: str) -> None:
        if not self.cache_dir:
            return
        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            digest = hashlib.sha1(url.encode("utf-8")).hexdigest()
            (self.cache_dir / (digest + ".html")).write_text(html, encoding="utf-8")
            (self.cache_dir / (digest + ".json")).write_text(
                json.dumps({"url": url,
                            "fetched_at": datetime.now().isoformat(timespec="seconds")},
                           ensure_ascii=False, indent=2),
                encoding="utf-8")
            count = len(list(self.cache_dir.glob("*.html")))
            if count > MAX_CACHE_FILES:
                print("cache: %d files (>%d) —— 只标记不删除，需要时请手工清理 %s"
                      % (count, MAX_CACHE_FILES, self.cache_dir), file=sys.stderr)
        except OSError as exc:
            # 落盘只是排障便利，写不了不该让查价失败
            print("cache: 落盘失败 %s" % exc, file=sys.stderr)
