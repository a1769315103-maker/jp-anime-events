# -*- coding: utf-8 -*-
"""
メディコス・エンタテインメント RSS 适配器（https://www.medicos-e.net/feed/）：
  - 覆盖东京（新宿・渋谷等）/ 大阪动漫 POP UP SHOP、限定周边贩卖与超像可动等手办新作；
  - 自动跳过公司公告（休業・発売延期・お詫び・営業時間変更），拉取详情页提取会期、会场与高清主视觉图。
"""

from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from typing import Any, Dict, List

from adapters.base import BaseAdapter
from models import (
    clean_event_title,
    extract_event_date_range_from_text,
    extract_hd_image_from_html,
    infer_prefecture_and_region,
    make_event_id,
    normalize_text,
    now_jst,
)

SKIP_NOTICE_KEYWORDS = [
    "休業", "お問い合わせ", "発売延期", "お詫び", "営業時間", "採用情報", "重要なお知らせ",
    "不具合", "交換対応", "配送遅延",
]


class MedicosAdapter(BaseAdapter):
    """メディコス公式 RSS（动漫 POP UP SHOP・限定周边・超像可动）。"""

    name = "メディコス"
    FEED_URL = "https://www.medicos-e.net/feed/"
    request_interval = 0.5

    def collect(self) -> List[Dict[str, Any]]:
        now = now_jst()
        updated = now.isoformat()
        today_str = now.strftime("%Y-%m-%d")

        xml_text = self.fetch_text(self.FEED_URL)
        root = ET.fromstring(xml_text)

        events: List[Dict[str, Any]] = []
        for item in root.findall(".//item")[:15]:
            raw_title = normalize_text(html.unescape(item.findtext("title") or ""))
            link = (item.findtext("link") or "").strip()
            raw_desc = item.findtext("description") or ""
            desc = normalize_text(html.unescape(re.sub(r"<[^>]+>", " ", raw_desc)))

            if not raw_title or not link:
                continue
            if any(kw in raw_title for kw in SKIP_NOTICE_KEYWORDS):
                continue

            is_figure = any(k in raw_title for k in ("超像可動", "スタチューレジェンド", "フィギュア", "スケール"))
            category = "figure" if is_figure else "exhibition"

            image_url = ""
            body_text = desc
            try:
                detail_html = self.fetch_text(link)
                image_url = extract_hd_image_from_html(detail_html, link)
                body_text = normalize_text(
                    html.unescape(re.sub(r"<[^>]+>", " ", detail_html))
                )[:2500]
            except Exception:
                pass

            full_text = f"{raw_title} {body_text}"
            event_date, event_end_date = extract_event_date_range_from_text(
                full_text, reference_year=now.year
            )
            if not event_date:
                m_single = re.search(
                    r"(20\d{2})年(\d{1,2})月(\d{1,2})日[^\n。]{0,12}?(?:より|から|開催|スタート|発売)",
                    full_text,
                )
                if m_single:
                    y, m, d = int(m_single.group(1)), int(m_single.group(2)), int(m_single.group(3))
                    if 1 <= m <= 12 and 1 <= d <= 31:
                        event_date = f"{y:04d}-{m:02d}-{d:02d}"
                        event_end_date = event_date
            if event_end_date and event_end_date < today_str:
                continue

            title = clean_event_title(raw_title)
            if not title:
                continue

            pref, region = infer_prefecture_and_region(full_text)
            venue = self._extract_venue(full_text, pref)
            event_id = make_event_id(title, event_date or "tbd", venue)

            tags = ["POP UP", "メディコス", "グッズ・物販"] if category == "exhibition" else ["フィギュア", "メディコス"]
            if "新宿" in full_text and "新宿" not in tags:
                tags.append("新宿")
            if "大阪" in full_text and "大阪" not in tags:
                tags.append("大阪")

            time_label = (
                f"{event_date}～{event_end_date}"
                if event_date and event_end_date and event_end_date != event_date
                else ("詳細は公式情報参照" if event_date else "会期未定")
            )

            events.append(
                {
                    "id": event_id,
                    "title": title,
                    "category": category,
                    "event_date": event_date,
                    "event_end_date": event_end_date or event_date,
                    "event_time": time_label,
                    "region": region,
                    "prefecture": pref,
                    "venue": venue,
                    "tags": tags[:6],
                    "cast": [],
                    "url": link,
                    "image_url": image_url,
                    "source": "メディコス",
                    "updated_at": updated,
                    "summary": (desc or title)[:180],
                    "search_text": f"{title} メディコス POP UP {body_text[:200]}",
                    "ticket_stages": [],
                }
            )

        return events

    def _extract_venue(self, text: str, pref: str) -> str:
        for known in (
            "MEDICOS SHOP新宿",
            "MEDICOS SHOP渋谷",
            "アベノラクバス",
            "新宿マルイ",
            "渋谷MODI",
            "なんばマルイ",
        ):
            if known in text:
                return known
        if pref and pref not in {"全国・オンライン", "未定"}:
            return f"{pref}（メディコス公式情報参照）"
        return "MEDICOS SHOP・公式オンライン"
