# -*- coding: utf-8 -*-
"""高质量内置日本动漫/声优/演唱会/展览示例数据（用于本地开发与全源失败兜底）。"""

from __future__ import annotations

from datetime import timedelta
from typing import Any, Dict, List

from models import JST, now_jst


def build_fallback_events() -> List[Dict[str, Any]]:
    """
    基于当前 JST 时间动态生成相对时间的高质量示例活动，
    确保任何时候预览都能完整体验「まもなく開始」「受付中」「まもなく締切」「受付終了」全状态与多阶段票务时间线。
    """
    now = now_jst().replace(minute=0, second=0, microsecond=0)

    def iso(days: float, hour: int = 12, minute: int = 0) -> str:
        dt = (now + timedelta(days=days)).replace(hour=hour, minute=minute, second=0, microsecond=0)
        return dt.isoformat()

    def date_str(days: int) -> str:
        return (now + timedelta(days=days)).strftime("%Y-%m-%d")

    updated = now.isoformat()

    return [
        {
            "id": "sample-lovelive-dome-2027",
            "title": "ラブライブ！シリーズ 合同スペシャルライブ 2027 in 東京ドーム",
            "category": "live",
            "event_date": date_str(85),
            "event_end_date": date_str(86),
            "event_time": "開場 15:30 / 開演 17:30",
            "region": "関東",
            "prefecture": "東京都",
            "venue": "東京ドーム",
            "tags": ["ラブライブ", "μ's", "Aqours", "虹ヶ咲", "Liella!", "声優ライブ"],
            "url": "https://www.lovelive-anime.jp/",
            "source": "サンプル（公式情報ベース）",
            "updated_at": updated,
            "summary": "ラブライブ！シリーズ各グループが集結する2DAYSドーム公演。最速先行から一般発売まで全4段階で受付。",
            "ticket_stages": [
                {
                    "id": "st-ll-1",
                    "name": "CD封入 最速先行抽選",
                    "start_at": iso(-10, 12, 0),
                    "end_at": iso(-2, 23, 59),
                    "result_at": iso(1, 13, 0),
                    "url": "https://www.lovelive-anime.jp/",
                },
                {
                    "id": "st-ll-2",
                    "name": "オフィシャル先行抽選（1次）",
                    "start_at": iso(0, min(now.hour + 2, 23), 0) if now.hour < 21 else iso(1, 12, 0),
                    "end_at": iso(9, 23, 59),
                    "result_at": iso(13, 13, 0),
                    "url": "https://eplus.jp/",
                },
                {
                    "id": "st-ll-3",
                    "name": "プレイガイド先行（プレオーダー）",
                    "start_at": iso(16, 12, 0),
                    "end_at": iso(25, 23, 59),
                    "result_at": iso(29, 13, 0),
                    "url": "https://eplus.jp/",
                },
                {
                    "id": "st-ll-4",
                    "name": "一般発売（先着）",
                    "start_at": iso(40, 10, 0),
                    "end_at": iso(84, 23, 59),
                    "result_at": None,
                    "url": "https://eplus.jp/",
                },
            ],
        },
        {
            "id": "sample-minase-inori-tour",
            "title": "水瀬いのり LIVE TOUR 2027「Starry Harmony」横浜公演",
            "category": "live",
            "event_date": date_str(62),
            "event_end_date": date_str(62),
            "event_time": "開場 17:00 / 開演 18:00",
            "region": "関東",
            "prefecture": "神奈川県",
            "venue": "ぴあアリーナMM",
            "tags": ["水瀬いのり", "声優ライブ", "ソロツアー", "キングレコード"],
            "url": "https://www.inoriminase.com/",
            "source": "サンプル（公式情報ベース）",
            "updated_at": updated,
            "summary": "水瀬いのり全国ライブツアー横浜公演。FC先行がまもなく締切、オフィシャル先行が近日開始。",
            "ticket_stages": [
                {
                    "id": "st-inori-1",
                    "name": "FC「いのりまち」最速先行抽選",
                    "start_at": iso(-8, 12, 0),
                    "end_at": iso(1, 23, 59),
                    "result_at": iso(5, 18, 0),
                    "url": "https://www.inoriminase.com/",
                },
                {
                    "id": "st-inori-2",
                    "name": "オフィシャルHP先行抽選",
                    "start_at": iso(7, 12, 0),
                    "end_at": iso(17, 23, 59),
                    "result_at": iso(21, 18, 0),
                    "url": "https://t.pia.jp/",
                },
                {
                    "id": "st-inori-3",
                    "name": "一般発売",
                    "start_at": iso(32, 10, 0),
                    "end_at": iso(61, 23, 59),
                    "result_at": None,
                    "url": "https://t.pia.jp/",
                },
            ],
        },
        {
            "id": "sample-bangdream-makuhari",
            "title": "BanG Dream! 15th☆LIVE in 幕張メッセ",
            "category": "live",
            "event_date": date_str(74),
            "event_end_date": date_str(75),
            "event_time": "開場 16:00 / 開演 17:30",
            "region": "関東",
            "prefecture": "千葉県",
            "venue": "幕張メッセ 国際展示場",
            "tags": ["BanG Dream", "バンドリ", "Poppin'Party", "Roselia", "MyGO!!!!!", "Ave Mujica"],
            "url": "https://bang-dream.com/",
            "source": "サンプル（公式情報ベース）",
            "updated_at": updated,
            "summary": "バンドリ！メモリアル2DAYS単独ライブ。CD封入最速先行の受付中。",
            "ticket_stages": [
                {
                    "id": "st-bd-1",
                    "name": "シングルCD封入 最速先行抽選",
                    "start_at": iso(-3, 12, 0),
                    "end_at": iso(8, 23, 59),
                    "result_at": iso(12, 13, 0),
                    "url": "https://bang-dream.com/events",
                },
                {
                    "id": "st-bd-2",
                    "name": "オフィシャル2次先行抽選",
                    "start_at": iso(14, 12, 0),
                    "end_at": iso(24, 23, 59),
                    "result_at": iso(28, 13, 0),
                    "url": "https://eplus.jp/",
                },
            ],
        },
        {
            "id": "sample-kimetsu-festival-osaka",
            "title": "アニメ「鬼滅の刃」全集中祭 スペシャル朗読＆トークイベント 大阪公演",
            "category": "seiyu",
            "event_date": date_str(50),
            "event_end_date": date_str(50),
            "event_time": "昼の部 13:30 / 夜の部 17:30",
            "region": "近畿",
            "prefecture": "大阪府",
            "venue": "グランキューブ大阪（大阪府立国際会議場）",
            "tags": ["鬼滅の刃", "花江夏樹", "鬼頭明里", "下野紘", "松岡禎丞", "声優イベント", "朗読劇"],
            "url": "https://kimetsu.com/",
            "source": "サンプル（公式情報ベース）",
            "updated_at": updated,
            "summary": "豪華キャスト陣による生アフレコ・朗読劇＆スペシャルトークステージ。",
            "ticket_stages": [
                {
                    "id": "st-kimetsu-1",
                    "name": "Blu-ray&DVD購入者限定 最速先行",
                    "start_at": iso(-15, 12, 0),
                    "end_at": iso(-5, 23, 59),
                    "result_at": iso(-1, 13, 0),
                    "url": "https://kimetsu.com/",
                },
                {
                    "id": "st-kimetsu-2",
                    "name": "プレオーダー（抽選）",
                    "start_at": iso(-1, 12, 0),
                    "end_at": iso(4, 23, 59),
                    "result_at": iso(8, 13, 0),
                    "url": "https://eplus.jp/",
                },
                {
                    "id": "st-kimetsu-3",
                    "name": "一般発売（先着）",
                    "start_at": iso(15, 10, 0),
                    "end_at": iso(49, 23, 59),
                    "result_at": None,
                    "url": "https://eplus.jp/",
                },
            ],
        },
        {
            "id": "sample-hanazawa-kana-talk",
            "title": "花澤香菜 ファンミーティング＆アコースティックミニライブ 2027 名古屋",
            "category": "seiyu",
            "event_date": date_str(42),
            "event_end_date": date_str(42),
            "event_time": "開場 16:30 / 開演 17:30",
            "region": "中部",
            "prefecture": "愛知県",
            "venue": "Zepp Nagoya",
            "tags": ["花澤香菜", "声優イベント", "ファンミーティング"],
            "url": "https://hanazawakana.com/",
            "source": "サンプル（公式情報ベース）",
            "updated_at": updated,
            "summary": "トークコーナーとアコースティック編成のミニライブをお届けするスペシャルイベント。",
            "ticket_stages": [
                {
                    "id": "st-kana-1",
                    "name": "オフィシャル先行抽選",
                    "start_at": iso(1, 12, 0),
                    "end_at": iso(10, 23, 59),
                    "result_at": iso(14, 15, 0),
                    "url": "https://hanazawakana.com/",
                },
                {
                    "id": "st-kana-2",
                    "name": "一般発売",
                    "start_at": iso(20, 10, 0),
                    "end_at": iso(41, 23, 59),
                    "result_at": None,
                    "url": "https://l-tike.com/",
                },
            ],
        },
        {
            "id": "sample-jujutsu-exhibition-fukuoka",
            "title": "芥見下々『呪術廻戦』展 福岡会場",
            "category": "exhibition",
            "event_date": date_str(30),
            "event_end_date": date_str(60),
            "event_time": "10:00〜19:00（最終入場 18:30）",
            "region": "九州・沖縄",
            "prefecture": "福岡県",
            "venue": "福岡三越 9階 三越ギャラリー",
            "tags": ["呪術廻戦", "芥見下々", "原画展", "漫画展", "展示会"],
            "url": "https://jujutsuten.com/",
            "source": "サンプル（公式情報ベース）",
            "updated_at": updated,
            "summary": "デジタル作画の制作過程やネーム・下描きを一挙公開する巡回展示会。日時指定券を順次販売。",
            "ticket_stages": [
                {
                    "id": "st-jjk-1",
                    "name": "日時指定券 先行抽選受付",
                    "start_at": iso(-2, 10, 0),
                    "end_at": iso(6, 23, 59),
                    "result_at": iso(9, 15, 0),
                    "url": "https://eplus.jp/",
                },
                {
                    "id": "st-jjk-2",
                    "name": "一般発売（日時指定・先着）",
                    "start_at": iso(12, 10, 0),
                    "end_at": iso(59, 18, 0),
                    "result_at": None,
                    "url": "https://eplus.jp/",
                },
            ],
        },
        {
            "id": "sample-hololive-fes-expo",
            "title": "hololive SUPER EXPO & 8th fes. 連動チケット受付",
            "category": "exhibition",
            "event_date": date_str(95),
            "event_end_date": date_str(96),
            "event_time": "09:00〜18:00",
            "region": "関東",
            "prefecture": "千葉県",
            "venue": "幕張メッセ 国際展示場 1〜8ホール",
            "tags": ["ホロライブ", "hololive", "VTuber", "展示会", "ライブ"],
            "url": "https://hololivesuperexpo.hololivepro.com/",
            "source": "サンプル（公式情報ベース）",
            "updated_at": updated,
            "summary": "ホロライブプロダクション最大級の全体イベント。会場入場券とライブ観覧券の1次先行受付。",
            "ticket_stages": [
                {
                    "id": "st-holo-1",
                    "name": "1次先行抽選受付（日本国内）",
                    "start_at": iso(2, 12, 0),
                    "end_at": iso(14, 23, 59),
                    "result_at": iso(19, 15, 0),
                    "url": "https://l-tike.com/",
                },
                {
                    "id": "st-holo-2",
                    "name": "2次先行抽選受付",
                    "start_at": iso(22, 12, 0),
                    "end_at": iso(32, 23, 59),
                    "result_at": iso(37, 15, 0),
                    "url": "https://l-tike.com/",
                },
            ],
        },
        {
            "id": "sample-sapporo-anime-symphony",
            "title": "北海道アニメ・シンフォニーコンサート 2027",
            "category": "live",
            "event_date": date_str(55),
            "event_end_date": date_str(55),
            "event_time": "開場 14:00 / 開演 15:00",
            "region": "北海道",
            "prefecture": "北海道",
            "venue": "札幌コンサートホール Kitara",
            "tags": ["アニメ音楽", "オーケストラ", "コンサート", "北海道"],
            "url": "https://www.kitara-sapporo.or.jp/",
            "source": "サンプル（公式情報ベース）",
            "updated_at": updated,
            "summary": "人気アニメ劇伴をフルオーケストラで演奏する特別公演。",
            "ticket_stages": [
                {
                    "id": "st-kitara-1",
                    "name": "一般発売（先着）",
                    "start_at": iso(-4, 10, 0),
                    "end_at": iso(54, 23, 59),
                    "result_at": None,
                    "url": "https://t.pia.jp/",
                }
            ],
        },
    ]
