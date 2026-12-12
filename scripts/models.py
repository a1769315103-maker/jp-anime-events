# -*- coding: utf-8 -*-
"""日本动漫活动数据模型、47 都道府県映射、活动分类与日语多阶段票务解析器。"""

from __future__ import annotations

import difflib
import hashlib
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

JST = timezone(timedelta(hours=9), name="JST")

# 日本 8 大地方与 47 都道府県标准映射
JAPAN_REGIONS: Dict[str, List[str]] = {
    "北海道": ["北海道"],
    "東北": ["青森県", "岩手県", "宮城県", "秋田県", "山形県", "福島県"],
    "関東": ["茨城県", "栃木県", "群馬県", "埼玉県", "千葉県", "東京都", "神奈川県"],
    "中部": ["新潟県", "富山県", "石川県", "福井県", "山梨県", "長野県", "岐阜県", "静岡県", "愛知県"],
    "近畿": ["三重県", "滋賀県", "京都府", "大阪府", "兵庫県", "奈良県", "和歌山県"],
    "中国": ["鳥取県", "島根県", "岡山県", "広島県", "山口県"],
    "四国": ["徳島県", "香川県", "愛媛県", "高知県"],
    "九州・沖縄": ["福岡県", "佐賀県", "長崎県", "熊本県", "大分県", "宮崎県", "鹿児島県", "沖縄県"],
}

PREF_TO_REGION: Dict[str, str] = {}
PREF_SHORT_TO_FULL: Dict[str, str] = {}
for _region, _prefs in JAPAN_REGIONS.items():
    for _pref in _prefs:
        PREF_TO_REGION[_pref] = _region
        PREF_SHORT_TO_FULL[_pref] = _pref
        if _pref == "北海道":
            PREF_SHORT_TO_FULL["北海道"] = "北海道"
        else:
            PREF_SHORT_TO_FULL[_pref[:-1]] = _pref

# 常见日本动漫/声优/演唱会场馆与地标 -> 都道府県快速映射
VENUE_HINTS: Dict[str, str] = {
    "東京ビッグサイト": "東京都",
    "日本武道館": "東京都",
    "東京ドーム": "東京都",
    "国立代々木競技場": "東京都",
    "東京ガーデンシアター": "東京都",
    "有明アリーナ": "東京都",
    "立川ステージガーデン": "東京都",
    "豊洲PIT": "東京都",
    "Zepp DiverCity": "東京都",
    "Zepp Haneda": "東京都",
    "Zepp Shinjuku": "東京都",
    "中野サンプラザ": "東京都",
    "東京国際フォーラム": "東京都",
    "サンシャインシティ": "東京都",
    "池袋": "東京都",
    "秋葉原": "東京都",
    "新宿": "東京都",
    "渋谷": "東京都",
    "幕張メッセ": "千葉県",
    "ららアリーナ": "千葉県",
    "舞浜アンフィシアター": "千葉県",
    "さいたまスーパーアリーナ": "埼玉県",
    "ベルーナドーム": "埼玉県",
    "大宮ソニックシティ": "埼玉県",
    "ぴあアリーナMM": "神奈川県",
    "Kアリーナ横浜": "神奈川県",
    "横浜アリーナ": "神奈川県",
    "パシフィコ横浜": "神奈川県",
    "KT Zepp Yokohama": "神奈川県",
    "川崎": "神奈川県",
    "横浜": "神奈川県",
    "インテックス大阪": "大阪府",
    "大阪城ホール": "大阪府",
    "京セラドーム": "大阪府",
    "グランキューブ大阪": "大阪府",
    "Zepp Namba": "大阪府",
    "Zepp Osaka": "大阪府",
    "梅田": "大阪府",
    "なんば": "大阪府",
    "心斎橋": "大阪府",
    "ワールド記念ホール": "兵庫県",
    "神戸国際会館": "兵庫県",
    "みやこめっせ": "京都府",
    "ロームシアター京都": "京都府",
    "ポートメッセなごや": "愛知県",
    "日本ガイシホール": "愛知県",
    "Aichi Sky Expo": "愛知県",
    "Zepp Nagoya": "愛知県",
    "名古屋": "愛知県",
    "マリンメッセ福岡": "福岡県",
    "Zepp Fukuoka": "福岡県",
    "博多": "福岡県",
    "天神": "福岡県",
    "Zepp Sapporo": "北海道",
    "札幌": "北海道",
    "仙台": "宮城県",
    "ゼビオアリーナ仙台": "宮城県",
    "広島": "広島県",
}

# 8 大精细活动分类（含独立的アニメ映画与フィギュア分类）
VALID_CATEGORIES = {
    "live",        # ライブ・コンサート
    "seiyu",       # 声優・トーク・朗読
    "stage",       # 舞台・上映会
    "movie",       # アニメ映画
    "exhibition",  # 原画展・展示会
    "collabo",     # コラボ・物販・同人
    "figure",      # フィギュア
    "other",       # 総合・その他
}

# 旧分类兼容映射（兼容历史缓存数据）
LEGACY_CATEGORY_MAP = {
    "goods": "collabo",
    "doujin": "collabo",
}

EXHIBITION_STRONG = [
    "原画展", "展示会", "展覧会", "企画展", "ミュージアム", "博覧会",
    "アニメ展", "漫画展", "イラスト展", "資料展", "画業", "ギャラリー", "展覧",
]
STAGE_STRONG = [
    "舞台挨拶", "先行上映会", "上映会", "応援上映", "ライブビューイング",
    "ディレイビューイング", "舞台", "ミュージカル", "2.5次元", "演劇", "映画祭",
]
STAGE_WEAK = [
    "劇場版", "シネマ", "映画",
]
COLLABO_STRONG = [
    "コラボカフェ", "ポップアップ", "POP UP", "POP-UP", "POPUP", "オンリーショップ",
    "店舗イベント", "スタンプラリー", "一番くじ", "物販", "先行販売", "受注販売",
    "限定販売", "グッズ", "コラボ", "フェア", "テーマパーク", "マルシェ", "マーケット",
    "コミケ", "コミックマーケット", "即売会", "同人", "ワンフェス", "ワンダーフェスティバル",
    "コミティア", "COMITIA", "オンリーイベント", "コスプレ", "コスサミ", "痛車",
    "SHOP", "ショップ", "通販", "くじ",
]
COLLABO_MEDIUM = [
    "ゲーマーズ", "アニメイト", "GiGO", "丸井", "マルイ", "ロフト", "LOFT",
    "パルコ", "PARCO", "スイパラ", "極楽湯", "タワレコ", "ナムコ", "ドンキ",
]
LIVE_STRONG = [
    "ライブ", "ライヴ", "LIVE", "コンサート", "ツアー", "TOUR", "フェス", "FES",
    "FESTIVAL", "音楽祭", "アニサマ", "リスアニ", "ワンマン", "単独公演", "単独ライブ",
    "リサイタル", "オーケストラ", "シンフォニー", "フィルムコンサート", "バンド",
    "音楽会", "2マン", "対バン", "DJ", "カウントダウン", "COUNTDOWN", "卒業公演",
    "歌います", "アコースティック", "紅白歌合戦", "ロマンスポルノ", "列島激震",
]
LIVE_MEDIUM = [
    "公演", "CARNIVAL", "PARADE", "AFTER PARTY", "SOUND", "RIOT", "MUSIC",
    "SONGS", "ROCK", "GIRLS★", "IDOL",
]
SEIYU_STRONG = [
    "声優", "トークショー", "トークイベント", "トークステージ", "スペシャルトーク",
    "朗読劇", "ファンミーティング", "ファンミ", "お渡し会", "サイン会", "お話し会",
    "チェキ会", "特典会", "握手会", "リリースイベント", "リリイベ", "公開録音",
    "公録", "生放送", "バースデーイベント", "生誕祭", "お誕生日", "誕生祭",
    "発売記念", "記念イベント", "ラジオ", "トーク", "発表会", "スペシャルイベント",
    "スペシャルステージ", "ファン感謝祭", "感謝祭",
]
SEIYU_MEDIUM = [
    "ステージ", "会える夜", "出張版", "後夜祭", "前夜祭", "決起集会", "鑑賞会",
    "ゲゲゲ忌", "YATTEKURU", "KAETTEKURU", "KAETTEKITA", "AnimeJapan",
    "AGF", "ジャンフェス", "ジャンプフェスタ", "京まふ", "KPF", "ブシロード",
    "ほほん学校", "ゆく年くる年",
]

