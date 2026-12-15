import type { FavoriteSnapshot, UserPreferences } from '../types';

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
  seenEventIds: [],
  forcedNewEventIds: [],
  seenUpdateAt: {},
  favoriteSnapshots: {},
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
      seenEventIds: Array.isArray(parsed.seenEventIds) ? parsed.seenEventIds : [],
      forcedNewEventIds: Array.isArray(parsed.forcedNewEventIds) ? parsed.forcedNewEventIds : [],
      seenUpdateAt:
        parsed.seenUpdateAt && typeof parsed.seenUpdateAt === 'object'
          ? (parsed.seenUpdateAt as Record<string, string>)
          : {},
      favoriteSnapshots:
        parsed.favoriteSnapshots && typeof parsed.favoriteSnapshots === 'object'
          ? (parsed.favoriteSnapshots as Record<string, FavoriteSnapshot>)
          : {},
    };
  } catch {
    return { ...DEFAULT_PREFS };
  }
}

export function savePreferences(prefs: UserPreferences): void {
  try {
    // 防止 seenEventIds 无限增长，保留最近 800 条已读记录即可
    const trimmed: UserPreferences = {
      ...prefs,
      seenEventIds: prefs.seenEventIds.slice(-800),
    };
    localStorage.setItem(STORAGE_KEY, JSON.stringify(trimmed));
  } catch {
    // 忽略无痕模式或配额限制异常
  }
}

/** 编码为可跨设备/防清缓存恢复的备份码（含マイ推し、收藏与回顾快照、興味なし配置） */
export function encodeBackupCode(prefs: UserPreferences): string {
  const json = JSON.stringify({
    v: 3,
    k: prefs.keywords,
    f: prefs.favorites,
    ie: prefs.ignoredEventIds,
    it: prefs.ignoredTitleKeys,
    ik: prefs.ignoredKeywords,
    fs: prefs.favoriteSnapshots,
  });
  const bytes = new TextEncoder().encode(json);
  let binary = '';
  bytes.forEach((b) => {
    binary += String.fromCharCode(b);
  });
  return 'ANIEVENT1:' + btoa(binary);
}

/** 解析备份码或 JSON 配置（向后兼容 v1/v2 备份码） */
export function decodeBackupCode(input: string): UserPreferences | null {
  const trimmed = input.trim();
  if (!trimmed) return null;

  try {
    if (trimmed.startsWith('{')) {
      const obj = JSON.parse(trimmed) as Partial<UserPreferences>;
      return {
        ...DEFAULT_PREFS,
        keywords: Array.isArray(obj.keywords) ? obj.keywords.map(String) : [],
        favorites: Array.isArray(obj.favorites) ? obj.favorites.map(String) : [],
        ignoredEventIds: Array.isArray(obj.ignoredEventIds) ? obj.ignoredEventIds.map(String) : [],
        ignoredTitleKeys: Array.isArray(obj.ignoredTitleKeys) ? obj.ignoredTitleKeys.map(String) : [],
        ignoredKeywords: Array.isArray(obj.ignoredKeywords) ? obj.ignoredKeywords.map(String) : [],
        favoriteSnapshots:
          obj.favoriteSnapshots && typeof obj.favoriteSnapshots === 'object'
            ? (obj.favoriteSnapshots as Record<string, FavoriteSnapshot>)
            : {},
      };
    }

    const base64 = trimmed.startsWith('ANIEVENT1:') ? trimmed.slice('ANIEVENT1:'.length) : trimmed;
    const binary = atob(base64);
    const bytes = Uint8Array.from(binary, (c) => c.charCodeAt(0));
    const json = new TextDecoder().decode(bytes);
    const obj = JSON.parse(json) as {
      k?: string[];
      f?: string[];
      ie?: string[];
      it?: string[];
      ik?: string[];
      fs?: Record<string, FavoriteSnapshot>;
    };
    return {
      ...DEFAULT_PREFS,
      keywords: Array.isArray(obj.k) ? obj.k.map(String) : [],
      favorites: Array.isArray(obj.f) ? obj.f.map(String) : [],
      ignoredEventIds: Array.isArray(obj.ie) ? obj.ie.map(String) : [],
      ignoredTitleKeys: Array.isArray(obj.it) ? obj.it.map(String) : [],
      ignoredKeywords: Array.isArray(obj.ik) ? obj.ik.map(String) : [],
      favoriteSnapshots: obj.fs && typeof obj.fs === 'object' ? obj.fs : {},
    };
  } catch {
    return null;
  }
}

/** 生成可直接同步到 GitHub config/watchlist.json 的标准 JSON 文本（含推し・お気に入り・興味なし・NEW既読状態） */
export function buildWatchlistJson(prefs: UserPreferences): string {
  return JSON.stringify(
    {
      keywords: prefs.keywords,
      favorite_event_ids: prefs.favorites,
      ignored_event_ids: prefs.ignoredEventIds,
      ignored_title_keys: prefs.ignoredTitleKeys,
      ignored_keywords: prefs.ignoredKeywords,
      seen_event_ids: prefs.seenEventIds.slice(-800),
      forced_new_event_ids: prefs.forcedNewEventIds,
      regions: [],
      prefectures: [],
      categories: [],
      remind_before_hours: prefs.remindBeforeHours,
    },
    null,
    2
  );
}
