# -*- coding: utf-8 -*-
"""关键词匹配的主动推送引擎（支持 Bark iPhone 锁屏推送 + 官方 QQ Bot API，含状态持久化去重）。"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from models import JST, expand_keyword_aliases, normalize_for_match, normalize_text, now_jst


def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def parse_iso_jst(iso_str: Optional[str]) -> Optional[datetime]:
    if not iso_str:
        return None
    try:
        dt = datetime.fromisoformat(iso_str)
        return dt.astimezone(JST) if dt.tzinfo else dt.replace(tzinfo=JST)
    except ValueError:
        return None


def is_event_ignored(event: Dict[str, Any], watchlist: Dict[str, Any]) -> bool:
    """
    最高优先级规则：只要命中「興味なし」（单场 ID / 标题指纹 / 屏蔽词），
    无论是否收藏或命中推し关键词，一律直接跳过不收集、不推送。
    """
    ignored_ids = set(watchlist.get("ignored_event_ids") or [])
    if event.get("id") in ignored_ids:
        return True

    ignored_titles = set(watchlist.get("ignored_title_keys") or [])
    title_fp = normalize_for_match(event.get("title", ""))[:36]
    if title_fp and title_fp in ignored_titles:
        return True

    ignored_kws = [k for k in (watchlist.get("ignored_keywords") or []) if str(k).strip()]
    if ignored_kws:
        haystack = normalize_for_match(
            " ".join(
                [
                    event.get("title", ""),
                    event.get("venue", ""),
                    event.get("summary", ""),
                    " ".join(event.get("cast") or []),
                    " ".join(event.get("tags") or []),
                ]
            )
        )
        for kw in ignored_kws:
            if any(v and v in haystack for v in expand_keyword_aliases(str(kw))):
                return True

    return False


def match_event(event: Dict[str, Any], watchlist: Dict[str, Any]) -> List[str]:
    """
    判断活动是否需要推送：
      1) 先校验「興味なし」最高优先级（命中则直接返回空）
      2) 检查是否属于「お気に入りイベント」（favorite_event_ids）
      3) 检查是否命中「マイ推し」关键词（标题、出演者、标签、场馆、摘要，含假名与别名）
    """
    if is_event_ignored(event, watchlist):
        return []

    matched: List[str] = []
    fav_ids = set(watchlist.get("favorite_event_ids") or [])
    if event.get("id") in fav_ids:
        matched.append("お気に入り")

    keywords = [normalize_text(k) for k in (watchlist.get("keywords") or []) if normalize_text(k)]
    regions = set(watchlist.get("regions") or [])
    prefectures = set(watchlist.get("prefectures") or [])
    categories = set(watchlist.get("categories") or [])

    if categories and event.get("category") not in categories:
        return matched
    if regions and event.get("region") not in regions:
        if not (prefectures and event.get("prefecture") in prefectures):
            return matched
    elif prefectures and event.get("prefecture") not in prefectures:
        return matched

    if not keywords:
        return matched

    # 后台主动推送保持高精度：深度检索标题、出演者(cast)、标签、场馆与摘要（排除新闻尾部的无关推荐文本）
    searchable_raw = " ".join(
        [
            event.get("title", ""),
            event.get("venue", ""),
            event.get("prefecture", ""),
            event.get("summary", ""),
            " ".join(event.get("cast") or []),
            " ".join(event.get("tags") or []),
        ]
    )
    searchable_norm = normalize_for_match(searchable_raw)

    for kw in keywords:
        variants = expand_keyword_aliases(kw)
        if any(v and v in searchable_norm for v in variants):
            matched.append(kw)
    return matched


def build_pending_notifications(
    events: List[Dict[str, Any]],
    watchlist: Dict[str, Any],
    notified_state: Dict[str, str],
    now: Optional[datetime] = None,
) -> List[Dict[str, Any]]:
    """
    计算本次需要发送的全部提醒：
      1. new_event: 首次发现匹配关注的活动
      2. before_{h}h: 票务阶段受付開始前指定小时窗口（兼容 GitHub Actions 定时波动）
    """
    now = now or now_jst()
    remind_hours: List[int] = watchlist.get("remind_before_hours") or [24, 2]
    pending: List[Dict[str, Any]] = []

    for ev in events:
        matched_kws = match_event(ev, watchlist)
        if not matched_kws:
            continue

        ev_id = ev["id"]
        kw_label = " / ".join(matched_kws[:3])
        stages = ev.get("ticket_stages") or []

        # 找最近一个尚未结束的票务阶段用于新活动文案展示
        upcoming_stage = None
        for st in stages:
            end_dt = parse_iso_jst(st.get("end_at"))
            if not end_dt or end_dt >= now:
                upcoming_stage = st
                break

        # 1) 新活动发现提醒
        new_key = f"{ev_id}|event|new_event"
        if new_key not in notified_state:
            stage_desc = "受付情報：公式ページをご確認ください"
            target_url = ev.get("url", "")
            if upcoming_stage:
                sdt = parse_iso_jst(upcoming_stage.get("start_at"))
                if sdt:
                    stage_desc = f"直近受付：{upcoming_stage['name']}（{sdt.strftime('%m/%d %H:%M')} JST〜）"
                target_url = upcoming_stage.get("url") or target_url

            pending.append(
                {
                    "dedup_key": new_key,
                    "type": "new_event",
                    "title": f"【新着イベント】{ev['title']}",
                    "body": (
                        f"推し一致: {kw_label}\n"
                        f"開催日: {ev.get('event_date', '未定')} / {ev.get('prefecture', '未定')} {ev.get('venue', '')}\n"
                        f"{stage_desc}"
                    ),
                    "url": target_url,
                    "event_id": ev_id,
                    "keywords": matched_kws,
                }
            )

        # 2) 各票务阶段受付開始前提醒
        for st in stages:
            start_dt = parse_iso_jst(st.get("start_at"))
            if not start_dt:
                continue
            delta_hours = (start_dt - now).total_seconds() / 3600.0
            if delta_hours <= 0:
                continue

            for h in remind_hours:
                # 宽容窗口：24h -> [21.5, 26.5]；2h -> [0.15, 3.2]；其他 -> [h-1.5, h+1.5]
                if h >= 12:
                    low, high = h - 2.5, h + 2.5
                else:
                    low, high = max(0.1, h - 1.8), h + 1.5

                if low <= delta_hours <= high:
                    st_key = f"{ev_id}|{st['id']}|before_{h}h"
                    if st_key in notified_state:
                        continue
                    remain_text = (
                        f"あと約{int(round(delta_hours))}時間"
                        if delta_hours >= 1
                        else f"あと約{max(1, int(round(delta_hours * 60)))}分"
                    )
                    pending.append(
                        {
                            "dedup_key": st_key,
                            "type": f"before_{h}h",
                            "title": f"【まもなく受付開始・{remain_text}】{ev['title']}",
                            "body": (
                                f"受付段階: {st['name']}\n"
                                f"開始日時: {start_dt.strftime('%Y/%m/%d %H:%M')} JST\n"
                                f"会場: {ev.get('venue', '未定')}（{ev.get('prefecture', '')}）\n"
                                f"推し一致: {kw_label}"
                            ),
                            "url": st.get("url") or ev.get("url", ""),
                            "event_id": ev_id,
                            "keywords": matched_kws,
                        }
                    )

    return pending


def send_bark(bark_url: str, title: str, body: str, url: str = "") -> None:
    """通过 Bark 推送到 iPhone 锁屏通知（无需服务器、无 IP 白名单限制）。"""
    endpoint = bark_url.rstrip("/")
    payload: Dict[str, Any] = {
        "title": title,
        "body": body,
        "group": "アニイベ",
        "sound": "bell",
        "isArchive": "1",
    }
    if url:
        payload["url"] = url

    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        endpoint,
        data=data,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        if resp.status >= 400:
            raise RuntimeError(f"Bark HTTP {resp.status}")


def _get_qq_access_token(app_id: str, app_secret: str) -> str:
    body = json.dumps({"appId": app_id, "clientSecret": app_secret}).encode("utf-8")
    req = urllib.request.Request(
        "https://bots.qq.com/app/getAppAccessToken",
        data=body,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        token = data.get("access_token")
        if not token:
            raise RuntimeError(f"获取 QQ access_token 失败: {data}")
        return token


def send_qq_official_bot(
    app_id: str,
    app_secret: str,
    target_openid: str,
    target_type: str,
    title: str,
    body: str,
    url: str = "",
    sandbox: bool = False,
) -> None:
    """
    通过 QQ 开放平台官方机器人 HTTP API 发送主动消息。
    注意：QQ 开放平台校验源 IP 白名单，建议在固定 IP 或本机 DSH 环境使用。
    """
    token = _get_qq_access_token(app_id, app_secret)
    api_host = "https://sandbox.api.sgroup.qq.com" if sandbox else "https://api.sgroup.qq.com"
    if target_type == "group":
        endpoint = f"{api_host}/v2/groups/{target_openid}/messages"
    else:
        endpoint = f"{api_host}/v2/users/{target_openid}/messages"

    content = f"{title}\n{body}"
    if url:
        content += f"\n🔗 {url}"

    payload = {"content": content, "msg_type": 0}
    req = urllib.request.Request(
        endpoint,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Authorization": f"QQBot {token}",
            "Content-Type": "application/json; charset=utf-8",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        if resp.status >= 400:
            raise RuntimeError(f"QQ Bot HTTP {resp.status}")


def prune_old_state(state: Dict[str, str], keep_days: int = 90) -> Dict[str, str]:
    """清理超过 90 天的旧去重记录，防止状态文件无限膨胀。"""
    cutoff = now_jst() - timedelta(days=keep_days)
    cleaned: Dict[str, str] = {}
    for k, ts in state.items():
        dt = parse_iso_jst(ts)
        if not dt or dt >= cutoff:
            cleaned[k] = ts
    return cleaned


def run_notify(
    events_path: Path,
    watchlist_path: Path,
    state_path: Path,
    dry_run: bool = False,
) -> int:
    payload = load_json(events_path, {})
    events = payload.get("events", []) if isinstance(payload, dict) else []
    watchlist = load_json(watchlist_path, {})
    state = load_json(state_path, {})
    if not isinstance(state, dict):
        state = {}

    pending = build_pending_notifications(events, watchlist, state)
    print(f"[INFO] 検出された通知対象: {len(pending)} 件")

    bark_url = os.environ.get("BARK_URL", "").strip()
    qq_app_id = os.environ.get("QQ_BOT_APP_ID", "").strip()
    qq_app_secret = os.environ.get("QQ_BOT_APP_SECRET", "").strip()
    qq_openid = os.environ.get("QQ_BOT_TARGET_OPENID", "").strip()
    qq_type = os.environ.get("QQ_BOT_TARGET_TYPE", "c2c").strip().lower()
    qq_sandbox = os.environ.get("QQ_BOT_SANDBOX", "false").strip().lower() == "true"
    pwa_base_url = os.environ.get("PWA_BASE_URL", "").strip()

    has_bark = bool(bark_url)
    has_qq = bool(qq_app_id and qq_app_secret and qq_openid)

    if not dry_run and not has_bark and not has_qq:
        print("[INFO] BARK_URL / QQ_BOT_* が未設定のため通知送信をスキップします（状態更新なし）。")
        return 0

    now_iso = now_jst().isoformat()
    sent_count = 0

    for item in pending:
        link = item["url"] or pwa_base_url
        if dry_run:
            print(f"--- [DRY-RUN] {item['title']} ---\n{item['body']}\nURL: {link}\nKey: {item['dedup_key']}")
            state[item["dedup_key"]] = now_iso
            sent_count += 1
            continue

        delivered = False
        if has_bark:
            try:
                send_bark(bark_url, item["title"], item["body"], link)
                delivered = True
                print(f"[OK][Bark] 送信完了: {item['title']}")
            except Exception as exc:
                print(f"[WARN][Bark] 送信失敗: {exc}")

        if has_qq:
            try:
                send_qq_official_bot(
                    qq_app_id,
                    qq_app_secret,
                    qq_openid,
                    qq_type,
                    item["title"],
                    item["body"],
                    link,
                    sandbox=qq_sandbox,
                )
                delivered = True
                print(f"[OK][QQBot] 送信完了: {item['title']}")
            except Exception as exc:
                print(f"[WARN][QQBot] 送信失敗（IP白名单・権限をご確認ください）: {exc}")

        if delivered:
            state[item["dedup_key"]] = now_iso
            sent_count += 1

    state = prune_old_state(state)
    save_json(state_path, state)
    print(f"[DONE] 通知処理完了: {sent_count} 件送信 / 去重記録 {len(state)} 件")
    return sent_count


def main() -> None:
    parser = argparse.ArgumentParser(description="关键词匹配主动推送脚本（Bark + QQ Bot）")
    parser.add_argument("--events", default=str(PROJECT_ROOT / "public" / "data" / "events.json"))
    parser.add_argument("--watchlist", default=str(PROJECT_ROOT / "config" / "watchlist.json"))
    parser.add_argument("--state", default=str(PROJECT_ROOT / "state" / "notified.json"))
    parser.add_argument("--dry-run", action="store_true", help="仅模拟打印通知并验证去重，不实际发网络请求")
    args = parser.parse_args()

    run_notify(
        events_path=Path(args.events),
        watchlist_path=Path(args.watchlist),
        state_path=Path(args.state),
        dry_run=args.dry_run,
    )


if __name__ == "__main__":
    main()