VENUE_LIVE_HINTS = [
    "ZEPP", "武道館", "ドーム", "アリーナ", "豊洲PIT", "QUATTRO", "LIQUIDROOM",
    "O-EAST", "O-WEST", "WWW", "ライブハウス", "LIVE HOUSE", "CLUB", "HALL", "ホール",
]
VENUE_STAGE_HINTS = [
    "シネマ", "映画館", "TOHO", "バルト9", "ピカデリー", "MOVIX", "劇場", "シアター", "THEATRE",
]
VENUE_EXHIBITION_HINTS = [
    "美術館", "博物館", "ギャラリー", "ミュージアム", "MUSEUM",
]
VENUE_COLLABO_HINTS = [
    "アニメイト", "ゲーマーズ", "マルイ", "丸井", "ロフト", "パルコ", "カフェ", "CAFE", "ストア", "STORE",
]

# 票务阶段识别关键词（按优先级排序，细分各类先行预约与一般发售）
STAGE_PATTERNS: List[Tuple[str, str]] = [
    (r"最速先行[^\s、。・\n:：]{0,12}", "最速先行抽選"),
    (r"CD封入先行[^\s、。・\n:：]{0,12}|Blu-ray[^、。\n]{0,12}先行|BD[^、。\n]{0,10}先行", "CD・BD封入先行"),
    (r"ファンクラブ先行|FC先行[^\s、。・\n:：]{0,10}", "FC先行抽選"),
    (r"オフィシャル[^\s、。・\n:：]{0,10}先行|公式[^\s、。・\n:：]{0,10}先行", "オフィシャル先行"),
    (r"プレオーダー[^\s、。・\n:：]{0,8}|プレイガイド先行[^\s、。・\n:：]{0,8}|プレリザーブ[^\s、。・\n:：]{0,8}", "プレオーダー"),
    (r"一次先行|1次先行|第1弾先行", "1次先行抽選"),
    (r"二次先行|2次先行|第2弾先行", "2次先行抽選"),
    (r"先着先行[^\s、。・\n:：]{0,8}", "先着先行"),
    (r"抽選先行|先行抽選|先行受付|先行販売", "先行抽選受付"),
    (r"一般発売（前売券）|一般発売\(前売券\)", "一般発売（前売券）"),
    (r"一般発売（当日券）|一般発売\(当日券\)", "一般発売（当日券）"),
    (r"一般発売|一般販売|一般受付", "一般発売"),
    (r"当日券[^\s、。・\n:：]{0,8}", "当日券"),
]


def now_jst() -> datetime:
    return datetime.now(JST)


def normalize_text(text: str) -> str:
    """将全角数字/字母/常见符号标准化，去除多余空白。"""
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\u3000", " ").replace("\xa0", " ")
    return re.sub(r"\s+", " ", text).strip()


def clean_event_title(title: str) -> str:
    """
    统一清洗各来源活动标题，剔除非标题杂质：
      - 前缀：ニュース / 【ニュース】 / イベント / NEW 等列表标签
      - 后缀：期間 : 2026年... / 2026/11/03 コラボカフェ編集部... / 站名后缀
    """
    if not title:
        return ""
    t = normalize_text(title)
    # 去掉前缀列表标签
    t = re.sub(r"^(?:ニュース|【ニュース】|\[ニュース\]|NEW|イベント情報)\s+", "", t, flags=re.IGNORECASE)
    # 截断 コラボカフェ 等卡片吸进去的期间、发布日期、编辑部署名
    t = re.sub(r"\s*(?:期間|開催期間|会期)\s*[:：]\s*20\d{2}.*$", "", t)
    t = re.sub(r"\s*20\d{2}/\d{1,2}/\d{1,2}\s+コラボカフェ編集部.*$", "", t)
    t = re.sub(r"\s*コラボカフェ編集部.*$", "", t)
    # 截断过长的媒体站名后缀
    t = re.sub(r"\s*[｜|]\s*(?:チケットぴあ|SPICE|アニメハック|アニメ!アニメ!).*$", "", t)
    t = t.strip(" -・|｜")
    # 兜底防止极端脏数据过长（超过 90 字按句号/感叹号或安全长度截断）
    if len(t) > 90:
        cut = re.search(r"[!！。]", t[25:85])
        if cut:
            t = t[: 25 + cut.end()].strip()
        else:
            t = t[:88].rstrip() + "…"
    return t


def _match_location_in_single_text(norm: str) -> Tuple[str, str]:
    """在单段文本中按「最早出现位置」匹配都道府県或知名场馆，避免字典首项『北海道』截胡导航栏文本。"""
    if not norm:
        return "", ""

    # 1. 优先匹配知名场馆地标（最精准，按文本最早出现位置）
    best_pos = 10**9
    best_pref = ""
    norm_lower = norm.lower()
    for hint, pref in VENUE_HINTS.items():
        pos = norm_lower.find(hint.lower())
        if pos != -1 and pos < best_pos:
            best_pos = pos
            best_pref = pref
    if best_pref:
        return best_pref, PREF_TO_REGION[best_pref]

    # 2. 匹配完整都道府県名（按最早出现位置）
    for pref, _region in PREF_TO_REGION.items():
        pos = norm.find(pref)
        if pos != -1 and pos < best_pos:
            best_pos = pos
            best_pref = pref
    if best_pref:
        return best_pref, PREF_TO_REGION[best_pref]

    # 3. 匹配简称（東京、大阪、京都、福岡 等，按最早出现位置）
    for short, full in PREF_SHORT_TO_FULL.items():
        if len(short) >= 2:
            pos = norm.find(short)
            if pos != -1 and pos < best_pos:
                best_pos = pos
                best_pref = full
    if best_pref:
        return best_pref, PREF_TO_REGION[best_pref]

    return "", ""


def infer_prefecture_and_region(primary_text: str, fallback_text: str = "") -> Tuple[str, str]:
    """
    先从高置信文本（场馆+标题）推断都道府県；
    未命中时再从清洗掉页眉页脚导航词的正文摘要推断。
    """
    norm_primary = normalize_text(primary_text)
    pref, region = _match_location_in_single_text(norm_primary)
    if pref:
        return pref, region

    if fallback_text:
        norm_fb = normalize_text(fallback_text)
        # 剔除常见的全站地区导航条干扰（如「北海道・東北 関東 中部...」「北海道・沖縄」）
        norm_fb = re.sub(r"北海道[・/／\s]*(?:東北|沖縄)", " ", norm_fb)
        pref, region = _match_location_in_single_text(norm_fb)
        if pref:
            return pref, region

    combined = f"{norm_primary} {normalize_text(fallback_text)}"
    if any(k in combined for k in ["オンライン", "配信", "全国", "各地"]):
        return "全国・オンライン", "全国・その他"

    return "未定", "全国・その他"


