import type { AnimeEvent, UserPreferences } from '../types';

/** 常见动漫/声优/IP 别名词典（支持日英简称与读音互通） */
const ALIAS_GROUPS: string[][] = [
  ['水瀬いのり', 'inoriminase', 'みなせいのり'],
  ['花澤香菜', 'hanazawakana', 'はなざわかな'],
  ['東山奈央', 'toyamanao', 'とうやまなお'],
  ['南條愛乃', 'nanjolno', 'なんじょうよしの'],
  ['内田真礼', 'uchidamaaya', 'うちだまあや'],
  ['宮野真守', 'miyanomamoru', 'みやのまもる'],
  ['水樹奈々', 'mizukinana', 'みずきなな'],
  ['古川慎', 'furukawamakoto', 'ふるかわまこと'],
  ['ラブライブ', 'lovelive', 'らぶらいぶ'],
  ['バンドリ', 'bangdream', 'ばんどり'],
  ['ホロライブ', 'hololive', 'ほろらいぶ'],
  ['にじさんじ', 'nijisanji', 'ニジサンジ'],
  ['ブルーアーカイブ', 'ブルアカ', 'bluearchive'],
  ['アイドルマスター', 'アイマス', 'idolmaster'],
  ['プロジェクトセカイ', 'プロセカ', 'proseka'],
  ['初音ミク', 'ボカロ', 'hatsunemiku'],
  ['鬼滅の刃', '鬼滅', 'kimetsu'],
  ['呪術廻戦', '呪術', 'jujutsu'],
  ['アニメジャパン', 'animejapan'],
  ['アニサマ', 'animelosummerlive', 'アニメロサマーライブ'],
  ['ウマ娘', 'umamusume', 'うまむすめ'],
  ['チェンソーマン', 'chainsawman'],
  ['推しの子', 'oshinoko'],
  ['葬送のフリーレン', 'フリーレン', 'frieren'],
];

/** 将片假名统一转为平假名 */
export function toHiragana(text: string): string {
  let out = '';
  for (let i = 0; i < text.length; i++) {
    const code = text.charCodeAt(i);
    if (code >= 0x30a1 && code <= 0x30f6) {
      out += String.fromCharCode(code - 0x60);
    } else {
      out += text[i];
    }
  }
  return out;
}

/** 规范化文本：NFKC全半角统一、转小写、片假名转平假名、去除空格与常见符号 */
export function normalizeForMatch(text: string): string {
  if (!text) return '';
  return toHiragana(text.normalize('NFKC').toLowerCase()).replace(
    /[\s・･!！?？「」『』【】[\]()（）\-ー―_.,、。:：/／&＆☆★♪♡]+/g,
    ''
  );
}

/** 生成用于跨次数据更新防回流的活动标题指纹 */
export function getTitleFingerprint(title: string): string {
  return normalizeForMatch(title).slice(0, 36);
}

const NORMALIZED_ALIAS_GROUPS = ALIAS_GROUPS.map((g) => g.map((item) => normalizeForMatch(item)));

export function expandAliases(keyword: string): string[] {
  const base = normalizeForMatch(keyword);
  if (!base) return [];
  const set = new Set<string>([base]);
  for (const group of NORMALIZED_ALIAS_GROUPS) {
    if (group.some((item) => base === item || (base.length >= 3 && (base.includes(item) || item.includes(base))))) {
      group.forEach((item) => set.add(item));
    }
  }
  return Array.from(set);
}

/** 判断两段短字符串编辑距离是否 <= 1（极速早退实现，适合前端实时过滤） */
function isEditDistanceAtMostOne(a: string, b: string): boolean {
  const la = a.length;
  const lb = b.length;
  if (Math.abs(la - lb) > 1) return false;
  let i = 0;
  let j = 0;
  let diffs = 0;
  while (i < la && j < lb) {
    if (a[i] === b[j]) {
      i++;
      j++;
    } else {
      diffs++;
      if (diffs > 1) return false;
      if (la > lb) {
        i++;
      } else if (lb > la) {
        j++;
      } else {
        i++;
        j++;
      }
    }
  }
  if (i < la || j < lb) diffs++;
  return diffs <= 1;
}

/**
 * 前端均衡智能模糊匹配：
 * 1) 规范化精确包含（忽略全半角/大小写/空格标点，平片假名互通）
 * 2) 别名词典互通（水瀬いのり ↔ Inori Minase 等）
 * 3) 对长度 >= 4 的关键词支持 1 字容错滑动窗口模糊匹配
 */
