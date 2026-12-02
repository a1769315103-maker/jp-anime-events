# -*- coding: utf-8 -*-
"""コラボカフェ (collabo-cafe.com/events/category/event/) 动漫展/原画展/线下活动适配器。"""

from __future__ import annotations

import html
import re
from typing import Any, Dict, List

from adapters.base import BaseAdapter
from models import (
    clean_event_title,
    extract_cast_from_text,
    extract_hd_image_from_html,
    extract_search_snippet,
    infer_category,
    infer_prefecture_and_region,
    make_event_id,
    normalize_text,
    now_jst,
    parse_ticket_stages_from_text,
)


class CollaboCafeAdapter(BaseAdapter):
    """抓取 コラボカフェ 活动/原画展/联动咖啡厅多页（专门覆盖动漫/游戏联动、POP UP、原画展）。"""

    name = "コラボカフェ"
    CATEGORY_URLS = [
        "https://collabo-cafe.com/events/category/event/",
        "https://collabo-cafe.com/events/category/event/page/2/",
        "https://collabo-cafe.com/events/category/event/page/3/",
        "https://collabo-cafe.com/events/category/cafe/",
        "https://collabo-cafe.com/events/category/cafe/page/2/",
    ]
    MAX_LIST = 80
    DETAIL_ENRICH_LIMIT = 50
    request_interval = 0.6

    def collect(self) -> List[Dict[str, Any]]:
        updated = now_jst().isoformat()
        current_year = now_jst().year

        # 聚合多分类及分页的文章卡片链接与标题
        candidates: List[tuple[str, str]] = []
        seen = set()
        success_pages = 0

        for cat_url in self.CATEGORY_URLS:
            try:
                page_html = self.fetch_text(cat_url)
                success_pages += 1
            except Exception:
                continue

            for m in re.finditer(
                r'<a[^>]+href="(?P<url>https://collabo-cafe\.com/events/collabo/[^"]+)"[^>]*>(?P<inner>.*?)</a>',
                page_html,
                re.IGNORECASE | re.DOTALL,
            ):
                u = m.group("url")
                if u in seen or "#" in u:
                    continue
                inner_html = m.group("inner")
                # 优先从卡片内 <h2> / <h3> / title 属性提取纯标题，避免把期间/编辑部简介混入标题
                heading_m = re.search(r"<h[1-4][^>]*>(.*?)</h[1-4]>", inner_html, re.IGNORECASE | re.DOTALL)
                raw_t = heading_m.group(1) if heading_m else inner_html
                title = clean_event_title(html.unescape(re.sub(r"<[^>]+>", " ", raw_t)))
                if len(title) < 6:
                    continue
                seen.add(u)
                candidates.append((u, title))
                if len(candidates) >= self.MAX_LIST:
                    break
            if len(candidates) >= self.MAX_LIST:
                break

        if success_pages == 0:
            raise RuntimeError("コラボカフェの記事一覧取得に失敗しました")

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
            image_url = ""

            if enriched < self.DETAIL_ENRICH_LIMIT:
                try:
                    art_html = self.fetch_text(u)
                    image_url = extract_hd_image_from_html(art_html, u)
                    # 优先用详情页 <h1> 替换列表标题，保证 100% 纯净完整
                    h1_m = re.search(r"<h1[^>]*>(.*?)</h1>", art_html, re.IGNORECASE | re.DOTALL)
                    if h1_m:
                        clean_h1 = clean_event_title(html.unescape(re.sub(r"<[^>]+>", " ", h1_m.group(1))))
                        if len(clean_h1) >= 4:
                            title = clean_h1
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
                    "image_url": image_url,
                    "source": self.name,
                    "updated_at": updated,
                    "summary": "",
                    "search_text": search_text,
                    "ticket_stages": stages,
                }
            )

        return events
