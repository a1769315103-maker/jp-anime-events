import React, { useMemo, useState } from 'react';
import {
  Calendar,
  CalendarPlus,
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  Heart,
  MapPin,
  Sparkles,
  Ticket,
} from 'lucide-react';
import {
  CATEGORY_LABELS,
  type AnimeEvent,
  type EventCategory,
  type TicketStage,
} from '../types';
import { exportToAppleCalendar } from '../utils/ics';
import { formatJstShort } from '../utils/time';

export interface CalendarTrackedItem {
  event: AnimeEvent;
  isFavorite: boolean;
  oshiKeywords: string[];
}

interface CalendarEntry {
  key: string;
  dateYmd: string; // YYYY-MM-DD (JST)
  kind: 'ticket_start' | 'event_day';
  event: AnimeEvent;
  stage?: TicketStage;
  isFavorite: boolean;
  oshiKeywords: string[];
  timeLabel: string;
}

interface CalendarViewProps {
  trackedItems: CalendarTrackedItem[];
  onNotify: (msg: string) => void;
}

type CalFilter = 'all' | 'ticket_start' | 'event_day';
type CalTargetFilter = 'all' | 'favorite' | 'oshi';

const WEEKDAYS_JA = ['日', '月', '火', '水', '木', '金', '土'];

