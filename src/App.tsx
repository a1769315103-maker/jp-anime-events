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
import type {
  AnimeEvent,
  EventCategory,
  EventsPayload,
  SortMode,
  UserPreferences,
} from './types';
import {
  compareEvents,
  formatJstUpdated,
  getPrimaryStageInfo,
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
  const [showIgnoredOnly, setShowIgnoredOnly] = useState(false);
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
    const exists = prefs.favorites.includes(eventId);
    const nextFavs = exists
      ? prefs.favorites.filter((id) => id !== eventId)
      : [...prefs.favorites, eventId];
    updatePrefs({ ...prefs, favorites: nextFavs });
    showToast(exists ? 'お気に入りから解除しました' : 'お気に入りに追加しました（通知・カレンダー対象）');
  };

  // 单场屏蔽：最高优先级，同时从收藏中移出，确保所有地方都不再收集
  const handleIgnoreSingle = (ev: AnimeEvent) => {
    const fp = getTitleFingerprint(ev.title);
    const nextIds = prefs.ignoredEventIds.includes(ev.id)
      ? prefs.ignoredEventIds
      : [...prefs.ignoredEventIds, ev.id];
    const nextTitles =
      fp && !prefs.ignoredTitleKeys.includes(fp)
        ? [...prefs.ignoredTitleKeys, fp]
        : prefs.ignoredTitleKeys;
    updatePrefs({
      ...prefs,
      favorites: prefs.favorites.filter((id) => id !== ev.id),
      ignoredEventIds: nextIds,
      ignoredTitleKeys: nextTitles,
    });
    showToast('「興味なし」へ移動しました（お気に入り・カレンダー・通知からも除外）');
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

  const allEvents: AnimeEvent[] = payload?.events ?? [];

  // 1) 最高优先级：先计算每个活动的「興味なし」状态
  const ignoreReasonMap = useMemo(() => {
    const map = new Map<string, IgnoreReason | null>();
    for (const ev of allEvents) {
      map.set(ev.id, getEventIgnoreReason(ev, prefs));
    }
    return map;
  }, [allEvents, prefs]);

  // 2) 仅对非「興味なし」的活动计算マイ推し匹配（只要不感兴趣，其他地方都不收集）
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

  const ignoredTotalCount = useMemo(() => {
    let count = 0;
    for (const reason of ignoreReasonMap.values()) {
      if (reason) count++;
    }
    return count;
  }, [ignoreReasonMap]);

  // 收藏列表严格排除「興味なし」
  const favoriteEvents = useMemo(
    () => allEvents.filter((ev) => !ignoreReasonMap.get(ev.id) && prefs.favorites.includes(ev.id)),
    [allEvents, prefs.favorites, ignoreReasonMap]
  );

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

    return [...list].sort((a, b) =>
      compareEvents(
        a,
        b,
        sortMode,
        nowMs,
        (oshiMatchMap.get(a.id)?.keywords.length ?? 0) > 0 || prefs.favorites.includes(a.id),
        (oshiMatchMap.get(b.id)?.keywords.length ?? 0) > 0 || prefs.favorites.includes(b.id),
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
              {(activeFilterCount > 0 || searchQuery || onlyOshi) && !showIgnoredOnly && (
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
                    oshiMatch={oshiMatchMap.get(ev.id) ?? { keywords: [], sources: [] }}
                    ignoreReason={showIgnoredOnly ? ignoreReasonMap.get(ev.id) : null}
                    onToggleFavorite={toggleFavorite}
                    onTagClick={(tag) => {
                      setShowIgnoredOnly(false);
                      setSearchQuery(tag);
                    }}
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
            favoriteEvents={favoriteEvents}
            syncCfg={syncCfg}
            syncing={autoSyncing}
            onChangePrefs={updatePrefs}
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
            updatedAtLabel={formatJstUpdated(payload?.generated_at)}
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
