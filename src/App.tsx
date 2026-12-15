import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  Calendar,
  EyeOff,
  Flame,
  RefreshCw,
  Search,
  SlidersHorizontal,
  Sparkles,
  WifiOff,
  X,
} from 'lucide-react';
import {
  normalizeCategory,
  type AnimeEvent,
  type EventCategory,
  type EventsPayload,
  type FavoriteSnapshot,
  type SortMode,
  type UserPreferences,
} from './types';
import {
  compareEvents,
  formatJstUpdated,
  getPrimaryStageInfo,
  parseMs,
} from './utils/time';
import {
  decodeBackupCode,
  loadPreferences,
  savePreferences,
} from './utils/storage';
import {
  loadGitHubSyncConfig,
  pushWatchlistToGitHub,
  saveGitHubSyncConfig,
  type GitHubSyncConfig,
} from './utils/githubSync';
import {
  getEventIgnoreReason,
  getTitleFingerprint,
  matchEventWithOshi,
  matchEventWithSearch,
  type IgnoreReason,
  type OshiMatchResult,
} from './utils/fuzzy';
import { EventCard } from './components/EventCard';
import { FilterSheet } from './components/FilterSheet';
import { IgnoreSheet } from './components/IgnoreSheet';
import { OshiView } from './components/OshiView';
import { CalendarView, type CalendarTrackedItem } from './components/CalendarModal';

type TabKey = 'events' | 'oshi' | 'calendar';

const SORT_OPTIONS: { value: SortMode; label: string }[] = [
  { value: 'start_asc', label: '受付開始が近い順' },
  { value: 'end_asc', label: '受付締切が近い順' },
  { value: 'date_asc', label: '開催日順' },
];