function toJstYmd(iso: string | null | undefined): string | null {
  if (!iso) return null;
  const ms = Date.parse(iso);
  if (Number.isNaN(ms)) return null;
  const d = new Date(ms + 9 * 3600 * 1000);
  const y = d.getUTCFullYear();
  const m = String(d.getUTCMonth() + 1).padStart(2, '0');
  const day = String(d.getUTCDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

function getTodayJstYmd(): string {
  return toJstYmd(new Date().toISOString()) || new Date().toISOString().slice(0, 10);
}

function formatShortDateWithWeekday(ymd: string): string {
  const ms = Date.parse(`${ymd}T00:00:00+09:00`);
  if (Number.isNaN(ms)) return ymd;
  const d = new Date(ms + 9 * 3600 * 1000);
  const w = WEEKDAYS_JA[d.getUTCDay()];
  return `${d.getUTCMonth() + 1}/${d.getUTCDate()}(${w})`;
}

export const CalendarView: React.FC<CalendarViewProps> = ({
  trackedItems,
  onNotify,
}) => {
  const todayYmd = useMemo(() => getTodayJstYmd(), []);
  const [viewYear, setViewYear] = useState(() => Number(todayYmd.slice(0, 4)));
  const [viewMonth, setViewMonth] = useState(() => Number(todayYmd.slice(5, 7))); // 1-12
  // null 表示默认展示整月全部予定；点击某一天时切为单日筛选，再点一次恢复整月
  const [selectedYmd, setSelectedYmd] = useState<string | null>(null);
  const [calFilter, setCalFilter] = useState<CalFilter>('all');
  const [targetFilter, setTargetFilter] = useState<CalTargetFilter>('all');
  const [categoryFilter, setCategoryFilter] = useState<EventCategory | 'all'>('all');

  // 统计当前追踪列表中各对象与各分类的件数，便于日历顶部快速切换
  const targetCounts = useMemo(() => {
    let fav = 0;
    let oshi = 0;
    for (const item of trackedItems) {
      if (item.isFavorite) fav++;
      if (item.oshiKeywords.length > 0) oshi++;
    }
    return { all: trackedItems.length, fav, oshi };
  }, [trackedItems]);

  const availableCategories = useMemo(() => {
    const counts = new Map<EventCategory, number>();
    for (const item of trackedItems) {
      if (targetFilter === 'favorite' && !item.isFavorite) continue;
      if (targetFilter === 'oshi' && item.oshiKeywords.length === 0) continue;
      counts.set(item.event.category, (counts.get(item.event.category) || 0) + 1);
    }
    return Array.from(counts.entries());
  }, [trackedItems, targetFilter]);

  const entriesByDate = useMemo(() => {
    const map = new Map<string, CalendarEntry[]>();
    const push = (entry: CalendarEntry) => {
      const list = map.get(entry.dateYmd) || [];
      list.push(entry);
      map.set(entry.dateYmd, list);
    };

    for (const item of trackedItems) {
      const { event, isFavorite, oshiKeywords } = item;
      if (targetFilter === 'favorite' && !isFavorite) continue;
      if (targetFilter === 'oshi' && oshiKeywords.length === 0) continue;
      if (categoryFilter !== 'all' && event.category !== categoryFilter) continue;

      if (calFilter === 'all' || calFilter === 'ticket_start') {
        for (const st of event.ticket_stages || []) {
          const ymd = toJstYmd(st.start_at);
          if (!ymd) continue;
          push({
            key: `${event.id}-st-${st.id}`,
            dateYmd: ymd,
            kind: 'ticket_start',
            event,
            stage: st,
            isFavorite,
            oshiKeywords,
            timeLabel: `${formatJstShort(st.start_at)} JST〜`,
          });
        }
      }

      if (
        (calFilter === 'all' || calFilter === 'event_day') &&
        /^\d{4}-\d{2}-\d{2}$/.test(event.event_date)
      ) {
        push({
          key: `${event.id}-day`,
          dateYmd: event.event_date,
          kind: 'event_day',
          event,
          isFavorite,
          oshiKeywords,
          timeLabel: event.event_time || '終日',
        });
      }
    }

    for (const list of map.values()) {
      list.sort((a, b) => {
        if (a.kind !== b.kind) return a.kind === 'ticket_start' ? -1 : 1;
        return a.event.title.localeCompare(b.event.title, 'ja');
      });
    }
    return map;
  }, [trackedItems, calFilter, targetFilter, categoryFilter]);

  const monthCells = useMemo(() => {
    const firstDayOfWeek = new Date(Date.UTC(viewYear, viewMonth - 1, 1)).getUTCDay();
    const daysInMonth = new Date(Date.UTC(viewYear, viewMonth, 0)).getUTCDate();
    const cells: ({ ymd: string; day: number } | null)[] = [];
    for (let i = 0; i < firstDayOfWeek; i++) cells.push(null);
    for (let d = 1; d <= daysInMonth; d++) {
      const ymd = `${viewYear}-${String(viewMonth).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
      cells.push({ ymd, day: d });
    }
    while (cells.length % 7 !== 0) cells.push(null);
    return cells;
  }, [viewYear, viewMonth]);

  const shiftMonth = (delta: number) => {
    let m = viewMonth + delta;
    let y = viewYear;
    if (m < 1) {
      m = 12;
      y -= 1;
    } else if (m > 12) {
      m = 1;
      y += 1;
    }
    setViewYear(y);
    setViewMonth(m);
    setSelectedYmd(null);
  };

  const jumpToday = () => {
    setViewYear(Number(todayYmd.slice(0, 4)));
    setViewMonth(Number(todayYmd.slice(5, 7)));
    setSelectedYmd(null);
  };

  const monthPrefix = `${viewYear}-${String(viewMonth).padStart(2, '0')}-`;

  // 当前月份全部予定（按日期升序排列）
  const monthEntries = useMemo(() => {
    const all: CalendarEntry[] = [];
    for (const [ymd, list] of entriesByDate.entries()) {
      if (ymd.startsWith(monthPrefix)) {
        all.push(...list);
      }
    }
    all.sort((a, b) => {
      if (a.dateYmd !== b.dateYmd) return a.dateYmd.localeCompare(b.dateYmd);
      if (a.kind !== b.kind) return a.kind === 'ticket_start' ? -1 : 1;
      return a.event.title.localeCompare(b.event.title, 'ja');
    });
    return all;
  }, [entriesByDate, monthPrefix]);

  const displayedEntries = selectedYmd ? entriesByDate.get(selectedYmd) || [] : monthEntries;

  const handleAddIcs = async (ev: AnimeEvent, st?: TicketStage) => {
    await exportToAppleCalendar(ev, st || null);
    onNotify('カレンダーファイル（.ics）を開きました');
  };

  return (
    <div className="oshi-view">
      {/* 可视化月历卡片 */}
      <section className="panel-card cal-card">
        <div className="cal-toolbar">
          <div className="cal-nav">
            <button type="button" className="icon-btn" onClick={() => shiftMonth(-1)} aria-label="前月">
              <ChevronLeft size={18} />
            </button>
            <h2 className="cal-month-title">
              {viewYear}年{viewMonth}月
            </h2>
            <button type="button" className="icon-btn" onClick={() => shiftMonth(1)} aria-label="翌月">
              <ChevronRight size={18} />
            </button>
          </div>
          <button type="button" className="btn-mini" onClick={jumpToday}>
            今月
          </button>
        </div>

        {/* 对象切换：すべて / お気に入り / マイ推し */}
        <div className="cal-target-row">
          <button
            type="button"
            className={`sort-pill ${targetFilter === 'all' ? 'sort-pill--active' : ''}`}
            onClick={() => {
              setTargetFilter('all');
              setCategoryFilter('all');
            }}
          >
            すべて ({targetCounts.all})
          </button>
          <button
            type="button"
            className={`sort-pill ${targetFilter === 'favorite' ? 'sort-pill--fav' : ''}`}
            onClick={() => {
              setTargetFilter('favorite');
              setCategoryFilter('all');
            }}
          >
            <Heart size={11} />
            <span>お気に入り ({targetCounts.fav})</span>
          </button>
          <button
            type="button"
            className={`sort-pill ${targetFilter === 'oshi' ? 'sort-pill--oshi-blue' : ''}`}
            onClick={() => {
              setTargetFilter('oshi');
              setCategoryFilter('all');
            }}
          >
            <Sparkles size={11} />
            <span>マイ推し ({targetCounts.oshi})</span>
          </button>
        </div>

        {/* 活动分类切换（仅展示当前有日程的分类） */}
        {availableCategories.length > 1 && (
          <div className="cal-cat-row">
            <button
              type="button"
              className={`sort-pill ${categoryFilter === 'all' ? 'sort-pill--active' : ''}`}
              onClick={() => setCategoryFilter('all')}
            >
              全種別
            </button>
            {availableCategories.map(([cat, cnt]) => (
              <button
                key={cat}
                type="button"
                className={`sort-pill ${categoryFilter === cat ? 'sort-pill--active' : ''}`}
                onClick={() => setCategoryFilter(cat)}
              >
                {CATEGORY_LABELS[cat]} ({cnt})
              </button>
            ))}
          </div>
        )}

        <div className="cal-filter-row">
          <div className="cal-filter-pills">
            {(
              [
                ['all', 'すべて'],
                ['ticket_start', '受付開始'],
                ['event_day', '開催日'],
              ] as [CalFilter, string][]
            ).map(([val, label]) => (
              <button
                key={val}
                type="button"
                className={`sort-pill ${calFilter === val ? 'sort-pill--active' : ''}`}
                onClick={() => setCalFilter(val)}
              >
                {label}
              </button>
            ))}
          </div>
          <span className="cal-month-count">今月 {monthEntries.length}件</span>
        </div>

        <div className="cal-legend">
          <span className="cal-legend__item">
            <span className="cal-dot cal-dot--ticket" />
            <span>チケット受付開始</span>
          </span>
          <span className="cal-legend__item">
            <span className="cal-dot cal-dot--event" />
            <span>イベント開催日</span>
          </span>
        </div>

        <div className="cal-grid cal-grid--head">
          {WEEKDAYS_JA.map((w, idx) => (
            <div
              key={w}
              className={`cal-weekday ${idx === 0 ? 'cal-weekday--sun' : ''} ${
                idx === 6 ? 'cal-weekday--sat' : ''
              }`}
            >
              {w}
            </div>
          ))}
        </div>

        <div className="cal-grid">
          {monthCells.map((cell, idx) => {
            if (!cell) {
              return <div key={`empty-${idx}`} className="cal-cell cal-cell--empty" />;
            }
            const dayItems = entriesByDate.get(cell.ymd) || [];
            const hasTicket = dayItems.some((e) => e.kind === 'ticket_start');
            const hasEvent = dayItems.some((e) => e.kind === 'event_day');
            const isToday = cell.ymd === todayYmd;
            const isSelected = cell.ymd === selectedYmd;

            return (
              <button
                key={cell.ymd}
                type="button"
                className={`cal-cell ${isToday ? 'cal-cell--today' : ''} ${
                  isSelected ? 'cal-cell--selected' : ''
                } ${dayItems.length > 0 ? 'cal-cell--has-items' : ''}`}
                onClick={() => setSelectedYmd((prev) => (prev === cell.ymd ? null : cell.ymd))}
              >
                <span className="cal-cell__num">{cell.day}</span>
                <span className="cal-cell__dots">
                  {hasTicket && <span className="cal-dot cal-dot--ticket" />}
                  {hasEvent && <span className="cal-dot cal-dot--event" />}
                </span>
              </button>
            );
          })}
        </div>
      </section>

      {/* 默认展示整月全部予定；点击日期时展示单日，并可一键恢复月全体 */}
      <section className="panel-card">
        <div className="cal-day-head">
          <h3 className="panel-subtitle">
            {selectedYmd
              ? `${selectedYmd.replace(/-/g, '/')} の予定`
              : `${viewYear}年${viewMonth}月 の予定一覧`}
          </h3>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <span className="cal-month-count">{displayedEntries.length}件</span>
            {selectedYmd && (
              <button
                type="button"
                className="link-reset"
                onClick={() => setSelectedYmd(null)}
              >
                月全体を表示
              </button>
            )}
          </div>
        </div>

        {trackedItems.length === 0 ? (
          <div className="empty-hint">
            「マイ推し」キーワードまたは「お気に入り」を登録すると、受付開始日と開催日が自動でカレンダーに表示されます。
          </div>
        ) : displayedEntries.length === 0 ? (
          <div className="empty-hint">
            {selectedYmd
              ? 'この日の予定はありません（「月全体を表示」またはドット付きの日付をタップしてください）。'
              : `${viewYear}年${viewMonth}月のマイ推し・お気に入り予定はありません。`}
          </div>
        ) : (
          <div className="cal-day-list">
            {displayedEntries.map((entry) => (
              <div key={entry.key} className="cal-entry-card">
                <div className="cal-entry-badges">
                  <span className="cal-date-pill">{formatShortDateWithWeekday(entry.dateYmd)}</span>
                  <span
                    className={`cal-kind-pill ${
                      entry.kind === 'ticket_start'
                        ? 'cal-kind-pill--ticket'
                        : 'cal-kind-pill--event'
                    }`}
                  >
                    {entry.kind === 'ticket_start' ? (
                      <>
                        <Ticket size={11} />
                        <span>受付開始</span>
                      </>
                    ) : (
                      <>
                        <Calendar size={11} />
                        <span>開催日</span>
                      </>
                    )}
                  </span>

                  {entry.isFavorite && (
                    <span className="cal-src-pill cal-src-pill--fav">
                      <Heart size={10} fill="currentColor" />
                      <span>お気に入り</span>
                    </span>
                  )}
                  {entry.oshiKeywords.length > 0 && (
                    <span className="cal-src-pill cal-src-pill--oshi">
                      <Sparkles size={10} />
                      <span>{entry.oshiKeywords[0]}</span>
                    </span>
                  )}
                </div>

                <div className="cal-entry-title">{entry.event.title}</div>

                {entry.stage && (
                  <div className="cal-entry-stage">段階：{entry.stage.name}</div>
                )}

                <div className="cal-entry-meta">
                  <span>{entry.timeLabel}</span>
                  <span>
                    <MapPin size={11} style={{ verticalAlign: '-1px', marginRight: 2 }} />
                    {entry.event.prefecture} {entry.event.venue}
                  </span>
                </div>

                <div className="timeline-btns">
                  <button
                    type="button"
                    className="btn-mini"
                    onClick={() => handleAddIcs(entry.event, entry.stage)}
                  >
                    <CalendarPlus size={13} />
                    <span>iPhoneカレンダー登録</span>
                  </button>
                  {(entry.stage?.url || entry.event.url) && (
                    <a
                      href={entry.stage?.url || entry.event.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="btn-mini btn-mini--primary"
                    >
                      <span>詳細・チケット</span>
                      <ExternalLink size={12} />
                    </a>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
};
