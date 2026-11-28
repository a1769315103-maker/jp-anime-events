# -*- coding: utf-8 -*-
"""日本人物类手办新作・预约情报采集适配器（fig速 RSS + 電撃ホビーウェブ RSS）。"""

from __future__ import annotations

import email.utils
import html
import re
import xml.etree.ElementTree as ET
from datetime import timedelta
from typing import Any, Dict, List, Tuple

from adapters.base import BaseAdapter
from models import (
    JST,
    clean_event_title,
    make_event_id,
    normalize_text,
    now_jst,
)

# 人物类手办（含比例手办、可动手办、景品、一番赏手办）白名单
FIGURE_INCLUDE_KEYWORDS = [
    "フィギュア", "スケール", "美少女", "男・美少年", "可動フィギュア",
    "ねんどろいど", "FIGMA", "POP UP PARADE", "S.H.FIGUARTS", "超像可動",
    "プライズ", "クレーンゲーム景品", "景品", "一番くじ", "1/7", "1/8", "1/6", "1/4",
    "バニー", "デフォルメフィギュア", "スタチュー",
]

# 严格排除：高达拼装、机甲、食玩、扭蛋、特摄、成人向与电商促销杂讯
FIGURE_EXCLUDE_KEYWORDS = [
    "ガンダム", "ガンプラ", "ロボット", "ロボ魂", "プラモ", "プラモデル",
    "超合金", "メタルビルド", "METAL BUILD", "HG ", "MG ", "RG ", "PG ",
    "食玩", "ガチャ", "カプセルトイ", "仮面ライダー", "ウルトラマン", "戦隊",
    "特撮", "ゴジラ", "トランスフォーマー", "ミニ四駆", "ゾイド", "ZOIDS",
    "アダルトフィギュア", "R18", "R-18", "Amazonセール", "ブラックフライデー",
    "Kindle本", "ワンフェス", "入場券", "福袋",
]


class FigureAdapter(BaseAdapter):
    """
    从 fig速 与 電撃ホビーウェブ 官方 RSS 采集最新人物类手办（含比例/可动/景品/一番赏手办）
    预约与发售情报，统一归入独立分类 `figure`（フィギュア）。
    """

    name = "fig速・電撃ホビー"
    FEEDS: List[Tuple[str, str]] = [
        ("fig速", "https://figsoku.net/feed"),
        ("電撃ホビー", "https://hobby.dengeki.com/feed/"),
    ]
    MAX_PER_FEED = 25

    def collect(self) -> List[Dict[str, Any]]:
        now = now_jst()
        updated = now.isoformat()
        today_str = now.strftime("%Y-%m-%d")

        results: List[Dict[str, Any]] = []
        seen_urls: set[str] = set()
        success_feeds = 0

        for src_label, feed_url in self.FEEDS:
            try:
                xml_text = self.fetch_text(feed_url)
                root = ET.fromstring(xml_text)
                success_feeds += 1
            except Exception:
                continue

            count = 0
            for item in root.findall(".//item"):
                if count >= self.MAX_PER_FEED:
                    break
                raw_title = (item.findtext("title") or "").strip()
                link = (item.findtext("link") or "").strip()
                pub_raw = (item.findtext("pubDate") or "").strip()
                desc_raw = (item.findtext("description") or "").strip()
                cats = [normalize_text(c.text or "") for c in item.findall("category") if c.text]

                if not raw_title or not link or link in seen_urls:
                    continue

                title = clean_event_title(html.unescape(raw_title))
                desc_clean = normalize_text(html.unescape(re.sub(r"<[^>]+>", " ", desc_raw)))
                judge_text = f"{title} {' '.join(cats)} {desc_clean[:120]}".upper()

                # 先排除高达/机甲/食玩/扭蛋/特摄/成人/促销
                if any(ex.upper() in judge_text for ex in FIGURE_EXCLUDE_KEYWORDS):
                    continue
                # 再确认属于人物类手办
                if not any(inc.upper() in judge_text for inc in FIGURE_INCLUDE_KEYWORDS):
                    continue

                pub_date_str = self._parse_pub_date(pub_raw) or today_str
                event_date, time_label = self._extract_release_or_pub_date(
                    f"{title} {desc_clean[:200]}", pub_date_str, now.year
                )
                if event_date < today_str:
                    event_date = today_str

                seen_urls.add(link)
                tags = ["フィギュア"]
                for c in cats:
                    if c and c not in {"News", "ニュース"} and c not in tags:
                        tags.append(c)
                tags = tags[:6]

                event_id = make_event_id(title, event_date, src_label)
                results.append(
                    {
                        "id": event_id,
                        "title": title,
                        "category": "figure",
                        "event_date": event_date,
                        "event_end_date": event_date,
                        "event_time": time_label,
                        "region": "全国・その他",
                        "prefecture": "全国・オンライン",
                        "venue": "全国ホビーショップ・オンライン通販",
                        "tags": tags,
                        "cast": [],
                        "url": link,
                        "source": src_label,
                        "updated_at": updated,
                        "summary": desc_clean[:180],
                        "search_text": f"{title} {' '.join(cats)} {desc_clean[:220]}"[:400],
                        "ticket_stages": [],
                    }
                )
                count += 1

        if success_feeds == 0:
            raise RuntimeError("フィギュアRSS（fig速・電撃ホビー）の取得に失敗しました")

        return results

    def _parse_pub_date(self, raw: str) -> str:
        if not raw:
            return ""
        try:
            dt = email.utils.parsedate_to_datetime(raw)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=JST)
            return dt.astimezone(JST).strftime("%Y-%m-%d")
        except Exception:
            return ""

    def _extract_release_or_pub_date(
        self, text: str, fallback_ymd: str, base_year: int
    ) -> Tuple[str, str]:
        # 优先识别明确年月日（如 2027年1月15日発売 / 2026年12月10日予約開始）
        m_full = re.search(
            r"(20\d{2})年(\d{1,2})月(\d{1,2})日\s*(発売|予約|販売|締切|発送)?",
            text,
        )
        if m_full:
            y, mo, d = int(m_full.group(1)), int(m_full.group(2)), int(m_full.group(3))
            suffix = m_full.group(4) or "予定"
            if 1 <= mo <= 12 and 1 <= d <= 31:
                return f"{y:04d}-{mo:02d}-{d:02d}", f"{mo}/{d} {suffix}"

        # 其次识别发售月份（如 2027年5月発売予定 / 2026年12月予約開始予定）
        m_ym = re.search(r"(20\d{2})年(\d{1,2})月\s*(発売|予約|発送|登場)?", text)
        if m_ym:
            y, mo = int(m_ym.group(1)), int(m_ym.group(2))
            suffix = m_ym.group(3) or "発売予定"
            if 1 <= mo <= 12:
                return f"{y:04d}-{mo:02d}-01", f"{y}年{mo}月{suffix}"

        # 识别当日发售/预约开始标签
        if "本日発売" in text:
            return fallback_ymd, "本日発売"
        if "予約開始" in text or "予約受付中" in text:
            return fallback_ymd, "予約受付中"
        if "彩色原型" in text or "原型公開" in text:
            return fallback_ymd, "新作発表・原型公開"

        return fallback_ymd, "新作・予約情報"