export const App: React.FC = () => {
  const [activeTab, setActiveTab] = useState<TabKey>('events');
  const [payload, setPayload] = useState<EventsPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [isOffline, setIsOffline] = useState(!navigator.onLine);
  const [nowMs, setNowMs] = useState(() => Date.now());

  // 筛选与排序状态
  const [searchQuery, setSearchQuery] = useState('');
  const [sortMode, setSortMode] = useState<SortMode>('start_asc');
  const [selectedCategories, setSelectedCategories] = useState<EventCategory[]>([]);
  const [selectedPrefectures, setSelectedPrefectures] = useState<string[]>([]);
  const [onlyOpenOrSoon, setOnlyOpenOrSoon] = useState(false);
  const [onlyOshi, setOnlyOshi] = useState(false);
  const [onlyNew, setOnlyNew] = useState(false);
  const [showIgnoredOnly, setShowIgnoredOnly] = useState(false);
  // 展开 NEW/更新 或点击爱心「お気に入り」时，冻结该卡片当前页的排序层级防跳动；刷新或切换筛选/排序后重排
  const [sessionFrozenTiers, setSessionFrozenTiers] = useState<Record<string, number>>({});
  const [filterOpen, setFilterOpen] = useState(false);
  const [ignoreTarget, setIgnoreTarget] = useState<AnimeEvent | null>(null);

  // 本地用户关注、收藏、興味なし与 GitHub 直连同步配置
  const [prefs, setPrefs] = useState<UserPreferences>(() => loadPreferences());
  const [syncCfg, setSyncCfg] = useState<GitHubSyncConfig>(() => loadGitHubSyncConfig());
  const syncCfgRef = useRef<GitHubSyncConfig>(syncCfg);
  syncCfgRef.current = syncCfg;
  const [autoSyncing, setAutoSyncing] = useState(false);
  const autoSyncTimerRef = useRef<number | null>(null);
  const [toast, setToast] = useState<string | null>(null);

  const showToast = (msg: string) => {
    setToast(msg);
  };

  useEffect(() => {
    if (!toast) return;
    const id = setTimeout(() => setToast(null), 2800);
    return () => clearTimeout(id);
  }, [toast]);

  // 监听网络状态
  useEffect(() => {
    const onOnline = () => setIsOffline(false);
    const onOffline = () => setIsOffline(true);
    window.addEventListener('online', onOnline);
    window.addEventListener('offline', onOffline);
    return () => {
      window.removeEventListener('online', onOnline);
      window.removeEventListener('offline', onOffline);
    };
  }, []);

  // 每秒更新倒计时
  useEffect(() => {
    const timer = setInterval(() => setNowMs(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);

  // 检查 URL Hash 备份恢复（#config=...）
  useEffect(() => {
    const hash = window.location.hash;
    if (hash.startsWith('#config=')) {
      const code = decodeURIComponent(hash.slice('#config='.length));
      const restored = decodeBackupCode(code);
      if (restored) {
        setPrefs(restored);
        savePreferences(restored);
        showToast('復元リンクから設定を読み込みました');
        window.history.replaceState(null, '', window.location.pathname + window.location.search);
      }
    }
  }, []);

  // 加载 events.json
  const fetchEvents = async (showNotice = false) => {
    setLoading(true);
    try {
      const resp = await fetch('./data/events.json', { cache: 'no-cache' });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const data = (await resp.json()) as EventsPayload;
      setPayload(data);
      setSessionFrozenTiers({});
      if (showNotice) showToast('最新データに更新しました（興味なし項目は自動スキップ）');
    } catch {
      if (showNotice) showToast('オフラインまたはデータ取得に失敗しました');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchEvents(false);
  }, []);

  const updateSyncCfg = (next: GitHubSyncConfig) => {
    setSyncCfg(next);
    saveGitHubSyncConfig(next);
  };

  const updatePrefs = (next: UserPreferences) => {
    setPrefs(next);
    savePreferences(next);

    // 若本机已配置 GitHub Token 且开启自动同步，1.5 秒防抖后读取最新 syncCfgRef 自动同步到云端
    const latestCfg = syncCfgRef.current;
    if (latestCfg.token.trim() && latestCfg.autoSync && navigator.onLine) {
      if (autoSyncTimerRef.current) window.clearTimeout(autoSyncTimerRef.current);
      autoSyncTimerRef.current = window.setTimeout(async () => {
        const currentCfg = syncCfgRef.current;
        if (!currentCfg.token.trim() || !currentCfg.autoSync) return;
        setAutoSyncing(true);
        try {
          const ts = await pushWatchlistToGitHub(currentCfg, next);
          updateSyncCfg({ ...syncCfgRef.current, lastSyncedAt: ts });
        } catch {
          // 静默失败，用户可在「マイ推し」手动重试
        } finally {
          setAutoSyncing(false);
        }
      }, 1500);
    }
  };

  const toggleFavorite = (eventId: string) => {
    // 点爱心「お気に入り」时冻结当前页排序层级，避免卡片立刻跳到列表顶部打断浏览
    const targetEv = (payload?.events ?? []).find((e) => e.id === eventId);
    if (targetEv) {
      const curTier = newEventSet.has(eventId) || updatedEventSet.has(eventId)
        ? 0
        : prefs.favorites.includes(eventId)
          ? 1
          : (oshiMatchMap.get(eventId)?.keywords.length ?? 0) > 0
            ? 2
            : 3;
      setSessionFrozenTiers((prev) => (eventId in prev ? prev : { ...prev, [eventId]: curTier }));
    }

    const exists = prefs.favorites.includes(eventId);
    const nextFavs = exists
      ? prefs.favorites.filter((id) => id !== eventId)
      : [...prefs.favorites, eventId];
    const nextSnapshots = { ...prefs.favoriteSnapshots };
    if (!exists) {
      const target = (payload?.events ?? []).find((e) => e.id === eventId);
      if (target) {
        nextSnapshots[eventId] = {
          id: target.id,
          title: target.title,
          category: target.category,
          event_date: target.event_date,
          event_end_date: target.event_end_date || target.event_date,
          prefecture: target.prefecture,
          venue: target.venue,
          url: target.url,
          cast: target.cast,
          attendance: nextSnapshots[eventId]?.attendance || 'planned',
          memo: nextSnapshots[eventId]?.memo || '',
        };
      }
    } else {
      delete nextSnapshots[eventId];
    }
    updatePrefs({ ...prefs, favorites: nextFavs, favoriteSnapshots: nextSnapshots });
    showToast(exists ? 'お気に入りから解除しました' : 'お気に入りに追加しました（通知・カレンダー・振り返り対象）');
  };

  // 更新回顾状态或一句话感想メモ（纯本地保存，无需触发云端 watchlist 同步）
  const handleUpdateSnapshot = (eventId: string, patch: Partial<FavoriteSnapshot>) => {
    const cur = prefs.favoriteSnapshots[eventId];
    if (!cur) return;
    const next: UserPreferences = {
      ...prefs,
      favoriteSnapshots: {
        ...prefs.favoriteSnapshots,
        [eventId]: { ...cur, ...patch },
      },
    };
    setPrefs(next);
    savePreferences(next);
  };

  const handleRemovePastFavorite = (eventId: string) => {
    const nextSnapshots = { ...prefs.favoriteSnapshots };
    delete nextSnapshots[eventId];
    updatePrefs({
      ...prefs,
      favorites: prefs.favorites.filter((id) => id !== eventId),
      favoriteSnapshots: nextSnapshots,
    });
    showToast('振り返り履歴から削除しました');
  };

  // 展开详情后自动消掉 NEW / 更新 标志，但本次浏览保持原位不跳动（刷新或切换筛选/排序后重排）
  const handleMarkSeen = (eventId: string) => {
    const nextSeen = prefs.seenEventIds.includes(eventId)
      ? prefs.seenEventIds
      : [...prefs.seenEventIds, eventId];
    const nextForced = prefs.forcedNewEventIds.filter((id) => id !== eventId);
    const targetEv = (payload?.events ?? []).find((e) => e.id === eventId);
    const nextSeenUpdateAt = { ...prefs.seenUpdateAt };
    if (targetEv?.last_meaningful_update_at) {
      nextSeenUpdateAt[eventId] = targetEv.last_meaningful_update_at;
    }
    const next: UserPreferences = {
      ...prefs,
      seenEventIds: nextSeen,
      forcedNewEventIds: nextForced,
      seenUpdateAt: nextSeenUpdateAt,
    };
    updatePrefs(next);
    setSessionFrozenTiers((prev) => (eventId in prev ? prev : { ...prev, [eventId]: 0 }));
  };

  // 用户手动重新标回 NEW
  const handleRestoreNew = (eventId: string) => {
    const nextForced = prefs.forcedNewEventIds.includes(eventId)
      ? prefs.forcedNewEventIds
      : [...prefs.forcedNewEventIds, eventId];
    const nextSeen = prefs.seenEventIds.filter((id) => id !== eventId);
    const next: UserPreferences = {
      ...prefs,
      seenEventIds: nextSeen,
      forcedNewEventIds: nextForced,
    };
    updatePrefs(next);
    showToast('「NEW」マークを付け直しました');
  };

  // 一键清除当前所有 NEW 标志（仅在 NEWのみ 专属视图中触发，防误触）
  const handleClearAllNew = () => {
    const count = newEventSet.size;
    if (count === 0) return;
    const mergedSeen = Array.from(new Set([...prefs.seenEventIds, ...Array.from(newEventSet)]));
    const next: UserPreferences = {
      ...prefs,
      seenEventIds: mergedSeen,
      forcedNewEventIds: [],
    };
    updatePrefs(next);
    setSessionFrozenTiers({});
    setOnlyNew(false);
    showToast(`${count}件のNEWをすべて既読にしました`);
  };

  // 切换排序或筛选条件时清除本次会话原位冻结，让已读/已收藏卡片自然重排到位
  useEffect(() => {
    setSessionFrozenTiers({});
  }, [
    sortMode,
    selectedCategories,
    selectedPrefectures,
    onlyOpenOrSoon,
    onlyOshi,
    onlyNew,
    showIgnoredOnly,
  ]);

  // 单场屏蔽：最高优先级，自动移出收藏、消掉 NEW，归入「興味なし」分类区
  const handleIgnoreSingle = (ev: AnimeEvent) => {
    const fp = getTitleFingerprint(ev.title);
    const nextIds = prefs.ignoredEventIds.includes(ev.id)
      ? prefs.ignoredEventIds
      : [...prefs.ignoredEventIds, ev.id];
    const nextTitles =
      fp && !prefs.ignoredTitleKeys.includes(fp)
        ? [...prefs.ignoredTitleKeys, fp]
        : prefs.ignoredTitleKeys;
    const nextSnapshots = { ...prefs.favoriteSnapshots };
    delete nextSnapshots[ev.id];
    const nextSeen = prefs.seenEventIds.includes(ev.id)
      ? prefs.seenEventIds
      : [...prefs.seenEventIds, ev.id];
    updatePrefs({
      ...prefs,
      favorites: prefs.favorites.filter((id) => id !== ev.id),
      favoriteSnapshots: nextSnapshots,
      seenEventIds: nextSeen,
      forcedNewEventIds: prefs.forcedNewEventIds.filter((id) => id !== ev.id),
      ignoredEventIds: nextIds,
      ignoredTitleKeys: nextTitles,
    });
    showToast('「興味なし」エリアへ移動しました（お気に入り・カレンダー・通知からも除外）');
  };

  // 按关键词批量屏蔽
  const handleIgnoreKeyword = (kw: string) => {
    const clean = kw.trim();
    if (!clean) return;
    if (prefs.ignoredKeywords.includes(clean)) {
      showToast(`「${clean}」は既に非表示ワードに登録済みです`);
      return;
    }
    updatePrefs({
      ...prefs,
      ignoredKeywords: [...prefs.ignoredKeywords, clean],
    });
    showToast(`「${clean}」を含むイベントをすべて興味なしに設定しました`);
  };

  // 解除屏蔽关键词
  const handleRemoveIgnoreKeyword = (kw: string) => {
    updatePrefs({
      ...prefs,
      ignoredKeywords: prefs.ignoredKeywords.filter((k) => k !== kw),
    });
    showToast(`非表示ワード「${kw}」を解除しました`);
  };

  // 从「興味なし」专属区域还原
  const handleRestoreEvent = (ev: AnimeEvent, reason: IgnoreReason) => {
    if (reason.type === 'keyword') {
      handleRemoveIgnoreKeyword(reason.value);
      return;
    }
    const fp = getTitleFingerprint(ev.title);
    updatePrefs({
      ...prefs,
      ignoredEventIds: prefs.ignoredEventIds.filter((id) => id !== ev.id),
      ignoredTitleKeys: prefs.ignoredTitleKeys.filter((t) => t !== fp),
    });
    showToast('イベント一覧に戻しました');
  };

  // 当前 JST 日期（YYYY-MM-DD）：举办日已过的普通/不感兴趣活动自动过滤清理
  const todayJstYmd = useMemo(() => {
    const d = new Date(nowMs + 9 * 3600 * 1000);
    const y = d.getUTCFullYear();
    const m = String(d.getUTCMonth() + 1).padStart(2, '0');
    const day = String(d.getUTCDate()).padStart(2, '0');
    return `${y}-${m}-${day}`;
  }, [Math.floor(nowMs / 60000)]);

  // 过期活动删除只限于没有 NEW 的活动：仍带 NEW（或本次刚点开正在阅读）的过期活动继续保留，看过取消 NEW 后才自动移除
  const allEvents: AnimeEvent[] = useMemo(() => {
    const raw = payload?.events ?? [];
    const WINDOW_MS = 48 * 3600 * 1000;
    const seenSet = new Set(prefs.seenEventIds);
    const forcedSet = new Set(prefs.forcedNewEventIds);

    return raw
      .map((ev) => ({ ...ev, category: normalizeCategory(ev.category) }))
      .filter((ev) => {
        const endYmd = ev.event_end_date || ev.event_date || '9999-12-31';
        if (endYmd >= todayJstYmd) return true;
        // 已过期：若正在本次会话中展开阅读（已原位冻结），先保留避免点开瞬间消失
        if (ev.id in sessionFrozenTiers) return true;
        // 若已被标为興味なし，不再作为 NEW 保留
        if (getEventIgnoreReason(ev, prefs)) return false;
        // 手动标回 NEW，或 48 小时内入库且尚未看过 -> 保留，等看过取消 NEW 后再过期删除
        if (forcedSet.has(ev.id)) return true;
        if (seenSet.has(ev.id)) return false;
        const firstMs = parseMs(ev.first_seen_at || ev.updated_at);
        return firstMs !== null && nowMs - firstMs <= WINDOW_MS;
      });
  }, [payload, todayJstYmd, prefs, sessionFrozenTiers, Math.floor(nowMs / 60000)]);

  // 自动将已收藏活动的最新信息同步保存到本地 favoriteSnapshots（保障过期后永久可回顾）
  useEffect(() => {
    if (!payload?.events?.length || prefs.favorites.length === 0) return;
    let changed = false;
    const nextSnapshots = { ...prefs.favoriteSnapshots };
    for (const ev of payload.events) {
      if (!prefs.favorites.includes(ev.id)) continue;
      const existing = nextSnapshots[ev.id];
      if (!existing || existing.title !== ev.title || existing.venue !== ev.venue) {
        nextSnapshots[ev.id] = {
          id: ev.id,
          title: ev.title,
          category: ev.category,
          event_date: ev.event_date,
          event_end_date: ev.event_end_date || ev.event_date,
          prefecture: ev.prefecture,
          venue: ev.venue,
          url: ev.url,
          cast: ev.cast,
          attendance: existing?.attendance || 'planned',
          memo: existing?.memo || '',
        };
        changed = true;
      }
    }
    if (changed) {
      const next = { ...prefs, favoriteSnapshots: nextSnapshots };
      setPrefs(next);
      savePreferences(next);
    }
  }, [payload, prefs.favorites]);

  // 1) 最高优先级：先计算每个活动的「興味なし」状态
  const ignoreReasonMap = useMemo(() => {
    const map = new Map<string, IgnoreReason | null>();
    for (const ev of allEvents) {
      map.set(ev.id, getEventIgnoreReason(ev, prefs));
    }
    return map;
  }, [allEvents, prefs]);

  // 2) 计算每条活动的 NEW 状态（最近 48 小时入库且未读，或用户手动「NEWに戻す」）
  const newEventSet = useMemo(() => {
    const set = new Set<string>();
    const WINDOW_MS = 48 * 3600 * 1000;
    const seenSet = new Set(prefs.seenEventIds);
    const forcedSet = new Set(prefs.forcedNewEventIds);
    for (const ev of allEvents) {
      if (ignoreReasonMap.get(ev.id)) continue;
      if (forcedSet.has(ev.id)) {
        set.add(ev.id);
        continue;
      }
      if (seenSet.has(ev.id)) continue;
      const firstMs = parseMs(ev.first_seen_at || ev.updated_at);
      if (firstMs !== null && nowMs - firstMs <= WINDOW_MS) {
        set.add(ev.id);
      }
    }
    return set;
  }, [allEvents, ignoreReasonMap, prefs.seenEventIds, prefs.forcedNewEventIds, Math.floor(nowMs / 60000)]);

  // 3) 仅对非「興味なし」的活动计算マイ推し匹配
  const oshiMatchMap = useMemo(() => {
    const map = new Map<string, OshiMatchResult>();
    for (const ev of allEvents) {
      if (ignoreReasonMap.get(ev.id)) {
        map.set(ev.id, { keywords: [], sources: [] });
      } else {
        map.set(ev.id, matchEventWithOshi(ev, prefs.keywords));
      }
    }
    return map;
  }, [allEvents, prefs.keywords, ignoreReasonMap]);

  // 4) 仅对「お気に入り」或「マイ推し」的活动计算 48h 内未读的实质「更新」状态
  const updatedEventSet = useMemo(() => {
    const set = new Set<string>();
    const WINDOW_MS = 48 * 3600 * 1000;
    for (const ev of allEvents) {
      if (ignoreReasonMap.get(ev.id)) continue;
      if (newEventSet.has(ev.id)) continue;
      const isFav = prefs.favorites.includes(ev.id);
      const isOshi = (oshiMatchMap.get(ev.id)?.keywords.length ?? 0) > 0;
      if (!isFav && !isOshi) continue;
      const updIso = ev.last_meaningful_update_at;
      if (!updIso) continue;
      const seenIso = prefs.seenUpdateAt[ev.id] || '';
      if (seenIso >= updIso) continue;
      const updMs = parseMs(updIso);
      if (updMs !== null && nowMs - updMs <= WINDOW_MS) {
        set.add(ev.id);
      }
    }
    return set;
  }, [allEvents, ignoreReasonMap, newEventSet, prefs.favorites, prefs.seenUpdateAt, oshiMatchMap, Math.floor(nowMs / 60000)]);

  const ignoredTotalCount = useMemo(() => {
    let count = 0;
    for (const reason of ignoreReasonMap.values()) {
      if (reason) count++;
    }
    return count;
  }, [ignoreReasonMap]);

  // 即将举办的收藏列表（严格排除興味なし）
  const favoriteEvents = useMemo(
    () => allEvents.filter((ev) => !ignoreReasonMap.get(ev.id) && prefs.favorites.includes(ev.id)),
    [allEvents, prefs.favorites, ignoreReasonMap]
  );

  // 已过举办日的永久喜欢回顾列表（按举办日倒序）
  const pastFavoriteSnapshots = useMemo(() => {
    return Object.values(prefs.favoriteSnapshots)
      .filter((snap) => (snap.event_end_date || snap.event_date) < todayJstYmd)
      .sort((a, b) => b.event_date.localeCompare(a.event_date));
  }, [prefs.favoriteSnapshots, todayJstYmd]);

  // 月历数据源：仅收集「お気に入り」或「マイ推し」，且严格排除「興味なし」
  const calendarTrackedItems = useMemo<CalendarTrackedItem[]>(() => {
    const items: CalendarTrackedItem[] = [];
    for (const ev of allEvents) {
      if (ignoreReasonMap.get(ev.id)) continue;
      const isFavorite = prefs.favorites.includes(ev.id);
      const oshiKeywords = oshiMatchMap.get(ev.id)?.keywords ?? [];
      if (isFavorite || oshiKeywords.length > 0) {
        items.push({ event: ev, isFavorite, oshiKeywords });
      }
    }
    return items;
  }, [allEvents, ignoreReasonMap, prefs.favorites, oshiMatchMap]);

  const filteredEvents = useMemo(() => {
    const list = allEvents.filter((ev) => {
      const ignored = ignoreReasonMap.get(ev.id);
      if (showIgnoredOnly) {
        if (!ignored) return false;
      } else {
        if (ignored) return false;
      }

      if (selectedCategories.length > 0 && !selectedCategories.includes(ev.category)) {
        return false;
      }
      if (selectedPrefectures.length > 0 && !selectedPrefectures.includes(ev.prefecture)) {
        return false;
      }
      if (onlyOshi && !showIgnoredOnly) {
        const matched = oshiMatchMap.get(ev.id)?.keywords ?? [];
        const isFav = prefs.favorites.includes(ev.id);
        if (matched.length === 0 && !isFav) return false;
      }
      if (onlyNew && !showIgnoredOnly) {
        if (!newEventSet.has(ev.id) && sessionFrozenTiers[ev.id] !== 0) return false;
      }
      if (onlyOpenOrSoon && !showIgnoredOnly) {
        const status = getPrimaryStageInfo(ev, nowMs).status;
        if (status !== 'open' && status !== 'upcoming_soon' && status !== 'closing_soon') {
          return false;
        }
      }
      if (searchQuery.trim() && !matchEventWithSearch(ev, searchQuery)) {
        return false;
      }
      return true;
    });

    // 四层置顶：0 = NEW / お気に入り・推しの更新 > 1 = お気に入り（喜欢） > 2 = マイ推し（关键词） > 3 = 普通活动
    // 若当前浏览会话中已冻结该卡片位置（展开 NEW/更新 或点击爱心），则严格保持冻结层级不跳动
    const getSortTier = (ev: AnimeEvent): number => {
      if (ev.id in sessionFrozenTiers) return sessionFrozenTiers[ev.id];
      if (newEventSet.has(ev.id) || updatedEventSet.has(ev.id)) return 0;
      if (prefs.favorites.includes(ev.id)) return 1;
      if ((oshiMatchMap.get(ev.id)?.keywords.length ?? 0) > 0) return 2;
      return 3;
    };

    return [...list].sort((a, b) =>
      compareEvents(
        a,
        b,
        sortMode,
        nowMs,
        getSortTier(a),
        getSortTier(b),
        !showIgnoredOnly
      )
    );
  }, [
    allEvents,
    ignoreReasonMap,
    showIgnoredOnly,
    searchQuery,
    selectedCategories,
    selectedPrefectures,
    onlyOpenOrSoon,
    onlyOshi,
    onlyNew,
    newEventSet,
    updatedEventSet,
    sessionFrozenTiers,
    sortMode,
    nowMs,
    oshiMatchMap,
    prefs.favorites,
  ]);

  const activeFilterCount =
    selectedCategories.length +
    selectedPrefectures.length +
    (onlyOpenOrSoon ? 1 : 0);

  const resetFilters = () => {
    setSelectedCategories([]);
    setSelectedPrefectures([]);
    setOnlyOpenOrSoon(false);
    setOnlyOshi(false);
    setOnlyNew(false);
    setShowIgnoredOnly(false);
    setSearchQuery('');
  };

  const toggleCategory = (cat: EventCategory) => {
    setSelectedCategories((prev) =>
      prev.includes(cat) ? prev.filter((c) => c !== cat) : [...prev, cat]
    );
  };

  const togglePrefecture = (pref: string) => {
    setSelectedPrefectures((prev) =>
      prev.includes(pref) ? prev.filter((p) => p !== pref) : [...prev, pref]
    );
  };

  const toggleRegionAll = (regionPrefs: string[]) => {
    const allSelected = regionPrefs.every((p) => selectedPrefectures.includes(p));
    if (allSelected) {
      setSelectedPrefectures((prev) => prev.filter((p) => !regionPrefs.includes(p)));
    } else {
      setSelectedPrefectures((prev) => Array.from(new Set([...prev, ...regionPrefs])));
    }
  };

  return (
    <div className="app-shell">
      <header className="top-bar">
        <div className="top-bar__row">
          <div className="brand">
            <span className="brand__logo">アニイベ</span>
            <span className="brand__sub">日本アニメ・声優チケット追跡</span>
          </div>
          <button
            type="button"
            className="icon-btn"
            onClick={() => fetchEvents(true)}
            aria-label="最新情報に更新"
          >
            <RefreshCw size={18} className={loading ? 'spin' : ''} />
          </button>
        </div>

        {isOffline && (
          <div className="offline-banner">
            <WifiOff size={14} />
            <span>オフライン表示中（前回保存済みのデータを表示しています）</span>
          </div>
        )}

        {activeTab === 'events' && (
          <div className="controls-area">
            <div className="search-row">
              <div className="search-box">
                <Search size={16} className="search-box__icon" />
                <input
                  type="search"
                  className="search-box__input"
                  placeholder="作品・声優・出演者・会場（あいまい検索対応）"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                />
                {searchQuery && (
                  <button
                    type="button"
                    className="search-box__clear"
                    onClick={() => setSearchQuery('')}
                    aria-label="検索をクリア"
                  >
                    <X size={14} />
                  </button>
                )}
              </div>

              <button
                type="button"
                className={`filter-trigger ${activeFilterCount > 0 ? 'filter-trigger--active' : ''}`}
                onClick={() => setFilterOpen(true)}
                aria-label="絞り込み"
              >
                <SlidersHorizontal size={17} />
                <span>絞込</span>
                {activeFilterCount > 0 && (
                  <span className="filter-badge">{activeFilterCount}</span>
                )}
              </button>
            </div>

            <div className="sort-strip">
              {SORT_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  className={`sort-pill ${
                    !showIgnoredOnly && sortMode === opt.value ? 'sort-pill--active' : ''
                  }`}
                  onClick={() => {
                    setShowIgnoredOnly(false);
                    setSortMode(opt.value);
                  }}
                >
                  {opt.label}
                </button>
              ))}
              {newEventSet.size > 0 && (
                <button
                  type="button"
                  className={`sort-pill ${onlyNew && !showIgnoredOnly ? 'sort-pill--new' : ''}`}
                  onClick={() => {
                    setShowIgnoredOnly(false);
                    setOnlyNew((v) => !v);
                  }}
                >
                  <span>NEWのみ ({newEventSet.size})</span>
                </button>
              )}
              {(prefs.keywords.length > 0 || favoriteEvents.length > 0) && (
                <button
                  type="button"
                  className={`sort-pill ${onlyOshi && !showIgnoredOnly ? 'sort-pill--oshi' : ''}`}
                  onClick={() => {
                    setShowIgnoredOnly(false);
                    setOnlyOshi((v) => !v);
                  }}
                >
                  <Sparkles size={12} />
                  <span>推し・お気に入り</span>
                </button>
              )}
              <button
                type="button"
                className={`sort-pill ${showIgnoredOnly ? 'sort-pill--ignored' : ''}`}
                onClick={() => setShowIgnoredOnly((v) => !v)}
              >
                <EyeOff size={12} />
                <span>
                  興味なし{ignoredTotalCount > 0 ? ` (${ignoredTotalCount})` : ''}
                </span>
              </button>
            </div>
          </div>
        )}
      </header>

      <main className="main-content">
        {activeTab === 'events' && (
          <>
            {showIgnoredOnly && (
              <div className="ignored-zone-bar">
                <div className="ignored-zone-bar__head">
                  <span className="ignored-zone-bar__title">
                    <EyeOff size={14} />
                    <span>興味なしエリア（他タブ・通知から完全除外）</span>
                  </span>
                  <button
                    type="button"
                    className="link-reset"
                    onClick={() => setShowIgnoredOnly(false)}
                  >
                    通常一覧へ戻る
                  </button>
                </div>
                {prefs.ignoredKeywords.length > 0 && (
                  <div className="ignored-kw-list">
                    <span className="ignored-kw-label">非表示ワード：</span>
                    {prefs.ignoredKeywords.map((kw) => (
                      <span key={kw} className="ignored-kw-chip">
                        <span>{kw}</span>
                        <button
                          type="button"
                          onClick={() => handleRemoveIgnoreKeyword(kw)}
                          aria-label={`${kw}を解除`}
                        >
                          <X size={12} />
                        </button>
                      </span>
                    ))}
                  </div>
                )}
              </div>
            )}

            {onlyNew && !showIgnoredOnly && (
              <div className="new-zone-bar">
                <div className="new-zone-bar__head">
                  <span className="new-zone-bar__title">
                    <span className="new-zone-bar__dot">NEW</span>
                    <span>新着イベント（{newEventSet.size}件）</span>
                  </span>
                  <div className="new-zone-bar__actions">
                    {newEventSet.size > 0 && (
                      <button
                        type="button"
                        className="btn-clear-all-new"
                        onClick={handleClearAllNew}
                      >
                        すべて既読にする
                      </button>
                    )}
                    <button
                      type="button"
                      className="link-reset"
                      onClick={() => setOnlyNew(false)}
                    >
                      通常一覧へ戻る
                    </button>
                  </div>
                </div>
              </div>
            )}

            <div className="summary-bar">
              <span>
                {showIgnoredOnly ? '非表示中 ' : '全 '}
                <strong>{filteredEvents.length}</strong> 件
                {!showIgnoredOnly && ignoredTotalCount > 0 && (
                  <span className="summary-updated">（興味なし {ignoredTotalCount}件除外）</span>
                )}
                {payload?.generated_at && (
                  <span className="summary-updated">
                    ・更新 {formatJstUpdated(payload.generated_at)}
                  </span>
                )}
              </span>
              {(activeFilterCount > 0 || searchQuery || onlyOshi || onlyNew) && !showIgnoredOnly && (
                <button type="button" className="link-reset" onClick={resetFilters}>
                  条件クリア
                </button>
              )}
            </div>

            {loading && !payload ? (
              <div className="empty-state">イベント情報を読み込み中...</div>
            ) : filteredEvents.length === 0 ? (
              <div className="empty-state">
                {showIgnoredOnly ? (
                  <p>現在「興味なし」に設定されているイベントはありません。</p>
                ) : (
                  <>
                    <p>条件に一致するイベントが見つかりませんでした。</p>
                    <button type="button" className="btn-outline" onClick={resetFilters}>
                      絞り込み条件をリセット
                    </button>
                  </>
                )}
              </div>
            ) : (
              <div className="card-list card-list--compact">
                {filteredEvents.map((ev) => (
                  <EventCard
                    key={ev.id}
                    event={ev}
                    nowMs={nowMs}
                    isFavorite={!showIgnoredOnly && prefs.favorites.includes(ev.id)}
                    isNew={!showIgnoredOnly && newEventSet.has(ev.id)}
                    isUpdated={!showIgnoredOnly && updatedEventSet.has(ev.id)}
                    oshiMatch={oshiMatchMap.get(ev.id) ?? { keywords: [], sources: [] }}
                    ignoreReason={showIgnoredOnly ? ignoreReasonMap.get(ev.id) : null}
                    onToggleFavorite={toggleFavorite}
                    onTagClick={(tag) => {
                      setShowIgnoredOnly(false);
                      setSearchQuery(tag);
                    }}
                    onMarkSeen={showIgnoredOnly ? undefined : handleMarkSeen}
                    onRestoreNew={showIgnoredOnly ? undefined : handleRestoreNew}
                    onRequestIgnore={showIgnoredOnly ? undefined : (target) => setIgnoreTarget(target)}
                    onRestoreEvent={showIgnoredOnly ? handleRestoreEvent : undefined}
                    onNotify={showToast}
                  />
                ))}
              </div>
            )}
          </>
        )}

        {activeTab === 'oshi' && (
          <OshiView
            prefs={prefs}
            allEvents={allEvents}
            upcomingFavorites={favoriteEvents}
            pastFavorites={pastFavoriteSnapshots}
            syncCfg={syncCfg}
            syncing={autoSyncing}
            onChangePrefs={updatePrefs}
            onUpdateSnapshot={handleUpdateSnapshot}
            onRemovePastFavorite={handleRemovePastFavorite}
            onChangeSyncCfg={updateSyncCfg}
            onNotify={showToast}
            onJumpToEvent={(kw) => {
              setShowIgnoredOnly(false);
              setSearchQuery(kw);
              setActiveTab('events');
            }}
          />
        )}

        {activeTab === 'calendar' && (
          <CalendarView
            trackedItems={calendarTrackedItems}
            onNotify={showToast}
          />
        )}
      </main>

      <nav className="bottom-nav" aria-label="メインナビゲーション">
        <button
          type="button"
          className={`nav-item ${activeTab === 'events' ? 'nav-item--active' : ''}`}
          onClick={() => setActiveTab('events')}
        >
          <Flame size={21} />
          <span>イベント</span>
        </button>
        <button
          type="button"
          className={`nav-item ${activeTab === 'oshi' ? 'nav-item--active' : ''}`}
          onClick={() => setActiveTab('oshi')}
        >
          <Sparkles size={21} />
          <span>マイ推し</span>
          {prefs.keywords.length > 0 && (
            <span className="nav-dot">{prefs.keywords.length}</span>
          )}
        </button>
        <button
          type="button"
          className={`nav-item ${activeTab === 'calendar' ? 'nav-item--active' : ''}`}
          onClick={() => setActiveTab('calendar')}
        >
          <Calendar size={21} />
          <span>カレンダー</span>
          {calendarTrackedItems.length > 0 && (
            <span className="nav-dot">{calendarTrackedItems.length}</span>
          )}
        </button>
      </nav>

      <FilterSheet
        open={filterOpen}
        selectedCategories={selectedCategories}
        selectedPrefectures={selectedPrefectures}
        onlyOpenOrSoon={onlyOpenOrSoon}
        onToggleCategory={toggleCategory}
        onTogglePrefecture={togglePrefecture}
        onToggleRegionAll={toggleRegionAll}
        onToggleOnlyOpenOrSoon={() => setOnlyOpenOrSoon((v) => !v)}
        onReset={resetFilters}
        onClose={() => setFilterOpen(false)}
        resultCount={filteredEvents.length}
        hasOtherEvents={allEvents.some((e) => e.category === 'other')}
      />

      <IgnoreSheet
        event={ignoreTarget}
        onClose={() => setIgnoreTarget(null)}
        onIgnoreSingle={handleIgnoreSingle}
        onIgnoreKeyword={handleIgnoreKeyword}
      />

      {toast && (
        <div className="toast" role="status">
          {toast}
        </div>
      )}
    </div>
  );
};

export default App;
