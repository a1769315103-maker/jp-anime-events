# -*- coding: utf-8 -*-
"""Eventernote (eventernote.com) 公开声优/演唱会活动列表适配器。"""

from __future__ import annotations

import html
import re
from typing import Any, Dict, List
from urllib.parse import urljoin

from adapters.base import BaseAdapter
from models import (
    infer_category,
    infer_prefecture_and_region,
    make_event_id,
    normalize_text,
    now_jst,
    upgrade_hd_image_url,
)


class EventernoteAdapter(BaseAdapter):
    """抓取 Eventernote 近期即将举办的公开活动搜索页。"""

    name = "Eventernote"
    SEARCH_URL = "https://www.eventernote.com/events/search?year={year}&month={month}&limit=30"

    def collect(self) -> List[Dict[str, Any]]:
        now = now_jst()
        events: List[Dict[str, Any]] = []
        updated = now.isoformat()

        # 抓取当月与次月的公开活动列表
        targets = [(now.year, now.month)]
        next_y, next_m = (now.year + 1, 1) if now.month == 12 else (now.year, now.month + 1)
        targets.append((next_y, next_m))

        for year, month in targets:
            url = self.SEARCH_URL.format(year=year, month=month)
            page_html = self.fetch_text(url)
            events.extend(self._parse_list_page(page_html, updated))

        return events

    def _parse_list_page(self, page_html: str, updated: str) -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        # 切分每个活动块（Eventernote 常见列表项 <li class="clearfix">）
        blocks = re.split(r'<li[^>]*class="[^"]*clearfix[^"]*"[^>]*>', page_html)
        for block in blocks[1:]:
            link_m = re.search(
                r'<a[^>]+href="(?P<href>/events/\d+)"[^>]*>(?P<title>.*?)</a>',
                block,
                re.IGNORECASE | re.DOTALL,
            )
            if not link_m:
                continue

            ev_url = urljoin("https://www.eventernote.com", link_m.group("href"))
            title = normalize_text(html.unescape(re.sub(r"<[^>]+>", " ", link_m.group("title"))))
            if len(title) < 3:
                continue

            date_m = re.search(r"(20\d{2})-(\d{2})-(\d{2})", block)
            if not date_m:
                continue
            event_date = date_m.group(0)

            venue_m = re.search(
                r'<a[^>]+href="/places/\d+"[^>]*>(.*?)</a>',
                block,
                re.IGNORECASE | re.DOTALL,
            )
            venue = (
                normalize_text(html.unescape(re.sub(r"<[^>]+>", " ", venue_m.group(1))))
                if venue_m
                else "会場未定"
            )

            actors: List[str] = []
            for am in re.finditer(
                r'<a[^>]+href="/actors/[^"]+"[^>]*>(.*?)</a>',
                block,
                re.IGNORECASE | re.DOTALL,
            ):
                actor = normalize_text(html.unescape(re.sub(r"<[^>]+>", " ", am.group(1))))
                if actor and actor not in actors:
                    actors.append(actor)
                if len(actors) >= 20:
                    break

            time_m = re.search(r"(開場[^<]{2,24}|開演[^<]{2,20})", block)
            event_time = normalize_text(html.unescape(time_m.group(1))) if time_m else "時間は公式情報参照"

            pref, region = infer_prefecture_and_region(f"{venue} {title}")
            img_m = re.search(r'<img[^>]+src="(https?://[^"]+\.(?:jpg|jpeg|png|webp)[^"]*)"', block, re.I)
            img_url = upgrade_hd_image_url(html.unescape(img_m.group(1))) if img_m else ""
            category = infer_category(
                title,
                extra_text=" ".join(actors),
                source=self.name,
                venue=venue,
                cast=actors,
            )
            event_id = make_event_id(title, event_date, venue)

            results.append(
                {
                    "id": event_id,
                    "title": title,
                    "category": category,
                    "event_date": event_date,
                    "event_end_date": event_date,
                    "event_time": event_time,
                    "region": region,
                    "prefecture": pref,
                    "venue": venue,
                    "tags": actors[:8] or ["声優イベント"],
                    "cast": actors,
                    "url": ev_url,
                    "image_url": img_url,
                    "source": self.name,
                    "updated_at": updated,
                    "summary": "",
                    "search_text": " ".join(actors),
                    "ticket_stages": [],
                }
            )

        return results
