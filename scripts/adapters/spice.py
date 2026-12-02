# -*- coding: utf-8 -*-
"""SPICE (イープラス公式エンタメメディア) 动漫游戏 & 活动二级专属频道适配器。"""

from __future__ import annotations

import html
import re
from typing import Any, Dict, List
from urllib.parse import urljoin

from adapters.base import BaseAdapter
from models import (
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

EVENT_HINTS = [
    "イベント", "ライブ", "コンサート", "ツアー", "展示", "展覧会", "原画展",
    "チケット", "先行", "一般発売", "舞台", "ミュージカル", "朗読劇", "上映会",
    "トーク", "フェス", "公演", "開催", "ポップアップ", "コラボ", "アニメ", "声優",
]


class SpiceAdapter(BaseAdapter):
    """
    直接抓取 e+ 旗下官方媒体 SPICE 的二级专属分类页：
      - https://spice.eplus.jp/articles/animation_or_game（アニメ・ゲーム）
      - https://spice.eplus.jp/articles/event_or_leisure（イベント・レジャー）
    进入文章正文提取精确多阶段票务受付时间线与 e+ 购票链接。
    """

    name = "SPICE (e+)"
    ORIGIN = "https://spice.eplus.jp"
    CATEGORY_URLS = [
        "https://spice.eplus.jp/articles/animation_or_game",
        "https://spice.eplus.jp/articles/event_or_leisure",
    ]
    MAX_ARTICLES = 24

    def collect(self) -> List[Dict[str, Any]]:
        updated = now_jst().isoformat()
        current_year = now_jst().year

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
                r'<a[^>]+href="(?P<href>/articles/\d+)"[^>]*>(?P<inner>.*?)</a>',
                page_html,
                re.IGNORECASE | re.DOTALL,
            ):
                url = urljoin(self.ORIGIN, m.group("href"))
                if url in seen:
                    continue
                title = normalize_text(html.unescape(re.sub(r"<[^>]+>", " ", m.group("inner"))))
                if len(title) < 6:
                    continue
                if not any(kw in title for kw in EVENT_HINTS):
                    continue
                seen.add(url)
                candidates.append((url, title))
                if len(candidates) >= self.MAX_ARTICLES:
                    break
            if len(candidates) >= self.MAX_ARTICLES:
                break

        if success_pages == 0:
            raise RuntimeError("SPICE カテゴリの取得に失敗しました")

        events: List[Dict[str, Any]] = []
        for url, fallback_title in candidates:
            try:
                art_html = self.fetch_text(url)
                ev = self._parse_article(url, fallback_title, art_html, updated, current_year)
                if ev:
                    events.append(ev)
            except Exception:
                continue

        return events

    def _parse_article(
        self, url: str, fallback_title: str, page_html: str, updated: str, current_year: int
    ) -> Dict[str, Any] | None:
        h1_m = re.search(r"<h1[^>]*>(.*?)</h1>", page_html, re.IGNORECASE | re.DOTALL)
        title = (
            normalize_text(html.unescape(re.sub(r"<[^>]+>", " ", h1_m.group(1))))
            if h1_m
            else fallback_title
        )
        if not title:
            return None

        cleaned = re.sub(
            r"<(script|style|noscript)[^>]*>.*?</\1>", " ", page_html, flags=re.IGNORECASE | re.DOTALL
        )
        plain = normalize_text(html.unescape(re.sub(r"<[^>]+>", "\n", cleaned)))

        # 尽量从正文提取 e+ 直达购票链接
        eplus_m = re.search(r'href="(https?://eplus\.jp/[^"]+)"', page_html)
        ticket_url = eplus_m.group(1) if eplus_m else url

        date_m = re.search(
            r"(?:開催日|開催期間|会期|公演日|日程)[^0-9]{0,16}(?:(20\d{2})\s*年\s*)?(\d{1,2})\s*月\s*(\d{1,2})\s*日",
            plain,
        ) or re.search(r"(20\d{2})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日", plain)

        if date_m:
            y = int(date_m.group(1)) if date_m.group(1) else current_year
            mo, d = int(date_m.group(2)), int(date_m.group(3))
            if not date_m.group(1) and mo < now_jst().month - 2:
                y += 1
            event_date = f"{y:04d}-{mo:02d}-{d:02d}"
        else:
            event_date = now_jst().strftime("%Y-%m-%d")

        venue_m = re.search(r"(?:会場|場所|開催場所)\s*[:：]?\s*([^\n。]{2,45})", plain)
        venue = normalize_text(venue_m.group(1)) if venue_m else ""
        pref, region = infer_prefecture_and_region(f"{venue} {title}", plain[:1000])
        if not venue:
            venue = pref if pref != "未定" else "公式記事参照"

        category = infer_category(title, plain[:500])
        event_id = make_event_id(title, event_date)
        stages = parse_ticket_stages_from_text(
            plain, ticket_url, reference_year=current_year, event_id=event_id, event_date=event_date
        )

        tags: List[str] = []
        for qm in re.finditer(r"[『「]([^』」]{2,20})[』」]", title):
            t = qm.group(1).strip()
            if t and t not in tags:
                tags.append(t)
        if not tags:
            tags.append("SPICE")

        cast = extract_cast_from_text(plain, limit=20)
        return {
            "id": event_id,
            "title": title,
            "category": category,
            "event_date": event_date,
            "event_end_date": event_date,
            "event_time": "詳細はSPICE・イープラス参照",
            "region": region,
            "prefecture": pref,
            "venue": venue,
            "tags": tags[:8],
            "cast": cast,
            "url": ticket_url,
            "image_url": extract_hd_image_from_html(page_html, url),
            "source": self.name,
            "updated_at": updated,
            "summary": "",
            "search_text": extract_search_snippet(plain, max_len=450),
            "ticket_stages": stages,
        }
