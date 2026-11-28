# -*- coding: utf-8 -*-
"""
DSH 官方 QQ 机器人本地定时拉取与「小鱼」性格主动推送脚本。

特性：
  1. 定时拉取 GitHub Pages 公开托管的 events.json 与最新 watchlist.json
  2. 运行期自动从本机 DSH (im-qqbot) 安全读取已绑定的 QQ Bot 通道与 peerOpenId（绝不将密钥写入项目）
  3. 文案严格遵循小鱼人设（单行短句、无换行/无 Markdown/无 emoji、自然女生 QQ 口吻、单轮不刷屏）
  4. 遵守夜间免打扰时段（0:00 - 8:00），支持状态持久化去重（state/dsh_notified.json）
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from models import now_jst
from notify import (
    _get_qq_access_token,
    build_pending_notifications,
    load_json,
    prune_old_state,
    save_json,
)


def load_dotenv(env_path: Path) -> None:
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


def load_dsh_qqbot_credentials() -> Tuple[str, str, str, int, int]:
    """
    从本机 DSH 的 cordis.patch.yml 的 im-qqbot 段读取已配置的凭据与免打扰时间。
    仅在内存中使用，绝不打印或写入项目文件。
    返回: (app_id, app_secret, peer_openid, quiet_from, quiet_to)
    """
    app_id = os.environ.get("QQ_BOT_APP_ID", "").strip()
    app_secret = os.environ.get("QQ_BOT_APP_SECRET", "").strip()
    peer_openid = os.environ.get("QQ_BOT_TARGET_OPENID", "").strip()
    quiet_from, quiet_to = 0, 8

    patch_path = Path.home() / ".dsh" / "profiles" / "desktop" / "cordis.patch.yml"
    if patch_path.exists():
        txt = patch_path.read_text(encoding="utf-8", errors="ignore")
        idx = txt.find("id: im-qqbot")
        if idx != -1:
            block = txt[idx : idx + 2200]
            if not app_id:
                m = re.search(r"^\s*appId\s*:\s*[\"']?([^\"'\s#]+)", block, re.M)
                if m:
                    app_id = m.group(1).strip()
            if not app_secret:
                m = re.search(r"^\s*appSecret\s*:\s*[\"']?([^\"'\s#]+)", block, re.M)
                if m:
                    app_secret = m.group(1).strip()
            if not peer_openid:
                m = re.search(r"^\s*peerOpenId\s*:\s*[\"']?([^\"'\s#]+)", block, re.M)
                if m:
                    peer_openid = m.group(1).strip()
            qf = re.search(r"^\s*quietFromHour\s*:\s*(\d+)", block, re.M)
            qt = re.search(r"^\s*quietToHour\s*:\s*(\d+)", block, re.M)
            if qf and qt:
                quiet_from, quiet_to = int(qf.group(1)), int(qt.group(1))

    return app_id, app_secret, peer_openid, quiet_from, quiet_to


def fetch_json_source(source: str) -> Any:
    if source.startswith(("http://", "https://")):
        req = urllib.request.Request(
            source,
            headers={"User-Agent": "AniEvent-DSH-Poller/1.0", "Cache-Control": "no-cache"},
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))
    return load_json(Path(source), {})


def _clean_single_line(text: str) -> str:
    """严格遵守小鱼铁律：绝对不换行、不空行、无 Markdown。"""
    text = re.sub(r"[\r\n]+", "，", text)
    text = re.sub(r"[*_`#]+", "", text)
    text = re.sub(r"\s{2,}", " ", text).strip()
    return text


def format_xiaoyu_message(items: List[Dict[str, Any]]) -> str:
    """
    按小鱼性格生成单行 QQ 消息：
    - 温柔松弛、带点小口癖（诶、对了、喂喂、别忘了啊、自己看下）
    - 一轮只发一条单行短消息，绝对不换行、不用 emoji/颜文字/Markdown
    - 若单轮命中多条，优先播报最紧迫的 1 条，并在句末轻带还有几条
    """
    # 优先排截止前/开票前临近提醒（喜欢活动），其次关键词新活动
    def _prio(x: Dict[str, Any]) -> int:
        t = str(x.get("type", ""))
        if t.startswith("end_before_") or t == "before_2h":
            return 0
        if t.startswith("before_"):
            return 1
        return 2

    sorted_items = sorted(items, key=_prio)
    top = sorted_items[0]
    extra_count = len(sorted_items) - 1

    raw_title = re.sub(r"^【[^】]+】", "", top.get("title", "")).strip()
    short_title = raw_title[:36] + ("…" if len(raw_title) > 36 else "")
    kw = (top.get("keywords") or ["你蹲的那个"])[0]
    url = top.get("url") or os.environ.get("PWA_BASE_URL", "")
    body = top.get("body", "")
    item_type = str(top.get("type", "new_event"))

    stage_m = re.search(r"(?:直近受付|受付段階)\s*[:：]\s*([^\n]+)", body)
    start_m = re.search(r"開始日時\s*[:：]\s*([^\n]+)", body)
    end_m = re.search(r"締切日時\s*[:：]\s*([^\n]+)", body)
    date_m = re.search(r"開催日\s*[:：]\s*([^\n/]+)", body)

    stage_hint = stage_m.group(1).strip() if stage_m else ""
    start_hint = start_m.group(1).strip() if start_m else ""
    end_hint = end_m.group(1).strip() if end_m else ""
    date_hint = date_m.group(1).strip() if date_m else ""

    if item_type.startswith("end_before_"):
        templates = [
            f"喂喂别忘了交抽选啊，你收藏的「{short_title}」{end_hint}就截止受付了，还没申的话赶紧点进去弄一下 {url}",
            f"提醒你一声，你点了爱心的「{short_title}」快到截止时间了（{end_hint}），别拖到过期了啊 {url}",
        ]
        msg = random.choice(templates)
    elif item_type == "before_2h":
        templates = [
            f"喂喂快到点了，你收藏的「{short_title}」马上就要开抢了，{start_hint}开始受付，别摸鱼错过啦 {url}",
            f"对了提醒你一下，你点了爱心的「{short_title}」还有不到两小时就开受付了（{start_hint}），赶紧准备下别忘啦 {url}",
        ]
        msg = random.choice(templates)
    elif item_type.startswith("before_"):
        templates = [
            f"对了明天别忘了抢票啊，你收藏的「{short_title}」{start_hint}开始受付，提前定个闹钟吧 {url}",
            f"刚瞄到你点了爱心的「{short_title}」明天要开票了（{start_hint}），记得准点蹲一下 {url}",
        ]
        msg = random.choice(templates)
    else:
        detail = f"{stage_hint}" if stage_hint else (f"{date_hint}办" if date_hint else "")
        detail_part = f"，{detail}" if detail else ""
        templates = [
            f"诶刚刷到你蹲的{kw}有新活动了，「{short_title}」{detail_part}，链接放这你自己看下 {url}",
            f"对了刚看到{kw}那边出新情报了，「{short_title}」{detail_part}，有兴趣的话戳这看看 {url}",
        ]
        msg = random.choice(templates)

    if extra_count > 0:
        pwa = os.environ.get("PWA_BASE_URL", "https://a1769315103-maker.github.io/jp-anime-events/")
        msg += f"，另外还有{extra_count}个你关注的活动也更新了，有空自己去页面翻下就行 {pwa}"

    return _clean_single_line(msg)


def send_qq_plain_text(
    app_id: str,
    app_secret: str,
    target_openid: str,
    content: str,
    target_type: str = "c2c",
    sandbox: bool = False,
) -> None:
    token = _get_qq_access_token(app_id, app_secret)
    api_host = "https://sandbox.api.sgroup.qq.com" if sandbox else "https://api.sgroup.qq.com"
    endpoint = (
        f"{api_host}/v2/groups/{target_openid}/messages"
        if target_type == "group"
        else f"{api_host}/v2/users/{target_openid}/messages"
    )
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


def main() -> None:
    parser = argparse.ArgumentParser(description="DSH 本地定时拉取 events.json 并以小鱼性格推送到 QQ")
    parser.add_argument("--env", default=str(PROJECT_ROOT / ".env"))
    parser.add_argument("--events-url", default="")
    parser.add_argument("--watchlist", default="")
    parser.add_argument("--state", default=str(PROJECT_ROOT / "state" / "dsh_notified.json"))
    parser.add_argument("--test-ping", action="store_true", help="立即发送一条小鱼风格的连通测试消息到 QQ")
    parser.add_argument("--init-silent", action="store_true", help="静默将当前存量匹配项写入去重记录，仅对后续新增和临近开票发送通知")
    parser.add_argument("--dry-run", action="store_true", help="仅打印小鱼口吻文案，不实际发 QQ")
    args = parser.parse_args()

    load_dotenv(Path(args.env))
    app_id, app_secret, peer_openid, quiet_from, quiet_to = load_dsh_qqbot_credentials()
    target_type = os.environ.get("QQ_BOT_TARGET_TYPE", "c2c").strip().lower()
    sandbox = os.environ.get("QQ_BOT_SANDBOX", "false").strip().lower() == "true"

    if args.test_ping:
        pwa = os.environ.get("PWA_BASE_URL", "https://a1769315103-maker.github.io/jp-anime-events/")
        test_msg = _clean_single_line(
            f"诶活动提醒这边我帮你盯上了，以后你关注的那些动画声优出新活动或者快开票了我就在这喊你一声，平时想翻全部的话自己戳这看 {pwa}"
        )
        print("[TEST MSG]", test_msg)
        if not args.dry_run:
            if not (app_id and app_secret and peer_openid):
                raise RuntimeError("未找到本机 DSH QQBot 凭据，请检查 DSH 或 .env 配置")
            send_qq_plain_text(app_id, app_secret, peer_openid, test_msg, target_type=target_type, sandbox=sandbox)
            print("[OK] 小鱼测试消息已发送至 QQ")
        return

    # 遵守夜间免打扰（兼容 0:00-8:00 与跨午夜如 23:00-8:00 两种设置）
    now = now_jst()
    from datetime import datetime
    local_hour = datetime.now().hour
    in_quiet = (
        (quiet_from < quiet_to and quiet_from <= local_hour < quiet_to)
        or (quiet_from > quiet_to and (local_hour >= quiet_from or local_hour < quiet_to))
    )
    if not args.dry_run and not args.init_silent and in_quiet:
        print(f"[INFO] 夜间免打扰时段 ({quiet_from}:00-{quiet_to}:00)，本轮静默跳过")
        return

    events_source = (
        args.events_url
        or os.environ.get("EVENTS_JSON_URL", "").strip()
        or str(PROJECT_ROOT / "public" / "data" / "events.json")
    )
    payload = fetch_json_source(events_source)
    events = payload.get("events", []) if isinstance(payload, dict) else []

    # 优先拉取 GitHub 上最新的 watchlist.json，失败则回退本地 config/watchlist.json
    watchlist_src = args.watchlist or os.environ.get("WATCHLIST_URL", "").strip()
    watchlist: Dict[str, Any] = {}
    if watchlist_src:
        try:
            watchlist = fetch_json_source(watchlist_src)
        except Exception:
            watchlist = {}
    if not watchlist:
        watchlist = load_json(PROJECT_ROOT / "config" / "watchlist.json", {})

    state_path = Path(args.state)
    state = load_json(state_path, {})
    if not isinstance(state, dict):
        state = {}

    pending = build_pending_notifications(events, watchlist, state)
    if not pending:
        print("[DSH Xiaoyu Poller] 暂无新的关注活动或临近开票提醒。")
        return

    if args.init_silent:
        now_iso = now.isoformat()
        for item in pending:
            # 仅对存量 new_event 建立基线，不屏蔽即将到来的 before_24h / before_2h 开票提醒
            if item.get("type") == "new_event":
                state[item["dedup_key"]] = now_iso
        save_json(state_path, prune_old_state(state))
        print(f"[OK] 已完成基线初始化（记录存量活动 {len(state)} 条，后续新增与开票前提醒将正常推送）")
        return

    xiaoyu_msg = format_xiaoyu_message(pending)
    print(f"[DSH Xiaoyu Poller] 命中 {len(pending)} 条，生成小鱼消息：{xiaoyu_msg}")

    if args.dry_run:
        return

    if not (app_id and app_secret and peer_openid):
        raise RuntimeError("未找到本机 DSH QQBot 凭据，请检查 DSH 配置")

    send_qq_plain_text(app_id, app_secret, peer_openid, xiaoyu_msg, target_type=target_type, sandbox=sandbox)
    now_iso = now.isoformat()
    for item in pending:
        state[item["dedup_key"]] = now_iso
    save_json(state_path, prune_old_state(state))
    print(f"[OK] 小鱼 QQ 提醒发送成功，已去重记录 {len(pending)} 条")


if __name__ == "__main__":
    main()
