# -*- coding: utf-8 -*-
"""RFC 5545 标准 .ics 日历生成器（适配 iPhone 原生日历与三档开票提醒）。"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

from models import JST, now_jst

VTIMEZONE_TOKYO = [
    "BEGIN:VTIMEZONE",
    "TZID:Asia/Tokyo",
    "X-LIC-LOCATION:Asia/Tokyo",
    "BEGIN:STANDARD",
    "TZOFFSETFROM:+0900",
    "TZOFFSETTO:+0900",
    "TZNAME:JST",
    "DTSTART:19700101T000000",
    "END:STANDARD",
    "END:VTIMEZONE",
]


def _escape_ics(text: str) -> str:
    if not text:
        return ""
    return (
        text.replace("\\", "\\\\")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
        .replace(",", "\\,")
        .replace(";", "\\;")
    )


def _fold_line(line: str) -> str:
    """按 RFC 5545 规范在 75 字节附近折叠长行。"""
    encoded = line.encode("utf-8")
    if len(encoded) <= 75:
        return line
    chunks: List[str] = []
    current = ""
    for ch in line:
        if len((current + ch).encode("utf-8")) > 72:
            chunks.append(current)
            current = " " + ch
        else:
            current += ch
    if current:
        chunks.append(current)
    return "\r\n".join(chunks)


def _parse_iso_jst(iso_str: Optional[str]) -> Optional[datetime]:
    if not iso_str:
        return None
    try:
        dt = datetime.fromisoformat(iso_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=JST)
        return dt.astimezone(JST)
    except ValueError:
        return None


def _build_stage_vevent(event: Dict[str, Any], stage: Dict[str, Any], dtstamp: str) -> List[str]:
    start_dt = _parse_iso_jst(stage.get("start_at"))
    if not start_dt:
        return []
    # 日程条目默认为受付開始后 30 分钟，便于在日历中清晰定位开抢时刻
    end_dt = start_dt + timedelta(minutes=30)
    end_label = stage.get("end_at", "")
    result_label = stage.get("result_at", "")

    summary = f"【受付開始】{event['title']}（{stage['name']}）"
    desc_lines = [
        f"イベント: {event['title']}",
        f"受付段階: {stage['name']}",
        f"開催日: {event.get('event_date', '未定')} {event.get('event_time', '')}",
        f"会場: {event.get('venue', '未定')}（{event.get('prefecture', '')}）",
        f"受付開始: {start_dt.strftime('%Y/%m/%d %H:%M')} JST",
    ]
    if end_label:
        end_parsed = _parse_iso_jst(end_label)
        if end_parsed:
            desc_lines.append(f"受付締切: {end_parsed.strftime('%Y/%m/%d %H:%M')} JST")
    if result_label:
        res_parsed = _parse_iso_jst(result_label)
        if res_parsed:
            desc_lines.append(f"当落発表: {res_parsed.strftime('%Y/%m/%d %H:%M')} JST")
    ticket_url = stage.get("url") or event.get("url", "")
    if ticket_url:
        desc_lines.append(f"公式・チケットURL: {ticket_url}")

    uid = f"{event['id']}-{stage['id']}@anievent.jp"
    location = f"{event.get('venue', '')} ({event.get('prefecture', '')})".strip()

    lines = [
        "BEGIN:VEVENT",
        f"UID:{uid}",
        f"DTSTAMP:{dtstamp}",
        f"DTSTART;TZID=Asia/Tokyo:{start_dt.strftime('%Y%m%dT%H%M%S')}",
        f"DTEND;TZID=Asia/Tokyo:{end_dt.strftime('%Y%m%dT%H%M%S')}",
        f"SUMMARY:{_escape_ics(summary)}",
        f"LOCATION:{_escape_ics(location)}",
        f"DESCRIPTION:{_escape_ics(chr(10).join(desc_lines))}",
        f"URL:{ticket_url}",
        # 受付開始前 1 天、1 小时、15 分钟三档闹钟提醒
        "BEGIN:VALARM",
        "ACTION:DISPLAY",
        "TRIGGER:-P1D",
        f"DESCRIPTION:{_escape_ics('明日受付開始: ' + event['title'])}",
        "END:VALARM",
        "BEGIN:VALARM",
        "ACTION:DISPLAY",
        "TRIGGER:-PT1H",
        f"DESCRIPTION:{_escape_ics('1時間後に受付開始: ' + event['title'])}",
        "END:VALARM",
        "BEGIN:VALARM",
        "ACTION:DISPLAY",
        "TRIGGER:-PT15M",
        f"DESCRIPTION:{_escape_ics('まもなく受付開始（15分前）: ' + event['title'])}",
        "END:VALARM",
        "END:VEVENT",
    ]
    return lines


def _build_event_day_vevent(event: Dict[str, Any], dtstamp: str) -> List[str]:
    """为无明确票务时间的活动生成举办日全天日程。"""
    date_str = event.get("event_date", "")
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", date_str):
        return []
    start_d = datetime.strptime(date_str, "%Y-%m-%d").date()
    end_str = event.get("event_end_date") or date_str
    try:
        end_d = datetime.strptime(end_str, "%Y-%m-%d").date() + timedelta(days=1)
    except ValueError:
        end_d = start_d + timedelta(days=1)

    uid = f"{event['id']}-eventday@anievent.jp"
    url = event.get("url", "")
    location = f"{event.get('venue', '')} ({event.get('prefecture', '')})".strip()
    desc = f"イベント: {event['title']}\n時間: {event.get('event_time', '')}\n会場: {location}\nURL: {url}"

    return [
        "BEGIN:VEVENT",
        f"UID:{uid}",
        f"DTSTAMP:{dtstamp}",
        f"DTSTART;VALUE=DATE:{start_d.strftime('%Y%m%d')}",
        f"DTEND;VALUE=DATE:{end_d.strftime('%Y%m%d')}",
        f"SUMMARY:{_escape_ics('【開催】' + event['title'])}",
        f"LOCATION:{_escape_ics(location)}",
        f"DESCRIPTION:{_escape_ics(desc)}",
        f"URL:{url}",
        "BEGIN:VALARM",
        "ACTION:DISPLAY",
        "TRIGGER:-P1D",
        f"DESCRIPTION:{_escape_ics('明日開催: ' + event['title'])}",
        "END:VALARM",
        "END:VEVENT",
    ]


def render_ics(vevent_blocks: List[List[str]], cal_name: str = "アニイベ｜アニメ・声優イベント") -> str:
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//AniEvent JP//Ticket Tracker//JA",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{_escape_ics(cal_name)}",
        "X-WR-TIMEZONE:Asia/Tokyo",
        "REFRESH-INTERVAL;VALUE=DURATION:PT2H",
        "X-PUBLISHED-TTL:PT2H",
        *VTIMEZONE_TOKYO,
    ]
    for block in vevent_blocks:
        lines.extend(block)
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold_line(line) for line in lines) + "\r\n"


def generate_ics_files(events: List[Dict[str, Any]], output_dir: Path) -> Dict[str, int]:
    """
    输出：
      1. output_dir/calendar.ics（全活动可订阅总日历）
      2. output_dir/ics/<event_id>__<stage_id>.ics（单阶段静态 .ics，完美兼容 iPhone PWA Standalone）
      3. output_dir/ics/<event_id>__event.ics（无票务阶段时的举办日静态 .ics）
    """
    ics_dir = output_dir / "ics"
    ics_dir.mkdir(parents=True, exist_ok=True)
    # 清理旧的单个 ics 文件
    for old_file in ics_dir.glob("*.ics"):
        old_file.unlink(missing_ok=True)

    dtstamp = now_jst().astimezone(JST).strftime("%Y%m%dT%H%M%SZ")
    all_blocks: List[List[str]] = []
    stage_files_count = 0

    for ev in events:
        stages = ev.get("ticket_stages") or []
        has_valid_stage = False
        for st in stages:
            block = _build_stage_vevent(ev, st, dtstamp)
            if block:
                has_valid_stage = True
                all_blocks.append(block)
                safe_name = re.sub(r"[^a-zA-Z0-9_\-]", "_", f"{ev['id']}__{st['id']}")
                (ics_dir / f"{safe_name}.ics").write_text(
                    render_ics([block], cal_name=ev["title"]), encoding="utf-8"
                )
                stage_files_count += 1

        if not has_valid_stage:
            day_block = _build_event_day_vevent(ev, dtstamp)
            if day_block:
                all_blocks.append(day_block)
                safe_name = re.sub(r"[^a-zA-Z0-9_\-]", "_", f"{ev['id']}__event")
                (ics_dir / f"{safe_name}.ics").write_text(
                    render_ics([day_block], cal_name=ev["title"]), encoding="utf-8"
                )
                stage_files_count += 1

    (output_dir / "calendar.ics").write_text(render_ics(all_blocks), encoding="utf-8")
    return {"total_vevents": len(all_blocks), "stage_files": stage_files_count}
