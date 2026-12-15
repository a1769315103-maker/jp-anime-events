import type { UserPreferences } from '../types';
import { buildWatchlistJson } from './storage';

const SYNC_CFG_KEY = 'anievent_jp_gh_sync_v1';

export interface GitHubSyncConfig {
  repo: string; // 例如 a1769315103-maker/jp-anime-events
  token: string; // 仅保存在用户自己手机本地 localStorage，绝不写入公开代码
  autoSync: boolean;
  lastSyncedAt: string | null;
}

export const DEFAULT_SYNC_CONFIG: GitHubSyncConfig = {
  repo: 'a1769315103-maker/jp-anime-events',
  token: '',
  autoSync: true,
  lastSyncedAt: null,
};

export function loadGitHubSyncConfig(): GitHubSyncConfig {
  try {
    const raw = localStorage.getItem(SYNC_CFG_KEY);
    if (!raw) return { ...DEFAULT_SYNC_CONFIG };
    const parsed = JSON.parse(raw) as Partial<GitHubSyncConfig>;
    return {
      repo: (parsed.repo || DEFAULT_SYNC_CONFIG.repo).trim(),
      token: (parsed.token || '').trim(),
      autoSync: parsed.autoSync !== false,
      lastSyncedAt: parsed.lastSyncedAt || null,
    };
  } catch {
    return { ...DEFAULT_SYNC_CONFIG };
  }
}

export function saveGitHubSyncConfig(cfg: GitHubSyncConfig): void {
  try {
    localStorage.setItem(SYNC_CFG_KEY, JSON.stringify(cfg));
  } catch {
    // 忽略存储配额限制
  }
}

function toBase64Utf8(str: string): string {
  const bytes = new TextEncoder().encode(str);
  let binary = '';
  bytes.forEach((b) => {
    binary += String.fromCharCode(b);
  });
  return btoa(binary);
}

function fromBase64Utf8(b64: string): string {
  const binary = atob(b64.replace(/\s+/g, ''));
  const bytes = Uint8Array.from(binary, (c) => c.charCodeAt(0));
  return new TextDecoder().decode(bytes);
}

/** 一键将手机本地的 マイ推し + お気に入り + 興味なし 同步到 GitHub config/watchlist.json */
export async function pushWatchlistToGitHub(
  cfg: GitHubSyncConfig,
  prefs: UserPreferences
): Promise<string> {
  if (!cfg.token.trim() || !cfg.repo.includes('/')) {
    throw new Error('GitHubトークンまたはリポジトリ名が未設定です');
  }

  const endpoint = `https://api.github.com/repos/${cfg.repo.trim()}/contents/config/watchlist.json`;
  const headers: Record<string, string> = {
    Accept: 'application/vnd.github+json',
    Authorization: `Bearer ${cfg.token.trim()}`,
    'Content-Type': 'application/json',
  };

  const contentText = buildWatchlistJson(prefs) + '\n';
  for (let attempt = 0; attempt < 2; attempt++) {
    let sha: string | undefined;
    const getResp = await fetch(endpoint, { headers, cache: 'no-cache' });
    if (getResp.ok) {
      const meta = (await getResp.json()) as { sha?: string };
      sha = meta.sha;
    } else if (getResp.status !== 404) {
      throw new Error(`読み込み失敗 (HTTP ${getResp.status})。トークン権限をご確認ください`);
    }

    const putResp = await fetch(endpoint, {
      method: 'PUT',
      headers,
      body: JSON.stringify({
        message: 'chore: sync watchlist from iPhone PWA [skip ci]',
        content: toBase64Utf8(contentText),
        ...(sha ? { sha } : {}),
      }),
    });

    if (putResp.ok) {
      return new Date().toISOString();
    }
    // 409 Conflict 表示并发更新导致 sha 过期，自动重拉重试一次
    if (putResp.status === 409 && attempt === 0) {
      continue;
    }
    throw new Error(
      `同期失敗 (HTTP ${putResp.status})。トークンに Contents: Read and write 権限が必要です`
    );
  }
  return new Date().toISOString();
}

/** 从 GitHub config/watchlist.json 拉取并恢复个人设置（换新手机一键恢复） */
export async function pullWatchlistFromGitHub(cfg: GitHubSyncConfig): Promise<UserPreferences> {
  if (!cfg.repo.includes('/')) {
    throw new Error('リポジトリ名が正しくありません');
  }

  const endpoint = `https://api.github.com/repos/${cfg.repo.trim()}/contents/config/watchlist.json`;
  const headers: Record<string, string> = {
    Accept: 'application/vnd.github+json',
  };
  if (cfg.token.trim()) {
    headers.Authorization = `Bearer ${cfg.token.trim()}`;
  }

  const resp = await fetch(endpoint, { headers, cache: 'no-cache' });
  if (!resp.ok) {
    throw new Error(`取得失敗 (HTTP ${resp.status})`);
  }
  const data = (await resp.json()) as { content?: string };
  if (!data.content) {
    throw new Error('ファイル内容が空です');
  }
  const parsed = JSON.parse(fromBase64Utf8(data.content)) as {
    keywords?: string[];
    favorite_event_ids?: string[];
    ignored_event_ids?: string[];
    ignored_title_keys?: string[];
    ignored_keywords?: string[];
    seen_event_ids?: string[];
    forced_new_event_ids?: string[];
    remind_before_hours?: number[];
  };

  return {
    keywords: Array.isArray(parsed.keywords) ? parsed.keywords.map(String) : [],
    regions: [],
    prefectures: [],
    favorites: Array.isArray(parsed.favorite_event_ids) ? parsed.favorite_event_ids.map(String) : [],
    remindBeforeHours:
      Array.isArray(parsed.remind_before_hours) && parsed.remind_before_hours.length > 0
        ? parsed.remind_before_hours
        : [24, 2],
    ignoredEventIds: Array.isArray(parsed.ignored_event_ids) ? parsed.ignored_event_ids.map(String) : [],
    ignoredTitleKeys: Array.isArray(parsed.ignored_title_keys) ? parsed.ignored_title_keys.map(String) : [],
    ignoredKeywords: Array.isArray(parsed.ignored_keywords) ? parsed.ignored_keywords.map(String) : [],
    seenEventIds: Array.isArray(parsed.seen_event_ids) ? parsed.seen_event_ids.map(String) : [],
    forcedNewEventIds: Array.isArray(parsed.forced_new_event_ids) ? parsed.forced_new_event_ids.map(String) : [],
    seenUpdateAt: {},
    favoriteSnapshots: {},
  };
}
