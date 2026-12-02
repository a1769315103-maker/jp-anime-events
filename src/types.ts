export type EventCategory =
  | 'live'
  | 'seiyu'
  | 'stage'
  | 'movie'
  | 'exhibition'
  | 'collabo'
  | 'figure'
  | 'other';

export type SortMode = 'start_asc' | 'end_asc' | 'date_asc';

export type StageStatus =
  | 'upcoming_soon' // まもなく開始（48時間以内）
  | 'open'          // 受付中
  | 'closing_soon'  // まもなく締切（48時間以内）
  | 'upcoming'      // 受付予定
  | 'closed'        // 受付終了
  | 'tbd';          // 受付情報未定

export interface TicketStage {
  id: string;
  name: string;
  start_at: string | null;
  end_at: string | null;
  result_at: string | null;
  url: string;
}

export interface EventUpdateLog {
  at: string;
  note: string;
  source?: string;
}

export interface AnimeEvent {
  id: string;
  title: string;
  category: EventCategory;
  event_date: string;
  event_end_date: string;
  event_time: string;
  region: string;
  prefecture: string;
  venue: string;
  tags: string[];
  cast?: string[];
  url: string;
  image_url?: string;
  source: string;
  first_seen_at?: string;
  updated_at: string;
  summary: string;
  search_text?: string;
  ticket_stages: TicketStage[];
  updates?: EventUpdateLog[];
  last_meaningful_update_at?: string;
}

export interface SourceReport {
  source: string;
  status: 'ok' | 'error';
  count: number;
  error: string | null;
}

export interface EventsPayload {
  generated_at: string;
  timezone: string;
  total: number;
  used_fallback_samples?: boolean;
  sources: SourceReport[];
  events: AnimeEvent[];
}

export type AttendanceStatus = 'planned' | 'attended' | 'streamed' | 'skipped';

export interface FavoriteSnapshot {
  id: string;
  title: string;
  category: EventCategory;
  event_date: string;
  event_end_date: string;
  prefecture: string;
  venue: string;
  url: string;
  cast?: string[];
  attendance: AttendanceStatus;
  memo: string;
}

export interface UserPreferences {
  keywords: string[];
  regions: string[];
  prefectures: string[];
  favorites: string[];
  remindBeforeHours: number[];
  ignoredEventIds: string[];
  ignoredTitleKeys: string[];
  ignoredKeywords: string[];
  seenEventIds: string[];
  forcedNewEventIds: string[];
  seenUpdateAt: Record<string, string>;
  favoriteSnapshots: Record<string, FavoriteSnapshot>;
}

export const CATEGORY_LABELS: Record<EventCategory, string> = {
  live: 'ライブ・コンサート',
  seiyu: '声優・トーク・朗読',
  stage: '舞台・上映会',
  movie: 'アニメ映画',
  exhibition: '原画展・展示会',
  collabo: 'コラボ・物販・同人',
  figure: 'フィギュア',
  other: '総合・その他',
};

/** 兼容旧版缓存中的 goods / doujin，统一归一化为 6 大标准分类 */
export function normalizeCategory(cat: string | undefined): EventCategory {
  if (cat === 'goods' || cat === 'doujin') return 'collabo';
  if (cat && cat in CATEGORY_LABELS) return cat as EventCategory;
  return 'other';
}

export const JAPAN_REGIONS: { region: string; prefectures: string[] }[] = [
  { region: '北海道', prefectures: ['北海道'] },
  { region: '東北', prefectures: ['青森県', '岩手県', '宮城県', '秋田県', '山形県', '福島県'] },
  { region: '関東', prefectures: ['茨城県', '栃木県', '群馬県', '埼玉県', '千葉県', '東京都', '神奈川県'] },
  { region: '中部', prefectures: ['新潟県', '富山県', '石川県', '福井県', '山梨県', '長野県', '岐阜県', '静岡県', '愛知県'] },
  { region: '近畿', prefectures: ['三重県', '滋賀県', '京都府', '大阪府', '兵庫県', '奈良県', '和歌山県'] },
  { region: '中国', prefectures: ['鳥取県', '島根県', '岡山県', '広島県', '山口県'] },
  { region: '四国', prefectures: ['徳島県', '香川県', '愛媛県', '高知県'] },
  { region: '九州・沖縄', prefectures: ['福岡県', '佐賀県', '長崎県', '熊本県', '大分県', '宮崎県', '鹿児島県', '沖縄県'] },
];

export const STATUS_LABELS: Record<StageStatus, string> = {
  upcoming_soon: 'まもなく開始',
  open: '受付中',
  closing_soon: 'まもなく締切',
  upcoming: '受付予定',
  closed: '受付終了',
  tbd: '受付情報未定',
};
