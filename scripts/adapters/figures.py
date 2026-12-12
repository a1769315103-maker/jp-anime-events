# -*- coding: utf-8 -*-
"""
日本人物类手办精品多源采集适配器（严格遵循 robots.txt 合规要求，已移除電撃ホビー与にじめん）：
  1) fig速 RSS（最快开订/今日发售提醒，单轮最多 50 条，自动升级去除 -200x150 后缀拿高清原图）
  2) HOBBY Watch RDF（Impress官方，读取前 20 篇正文提取「受注期間：開始～締切」与高清产品大图）
  3) GSC 公式（カホタンブログ RSS：直连 Good Smile / Max Factory / FREEing 主打粘土人・figma・比例手办与官图）
  4) FURYU HOBBY MALL JSON（F:NEX / TENITOL 官方新品与高清官图）
  5) KDcolle 公式（KADOKAWA 角川官方比例手办新品与发售月）
  6) メガホビ MegaHouse 発売カレンダー（G.E.M. / るかっぷ Lookup / P.O.P 按月发售日程）
  7) ALTER アルター 公式サイト（高精度收藏级比例手办新作与开订情報）
"""

from __future__ import annotations

import email.utils
import html
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin

from adapters.base import BaseAdapter
from models import (
    JST,
    clean_event_title,
    make_event_id,
    make_stage_id,
    normalize_text,
    now_jst,
    upgrade_hd_image_url,
)

# 人物类手办（比例手办、可动手办、粘土人、Lookup、大热景品/一番赏手办及主流厂牌）白名单
FIGURE_INCLUDE_KEYWORDS = [
    "フィギュア", "スケール", "美少女", "男・美少年", "可動フィギュア",
    "ねんどろいど", "FIGMA", "POP UP PARADE", "S.H.FIGUARTS", "超像可動",
    "るかっぷ", "G.E.M.", "PORTRAIT.OF.PIRATES", "P.O.P", "LUMINASTA",
    "ぬーどるストッパー", "プライズフィギュア", "一番くじ", "1/7", "1/8", "1/6", "1/4",
    "バニー", "デフォルメフィギュア", "スタチュー", "F:NEX", "TENITOL", "KDCOLLE",
    "グッスマ", "グッドスマイル", "GOOD SMILE", "コトブキヤ", "寿屋",
    "アニプレックス", "ANIPLEX", "渋谷スクランブル", "渋スク", "SHIBUYA SCRAMBLE",
    "スピリテイル", "SPIRITALE", "デザインココ", "DESIGN COCO",
    "マックスファクトリー", "MAX FACTORY", "FREEING", "APEX", "MYETHOS",
    "アルター", "ALTER", "G.S.COLLECTION", "ぷちげき",
]

# 严格排除：高达拼装、机甲、食玩、扭蛋、特摄、工具素体、毛绒杂货、成人向与促销杂讯
# 注意：精确排除「ワンフェス 入場券/ガイドブック」，避免误杀标注 WF 限定的手办
FIGURE_EXCLUDE_KEYWORDS = [
    "ガンダム", "ガンプラ", "ロボット", "ロボ魂", "プラモ", "プラモデル",
    "超合金", "メタルビルド", "METAL BUILD", "HG ", "MG ", "RG ", "PG ",
    "食玩", "ガチャ", "カプセルトイ", "仮面ライダー", "ウルトラマン", "戦隊",
    "特撮", "ゴジラ", "トランスフォーマー", "ミニ四駆", "ゾイド", "ZOIDS",
    "フットモデル", "ハンドモデル", "ARTIST SUPPORT ITEM", "工具", "塗料",
    "ぬいぐるみ", "ちびぐるみ", "缶バッジ", "アクリルスタンド", "アパレル",
    "アダルトフィギュア", "R18", "R-18", "Amazonセール", "ブラックフライデー",
    "Kindle本", "ワンフェス 入場券", "優先入場券", "ガイドブック", "入場券", "福袋",
]


