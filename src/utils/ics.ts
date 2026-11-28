import type { AnimeEvent, TicketStage } from '../types';

function escapeIcs(text: string): string {
  return (text || '')
    .replace(/\\/g, '\\\\')
    .replace(/\r?\n/g, '\\n')
    .replace(/,/g, '\\,')
    .replace(/;/g, '\\;');
}

function toJstCompact(iso: string): string | null {
  const ms = Date.parse(iso);
  if (Number.isNaN(ms)) return null;
  // 转成 JST (UTC+9) YYYYMMDDTHHMMSS
  const d = new Date(ms + 9 * 3600 * 1000);
  const pad = (n: number) => String(n).padStart(2, '0');
  return (
    `${d.getUTCFullYear()}${pad(d.getUTCMonth() + 1)}${pad(d.getUTCDate())}` +
    `T${pad(d.getUTCHours())}${pad(d.getUTCMinutes())}${pad(d.getUTCSeconds())}`
  );
}

/** 生成与后端 scripts/ics_generator.py 一致的静态 .ics 文件路径（适配 iPhone PWA Standalone） */
export function getStaticStageIcsPath(eventId: string, stageId?: string): string {
  const raw = stageId ? `${eventId}__${stageId}` : `${eventId}__event`;
  const safe = raw.replace(/[^a-zA-Z0-9_-]/g, '_');
  return `./data/ics/${safe}.ics`;
}

/** 动态生成单阶段 .ics 内容（含受付開始前 1天 / 1小时 / 15分钟 三档提醒） */
export function buildSingleStageIcs(event: AnimeEvent, stage?: TicketStage | null): string {
  const nowUtc = new Date().toISOString().replace(/[-:]/g, '').slice(0, 15) + 'Z';
  const location = `${event.venue} (${event.prefecture})`.trim();
  const url = stage?.url || event.url || '';

  const lines: string[] = [
    'BEGIN:VCALENDAR',
    'VERSION:2.0',
    'PRODID:-//AniEvent JP//Ticket Tracker//JA',
    'CALSCALE:GREGORIAN',
    'METHOD:PUBLISH',
    'X-WR-TIMEZONE:Asia/Tokyo',
    'BEGIN:VTIMEZONE',
    'TZID:Asia/Tokyo',
    'BEGIN:STANDARD',
    'TZOFFSETFROM:+0900',
    'TZOFFSETTO:+0900',
    'TZNAME:JST',
    'DTSTART:19700101T000000',
    'END:STANDARD',
    'END:VTIMEZONE',
    'BEGIN:VEVENT',
    `UID:${event.id}-${stage?.id || 'event'}@anievent.jp`,
    `DTSTAMP:${nowUtc}`,
  ];

  if (stage?.start_at) {
    const startCompact = toJstCompact(stage.start_at);
    const endCompact = toJstCompact(new Date(Date.parse(stage.start_at) + 30 * 60 * 1000).toISOString());
    if (startCompact && endCompact) {
      lines.push(`DTSTART;TZID=Asia/Tokyo:${startCompact}`);
      lines.push(`DTEND;TZID=Asia/Tokyo:${endCompact}`);
      lines.push(`SUMMARY:${escapeIcs(`【受付開始】${event.title}（${stage.name}）`)}`);
    }
  } else {
    const ymd = (event.event_date || '').replace(/-/g, '');
    if (/^\d{8}$/.test(ymd)) {
      lines.push(`DTSTART;VALUE=DATE:${ymd}`);
      lines.push(`SUMMARY:${escapeIcs(`【開催】${event.title}`)}`);
    }
  }

  const desc = [
    `イベント: ${event.title}`,
    stage ? `受付段階: ${stage.name}` : '',
    `開催日: ${event.event_date} ${event.event_time}`,
    `会場: ${location}`,
    url ? `URL: ${url}` : '',
  ]
    .filter(Boolean)
    .join('\n');

  lines.push(
    `LOCATION:${escapeIcs(location)}`,
    `DESCRIPTION:${escapeIcs(desc)}`,
    `URL:${url}`,
    'BEGIN:VALARM',
    'ACTION:DISPLAY',
    'TRIGGER:-P1D',
    `DESCRIPTION:${escapeIcs(`明日受付開始: ${event.title}`)}`,
    'END:VALARM',
    'BEGIN:VALARM',
    'ACTION:DISPLAY',
    'TRIGGER:-PT1H',
    `DESCRIPTION:${escapeIcs(`1時間後に受付開始: ${event.title}`)}`,
    'END:VALARM',
    'BEGIN:VALARM',
    'ACTION:DISPLAY',
    'TRIGGER:-PT15M',
    `DESCRIPTION:${escapeIcs(`まもなく受付開始（15分前）: ${event.title}`)}`,
    'END:VALARM',
    'END:VEVENT',
    'END:VCALENDAR'
  );

  return lines.join('\r\n') + '\r\n';
}

/**
 * 面向 iPhone Safari / Standalone 优化的一键导入日历方法：
 * 优先打开后端构建的真实静态 .ics URL（iOS 会直接弹出原生日历添加界面），
 * 若静态文件不存在则优雅降级为本地动态生成的 .ics 文件下载。
 */
export async function exportToAppleCalendar(
  event: AnimeEvent,
  stage?: TicketStage | null
): Promise<'static' | 'blob'> {
  const staticPath = getStaticStageIcsPath(event.id, stage?.id);
  try {
    const headResp = await fetch(staticPath, { method: 'HEAD' });
    if (headResp.ok) {
      window.location.href = staticPath;
      return 'static';
    }
  } catch {
    // 离线或静态文件未生成时降级为前端动态生成
  }

  const icsContent = buildSingleStageIcs(event, stage);
  const blob = new Blob([icsContent], { type: 'text/calendar;charset=utf-8' });
  const blobUrl = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = blobUrl;
  a.download = `${event.id}-${stage?.id || 'event'}.ics`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  setTimeout(() => URL.revokeObjectURL(blobUrl), 3000);
  return 'blob';
}

export function getCalendarSubscribeUrls(): { httpsUrl: string; webcalUrl: string } {
  const resolved = new URL('./data/calendar.ics', window.location.href).href;
  const webcalUrl = resolved.replace(/^https?:\/\//i, 'webcal://');
  return { httpsUrl: resolved, webcalUrl };
}