def infer_category(
    title: str,
    extra_text: str = "",
    source: str = "",
    venue: str = "",
    cast: Optional[List[str]] = None,
) -> str:
    """
    多信号加权评分分类器（6 大类）：
      1) 标题强特征词（+10~12）与中特征词（+6）主导判断；
      2) 辅助文本/标签/摘要提供弱信号（+3），避免正文顺带提及「劇場版」「グッズ」抢占主分类；
      3) 结合来源站点先验（原画展.info / コラボカフェ / ゲーマーズ）、场馆特征与出演者信息综合打分。
    """
    t_norm = normalize_text(title)
    t_upper = t_norm.upper()
    extra_upper = normalize_text(extra_text).upper()
    venue_upper = normalize_text(venue).upper()
    src_norm = normalize_text(source)

    scores: Dict[str, int] = {
        "live": 0,
        "seiyu": 0,
        "stage": 0,
        "exhibition": 0,
        "collabo": 0,
    }

    # 1. 标题强特征匹配
    if any(k.upper() in t_upper for k in EXHIBITION_STRONG) or re.search(
        r"展(?:覧会)?(?:\s|$|[「『【（(〈<「!！・~〜])", t_norm
    ):
        scores["exhibition"] += 11
    if any(k.upper() in t_upper for k in COLLABO_STRONG):
        scores["collabo"] += 12
    elif any(k.upper() in t_upper for k in COLLABO_MEDIUM):
        scores["collabo"] += 6

    if any(k.upper() in t_upper for k in STAGE_STRONG):
        scores["stage"] += 11
    elif any(k.upper() in t_upper for k in STAGE_WEAK):
        scores["stage"] += 4

    if any(k.upper() in t_upper for k in LIVE_STRONG):
        scores["live"] += 11
    elif any(k.upper() in t_upper for k in LIVE_MEDIUM):
        scores["live"] += 6

    if any(k.upper() in t_upper for k in SEIYU_STRONG):
        scores["seiyu"] += 11
    elif any(k.upper() in t_upper for k in SEIYU_MEDIUM):
        scores["seiyu"] += 6

    # 2. 辅助文本（tags / summary / search_text）弱特征补判
    if extra_upper:
        if any(k.upper() in extra_upper for k in EXHIBITION_STRONG):
            scores["exhibition"] += 3
        if any(k.upper() in extra_upper for k in COLLABO_STRONG):
            scores["collabo"] += 3
        if any(k.upper() in extra_upper for k in STAGE_STRONG):
            scores["stage"] += 3
        if any(k.upper() in extra_upper for k in LIVE_STRONG):
            scores["live"] += 3
        if any(k.upper() in extra_upper for k in SEIYU_STRONG):
            scores["seiyu"] += 3

    # 3. 来源站点先验加权
    if "原画展" in src_norm:
        scores["exhibition"] += 10
    if "コラボカフェ" in src_norm:
        scores["collabo"] += 8
    if "ゲーマーズ" in src_norm:
        scores["collabo"] += 6

    # 4. 场馆特征加权
    if venue_upper and "未定" not in venue_upper and "詳細" not in venue_upper:
        if any(h in venue_upper for h in VENUE_EXHIBITION_HINTS):
            scores["exhibition"] += 5
        if any(h in venue_upper for h in VENUE_STAGE_HINTS):
            scores["stage"] += 4
        if any(h in venue_upper for h in VENUE_LIVE_HINTS):
            scores["live"] += 4
        if any(h in venue_upper for h in VENUE_COLLABO_HINTS):
            scores["collabo"] += 4

    # 5. 出演者/Eventernote 兜底先验（仅在尚未命中强信号时辅助归类）
    max_so_far = max(scores.values())
    if max_so_far < 6 and (bool(cast) or "Eventernote" in src_norm):
        if scores["live"] > 0:
            scores["live"] += 4
        else:
            scores["seiyu"] += 4

    best_cat = max(scores.items(), key=lambda kv: kv[1])
    if best_cat[1] >= 4:
        return best_cat[0]
    return "other"


def make_event_id(title: str, event_date: str, venue: str = "") -> str:
    """基于规范化标题+举办日期生成稳定去重 ID。"""
    key = normalize_text(title).lower()
    key = re.sub(r"[\[\]【】「」『』()（）・!！?？\s\-_]+", "", key)
    raw = f"{key[:48]}|{event_date[:10]}"
    digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]
    return f"ev-{digest}"


_CITY_TAGS = [
    "東京", "大阪", "名古屋", "愛知", "福岡", "博多", "札幌", "北海道",
    "仙台", "宮城", "横浜", "神奈川", "千葉", "幕張", "埼玉", "京都", "兵庫", "神戸", "広島",
]


def extract_canonical_parts(title: str, category: str = "") -> Tuple[str, str, str, str]:
    """
    提取用于语义去重与多场次合并的 4 个核心要素：
      (core_key, city_tag, show_label, clean_display_base)
    - core_key: 去除前缀标签、场次编号、手办状态标签与标点后的小写核心指纹
    - city_tag: 标题中明确标注的城市/巡演分站（如 東京 / 大阪），用于防止不同城市分站误合并
    - show_label: 场次标签（如 1回目 / DAY1 / 昼の部 / 11/28~12/4），合并多场次时记录到详情
    - clean_display_base: 去掉单场次尾巴后的干净展示标题（合并多场次时作为统一主标题）
    """
    t = normalize_text(title)
    city_tag = ""
    show_label = ""

    # 1. 提取标题中的城市/巡演分站标签（如 【東京・1回目】 / 【大阪・DAY1】 / 【東京】）
    for bracket_m in re.finditer(r"【([^】]{1,24})】", t):
        inner = bracket_m.group(1)
        for c in _CITY_TAGS:
            if c in inner:
                city_tag = c
                break
        if re.search(r"(?:回目|DAY\s*\d+|昼|夜|部|千秋楽|追加公演)", inner, re.I):
            show_label = inner

    # 2. 提取尖括号日期档期（如 〈11/28(土)~12/4(金)〉）
    if not show_label:
        angle_m = re.search(r"[〈<]([^〉>]{3,24}\d{1,2}/\d{1,2}[^〉>]{0,16})[〉>]", t)
        if angle_m:
            show_label = angle_m.group(1)

    # 3. 构造去掉单场次尾巴的干净展示基标题
    display_base = t
    display_base = re.sub(
        r"\s*【[^】]*(?:回目|DAY\s*\d+|昼の部|夜の部|昼公演|夜公演|第\d+部)[^】]*】\s*",
        " ",
        display_base,
        flags=re.I,
    )
    display_base = re.sub(r"\s*[〈<][^〉>]*\d{1,2}/\d{1,2}[^〉>]*[〉>]\s*", " ", display_base)
    display_base = re.sub(r"\s+(?:DAY\s*\d+|昼の部|夜の部|\d+回目)\s*$", "", display_base, flags=re.I)
    display_base = re.sub(r"\s+", " ", display_base).strip(" -・|｜")
    if city_tag and f"【{city_tag}】" not in display_base and city_tag not in display_base:
        display_base = f"{display_base}【{city_tag}】"

    # 4. 构造高度归一化的语义核心指纹 core_key
    core = display_base.lower()
    # 去掉电影/番剧/手办常见修饰前缀与后缀
    core = re.sub(r"^(?:劇場版|映画|tvアニメ|アニメ)\s*", "", core)
    core = re.sub(r"\(仮\)|（仮）", "", core)
    if category == "movie":
        core = re.sub(r"(?:リバイバル上映|再上映|劇場先行上映|全国ロードショー|特別上映)$", "", core)
        # 去掉括号内片假名读音注释（如 DEAD APPLE(デッドアップル)）
        core = re.sub(r"[（(][ァ-ヶー・\s]{3,20}[）)]", "", core)
    if category == "figure":
        core = re.sub(
            r"【(?:本日発売[!！]?|予約開始|予約受付開始|予約受付中|彩色原型公開|原型公開|\d+日予約締切|メガハウス|アルター)[^】]*】",
            "",
            core,
        )
        core = re.sub(r"(?:スケールフィギュア|可動フィギュア|デフォルメフィギュア|フィギュア|予約開始|本日発売)", "", core)
    # 去掉所有标点、空白、省略号
    core = re.sub(r"[\s　・\-_!！?？「」『』【】\[\]()（）〈〉《》〜~:：,、。\.…\"'“”]+", "", core)
    return core, city_tag, show_label, display_base


