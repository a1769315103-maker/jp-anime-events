import React, { useState } from 'react';
import {
  CalendarDays,
  CalendarPlus,
  ChevronDown,
  ChevronUp,
  Clapperboard,
  Clock,
  ExternalLink,
  EyeOff,
  Film,
  Frame,
  Heart,
  MapPin,
  Mic,
  Music,
  Package,
  RotateCcw,
  Sparkles,
  Users,
} from 'lucide-react';
import {
  CATEGORY_LABELS,
  STATUS_LABELS,
  type AnimeEvent,
  type EventCategory,
  type TicketStage,
} from '../types';
import {
  formatEventDateJa,
  formatJstEnd,
  formatJstShort,
  getPrimaryStageInfo,
  getStageStatus,
} from '../utils/time';
import { exportToAppleCalendar } from '../utils/ics';
import type { IgnoreReason, OshiMatchResult } from '../utils/fuzzy';

interface EventCardProps {
  event: AnimeEvent;
  nowMs: number;
  isFavorite: boolean;
  isNew?: boolean;
  isUpdated?: boolean;
  oshiMatch: OshiMatchResult;
  ignoreReason?: IgnoreReason | null;
  onToggleFavorite: (eventId: string) => void;
  onTagClick: (tag: string) => void;
  onMarkSeen?: (eventId: string) => void;
  onRestoreNew?: (eventId: string) => void;
  onRequestIgnore?: (event: AnimeEvent) => void;
  onRestoreEvent?: (event: AnimeEvent, reason: IgnoreReason) => void;
  onNotify: (msg: string) => void;
}

