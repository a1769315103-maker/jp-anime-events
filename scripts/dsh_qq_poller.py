# -*- coding: utf-8 -*-
"""
DSH 官方 QQ 机器人本地定时拉取与主动推送脚本（绕开 GitHub Actions 动态 IP 限制）。

使用场景：
  您的 DSH（DeepSeek Harness + @tencent-connect/dsh-qqbot）运行在当前 Windows 电脑上。
  本脚本定时拉取 GitHub Pages 公开托管的 events.json，比对本地 watchlist.json 与去重记录：
  - 支持模式 A：直连 QQ 开放平台官方 Bot API（适用于已配置白名单或沙箱环境）
  - 支持模式 B：调用自定义 Webhook / 输出标准化提醒消息供 DSH Cron / Agent 的 send_qq_message 工具主动发出
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from pathlib import Path
from typing import Any, Dict, List

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from models import now_jst
from notify import (
    build_pending_notifications,
    load_json,
    prune_old_state,
    save_json,
    send_bark,
    send_qq_official_bot,
)


def load_dotenv(env_path: Path) -> None:
    """轻量读取本地 .env 文件（仅填充尚未设置的环境变量）。"""
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


def fetch_events(events_source: str) -> List[Dict[str, Any]]:
    """支持 HTTPS URL（GitHub Pages 公开 events.json）或本地文件路径。"""
    if events_source.startswith(("http://", "https://")):
        req = urllib.request.Request(
            events_source,
            headers={"User-Agent": "AniEvent-DSH-Poller/1.0"},
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    else:
        payload = load_json(Path(events_source), {})
    return payload.get("events", []) if isinstance(payload, dict) else []


def send_dsh_webhook(webhook_url: str, item: Dict[str, Any]) -> None:
    """若 DSH 安装了外部消息桥接/Webhook 插件，可直接 POST 推送给 DSH。"""
    payload = {
        "title": item["title"],
        "message": f"{item['title']}\n{item['body']}\n{item['url']}",
        "url": item["url"],
        "source": "jp-anime-events",
    }
    req = urllib.request.Request(
        webhook_url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        if resp.status >= 400:
            raise RuntimeError(f"DSH Webhook HTTP {resp.status}")


def main() -> None:
    parser = argparse.ArgumentParser(description="DSH 本地定时拉取 events.json 并推送到官方 QQ 机器人")
    parser.add_argument("--env", default=str(PROJECT_ROOT / ".env"), help="本地环境变量文件（默认 .env）")
    parser.add_argument("--events-url", default="", help="公开 events.json URL 或本地路径（覆盖环境变量 EVENTS_JSON_URL）")
    parser.add_argument("--watchlist", default=str(PROJECT_ROOT / "config" / "watchlist.json"))
    parser.add_argument("--state", default=str(PROJECT_ROOT / "state" / "dsh_notified.json"))
    parser.add_argument("--json-output", action="store_true", help="将待推送列表以 JSON 输出到 stdout（便于 DSH Agent/Cron 读取并调用 send_qq_message）")
    parser.add_argument("--dry-run", action="store_true", help="仅模拟检查，不发送消息也不写入状态")
    args = parser.parse_args()

    load_dotenv(Path(args.env))

    events_source = (
        args.events_url
        or os.environ.get("EVENTS_JSON_URL", "").strip()
        or str(PROJECT_ROOT / "public" / "data" / "events.json")
    )
    events = fetch_events(events_source)
    watchlist = load_json(Path(args.watchlist), {})
    state = load_json(Path(args.state), {})
    if not isinstance(state, dict):
        state = {}

    pending = build_pending_notifications(events, watchlist, state)

    if args.json_output:
        print(json.dumps({"count": len(pending), "notifications": pending}, ensure_ascii=False, indent=2))
        if not args.dry_run and pending:
            now_iso = now_jst().isoformat()
            for item in pending:
                state[item["dedup_key"]] = now_iso
            save_json(Path(args.state), prune_old_state(state))
        return

    if not pending:
        print("[DSH Poller] 新規の通知対象はありません。")
        return

    dsh_webhook = os.environ.get("DSH_WEBHOOK_URL", "").strip()
    qq_app_id = os.environ.get("QQ_BOT_APP_ID", "").strip()
    qq_app_secret = os.environ.get("QQ_BOT_APP_SECRET", "").strip()
    qq_openid = os.environ.get("QQ_BOT_TARGET_OPENID", "").strip()
    qq_type = os.environ.get("QQ_BOT_TARGET_TYPE", "c2c").strip().lower()
    qq_sandbox = os.environ.get("QQ_BOT_SANDBOX", "false").strip().lower() == "true"
    bark_url = os.environ.get("BARK_URL", "").strip()

    now_iso = now_jst().isoformat()
    sent = 0
    for item in pending:
        if args.dry_run:
            print(f"[DRY-RUN] {item['title']}\n{item['body']}\n{item['url']}\n")
            continue

        delivered = False
        if dsh_webhook:
            try:
                send_dsh_webhook(dsh_webhook, item)
                delivered = True
                print(f"[OK][DSH Webhook] {item['title']}")
            except Exception as exc:
                print(f"[WARN][DSH Webhook] {exc}")

        if qq_app_id and qq_app_secret and qq_openid:
            try:
                send_qq_official_bot(
                    qq_app_id, qq_app_secret, qq_openid, qq_type,
                    item["title"], item["body"], item["url"], sandbox=qq_sandbox,
                )
                delivered = True
                print(f"[OK][QQBot] {item['title']}")
            except Exception as exc:
                print(f"[WARN][QQBot] {exc}")

        if not delivered and bark_url:
            try:
                send_bark(bark_url, item["title"], item["body"], item["url"])
                delivered = True
                print(f"[OK][Bark 兜底] {item['title']}")
            except Exception as exc:
                print(f"[WARN][Bark] {exc}")

        if delivered:
            state[item["dedup_key"]] = now_iso
            sent += 1

    if not args.dry_run:
        save_json(Path(args.state), prune_old_state(state))
        print(f"[DSH Poller] 完了: {sent}/{len(pending)} 件送信")


if __name__ == "__main__":
    main()
