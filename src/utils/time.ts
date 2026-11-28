import type { AnimeEvent, SortMode, StageStatus, TicketStage } from '../types';

const JST_FORMATTER_DATE = new Intl.DateTimeFormat('ja-JP', {
  timeZone: 'Asia/Tokyo',
  year: 'numeric',
  month: 'numeric',
  day: 'numeric',
  weekday: 'short',
});

const JST_FORMATTER_SHORT_DT = new Intl.DateTimeFormat('ja-JP', {
  timeZone: 'Asia/Tokyo',
  month: 'numeric',
  day: 'numeric',
  weekday: 'short',
  hour: '2-digit',
  minute: '2-digit',
  hour12: false,
});

const JST_FORMATTER_FULL_DT = new Intl.DateTimeFormat('ja-JP', {
  timeZone: 'Asia/Tokyo',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  hour12: false,
});

export function parseMs(iso: string | null | undefined): number | null {
  if (!iso) return null;
  const ms = Date.parse(iso);
  return Number.isNaN(ms) ? null : ms;
}

export function formatEventDateJa(startDate: string, endDate?: string): string {
  if (!startDate) return '開催日未定';
  const startMs = Date.parse(`${startDate}T00:00:00+09:00`);
  if (Number.isNaN(startMs)) return startDate;
  const startLabel = JST_FORMATTER_DATE.format(new Date(startMs));
  if (endDate && endDate !== startDate) {
    const endMs = Date.parse(`${endDate}T00:00:00+09:00`);
    if (!Number.isNaN(endMs)) {
      return `${startLabel} 〜 ${JST_FORMATTER_DATE.format(new Date(endMs))}`;
    }
  }
  return startLabel;
}

export function formatJstShort(iso: string | null | undefined): string {
  const ms = parseMs(iso);
  if (ms === null) return '未定';
  return JST_FORMATTER_SHORT_DT.format(new Date(ms));
}

export function formatJstEnd(iso: string | null | undefined, startIso?: string | null): string {
  const ms = parseMs(iso);
  if (ms !== null) return `${JST_FORMATTER_SHORT_DT.format(new Date(ms))} JST`;
  if (parseMs(startIso) !== null) return 'なくなり次第終了';
  return '未定';
}

export function formatJstUpdated(iso: string | null | undefined): string {
  const ms = parseMs(iso);
  if (ms === null) return '未更新';
  return `${JST_FORMATTER_FULL_DT.format(new Date(ms))} JST`;
}

export function getStageStatus(
  stage: TicketStage,
  nowMs: number,
  eventEndDate?: string
): StageStatus {
  const startMs = parseMs(stage.start_at);
  let endMs = parseMs(stage.end_at);

  if (startMs === null && endMs === null) return 'tbd';

  // 若未明确写截止日（如「一般発売 12/5 10:00〜」），以活动举办结束日 23:59:59 JST 作为隐式截止边界
  if (endMs === null && eventEndDate && /^\d{4}-\d{2}-\d{2}$/.test(eventEndDate)) {
    const fallbackEnd = Date.parse(`${eventEndDate}T23:59:59+09:00`);
    if (!Number.isNaN(fallbackEnd)) {
      if (nowMs > fallbackEnd) return 'closed';
      endMs = null; // 活动未结束前不误触发 48h まもなく締切，保持 open
    }
  }

  const HOUR = 3600 * 1000;
  if (startMs !== null && nowMs < startMs) {
    return startMs - nowMs <= 48 * HOUR ? 'upcoming_soon' : 'upcoming';
  }
  if (endMs !== null && nowMs > endMs) {
    return 'closed';
  }
  if (endMs !== null && endMs - nowMs <= 48 * HOUR) {
    return 'closing_soon';
  }
  return 'open';
}

export function formatCountdownJa(targetMs: number, nowMs: number): string {
  const diff = Math.max(0, targetMs - nowMs);
  const totalSec = Math.floor(diff / 1000);
  const days = Math.floor(totalSec / 86400);
  const hours = Math.floor((totalSec % 86400) / 3600);
  const minutes = Math.floor((totalSec % 3600) / 60);
  const seconds = totalSec % 60;

  if (days >= 1) {
    return `あと ${days}日 ${hours}時間 ${String(minutes).padStart(2, '0')}分`;
  }
  if (hours >= 1) {
    return `あと ${hours}時間 ${String(minutes).padStart(2, '0')}分 ${String(seconds).padStart(2, '0')}秒`;
  }
  return `あと ${minutes}分 ${String(seconds).padStart(2, '0')}秒`;
}

export interface PrimaryStageInfo {
  stage: TicketStage | null;
  status: StageStatus;
  countdownPrefix: string;
  countdownText: string;
  nextStartMs: number;
  nextEndMs: number;
}

const STATUS_PRIORITY: Record<StageStatus, number> = {
  closing_soon: 0,
  upcoming_soon: 1,
  open: 2,
  upcoming: 3,
  tbd: 4,
  closed: 5,
};

