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
    LEGACY_CATEGORY_MAP,
    VALID_CATEGORIES,
    clean_event_title,
    infer_category,
    infer_prefecture_and_region,
    make_event_id,
    make_stage_id,
    normalize_text,
    now_jst,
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
    """确保每条活动记录字段完整且符合前端与推送契约。"""
    title = clean_event_title(raw.get("title", ""))
    event_date = raw.get("event_date") or now_jst().strftime("%Y-%m-%d")
    venue = normalize_text(raw.get("venue") or "会場未定")
    pref = raw.get("prefecture")
    region = raw.get("region")
    if not pref or not region:
        pref, region = infer_prefecture_and_region(f"{venue} {title}")

    event_id = raw.get("id") or make_event_id(title, event_date, venue)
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
        stages.append(
            {
                "id": st.get("id") or make_stage_id(event_id, st_name, st_start),
                "name": st_name,
                "start_at": st_start,
                "end_at": st.get("end_at"),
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
        "event_end_date": raw.get("event_end_date") or event_date,
        "event_time": normalize_text(raw.get("event_time") or "時間は公式情報参照"),
        "region": region,
        "prefecture": pref,
        "venue": venue,
        "tags": tags,
        "cast": cast[:20],
        "url": raw.get("url", ""),
        "source": raw.get("source") or "不明",
        "first_seen_at": raw.get("first_seen_at") or updated_fallback,
        "updated_at": raw.get("updated_at") or updated_fallback,
        "summary": normalize_text(raw.get("summary") or ""),
        "search_text": normalize_text(raw.get("search_text") or "")[:450],
        "ticket_stages": stages,
    }


def merge_events(existing: Dict[str, Any], incoming: Dict[str, Any]) -> Dict[str, Any]:
    """合并同一活动的去重记录，优先保留更完整无截断的标题、最早的 first_seen_at 与多阶段票务。"""
    merged = dict(existing)

    # 标题优先保留未截断（不以 ... / … 结尾）且更完整的版本
    ex_t = merged.get("title", "")
    in_t = incoming.get("title", "")
    ex_trunc = ex_t.endswith("...") or ex_t.endswith("…")
    in_trunc = in_t.endswith("...") or in_t.endswith("…")
    if (ex_trunc and not in_trunc) or (ex_trunc == in_trunc and len(in_t) > len(ex_t) and len(in_t) <= 85):
        merged["title"] = in_t

    # first_seen_at 始终保留最早的首次发现时间
    ex_fs = merged.get("first_seen_at") or ""
    in_fs = incoming.get("first_seen_at") or ""
    if ex_fs and in_fs:
        merged["first_seen_at"] = min(ex_fs, in_fs)
    else:
        merged["first_seen_at"] = ex_fs or in_fs

    # 优先保留更完整的场馆与地区
    if merged.get("prefecture") in {"未定", ""} and incoming.get("prefecture") not in {"未定", ""}:
        merged["prefecture"] = incoming["prefecture"]
        merged["region"] = incoming["region"]
    if len(incoming.get("venue", "")) > len(merged.get("venue", "")) and "未定" not in incoming.get("venue", ""):
        merged["venue"] = incoming["venue"]
    if not merged.get("summary") and incoming.get("summary"):
        merged["summary"] = incoming["summary"]

    # 合并标签与参加人员
    tags = list(merged.get("tags") or [])
    for t in incoming.get("tags") or []:
        if t not in tags:
            tags.append(t)
    merged["tags"] = tags[:12]

    cast = list(merged.get("cast") or [])
    for c in incoming.get("cast") or []:
        if c not in cast:
            cast.append(c)
    merged["cast"] = cast[:20]

    if len(incoming.get("search_text", "")) > len(merged.get("search_text", "")):
        merged["search_text"] = incoming["search_text"]

    # 合并来源
    sources = [s.strip() for s in str(merged.get("source", "")).split("/") if s.strip()]
    if incoming.get("source") and incoming["source"] not in sources:
        sources.append(incoming["source"])
    merged["source"] = " / ".join(sources)

    # 合并多阶段票务（按 start_at + name 去重）
    stage_map: Dict[str, Dict[str, Any]] = {}
    for st in (merged.get("ticket_stages") or []) + (incoming.get("ticket_stages") or []):
        s_key = f"{st.get('start_at') or ''}|{normalize_text(st.get('name', ''))}"
        if s_key not in stage_map:
            stage_map[s_key] = st
        else:
            # 补齐当落日与结束时间
            if not stage_map[s_key].get("result_at") and st.get("result_at"):
                stage_map[s_key]["result_at"] = st["result_at"]
            if not stage_map[s_key].get("end_at") and st.get("end_at"):
                stage_map[s_key]["end_at"] = st["end_at"]

    merged["ticket_stages"] = sorted(
        stage_map.values(), key=lambda s: s.get("start_at") or "9999-12-31T23:59:59+09:00"
    )
    merged["updated_at"] = max(merged.get("updated_at", ""), incoming.get("updated_at", ""))
    return merged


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
    prev_payload = load_json_safe(events_path, {})
    prev_events = prev_payload.get("events", []) if isinstance(prev_payload, dict) else []
    prev_by_url: Dict[str, Dict[str, Any]] = {
        e["url"]: e for e in prev_events if isinstance(e, dict) and e.get("url")
    }
    prev_by_id: Dict[str, Dict[str, Any]] = {
        e["id"]: e for e in prev_events if isinstance(e, dict) and e.get("id")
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

    # 规范化、传承历史 first_seen_at 与已补全的完整标题/详情、过滤已过举办日活动、合并去重
    dedup_map: Dict[str, Dict[str, Any]] = {}
    for raw in collected:
        ev = normalize_event(raw, now_iso)
        if not ev["title"]:
            continue
        if (ev.get("event_end_date") or ev.get("event_date") or "") < cutoff_date:
            continue
        # 若历史上见过同一 URL 或 ID，保留最初的 first_seen_at，并复用更完整的历史标题/详情
        prev = prev_by_url.get(ev.get("url", "")) or prev_by_id.get(ev["id"])
        if prev:
            ev["first_seen_at"] = prev.get("first_seen_at") or prev.get("updated_at") or ev["first_seen_at"]
            prev_t = clean_event_title(prev.get("title", ""))
            if (ev["title"].endswith("...") or ev["title"].endswith("…")) and prev_t and not (prev_t.endswith("...") or prev_t.endswith("…")):
                ev["title"] = prev_t
            if not ev.get("ticket_stages") and prev.get("ticket_stages"):
                ev["ticket_stages"] = prev["ticket_stages"]
            if not ev.get("cast") and prev.get("cast"):
                ev["cast"] = prev["cast"]
            if len(prev.get("search_text", "")) > len(ev.get("search_text", "")):
                ev["search_text"] = prev["search_text"]
        if ev["id"] in dedup_map:
            dedup_map[ev["id"]] = merge_events(dedup_map[ev["id"]], ev)
        else:
            dedup_map[ev["id"]] = ev

    final_events = sorted(
        dedup_map.values(),
        key=lambda e: (
            e["ticket_stages"][0]["start_at"] if e.get("ticket_stages") and e["ticket_stages"][0].get("start_at") else "9999-12-31T23:59:59+09:00",
            e.get("event_date", "9999-12-31"),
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
