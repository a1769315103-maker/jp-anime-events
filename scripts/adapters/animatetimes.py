# -*- coding: utf-8 -*-
"""アニメ！アニメ！ / コミックナタリー / 音楽ナタリー 公开 RSS + 正文票务时间深度解析适配器。"""

from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Tuple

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

EVENT_TRIGGER_WORDS = [
    "イベント", "ライブ", "コンサート", "ツアー", "展示会", "展覧会", "原画展",
    "先行抽選", "先行受付", "チケット", "舞台挨拶", "上映会", "朗読劇", "ファンミーティング",
    "ポップアップ", "POP UP", "コラボカフェ", "フェス", "一般発売", "ミュージアム", "博覧会",
]

# 音楽ナタリー面向全音乐流派，仅保留与动漫/声优/VTuber/游戏相关的演出新闻
ANIME_MUSIC_FILTER = [
    "アニメ", "声優", "アニソン", "VTuber", "ホロライブ", "にじさんじ",
    "ラブライブ", "バンドリ", "BanG Dream", "アイマス", "アイドルマスター",
    "プロセカ", "ボカロ", "初音ミク", "ウマ娘", "ゲーム", "主題歌", "劇伴",
    "LiSA", "Aimer", "YOASOBI", "水瀬いのり", "花澤香菜", "宮野真守", "水樹奈々", "内田真礼",
]


class AnimeNewsRssAdapter(BaseAdapter):
    """
    采集日本三大高活跃度公开动漫/漫画/音乐资讯 Feed，
    并对命中的活动/展览/演唱会新闻抓取文章正文以精准提取多阶段票务受付时间线。
    """

    name = "アニメ・展示会ニュース"
    FEEDS: List[Tuple[str, str, bool]] = [
        # (显示来源名, Feed URL, 是否需要动漫音乐二次过滤)
        ("アニメ！アニメ！", "https://animeanime.jp/rss/index.rdf", False),
        ("コミックナタリー", "https://natalie.mu/comic/feed/news", False),
        ("音楽ナタリー", "https://natalie.mu/music/feed/news", True),
    ]
    MAX_ARTICLE_FETCH_PER_FEED = 10

    def collect(self) -> List[Dict[str, Any]]:
        events: List[Dict[str, Any]] = []
        updated = now_jst().isoformat()
        current_year = now_jst().year
        success_count = 0

        for source_label, feed_url, need_anime_filter in self.FEEDS:
            try:
                xml_text = self.fetch_text(feed_url)
                success_count += 1
                events.extend(
                    self._parse_feed(xml_text, source_label, need_anime_filter, updated, current_year)
                )
            except Exception:
                continue

        if success_count == 0:
            raise RuntimeError("すべてのアニメニュースRSSの取得に失敗しました")

        return events

    def _extract_feed_entries(self, xml_text: str) -> List[Tuple[str, str, str]]:
        """兼容 RSS 1.0 (RDF)、RSS 2.0 与 Atom 1.0，返回 [(title, link, summary), ...]"""
        root = ET.fromstring(xml_text)
        entries: List[Tuple[str, str, str]] = []

        for elem in root.iter():
            tag_local = elem.tag.split("}")[-1].lower()
            if tag_local not in {"item", "entry"}:
                continue

            title = ""
            link = ""
            desc = ""
            for child in elem:
                c_tag = child.tag.split("}")[-1].lower()
                if c_tag == "title" and not title:
                    title = (child.text or "").strip()
                elif c_tag == "link" and not link:
                    link = (child.attrib.get("href") or child.text or "").strip()
                elif c_tag in {"description", "summary", "content"} and not desc:
                    desc = (child.text or "").strip()

            if title and link:
                entries.append((title, link, desc))
        return entries

    def _parse_feed(
        self,
        xml_text: str,
        source_label: str,
        need_anime_filter: bool,
        updated: str,
        current_year: int,
    ) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        entries = self._extract_feed_entries(xml_text)
        fetched_articles = 0

        for raw_title, link, raw_desc in entries:
            title = normalize_text(html.unescape(raw_title))
            desc = normalize_text(html.unescape(re.sub(r"<[^>]+>", " ", raw_desc)))
            combined = f"{title} {desc}"

            if not any(w in combined for w in EVENT_TRIGGER_WORDS):
                continue
            if need_anime_filter and not any(k.lower() in combined.lower() for k in ANIME_MUSIC_FILTER):
                continue

            # 抓取文章正文，提取精确举办日期、场馆和多阶段票务时间线
            article_text = combined
            image_url = ""
            if fetched_articles < self.MAX_ARTICLE_FETCH_PER_FEED:
                try:
                    art_html = self.fetch_text(link)
                    image_url = extract_hd_image_from_html(art_html, link)
                    # 去除 script/style 后提取纯文本
                    cleaned_html = re.sub(
                        r"<(script|style|noscript)[^>]*>.*?</\1>", " ", art_html, flags=re.IGNORECASE | re.DOTALL
                    )
                    article_text = normalize_text(html.unescape(re.sub(r"<[^>]+>", "\n", cleaned_html)))
                    fetched_articles += 1
                except Exception:
                    pass

            # 优先匹配「開催日」「会期」「日程」附近的日期
            date_m = re.search(
                r"(?:開催日|開催期間|会期|公演日|日程)[^0-9]{0,14}(?:(20\d{2})\s*年\s*)?(\d{1,2})\s*月\s*(\d{1,2})\s*日",
                article_text,
            ) or re.search(r"(?:(20\d{2})\s*年\s*)?(\d{1,2})\s*月\s*(\d{1,2})\s*日", combined)

            if date_m:
                y = int(date_m.group(1)) if date_m.group(1) else current_year
                mo, d = int(date_m.group(2)), int(date_m.group(3))
                # 若未写年份且月份早于当前月超过 2 个月，推断为次年
                if not date_m.group(1) and mo < now_jst().month - 2:
                    y += 1
                event_date = f"{y:04d}-{mo:02d}-{d:02d}"
            else:
                event_date = now_jst().strftime("%Y-%m-%d")

            venue_m = re.search(r"(?:会場|場所|開催場所)\s*[:：]?\s*([^\n。]{2,42})", article_text)
            venue = normalize_text(venue_m.group(1)) if venue_m else ""

            pref, region = infer_prefecture_and_region(f"{venue} {title}", article_text[:800])
            if not venue:
                venue = pref if pref != "未定" else "公式記事参照"

            category = infer_category(title, desc)
            event_id = make_event_id(title, event_date)
            stages = parse_ticket_stages_from_text(
                article_text, link, reference_year=current_year, event_id=event_id, event_date=event_date
            )

            tags: List[str] = []
            for qm in re.finditer(r"[『「]([^』」]{2,20})[』」]", title):
                tag = qm.group(1).strip()
                if tag and tag not in tags:
                    tags.append(tag)
            if not tags:
                tags.append(source_label)

            cast = extract_cast_from_text(article_text, limit=20)
            items.append(
                {
                    "id": event_id,
                    "title": title,
                    "category": category,
                    "event_date": event_date,
                    "event_end_date": event_date,
                    "event_time": "詳細は公式記事参照",
                    "region": region,
                    "prefecture": pref,
                    "venue": venue,
                    "tags": tags[:8],
                    "cast": cast,
                    "url": link,
                    "image_url": image_url,
                    "source": source_label,
                    "updated_at": updated,
                    "summary": desc[:140],
                    "search_text": extract_search_snippet(article_text, max_len=450),
                    "ticket_stages": stages,
                }
            )

        return items