/** 挑选活动当前最紧迫、最值得关注的票务阶段。 */
export function getPrimaryStageInfo(event: AnimeEvent, nowMs: number): PrimaryStageInfo {
  const stages = event.ticket_stages || [];
  if (stages.length === 0) {
    return {
      stage: null,
      status: 'tbd',
      countdownPrefix: '',
      countdownText: '公式サイトでチケット情報をご確認ください',
      nextStartMs: Number.MAX_SAFE_INTEGER,
      nextEndMs: Number.MAX_SAFE_INTEGER,
    };
  }

  const evEndDate = event.event_end_date || event.event_date;
  let bestStage = stages[0];
  let bestStatus = getStageStatus(bestStage, nowMs, evEndDate);

  for (const st of stages.slice(1)) {
    const status = getStageStatus(st, nowMs, evEndDate);
    if (STATUS_PRIORITY[status] < STATUS_PRIORITY[bestStatus]) {
      bestStage = st;
      bestStatus = status;
    } else if (STATUS_PRIORITY[status] === STATUS_PRIORITY[bestStatus]) {
      const aTime =
        status === 'open' || status === 'closing_soon'
          ? (parseMs(bestStage.end_at) ?? Number.MAX_SAFE_INTEGER)
          : (parseMs(bestStage.start_at) ?? Number.MAX_SAFE_INTEGER);
      const bTime =
        status === 'open' || status === 'closing_soon'
          ? (parseMs(st.end_at) ?? Number.MAX_SAFE_INTEGER)
          : (parseMs(st.start_at) ?? Number.MAX_SAFE_INTEGER);
      if (bTime < aTime) {
        bestStage = st;
        bestStatus = status;
      }
    }
  }

  const startMs = parseMs(bestStage.start_at);
  const endMs = parseMs(bestStage.end_at);

  let countdownPrefix = '';
  let countdownText = '';
  if ((bestStatus === 'upcoming_soon' || bestStatus === 'upcoming') && startMs !== null) {
    countdownPrefix = '受付開始まで';
    countdownText = formatCountdownJa(startMs, nowMs);
  } else if ((bestStatus === 'open' || bestStatus === 'closing_soon') && endMs !== null) {
    countdownPrefix = '受付締切まで';
    countdownText = formatCountdownJa(endMs, nowMs);
  } else if (bestStatus === 'open' && endMs === null) {
    countdownPrefix = '';
    countdownText = '先着・好評受付中（なくなり次第終了）';
  } else if (bestStatus === 'closed') {
    countdownPrefix = '';
    countdownText = 'この受付段階は終了しました';
  } else {
    countdownText = '受付日時未定';
  }

  // 计算排序用的最近开始时间与最近截止时间（仅优先未结束阶段）
  let nextStartMs = Number.MAX_SAFE_INTEGER;
  let nextEndMs = Number.MAX_SAFE_INTEGER;
  for (const st of stages) {
    const s = parseMs(st.start_at);
    const e = parseMs(st.end_at);
    if (s !== null && s >= nowMs && s < nextStartMs) {
      nextStartMs = s;
    }
    if (e !== null && e >= nowMs && e < nextEndMs) {
      nextEndMs = e;
    }
  }
  // 若正在受付中但没有更晚的未开始阶段，使其在「開始が近い順」也排在已结束前面
  if (nextStartMs === Number.MAX_SAFE_INTEGER && (bestStatus === 'open' || bestStatus === 'closing_soon')) {
    nextStartMs = nowMs + 365 * 86400 * 1000;
  }

  return {
    stage: bestStage,
    status: bestStatus,
    countdownPrefix,
    countdownText,
    nextStartMs,
    nextEndMs,
  };
}

export function compareEvents(
  a: AnimeEvent,
  b: AnimeEvent,
  sortMode: SortMode,
  nowMs: number,
  aMatched: boolean,
  bMatched: boolean,
  prioritizeOshi: boolean
): number {
  if (prioritizeOshi && aMatched !== bMatched) {
    return aMatched ? -1 : 1;
  }

  const infoA = getPrimaryStageInfo(a, nowMs);
  const infoB = getPrimaryStageInfo(b, nowMs);

  if (sortMode === 'start_asc') {
    if (infoA.nextStartMs !== infoB.nextStartMs) {
      return infoA.nextStartMs - infoB.nextStartMs;
    }
  } else if (sortMode === 'end_asc') {
    if (infoA.nextEndMs !== infoB.nextEndMs) {
      return infoA.nextEndMs - infoB.nextEndMs;
    }
  }

  const dateA = a.event_date || '9999-12-31';
  const dateB = b.event_date || '9999-12-31';
  if (dateA !== dateB) return dateA.localeCompare(dateB);
  return a.title.localeCompare(b.title, 'ja');
}
