# -*- coding: utf-8 -*-
"""
日本动画电影与舞台挨拶多源采集适配器：
  1) アニメイトタイムズ「新作アニメ映画一覧」（全年上映中+公開予定，主源）
  2) MOVIE WALKER PRESS「公開予定アニメ」（补齐小众剧场版・リバイバル上映・ムビチケ作品）
  3) アニメハック「映画公開スケジュール」（未来5个月按月排期）
  4) アニメハック「アニメ入場特典リスト」（每周五更新全国剧场版入场者特典汇总）
  5) 映画ナタリー Atom Feed（剧场版最新定档 & 声优舞台挨拶/先行上映速报）
"""

from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from typing import Any, Dict, List, Tuple
from urllib.parse import urljoin

from adapters.base import BaseAdapter
from models import (
    JST,
    clean_event_title,
    make_event_id,
    normalize_text,
    now_jst,
    parse_ticket_stages_from_text,
)


class AnimeMovieAdapter(BaseAdapter):
    """聚合 5 个合规日本动画电影与舞台挨拶公开源，单源异常自动降级不影响其余源。"""

    name = "アニメ映画統合（アニメイトタイムズ・MW・アニメハック・ナタリー）"
    ANIMATE_TAG_URL = "https://www.animatetimes.com/tag/details.php?id=4105"
    MOVIEWALKER_URLS = [
        "https://press.moviewalker.jp/genre/9/coming/",
        "https://press.moviewalker.jp/genre/9/coming/?page=2",
    ]
    ANIMEHACK_ORIGIN = "https://anime.eiga.com"
    TOKUTEN_URL = "https://anime.eiga.com/news/column/tokuten_list/"
    NATALIE_FEED = "https://natalie.mu/eiga/feed/news"
    request_interval = 0.55

    def collect(self) -> List[Dict[str, Any]]:
        now = now_jst()
        updated = now.isoformat()
        today_str = now.strftime("%Y-%m-%d")

        results: List[Dict[str, Any]] = []
        ok_sources = 0

        for fn in (
            self._collect_animatetimes,
            self._collect_moviewalker,
            self._collect_animehack_schedule,
            self._collect_animehack_tokuten,
            self._collect_natalie_rss,
        ):
            try:
                items = fn(now, updated, today_str)
                if items is not None:
                    results.extend(items)
                    ok_sources += 1
            except Exception:
                continue

        if ok_sources == 0:
            raise RuntimeError("すべてのアニメ映画データソースの取得に失敗しました")

        return results

    # 1. アニメイトタイムズ「新作アニメ映画一覧」
    def _collect_animatetimes(
        self, now: datetime, updated: str, today_str: str
    ) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        visited_pages: set[str] = set()
        pages_to_fetch = [self.ANIMATE_TAG_URL]

        while pages_to_fetch and len(visited_pages) < 2:
            page_url = pages_to_fetch.pop(0)
            if page_url in visited_pages:
                continue
            visited_pages.add(page_url)
            page_html = self.fetch_text(page_url)

            # 自动发现下一年度（如 2027年上映のアニメ映画まとめ）链接
            for href, anchor_txt in re.findall(
                r'href="(https?://www\.animatetimes\.com/tag/details\.php\?id=\d+)"[^>]*>([^<]+)<',
                page_html,
            ):
                if re.search(rf"{now.year + 1}年.*映画", anchor_txt) and href not in visited_pages:
                    pages_to_fetch.append(href)

            # 建立アンカー #ID -> 作品详情链接 及 章节配图 映射
            id_to_url: Dict[str, str] = {}
            id_to_img: Dict[str, str] = {}
            sec_splits = re.split(r'(<h2[^>]+id="\d+"[^>]*>.*?</h2>)', page_html, flags=re.I | re.S)
            for idx_s in range(1, len(sec_splits) - 1, 2):
                hdr = sec_splits[idx_s]
                body_s = sec_splits[idx_s + 1]
                hm = re.search(r'<h2[^>]+id="(\d+)"[^>]*>.*?href="([^"]+)"', hdr, re.I | re.S)
                if not hm:
                    continue
                sid, surl = hm.group(1), hm.group(2)
                id_to_url[sid] = surl
                img_m = re.search(
                    r'<img[^>]+src="(https?://[^"]+\.(?:jpg|jpeg|png|webp)[^"]*)"',
                    body_s[:2500],
                    re.I,
                )
                if img_m and "noimage" not in img_m.group(1).lower():
                    id_to_img[sid] = html.unescape(img_m.group(1))

            toc_m = re.search(r'<ul[^>]+class="[^"]*toc[^"]*"[^>]*>(.*?)</ul>', page_html, re.I | re.S)
            if not toc_m:
                continue
            toc_html = toc_m.group(1)

            # 按 <b>【2026年12月公開...】</b> 分段解析
            cur_year = now.year
            cur_month = now.month
            tokens = re.split(r"(<b>.*?</b>)", toc_html, flags=re.I | re.S)
            for tok in tokens:
                ym_m = re.search(r"(20\d{2})年\s*(\d{1,2})月", tok)
                if ym_m:
                    cur_year = int(ym_m.group(1))
                    cur_month = int(ym_m.group(2))
                    continue
                y_only = re.search(r"(20\d{2})年", tok)
                if tok.lower().startswith("<b>") and y_only:
                    cur_year = int(y_only.group(1))
                    cur_month = 1
                    continue

                for li_m in re.finditer(
                    r'<a[^>]+href="#(\d+)"[^>]*>(.*?)</a>', tok, re.I | re.S
                ):
                    sec_id = li_m.group(1)
                    raw_text = normalize_text(html.unescape(re.sub(r"<[^>]+>", " ", li_m.group(2))))
                    md_m = re.match(r"^【(\d{1,2})/(\d{1,2})】\s*(.+)$", raw_text)
                    if md_m:
                        mo, da = int(md_m.group(1)), int(md_m.group(2))
                        raw_title = md_m.group(3)
                        event_date = f"{cur_year:04d}-{mo:02d}-{da:02d}"
                        time_label = "全国劇場公開"
                    else:
                        # 仅写「【冬】作品名」或无具体日时，落在该月1日并标注公开预定
                        raw_title = re.sub(r"^【[^】]{1,8}】\s*", "", raw_text)
                        event_date = f"{cur_year:04d}-{cur_month:02d}-01"
                        time_label = f"{cur_year}年公開予定"

                    if event_date < today_str:
                        continue
                    title = clean_event_title(raw_title)
                    if len(title) < 2:
                        continue

                    ev_url = id_to_url.get(sec_id) or f"{page_url}#{sec_id}"
                    img_url = id_to_img.get(sec_id, "")
                    tags = ["アニメ映画", "劇場公開"]
                    if "リバイバル" in title or "再上映" in title:
                        tags.append("リバイバル上映")

                    items.append(
                        {
                            "id": make_event_id(title, event_date, "全国ロードショー"),
                            "title": title,
                            "category": "movie",
                            "event_date": event_date,
                            "event_end_date": event_date,
                            "event_time": time_label,
                            "region": "全国・その他",
                            "prefecture": "全国・オンライン",
                            "venue": "全国の映画館（劇場公開）",
                            "tags": tags,
                            "cast": [],
                            "url": ev_url,
                            "image_url": img_url,
                            "source": "アニメイトタイムズ",
                            "updated_at": updated,
                            "summary": f"{event_date} 公開予定のアニメ映画",
                            "search_text": title,
                            "ticket_stages": [],
                        }
                    )
        return items

    # 2. MOVIE WALKER PRESS「公開予定アニメ」
    def _collect_moviewalker(
        self, now: datetime, updated: str, today_str: str
    ) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        seen: set[str] = set()
        for url in self.MOVIEWALKER_URLS:
            try:
                page_html = self.fetch_text(url)
            except Exception:
                continue

            # 每个电影条目在 <div class="bl_movieList"> 中，按 <li> 边界切分保留海报图与分类信息
            blocks = re.split(r"<li>\s*<div[^>]+class=\"[^\"]*bl_movieList\b", page_html, flags=re.I)
            if len(blocks) <= 1:
                blocks = re.split(r'<li[^>]+class="[^"]*bl_movieListItem\b[^"]*"[^>]*>', page_html, flags=re.I)

            for blk in blocks[1:]:
                link_m = re.search(r'<a[^>]+href="(/mv\d+/)"[^>]*>(.*?)</a>', blk, re.I | re.S)
                if not link_m:
                    continue
                ev_url = urljoin("https://press.moviewalker.jp", link_m.group(1))
                if ev_url in seen:
                    continue
                # 仅保留含「アニメ」类型标注的电影，剔除误入的真人影视剧（如 VIVANT / 実写原題作品）
                plain_blk = normalize_text(html.unescape(re.sub(r"<[^>]+>", " ", blk)))
                if "アニメ" not in plain_blk and not any(w in plain_blk for w in ["劇場版", "リバイバル", "再上映", "ドラえもん", "名探偵", "ガンダム", "ラブライブ"]):
                    continue

                raw_title = normalize_text(html.unescape(re.sub(r"<[^>]+>", " ", link_m.group(2))))
                title = clean_event_title(raw_title)
                if len(title) < 2:
                    continue

                dt_m = re.search(r'datetime="(20\d{2}-\d{2}-\d{2})', blk)
                if dt_m:
                    event_date = dt_m.group(1)
                else:
                    ymd_m = re.search(r"(20\d{2})年(\d{1,2})月(\d{1,2})日", blk)
                    if not ymd_m:
                        continue
                    event_date = f"{int(ymd_m.group(1)):04d}-{int(ymd_m.group(2)):02d}-{int(ymd_m.group(3)):02d}"

                if event_date < today_str:
                    continue

                # 提取电影海报缩略图（data-srcset / data-src，跳过占位图与ムビチケ图标）
                img_url = ""
                for im in re.finditer(r'(?:data-src|data-srcset|src)="(https?://press\.moviewalker\.jp/api/resizeimage/[^" ]+)"', blk, re.I):
                    img_url = html.unescape(im.group(1))
                    break

                seen.add(ev_url)
                tags = ["アニメ映画", "劇場公開"]
                if "ムビチケ" in plain_blk:
                    tags.append("ムビチケ対応")

                items.append(
                    {
                        "id": make_event_id(title, event_date, "全国ロードショー"),
                        "title": title,
                        "category": "movie",
                        "event_date": event_date,
                        "event_end_date": event_date,
                        "event_time": "全国劇場公開",
                        "region": "全国・その他",
                        "prefecture": "全国・オンライン",
                        "venue": "全国の映画館（MOVIE WALKER掲載）",
                        "tags": tags,
                        "cast": [],
                        "url": ev_url,
                        "image_url": img_url,
                        "source": "MOVIE WALKER",
                        "updated_at": updated,
                        "summary": plain_blk[:180],
                        "search_text": f"{title} {plain_blk[:220]}"[:400],
                        "ticket_stages": [],
                    }
                )
        return items

    # 3. アニメハック「映画公開スケジュール」
    def _collect_animehack_schedule(
        self, now: datetime, updated: str, today_str: str
    ) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        seen_urls: set[str] = set()
        y, m = now.year, now.month
        for _ in range(5):
            url = f"{self.ANIMEHACK_ORIGIN}/movie/rel/{y:04d}{m:02d}/"
            m += 1
            if m > 12:
                m = 1
                y += 1
            try:
                page_html = self.fetch_text(url)
            except Exception:
                continue

            # 按每个日期块 <div class="scheListDate"> 切分，确保每部电影匹配到自己所属的准确上映日
            date_blocks = re.split(r'<div[^>]+class="[^"]*scheListDate[^"]*"[^>]*>', page_html, flags=re.I)
            for block in date_blocks[1:]:
                date_m = re.search(r"(\d{4})年(\d{1,2})月(\d{1,2})日", block[:260])
                if not date_m:
                    continue
                event_date = f"{int(date_m.group(1)):04d}-{int(date_m.group(2)):02d}-{int(date_m.group(3)):02d}"
                if event_date < today_str:
                    continue

                # 截断到当前日期块的 </ul> 为止，避免串入下一个日期块
                ul_end = block.find("</ul>")
                scoped = block[:ul_end] if ul_end != -1 else block

                for li in re.findall(r"<li[^>]*>(.*?)</li>", scoped, re.I | re.S):
                    link_m = re.search(r'<a[^>]+href="(/movie/\d+/)"[^>]*>(.*?)</a>', li, re.I | re.S)
                    if not link_m:
                        continue
                    ev_url = urljoin(self.ANIMEHACK_ORIGIN, link_m.group(1))
                    if ev_url in seen_urls:
                        continue
                    alt_m = re.search(r'alt="([^"]{2,100})"', li, re.I)
                    raw_title = (
                        html.unescape(alt_m.group(1))
                        if alt_m
                        else html.unescape(re.sub(r"<[^>]+>", " ", link_m.group(2)))
                    )
                    title = clean_event_title(raw_title)
                    if len(title) < 2:
                        continue
                    seen_urls.add(ev_url)
                    img_m = re.search(r'<img[^>]+src="(https?://[^"]+\.(?:jpg|jpeg|png|webp)[^"]*)"', li, re.I)
                    img_url = html.unescape(img_m.group(1)) if img_m else ""
                    plain_li = normalize_text(html.unescape(re.sub(r"<[^>]+>", " ", li)))
                    items.append(
                        {
                            "id": make_event_id(title, event_date, "全国ロードショー"),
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
                            "image_url": img_url,
                            "source": "アニメハック映画",
                            "updated_at": updated,
                            "summary": plain_li.replace(title, "").strip()[:180],
                            "search_text": f"{title} {plain_li}"[:400],
                            "ticket_stages": [],
                        }
                    )
        return items

    # 4. アニメハック「アニメ入場特典リスト」（每周五更新，覆盖未来7天在映特典）
    def _collect_animehack_tokuten(
        self, now: datetime, updated: str, today_str: str
    ) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        page_html = self.fetch_text(self.TOKUTEN_URL)
        ul_m = re.search(r'<ul[^>]+class="[^"]*articleBox[^"]*"[^>]*>(.*?)</ul>', page_html, re.I | re.S)
        body = ul_m.group(1) if ul_m else page_html

        for li in re.findall(r"<li[^>]*>(.*?)</li>", body, re.I | re.S)[:3]:
            link_m = re.search(
                r'<p[^>]+class="[^"]*boxTtl[^"]*"[^>]*>\s*<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>',
                li,
                re.I | re.S,
            )
            if not link_m:
                continue
            ev_url = urljoin(self.ANIMEHACK_ORIGIN, link_m.group(1))
            title = clean_event_title(html.unescape(re.sub(r"<[^>]+>", " ", link_m.group(2))))
            date_m = re.search(r"(20\d{2})年(\d{1,2})月(\d{1,2})日", li)
            if not date_m:
                continue
            pub_dt = datetime(
                int(date_m.group(1)), int(date_m.group(2)), int(date_m.group(3)), tzinfo=JST
            )
            # 每周五更新的特典清单在未来 8 天内持续有效
            end_dt = pub_dt + timedelta(days=8)
            event_date = pub_dt.strftime("%Y-%m-%d")
            event_end_date = end_dt.strftime("%Y-%m-%d")
            if event_end_date < today_str:
                continue

            plain_li = normalize_text(html.unescape(re.sub(r"<[^>]+>", " ", li)))
            items.append(
                {
                    "id": make_event_id(title, event_date, "アニメ入場特典"),
                    "title": title,
                    "category": "movie",
                    "event_date": max(event_date, today_str),
                    "event_end_date": event_end_date,
                    "event_time": "今週の入場者特典配布",
                    "region": "全国・その他",
                    "prefecture": "全国・オンライン",
                    "venue": "全国の上映劇場（数量限定・なくなり次第終了）",
                    "tags": ["入場者特典", "アニメ映画", "来場者特典"],
                    "cast": [],
                    "url": ev_url,
                    "source": "アニメハック特典",
                    "updated_at": updated,
                    "summary": plain_li[:190],
                    "search_text": f"{title} {plain_li}"[:420],
                    "ticket_stages": [],
                }
            )
        return items

    # 5. 映画ナタリー Atom Feed（声优舞台挨拶 -> stage，剧场アニメ定档 -> movie）
    def _collect_natalie_rss(
        self, now: datetime, updated: str, today_str: str
    ) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        xml_text = self.fetch_text(self.NATALIE_FEED)
        root = ET.fromstring(xml_text)
        ns = {"atom": "http://www.w3.org/2005/Atom"}

        anime_signals = ["アニメ", "劇場版", "声優", "アニメーション", "プリキュア", "ガンダム", "コナン", "ドラえもん", "ちいかわ", "鬼滅", "呪術", "ラブライブ", "アイマス"]
        stage_signals = ["舞台挨拶", "先行上映", "応援上映", "ライブビューイング", "トーク付"]
        movie_signals = ["公開日", "公開決定", "特報", "本予告", "入場者特典", "来場者特典", "リバイバル上映"]

        for entry in root.findall("atom:entry", ns):
            raw_title = (entry.findtext("atom:title", default="", namespaces=ns) or "").strip()
            link_el = entry.find("atom:link[@rel='alternate']", ns) or entry.find("atom:link", ns)
            ev_url = (link_el.attrib.get("href", "") if link_el is not None else "").strip()
            upd_str = (entry.findtext("atom:updated", default="", namespaces=ns) or "").strip()
            summary_raw = (entry.findtext("atom:summary", default="", namespaces=ns) or "").strip()
            content_raw = (entry.findtext("atom:content", default="", namespaces=ns) or "").strip()

            if not raw_title or not ev_url:
                continue
            plain_body = normalize_text(html.unescape(re.sub(r"<[^>]+>", " ", f"{summary_raw} {content_raw}")))
            combined = f"{raw_title} {plain_body}"

            if not any(a in combined for a in anime_signals):
                continue

            is_stage = any(s in combined for s in stage_signals)
            is_movie = any(m in combined for m in movie_signals)
            if not is_stage and not is_movie:
                continue

            title = clean_event_title(raw_title)
            # 提取正文中的未来举办日/公开日
            event_date = ""
            for dm in re.finditer(r"(20\d{2})年(\d{1,2})月(\d{1,2})日", combined):
                cand = f"{int(dm.group(1)):04d}-{int(dm.group(2)):02d}-{int(dm.group(3)):02d}"
                if cand >= today_str:
                    event_date = cand
                    break
            if not event_date:
                for dm2 in re.finditer(r"(\d{1,2})月(\d{1,2})日", combined):
                    mo, da = int(dm2.group(1)), int(dm2.group(2))
                    yr = now.year + (1 if now.month >= 11 and mo <= 4 else 0)
                    try:
                        cand = datetime(yr, mo, da, tzinfo=JST).strftime("%Y-%m-%d")
                        if cand >= today_str:
                            event_date = cand
                            break
                    except ValueError:
                        continue
            if not event_date:
                event_date = upd_str[:10] if re.match(r"^20\d{2}-\d{2}-\d{2}", upd_str) else today_str
            if event_date < today_str:
                continue

            category = "stage" if is_stage else "movie"
            event_id = make_event_id(title, event_date, "映画ナタリー")
            stages = parse_ticket_stages_from_text(
                combined, ev_url, reference_year=int(event_date[:4]), event_id=event_id, event_date=event_date
            )

            items.append(
                {
                    "id": event_id,
                    "title": title,
                    "category": category,
                    "event_date": event_date,
                    "event_end_date": event_date,
                    "event_time": "舞台挨拶・先行上映" if is_stage else "劇場公開情報",
                    "region": "全国・その他",
                    "prefecture": "全国・オンライン",
                    "venue": "対象劇場（公式記事参照）",
                    "tags": ["舞台挨拶", "アニメ映画"] if is_stage else ["アニメ映画", "映画ナタリー"],
                    "cast": [],
                    "url": ev_url,
                    "source": "映画ナタリー",
                    "updated_at": updated,
                    "summary": plain_body[:180],
                    "search_text": combined[:400],
                    "ticket_stages": stages,
                }
            )
        return items
