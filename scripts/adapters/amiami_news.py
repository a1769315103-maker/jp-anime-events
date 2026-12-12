# -*- coding: utf-8 -*-
"""
あみあみニュース RSS 适配器（https://news.amiami.jp/feed）：
  - 依托 RSS 原生 <category> 标签精准分流：
    * フィギュア -> category='figure'（过滤高达/机甲/特摄/R18/食玩扭蛋，保留所有人物类手办）
    * グッズ / イベント -> category='exhibition'（展示・物販・同人：动漫周边、限定立牌/服饰/POP UP）
  - 礼貌拉取文章详情页提取高清官图、发售月/活动会期与预约受付阶段。
"""

from __future__ import annotations

import email.utils
import html
import re
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from adapters.base import BaseAdapter
from adapters.figures import FIGURE_EXCLUDE_KEYWORDS
from models import (
    JST,
    clean_event_title,
    extract_event_date_range_from_text,
    extract_hd_image_from_html,
    infer_prefecture_and_region,
    make_event_id,
    make_stage_id,
    normalize_text,
    now_jst,
)

GOODS_EXCLUDE_KEYWORDS = [
    "ガンダム", "ガンプラ", "プラモデル", "プラモ", "超合金", "ロボット",
    "仮面ライダー", "ウルトラマン", "戦隊", "特撮", "ゴジラ", "トランスフォーマー",
    "ミニ四駆", "ゾイド", "ZOIDS", "工具", "塗料", "R18", "R-18", "アダルト",
    "トレカ", "TCG", "ヴァイスシュヴァルツ", "カードゲーム", "ボードゲーム",
    "ランキング", "大賞", "フォトレビュー", "撮り下ろしレビュー",
]


