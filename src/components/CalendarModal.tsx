import React, { useMemo, useState } from 'react';
import {
  Calendar,
  CalendarPlus,
  Check,
  ChevronLeft,
  ChevronRight,
  Copy,
  ExternalLink,
  Heart,
  MapPin,
  Sparkles,
  Ticket,
} from 'lucide-react';
import type { AnimeEvent, TicketStage } from '../types';
import { exportToAppleCalendar, getCalendarSubscribeUrls } from '../utils/ics';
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
  updatedAtLabel: string;
  onNotify: (msg: string) => void;
}

type CalFilter = 'all' | 'ticket_start' | 'event_day';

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

export const CalendarView: React.FC<CalendarViewProps> = ({
  trackedItems,
  updatedAtLabel,
  onNotify,
}) => {
  const todayYmd = useMemo(() => getTodayJstYmd(), []);
  const [viewYear, setViewYear] = useState(() => Number(todayYmd.slice(0, 4)));
  const [viewMonth, setViewMonth] = useState(() => Number(todayYmd.slice(5, 7))); // 1-12
  const [selectedYmd, setSelectedYmd] = useState(todayYmd);
  const [calFilter, setCalFilter] = useState<CalFilter>('all');
  const [copied, setCopied] = useState(false);

  const { httpsUrl, webcalUrl } = getCalendarSubscribeUrls();

  // 将所有「お気に入り」和「マイ推し」（已自动排除興味なし）展开为按日索引的日程项
  const entriesByDate = useMemo(() => {
    const map = new Map<string, CalendarEntry[]>();
    const push = (entry: CalendarEntry) => {
      const list = map.get(entry.dateYmd) || [];
      list.push(entry);
      map.set(entry.dateYmd, list);
    };

    for (const item of trackedItems) {
      const { event, isFavorite, oshiKeywords } = item;

      // 1) 各个票务阶段的受付開始日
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

      // 2) 活动举办日
      if ((calFilter === 'all' || calFilter === 'event_day') && /^\d{4}-\d{2}-\d{2}$/.test(event.event_date)) {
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

    // 同一天内：开票开始日排前面，其次举办日
    for (const list of map.values()) {
      list.sort((a, b) => {
        if (a.kind !== b.kind) return a.kind === 'ticket_start' ? -1 : 1;
        return a.event.title.localeCompare(b.event.title, 'ja');
      });
    }
    return map;
  }, [trackedItems, calFilter]);

  // 生成当前月份的 6×7 日历网格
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
  };

  const jumpToday = () => {
    setViewYear(Number(todayYmd.slice(0, 4)));
    setViewMonth(Number(todayYmd.slice(5, 7)));
    setSelectedYmd(todayYmd);
  };

  // 本月日程总数统计
  const monthPrefix = `${viewYear}-${String(viewMonth).padStart(2, '0')}-`;
  const monthTotalCount = useMemo(() => {
    let cnt = 0;
    for (const [k, list] of entriesByDate.entries()) {
      if (k.startsWith(monthPrefix)) cnt += list.length;
    }
    return cnt;
  }, [entriesByDate, monthPrefix]);

  const selectedEntries = entriesByDate.get(selectedYmd) || [];

  const handleAddIcs = async (ev: AnimeEvent, st?: TicketStage) => {
    await exportToAppleCalendar(ev, st || null);
    onNotify('カレンダーファイル（.ics）を開きました');
  };

  const handleCopySubUrl = async () => {
    try {
      await navigator.clipboard.writeText(httpsUrl);
      setCopied(true);
      onNotify('購読用 .ics URL をコピーしました');
      setTimeout(() => setCopied(false), 2000);
    } catch {
      onNotify('URLのコピーに失敗しました');
    }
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

        {/* 筛选：全部 / 受付開始 / 開催日 + 图例 */}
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
          <span className="cal-month-count">今月 {monthTotalCount}件</span>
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

        {/* 7 列星期头 */}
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

        {/* 日期网格 */}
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
                onClick={() => setSelectedYmd(cell.ymd)}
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

      {/* 选中日期的活动与开票日程列表 */}
      <section className="panel-card">
        <div className="cal-day-head">
          <h3 className="panel-subtitle">{selectedYmd.replace(/-/g, '/')} の予定</h3>
          <span className="cal-month-count">{selectedEntries.length}件</span>
        </div>

        {trackedItems.length === 0 ? (
          <div className="empty-hint">
            「マイ推し」キーワードまたは「お気に入り」を登録すると、受付開始日と開催日が自動でカレンダーに表示されます。
          </div>
        ) : selectedEntries.length === 0 ? (
          <div className="empty-hint">
            この日のマイ推し・お気に入り予定はありません（ドット付きの別の日付をタップしてください）。
          </div>
        ) : (
          <div className="cal-day-list">
            {selectedEntries.map((entry) => (
              <div key={entry.key} className="cal-entry-card">
                <div className="cal-entry-badges">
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

      {/* 底部折叠小栏：原 iPhone 日历订阅设置，不占主版面 */}
      <details className="panel-card panel-details">
        <summary className="panel-details__summary">
          iPhone標準カレンダー自動購読（.ics 設定）
        </summary>
        <div className="panel-details__body">
          <div className="action-stack">
            <a href={webcalUrl} className="btn-outline btn-full" style={{ textDecoration: 'none' }}>
              <Calendar size={15} />
              <span>iPhoneカレンダーで購読する</span>
              <ExternalLink size={13} />
            </a>
            <button type="button" className="btn-outline btn-full" onClick={handleCopySubUrl}>
              {copied ? <Check size={15} /> : <Copy size={15} />}
              <span>購読用 .ics URL をコピー</span>
            </button>
          </div>
          <div className="meta-foot">最終データ更新：{updatedAtLabel}</div>
        </div>
      </details>
    </div>
  );
};
