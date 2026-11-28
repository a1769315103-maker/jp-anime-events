import React, { useEffect, useMemo, useState } from 'react';
import {
  Calendar,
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
  getMatchedOshiKeywords,
  loadPreferences,
  savePreferences,
} from './utils/storage';
import { EventCard } from './components/EventCard';
import { FilterSheet } from './components/FilterSheet';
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
  const [filterOpen, setFilterOpen] = useState(false);

  // 本地用户关注与收藏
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

  // 检查 URL Hash 备份恢复（#config=...），正常分享主页链接时互不干扰
  useEffect(() => {
    const hash = window.location.hash;
    if (hash.startsWith('#config=')) {
      const code = decodeURIComponent(hash.slice('#config='.length));
      const restored = decodeBackupCode(code);
      if (restored) {
        setPrefs(restored);
        savePreferences(restored);
        showToast('復元リンクからマイ推し設定を読み込みました');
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
      if (showNotice) showToast('最新データに更新しました');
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

  const allEvents: AnimeEvent[] = payload?.events ?? [];

  // 预先计算每个活动的マイ推し命中关键词
  const oshiMatchMap = useMemo(() => {
    const map = new Map<string, string[]>();
    for (const ev of allEvents) {
      map.set(ev.id, getMatchedOshiKeywords(ev, prefs));
    }
    return map;
  }, [allEvents, prefs]);

  const filteredEvents = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const list = allEvents.filter((ev) => {
      if (selectedCategories.length > 0 && !selectedCategories.includes(ev.category)) {
        return false;
      }
      if (selectedPrefectures.length > 0 && !selectedPrefectures.includes(ev.prefecture)) {
        return false;
      }
      if (onlyOshi) {
        const matched = oshiMatchMap.get(ev.id) ?? [];
        const isFav = prefs.favorites.includes(ev.id);
        if (matched.length === 0 && !isFav) return false;
      }
      if (onlyOpenOrSoon) {
        const status = getPrimaryStageInfo(ev, nowMs).status;
        if (status !== 'open' && status !== 'upcoming_soon' && status !== 'closing_soon') {
          return false;
        }
      }
      if (q) {
        const text = [
          ev.title,
          ev.venue,
          ev.prefecture,
          ev.region,
          ev.summary,
          ...(ev.tags || []),
        ]
          .join(' ')
          .toLowerCase();
        if (!text.includes(q)) return false;
      }
      return true;
    });

    return [...list].sort((a, b) =>
      compareEvents(
        a,
        b,
        sortMode,
        nowMs,
        (oshiMatchMap.get(a.id)?.length ?? 0) > 0,
        (oshiMatchMap.get(b.id)?.length ?? 0) > 0,
        true
      )
    );
  }, [
    allEvents,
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
                  placeholder="作品名・声優・歌手・会場で検索"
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

            {/* 排序与快捷切换 */}
            <div className="sort-strip">
              {SORT_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  className={`sort-pill ${sortMode === opt.value ? 'sort-pill--active' : ''}`}
                  onClick={() => setSortMode(opt.value)}
                >
                  {opt.label}
                </button>
              ))}
              {prefs.keywords.length > 0 && (
                <button
                  type="button"
                  className={`sort-pill ${onlyOshi ? 'sort-pill--oshi' : ''}`}
                  onClick={() => setOnlyOshi((v) => !v)}
                >
                  <Sparkles size={12} />
                  <span>推しのみ</span>
                </button>
              )}
            </div>
          </div>
        )}
      </header>

      {/* 主内容区 */}
      <main className="main-content">
        {activeTab === 'events' && (
          <>
            <div className="summary-bar">
              <span>
                全 <strong>{filteredEvents.length}</strong> 件
                {payload?.generated_at && (
                  <span className="summary-updated">
                    ・更新 {formatJstUpdated(payload.generated_at)}
                  </span>
                )}
              </span>
              {(activeFilterCount > 0 || searchQuery || onlyOshi) && (
                <button type="button" className="link-reset" onClick={resetFilters}>
                  条件クリア
                </button>
              )}
            </div>

            {loading && !payload ? (
              <div className="empty-state">イベント情報を読み込み中...</div>
            ) : filteredEvents.length === 0 ? (
              <div className="empty-state">
                <p>条件に一致するイベントが見つかりませんでした。</p>
                <button type="button" className="btn-outline" onClick={resetFilters}>
                  絞り込み条件をリセット
                </button>
              </div>
            ) : (
              <div className="card-list">
                {filteredEvents.map((ev) => (
                  <EventCard
                    key={ev.id}
                    event={ev}
                    nowMs={nowMs}
                    isFavorite={prefs.favorites.includes(ev.id)}
                    matchedKeywords={oshiMatchMap.get(ev.id) ?? []}
                    onToggleFavorite={toggleFavorite}
                    onTagClick={(tag) => setSearchQuery(tag)}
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

      {toast && (
        <div className="toast" role="status">
          {toast}
        </div>
      )}
    </div>
  );
};

export default App;