def _parse_ymd_safe(ymd: str) -> Optional[date]:
    if not ymd or not re.match(r"^\d{4}-\d{2}-\d{2}", ymd):
        return None
    try:
        return date(int(ymd[:4]), int(ymd[5:7]), int(ymd[8:10]))
    except ValueError:
        return None


def _date_range_gap_days(a: Dict[str, Any], b: Dict[str, Any]) -> int:
    """计算两个活动日期区间的最小相隔天数（重叠则为 0）。"""
    a1 = _parse_ymd_safe(a.get("event_date", ""))
    a2 = _parse_ymd_safe(a.get("event_end_date") or a.get("event_date", "")) or a1
    b1 = _parse_ymd_safe(b.get("event_date", ""))
    b2 = _parse_ymd_safe(b.get("event_end_date") or b.get("event_date", "")) or b1
    if not a1 or not b1 or not a2 or not b2:
        return 999
    if a2 < b1:
        return (b1 - a2).days
    if b2 < a1:
        return (a1 - b2).days
    return 0


def is_same_event(a: Dict[str, Any], b: Dict[str, Any]) -> Tuple[bool, str]:
    """
    多维度语义重复判断（返回 (是否同一活动, 匹配原因)）：
      - 严格保护巡演不同城市分站（如 東京 vs 大阪）不被误合并；
      - 合并同城连续多场次（1回目~7回目 / DAY1-2 / 相邻7天内）；
      - 合并跨源不同写法的同一活动/电影（35天内）；
      - 合并同一款手办的不同生命周期阶段（原型公開 → 予約開始 → 本日発売）。
    """
    if a.get("id") and a.get("id") == b.get("id"):
        return True, "exact_id"
    if a.get("url") and a.get("url") == b.get("url"):
        return True, "exact_url"

    cat_a = a.get("category") or "other"
    cat_b = b.get("category") or "other"
    core_a, city_a, show_a, _ = extract_canonical_parts(a.get("title", ""), cat_a)
    core_b, city_b, show_b, _ = extract_canonical_parts(b.get("title", ""), cat_b)
    if len(core_a) < 4 or len(core_b) < 4:
        return False, ""

    # 城市/都道府県硬隔离：若双方都有明确且不同的城市/都道府県，绝不合并（保护巡演与双城巡展）
    if city_a and city_b and city_a != city_b:
        return False, ""
    pref_a = a.get("prefecture") or ""
    pref_b = b.get("prefecture") or ""
    generic_prefs = {"", "未定", "全国・オンライン"}
    if pref_a not in generic_prefs and pref_b not in generic_prefs and pref_a != pref_b:
        return False, ""

    # 计算核心标题相似度与包含关系
    ratio = difflib.SequenceMatcher(None, core_a[:50], core_b[:50]).ratio()
    shorter = min(len(core_a), len(core_b))
    contains = shorter >= 6 and (core_a in core_b or core_b in core_a)
    gap = _date_range_gap_days(a, b)

    # 1. 手办生命周期合并（同一款手办：原型公開 / 予約開始 / 发售月 / 本日発売）
    if cat_a == "figure" and cat_b == "figure":
        if ratio >= 0.78 or (contains and shorter >= 8):
            return True, "figure_lifecycle"
        return False, ""

    # 2. 动画电影跨源合并（35天内高度相似或包含，兼容改档/副标题/再上映差异）
    if cat_a == "movie" and cat_b == "movie":
        # 入场特典每周独立清单不与普通电影本体合并
        is_tok_a = "入場特典" in a.get("title", "")
        is_tok_b = "入場特典" in b.get("title", "")
        if is_tok_a != is_tok_b:
            return False, ""
        if gap <= 35 and (ratio >= 0.78 or (contains and gap <= 7)):
            return True, "movie_cross_source"
        return False, ""

    # 3. 同城多场次连续公演合并（7天内，核心标题一致或极高相似，如 1回目~7回目 / DAY1-2）
    if gap <= 7 and (core_a == core_b or ratio >= 0.88):
        return True, "multi_show" if (show_a or show_b or a.get("event_date") != b.get("event_date")) else "high_sim"

    # 4. 跨源同日/近3日同一活动（如 舞台挨拶 与 舞台挨拶ライブビューイング）
    if gap <= 3 and (ratio >= 0.72 or (contains and shorter >= 8)):
        return True, "cross_source"

    # 5. 14天内同分类改档/更新（标题去掉(仮)或微调）
    if gap <= 14 and cat_a == cat_b and ratio >= 0.86:
        return True, "rescheduled_update"

    return False, ""


# 内置核心声优 / アニソン歌手种子名单（收集器还会从アニメハック・ぴあ自动学习扩充到 state/known_seiyu.json）
KNOWN_ANIME_PEOPLE_SEED = {
    "水瀬いのり", "花澤香菜", "早見沙織", "佐倉綾音", "内田真礼", "悠木碧", "高橋李依",
    "雨宮天", "麻倉もも", "夏川椎菜", "TrySail", "小倉唯", "上坂すみれ", "鬼頭明里",
    "水樹奈々", "田村ゆかり", "堀江由衣", "坂本真綾", "林原めぐみ", "釘宮理恵", "沢城みゆき",
    "種田梨沙", "茅野愛衣", "日高里菜", "石原夏織", "大西亜玖璃", "前田佳織里", "鬼頭明里",
    "楠木ともり", "相良茉優", "久保田未夢", "芹澤優", "伊藤美来", "豊田萌絵", "小澤亜李",
    "佐藤日向", "牧野由依", "富田美憂", "東山奈央", "竹達彩奈", "沼倉愛美", "洲崎綾",
    "花江夏樹", "松岡禎丞", "梶裕貴", "宮野真守", "神谷浩史", "小野大輔", "杉田智和",
    "中村悠一", "櫻井孝宏", "福山潤", "下野紘", "岡本信彦", "内山昂輝", "石川界人",
    "斉藤壮馬", "梅原裕一郎", "島崎信長", "江口拓也", "西山宏太朗", "蒼井翔太", "戸谷菊之介",
    "天﨑滉平", "小野賢章", "逢坂良太", "増田俊樹", "伊東健人", "木村良平", "代永翼",
    "LiSA", "藍井エイル", "Aimer", "ClariS", "fhána", "ZAQ", "TRUE", "May'n", "May’n",
    "MYTH & ROID", "OxT", "オーイシマサヨシ", "鈴木このみ", "ReoNa", "ASCA", "halca",
    "Ado", "YOASOBI", "結束バンド", "DIALOGUE+", "スフィア", "i☆Ris", "Aqours", "μ's",
    "虹ヶ咲", "Liella!", "Roselia", "Poppin'Party", "Morfonica", "Ave Mujica", "MyGO",
    "Trignal", "Kiramune", "GRANRODEO", "OLDCODEX", "JAM Project", "ANGELA", "angela",
    "FLOW", "fripside", "fripSide", "水木一郎", "ささきいさお", "堀江美都子", "影山ヒロノブ",
    "遠藤正明", "林鼓子", "進藤あまね", "羊宮妃那", "長谷川育美", "青山吉能", "鈴代紗弓",
    "杉山里穂", "楠田亜衣奈", "飯田里穂", "Pile", "新田恵海", "内田彩", "三森すずこ",
    "徳井青空", "久保ユリカ", "南條愛乃",
}

