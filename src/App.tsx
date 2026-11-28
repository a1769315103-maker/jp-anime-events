import React, { useEffect, useMemo, useState } from 'react';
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
import { CalendarView } from './components/CalendarModal';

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

  // 本地用户关注、收藏与興味なし配置
  const [prefs, setPrefs] = useState<UserPreferences>(() => loadPreferences());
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

  const updatePrefs = (next: UserPreferences) => {
    setPrefs(next);
    savePreferences(next);
  };

  const toggleFavorite = (eventId: string) => {
    const exists = prefs.favorites.includes(eventId);
    const nextFavs = exists
      ? prefs.favorites.filter((id) => id !== eventId)
      : [...prefs.favorites, eventId];
    updatePrefs({ ...prefs, favorites: nextFavs });
    showToast(exists ? 'お気に入りから解除しました' : 'お気に入りに追加しました');
  };

  // 单场屏蔽（同时记录 ID 与标准化标题指纹，下次数据更新绝不回流）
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
      ignoredEventIds: nextIds,
      ignoredTitleKeys: nextTitles,
    });
    showToast('「興味なし」へ移動しました（次回更新時もスキップされます）');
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

  // 从「興味なし」专属区域还原单场活动或对应关键词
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

  // 预计算每个活动的マイ推し模糊匹配结果（覆盖标题、参加人员、详情正文）
  const oshiMatchMap = useMemo(() => {
    const map = new Map<string, OshiMatchResult>();
    for (const ev of allEvents) {
      map.set(ev.id, matchEventWithOshi(ev, prefs.keywords));
    }
    return map;
  }, [allEvents, prefs.keywords]);

  // 预计算每个活动的興味なし状态
  const ignoreReasonMap = useMemo(() => {
    const map = new Map<string, IgnoreReason | null>();
    for (const ev of allEvents) {
      map.set(ev.id, getEventIgnoreReason(ev, prefs));
    }
    return map;
  }, [allEvents, prefs]);

  const ignoredTotalCount = useMemo(() => {
    let count = 0;
    for (const reason of ignoreReasonMap.values()) {
      if (reason) count++;
    }
    return count;
  }, [ignoreReasonMap]);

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
        (oshiMatchMap.get(a.id)?.keywords.length ?? 0) > 0,
        (oshiMatchMap.get(b.id)?.keywords.length ?? 0) > 0,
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

  const favoriteEvents = useMemo(
    () => allEvents.filter((ev) => prefs.favorites.includes(ev.id)),
    [allEvents, prefs.favorites]
  );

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
      {/* 顶部栏（适配刘海屏/灵动岛安全区） */}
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

            {/* 排序与快捷切换胶囊（含「推しのみ」与「興味なし」专属区域入口） */}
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
              {prefs.keywords.length > 0 && (
                <button
                  type="button"
                  className={`sort-pill ${onlyOshi && !showIgnoredOnly ? 'sort-pill--oshi' : ''}`}
                  onClick={() => {
                    setShowIgnoredOnly(false);
                    setOnlyOshi((v) => !v);
                  }}
                >
                  <Sparkles size={12} />
                  <span>推しのみ</span>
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

      {/* 主内容区 */}
      <main className="main-content">
        {activeTab === 'events' && (
          <>
            {/* 处于「興味なし」专属区域时，展示屏蔽关键词管理条 */}
            {showIgnoredOnly && (
              <div className="ignored-zone-bar">
                <div className="ignored-zone-bar__head">
                  <span className="ignored-zone-bar__title">
                    <EyeOff size={14} />
                    <span>興味なしエリア（更新時も自動スキップ）</span>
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
                    isFavorite={prefs.favorites.includes(ev.id)}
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
            onChangePrefs={updatePrefs}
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
            totalEvents={allEvents.length}
            updatedAtLabel={formatJstUpdated(payload?.generated_at)}
            onNotify={showToast}
          />
        )}
      </main>

      {/* 底部 iPhone 单手友好 Tab 导航栏 */}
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
        </button>
      </nav>

      {/* 筛选底部抽屉 */}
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

      {/* 興味なし（单场或关键词屏蔽）底部动作抽屉 */}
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
