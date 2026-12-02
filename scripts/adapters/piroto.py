# -*- coding: utf-8 -*-
"""ピロト (piro-to.com) 官方 Atom Feed 声优・アニソン・动漫活动适配器。"""

from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from typing import Any, Dict, List

from adapters.base import BaseAdapter
from models import (
    clean_event_title,
    infer_category,
    infer_prefecture_and_region,
    make_event_id,
    normalize_text,
    now_jst,
)

# 仅保留明确动漫/声优/アニソン/同人/2.5次元/展示类活动，剔除泛「ライブ/コンサート/ゲーム」以免抓入亲子音乐会或搞笑艺人
ANIME_INCLUDE_WORDS = [
    "アニメ", "声優", "アニソン", "漫画", "マンガ", "原画展", "コミック", "同人", "即売会",
    "コミケ", "コミティア", "コスプレ", "VTuber", "ボカロ", "初音ミク", "ラブライブ", "バンドリ",
    "アイマス", "ホロライブ", "にじさんじ", "朗読劇", "舞台挨拶", "上映会", "2.5次元",
    "ファンミーティング", "リリースイベント", "お渡し会", "アニメイト", "ゲーマーズ",
]

NON_ANIME_EXCLUDE_WORDS = [
    "おはなし会", "あかちゃん", "幼児", "乳幼児", "子育て", "読み聞かせ", "図書館",
    "離乳食", "ベビー", "ママ", "親子ヨガ", "親子のための", "愛の光キッズ", "健康相談",
    "介護", "就職説明会", "弦楽四重奏", "ハンドベル", "チャリティー", "募金", "芸人", "ソロライブ",
]


class PirotoAdapter(BaseAdapter):
    """通过官方公开 Atom Feed（1次请求获取100条）合规采集带日期/开演时间/场馆的动漫声优活动。"""

    name = "ピロト"
    FEED_URL = "https://piro-to.com/feed/events.xml"

    def collect(self) -> List[Dict[str, Any]]:
        xml_text = self.fetch_text(self.FEED_URL)
        root = ET.fromstring(xml_text)
        updated = now_jst().isoformat()
        today_str = now_jst().strftime("%Y-%m-%d")
        events: List[Dict[str, Any]] = []

        for elem in root.iter():
            if not elem.tag.endswith("entry"):
                continue

            raw_title = ""
            summary = ""
            link = ""
            for child in elem:
                tag = child.tag.split("}")[-1].lower()
                if tag == "title" and not raw_title:
                    raw_title = (child.text or "").strip()
                elif tag == "summary" and not summary:
                    summary = (child.text or "").strip()
                elif tag == "link" and not link:
                    link = (child.attrib.get("href") or child.text or "").strip()

            title = clean_event_title(html.unescape(raw_title))
            summary_clean = normalize_text(html.unescape(summary))
            if not title or not link:
                continue

            combined = f"{title} {summary_clean}"
            if any(bad in combined for bad in NON_ANIME_EXCLUDE_WORDS):
                continue
            if not any(kw.lower() in combined.lower() for kw in ANIME_INCLUDE_WORDS):
                continue

            # summary 典型格式：活动名・2026年12月20日 14:00〜・会场名
            date_m = re.search(r"(20\d{2})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日", summary_clean)
            if not date_m:
                continue
            event_date = f"{int(date_m.group(1)):04d}-{int(date_m.group(2)):02d}-{int(date_m.group(3)):02d}"
            if event_date < today_str:
                continue

            time_m = re.search(r"(\d{1,2}:\d{2}\s*[〜～~]?)", summary_clean)
            event_time = time_m.group(1).strip() if time_m else "時間は公式情報参照"

            # 取最后一个「・」后的部分作为场馆名
            parts = [p.strip() for p in summary_clean.split("・") if p.strip()]
            venue = parts[-1] if len(parts) >= 3 else "会場は公式参照"

            pref, region = infer_prefecture_and_region(f"{venue} {title}", summary_clean)
            category = infer_category(title, summary_clean)
            event_id = make_event_id(title, event_date, venue)

            tags: List[str] = []
            for qm in re.finditer(r"[『「]([^』」]{2,20})[』」]", title):
                t = qm.group(1).strip()
                if t and t not in tags:
                    tags.append(t)
            if not tags:
                tags.append("ピロト")

            events.append(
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
                    "tags": tags[:8],
                    "cast": [],
                    "url": link,
                    "source": self.name,
                    "updated_at": updated,
                    "summary": summary_clean[:140],
                    "search_text": summary_clean[:300],
                    "ticket_stages": [],
                }
            )

        return events
