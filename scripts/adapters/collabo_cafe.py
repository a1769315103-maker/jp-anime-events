# -*- coding: utf-8 -*-
"""コラボカフェ (collabo-cafe.com/events/category/event/) 动漫展/原画展/线下活动适配器。"""

from __future__ import annotations

import html
import re
from typing import Any, Dict, List

from adapters.base import BaseAdapter
from models import (
    extract_cast_from_text,
    extract_search_snippet,
    infer_category,
    infer_prefecture_and_region,
    make_event_id,
    normalize_text,
    now_jst,
    parse_ticket_stages_from_text,
)


class CollaboCafeAdapter(BaseAdapter):
    """抓取 コラボカフェ 活动/原画展/展示会二级分类页（专门覆盖动漫展、原画展、舞台挨拶、POP UP）。"""

    name = "コラボカフェ"
    CATEGORY_URL = "https://collabo-cafe.com/events/category/event/"
    MAX_LIST = 35
    DETAIL_ENRICH_LIMIT = 25
    request_interval = 0.7

    def collect(self) -> List[Dict[str, Any]]:
        page_html = self.fetch_text(self.CATEGORY_URL)
        updated = now_jst().isoformat()
        current_year = now_jst().year

        # 提取文章卡片链接与标题
        candidates: List[tuple[str, str]] = []
        seen = set()
        for m in re.finditer(
            r'<a[^>]+href="(?P<url>https://collabo-cafe\.com/events/collabo/[^"]+)"[^>]*>(?P<inner>.*?)</a>',
            page_html,
            re.IGNORECASE | re.DOTALL,
        ):
            u = m.group("url")
            if u in seen:
                continue
            title = normalize_text(html.unescape(re.sub(r"<[^>]+>", " ", m.group("inner"))))
            if len(title) < 8:
                continue
            seen.add(u)
            candidates.append((u, title))
            if len(candidates) >= self.MAX_LIST:
                break

        events: List[Dict[str, Any]] = []
        enriched = 0
        for u, title in candidates:
            date_m = re.search(r"(?:(20\d{2})\s*年\s*)?(\d{1,2})\s*月\s*(\d{1,2})\s*日", title)
            if date_m:
                y = int(date_m.group(1)) if date_m.group(1) else current_year
                mo, d = int(date_m.group(2)), int(date_m.group(3))
                if not date_m.group(1) and mo < now_jst().month - 2:
                    y += 1
                event_date = f"{y:04d}-{mo:02d}-{d:02d}"
            else:
                event_date = now_jst().strftime("%Y-%m-%d")

            pref, region = infer_prefecture_and_region(title)
            venue = pref if pref != "未定" else "会場は詳細ページ参照"
            stages: List[Dict[str, Any]] = []
            cast: List[str] = []
            search_text = ""

            if enriched < self.DETAIL_ENRICH_LIMIT:
                try:
                    art_html = self.fetch_text(u)
                    cleaned = re.sub(
                        r"<(script|style|noscript)[^>]*>.*?</\1>",
                        " ",
                        art_html,
                        flags=re.IGNORECASE | re.DOTALL,
                    )
                    plain = normalize_text(html.unescape(re.sub(r"<[^>]+>", "\n", cleaned)))
                    cast = extract_cast_from_text(plain, limit=20)
                    search_text = extract_search_snippet(plain, max_len=450)
                    v_m = re.search(r"(?:開催場所|会場)\s*[:：]?\s*([^\n。]{2,42})", plain)
                    if v_m:
                        venue = normalize_text(v_m.group(1))
                    p2, r2 = infer_prefecture_and_region(f"{venue} {title}", plain[:800])
                    if p2 != "未定":
                        pref, region = p2, r2
                    d2 = re.search(
                        r"(?:開催期間|開催日|会期)[^0-9]{0,16}(?:(20\d{2})\s*年\s*)?(\d{1,2})\s*月\s*(\d{1,2})\s*日",
                        plain,
                    )
                    if d2:
                        yy = int(d2.group(1)) if d2.group(1) else current_year
                        event_date = f"{yy:04d}-{int(d2.group(2)):02d}-{int(d2.group(3)):02d}"
                    stages = parse_ticket_stages_from_text(
                        plain,
                        u,
                        reference_year=current_year,
                        event_id=make_event_id(title, event_date),
                        event_date=event_date,
                    )
                    enriched += 1
                except Exception:
                    pass

            category = infer_category(title, "展示会 イベント")
            event_id = make_event_id(title, event_date)

            tags: List[str] = []
            for qm in re.finditer(r"[『「]([^』」]{2,20})[』」]", title):
                t = qm.group(1).strip()
                if t and t not in tags:
                    tags.append(t)
            if not tags:
                tags.append("アニメ展示会")

            events.append(
                {
                    "id": event_id,
                    "title": title,
                    "category": category,
                    "event_date": event_date,
                    "event_end_date": event_date,
                    "event_time": "詳細は記事・公式参照",
                    "region": region,
                    "prefecture": pref,
                    "venue": venue,
                    "tags": tags[:8],
                    "cast": cast,
                    "url": u,
                    "source": self.name,
                    "updated_at": updated,
                    "summary": "",
                    "search_text": search_text,
                    "ticket_stages": stages,
                }
            )

        return events
