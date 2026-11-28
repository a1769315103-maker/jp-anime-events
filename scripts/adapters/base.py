# -*- coding: utf-8 -*-
"""数据采集适配器基类与合规 HTTP 请求封装（纯标准库实现）。"""

from __future__ import annotations

import gzip
import time
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

DEFAULT_USER_AGENT = (
    "AniEventJPBot/1.0 (+https://github.com/; anime event aggregator; polite rate-limited)"
)


class BaseAdapter(ABC):
    """所有日本活动数据源适配器的统一抽象基类。"""

    name: str = "base"
    request_interval: float = 1.2  # 合规请求间隔（秒）
    timeout: int = 18

    def __init__(self) -> None:
        self._last_request_ts: float = 0.0

    def fetch_text(self, url: str, extra_headers: Optional[Dict[str, str]] = None) -> str:
        """带限速、gzip 解压与统一 User-Agent 的安全 HTTP GET 请求。"""
        elapsed = time.time() - self._last_request_ts
        if elapsed < self.request_interval:
            time.sleep(self.request_interval - elapsed)

        headers = {
            "User-Agent": DEFAULT_USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "ja,en-US;q=0.7,en;q=0.3",
            "Accept-Encoding": "gzip, deflate",
        }
        if extra_headers:
            headers.update(extra_headers)

        req = urllib.request.Request(url, headers=headers, method="GET")
        self._last_request_ts = time.time()

        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            raw = resp.read()
            encoding = (resp.headers.get("Content-Encoding") or "").lower()
            if "gzip" in encoding:
                raw = gzip.decompress(raw)
            charset = resp.headers.get_content_charset() or "utf-8"
            try:
                return raw.decode(charset, errors="replace")
            except LookupError:
                return raw.decode("utf-8", errors="replace")

    @abstractmethod
    def collect(self) -> List[Dict[str, Any]]:
        """采集并返回标准化的活动字典列表。失败时可抛异常，由主流程捕获并优雅降级。"""
        raise NotImplementedError
