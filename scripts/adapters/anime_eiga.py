# -*- coding: utf-8 -*-
"""アニメハック (anime.eiga.com) イベントカレンダー全量按月采集适配器。"""

from __future__ import annotations

import html
import re
from typing import Any, Dict, List, Tuple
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

# アニメハック官方图标 alt 分类到本应用分类的精准映射
ANIMEHACK_TAG_CATEGORY = {
    "ライブ": "live",
    "コンサート": "live",
    "音楽": "live",
    "トーク": "seiyu",
    "トークショー": "seiyu",
    "朗読劇": "seiyu",
    "サイン会": "seiyu",
    "お渡し会": "seiyu",
    "舞台挨拶": "stage",
    "上映会": "stage",
    "舞台": "stage",
    "展示": "exhibition",
    "展示会": "exhibition",
    "コラボ": "exhibition",
    # 「総合イベント」不硬编码为 other，交由多信号 infer_category 按标题/场馆/出演者细分
}


class AnimeHackAdapter(BaseAdapter):
    """
    全量采集 アニメハック「イベントカレンダー」未来 6 个月（当月 + 未来 5 个月）的全部活动。
    - 列表阶段：直接解析 /event/cal/YYYYMM/ 的整月日历表格（仅 6 次请求即可拿到数百场活动）
    - 增强阶段：对近期热门/高价值活动抽样抓取详情页，补齐精确场馆、都道府県、出演声优与多阶段票务时间线
    """

    name = "アニメハック"
    BASE_ORIGIN = "https://anime.eiga.com"
    MONTHS_AHEAD = 6
    DETAIL_ENRICH_LIMIT = 70  # 深度补抓详情页配额（优先未来3天以后的正式售票活动）
    request_interval = 0.65   # 保持礼貌限速同时缩短全量详情抓取耗时

    def collect(self) -> List[Dict[str, Any]]:
        now = now_jst()
        updated = now.isoformat()
        today_str = now.strftime("%Y-%m-%d")

        # 生成当月及未来 5 个月的 YYYYMM 列表
        months: List[Tuple[int, int]] = []
        y, m = now.year, now.month
        for _ in range(self.MONTHS_AHEAD):
            months.append((y, m))
            m += 1
            if m > 12:
                m = 1
                y += 1

        event_map: Dict[str, Dict[str, Any]] = {}
        success_months = 0

        for year, month in months:
            cal_url = f"{self.BASE_ORIGIN}/event/cal/{year:04d}{month:02d}/"
            try:
                cal_html = self.fetch_text(cal_url)
                success_months += 1
                month_events = self._parse_calendar_page(cal_html, updated, today_str)
                for ev in month_events:
                    # 同一活动多日举办时，合并日期区间（保留最早 event_date 与最晚 event_end_date）
                    url_key = ev["url"]
                    if url_key in event_map:
                        existing = event_map[url_key]
                        if ev["event_date"] < existing["event_date"]:
                            existing["event_date"] = ev["event_date"]
                        if ev["event_end_date"] > existing["event_end_date"]:
                            existing["event_end_date"] = ev["event_end_date"]
                    else:
                        event_map[url_key] = ev
            except Exception:
                continue

        if success_months == 0:
            raise RuntimeError("アニメハックのイベントカレンダー取得に失敗しました")

        events = list(event_map.values())
        # 优先补抓：1) 未来 3 天以后的正式活动；2) 日历页被截断带 ... 的长标题；3) live/seiyu
        from datetime import timedelta
        future_threshold = (now + timedelta(days=3)).strftime("%Y-%m-%d")
        events.sort(
            key=lambda e: (
                0 if (e["title"].endswith("...") or e["title"].endswith("…")) else 1,
                0 if e["event_date"] >= future_threshold else 1,
                0 if e["category"] in {"live", "seiyu"} else 1,
                e["event_date"],
            )
        )

        enriched = 0
        for ev in events:
            if enriched >= self.DETAIL_ENRICH_LIMIT:
                break
            try:
                detail_html = self.fetch_text(ev["url"])
                self._enrich_from_detail(ev, detail_html)
                enriched += 1
            except Exception:
                continue

        return events

    def _parse_calendar_page(
        self, page_html: str, updated: str, today_str: str
    ) -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        # 每个日期单元格 <td> 内含 <a class="date" href="/event/day/YYYYMMDD/"> 与 <ul class="calEveList">
        td_blocks = re.findall(r"<td[^>]*>(.*?)</td>", page_html, re.IGNORECASE | re.DOTALL)
        for td in td_blocks:
            day_m = re.search(r'/event/day/(\d{4})(\d{2})(\d{2})/', td)
            if not day_m:
                continue
            event_date = f"{day_m.group(1)}-{day_m.group(2)}-{day_m.group(3)}"
            if event_date < today_str:
                continue

            li_blocks = re.findall(r"<li[^>]*>(.*?)</li>", td, re.IGNORECASE | re.DOTALL)
            for li in li_blocks:
                link_m = re.search(
                    r'<a[^>]+href="(?P<href>/event/\d+/)"[^>]*>(?P<title>.*?)</a>',
                    li,
                    re.IGNORECASE | re.DOTALL,
                )
                if not link_m:
                    continue
                ev_url = urljoin(self.BASE_ORIGIN, link_m.group("href"))
                title = normalize_text(html.unescape(re.sub(r"<[^>]+>", " ", link_m.group("title"))))
                if len(title) < 2:
                    continue

                time_m = re.search(
                    r'<span[^>]*class="[^"]*calEveTime[^"]*"[^>]*>(.*?)</span>',
                    li,
                    re.IGNORECASE | re.DOTALL,
                )
                event_time = (
                    normalize_text(html.unescape(re.sub(r"<[^>]+>", " ", time_m.group(1))))
                    if time_m
                    else "時間は公式情報参照"
                )
                if event_time and re.match(r"^\d{1,2}:\d{2}$", event_time):
                    event_time = f"{event_time}〜"

                tag_m = re.search(r'<img[^>]+alt="([^"]+)"', li, re.IGNORECASE)
                raw_tag = normalize_text(html.unescape(tag_m.group(1))) if tag_m else ""

                # 根据官方标签 + 标题综合判断活动类别
                category = ANIMEHACK_TAG_CATEGORY.get(raw_tag) or infer_category(title, raw_tag)
                pref, region = infer_prefecture_and_region(title)
                event_id = make_event_id(title, event_date)

                tags = [raw_tag] if raw_tag else []
                for qm in re.finditer(r"[『「]([^』」]{2,20})[』」]", title):
                    t = qm.group(1).strip()
                    if t and t not in tags:
                        tags.append(t)

                results.append(
                    {
                        "id": event_id,
                        "title": title,
                        "category": category,
                        "event_date": event_date,
                        "event_end_date": event_date,
                        "event_time": event_time or "時間は公式情報参照",
                        "region": region,
                        "prefecture": pref,
                        "venue": "会場は詳細ページ参照",
                        "tags": tags or ["アニメイベント"],
                        "url": ev_url,
                        "source": self.name,
                        "updated_at": updated,
                        "summary": "",
                        "ticket_stages": [],
                    }
                )
        return results

    def _enrich_from_detail(self, ev: Dict[str, Any], page_html: str) -> None:
        """从详情页补齐完整标题（日历页长标题可能带...）、场馆、都道府県、出演者与多阶段票务时间。"""
        h1_m = re.search(r"<h1[^>]*>(.*?)</h1>", page_html, re.IGNORECASE | re.DOTALL)
        if h1_m:
            full_title = normalize_text(html.unescape(re.sub(r"<[^>]+>", " ", h1_m.group(1))))
            if len(full_title) >= len(ev["title"].rstrip(".…")):
                ev["title"] = full_title

        cleaned = re.sub(
            r"<(script|style|noscript)[^>]*>.*?</\1>", " ", page_html, flags=re.IGNORECASE | re.DOTALL
        )
        plain = normalize_text(html.unescape(re.sub(r"<[^>]+>", "\n", cleaned)))
        # 截断侧边栏与页脚推荐（「話題のアニメ」「新着イベント」「関連ニュース」），避免误抓其他活动日期
        for stop_marker in ["チケット発売前日やイベント前日にアラート", "話題のアニメ", "新着イベント", "関連ニュース"]:
            cut = plain.find(stop_marker)
            if cut > 200:
                plain = plain[:cut]

        venue_m = re.search(r"(?:会場|開催場所)\s*[:：]?\s*([^\n]{2,48})", plain)
        if venue_m:
            venue = normalize_text(venue_m.group(1))
            if venue and venue not in {"未定", "その他"}:
                ev["venue"] = venue

        pref, region = infer_prefecture_and_region(f"{ev['venue']} {ev['title']}", plain[:600])
        if pref != "未定":
            ev["prefecture"] = pref
            ev["region"] = region

        cast = extract_cast_from_text(plain, limit=20)
        if cast:
            ev["cast"] = cast
            tags = list(ev.get("tags") or [])
            for p in cast[:6]:
                if p not in tags:
                    tags.append(p)
            ev["tags"] = tags[:10]

        ev["search_text"] = extract_search_snippet(plain, max_len=450)
        img_url = extract_hd_image_from_html(page_html, ev.get("url", ""))
        if img_url:
            ev["image_url"] = img_url

        # 拿到完整 h1 标题、场馆与出演者后，若当前为 other 则重新按多信号精准分类
        if ev.get("category") in {"", "other"}:
            ev["category"] = infer_category(
                ev["title"],
                extra_text=" ".join(ev.get("tags") or []),
                source=self.name,
                venue=ev.get("venue", ""),
                cast=ev.get("cast") or [],
            )

        ref_year = int(ev["event_date"][:4]) if re.match(r"^\d{4}", ev["event_date"]) else now_jst().year
        stages = parse_ticket_stages_from_text(
            plain, ev["url"], reference_year=ref_year, event_id=ev["id"], event_date=ev["event_date"]
        )
        if stages:
            ev["ticket_stages"] = stages
