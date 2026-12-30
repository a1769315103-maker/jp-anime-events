# -*- coding: utf-8 -*-
"""日本动漫/声优/演唱会活动多源采集主脚本（含去重、单源容错降级、手动活动合并与 .ics 生成）。"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import timedelta
from pathlib import Path
from typing import Any, Dict, List

# 确保可直接运行 scripts/collect.py
SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from adapters import ALL_ADAPTERS
from ics_generator import generate_ics_files
from models import (
    KNOWN_ANIME_PEOPLE_SEED,
    LEGACY_CATEGORY_MAP,
    MIXED_SOURCES_NEED_FILTER,
    VALID_CATEGORIES,
    clean_event_title,
    extract_canonical_parts,
    extract_hd_image_from_html,
    infer_category,
    infer_prefecture_and_region,
    is_anime_related_event,
    is_same_event,
    is_valid_person_name,
    make_event_id,
    make_stage_id,
    normalize_text,
    now_jst,
    upgrade_hd_image_url,
)
from sample_data import build_fallback_events


def load_json_safe(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def normalize_event(raw: Dict[str, Any], updated_fallback: str) -> Dict[str, Any]:
    """确保每条活动记录字段完整且符合前端与推送契约（允许 event_date 为空表示日程未定）。"""
    title = clean_event_title(raw.get("title", ""))
    event_date = (raw.get("event_date") or "").strip()
    event_end_date = (raw.get("event_end_date") or event_date).strip()
    venue = normalize_text(raw.get("venue") or "会場未定")
    pref = raw.get("prefecture")
    region = raw.get("region")
    if not pref or not region:
        pref, region = infer_prefecture_and_region(f"{venue} {title}")

    event_id = raw.get("id") or make_event_id(title, event_date or "tbd", venue)
    raw_cat = LEGACY_CATEGORY_MAP.get(raw.get("category") or "", raw.get("category") or "")
    extra_for_cat = " ".join(
        [
            str(raw.get("summary") or ""),
            " ".join(str(t) for t in (raw.get("tags") or [])),
        ]
    )
    if not raw_cat or raw_cat == "other" or raw_cat not in VALID_CATEGORIES:
        category = infer_category(
            title,
            extra_text=extra_for_cat,
            source=str(raw.get("source") or ""),
            venue=venue,
            cast=raw.get("cast") or [],
        )
    else:
        category = raw_cat

    stages: List[Dict[str, Any]] = []
    for st in raw.get("ticket_stages") or []:
        st_name = normalize_text(st.get("name") or "チケット受付")
        st_start = st.get("start_at")
        st_end = st.get("end_at")
        # 票务时间守卫：过滤开始晚于截止，或开始日期晚于明确活动结束日的倒挂阶段
        if st_start and st_end and str(st_start) > str(st_end):
            continue
        if st_start and event_end_date and str(st_start)[:10] > event_end_date:
            continue
        stages.append(
            {
                "id": st.get("id") or make_stage_id(event_id, st_name, st_start),
                "name": st_name,
                "start_at": st_start,
                "end_at": st_end,
                "result_at": st.get("result_at"),
                "url": st.get("url") or raw.get("url", ""),
            }
        )
    stages.sort(key=lambda s: s["start_at"] or s["end_at"] or "9999-12-31T23:59:59+09:00")

    tags = []
    for t in raw.get("tags") or []:
        t_clean = normalize_text(str(t))
        if t_clean and t_clean not in tags:
            tags.append(t_clean)

    cast = []
    for c in raw.get("cast") or []:
        c_clean = normalize_text(str(c))
        if c_clean and c_clean not in cast:
            cast.append(c_clean)

    return {
        "id": event_id,
        "title": title,
        "category": category,
        "event_date": event_date,
        "event_end_date": event_end_date,
        "event_time": normalize_text(raw.get("event_time") or "時間は公式情報参照"),
        "region": region,
        "prefecture": pref,
        "venue": venue,
        "tags": tags,
        "cast": cast[:20],
        "url": raw.get("url", ""),
        "image_url": upgrade_hd_image_url(str(raw.get("image_url") or "")),
        "source": raw.get("source") or "不明",
        "first_seen_at": raw.get("first_seen_at") or updated_fallback,
        "updated_at": raw.get("updated_at") or updated_fallback,
        "summary": normalize_text(raw.get("summary") or ""),
        "search_text": normalize_text(raw.get("search_text") or "")[:450],
        "ticket_stages": stages,
        "updates": list(raw.get("updates") or [])[:8],
        "last_meaningful_update_at": raw.get("last_meaningful_update_at") or "",
    }


def _append_update_log(
    merged: Dict[str, Any], note: str, now_iso: str, source: str = ""
) -> bool:
    """向活动的更新履歴追加一条不重复的实质更新记录，返回是否新增成功。"""
    note_clean = normalize_text(note)
    if not note_clean:
        return False
    updates = list(merged.get("updates") or [])
    if any(u.get("note") == note_clean for u in updates):
        return False
    updates.insert(0, {"at": now_iso, "note": note_clean, "source": source})
    merged["updates"] = updates[:8]
    merged["last_meaningful_update_at"] = now_iso
    return True


def merge_events(
    existing: Dict[str, Any],
    incoming: Dict[str, Any],
    reason: str = "",
    now_iso: str = "",
    is_historical: bool = False,
) -> Dict[str, Any]:
    """
    合并同一活动的重复记录或历史更新：
      - 保留原 id（保护用户的爱心收藏、已读状态与興味なし）；
      - 同城多场次合并为日期区间（min(start) ~ max(end)）并清洗单场次尾巴；
      - 对比历史情报与新情报，若有实质更新（新票务阶段、截止时间、日程变更、新出演者、手办状态推进），
        自动追加到 updates（更新履歴）并更新 last_meaningful_update_at。
    """
    merged = dict(existing)
    ts = now_iso or incoming.get("updated_at") or existing.get("updated_at") or now_jst().isoformat()
    inc_src = incoming.get("source") or ""

    ex_t = merged.get("title", "")
    in_t = incoming.get("title", "")
    ex_cat = merged.get("category") or incoming.get("category") or "other"

    # 1. 标题合并：多场次合并时采用干净基标题；否则优先无截断、无(仮)且信息更完整的版本
    _, _, ex_show, ex_base = extract_canonical_parts(ex_t, ex_cat)
    _, _, in_show, in_base = extract_canonical_parts(in_t, ex_cat)
    if reason == "multi_show" and (ex_show or in_show):
        merged["title"] = ex_base if len(ex_base) >= len(in_base) else in_base
    else:
        ex_trunc = ex_t.endswith("...") or ex_t.endswith("…")
        in_trunc = in_t.endswith("...") or in_t.endswith("…")
        ex_kari = "(仮)" in ex_t or "（仮）" in ex_t
        in_kari = "(仮)" in in_t or "（仮）" in in_t
        if (
            (ex_trunc and not in_trunc)
            or (ex_kari and not in_kari)
            or (ex_trunc == in_trunc and len(in_t) > len(ex_t) and len(in_t) <= 85)
        ):
            merged["title"] = in_t

    # 2. first_seen_at 始终保留最早的首次发现时间
    ex_fs = merged.get("first_seen_at") or ""
    in_fs = incoming.get("first_seen_at") or ""
    if ex_fs and in_fs:
        merged["first_seen_at"] = min(ex_fs, in_fs)
    else:
        merged["first_seen_at"] = ex_fs or in_fs

    # 3. 日期与多场次区间合并 + 实质日程更新检测
    ex_d1 = merged.get("event_date") or ""
    ex_d2 = merged.get("event_end_date") or ex_d1
    in_d1 = incoming.get("event_date") or ""
    in_d2 = incoming.get("event_end_date") or in_d1
    if reason == "multi_show":
        if in_d1 and (not ex_d1 or in_d1 < ex_d1):
            merged["event_date"] = in_d1
        if in_d2 and (not ex_d2 or in_d2 > ex_d2):
            merged["event_end_date"] = in_d2
        # 记录合并后的场次信息
        show_tag = f"{in_d1[5:].replace('-', '/')} {in_show}".strip() if in_d1 else in_show
        if show_tag and show_tag not in (merged.get("summary") or ""):
            cur_sum = merged.get("summary") or ""
            merged["summary"] = (f"{cur_sum} / {show_tag}" if cur_sum else f"開催回：{show_tag}")[:240]
            if is_historical:
                _append_update_log(merged, f"公演回追加：{show_tag}", ts, inc_src)
    elif ex_cat == "figure":
        # 手办优先采用更具体的未来发售日，且状态推进（原型公開→予約開始→本日発売）记录为实质更新
        if in_d1 and ex_d1 and in_d1 > ex_d1 and "発売予定" in (incoming.get("event_time") or ""):
            merged["event_date"] = in_d1
            merged["event_end_date"] = in_d2
            if is_historical:
                _append_update_log(merged, f"発売時期更新：{incoming.get('event_time')}", ts, inc_src)
        ex_time = merged.get("event_time") or ""
        in_time = incoming.get("event_time") or ""
        status_rank = {"新作・予約情報": 0, "新作発表・原型公開": 1, "予約受付中": 2, "本日発売": 3}
        if status_rank.get(in_time, 0) > status_rank.get(ex_time, 0):
            merged["event_time"] = in_time
            if is_historical:
                _append_update_log(merged, f"ステータス更新：{in_time}", ts, inc_src)
    elif is_historical and in_d1 and ex_d1 and in_d1 != ex_d1 and reason == "rescheduled_update":
        merged["event_date"] = in_d1
        merged["event_end_date"] = in_d2
        _append_update_log(merged, f"日程変更：{ex_d1} → {in_d1}", ts, inc_src)

    # 4. 场馆、地区与摘要补全
    if merged.get("prefecture") in {"未定", "", "全国・オンライン"} and incoming.get("prefecture") not in {"未定", "", "全国・オンライン"}:
        merged["prefecture"] = incoming["prefecture"]
        merged["region"] = incoming["region"]
    if len(incoming.get("venue", "")) > len(merged.get("venue", "")) and "未定" not in incoming.get("venue", "") and "詳細" not in incoming.get("venue", ""):
        merged["venue"] = incoming["venue"]
    if not merged.get("summary") and incoming.get("summary"):
        merged["summary"] = incoming["summary"]
    if not merged.get("image_url") and incoming.get("image_url"):
        merged["image_url"] = incoming["image_url"]

    # 5. 标签与出演者合并（历史活动新增出演者记入更新履歴）
    tags = list(merged.get("tags") or [])
    for t in incoming.get("tags") or []:
        if t not in tags:
            tags.append(t)
    merged["tags"] = tags[:12]

    cast = list(merged.get("cast") or [])
    new_cast = [c for c in (incoming.get("cast") or []) if c not in cast]
    if new_cast:
        cast.extend(new_cast)
        merged["cast"] = cast[:20]
        if is_historical and len(merged.get("cast") or []) > len(new_cast):
            _append_update_log(merged, f"出演者追加：{'・'.join(new_cast[:3])}", ts, inc_src)

    if len(incoming.get("search_text", "")) > len(merged.get("search_text", "")):
        merged["search_text"] = incoming["search_text"]

    # 6. 来源合并
    sources = [s.strip() for s in str(merged.get("source", "")).split("/") if s.strip()]
    for s_part in str(inc_src).split("/"):
        s_clean = s_part.strip()
        if s_clean and s_clean not in sources:
            sources.append(s_clean)
    merged["source"] = " / ".join(sources[:5])

    # 7. 多阶段票务/手办预约期合并 + 实质更新检测
    existing_stages = list(merged.get("ticket_stages") or [])
    stage_map: Dict[str, Dict[str, Any]] = {}
    for st in existing_stages:
        s_key = f"{st.get('start_at') or ''}|{normalize_text(st.get('name', ''))}"
        stage_map[s_key] = dict(st)

    for st in incoming.get("ticket_stages") or []:
        s_key = f"{st.get('start_at') or ''}|{normalize_text(st.get('name', ''))}"
        if s_key not in stage_map:
            stage_map[s_key] = dict(st)
            if is_historical:
                _append_update_log(merged, f"新受付追加：{st.get('name', 'チケット受付')}", ts, inc_src)
        else:
            changed_bits = []
            if not stage_map[s_key].get("end_at") and st.get("end_at"):
                stage_map[s_key]["end_at"] = st["end_at"]
                changed_bits.append("締切日時")
            if not stage_map[s_key].get("result_at") and st.get("result_at"):
                stage_map[s_key]["result_at"] = st["result_at"]
                changed_bits.append("当落日")
            if changed_bits and is_historical:
                _append_update_log(
                    merged,
                    f"{st.get('name', '受付')}の{'・'.join(changed_bits)}を更新",
                    ts,
                    inc_src,
                )

    merged["ticket_stages"] = sorted(
        stage_map.values(), key=lambda s: s.get("start_at") or s.get("end_at") or "9999-12-31T23:59:59+09:00"
    )
    merged["updated_at"] = max(merged.get("updated_at", ""), incoming.get("updated_at", ""))
    return merged


def _enrich_missing_images(events: List[Dict[str, Any]], max_fetch: int = 55) -> None:
    """对仍缺少图片的近期重点活动，轻量抓取一次详情页 og:image / 主图（过滤默认 Logo 并升级高清 URL）。"""
    import time
    import urllib.request

    ua = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
        )
    }
    # 仅从活动自身详情页补抓主视觉图（不做跨源借图，避免同角色不同款手办张冠李戴；跳过 Cloudflare 拦截的 news.amiami.jp）
    candidates = [
        ev for ev in events
        if not ev.get("image_url")
        and str(ev.get("url", "")).startswith("http")
        and "news.amiami.jp/" not in str(ev.get("url", ""))
    ]
    candidates.sort(
        key=lambda e: (
            0 if e.get("ticket_stages") else 1,
            0 if e.get("category") in {"movie", "figure", "exhibition"} else 1,
            e.get("event_date", "9999-12-31"),
        )
    )
    fetched = 0
    enriched = 0
    for ev in candidates[:max_fetch]:
        u = ev["url"]
        try:
            req = urllib.request.Request(u, headers=ua)
            with urllib.request.urlopen(req, timeout=8) as resp:
                if "text/html" not in (resp.headers.get("Content-Type") or "").lower():
                    continue
                body = resp.read(160000).decode("utf-8", "ignore")
            img_url = extract_hd_image_from_html(body, u)
            if img_url:
                ev["image_url"] = img_url
                enriched += 1
        except Exception:
            pass
        fetched += 1
        if fetched < max_fetch:
            time.sleep(0.25)
    if enriched:
        print(f"[INFO] 2次画像補完: {fetched} 件を確認し {enriched} 件にクリア画像を追加")


def run_collection(
    output_dir: Path,
    manual_file: Path,
    include_sample: bool = False,
    simulate_fail_source: str = "",
) -> Dict[str, Any]:
    now = now_jst()
    now_iso = now.isoformat()
    # 举办日已过（次日）的普通活动自动清理，只保留今天及未来的活动
    cutoff_date = now.strftime("%Y-%m-%d")

    output_dir.mkdir(parents=True, exist_ok=True)
    events_path = output_dir / "events.json"

    # 读取上一次有效数据：既用于单源失败降级，也用于保留历史 first_seen_at 与已补全的完整标题/详情
    # 同时剔除已下线数据源（コラボカフェ / ピロト / ゲーマーズ / メガホビ），避免旧数据或合并残留阶段被重新带回
    retired_sources = {"コラボカフェ", "ピロト", "ゲーマーズ", "メガホビ"}
    retired_domains = ("collabo-cafe.com", "piro-to.com", "gamers.co.jp", "megahobby.jp")
    prev_payload = load_json_safe(events_path, {})
    raw_prev_events = prev_payload.get("events", []) if isinstance(prev_payload, dict) else []
    prev_events = [
        e for e in raw_prev_events
        if isinstance(e, dict) and str(e.get("source") or "") not in retired_sources
    ]
    for e in prev_events:
        # 清洗多源合并条目中已下线来源名与对应的残留票务阶段（如旧 コラボカフェ 侧边栏错抓的假票务日期）
        src_parts = [p.strip() for p in str(e.get("source") or "").split("/") if p.strip()]
        clean_parts = [p for p in src_parts if p not in retired_sources]
        if clean_parts and len(clean_parts) != len(src_parts):
            e["source"] = " / ".join(clean_parts)
        if isinstance(e.get("ticket_stages"), list):
            e["ticket_stages"] = [
                st for st in e["ticket_stages"]
                if not any(d in str(st.get("url") or "") for d in retired_domains)
            ]
        # 清理此前跨源借图给 あみあみニュース 误配的非 amiami.jp 域名图片，避免继续沿用错图
        if e.get("source") == "あみあみニュース":
            img = str(e.get("image_url") or "")
            if img and "amiami.jp" not in img:
                e["image_url"] = ""
    prev_by_url: Dict[str, Dict[str, Any]] = {
        e["url"]: e for e in prev_events if e.get("url")
    }
    prev_by_id: Dict[str, Dict[str, Any]] = {
        e["id"]: e for e in prev_events if e.get("id")
    }

    source_reports: List[Dict[str, Any]] = []
    collected: List[Dict[str, Any]] = []
    failed_sources: set[str] = set()

    for adapter_cls in ALL_ADAPTERS:
        adapter = adapter_cls()
        try:
            if simulate_fail_source and simulate_fail_source.lower() in adapter.name.lower():
                raise RuntimeError(f"模拟单源抓取失败: {adapter.name}")
            items = adapter.collect()
            source_reports.append(
                {"source": adapter.name, "status": "ok", "count": len(items), "error": None}
            )
            collected.extend(items)
            print(f"[OK] {adapter.name}: 取得 {len(items)} 件")
        except Exception as exc:
            failed_sources.add(adapter.name)
            source_reports.append(
                {"source": adapter.name, "status": "error", "count": 0, "error": str(exc)}
            )
            print(f"[WARN] {adapter.name} 失敗（優雅降級します）: {exc}")

    # 若有数据源失败，保留上一次来自该失败源且未过期的有效数据，避免清空页面
    preserved_count = 0
    if failed_sources and prev_events:
        for ev in prev_events:
            ev_source = str(ev.get("source", ""))
            if any(fs in ev_source for fs in failed_sources):
                if (ev.get("event_end_date") or ev.get("event_date") or "") >= cutoff_date:
                    collected.append(ev)
                    preserved_count += 1
        if preserved_count:
            print(f"[INFO] 失敗ソースの前回有効データを {preserved_count} 件保持しました")

    # 合并手动维护的重点活动（config/manual_events.json）
    manual_items = load_json_safe(manual_file, [])
    if isinstance(manual_items, list):
        for item in manual_items:
            if isinstance(item, dict) and item.get("title"):
                collected.append(item)

    # 若外部源全部失败且无历史实时数据，或显式开启 --include-sample，注入高质量内置示例数据
    used_fallback = False
    if include_sample or len(collected) < 3:
        used_fallback = True
        collected.extend(build_fallback_events())
        print("[INFO] 組み込みサンプルデータ（多段階チケット例）を補完しました")

    # 加载并自动扩充已知声优 / 动画歌手名单（种子 + state/known_seiyu.json + 强动画源本轮 cast + 用户 watchlist 关键词）
    seiyu_state_path = PROJECT_ROOT / "state" / "known_seiyu.json"
    saved_seiyu = load_json_safe(seiyu_state_path, [])
    known_people: set[str] = set(KNOWN_ANIME_PEOPLE_SEED)
    if isinstance(saved_seiyu, list):
        for x in saved_seiyu:
            xn = normalize_text(str(x))
            if is_valid_person_name(xn):
                known_people.add(xn)

    watchlist_data = load_json_safe(PROJECT_ROOT / "config" / "watchlist.json", {})
    seen_event_ids: set[str] = set()
    forced_new_event_ids: set[str] = set()
    ignored_event_ids: set[str] = set()
    if isinstance(watchlist_data, dict):
        for kw in watchlist_data.get("keywords") or []:
            kw_clean = normalize_text(str(kw))
            if is_valid_person_name(kw_clean):
                known_people.add(kw_clean)
        seen_event_ids = {str(x) for x in (watchlist_data.get("seen_event_ids") or []) if x}
        forced_new_event_ids = {str(x) for x in (watchlist_data.get("forced_new_event_ids") or []) if x}
        ignored_event_ids = {str(x) for x in (watchlist_data.get("ignored_event_ids") or []) if x}

    # 过期活动保留策略：仅清理已取消 NEW 的过期活动；仍处于 NEW 状态（未看过且在 72h 窗口内，或手动标回 NEW）的过期活动继续保留
    new_retention_cutoff_iso = (now - timedelta(hours=72)).isoformat()

    def _is_still_new_for_retention(ev_obj: Dict[str, Any]) -> bool:
        ev_id = str(ev_obj.get("id") or "")
        if ev_id and ev_id in ignored_event_ids:
            return False
        if ev_id and ev_id in forced_new_event_ids:
            return True
        if ev_id and ev_id in seen_event_ids:
            return False
        first_seen = str(ev_obj.get("first_seen_at") or ev_obj.get("updated_at") or now_iso)
        return first_seen >= new_retention_cutoff_iso

    # 从强动画源本轮抓到的 cast 自动学习新声优/动画歌手
    for raw in collected:
        src = str(raw.get("source") or "")
        if any(ts in src for ts in ["アニメハック", "アニメ・展示会ニュース", "チケットぴあ", "声優グランプリ"]):
            for actor in raw.get("cast") or []:
                a_clean = normalize_text(str(actor))
                if is_valid_person_name(a_clean):
                    known_people.add(a_clean)

    # 规范化、过滤非动画内容、与历史记录智能语义比对（合并新情报并保留原 ID）、过滤已取消 NEW 的过期活动、本轮智能去重合并
    tbd_cutoff_iso = (now - timedelta(days=45)).isoformat()
    active_prev_events: List[Dict[str, Any]] = [
        e for e in prev_events
        if isinstance(e, dict)
        and str(e.get("source") or "") not in retired_sources
        and (
            (e.get("event_end_date") or e.get("event_date") or "") >= cutoff_date
            or (not e.get("event_date") and (e.get("first_seen_at") or "") >= tbd_cutoff_iso)
            or _is_still_new_for_retention(e)
        )
    ]

    dedup_list: List[Dict[str, Any]] = []
    merged_hist_count = 0
    merged_dup_count = 0
    filtered_non_anime = 0

    for raw in collected:
        ev = normalize_event(raw, now_iso)
        if not ev["title"]:
            continue
        # 先查历史记录以获取真实 id 与 first_seen_at，避免新抓到的过期活动误判 NEW 状态
        prev_hint = prev_by_url.get(ev.get("url", "")) or prev_by_id.get(ev["id"])
        check_ev = prev_hint if prev_hint else ev
        # 有明确日期且已过举办日时：
        # 1) 从未收录过的已过期旧档不入库；
        # 2) 已收录过且仍带 NEW（未看过取消 NEW）的活动继续保留，看过取消 NEW 后才过期删除
        ev_end = ev.get("event_end_date") or ev.get("event_date") or ""
        if ev_end and ev_end < cutoff_date:
            if not (prev_hint and _is_still_new_for_retention(prev_hint)):
                continue
        if not ev_end and (check_ev.get("first_seen_at") or now_iso) < tbd_cutoff_iso:
            continue
        is_anime_ok, anime_reason = is_anime_related_event(ev, known_people)
        if not is_anime_ok:
            filtered_non_anime += 1
            continue

        # 阶段 A：优先在本轮已收录列表中查找重复/同城多场次，直接合一
        matched_in_batch = False
        for idx, cur in enumerate(dedup_list):
            same, reason = is_same_event(cur, ev)
            if same:
                dedup_list[idx] = merge_events(cur, ev, reason=reason, now_iso=now_iso, is_historical=False)
                matched_in_batch = True
                merged_dup_count += 1
                break
        if matched_in_batch:
            continue

        # 阶段 B：与历史 events.json 做精确 + 语义比对，若命中已有记录则沿用原 ID 并追加新情报
        prev = prev_by_url.get(ev.get("url", "")) or prev_by_id.get(ev["id"])
        hist_reason = "exact_id" if prev else ""
        if not prev:
            for pe in active_prev_events:
                same, r = is_same_event(pe, ev)
                if same:
                    prev = pe
                    hist_reason = r
                    break

        if prev:
            # 再次确认该历史 ID 尚未出现在本轮 dedup_list 中（避免跨源多条同时命中同一历史活动）
            existing_idx = next((i for i, cur in enumerate(dedup_list) if cur["id"] == prev["id"]), None)
            if existing_idx is not None:
                dedup_list[existing_idx] = merge_events(
                    dedup_list[existing_idx], ev, reason=hist_reason, now_iso=now_iso, is_historical=True
                )
                merged_dup_count += 1
            else:
                base_prev = normalize_event(prev, prev.get("first_seen_at") or prev.get("updated_at") or now_iso)
                base_prev["id"] = prev["id"]
                base_prev["first_seen_at"] = prev.get("first_seen_at") or prev.get("updated_at") or now_iso
                merged_ev = merge_events(
                    base_prev, ev, reason=hist_reason, now_iso=now_iso, is_historical=True
                )
                dedup_list.append(merged_ev)
                merged_hist_count += 1
        else:
            dedup_list.append(ev)

    # 保留历史中已过举办日但仍处于 NEW（未看过取消 NEW）的活动（即使原网站已将其下架）
    retained_expired_new = 0
    dedup_ids = {str(e.get("id") or "") for e in dedup_list}
    for pe in prev_events:
        if not isinstance(pe, dict):
            continue
        if str(pe.get("source") or "") in retired_sources:
            continue
        pe_id = str(pe.get("id") or "")
        if not pe_id or pe_id in dedup_ids:
            continue
        pe_end = str(pe.get("event_end_date") or pe.get("event_date") or "")
        if pe_end and pe_end < cutoff_date and _is_still_new_for_retention(pe):
            kept = normalize_event(pe, pe.get("first_seen_at") or pe.get("updated_at") or now_iso)
            kept["id"] = pe_id
            kept["first_seen_at"] = pe.get("first_seen_at") or pe.get("updated_at") or now_iso
            dedup_list.append(kept)
            dedup_ids.add(pe_id)
            retained_expired_new += 1

    print(
        f"[INFO] アニメ関連フィルタ除外 {filtered_non_anime} 件（学習済み声優・アーティスト {len(known_people)} 名） / "
        f"スマート重複排除: 本回重複統合 {merged_dup_count} 件 / 履歴突き合わせ継続 {merged_hist_count} 件"
        + (f" / 未読NEW期限切れ保持 {retained_expired_new} 件" if retained_expired_new else "")
    )

    try:
        seiyu_state_path.parent.mkdir(parents=True, exist_ok=True)
        seiyu_state_path.write_text(
            json.dumps(sorted(known_people)[:600], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception:
        pass

    # 二次补图：对本轮去重后仍缺少 image_url 的活动，礼貌补抓详情页 og:image / 主视觉图（每次最多 55 条，历史已抓到的自动继承不重抓）
    _enrich_missing_images(dedup_list, max_fetch=55)

    final_events = sorted(
        dedup_list,
        key=lambda e: (
            e["ticket_stages"][0]["start_at"] if e.get("ticket_stages") and e["ticket_stages"][0].get("start_at") else "9999-12-31T23:59:59+09:00",
            e.get("event_date") or "9999-12-31",
        ),
    )

    payload = {
        "generated_at": now_iso,
        "timezone": "Asia/Tokyo",
        "total": len(final_events),
        "used_fallback_samples": used_fallback,
        "sources": source_reports,
        "events": final_events,
    }
    events_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # 生成订阅总日历与单阶段静态 .ics 文件
    ics_stats = generate_ics_files(final_events, output_dir)
    print(
        f"[DONE] 出力完了: {len(final_events)} 件のイベント / "
        f"ICS {ics_stats['stage_files']} ファイル（合計 {ics_stats['total_vevents']} 予定）"
    )
    return {
        "total": len(final_events),
        "sources": source_reports,
        "preserved_count": preserved_count,
        "ics": ics_stats,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="日本动漫/声优/演唱会活动多源采集器")
    parser.add_argument(
        "--output-dir",
        default=str(PROJECT_ROOT / "public" / "data"),
        help="静态 JSON 与 ICS 输出目录（默认 public/data）",
    )
    parser.add_argument(
        "--manual-file",
        default=str(PROJECT_ROOT / "config" / "manual_events.json"),
        help="手动补充活动配置文件路径",
    )
    parser.add_argument(
        "--include-sample",
        action="store_true",
        help="强制合并内置示例数据（便于本地开发与全状态展示）",
    )
    parser.add_argument(
        "--simulate-fail",
        default="",
        help="模拟指定数据源名称失败，用于单源容错降级测试",
    )
    args = parser.parse_args()

    run_collection(
        output_dir=Path(args.output_dir),
        manual_file=Path(args.manual_file),
        include_sample=args.include_sample,
        simulate_fail_source=args.simulate_fail,
    )


if __name__ == "__main__":
    main()