class AmiamiNewsAdapter(BaseAdapter):
    """あみあみニュース RSS（手办 + 动漫周边双覆盖）。"""

    name = "あみあみニュース"
    FEED_URL = "https://news.amiami.jp/feed"
    MAX_DETAIL_FETCH = 25
    request_interval = 0.45

    def collect(self) -> List[Dict[str, Any]]:
        now = now_jst()
        updated = now.isoformat()
        today_str = now.strftime("%Y-%m-%d")

        xml_text = self.fetch_text(self.FEED_URL)
        root = ET.fromstring(xml_text)

        events: List[Dict[str, Any]] = []
        fetched_details = 0
        consecutive_errors = 0

        for item in root.findall(".//item")[:30]:
            raw_title = normalize_text(html.unescape(item.findtext("title") or ""))
            link = (item.findtext("link") or "").strip()
            pub_raw = (item.findtext("pubDate") or "").strip()
            raw_desc = item.findtext("description") or ""
            desc = normalize_text(html.unescape(re.sub(r"<[^>]+>", " ", raw_desc)))
            cats = [normalize_text(c.text or "") for c in item.findall("category") if c.text]

            if not raw_title or not link:
                continue

            is_figure = "フィギュア" in cats or "フィギュア" in raw_title
            is_goods_or_event = any(c in cats for c in ("グッズ", "イベント", "ホビー")) or any(
                k in raw_title for k in ("グッズ", "アクリルスタンド", "POP UP", "ポップアップ", "フェア", "コラボ", "Tシャツ")
            )

            if not is_figure and not is_goods_or_event:
                continue

            combined = f"{raw_title} {desc} {' '.join(cats)}"
            up = combined.upper()
            if is_figure:
                if any(ex.upper() in up for ex in FIGURE_EXCLUDE_KEYWORDS) or any(
                    nw in raw_title for nw in ("大賞", "ランキング", "フォトレビュー", "撮り下ろしレビュー", "特集")
                ):
                    continue
                category = "figure"
            else:
                if any(ex.upper() in up for ex in GOODS_EXCLUDE_KEYWORDS):
                    continue
                category = "exhibition"

            pub_dt = self._parse_rfc822_dt(pub_raw) or now

            # 礼貌抓取文章详情页拿高清官图、准确发售月/会期与预约时间；连续遇 3 次 403/拦截即礼貌停止
            image_url = ""
            body_text = desc
            if fetched_details < self.MAX_DETAIL_FETCH and consecutive_errors < 3:
                try:
                    detail_html = self.fetch_text(link)
                    fetched_details += 1
                    consecutive_errors = 0
                    image_url = extract_hd_image_from_html(detail_html, link)
                    body_m = re.search(
                        r'<div[^>]+class=["\'][^"\']*(?:entry-content|article-body|post-content)[^"\']*["\'][^>]*>(.*?)</div>',
                        detail_html,
                        re.S | re.I,
                    )
                    if body_m:
                        body_text = normalize_text(
                            html.unescape(re.sub(r"<[^>]+>", " ", body_m.group(1)))
                        )[:2200]
                    else:
                        body_text = normalize_text(
                            html.unescape(re.sub(r"<[^>]+>", " ", detail_html))
                        )[:2200]
                except Exception:
                    consecutive_errors += 1

            full_text = f"{raw_title} {body_text}"
            event_date, event_end_date, time_label = self._extract_dates(
                full_text, category, now
            )
            if event_end_date and event_end_date < today_str:
                continue

            title = clean_event_title(raw_title)
            if not title:
                continue

            pref, region = infer_prefecture_and_region(full_text) if category == "exhibition" else ("全国・オンライン", "全国・その他")
            venue = "あみあみ・全国アニメショップ" if pref == "全国・オンライン" else f"{pref}（あみあみニュース掲載）"

            event_id = make_event_id(title, event_date or "tbd", "あみあみニュース")
            stages = self._extract_preorder_stages(full_text, pub_dt, event_id, link, now)

            tags = ["フィギュア" if category == "figure" else "グッズ・物販", "あみあみ"]
            for c in cats:
                if c not in {"トピックス", "その他", "フィギュア", "グッズ", "ホビー"} and c not in tags:
                    tags.append(c)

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
                    "source": "あみあみニュース",
                    "updated_at": updated,
                    "summary": (desc or title)[:180],
                    "search_text": f"{title} {' '.join(cats)} {body_text[:200]}",
                    "ticket_stages": stages,
                }
            )

        return events

    def _parse_rfc822_dt(self, raw: str) -> Optional[datetime]:
        if not raw:
            return None
        try:
            dt = email.utils.parsedate_to_datetime(raw)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=JST)
            return dt.astimezone(JST)
        except Exception:
            return None

    def _extract_dates(
        self, text: str, category: str, now: datetime
    ) -> Tuple[str, str, str]:
        # 1) 优先匹配「YYYY年M月D日」发售日
        m_full = re.search(r"(20\d{2})年(\d{1,2})月(\d{1,2})日\s*(?:頃)?\s*(?:発売|発送|販売開始)", text)
        if m_full:
            y, m, d = int(m_full.group(1)), int(m_full.group(2)), int(m_full.group(3))
            if 1 <= m <= 12 and 1 <= d <= 31:
                ymd = f"{y:04d}-{m:02d}-{d:02d}"
                return ymd, ymd, f"{y}年{m}月{d}日発売予定"

        # 2) 活动会期（非手办）
        if category != "figure":
            st, ed = extract_event_date_range_from_text(text, reference_year=now.year)
            if st:
                return st, ed or st, f"{st}～{ed}" if ed and ed != st else "詳細は公式情報参照"

        # 3) 发售年月（如「2027年8月発売予定」）
        m_ym = re.search(r"(20\d{2})年(\d{1,2})月(?:上旬|中旬|下旬|頃)?\s*(?:発売|発送|お届け)", text)
        if m_ym:
            y, m = int(m_ym.group(1)), int(m_ym.group(2))
            if 1 <= m <= 12:
                ymd = f"{y:04d}-{m:02d}-28"
                return ymd, ymd, f"{y}年{m}月発売予定"

        return "", "", "発売時期未定" if category == "figure" else "日程未定"

    def _extract_preorder_stages(
        self,
        text: str,
        pub_dt: datetime,
        event_id: str,
        url: str,
        now: datetime,
    ) -> List[Dict[str, Any]]:
        stages: List[Dict[str, Any]] = []
        end_m = re.search(
            r"(?:(?P<y>20\d{2})年)?(?P<m>\d{1,2})月(?P<d>\d{1,2})日[^\n。]{0,10}?(?:まで予約|予約締切|受注終了|締切)",
            text,
        )
        if end_m:
            mo, da = int(end_m.group("m")), int(end_m.group("d"))
            yr = int(end_m.group("y")) if end_m.group("y") else (
                now.year + (1 if now.month >= 11 and mo <= 4 else 0)
            )
            try:
                ed_dt = datetime(yr, mo, da, 23, 59, tzinfo=JST)
                stages.append(
                    {
                        "id": make_stage_id(event_id, "予約受付", pub_dt.isoformat()),
                        "name": "予約受付",
                        "start_at": pub_dt.isoformat(),
                        "end_at": ed_dt.isoformat(),
                        "result_at": None,
                        "url": url,
                    }
                )
                return stages
            except ValueError:
                pass

        if any(k in text for k in ("予約受付中", "予約開始", "案内開始", "受注開始")):
            stages.append(
                {
                    "id": make_stage_id(event_id, "予約受付", pub_dt.isoformat()),
                    "name": "予約受付",
                    "start_at": pub_dt.isoformat(),
                    "end_at": None,
                    "result_at": None,
                    "url": url,
                }
            )
        return stages
