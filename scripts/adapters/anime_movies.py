# -*- coding: utf-8 -*-
"""アニメハック 映画公開スケジュール (anime.eiga.com/movie/rel/YYYYMM/) 采集适配器。"""

from __future__ import annotations

import html
import re
from typing import Any, Dict, List, Tuple
from urllib.parse import urljoin

from adapters.base import BaseAdapter
from models import (
    clean_event_title,
    make_event_id,
    normalize_text,
    now_jst,
)


class AnimeMovieAdapter(BaseAdapter):
    """
    采集日本未来 5 个月（当月 + 未来 4 个月）的动画电影剧场公开排期，
    统一归入独立分类 `movie`（アニメ映画）。
    """

    name = "アニメハック映画"
    BASE_ORIGIN = "https://anime.eiga.com"
    MONTHS_AHEAD = 5
    request_interval = 0.6

    def collect(self) -> List[Dict[str, Any]]:
        now = now_jst()
        updated = now.isoformat()
        today_str = now.strftime("%Y-%m-%d")

        months: List[Tuple[int, int]] = []
        y, m = now.year, now.month
        for _ in range(self.MONTHS_AHEAD):
            months.append((y, m))
            m += 1
            if m > 12:
                m = 1
                y += 1

        results: List[Dict[str, Any]] = []
        seen_urls: set[str] = set()
        success_months = 0

        for year, month in months:
            url = f"{self.BASE_ORIGIN}/movie/rel/{year:04d}{month:02d}/"
            try:
                page_html = self.fetch_text(url)
                success_months += 1
            except Exception:
                continue

            # 每个上映日块 <div class="scheListWrap"> 内含上映日期与该日公开作品列表
            wraps = re.split(r'<div[^>]+class="[^"]*scheListWrap[^"]*"[^>]*>', page_html, flags=re.I)
            for block in wraps[1:]:
                date_m = re.search(r"(\d{4})年(\d{1,2})月(\d{1,2})日", block)
                if not date_m:
                    continue
                event_date = f"{int(date_m.group(1)):04d}-{int(date_m.group(2)):02d}-{int(date_m.group(3)):02d}"
                if event_date < today_str:
                    continue

                li_blocks = re.findall(r"<li[^>]*>(.*?)</li>", block, re.I | re.S)
                for li in li_blocks:
                    link_m = re.search(
                        r'<a[^>]+href="(?P<href>/movie/\d+/)"[^>]*>(?P<inner>.*?)</a>',
                        li,
                        re.I | re.S,
                    )
                    if not link_m:
                        continue
                    ev_url = urljoin(self.BASE_ORIGIN, link_m.group("href"))
                    if ev_url in seen_urls:
                        continue

                    # 优先取文字标题（通常在 <p class="scheListTtl"> 或 img alt）
                    ttl_m = re.search(
                        r'<(?:p|h\d|div)[^>]*class="[^"]*(?:Ttl|Title|ttl|title)[^"]*"[^>]*>(.*?)</(?:p|h\d|div)>',
                        li,
                        re.I | re.S,
                    )
                    if ttl_m:
                        raw_title = html.unescape(re.sub(r"<[^>]+>", " ", ttl_m.group(1)))
                    else:
                        alt_m = re.search(r'alt="([^"]{2,100})"', li, re.I)
                        raw_title = (
                            html.unescape(alt_m.group(1))
                            if alt_m
                            else html.unescape(re.sub(r"<[^>]+>", " ", link_m.group("inner")))
                        )

                    title = clean_event_title(raw_title)
                    if len(title) < 2:
                        continue

                    seen_urls.add(ev_url)
                    plain_li = normalize_text(html.unescape(re.sub(r"<[^>]+>", " ", li)))
                    summary = plain_li.replace(title, "").strip()[:180]
                    event_id = make_event_id(title, event_date, "全国ロードショー")

                    results.append(
                        {
                            "id": event_id,
                            "title": title,
                            "category": "movie",
                            "event_date": event_date,
                            "event_end_date": event_date,
                            "event_time": "全国ロードショー",
                            "region": "全国・その他",
                            "prefecture": "全国・オンライン",
                            "venue": "全国の映画館（劇場公開）",
                            "tags": ["アニメ映画", "劇場公開"],
                            "cast": [],
                            "url": ev_url,
                            "source": self.name,
                            "updated_at": updated,
                            "summary": summary or f"{event_date} 公開予定のアニメ映画",
                            "search_text": f"{title} {plain_li}"[:400],
                            "ticket_stages": [],
                        }
                    )

        if success_months == 0:
            raise RuntimeError("アニメハック映画公開スケジュールの取得に失敗しました")

        return results
