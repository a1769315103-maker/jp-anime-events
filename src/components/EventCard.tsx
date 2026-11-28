import React, { useState } from 'react';
import {
  CalendarPlus,
  ChevronDown,
  ChevronUp,
  Clock,
  ExternalLink,
  Heart,
  MapPin,
  Sparkles,
  Ticket,
} from 'lucide-react';
import {
  CATEGORY_LABELS,
  STATUS_LABELS,
  type AnimeEvent,
  type TicketStage,
} from '../types';
import {
  formatEventDateJa,
  formatJstShort,
  getPrimaryStageInfo,
  getStageStatus,
} from '../utils/time';
import { exportToAppleCalendar } from '../utils/ics';

interface EventCardProps {
  event: AnimeEvent;
  nowMs: number;
  isFavorite: boolean;
  matchedKeywords: string[];
  onToggleFavorite: (eventId: string) => void;
  onTagClick: (tag: string) => void;
  onNotify: (msg: string) => void;
}

export const EventCard: React.FC<EventCardProps> = ({
  event,
  nowMs,
  isFavorite,
  matchedKeywords,
  onToggleFavorite,
  onTagClick,
  onNotify,
}) => {
  const [expanded, setExpanded] = useState(false);
  const primary = getPrimaryStageInfo(event, nowMs);
  const stages = event.ticket_stages || [];

  const handleAddCalendar = async (stage?: TicketStage | null) => {
    await exportToAppleCalendar(event, stage);
    onNotify('カレンダーファイル（.ics）を開きました（開始1日前・1時間前・15分前通知付）');
  };

  return (
    <article className={`event-card ${matchedKeywords.length > 0 ? 'event-card--oshi' : ''}`}>
      {matchedKeywords.length > 0 && (
        <div className="oshi-ribbon">
          <Sparkles size={13} />
          <span>マイ推し一致：{matchedKeywords.slice(0, 3).join(' / ')}</span>
        </div>
      )}

      <div className="event-card__header">
        <div className="event-card__badges">
          <span className={`cat-badge cat-badge--${event.category}`}>
            {CATEGORY_LABELS[event.category]}
          </span>
          <span className="pref-badge">
            <MapPin size={11} />
            {event.prefecture}
          </span>
        </div>

        <button
          type="button"
          className={`fav-btn ${isFavorite ? 'fav-btn--active' : ''}`}
          onClick={() => onToggleFavorite(event.id)}
          aria-label={isFavorite ? 'お気に入り解除' : 'お気に入り追加'}
        >
          <Heart size={18} fill={isFavorite ? 'currentColor' : 'none'} />
        </button>
      </div>

      <h3 className="event-card__title">{event.title}</h3>

      <div className="event-card__meta">
        <div className="meta-row">
          <span className="meta-label">開催日</span>
          <span className="meta-value">
            {formatEventDateJa(event.event_date, event.event_end_date)}
            {event.event_time ? `・${event.event_time}` : ''}
          </span>
        </div>
        <div className="meta-row">
          <span className="meta-label">会場</span>
          <span className="meta-value">{event.venue}</span>
        </div>
      </div>

      {/* 最紧迫票务阶段状态与实时倒计时 */}
      <div className={`stage-highlight stage-highlight--${primary.status}`}>
        <div className="stage-highlight__top">
          <span className={`status-pill status-pill--${primary.status}`}>
            {STATUS_LABELS[primary.status]}
          </span>
          <span className="stage-highlight__name">
            {primary.stage ? primary.stage.name : 'チケット情報'}
          </span>
        </div>
        <div className="stage-highlight__countdown">
          <Clock size={14} />
          <span>
            {primary.countdownPrefix && <strong>{primary.countdownPrefix} </strong>}
            {primary.countdownText}
          </span>
        </div>
        {primary.stage && (
          <div className="stage-highlight__period">
            受付：{formatJstShort(primary.stage.start_at)} 〜 {formatJstShort(primary.stage.end_at)} JST
          </div>
        )}
      </div>

      {/* 关键词标签 */}
      {event.tags.length > 0 && (
        <div className="tag-list">
          {event.tags.slice(0, 6).map((tag) => (
            <button
              key={tag}
              type="button"
              className="tag-chip"
              onClick={() => onTagClick(tag)}
            >
              #{tag}
            </button>
          ))}
        </div>
      )}

      {/* 底部操作区 */}
      <div className="event-card__actions">
        <button
          type="button"
          className="btn-ghost"
          onClick={() => setExpanded((v) => !v)}
          aria-expanded={expanded}
        >
          <Ticket size={15} />
          <span>
            {stages.length > 0 ? `受付タイムライン（全${stages.length}段階）` : '詳細・公式リンク'}
          </span>
          {expanded ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
        </button>

        <button
          type="button"
          className="btn-cal"
          onClick={() => handleAddCalendar(primary.stage)}
          title="iPhoneカレンダーに追加"
        >
          <CalendarPlus size={15} />
          <span>カレンダー</span>
        </button>
      </div>

      {/* 展开后的完整多阶段票务时间线 */}
      {expanded && (
        <div className="timeline-panel">
          {event.summary && <p className="timeline-summary">{event.summary}</p>}

          {stages.length > 0 ? (
            <ol className="stage-timeline">
              {stages.map((st) => {
                const stStatus = getStageStatus(st, nowMs);
                return (
                  <li key={st.id} className={`timeline-item timeline-item--${stStatus}`}>
                    <div className="timeline-dot" />
                    <div className="timeline-body">
                      <div className="timeline-head">
                        <span className="timeline-name">{st.name}</span>
                        <span className={`status-pill status-pill--sm status-pill--${stStatus}`}>
                          {STATUS_LABELS[stStatus]}
                        </span>
                      </div>
                      <div className="timeline-dates">
                        <div>開始：{formatJstShort(st.start_at)} JST</div>
                        <div>締切：{formatJstShort(st.end_at)} JST</div>
                        {st.result_at && <div>当落：{formatJstShort(st.result_at)} JST</div>}
                      </div>
                      <div className="timeline-btns">
                        <button
                          type="button"
                          className="btn-mini"
                          onClick={() => handleAddCalendar(st)}
                        >
                          <CalendarPlus size={13} />
                          <span>この段階を登録 (.ics)</span>
                        </button>
                        {st.url && (
                          <a
                            href={st.url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="btn-mini btn-mini--primary"
                          >
                            <span>チケット詳細</span>
                            <ExternalLink size={12} />
                          </a>
                        )}
                      </div>
                    </div>
                  </li>
                );
              })}
            </ol>
          ) : (
            <div className="timeline-empty">
              現在、詳細な先行・一般受付スケジュールは未登録です。公式サイトをご確認ください。
            </div>
          )}

          <div className="timeline-footer">
            <span className="source-label">情報元：{event.source}</span>
            {event.url && (
              <a
                href={event.url}
                target="_blank"
                rel="noopener noreferrer"
                className="official-link"
              >
                公式ページを開く
                <ExternalLink size={13} />
              </a>
            )}
          </div>
        </div>
      )}
    </article>
  );
};
