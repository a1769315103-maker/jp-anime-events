# -*- coding: utf-8 -*-
"""原画展.info (https://gengaten.info/) 全国漫画・动画原画展/企画展适配器。"""

from __future__ import annotations

import html
import re
from typing import Any, Dict, List
from urllib.parse import urljoin

from adapters.base import BaseAdapter
from models import (
    clean_event_title,
    infer_prefecture_and_region,
    make_event_id,
    normalize_text,
    now_jst,
    upgrade_hd_image_url,
)


class GengatenAdapter(BaseAdapter):
    """抓取 原画展.info 首页全部近期与未来原画展/展覧会（Cocoon 主题 <a> 包裹 <article>）。"""

    name = "原画展.info"
    BASE_URL = "https://gengaten.info/"

    def collect(self) -> List[Dict[str, Any]]:
        page_html = self.fetch_text(self.BASE_URL)
        updated = now_jst().isoformat()
        today_str = now_jst().strftime("%Y-%m-%d")
        events: List[Dict[str, Any]] = []
        seen_urls = set()

        # Cocoon 主题结构：<a href="https://gengaten.info/..." ...><article ...>...</article></a>
        card_pattern = re.compile(
            r'<a[^>]+href="(?P<href>https?://gengaten\.info/[^"]+)"[^>]*>\s*<article[^>]*>(?P<art>.*?)</article>\s*</a>',
            re.IGNORECASE | re.DOTALL,
        )

        for m in card_pattern.finditer(page_html):
            ev_url = urljoin(self.BASE_URL, html.unescape(m.group("href")))
            if ev_url in seen_urls or "/category/" in ev_url or "/tag/" in ev_url:
                continue

            block = m.group("art")
            h_m = re.search(r"<h[1-4][^>]*>(.*?)</h[1-4]>", block, re.IGNORECASE | re.DOTALL)
            raw_title = (
                html.unescape(re.sub(r"<[^>]+>", " ", h_m.group(1)))
                if h_m
                else html.unescape(re.sub(r"<[^>]+>", " ", block))[:80]
            )
            plain = normalize_text(html.unescape(re.sub(r"<[^>]+>", " ", block)))

            title_part = re.split(r"[：:]\s*20\d{2}年", raw_title)[0]
            title = clean_event_title(title_part)
            if len(title) < 4:
                continue

            range_m = re.search(
                r"(20\d{2})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日"
                r"(?:\s*[（(][月火水木金土日祝][）)])?"
                r"(?:\s*[〜～~\-ー－]\s*(?:(20\d{2})\s*年\s*)?(?:(\d{1,2})\s*月\s*)?(\d{1,2})\s*日)?",
                plain,
            )
            if not range_m:
                continue

            y1, mo1, d1 = int(range_m.group(1)), int(range_m.group(2)), int(range_m.group(3))
            event_date = f"{y1:04d}-{mo1:02d}-{d1:02d}"
            if range_m.group(6):
                mo2 = int(range_m.group(5)) if range_m.group(5) else mo1
                d2 = int(range_m.group(6))
                y2 = int(range_m.group(4)) if range_m.group(4) else (y1 + 1 if (mo2, d2) < (mo1, d1) else y1)
                event_end_date = f"{y2:04d}-{mo2:02d}-{d2:02d}"
            else:
                event_end_date = event_date

            if event_end_date < today_str:
                continue

            seen_urls.add(ev_url)
            img_m = re.search(r'<img[^>]+(?:data-src|src)="([^"]+)"', block, re.I)
            img_url = upgrade_hd_image_url(urljoin(self.BASE_URL, html.unescape(img_m.group(1)))) if img_m else ""
            pref, region = infer_prefecture_and_region(title, plain[:300])
            venue = pref if pref != "未定" else "会場は詳細ページ参照"
            event_id = make_event_id(title, event_date)

            tags: List[str] = ["原画展"]
            for qm in re.finditer(r"[『「]([^』」]{2,20})[』」]", plain[:200]):
                t = qm.group(1).strip()
                if t and t not in tags:
                    tags.append(t)

            events.append(
                {
                    "id": event_id,
                    "title": title,
                    "category": "exhibition",
                    "event_date": event_date,
                    "event_end_date": event_end_date,
                    "event_time": "会期・開館時間は公式参照",
                    "region": region,
                    "prefecture": pref,
                    "venue": venue,
                    "tags": tags[:8],
                    "cast": [],
                    "url": ev_url,
                    "image_url": img_url,
                    "source": self.name,
                    "updated_at": updated,
                    "summary": plain[:140],
                    "search_text": plain[:350],
                    "ticket_stages": [],
                }
            )

        return events