_GARBAGE_PERSON_RE = re.compile(
    r"^(?:[A-Za-z0-9_.\-]{1,4}|LIVE|EVENT|NEWS|INFO|STAGE|HALL|TOUR)$"
    r"|情報をGET|詳細|公式|チケット|発売|ログイン|メニュー|検索|一覧",
    re.IGNORECASE,
)


def is_valid_person_name(name: str) -> bool:
    n = normalize_text(name)
    if len(n) < 2 or len(n) > 20:
        return False
    if _GARBAGE_PERSON_RE.search(n):
        return False
    return True

# 明确非活动新闻（如主题曲发表、PV解禁、开播通知，无线下活动/购票）
_NON_EVENT_NEWS_RE = re.compile(
    r"(?:OP|ED|主題歌|オープニング|エンディング)テーマ(?:に決定|を担当|解禁)"
    r"|メインPV|ティザーPV|PV(?:第\d+弾)?(?:が|を)?(?:公開|解禁)"
    r"|新エピソードが配信|キャストに[^。]{1,20}決定|アニメ枠.{1,20}命名",
    re.IGNORECASE,
)
_REAL_EVENT_HINTS = (
    "ライブ", "コンサート", "ツアー", "公演", "開催", "上映", "舞台",
    "チケット", "先行", "一般発売", "展示", "展覧会", "原画展", "フェス", "フェスティバル",
    "朗読", "トーク", "サイン会", "お渡し会", "発売記念", "ファンミ", "ポップアップ",
)

# 非动画硬黑名单（特摄、纯古典、体育、落语芸人、亲子公益、纯真人音乐剧/一般流行大牌）
_NON_ANIME_HARD_EXCLUDE_RE = re.compile(
    r"仮面ライダー|スーパー戦隊|ウルトラマン|超英雄祭|ゴジラ"
    r"|ハンドベル|弦楽四重奏|ピアニスト|ラン・ラン|リサイタル"
    r"|ドラゴンクエスト|FINAL FANTASY|ファイナルファンタジー|ウィッチャー"
    r"|サッカー|天皇杯|プロレス|バスケットボール|野球"
    r"|笑点|落語|独演会|漫才|お笑い|芸人|ディナーショー"
    r"|おはなし会|あかちゃん|幼児|乳幼児|子育て|読み聞かせ|図書館|愛の光キッズ"
    r"|チャリティーコンサート|歳末たすけあい|自然を生かした|親子のための"
    r"|ミー&マイガール|HADESTOWN|紅白歌合戦|ももいろ歌合戦|COUNTDOWN JAPAN"
    r"|桑田佳祐|HOTEI|UVERworld|PUFFY|スチャダラパー",
    re.IGNORECASE,
)

# 强动画/二次元/声优/VTuber/2.5次元/同人正向特征
_STRONG_ANIME_POSITIVE_RE = re.compile(
    r"アニメ|アニソン|声優|2\.5次元|VTuber|ヴイアライヴ|ホロライブ|にじさんじ|ぶいすぽ"
    r"|ボカロ|ボーカロイド|初音ミク|プロセカ|ラブライブ|アイマス|アイドルマスター|IM@S"
    r"|バンドリ|夢限大みゅーたいぷ|プリキュア|プリティーシリーズ|うた[の☆]プリンス|ST☆RISH"
    r"|ウマ娘|アイカツ|ガンダム|エヴァ|鬼滅|呪術|SPY×FAMILY|ハイキュー|ヒロアカ"
    r"|僕のヒーローアカデミア|進撃の巨人|コナン|ワンピース|ドラゴンボール|ポケモン|ちいかわ"
    r"|ブルーアーカイブ|ブルアカ|原神|崩壊|ヘブンバーンズ|ヘブバン|ペルソナ|PERSONA"
    r"|デジモン|DIGIMON|ボーボボ|約束のネバーランド|文豪とアルケミスト|けものフレンズ"
    r"|ガールズバンドクライ|KING OF PRISM|キングオブプリズム|泡沫のユークロニア|永久少年"
    r"|朗読劇|舞台挨拶|先行上映|応援上映|ライブビューイング|原画展|アニメ展|漫画展"
    r"|コミックマーケット|コミケ|コミティア|COMITIA|同人|即売会|痛車|コスプレ"
    r"|アニサマ|リスアニ|キラフェス|Kiramune|おれパラ|ブシロード|オトメイト|ゲーマーズ|アニメイト",
    re.IGNORECASE,
)

# 混合源列表：必须通过 is_anime_related 严格甄别
MIXED_SOURCES_NEED_FILTER = {
    "ピロト",
    "SPICE (e+)",
    "Eventernote",
    "チケットぴあ",
    "アニメ！アニメ！",
    "アニメ・展示会ニュース",
}


def is_anime_related_event(
    ev: Dict[str, Any], known_people: Optional[set] = None
) -> Tuple[bool, str]:
    """
    判断活动是否真正属于「动画/声优/动画歌手/VTuber/2.5次元/同人/动画电影」范围。
    - 对纯动画/电影/手办源直接放行（仅剔除明显非活动新闻）。
    - 对混合源（ピロト、SPICE、Eventernote、ぴあ等），要求未命中非动画黑名单，
      且必须命中强动画信号或已知声优/动画歌手名单。
    """
    title = ev.get("title") or ""
    source = ev.get("source") or ""
    tags_str = " ".join(str(t) for t in (ev.get("tags") or []))
    cast_list = [str(c) for c in (ev.get("cast") or [])]
    summary = ev.get("summary") or ""
    search_text = ev.get("search_text") or ""

    # 1. 剔除纯「主题曲决定 / PV解禁 / 开播」等无实际活动的资讯新闻
    if _NON_EVENT_NEWS_RE.search(title) and not any(h in title for h in _REAL_EVENT_HINTS):
        return False, "non_event_news"

    # 是否来自混合源
    src_parts = [s.strip() for s in source.split("/") if s.strip()]
    is_mixed = any(s in MIXED_SOURCES_NEED_FILTER for s in src_parts)
    if not is_mixed:
        return True, "trusted_source"

    # 2. 混合源：检查非动画硬黑名单（如古典、特摄、体育、落语、一般大牌J-POP）
    #    注意：若是含「アニメ」且明确举办动画音乐会（如「オーケストラで聴くアニメ音楽」），不算纯古典
    head_text = f"{title} {tags_str}"
    if _NON_ANIME_HARD_EXCLUDE_RE.search(head_text):
        return False, "hard_exclude"

    # 3. 强动画正向信号（检查标题、标签、摘要，避免仅在无关边栏里出现）
    check_text = f"{title} {tags_str} {summary[:160]}"
    if _STRONG_ANIME_POSITIVE_RE.search(check_text):
        return True, "anime_positive"

    # 4. 命中自动学习积累的声优 / 动画歌手 / 用户マイ推し名单
    raw_pool = known_people if known_people is not None else KNOWN_ANIME_PEOPLE_SEED
    people_pool = {p for p in raw_pool if is_valid_person_name(p)}
    for actor in cast_list:
        if actor in people_pool:
            return True, f"known_person:{actor}"
    title_norm = normalize_text(title)
    for person in people_pool:
        # 纯英文人名要求完整单词边界，避免 "rc" 误中 "ArcJewel"
        if re.fullmatch(r"[A-Za-z0-9_.\-\s]+", person):
            if re.search(rf"(?<![A-Za-z0-9]){re.escape(person)}(?![A-Za-z0-9])", title_norm):
                return True, f"title_person:{person}"
        elif person in title_norm:
            return True, f"title_person:{person}"

    # 5. 对 Eventernote/ぴあ 等，若既无动画信号又不在声优名单内（多为普通乐队/地下偶像），剔除
    return False, "no_anime_signal"


_BAD_IMAGE_PATTERNS = (
    "noimage",
    "no_image",
    "no-image",
    "temporaryimage",
    "rectlogo_anime.png",
    "common/logo",
    "site_logo",
    "default_ogp",
    "favicon",
    "mvtk-adv",
    "banner_dummy",
    "spacer.gif",
    "1x1.",
)