class FigureAdapter(BaseAdapter):
    """聚合 7 个合规手办媒体与大厂官网，自动提取「予約受付（開始～締切）」多阶段时间线与高清产品图。"""

    name = "フィギュア統合（fig速・HOBBY Watch・GSC・FURYU・KDcolle・メガホビ・ALTER）"
    FIGSOKU_FEED = "https://figsoku.net/feed"
    HOBBY_WATCH_RDF = "https://hobby.watch.impress.co.jp/data/rss/1.0/hbw/feed.rdf"
    GSC_KAHOTAN_FEED = "https://rssblog.ameba.jp/gsc-mikatan/rss20.xml"
    FURYU_HM_JSON = "https://furyu-hm.com/products.json?limit=40"
    KDCOLLE_URL = "https://kdcolle.kadokawa.co.jp/product/"
    KDCOLLE_ORIGIN = "https://kdcolle.kadokawa.co.jp"
    MEGAHOBBY_URL = "https://www.megahobby.jp/products/sale_calender/"
    ALTER_ORIGIN = "https://alter-web.jp"
    request_interval = 0.55

    def collect(self) -> List[Dict[str, Any]]:
        now = now_jst()
        updated = now.isoformat()
        today_str = now.strftime("%Y-%m-%d")

        results: List[Dict[str, Any]] = []
        ok_sources = 0

        for fn in (
            self._collect_figsoku,
            self._collect_hobby_watch,
            self._collect_gsc_official,
            self._collect_furyu_hm,
            self._collect_kdcolle,
            self._collect_megahobby,
            self._collect_alter,
        ):
            try:
                items = fn(now, updated, today_str)
                if items is not None:
                    results.extend(items)
                    ok_sources += 1
            except Exception:
                continue

        if ok_sources == 0:
            raise RuntimeError("すべてのフィギュアデータソースの取得に失敗しました")

        return results

    def _is_valid_character_figure(self, text: str, require_include: bool = True) -> bool:
        up = text.upper()
        if any(ex.upper() in up for ex in FIGURE_EXCLUDE_KEYWORDS):
            return False
        if require_include and not any(inc.upper() in up for inc in FIGURE_INCLUDE_KEYWORDS):
            return False
        return True

    # 1. fig速 RSS
    def _collect_figsoku(
        self, now: datetime, updated: str, today_str: str
    ) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        xml_text = self.fetch_text(self.FIGSOKU_FEED)
        root = ET.fromstring(xml_text)

        content_tag = "{http://purl.org/rss/1.0/modules/content/}encoded"
        # 集中开订日/展会日一次最多可发 40-50 条，调高配额至 50 避免漏单
        for item in root.findall(".//item")[:50]:
            raw_title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            pub_raw = (item.findtext("pubDate") or "").strip()
            desc_raw = (item.findtext("description") or "").strip()
            content_raw = (item.findtext(content_tag) or "").strip()
            cats = [normalize_text(c.text or "") for c in item.findall("category") if c.text]
            if not raw_title or not link:
                continue

            title = clean_event_title(html.unescape(raw_title))
            desc_clean = normalize_text(html.unescape(re.sub(r"<[^>]+>", " ", desc_raw)))
            if not self._is_valid_character_figure(f"{title} {' '.join(cats)} {desc_clean[:120]}"):
                continue

            img_m = re.search(
                r'<img[^>]+src="(https?://[^"]+\.(?:jpg|jpeg|png|webp)[^"]*)"',
                html.unescape(f"{desc_raw} {content_raw}"),
                re.I,
            )
            img_url = upgrade_hd_image_url(img_m.group(1)) if img_m else ""
            # 若 RSS 未包含图片，轻量抓取 fig速 详情页首张清晰产品图
            if not img_url:
                try:
                    art_html = self.fetch_text(link)
                    og_m = re.search(r'property="og:image"\s+content="([^"]+)"', art_html, re.I)
                    if og_m:
                        img_url = upgrade_hd_image_url(html.unescape(og_m.group(1)))
                except Exception:
                    pass

            pub_dt = self._parse_rfc822_dt(pub_raw) or now
            pub_ymd = pub_dt.strftime("%Y-%m-%d")
            combined = f"{title} {desc_clean}"
            event_date, time_label = self._extract_release_date(combined, pub_ymd, now)
            if event_date and event_date < today_str:
                event_date = today_str

            event_id = make_event_id(title, event_date or "tbd", "fig速")
            stages = self._extract_preorder_stages(combined, link, event_id, pub_dt, now)

            tags = ["フィギュア"]
            # 提取 fig速 标题首部【作品名】作为精准标签，便于マイ推し匹配
            work_m = re.match(r"^【([^】]{2,30})】", title)
            if work_m:
                tags.append(work_m.group(1))
            for c in cats:
                if c and c not in {"News", "ニュース"} and c not in tags:
                    tags.append(c)

            items.append(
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
                    "tags": tags[:6],
                    "cast": [],
                    "url": link,
                    "image_url": img_url,
                    "source": "fig速",
                    "updated_at": updated,
                    "summary": desc_clean[:180],
                    "search_text": f"{title} {' '.join(cats)} {desc_clean[:220]}"[:420],
                    "ticket_stages": stages,
                }
            )
        return items

    # 2. HOBBY Watch RDF（提取正文「受注期間：開始～締切」生成予約受付倒计时）
    def _collect_hobby_watch(
        self, now: datetime, updated: str, today_str: str
    ) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        xml_text = self.fetch_text(self.HOBBY_WATCH_RDF)
        root = ET.fromstring(xml_text)
        ns = {
            "rss": "http://purl.org/rss/1.0/",
            "dc": "http://purl.org/dc/elements/1.1/",
        }

        detail_fetched = 0
        # 调高 HOBBY Watch 列表与正文扫描上限（45/20），补齐高峰日更多手办的「受注期間」截止倒计时
        for item in root.findall("rss:item", ns)[:45]:
            raw_title = (item.findtext("rss:title", default="", namespaces=ns) or "").strip()
            link = (item.findtext("rss:link", default="", namespaces=ns) or "").strip()
            dc_date = (item.findtext("dc:date", default="", namespaces=ns) or "").strip()
            desc_raw = (item.findtext("rss:description", default="", namespaces=ns) or "").strip()
            if not raw_title or not link:
                continue

            title = clean_event_title(html.unescape(raw_title))
            desc_clean = normalize_text(html.unescape(re.sub(r"<[^>]+>", " ", desc_raw)))
            if not self._is_valid_character_figure(f"{title} {desc_clean}"):
                continue

            pub_dt = self._parse_iso_dt(dc_date) or now
            pub_ymd = pub_dt.strftime("%Y-%m-%d")

            # 抓取详情页 <article> 正文（最多 20 篇），避开页眉导航栏干扰，精准提取「受注期間 / 予約受付期間 / 発売予定」与高清产品图
            article_plain = desc_clean
            img_url = ""
            if detail_fetched < 20:
                try:
                    art_html = self.fetch_text(link)
                    detail_fetched += 1
                    art_m = re.search(r"<article\b[^>]*>(.*?)</article>", art_html, re.I | re.S)
                    core_html = art_m.group(1) if art_m else art_html
                    # 优先取正文内的清晰产品大图（/img/hbw/docs/...），避免 og:image 可能是列表缩略图
                    doc_img_m = re.search(r'(?:src|href)="(https?://hobby\.watch\.impress\.co\.jp/img/hbw/docs/[^"]+\.(?:jpg|jpeg|png|webp))"', core_html, re.I)
                    if doc_img_m:
                        img_url = upgrade_hd_image_url(html.unescape(doc_img_m.group(1)))
                    if not img_url:
                        og_m = re.search(r'property="og:image"\s+content="([^"]+)"', art_html, re.I)
                        if og_m:
                            img_url = upgrade_hd_image_url(html.unescape(og_m.group(1)))
                    cleaned = re.sub(
                        r"<(script|style|noscript)[^>]*>.*?</\1>", " ", core_html, flags=re.I | re.S
                    )
                    article_plain = normalize_text(html.unescape(re.sub(r"<[^>]+>", " ", cleaned)))
                except Exception:
                    pass

            combined = f"{title} {article_plain[:1500]}"
            event_date, time_label = self._extract_release_date(combined, pub_ymd, now)
            if event_date and event_date < today_str:
                event_date = today_str

            event_id = make_event_id(title, event_date or "tbd", "HOBBY Watch")
            stages = self._extract_preorder_stages(combined, link, event_id, pub_dt, now)

            tags = ["フィギュア"]
            for qm in re.finditer(r"[『「]([^』」]{2,24})[』」]", title):
                w = qm.group(1).strip()
                if w and w not in tags:
                    tags.append(w)

            items.append(
                {
                    "id": event_id,
                    "title": title,
                    "category": "figure",
                    "event_date": event_date,
                    "event_end_date": event_date,
                    "event_time": time_label,
                    "region": "全国・その他",
                    "prefecture": "全国・オンライン",
                    "venue": "各メーカー公式通販・ホビーショップ",
                    "tags": tags[:6],
                    "cast": [],
                    "url": link,
                    "image_url": img_url,
                    "source": "HOBBY Watch",
                    "updated_at": updated,
                    "summary": desc_clean[:180],
                    "search_text": f"{title} {desc_clean[:240]}"[:420],
                    "ticket_stages": stages,
                }
            )
        return items

    # 3. GSC 公式（グッドスマイルカンパニー公式カホタンブログ RSS，直连粘土人/figma/比例手办）
    def _collect_gsc_official(
        self, now: datetime, updated: str, today_str: str
    ) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        xml_text = self.fetch_text(self.GSC_KAHOTAN_FEED)
        root = ET.fromstring(xml_text)

        for item in root.findall(".//item")[:15]:
            raw_title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            pub_raw = (item.findtext("pubDate") or "").strip()
            desc_raw = (item.findtext("description") or "").strip()
            if not raw_title or not link:
                continue
            if raw_title.startswith("PR:") or "PR：" in raw_title:
                continue

            # 清理博客常见套话前缀/后缀，突出商品名
            cleaned_t = re.sub(r"^(?:ご予約受付中[♪！!]*\s*)", "", html.unescape(raw_title))
            cleaned_t = re.sub(r"をご紹介[!！♪]*$", "", cleaned_t).strip()
            title = clean_event_title(f"【GSC公式】{cleaned_t}")

            desc_html = html.unescape(desc_raw)
            desc_clean = normalize_text(re.sub(r"<[^>]+>", " ", desc_html))
            if not self._is_valid_character_figure(f"{title} {desc_clean[:240]}", require_include=False):
                continue

            # 从博客正文首张官方高清实拍图提取（排除 Ameba 统计像素）
            img_url = ""
            for im in re.finditer(r'<img[^>]+src="(https?://stat\.ameba\.jp/user_images/[^"]+)"', desc_html, re.I):
                img_url = upgrade_hd_image_url(im.group(1))
                if img_url:
                    break

            pub_dt = self._parse_rfc822_dt(pub_raw) or now
            pub_ymd = pub_dt.strftime("%Y-%m-%d")
            combined = f"{title} {desc_clean[:3000]}"
            event_date, time_label = self._extract_release_date(combined, pub_ymd, now)
            if event_date and event_date < today_str:
                event_date = today_str
            if time_label in {"発売時期未定", "新作・予約情報"} and ("予約受付中" in raw_title or "ご予約受付中" in desc_clean[:240]):
                time_label = "予約受付中"

            event_id = make_event_id(title, event_date or "tbd", "GSC公式")
            stages = self._extract_preorder_stages(combined, link, event_id, pub_dt, now)

            tags = ["フィギュア", "グッドスマイルカンパニー"]
            for qm in re.finditer(r"[『「]([^』」]{2,24})[』」]", cleaned_t):
                w = qm.group(1).strip()
                if w and w not in tags:
                    tags.append(w)

            items.append(
                {
                    "id": event_id,
                    "title": title,
                    "category": "figure",
                    "event_date": event_date,
                    "event_end_date": event_date,
                    "event_time": time_label,
                    "region": "全国・その他",
                    "prefecture": "全国・オンライン",
                    "venue": "グッドスマイルカンパニー公式ショップ・あみあみ等",
                    "tags": tags[:6],
                    "cast": [],
                    "url": link,
                    "image_url": img_url,
                    "source": "GSC公式",
                    "updated_at": updated,
                    "summary": desc_clean[:180],
                    "search_text": f"{title} グッドスマイルカンパニー {desc_clean[:220]}"[:420],
                    "ticket_stages": stages,
                }
            )
        return items

    # 4. メガホビ MegaHouse 発売カレンダー（G.E.M. / るかっぷ / P.O.P）
    def _collect_megahobby(
        self, now: datetime, updated: str, today_str: str
    ) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        seen_urls: set[str] = set()
        page_html = self.fetch_text(self.MEGAHOBBY_URL)

        # 同时发现次月日历链接（如 /products/sale_calender/?ym=202612 等）
        extra_urls = []
        for href in re.findall(r'href="(/products/sale_calender/[^"]+)"', page_html):
            u = urljoin("https://www.megahobby.jp", html.unescape(href))
            if u != self.MEGAHOBBY_URL and u not in extra_urls:
                extra_urls.append(u)

        pages = [page_html]
        for u in extra_urls[:2]:
            try:
                pages.append(self.fetch_text(u))
            except Exception:
                continue

        for html_doc in pages:
            for li in re.findall(r'<li[^>]+class="[^"]*products[^"]*"[^>]*>(.*?)</li>', html_doc, re.I | re.S):
                link_m = re.search(r'href="(/products/item/\d+/)"', li)
                name_m = re.search(r'<dd[^>]+class="[^"]*p_name[^"]*"[^>]*>(.*?)</dd>', li, re.I | re.S)
                rel_m = re.search(r'<dd[^>]+class="[^"]*release[^"]*"[^>]*>(.*?)</dd>', li, re.I | re.S)
                if not link_m or not name_m:
                    continue

                ev_url = urljoin("https://www.megahobby.jp", link_m.group(1))
                if ev_url in seen_urls:
                    continue

                raw_name = normalize_text(html.unescape(re.sub(r"<[^>]+>", " ", name_m.group(1))))
                if not self._is_valid_character_figure(f"{raw_name} フィギュア", require_include=False):
                    continue
                # 排除纯钥匙扣/橡胶挂件类小周边，聚焦手办与るかっぷ/G.E.M./P.O.P
                if any(skip in raw_name for skip in ["ラバーマスコット", "アクリル", "缶バッジ", "チャーム"]):
                    continue

                rel_txt = normalize_text(html.unescape(re.sub(r"<[^>]+>", " ", rel_m.group(1)))) if rel_m else ""
                ym_m = re.search(r"(20\d{2})年(\d{1,2})月(上旬|中旬|下旬)?", rel_txt)
                if not ym_m:
                    continue
                yr, mo, jun = int(ym_m.group(1)), int(ym_m.group(2)), ym_m.group(3) or ""
                day = 8 if jun == "上旬" else (18 if jun == "中旬" else 27)
                event_date = f"{yr:04d}-{mo:02d}-{day:02d}"
                if event_date < today_str:
                    continue

                seen_urls.add(ev_url)
                img_m = re.search(r'<img[^>]+src="([^"]+)"', li, re.I)
                img_url = urljoin("https://www.megahobby.jp", img_m.group(1)) if img_m and "noimage" not in img_m.group(1).lower() else ""
                title = clean_event_title(f"【メガハウス】{raw_name}")
                time_label = f"{yr}年{mo}月{jun}発売予定"

                items.append(
                    {
                        "id": make_event_id(title, event_date, "メガホビ"),
                        "title": title,
                        "category": "figure",
                        "event_date": event_date,
                        "event_end_date": event_date,
                        "event_time": time_label,
                        "region": "全国・その他",
                        "prefecture": "全国・オンライン",
                        "venue": "全国ホビーショップ・プレミアムバンダイ等",
                        "tags": ["フィギュア", "メガハウス"],
                        "cast": [],
                        "url": ev_url,
                        "image_url": img_url,
                        "source": "メガホビ",
                        "updated_at": updated,
                        "summary": f"{raw_name}（{time_label}）",
                        "search_text": f"{title} メガハウス るかっぷ G.E.M. P.O.P",
                        "ticket_stages": [],
                    }
                )
                if len(items) >= 35:
                    return items
        return items

    # 5. ALTER（アルター）公式サイト NEW ITEM
    def _collect_alter(
        self, now: datetime, updated: str, today_str: str
    ) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        seen_urls: set[str] = set()
        home_html = self.fetch_text(f"{self.ALTER_ORIGIN}/")

        pickup_m = re.search(
            r'<div[^>]+class="[^"]*list-pickup-home[^"]*"[^>]*>(.*?)</div>',
            home_html,
            re.I | re.S,
        )
        block = pickup_m.group(1) if pickup_m else home_html

        candidates: List[Tuple[str, str, str, bool]] = []
        for fig_m in re.finditer(
            r'<figure(?P<cls>[^>]*)>\s*<a[^>]+href="(?P<href>/products/\d+/)"[^>]*>\s*<img[^>]+alt="(?P<alt>[^"]+)"[^>]+src="(?P<src>[^"]+)"',
            block,
            re.I | re.S,
        ):
            is_new = "new" in (fig_m.group("cls") or "").lower()
            href = fig_m.group("href")
            alt = normalize_text(html.unescape(fig_m.group("alt")))
            src = fig_m.group("src")
            if alt and href not in seen_urls:
                seen_urls.add(href)
                candidates.append((href, alt, src, is_new))

        # 聚焦最新公开开订的前 6 款高精度比例手办
        for href, alt, src, is_new in candidates[:6]:
            ev_url = urljoin(self.ALTER_ORIGIN, href)
            up_m = re.search(r"/(\d{4})(\d{2})(\d{2})\d{6}_", src)
            pub_dt = (
                datetime(int(up_m.group(1)), int(up_m.group(2)), int(up_m.group(3)), 12, 0, tzinfo=JST)
                if up_m
                else now
            )
            pub_ymd = pub_dt.strftime("%Y-%m-%d")

            # 轻量读取单品详情提取「発売月」与作品名
            work_title = ""
            rel_text = ""
            try:
                prod_html = self.fetch_text(ev_url)
                plain_prod = normalize_text(html.unescape(re.sub(r"<[^>]+>", " ", prod_html)))
                rel_m = re.search(r"発売月\s*(20\d{2}年\d{1,2}月)\s*発売", plain_prod)
                if rel_m:
                    rel_text = rel_m.group(1) + "発売予定"
                wt_m = re.search(r"作品名\s*([^\n]{2,40}?)\s*(?:発売月|価格|サイズ|スケール)", plain_prod)
                if wt_m:
                    work_title = wt_m.group(1).strip()
            except Exception:
                pass

            display_name = f"【{work_title}】アルター「{alt}」フィギュア" if work_title and work_title not in alt else f"【アルター】{alt} スケールフィギュア"
            title = clean_event_title(display_name)
            event_date, time_label = self._extract_release_date(
                f"{title} {rel_text}", max(pub_ymd, today_str), now
            )
            if event_date < today_str:
                event_date = today_str
            if is_new and time_label == "新作・予約情報":
                time_label = "予約受付中（新作）"

            event_id = make_event_id(title, event_date, "ALTER")
            stages: List[Dict[str, Any]] = []
            if is_new:
                stages.append(
                    {
                        "id": make_stage_id(event_id, "予約受付", pub_dt.isoformat()),
                        "name": "予約受付",
                        "start_at": pub_dt.isoformat(),
                        "end_at": None,
                        "result_at": None,
                        "url": ev_url,
                    }
                )

            tags = ["フィギュア", "アルター", "スケール"]
            if work_title:
                tags.insert(1, work_title)

            items.append(
                {
                    "id": event_id,
                    "title": title,
                    "category": "figure",
                    "event_date": event_date,
                    "event_end_date": event_date,
                    "event_time": time_label,
                    "region": "全国・その他",
                    "prefecture": "全国・オンライン",
                    "venue": "あみあみ・アニメイト等 全国パートナーショップ",
                    "tags": tags[:6],
                    "cast": [],
                    "url": ev_url,
                    "image_url": urljoin(self.ALTER_ORIGIN, src) if src else "",
                    "source": "ALTER",
                    "updated_at": updated,
                    "summary": f"{display_name}（{rel_text or time_label}）",
                    "search_text": f"{title} {work_title} ALTER アルター",
                    "ticket_stages": stages,
                }
            )
        return items

    # 6. FURYU HOBBY MALL（F:NEX / TENITOL 官方 Shopify JSON）
    def _collect_furyu_hm(
        self, now: datetime, updated: str, today_str: str
    ) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        raw_json = self.fetch_text(self.FURYU_HM_JSON)
        data = json.loads(raw_json)
        products = data.get("products") if isinstance(data, dict) else []
        if not isinstance(products, list):
            return items

        skip_tags = {"fhm-point", "発売予定", "予約受付中", "予約終了", "在庫あり", "再販"}
        for prod in products[:30]:
            if not isinstance(prod, dict):
                continue
            raw_title = normalize_text(str(prod.get("title") or ""))
            handle = str(prod.get("handle") or "").strip()
            if not raw_title or not handle:
                continue

            body_html = str(prod.get("body_html") or "")
            body_text = normalize_text(html.unescape(re.sub(r"<[^>]+>", " ", body_html)))
            raw_tags = prod.get("tags") or []
            if isinstance(raw_tags, str):
                raw_tags = [t.strip() for t in raw_tags.split(",") if t.strip()]
            work_tags = [
                normalize_text(str(t))
                for t in raw_tags
                if normalize_text(str(t))
                and normalize_text(str(t)) not in skip_tags
                and not str(t).startswith("fhm-")
                and len(str(t)) <= 35
            ]

            combined = f"{raw_title} {' '.join(work_tags)} {body_text[:400]}"
            if not self._is_valid_character_figure(combined, require_include=False):
                continue

            ev_url = f"https://furyu-hm.com/products/{handle}"
            images = prod.get("images") or []
            image_url = ""
            if images and isinstance(images[0], dict):
                image_url = upgrade_hd_image_url(str(images[0].get("src") or ""))

            pub_dt = self._parse_iso_dt(str(prod.get("published_at") or prod.get("created_at") or "")) or now
            event_date, time_label = self._extract_release_date(
                f"{raw_title} {body_text}", "", now
            )
            if event_date and event_date < today_str:
                continue

            title = clean_event_title(raw_title)
            if not title:
                continue
            event_id = make_event_id(title, event_date or "tbd", "FURYU HOBBY MALL")
            stages = self._extract_preorder_stages(
                f"{raw_title} {body_text}", pub_dt, event_id, ev_url, now
            )

            tags = ["フィギュア", "FURYU"]
            for brand in ("F:NEX", "TENITOL", "ぬーどるストッパー"):
                if brand.upper() in raw_title.upper() and brand not in tags:
                    tags.append(brand)
            for wt in work_tags[:3]:
                if wt not in tags:
                    tags.append(wt)

            summary = (
                f"{work_tags[0]} / {time_label}"
                if work_tags
                else f"FURYU HOBBY MALL 公式新作（{time_label}）"
            )
            items.append(
                {
                    "id": event_id,
                    "title": title,
                    "category": "figure",
                    "event_date": event_date,
                    "event_end_date": event_date,
                    "event_time": time_label,
                    "region": "全国・その他",
                    "prefecture": "全国・オンライン",
                    "venue": "FURYU HOBBY MALL・全国ホビーショップ",
                    "tags": tags[:6],
                    "cast": [],
                    "url": ev_url,
                    "image_url": image_url,
                    "source": "FURYU HOBBY MALL",
                    "updated_at": updated,
                    "summary": summary[:180],
                    "search_text": f"{title} {' '.join(work_tags)} FURYU F:NEX TENITOL {body_text[:180]}",
                    "ticket_stages": stages,
                }
            )
        return items

    # 7. KDcolle 公式（KADOKAWA 角川比例手办）
    def _collect_kdcolle(
        self, now: datetime, updated: str, today_str: str
    ) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        html_text = self.fetch_text(self.KDCOLLE_URL)
        cards = re.findall(
            r'<li[^>]+class=["\'][^"\']*product-list__item[^"\']*["\'][^>]*>(.*?)</li>',
            html_text,
            re.S | re.I,
        )
        seen_urls = set()

        for block in cards[:35]:
            href_m = re.search(r'<a[^>]+href=["\']([^"\']+)["\']', block, re.I)
            name_m = re.search(
                r'class=["\'][^"\']*product-list__item-name[^"\']*["\'][^>]*>(.*?)</div>',
                block,
                re.S | re.I,
            )
            date_m = re.search(
                r'class=["\'][^"\']*product-list__item-date[^"\']*["\'][^>]*>(.*?)</div>',
                block,
                re.S | re.I,
            )
            img_m = re.search(r'<img[^>]+src=["\']([^"\']+)["\']', block, re.I)
            if not href_m or not name_m:
                continue

            ev_url = urljoin(self.KDCOLLE_ORIGIN, html.unescape(href_m.group(1)).strip())
            if ev_url in seen_urls:
                continue
            seen_urls.add(ev_url)

            raw_title = normalize_text(html.unescape(re.sub(r"<[^>]+>", " ", name_m.group(1))))
            date_text = (
                normalize_text(html.unescape(re.sub(r"<[^>]+>", " ", date_m.group(1))))
                if date_m
                else ""
            )
            if not raw_title or not self._is_valid_character_figure(raw_title, require_include=False):
                continue

            event_date, time_label = self._extract_release_date(
                f"{raw_title} {date_text}", "", now
            )
            if event_date and event_date < today_str:
                continue

            title = clean_event_title(raw_title)
            if not title:
                continue
            event_id = make_event_id(title, event_date or "tbd", "KDcolle")
            image_url = (
                upgrade_hd_image_url(urljoin(self.KDCOLLE_ORIGIN, html.unescape(img_m.group(1)).strip()))
                if img_m
                else ""
            )

            tags = ["フィギュア", "KDcolle", "KADOKAWA"]
            work_m = re.search(r"『([^』]{2,30})』", raw_title)
            if work_m and work_m.group(1) not in tags:
                tags.insert(1, work_m.group(1))

            items.append(
                {
                    "id": event_id,
                    "title": title,
                    "category": "figure",
                    "event_date": event_date,
                    "event_end_date": event_date,
                    "event_time": time_label or (date_text if date_text else "発売時期未定"),
                    "region": "全国・その他",
                    "prefecture": "全国・オンライン",
                    "venue": "カドカワストア・全国ホビーショップ",
                    "tags": tags[:6],
                    "cast": [],
                    "url": ev_url,
                    "image_url": image_url,
                    "source": "KDcolle",
                    "updated_at": updated,
                    "summary": f"{title}（{date_text or time_label}）",
                    "search_text": f"{title} KDcolle KADOKAWA 角川 フィギュア {date_text}",
                    "ticket_stages": [],
                }
            )
        return items

    # ---------------- 时间解析与「予約受付」阶段提取辅助函数 ----------------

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

    def _parse_iso_dt(self, raw: str) -> Optional[datetime]:
        if not raw:
            return None
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=JST)
            return dt.astimezone(JST)
        except Exception:
            return None

    def _extract_release_date(
        self, text: str, fallback_ymd: str, now: datetime
    ) -> Tuple[str, str]:
        # 1) 明确发售/发送年月日
        m_full = re.search(
            r"(20\d{2})年(\d{1,2})月(\d{1,2})日\s*(発売|発送|販売開始)",
            text,
        )
        if m_full:
            y, mo, d = int(m_full.group(1)), int(m_full.group(2)), int(m_full.group(3))
            if 1 <= mo <= 12 and 1 <= d <= 31:
                return f"{y:04d}-{mo:02d}-{d:02d}", f"{mo}/{d} {m_full.group(4)}"

        # 2) 发售/发送年月（如 2027年6月発売予定 / 2027年6月～7月発送予定）
        m_ym = re.search(
            r"(20\d{2})年(\d{1,2})月(?:[～~・]\d{1,2}月)?\s*(発売予定|発送予定|発売|発送|登場)",
            text,
        )
        if m_ym:
            y, mo = int(m_ym.group(1)), int(m_ym.group(2))
            if 1 <= mo <= 12:
                return f"{y:04d}-{mo:02d}-01", f"{y}年{mo}月{m_ym.group(3)}"

        if "本日発売" in text or "本日より順次発売" in text:
            return fallback_ymd, "本日発売"
        # 未写明确发售日/发售月时返回空字符串，前端显示「発売時期未定」，不再假冒成当天发售
        if "予約開始" in text or "予約受付" in text or "受注期間" in text:
            return "", "予約受付中"
        if "彩色原型" in text or "原型公開" in text:
            return "", "新作発表・原型公開"

        return "", "発売時期未定"

    def _extract_preorder_stages(
        self,
        text: str,
        url: str,
        event_id: str,
        pub_dt: datetime,
        now: datetime,
    ) -> List[Dict[str, Any]]:
        """
        从正文中提取手办「受注期間 / 予約期間 / 予約締切」生成标准 ticket_stages（名称：予約受付），
        使手办卡片直接支持「受付締切まで あとX日」倒计时、小鱼截止前提醒与日历导出。
        """
        stages: List[Dict[str, Any]] = []

        # 模式 A：受注期間 / 予約受付期間 / 予約期間：YYYY年M月D日(HH時MM分) ～ YYYY年M月D日(HH時MM分)
        range_m = re.search(
            r"(?:受注期間|予約受付期間|予約期間|受付期間)\s*[:：は]?\s*"
            r"(?:(?P<y1>20\d{2})年)?(?P<m1>\d{1,2})月(?P<d1>\d{1,2})日[^\d～~〜\-]{0,6}(?:(?P<h1>\d{1,2})(?:時(?:\s*(?P<min1a>\d{1,2})分)?|:(?P<min1b>\d{2})))?[^～~〜\-]{0,12}[～~〜\-]\s*"
            r"(?:(?P<y2>20\d{2})年)?(?P<m2>\d{1,2})月(?P<d2>\d{1,2})日[^\d]{0,6}(?:(?P<h2>\d{1,2})(?:時(?:\s*(?P<min2a>\d{1,2})分)?|:(?P<min2b>\d{2})))?",
            text,
        )
        if range_m:
            m1, d1 = int(range_m.group("m1")), int(range_m.group("d1"))
            y1 = int(range_m.group("y1")) if range_m.group("y1") else pub_dt.year
            h1 = int(range_m.group("h1")) if range_m.group("h1") else 12
            min1_s = range_m.group("min1a") or range_m.group("min1b")
            min1 = int(min1_s) if min1_s else 0

            m2, d2 = int(range_m.group("m2")), int(range_m.group("d2"))
            if range_m.group("y2"):
                y2 = int(range_m.group("y2"))
            else:
                y2 = y1 + (1 if (m2, d2) < (m1, d1) else 0)
            h2 = int(range_m.group("h2")) if range_m.group("h2") else 23
            min2_s = range_m.group("min2a") or range_m.group("min2b")
            min2 = int(min2_s) if min2_s else 59

            try:
                st_dt = datetime(y1, m1, d1, min(h1, 23), min(min1, 59), tzinfo=JST)
                ed_dt = datetime(y2, m2, d2, min(h2, 23), min(min2, 59), tzinfo=JST)
                stages.append(
                    {
                        "id": make_stage_id(event_id, "予約受付", st_dt.isoformat()),
                        "name": "予約受付",
                        "start_at": st_dt.isoformat(),
                        "end_at": ed_dt.isoformat(),
                        "result_at": None,
                        "url": url,
                    }
                )
                return stages
            except ValueError:
                pass

        # 模式 B：单侧截止日（如「2027年1月20日まで予約受付」「【29日予約締切】」）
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

        # 模式 C：明确开订（如「11月27日20時から予約受付」或 fig速【予約開始】）
        start_m = re.search(
            r"(?:(?P<y>20\d{2})年)?(?P<m>\d{1,2})月(?P<d>\d{1,2})日[^\d]{0,4}(?:(?P<h>\d{1,2})(?:時|:(?P<min>\d{2})))?[^\n。]{0,8}?(?:から予約|より予約|予約開始|予約受付開始)",
            text,
        )
        if start_m:
            mo, da = int(start_m.group("m")), int(start_m.group("d"))
            yr = int(start_m.group("y")) if start_m.group("y") else pub_dt.year
            hr = int(start_m.group("h")) if start_m.group("h") else 12
            mn = int(start_m.group("min")) if start_m.group("min") else 0
            try:
                st_dt = datetime(yr, mo, da, min(hr, 23), min(mn, 59), tzinfo=JST)
                stages.append(
                    {
                        "id": make_stage_id(event_id, "予約受付", st_dt.isoformat()),
                        "name": "予約受付",
                        "start_at": st_dt.isoformat(),
                        "end_at": None,
                        "result_at": None,
                        "url": url,
                    }
                )
                return stages
            except ValueError:
                pass

        if "予約開始" in text or "予約受付開始" in text or "予約受付中" in text:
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
