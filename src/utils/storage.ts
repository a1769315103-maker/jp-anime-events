import type { AnimeEvent, UserPreferences } from '../types';

const STORAGE_KEY = 'anievent_jp_prefs_v1';

export const DEFAULT_PREFS: UserPreferences = {
  keywords: [],
  regions: [],
  prefectures: [],
  favorites: [],
  remindBeforeHours: [24, 2],
};

export function loadPreferences(): UserPreferences {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return { ...DEFAULT_PREFS };
    const parsed = JSON.parse(raw) as Partial<UserPreferences>;
    return {
      keywords: Array.isArray(parsed.keywords) ? parsed.keywords : [],
      regions: Array.isArray(parsed.regions) ? parsed.regions : [],
      prefectures: Array.isArray(parsed.prefectures) ? parsed.prefectures : [],
      favorites: Array.isArray(parsed.favorites) ? parsed.favorites : [],
      remindBeforeHours:
        Array.isArray(parsed.remindBeforeHours) && parsed.remindBeforeHours.length > 0
          ? parsed.remindBeforeHours
          : [24, 2],
    };
  } catch {
    return { ...DEFAULT_PREFS };
  }
}

export function savePreferences(prefs: UserPreferences): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(prefs));
  } catch {
    // 忽略无痕模式或配额限制异常
  }
}

/** 编码为可跨设备/防清缓存恢复的备份码（UTF-8 安全 Base64） */
export function encodeBackupCode(prefs: UserPreferences): string {
  const json = JSON.stringify({
    v: 1,
    k: prefs.keywords,
    r: prefs.regions,
    p: prefs.prefectures,
    f: prefs.favorites,
  });
  const bytes = new TextEncoder().encode(json);
  let binary = '';
  bytes.forEach((b) => {
    binary += String.fromCharCode(b);
  });
  return 'ANIEVENT1:' + btoa(binary);
}

/** 解析备份码或 JSON 配置 */
export function decodeBackupCode(input: string): UserPreferences | null {
  const trimmed = input.trim();
  if (!trimmed) return null;

  try {
    // 兼容直接粘贴 watchlist.json
    if (trimmed.startsWith('{')) {
      const obj = JSON.parse(trimmed) as Partial<UserPreferences>;
      return {
        keywords: Array.isArray(obj.keywords) ? obj.keywords.map(String) : [],
        regions: Array.isArray(obj.regions) ? obj.regions.map(String) : [],
        prefectures: Array.isArray(obj.prefectures) ? obj.prefectures.map(String) : [],
        favorites: Array.isArray(obj.favorites) ? obj.favorites.map(String) : [],
        remindBeforeHours: [24, 2],
      };
    }

    const base64 = trimmed.startsWith('ANIEVENT1:') ? trimmed.slice('ANIEVENT1:'.length) : trimmed;
    const binary = atob(base64);
    const bytes = Uint8Array.from(binary, (c) => c.charCodeAt(0));
    const json = new TextDecoder().decode(bytes);
    const obj = JSON.parse(json) as { k?: string[]; r?: string[]; p?: string[]; f?: string[] };
    return {
      keywords: Array.isArray(obj.k) ? obj.k.map(String) : [],
      regions: Array.isArray(obj.r) ? obj.r.map(String) : [],
      prefectures: Array.isArray(obj.p) ? obj.p.map(String) : [],
      favorites: Array.isArray(obj.f) ? obj.f.map(String) : [],
      remindBeforeHours: [24, 2],
    };
  } catch {
    return null;
  }
}

/** 生成可直接粘贴到 GitHub config/watchlist.json 的标准 JSON 文本 */
export function buildWatchlistJson(prefs: UserPreferences): string {
  return JSON.stringify(
    {
      keywords: prefs.keywords,
      regions: prefs.regions,
      prefectures: prefs.prefectures,
      categories: [],
      remind_before_hours: prefs.remindBeforeHours,
    },
    null,
    2
  );
}

/** 判断活动是否命中用户的「マイ推し」关注关键词 */
export function getMatchedOshiKeywords(event: AnimeEvent, prefs: UserPreferences): string[] {
  if (!prefs.keywords.length) return [];
  const haystack = [
    event.title,
    event.venue,
    event.prefecture,
    event.summary,
    ...(event.tags || []),
  ]
    .join(' ')
    .toLowerCase();

  return prefs.keywords.filter((kw) => kw.trim() && haystack.includes(kw.trim().toLowerCase()));
}
