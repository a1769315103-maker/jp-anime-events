# -*- coding: utf-8 -*-
"""ゲーマーズ (gamers.co.jp) 门店活动・声优签售/お渡し会一手源适配器。"""

from __future__ import annotations

import html
import re
from typing import Any, Dict, List
from urllib.parse import urljoin

from adapters.base import BaseAdapter
from models import (
    clean_event_title,
    extract_cast_from_text,
    extract_search_snippet,
    infer_category,
    infer_prefecture_and_region,
    make_event_id,
    normalize_text,
    now_jst,
    parse_ticket_stages_from_text,
)


class GamersAdapter(BaseAdapter):
    """抓取 ゲーマーズ 官方イベント・フェア列表与最新活动详情页（覆盖 LoveLive/BanG Dream/声优门店活动）。"""

    name = "ゲーマーズ"
    LIST_URL = "https://www.gamers.co.jp/contents/event_fair/list.php"
    ORIGIN = "https://www.gamers.co.jp"
    MAX_DETAILS = 18
    request_interval = 0.7

    def collect(self) -> List[Dict[str, Any]]:
        list_html = self.fetch_text(self.LIST_URL)
        updated = now_jst().isoformat()
        now = now_jst()
        today_str = now.strftime("%Y-%m-%d")

        raw_links = re.findall(r'href="(/contents/event_fair/detail\.php\?id=\d+)"', list_html)
        urls: List[str] = []
        seen = set()
        for href in raw_links:
            u = urljoin(self.ORIGIN, href)
            if u not in seen:
                seen.add(u)
                urls.append(u)

        events: List[Dict[str, Any]] = []
        for u in urls[: self.MAX_DETAILS]:
            try:
                art_html = self.fetch_text(u)
                ev = self._parse_detail(u, art_html, updated, now.year, today_str)
                if ev:
                    events.append(ev)
            except Exception:
                continue

        return events

    def _parse_detail(
        self, url: str, page_html: str, updated: str, current_year: int, today_str: str
    ) -> Dict[str, Any] | None:
        h1_m = re.search(r"<h1[^>]*>(.*?)</h1>", page_html, re.IGNORECASE | re.DOTALL)
        t_m = re.search(r"<title>(.*?)</title>", page_html, re.IGNORECASE | re.DOTALL)
        raw_t = (
            html.unescape(re.sub(r"<[^>]+>", " ", h1_m.group(1)))
            if h1_m
            else (html.unescape(t_m.group(1)) if t_m else "")
        )
        title = clean_event_title(re.sub(r"\s*[｜|]\s*ゲーマーズ.*$", "", raw_t))
        if len(title) < 4:
            return None

        cleaned = re.sub(
            r"<(script|style|noscript)[^>]*>.*?</\1>", " ", page_html, flags=re.IGNORECASE | re.DOTALL
        )
        plain = normalize_text(html.unescape(re.sub(r"<[^>]+>", "\n", cleaned)))

        date_m = re.search(
            r"(?:開催日|開催期間|日時)[^0-9]{0,16}(?:(20\d{2})\s*年\s*)?(\d{1,2})\s*月\s*(\d{1,2})\s*日",
            plain,
        ) or re.search(r"(20\d{2})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日", plain)
        if not date_m:
            return None
        y = int(date_m.group(1)) if date_m.group(1) else current_year
        mo, d = int(date_m.group(2)), int(date_m.group(3))
        if not date_m.group(1) and mo < now_jst().month - 2:
            y += 1
        event_date = f"{y:04d}-{mo:02d}-{d:02d}"
        if event_date < today_str:
            return None

        venue_m = re.search(r"(?:開催場所|会場|対象店舗)\s*[:：]?\s*([^\n。]{2,45})", plain)
        venue = normalize_text(venue_m.group(1)) if venue_m else "ゲーマーズ対象店舗"
        pref, region = infer_prefecture_and_region(f"{venue} {title}", plain[:900])

        cast = extract_cast_from_text(plain, limit=20)
        category = infer_category(title, f"{' '.join(cast)} ゲーマーズ イベント")
        event_id = make_event_id(title, event_date)
        stages = parse_ticket_stages_from_text(
            plain, url, reference_year=current_year, event_id=event_id, event_date=event_date
        )

        tags: List[str] = ["ゲーマーズ"]
        for qm in re.finditer(r"[『「]([^』」]{2,20})[』」]", title):
            t = qm.group(1).strip()
            if t and t not in tags:
                tags.append(t)

        return {
            "id": event_id,
            "title": title,
            "category": category,
            "event_date": event_date,
            "event_end_date": event_date,
            "event_time": "開演・応募詳細はゲーマーズ公式参照",
            "region": region,
            "prefecture": pref,
            "venue": venue,
            "tags": tags[:8],
            "cast": cast,
            "url": url,
            "source": self.name,
            "updated_at": updated,
            "summary": "",
            "search_text": extract_search_snippet(plain, max_len=450),
            "ticket_stages": stages,
        }