export function fuzzyIncludes(haystackNorm: string, query: string): boolean {
  if (!haystackNorm || !query.trim()) return false;
  const variants = expandAliases(query);
  for (const v of variants) {
    if (!v) continue;
    if (haystackNorm.includes(v)) return true;
  }

  // 1 字编辑距离容错（仅对长度 >= 4 的词启用，避免 2-3 字短词误命中）
  const base = normalizeForMatch(query);
  if (base.length >= 4 && haystackNorm.length >= base.length - 1) {
    const len = base.length;
    const maxStart = Math.min(haystackNorm.length - (len - 1), 320);
    for (let i = 0; i <= maxStart; i++) {
      // 首字符或次字符至少有一个对齐才进一步校验，保证极快性能
      if (haystackNorm[i] !== base[0] && haystackNorm[i] !== base[1] && haystackNorm[i + 1] !== base[0]) {
        continue;
      }
      if (
        (i + len <= haystackNorm.length && isEditDistanceAtMostOne(haystackNorm.slice(i, i + len), base)) ||
        (i + len - 1 <= haystackNorm.length && isEditDistanceAtMostOne(haystackNorm.slice(i, i + len - 1), base)) ||
        (i + len + 1 <= haystackNorm.length && isEditDistanceAtMostOne(haystackNorm.slice(i, i + len + 1), base))
      ) {
        return true;
      }
    }
  }
  return false;
}

export interface OshiMatchResult {
  keywords: string[];
  sources: string[]; // 'タイトル' | '出演者' | '詳細'
}

/** 深度检索标题、出演者(cast)、标签、场馆、详情正文，并执行前端均衡智能模糊识别 */
export function matchEventWithOshi(event: AnimeEvent, keywords: string[]): OshiMatchResult {
  if (!keywords.length) return { keywords: [], sources: [] };

  const titleNorm = normalizeForMatch(event.title);
  const castNorm = normalizeForMatch((event.cast || []).join(' '));
  const detailNorm = normalizeForMatch(
    [event.venue, event.prefecture, event.summary, event.search_text || '', ...(event.tags || [])].join(' ')
  );

  const matchedKws: string[] = [];
  const sourceSet = new Set<string>();

  for (const kw of keywords) {
    if (!kw.trim()) continue;
    let hit = false;
    if (fuzzyIncludes(titleNorm, kw)) {
      hit = true;
      sourceSet.add('タイトル');
    }
    if (castNorm && fuzzyIncludes(castNorm, kw)) {
      hit = true;
      sourceSet.add('出演者');
    }
    if (!hit && detailNorm && fuzzyIncludes(detailNorm, kw)) {
      hit = true;
      sourceSet.add('詳細');
    }
    if (hit) matchedKws.push(kw);
  }

  return { keywords: matchedKws, sources: Array.from(sourceSet) };
}

/** 判断活动是否命中自由搜索框（同样支持详情页、出演者与模糊匹配） */
export function matchEventWithSearch(event: AnimeEvent, query: string): boolean {
  if (!query.trim()) return true;
  const combinedNorm = normalizeForMatch(
    [
      event.title,
      event.venue,
      event.prefecture,
      event.region,
      event.summary,
      event.search_text || '',
      ...(event.cast || []),
      ...(event.tags || []),
    ].join(' ')
  );
  // 支持空格分隔的多词 AND 搜索
  const parts = query.trim().split(/\s+/).filter(Boolean);
  return parts.every((part) => fuzzyIncludes(combinedNorm, part));
}

export interface IgnoreReason {
  type: 'event' | 'keyword';
  value: string;
}

/** 判断活动是否处于本地「興味なし」状态（数据更新后依然稳定略过） */
export function getEventIgnoreReason(
  event: AnimeEvent,
  prefs: UserPreferences
): IgnoreReason | null {
  if (prefs.ignoredEventIds.includes(event.id)) {
    return { type: 'event', value: event.id };
  }
  const fp = getTitleFingerprint(event.title);
  if (fp && prefs.ignoredTitleKeys.includes(fp)) {
    return { type: 'event', value: fp };
  }
  if (prefs.ignoredKeywords.length > 0) {
    const combinedNorm = normalizeForMatch(
      [
        event.title,
        event.venue,
        event.summary,
        event.search_text || '',
        ...(event.cast || []),
        ...(event.tags || []),
      ].join(' ')
    );
    for (const kw of prefs.ignoredKeywords) {
      if (kw.trim() && fuzzyIncludes(combinedNorm, kw)) {
        return { type: 'keyword', value: kw };
      }
    }
  }
  return null;
}
