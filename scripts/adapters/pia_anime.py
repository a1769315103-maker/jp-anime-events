# -*- coding: utf-8 -*-
"""チケットぴあ アニメ公式ジャンル (https://t.pia.jp/anime/) 适配器。"""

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


class PiaAnimeAdapter(BaseAdapter):
    """
    抓取 チケットぴあ 官方动漫专区（t.pia.jp/anime/）全部活动与详情页，
    直接提取ぴあ原生多阶段先行抽选 / 一般发售时间线、场馆与都道府県。
    """

    name = "チケットぴあ"
    INDEX_URL = "https://t.pia.jp/anime/"
    MAX_DETAILS = 45
    request_interval = 0.7

    def collect(self) -> List[Dict[str, Any]]:
        index_html = self.fetch_text(self.INDEX_URL)
        updated = now_jst().isoformat()
        current_year = now_jst().year

        # 收集 /pia/event/event.do?eventBundleCd=... 链接
        raw_links = re.findall(
            r'href="(https?://t\.pia\.jp/pia/event/event\.do\?[^"]+|/pia/event/event\.do\?[^"]+)"',
            index_html,
            re.IGNORECASE,
        )
        urls: List[str] = []
        seen = set()
        for raw in raw_links:
            u = html.unescape(urljoin("https://t.pia.jp", raw)).replace("http://", "https://")
            if u not in seen:
                seen.add(u)
                urls.append(u)

        events: List[Dict[str, Any]] = []
        for u in urls[: self.MAX_DETAILS]:
            try:
                detail_html = self.fetch_text(u)
                ev = self._parse_detail(u, detail_html, updated, current_year)
                if ev:
                    events.append(ev)
            except Exception:
                continue

        return events

    def _parse_detail(
        self, url: str, page_html: str, updated: str, current_year: int
    ) -> Dict[str, Any] | None:
        # ぴあ详情页标题常在 <title> 或 og:title
        og_m = re.search(
            r'<meta[^>]+property="og:title"[^>]+content="([^"]+)"', page_html, re.IGNORECASE
        )
        t_m = re.search(r"<title>(.*?)</title>", page_html, re.IGNORECASE | re.DOTALL)
        raw_title = og_m.group(1) if og_m else (t_m.group(1) if t_m else "")
        title = normalize_text(html.unescape(raw_title))
        # 去除尾部站名后缀
        title = re.sub(r"\s*[｜|]\s*チケットぴあ.*$", "", title).strip()
        title = re.sub(r"のチケット情報.*$", "", title).strip()
        if len(title) < 3:
            return None

        cleaned = re.sub(
            r"<(script|style|noscript)[^>]*>.*?</\1>", " ", page_html, flags=re.IGNORECASE | re.DOTALL
        )
        plain = normalize_text(html.unescape(re.sub(r"<[^>]+>", "\n", cleaned)))

        # 提取公演日（YYYY/M/D 或 YYYY年M月D日）
        date_m = re.search(r"(20\d{2})[/年](\d{1,2})[/月](\d{1,2})", plain)
        if date_m:
            y, mo, d = int(date_m.group(1)), int(date_m.group(2)), int(date_m.group(3))
            event_date = f"{y:04d}-{mo:02d}-{d:02d}"
        else:
            event_date = now_jst().strftime("%Y-%m-%d")

        # 提取场馆和都道府県（优先从场馆与标题识别，避免导航栏「北海道」误判）
        venue_m = re.search(r"(?:会場|開催場所)\s*[:：]\s*([^\n]{2,45})", plain)
        venue_raw = normalize_text(venue_m.group(1)) if venue_m else ""
        if any(bad in venue_raw for bad in ["メニュー", "ログイン", "検索", "一覧", "公演などに関する"]):
            venue_raw = ""
        pref, region = infer_prefecture_and_region(f"{venue_raw} {title}", plain[:1200])
        venue = venue_raw or (pref if pref != "未定" else "チケットぴあ詳細参照")

        category = infer_category(title, plain[:500])
        event_id = make_event_id(title, event_date)
        stages = parse_ticket_stages_from_text(
            plain, url, reference_year=current_year, event_id=event_id, event_date=event_date
        )

        tags: List[str] = ["チケットぴあ"]
        for qm in re.finditer(r"[『「]([^』」]{2,20})[』」]", title):
            t = qm.group(1).strip()
            if t and t not in tags:
                tags.append(t)

        cast = extract_cast_from_text(plain, limit=20)
        return {
            "id": event_id,
            "title": title,
            "category": category,
            "event_date": event_date,
            "event_end_date": event_date,
            "event_time": "開演・受付詳細はぴあ参照",
            "region": region,
            "prefecture": pref,
            "venue": venue,
            "tags": tags[:8],
            "cast": cast,
            "url": url,
            "image_url": extract_hd_image_from_html(page_html, url),
            "source": self.name,
            "updated_at": updated,
            "summary": "",
            "search_text": extract_search_snippet(plain, max_len=450),
            "ticket_stages": stages,
        }
