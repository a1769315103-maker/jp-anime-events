import type { UserPreferences } from '../types';

const STORAGE_KEY = 'anievent_jp_prefs_v1';

export const DEFAULT_PREFS: UserPreferences = {
  keywords: [],
  regions: [],
  prefectures: [],
  favorites: [],
  remindBeforeHours: [24, 2],
  ignoredEventIds: [],
  ignoredTitleKeys: [],
  ignoredKeywords: [],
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
      ignoredEventIds: Array.isArray(parsed.ignoredEventIds) ? parsed.ignoredEventIds : [],
      ignoredTitleKeys: Array.isArray(parsed.ignoredTitleKeys) ? parsed.ignoredTitleKeys : [],
      ignoredKeywords: Array.isArray(parsed.ignoredKeywords) ? parsed.ignoredKeywords : [],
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

/** 编码为可跨设备/防清缓存恢复的备份码（含マイ推し、收藏与興味なし配置） */
export function encodeBackupCode(prefs: UserPreferences): string {
  const json = JSON.stringify({
    v: 2,
    k: prefs.keywords,
    r: prefs.regions,
    p: prefs.prefectures,
    f: prefs.favorites,
    ie: prefs.ignoredEventIds,
    it: prefs.ignoredTitleKeys,
    ik: prefs.ignoredKeywords,
  });
  const bytes = new TextEncoder().encode(json);
  let binary = '';
  bytes.forEach((b) => {
    binary += String.fromCharCode(b);
  });
  return 'ANIEVENT1:' + btoa(binary);
}

/** 解析备份码或 JSON 配置（向后兼容 v1 备份码） */
export function decodeBackupCode(input: string): UserPreferences | null {
  const trimmed = input.trim();
  if (!trimmed) return null;

  try {
    if (trimmed.startsWith('{')) {
      const obj = JSON.parse(trimmed) as Partial<UserPreferences>;
      return {
        keywords: Array.isArray(obj.keywords) ? obj.keywords.map(String) : [],
        regions: Array.isArray(obj.regions) ? obj.regions.map(String) : [],
        prefectures: Array.isArray(obj.prefectures) ? obj.prefectures.map(String) : [],
        favorites: Array.isArray(obj.favorites) ? obj.favorites.map(String) : [],
        remindBeforeHours: [24, 2],
        ignoredEventIds: Array.isArray(obj.ignoredEventIds) ? obj.ignoredEventIds.map(String) : [],
        ignoredTitleKeys: Array.isArray(obj.ignoredTitleKeys) ? obj.ignoredTitleKeys.map(String) : [],
        ignoredKeywords: Array.isArray(obj.ignoredKeywords) ? obj.ignoredKeywords.map(String) : [],
      };
    }

    const base64 = trimmed.startsWith('ANIEVENT1:') ? trimmed.slice('ANIEVENT1:'.length) : trimmed;
    const binary = atob(base64);
    const bytes = Uint8Array.from(binary, (c) => c.charCodeAt(0));
    const json = new TextDecoder().decode(bytes);
    const obj = JSON.parse(json) as {
      k?: string[];
      r?: string[];
      p?: string[];
      f?: string[];
      ie?: string[];
      it?: string[];
      ik?: string[];
    };
    return {
      keywords: Array.isArray(obj.k) ? obj.k.map(String) : [],
      regions: Array.isArray(obj.r) ? obj.r.map(String) : [],
      prefectures: Array.isArray(obj.p) ? obj.p.map(String) : [],
      favorites: Array.isArray(obj.f) ? obj.f.map(String) : [],
      remindBeforeHours: [24, 2],
      ignoredEventIds: Array.isArray(obj.ie) ? obj.ie.map(String) : [],
      ignoredTitleKeys: Array.isArray(obj.it) ? obj.it.map(String) : [],
      ignoredKeywords: Array.isArray(obj.ik) ? obj.ik.map(String) : [],
    };
  } catch {
    return null;
  }
}

/** 生成可直接同步到 GitHub config/watchlist.json 的标准 JSON 文本（含推し・お気に入り・興味なし） */
export function buildWatchlistJson(prefs: UserPreferences): string {
  return JSON.stringify(
    {
      keywords: prefs.keywords,
      favorite_event_ids: prefs.favorites,
      ignored_event_ids: prefs.ignoredEventIds,
      ignored_title_keys: prefs.ignoredTitleKeys,
      ignored_keywords: prefs.ignoredKeywords,
      regions: [],
      prefectures: [],
      categories: [],
      remind_before_hours: prefs.remindBeforeHours,
    },
    null,
    2
  );
}