def upgrade_hd_image_url(url: str) -> str:
    """将常见站点的缩略图 URL 自动升级为高清原图，同时过滤默认 Logo 与占位图。"""
    if not url:
        return ""
    u = url.strip()
    if u.startswith("//"):
        u = "https:" + u
    if not u.startswith("http"):
        return ""
    lower = u.lower()
    if any(bad in lower for bad in _BAD_IMAGE_PATTERNS):
        return ""

    # 1. WordPress 系（fig速 / コラボカフェ / 原画展.info 等）去掉 -200x150 / -486x290 裁切后缀拿高清原图
    if any(host in lower for host in ("figsoku.net", "collabo-cafe.com", "gengaten.info")):
        u = re.sub(r"-\d{2,4}x\d{2,4}(?=\.(?:jpg|jpeg|png|webp)(?:[?#].*)?$)", "", u, flags=re.I)

    # 2. MOVIE WALKER 海报图高度从 h=244 升级到 h=720
    if "press.moviewalker.jp/api/resizeimage/" in lower:
        if re.search(r"[?&]h=\d+", u):
            u = re.sub(r"([?&]h=)\d+", r"\g<1>720", u)
        else:
            u += ("&" if "?" in u else "?") + "h=720"

    # 3. media.eiga.com 剧照/海报尺寸从 160.jpg / 200.jpg 升级为 640.jpg
    if "media.eiga.com/images/" in lower:
        u = re.sub(r"/(?:120|150|160|200|320)\.(jpg|jpeg|png|webp)$", r"/640.\1", u, flags=re.I)

    # 4. Eventernote S3 缩略图（_s.jpg -> 去掉 _s 尝试标准大图，若失败前端 onError 自动回退分类图标）
    if "eventernote.s3.amazonaws.com/images/events/" in lower:
        u = re.sub(r"_s\.(jpg|jpeg|png)$", r".\1", u, flags=re.I)

    return u


def extract_hd_image_from_html(page_html: str, base_url: str = "") -> str:
    """从活动详情页 HTML 中提取最清晰的主视觉图 / og:image（自动排除网站默认 Logo）。"""
    from urllib.parse import urljoin
    import html as html_lib

    candidates: List[str] = []
    # 1) 优先 og:image / twitter:image
    for pat in (
        r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']',
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']',
        r'<meta[^>]+name=["\']twitter:image["\'][^>]+content=["\']([^"\']+)["\']',
    ):
        for m in re.finditer(pat, page_html, re.I):
            candidates.append(html_lib.unescape(m.group(1)))

    # 2) 回退正文较大配图
    for m in re.finditer(
        r'<img[^>]+(?:data-src|src)=["\']([^"\']+\.(?:jpg|jpeg|png|webp)[^"\']*)["\']',
        page_html[:60000],
        re.I,
    ):
        candidates.append(html_lib.unescape(m.group(1)))

    for raw in candidates:
        full = urljoin(base_url, raw) if base_url else raw
        hd = upgrade_hd_image_url(full)
        if hd:
            return hd
    return ""


def make_stage_id(event_id: str, stage_name: str, start_at: Optional[str]) -> str:
    raw = f"{event_id}|{normalize_text(stage_name)}|{start_at or ''}"
    digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:8]
    return f"st-{digest}"


def _parse_single_dt(
    year: int,
    month: int,
    day: int,
    hour: int = 10,
    minute: int = 0,
) -> Optional[datetime]:
    try:
        return datetime(year, month, day, hour, minute, tzinfo=JST)
    except ValueError:
        return None


def _infer_smart_year(
    explicit_year: Optional[str],
    month: int,
    day: int,
    base_year: int,
    event_date: Optional[str] = None,
) -> int:
    """
    针对未写年份的票务日期智能推断年份：
    1) 若有明确年份直接采用；
    2) 若已知活动举办日 event_date，票务受付不应晚于活动举办日（例如 2027-02 举办的活动，11月开票应为 2026-11）；
    3) 若当前处于年末(10-12月)且票务月份为年初(1-5月)，自动顺延至次年。
    """
    if explicit_year:
        return int(explicit_year)

    now = now_jst()
    year = base_year

    if event_date and re.match(r"^20\d{2}-\d{2}-\d{2}$", event_date):
        ev_y, ev_m, ev_d = int(event_date[:4]), int(event_date[5:7]), int(event_date[8:10])
        year = ev_y
        if (month, day) > (ev_m, ev_d):
            year = ev_y - 1
        # 同时防止在年末把明年春季活动的明年春季票务误减到今年年初
        if year < now.year or (year == now.year and now.month >= 10 and month <= 4 and ev_y > now.year):
            if (ev_y, month, day) <= (ev_y, ev_m, ev_d):
                year = ev_y
        return year

    if now.month >= 10 and month <= 5 and year == now.year:
        year = now.year + 1
    return year


def extract_event_date_range_from_text(
    text: str, reference_year: Optional[int] = None
) -> Tuple[str, str]:
    """
    从详情页正文中定向提取真正的「公演期間 / 公演日時 / 開催期間 / 開催日 / 会期」，
    支持单日与起止区间，绝不误把票务受付日或文章发布日当作举办日。
    未找到明确举办日时返回 ("", "")，由前端展示为「日程未定」。
    """
    if not text:
        return "", ""
    norm = normalize_text(text)
    now = now_jst()
    base_year = reference_year or now.year

    # 按置信度从高到低依次匹配明确的举办/公演/会期标签
    label_patterns = [
        r"(?:公演期間|公演日時|公演日程|上演期間|上演日程)",
        r"(?:開催期間|開催日時|開催日|会期|展示期間)",
        r"(?:日程|日時)",
    ]
    date_part = (
        r"(?:(?P<y1>20\d{2})\s*[年/\.-]\s*)?"
        r"(?P<m1>\d{1,2})\s*[月/\.-]\s*(?P<d1>\d{1,2})\s*日?"
        r"(?:\s*[（(][月火水木金土日祝][）)])?"
        r"(?:\s*[〜～~\-ー－→]\s*"
        r"(?:(?P<y2>20\d{2})\s*[年/\.-]\s*)?"
        r"(?:(?P<m2>\d{1,2})\s*[月/\.-]\s*)?"
        r"(?P<d2>\d{1,2})\s*日?)?"
    )

    for lbl in label_patterns:
        pat = re.compile(rf"{lbl}\s*[:：は]?\s*[^0-9\n]{{0,14}}{date_part}")
        for m in pat.finditer(norm):
            # 防止命中「受付日時」「発売日時」「抽選日程」
            before = norm[max(0, m.start() - 10) : m.start()]
            if any(w in before for w in ["受付", "発売", "販売", "抽選", "応募", "申込", "予約", "締切", "当落"]):
                continue
            m1, d1 = int(m.group("m1")), int(m.group("d1"))
            if not (1 <= m1 <= 12 and 1 <= d1 <= 31):
                continue
            y1 = int(m.group("y1")) if m.group("y1") else base_year
            if not m.group("y1") and now.month >= 10 and m1 <= 4:
                y1 = now.year + 1
            dt1 = _parse_single_dt(y1, m1, d1)
            if not dt1:
                continue
            start_ymd = dt1.strftime("%Y-%m-%d")

            if m.group("d2"):
                m2 = int(m.group("m2")) if m.group("m2") else m1
                d2 = int(m.group("d2"))
                if 1 <= m2 <= 12 and 1 <= d2 <= 31:
                    y2 = int(m.group("y2")) if m.group("y2") else (y1 + 1 if (m2, d2) < (m1, d1) else y1)
                    dt2 = _parse_single_dt(y2, m2, d2)
                    if dt2 and dt2 >= dt1:
                        return start_ymd, dt2.strftime("%Y-%m-%d")
            return start_ymd, start_ymd

    return "", ""