export const EventCard: React.FC<EventCardProps> = ({
  event,
  nowMs,
  isFavorite,
  isNew = false,
  isUpdated = false,
  oshiMatch,
  ignoreReason,
  onToggleFavorite,
  onTagClick,
  onMarkSeen,
  onRestoreNew,
  onRequestIgnore,
  onRestoreEvent,
  onNotify,
}) => {
  // 默认折叠为极简 2 行横幅，点击任意位置展开完整详情与多阶段时间线
  const [expanded, setExpanded] = useState(false);
  const [imgBroken, setImgBroken] = useState(false);

  const showMedia = Boolean(event.image_url) && !imgBroken;

  const renderCategoryPlaceholder = (cat: EventCategory) => {
    switch (cat) {
      case 'live':
        return <Music size={18} />;
      case 'seiyu':
        return <Mic size={18} />;
      case 'stage':
        return <Clapperboard size={18} />;
      case 'movie':
        return <Film size={18} />;
      case 'exhibition':
        return <Frame size={18} />;
      case 'figure':
        return <Package size={18} />;
      default:
        return <CalendarDays size={18} />;
    }
  };

  const toggleExpand = () => {
    setExpanded((prev) => {
      const next = !prev;
      if (next && (isNew || isUpdated) && onMarkSeen) {
        onMarkSeen(event.id);
      }
      return next;
    });
  };
  const primary = getPrimaryStageInfo(event, nowMs);
  const stages = event.ticket_stages || [];
  const cast = event.cast || [];
  const isOshi = oshiMatch.keywords.length > 0;

  const handleAddCalendar = async (stage?: TicketStage | null) => {
    await exportToAppleCalendar(event, stage);
    onNotify('カレンダーファイル（.ics）を開きました（開始1日前・1時間前・15分前通知付）');
  };

  const isMovie = event.category === 'movie';
  const todayJstYmd = (() => {
    const d = new Date(nowMs + 9 * 3600 * 1000);
    return `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, '0')}-${String(d.getUTCDate()).padStart(2, '0')}`;
  })();
  const currentJstYear = todayJstYmd.slice(0, 4);

  // 按活动类型区分简洁日期前缀与未定文案（保持折叠卡片简洁，一眼分清举办/会期/公开/发售）
  const dateMeta = isMovie
    ? { prefix: '公開', tbd: '公開日未定', detailLabel: '公開日' }
    : event.category === 'figure'
      ? { prefix: '発売', tbd: '発売時期未定', detailLabel: '発売予定' }
      : event.category === 'exhibition'
        ? { prefix: '会期', tbd: '会期未定', detailLabel: '会期' }
        : { prefix: '開催', tbd: '日程未定', detailLabel: '開催日' };

  const fmtCompactYmd = (ymd: string, showNextYear = false) => {
    if (showNextYear && ymd.slice(0, 4) !== currentJstYear) {
      const [yy, mm, dd] = ymd.split('-');
      return `${yy}/${Number(mm)}/${Number(dd)}`;
    }
    return ymd.replace(/^\d{4}-0?/, '').replace(/-0?/, '/');
  };

  let compactDate = dateMeta.tbd;
  if (event.event_date) {
    if (
      event.category === 'figure' &&
      event.event_date.endsWith('-01') &&
      /発売予定|発送予定/.test(event.event_time || '')
    ) {
      const [yy, mm] = event.event_date.split('-');
      compactDate = `${dateMeta.prefix} ${yy}/${Number(mm)}月`;
    } else if (event.event_end_date && event.event_end_date !== event.event_date) {
      compactDate = `${dateMeta.prefix} ${fmtCompactYmd(event.event_date, isMovie)}〜${fmtCompactYmd(event.event_end_date, isMovie)}`;
    } else {
      compactDate = `${dateMeta.prefix} ${fmtCompactYmd(event.event_date, isMovie)}`;
    }
  }

  const movieReleaseStatus = !event.event_date
    ? '公開日未定'
    : event.event_date <= todayJstYmd
      ? '公開中'
      : '公開予定';
  const showMovieVenue =
    !isMovie ||
    (Boolean(event.venue) && !/全国|劇場|映画館|未定|詳細ページ/.test(event.venue));
  const showPrefBadge =
    !isMovie ||
    (Boolean(event.prefecture) && event.prefecture !== '全国・オンライン' && event.prefecture !== '未定');

  const hasCountdown =
    primary.status === 'upcoming_soon' ||
    primary.status === 'closing_soon' ||
    (primary.status === 'open' && Boolean(primary.stage?.end_at)) ||
    primary.status === 'upcoming';

  return (
    <article
      className={`event-card event-card--banner ${
        isFavorite ? 'event-card--fav' : isOshi ? 'event-card--oshi' : ''
      } ${isFavorite && isOshi ? 'event-card--fav-oshi' : ''} ${
        expanded ? 'event-card--expanded' : ''
      }`}
    >
      {/* 极简 2 行折叠横幅头部（点击展开/收起） */}
      <div
        className="banner-head"
        role="button"
        tabIndex={0}
        aria-expanded={expanded}
        onClick={toggleExpand}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            toggleExpand();
          }
        }}
      >
        <div className="banner-head-left">
          {!expanded && (
            showMedia ? (
              <div className="banner-thumb-wrap">
                <img
                  src={event.image_url}
                  alt={event.title}
                  className="banner-thumb"
                  loading="lazy"
                  referrerPolicy="no-referrer"
                  onError={() => setImgBroken(true)}
                />
              </div>
            ) : (
              <div
                className={`banner-cat-icon banner-cat-icon--${event.category}`}
                aria-hidden="true"
              >
                {renderCategoryPlaceholder(event.category)}
              </div>
            )
          )}
          <div className="banner-main">
          {(isNew || isUpdated || isFavorite || isOshi || ignoreReason) && (
            <div className="banner-top-pills">
              {isNew && <span className="new-pill">NEW</span>}
              {!isNew && isUpdated && <span className="update-pill">更新</span>}
              {isFavorite && !ignoreReason && (
                <div className="banner-fav-tag">
                  <Heart size={10} fill="currentColor" />
                  <span>お気に入り</span>
                </div>
              )}
              {isOshi && (
                <div className="banner-oshi-tag">
                  <Sparkles size={11} />
                  <span>
                    {oshiMatch.keywords.slice(0, 2).join(' / ')}
                    {oshiMatch.sources.length > 0 ? `（${oshiMatch.sources.join('・')}）` : ''}
                  </span>
                </div>
              )}
              {ignoreReason && (
                <div className="banner-ignore-tag">
                  {ignoreReason.type === 'keyword'
                    ? `非表示ワード一致：「${ignoreReason.value}」`
                    : '個別非表示'}
                </div>
              )}
            </div>
          )}

          {/* 第 1 行：活动标题 */}
          <h3 className={`banner-title ${expanded ? 'banner-title--full' : ''}`}>
            {event.title}
          </h3>

          {/* 第 2 行：电影显示专属公开状态与公开日；其他活动显示票务状态 + 倒计时 + 举办日 + 都道府県 */}
          <div className="banner-meta">
            {isMovie ? (
              <>
                <span className="cat-badge cat-badge--movie">{movieReleaseStatus}</span>
                <span className="banner-date">{compactDate}</span>
                {showPrefBadge && (
                  <span className="banner-pref">
                    <MapPin size={10} />
                    {event.prefecture}
                  </span>
                )}
              </>
            ) : (
              <>
                <span className={`status-pill status-pill--sm status-pill--${primary.status}`}>
                  {STATUS_LABELS[primary.status]}
                </span>
                {hasCountdown && primary.stage && (
                  <span className="banner-countdown">
                    <Clock size={11} />
                    {primary.countdownText}
                  </span>
                )}
                <span className="banner-date">{compactDate}</span>
                <span className="banner-pref">
                  <MapPin size={10} />
                  {event.prefecture}
                </span>
              </>
            )}
          </div>
          </div>
        </div>

        {/* 右侧快捷操作：興味なし / 戻す + 展开箭头 */}
        <div className="banner-controls" onClick={(e) => e.stopPropagation()}>
          {ignoreReason && onRestoreEvent ? (
            <button
              type="button"
              className="banner-restore-btn"
              onClick={() => onRestoreEvent(event, ignoreReason)}
              aria-label="一覧に戻す"
            >
              <RotateCcw size={13} />
              <span>戻す</span>
            </button>
          ) : (
            onRequestIgnore && (
              <button
                type="button"
                className="banner-icon-btn"
                onClick={() => onRequestIgnore(event)}
                aria-label="興味なしに設定"
                title="興味なし"
              >
                <EyeOff size={15} />
              </button>
            )
          )}
          <button
            type="button"
            className="banner-icon-btn"
            onClick={toggleExpand}
            aria-label={expanded ? '閉じる' : '詳細を開く'}
          >
            {expanded ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
          </button>
        </div>
      </div>

      {/* 展开后的完整活动详情与多阶段票务时间线 */}
      {expanded && (
        <div className="banner-detail">
          {showMedia && (
            <a
              href={event.image_url}
              target="_blank"
              rel="noopener noreferrer"
              className="detail-cover-wrap"
              title="画像を拡大表示"
            >
              <img
                src={event.image_url}
                alt={event.title}
                className="detail-cover-img"
                loading="lazy"
                referrerPolicy="no-referrer"
                onError={() => setImgBroken(true)}
              />
            </a>
          )}
          <div className="event-card__header">
            <div className="event-card__badges">
              <span className={`cat-badge cat-badge--${event.category}`}>
                {CATEGORY_LABELS[event.category]}
              </span>
              {showPrefBadge && (
                <span className="pref-badge">
                  <MapPin size={11} />
                  {event.region}・{event.prefecture}
                </span>
              )}
            </div>

            <div className="detail-quick-btns">
              {!ignoreReason && !isNew && onRestoreNew && (
                <button
                  type="button"
                  className="btn-restore-new"
                  onClick={() => onRestoreNew(event.id)}
                  title="NEWマークを付け直す"
                >
                  NEWに戻す
                </button>
              )}
              <button
                type="button"
                className={`fav-btn ${isFavorite ? 'fav-btn--active' : ''}`}
                onClick={() => onToggleFavorite(event.id)}
                aria-label={isFavorite ? 'お気に入り解除' : 'お気に入り追加'}
              >
                <Heart size={18} fill={isFavorite ? 'currentColor' : 'none'} />
              </button>
              <button
                type="button"
                className="btn-cal btn-cal--sm"
                onClick={() => handleAddCalendar(isMovie ? null : primary.stage)}
              >
                <CalendarPlus size={14} />
                <span>カレンダー</span>
              </button>
            </div>
          </div>

          <div className="event-card__meta">
            <div className="meta-row">
              <span className="meta-label">{dateMeta.detailLabel}</span>
              <span className="meta-value">
                {event.event_date
                  ? formatEventDateJa(event.event_date, event.event_end_date)
                  : dateMeta.tbd}
                {event.event_time ? `・${event.event_time}` : ''}
              </span>
            </div>
            {showMovieVenue && (
              <div className="meta-row">
                <span className="meta-label">会場</span>
                <span className="meta-value">{event.venue}</span>
              </div>
            )}
          </div>

          {event.updates && event.updates.length > 0 && (
            <div className="update-log-box">
              <div className="update-log-box__title">更新履歴（最新情報）</div>
              <ul className="update-log-list">
                {event.updates.slice(0, 4).map((u, idx) => (
                  <li key={`${u.at}-${idx}`}>
                    <span className="update-log-date">{formatJstShort(u.at)}</span>
                    <span>{u.note}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* 参加人员 / 出演者列表 */}
          {cast.length > 0 && (
            <div className="cast-box">
              <div className="cast-box__label">
                <Users size={13} />
                <span>出演・参加</span>
              </div>
              <div className="tag-list">
                {cast.slice(0, 12).map((person) => (
                  <button
                    key={person}
                    type="button"
                    className="tag-chip tag-chip--cast"
                    onClick={() => onTagClick(person)}
                  >
                    {person}
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* 当前最紧迫票务阶段（电影卡片不展示通用票务卡片，只保留纯电影情报） */}
          {!isMovie && (
            <div className={`stage-highlight stage-highlight--${primary.status}`}>
              <div className="stage-highlight__top">
                <span className={`status-pill status-pill--${primary.status}`}>
                  {STATUS_LABELS[primary.status]}
                </span>
                <span className="stage-highlight__name">
                  {primary.stage
                    ? primary.stage.name
                    : event.category === 'figure'
                      ? '予約情報'
                      : 'チケット情報'}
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
                  受付：{formatJstShort(primary.stage.start_at)} 〜{' '}
                  {formatJstEnd(primary.stage.end_at, primary.stage.start_at)}
                </div>
              )}
            </div>
          )}

          {/* 完整多阶段票务时间线 */}
          <div className="timeline-panel">
            {event.summary && <p className="timeline-summary">{event.summary}</p>}

            {stages.length > 0 ? (
              <ol className="stage-timeline">
                {stages.map((st) => {
                  const stStatus = getStageStatus(st, nowMs, event.event_end_date || event.event_date);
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
                          <div>締切：{formatJstEnd(st.end_at, st.start_at)}</div>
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
            ) : !isMovie ? (
              <div className="timeline-empty">
                現在、詳細な先行・一般受付スケジュールは未登録です。公式サイトをご確認ください。
              </div>
            ) : null}

            {event.tags.length > 0 && (
              <div className="tag-list">
                {event.tags.slice(0, 8).map((tag) => (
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
        </div>
      )}
    </article>
  );
};