def parse_ticket_stages_from_text(
    text: str,
    default_url: str,
    reference_year: Optional[int] = None,
    event_id: str = "ev",
    event_date: Optional[str] = None,
    event_end_date: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    从日语活动介绍/新闻正文中解析多阶段票务受付时间线。
    严格区分「举办日/会期」与「先行/一般售票时间」：
      - 绝不把 開催期間/公演期間/会期 误判为チケット受付；
      - 绝不把ぴあ卡片里紧跟场馆/地区的公演日误判为受付期；
      - 若已知明确的 event_end_date，自动剔除 start_at 晚于活动结束日的误抓阶段。
    """
    if not text:
        return []

    norm = normalize_text(text)
    base_year = reference_year or now_jst().year
    effective_end = event_end_date or event_date or ""

    # 日期时间区间正则（支持有无年份、有无星期、全半角波浪线/连字符）
    dt_range_re = re.compile(
        r"(?:(?P<y1>20\d{2})\s*[年/\.-]\s*)?"
        r"(?P<m1>\d{1,2})\s*[月/\.-]\s*(?P<d1>\d{1,2})\s*日?"
        r"(?:\s*[（(][月火水木金土日祝][）)])?"
        r"(?:\s*(?P<h1>\d{1,2})\s*[:：時]\s*(?P<min1>\d{1,2})?分?)?"
        r"\s*[〜～~\-ー－→]\s*"
        r"(?:(?P<y2>20\d{2})\s*[年/\.-]\s*)?"
        r"(?:(?P<m2>\d{1,2})\s*[月/\.-]\s*)?"
        r"(?P<d2>\d{1,2})\s*日?"
        r"(?:\s*[（(][月火水木金土日祝][）)])?"
        r"(?:\s*(?P<h2>\d{1,2})\s*[:：時]\s*(?P<min2>\d{1,2})?分?)?"
    )

    stages: List[Dict[str, Any]] = []
    seen_ranges = set()

    for m in dt_range_re.finditer(norm):
        start_pos = max(0, m.start() - 55)
        end_pos = min(len(norm), m.end() + 55)
        context_before = norm[start_pos : m.start()]
        context_after = norm[m.end() : end_pos]
        context_around = norm[start_pos:end_pos]

        # 1) 严格排除明确是「举办/公演/会期/放送」的日期区间（即使附近提到票价也绝不误判）
        if any(
            w in context_before[-22:]
            for w in ["開催期間", "開催日時", "開催日", "展示期間", "会期", "公演期間", "公演日時", "公演日程", "上演期間", "放送日時"]
        ):
            continue

        # 2) 排除ぴあ列表行中紧跟「都道府県/场馆」的公演日区间（而非受付时刻）
        if not m.group("h1") and not m.group("h2"):
            if re.match(r"^\s*(?:北海道|青森|岩手|宮城|秋田|山形|福島|茨城|栃木|群馬|埼玉|千葉|東京|神奈川|新潟|富山|石川|福井|山梨|長野|岐阜|静岡|愛知|三重|滋賀|京都|大阪|兵庫|奈良|和歌山|鳥取|島根|岡山|広島|山口|徳島|香川|愛媛|高知|福岡|佐賀|長崎|熊本|大分|宮崎|鹿児島|沖縄|[^\s]{2,14}(?:ホール|アリーナ|ドーム|劇場|シアター|座|メッセ|Zepp))", context_after):
                continue

        # 3) 判断票务阶段名称（必须在前文命中明确票务词，避免泛抓无关日期）
        stage_name = None
        for pat, fallback_label in STAGE_PATTERNS:
            sm = re.search(pat, context_before)
            if sm:
                matched_str = sm.group(0).strip("：:・[]【】()（） ")
                stage_name = matched_str if 2 <= len(matched_str) <= 24 else fallback_label
                break

        if not stage_name:
            if any(w in context_before[-24:] for w in ["受付期間", "販売期間", "抽選期間", "応募期間", "申込期間", "受注期間", "予約期間"]):
                stage_name = "チケット受付"
            else:
                continue

        m1 = int(m.group("m1"))
        d1 = int(m.group("d1"))
        y1 = _infer_smart_year(m.group("y1"), m1, d1, base_year, effective_end or event_date)
        h1 = int(m.group("h1")) if m.group("h1") else 10
        min1 = int(m.group("min1")) if m.group("min1") else 0

        m2 = int(m.group("m2")) if m.group("m2") else m1
        d2 = int(m.group("d2"))
        y2 = int(m.group("y2")) if m.group("y2") else (y1 + 1 if (m2, d2) < (m1, d1) else y1)
        h2 = int(m.group("h2")) if m.group("h2") else 23
        min2 = int(m.group("min2")) if m.group("min2") else 59

        # 处理日语常见 24:00 写法
        if h1 >= 24:
            h1 = 23
            min1 = 59
        if h2 >= 24:
            h2 = 23
            min2 = 59

        dt1 = _parse_single_dt(y1, m1, d1, h1, min1)
        dt2 = _parse_single_dt(y2, m2, d2, h2, min2)
        if not dt1 or not dt2 or dt2 < dt1:
            continue

        # 4) 逻辑防线：售票开始日绝不应晚于已知的活动结束日（防止吸进侧边栏其他活动）
        if effective_end and re.match(r"^20\d{2}-\d{2}-\d{2}$", effective_end):
            if dt1.strftime("%Y-%m-%d") > effective_end:
                continue

        range_key = (dt1.isoformat(), dt2.isoformat())
        if range_key in seen_ranges:
            continue
        seen_ranges.add(range_key)

        # 尝试在区间后面提取当落発表日
        result_at: Optional[str] = None
        after_text = norm[m.end() : min(len(norm), m.end() + 70)]
        res_m = re.search(
            r"(?:当落|当選発表|結果発表|抽選結果)[^0-9]{0,12}"
            r"(?:(?P<ry>20\d{2})\s*[年/\.-]\s*)?"
            r"(?P<rm>\d{1,2})\s*[月/\.-]\s*(?P<rd>\d{1,2})\s*日?"
            r"(?:\s*[（(][月火水木金土日祝][）)])?"
            r"(?:\s*(?P<rh>\d{1,2})\s*[:：時]\s*(?P<rmin>\d{1,2})?分?)?",
            after_text,
        )
        if res_m:
            rm = int(res_m.group("rm"))
            rd = int(res_m.group("rd"))
            ry = int(res_m.group("ry")) if res_m.group("ry") else (y2 + 1 if rm < m2 else y2)
            rh = int(res_m.group("rh")) if res_m.group("rh") else 15
            rmin = int(res_m.group("rmin")) if res_m.group("rmin") else 0
            rdt = _parse_single_dt(ry, rm, rd, min(rh, 23), min(rmin, 59))
            if rdt:
                result_at = rdt.isoformat()

        stages.append(
            {
                "id": make_stage_id(event_id, stage_name, dt1.isoformat()),
                "name": stage_name,
                "start_at": dt1.isoformat(),
                "end_at": dt2.isoformat(),
                "result_at": result_at,
                "url": default_url,
            }
        )

    # 补充解析「单边票务时间」（仅写开始日，例如：一般発売 2026年12月5日(土) 10:00〜）
    single_start_re = re.compile(
        r"(?P<label>最速先行[^\s、。・\n:：]{0,10}|CD封入先行[^\s、。・\n:：]{0,10}|FC先行[^\s、。・\n:：]{0,8}|"
        r"オフィシャル[^\s、。・\n:：]{0,8}先行|プレオーダー|先行抽選|先行受付|先行発売|一般発売|一般販売|チケット発売)"
        r"[^0-9]{0,18}"
        r"(?:(?P<y>20\d{2})\s*[年/\.-]\s*)?"
        r"(?P<mo>\d{1,2})\s*[月/\.-]\s*(?P<d>\d{1,2})\s*日?"
        r"(?:\s*[（(][月火水木金土日祝][）)])?"
        r"(?:\s*(?P<h>\d{1,2})\s*[:：時]\s*(?P<mi>\d{1,2})?分?)?"
    )
    existing_starts = {s["start_at"][:10] for s in stages if s.get("start_at")}
    for m in single_start_re.finditer(norm):
        mo, d = int(m.group("mo")), int(m.group("d"))
        y = _infer_smart_year(m.group("y"), mo, d, base_year, event_date)
        h = min(int(m.group("h")), 23) if m.group("h") else 10
        mi = min(int(m.group("mi")), 59) if m.group("mi") else 0
        dt = _parse_single_dt(y, mo, d, h, mi)
        if not dt or dt.isoformat()[:10] in existing_starts:
            continue
        existing_starts.add(dt.isoformat()[:10])
        label = m.group("label").strip("：:・[]【】()（） ")
        stages.append(
            {
                "id": make_stage_id(event_id, label, dt.isoformat()),
                "name": label,
                "start_at": dt.isoformat(),
                "end_at": None,
                "result_at": None,
                "url": default_url,
            }
        )

    # 补充解析「仅写截止日」（例如：販売期間中 ～ 2026/12/3(木) 16:30 / 応募締切：12月15日 23:59）
    single_end_re = re.compile(
        r"(?P<label>販売期間中|受付中|申込締切|応募締切|受付締切|販売終了)"
        r"[^0-9]{0,16}"
        r"(?:(?P<y>20\d{2})\s*[年/\.-]\s*)?"
        r"(?P<mo>\d{1,2})\s*[月/\.-]\s*(?P<d>\d{1,2})\s*日?"
        r"(?:\s*[（(][月火水木金土日祝][）)])?"
        r"(?:\s*(?P<h>\d{1,2})\s*[:：時]\s*(?P<mi>\d{1,2})?分?)?"
    )
    existing_ends = {s["end_at"][:10] for s in stages if s.get("end_at")}
    for m in single_end_re.finditer(norm):
        mo, d = int(m.group("mo")), int(m.group("d"))
        y = _infer_smart_year(m.group("y"), mo, d, base_year, event_date)
        h = min(int(m.group("h")), 23) if m.group("h") else 23
        mi = min(int(m.group("mi")), 59) if m.group("mi") else 59
        dt = _parse_single_dt(y, mo, d, h, mi)
        if not dt or dt.isoformat()[:10] in existing_ends:
            continue
        existing_ends.add(dt.isoformat()[:10])
        label = "一般販売（受付中）" if m.group("label") in {"販売期間中", "受付中"} else "チケット受付"
        stages.append(
            {
                "id": make_stage_id(event_id, label, dt.isoformat()),
                "name": label,
                "start_at": None,
                "end_at": dt.isoformat(),
                "result_at": None,
                "url": default_url,
            }
        )

    stages.sort(key=lambda s: s["start_at"] or s["end_at"] or "9999-12-31T23:59:59+09:00")
    return stages


# 常见动漫/声优/IP 别名词典（前后端保持一致，便于跨语言/简称精准命中）
ALIAS_GROUPS: List[List[str]] = [
    ["水瀬いのり", "inoriminase", "みなせいのり"],
    ["花澤香菜", "hanazawakana", "はなざわかな"],
    ["東山奈央", "toyamanao", "とうやまなお"],
    ["南條愛乃", "nanjolno", "なんじょうよしの"],
    ["内田真礼", "uchidamaaya", "うちだまあや"],
    ["宮野真守", "miyanomamoru", "みやのまもる"],
    ["水樹奈々", "mizukinana", "みずきなな"],
    ["古川慎", "furukawamakoto", "ふるかわまこと"],
    ["ラブライブ", "lovelive", "らぶらいぶ"],
    ["バンドリ", "bangdream", "ばんどり"],
    ["ホロライブ", "hololive", "ほろらいぶ"],
    ["にじさんじ", "nijisanji", "ニジサンジ"],
    ["ブルーアーカイブ", "ブルアカ", "bluearchive"],
    ["アイドルマスター", "アイマス", "idolmaster"],
    ["プロジェクトセカイ", "プロセカ", "proseka"],
    ["初音ミク", "ボカロ", "hatsunemiku"],
    ["鬼滅の刃", "鬼滅", "kimetsu"],
    ["呪術廻戦", "呪術", "jujutsu"],
    ["アニメジャパン", "animejapan"],
    ["アニサマ", "animelosummerlive", "アニメロサマーライブ"],
    ["ウマ娘", "umamusume", "うまむすめ"],
    ["チェンソーマン", "chainsawman"],
    ["推しの子", "oshinoko"],
    ["葬送のフリーレン", "フリーレン", "frieren"],
]

CAST_STOPWORDS = {
    "予定", "ほか", "他", "など", "敬称略", "順不同", "司会", "MC", "ゲスト",
    "出演", "出演者", "キャスト", "アーティスト", "登壇", "登壇者", "未定", "調整中",
}


def to_hiragana(text: str) -> str:
    """将片假名转为平假名，实现平/片假名无障碍互通匹配。"""
    chars = []
    for ch in text:
        code = ord(ch)
        if 0x30A1 <= code <= 0x30F6:
            chars.append(chr(code - 0x60))
        else:
            chars.append(ch)
    return "".join(chars)


def normalize_for_match(text: str) -> str:
    """规范化用于匹配的文本：NFKC 全半角统一、转小写、片假名转平假名、去除空格与标点。"""
    if not text:
        return ""
    s = to_hiragana(normalize_text(text).lower())
    return re.sub(r"[\s・･!！?？「」『』【】\[\]()（）\-ー―_.,、。:：/／&＆☆★♪♡]+", "", s)


def expand_keyword_aliases(keyword: str) -> List[str]:
    """根据内置别名词典扩展关键词的规范化变体列表。"""
    base = normalize_for_match(keyword)
    if not base:
        return []
    variants = {base}
    for group in ALIAS_GROUPS:
        norm_group = [normalize_for_match(item) for item in group]
        if any(base == item or (len(base) >= 3 and (base in item or item in base)) for item in norm_group):
            variants.update(norm_group)
    return list(variants)


def extract_cast_from_text(text: str, limit: int = 20) -> List[str]:
    """从活动详情页正文中深度提取参加人员/出演声优/歌手名单。"""
    if not text:
        return []
    cast: List[str] = []
    seen = set()
    patterns = [
        r"(?:出演者|出演|キャスト|アーティスト|登壇者|登壇|ゲスト|声の出演|参加メンバー)\s*[:：]?\s*([^\n。]{2,220})",
    ]
    for pat in patterns:
        for m in re.finditer(pat, text):
            chunk = m.group(1)
            # 去掉括号内角色名干扰，保留人名（同时人名本身也会保留）
            chunk_clean = re.sub(r"[（(][^）)]{1,24}[）)]", " ", chunk)
            for token in re.split(r"[、,・/／\s　]+", chunk_clean):
                name = token.strip("・:：[]【】「」『』※* ")
                if not (2 <= len(name) <= 18):
                    continue
                if name in CAST_STOPWORDS or re.match(r"^[0-9０-９年月日時間分円]+$", name):
                    continue
                if name not in seen:
                    seen.add(name)
                    cast.append(name)
                if len(cast) >= limit:
                    return cast
    return cast


def extract_search_snippet(text: str, max_len: int = 450) -> str:
    """提取详情页精简正文用于前端与后台深度关键词检索（控制 JSON 体积）。"""
    if not text:
        return ""
    norm = normalize_text(text)
    return norm[:max_len]
