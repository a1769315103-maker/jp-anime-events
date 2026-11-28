import React, { useMemo, useState } from 'react';
import {
  Check,
  ChevronDown,
  Cloud,
  CloudDownload,
  CloudUpload,
  Copy,
  Download,
  ExternalLink,
  HardDrive,
  Heart,
  History,
  KeyRound,
  Plus,
  RefreshCw,
  Share2,
  Sparkles,
  Trash2,
  Upload,
  X,
} from 'lucide-react';
import type {
  AnimeEvent,
  AttendanceStatus,
  FavoriteSnapshot,
  UserPreferences,
} from '../types';
import {
  buildWatchlistJson,
  decodeBackupCode,
  encodeBackupCode,
} from '../utils/storage';
import {
  pullWatchlistFromGitHub,
  pushWatchlistToGitHub,
  type GitHubSyncConfig,
} from '../utils/githubSync';

interface OshiViewProps {
  prefs: UserPreferences;
  allEvents: AnimeEvent[];
  upcomingFavorites: AnimeEvent[];
  pastFavorites: FavoriteSnapshot[];
  syncCfg: GitHubSyncConfig;
  syncing: boolean;
  onChangePrefs: (next: UserPreferences) => void;
  onUpdateSnapshot: (eventId: string, patch: Partial<FavoriteSnapshot>) => void;
  onRemovePastFavorite: (eventId: string) => void;
  onChangeSyncCfg: (next: GitHubSyncConfig) => void;
  onNotify: (msg: string) => void;
  onJumpToEvent: (keyword: string) => void;
}

const GENERIC_SKIP_TAGS = new Set([
  'アニメイベント',
  '声優イベント',
  'アニメ展示会',
  '総合イベント',
  'チケットぴあ',
  'SPICE',
  'コミックナタリー',
  'アニメ！アニメ！',
  'ライブ',
  'トークショー',
  '上映会',
  '展示',
  '舞台挨拶',
]);

const ATTENDANCE_OPTIONS: { value: AttendanceStatus; label: string }[] = [
  { value: 'attended', label: '参戦済み' },
  { value: 'streamed', label: '配信視聴' },
  { value: 'skipped', label: '見送り' },
];

export const OshiView: React.FC<OshiViewProps> = ({
  prefs,
  allEvents,
  upcomingFavorites,
  pastFavorites,
  syncCfg,
  syncing,
  onChangePrefs,
  onUpdateSnapshot,
  onRemovePastFavorite,
  onChangeSyncCfg,
  onNotify,
  onJumpToEvent,
}) => {
  const [inputKw, setInputKw] = useState('');
  const [importText, setImportText] = useState('');
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [favTab, setFavTab] = useState<'upcoming' | 'past'>('upcoming');
  // 每次打开应用生成随机种子，也可手动点刷新换一批推荐词
  const [shuffleSeed, setShuffleSeed] = useState(() => Math.random());

  // 从当前真实抓取的日本活动 tags + cast 中动态随机抽 8 个推荐词
  const randomSuggestions = useMemo(() => {
    const pool = new Set<string>();
    for (const ev of allEvents) {
      for (const t of ev.tags || []) {
        const clean = t.trim();
        if (clean.length >= 2 && clean.length <= 16 && !GENERIC_SKIP_TAGS.has(clean)) {
          pool.add(clean);
        }
      }
      for (const c of ev.cast || []) {
        const clean = c.trim();
        if (clean.length >= 2 && clean.length <= 14 && !GENERIC_SKIP_TAGS.has(clean)) {
          pool.add(clean);
        }
      }
    }
    const candidates = Array.from(pool).filter((k) => !prefs.keywords.includes(k));
    // Fisher-Yates 洗牌（依赖 shuffleSeed，每次打开或点换一批都会随机刷新）
    let s = Math.floor(shuffleSeed * 1_000_000) || 1;
    const nextRand = () => {
      s = (s * 1664525 + 1013904223) % 4294967296;
      return s / 4294967296;
    };
    for (let i = candidates.length - 1; i > 0; i--) {
      const j = Math.floor(nextRand() * (i + 1));
      [candidates[i], candidates[j]] = [candidates[j], candidates[i]];
    }
    return candidates.slice(0, 8);
  }, [allEvents, prefs.keywords, shuffleSeed]);

  const stats = useMemo(() => {
    let attended = 0;
    let streamed = 0;
    for (const s of pastFavorites) {
      if (s.attendance === 'attended') attended++;
      else if (s.attendance === 'streamed') streamed++;
    }
    return { attended, streamed };
  }, [pastFavorites]);

  const addKeyword = (kw: string) => {
    const clean = kw.trim();
    if (!clean) return;
    if (prefs.keywords.includes(clean)) {
      onNotify(`「${clean}」は既に登録されています`);
      return;
    }
    onChangePrefs({ ...prefs, keywords: [...prefs.keywords, clean] });
    setInputKw('');
    onNotify(`マイ推しに「${clean}」を追加しました`);
  };

  const removeKeyword = (kw: string) => {
    onChangePrefs({
      ...prefs,
      keywords: prefs.keywords.filter((k) => k !== kw),
    });
  };

  const handleManualPush = async () => {
    setBusy(true);
    try {
      const ts = await pushWatchlistToGitHub(syncCfg, prefs);
      onChangeSyncCfg({ ...syncCfg, lastSyncedAt: ts });
      onNotify('クラウド（通知設定）へ同期しました！');
    } catch (err) {
      onNotify(err instanceof Error ? err.message : '同期に失敗しました');
    } finally {
      setBusy(false);
    }
  };

  const handlePull = async () => {
    setBusy(true);
    try {
      const restored = await pullWatchlistFromGitHub(syncCfg);
      onChangePrefs({
        ...restored,
        seenEventIds: prefs.seenEventIds,
        forcedNewEventIds: prefs.forcedNewEventIds,
        favoriteSnapshots: { ...prefs.favoriteSnapshots, ...restored.favoriteSnapshots },
      });
      onNotify('クラウドから最新の推し・お気に入り・興味なし設定を復元しました');
    } catch (err) {
      onNotify(err instanceof Error ? err.message : '復元に失敗しました');
    } finally {
      setBusy(false);
    }
  };

  const copyText = async (text: string, key: string, successMsg: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedKey(key);
      onNotify(successMsg);
      setTimeout(() => setCopiedKey(null), 2000);
    } catch {
      onNotify('クリップボードへのコピーに失敗しました');
    }
  };

  const handleImport = () => {
    const parsed = decodeBackupCode(importText);
    if (!parsed) {
      onNotify('バックアップコードまたはJSONの形式が正しくありません');
      return;
    }
    onChangePrefs(parsed);
    setImportText('');
    onNotify('設定と振り返り履歴を復元しました');
  };

  const hasToken = Boolean(syncCfg.token.trim());

  return (
    <div className="oshi-view">
      {/* 1. マイ推し关键词管理 */}
      <section className="panel-card">
        <div className="panel-title">
          <Sparkles size={18} />
          <h2>マイ推しキーワード</h2>
        </div>
        <p className="panel-desc">
          作品・漫画・声優・歌手を登録すると、タイトル・出演者・詳細からあいまい検出し、先頭表示とカレンダー反映・通知の対象になります。
        </p>

        <form
          className="kw-form"
          onSubmit={(e) => {
            e.preventDefault();
            addKeyword(inputKw);
          }}
        >
          <input
            type="text"
            className="text-input"
            placeholder="例：水瀬いのり、鬼滅の刃、ラブライブ..."
            value={inputKw}
            onChange={(e) => setInputKw(e.target.value)}
          />
          <button type="submit" className="btn-primary-sm">
            <Plus size={16} />
            <span>追加</span>
          </button>
        </form>

        {prefs.keywords.length > 0 ? (
          <div className="oshi-tags">
            {prefs.keywords.map((kw) => (
              <span key={kw} className="oshi-tag">
                <button
                  type="button"
                  className="oshi-tag__text"
                  onClick={() => onJumpToEvent(kw)}
                >
                  {kw}
                </button>
                <button
                  type="button"
                  className="oshi-tag__del"
                  onClick={() => removeKeyword(kw)}
                  aria-label={`${kw}を削除`}
                >
                  <X size={13} />
                </button>
              </span>
            ))}
          </div>
        ) : (
          <div className="empty-hint">まだキーワードが登録されていません</div>
        )}

        {randomSuggestions.length > 0 && (
          <div className="preset-block">
            <div className="preset-head">
              <span className="preset-label">開催予定からランダム提案：</span>
              <button
                type="button"
                className="preset-shuffle-btn"
                onClick={() => setShuffleSeed(Math.random())}
              >
                <RefreshCw size={11} />
                <span>シャッフル</span>
              </button>
            </div>
            <div className="preset-chips">
              {randomSuggestions.map((kw) => (
                <button
                  key={kw}
                  type="button"
                  className="preset-chip"
                  onClick={() => addKeyword(kw)}
                >
                  + {kw}
                </button>
              ))}
            </div>
          </div>
        )}
      </section>

      {/* 2. お気に入り（開催予定 + 終了後の永久振り返りログ） */}
      <section className="panel-card">
        <div className="panel-title">
          <Heart size={18} />
          <h2>お気に入り＆参戦振り返り</h2>
        </div>

        <div className="subtab-row">
          <button
            type="button"
            className={`subtab-btn ${favTab === 'upcoming' ? 'subtab-btn--active' : ''}`}
            onClick={() => setFavTab('upcoming')}
          >
            開催予定（{upcomingFavorites.length}）
          </button>
          <button
            type="button"
            className={`subtab-btn ${favTab === 'past' ? 'subtab-btn--active' : ''}`}
            onClick={() => setFavTab('past')}
          >
            <History size={13} />
            <span>終了・振り返り（{pastFavorites.length}）</span>
          </button>
        </div>

        {favTab === 'upcoming' ? (
          upcomingFavorites.length === 0 ? (
            <div className="empty-hint">
              イベントを展開してハートアイコンを押すと、通知対象＆終了後の振り返り履歴に自動保存されます。
            </div>
          ) : (
            <ul className="fav-list">
              {upcomingFavorites.map((ev) => (
                <li key={ev.id} className="fav-list__item">
                  <div>
                    <div className="fav-list__title">{ev.title}</div>
                    <div className="fav-list__sub">
                      {ev.event_date} ・ {ev.prefecture} {ev.venue}
                    </div>
                  </div>
                  <button
                    type="button"
                    className="btn-mini"
                    onClick={() => onJumpToEvent(ev.title.slice(0, 12))}
                  >
                    表示
                  </button>
                </li>
              ))}
            </ul>
          )
        ) : (
          <div className="review-section">
            {pastFavorites.length > 0 && (
              <div className="review-stats">
                <span>参戦済み <strong>{stats.attended}</strong> 件</span>
                <span>・</span>
                <span>配信視聴 <strong>{stats.streamed}</strong> 件</span>
                <span>・</span>
                <span>記録合計 <strong>{pastFavorites.length}</strong> 件</span>
              </div>
            )}

            {pastFavorites.length === 0 ? (
              <div className="empty-hint">
                お気に入り登録したイベントの開催日が過ぎると、自動的にここへ永久保存され、参戦記録や感想メモを残せます。
              </div>
            ) : (
              <div className="review-list">
                {pastFavorites.map((snap) => (
                  <div key={snap.id} className="review-card">
                    <div className="review-card__top">
                      <div className="review-card__title">{snap.title}</div>
                      <button
                        type="button"
                        className="banner-icon-btn"
                        onClick={() => onRemovePastFavorite(snap.id)}
                        aria-label="振り返りから削除"
                        title="履歴から削除"
                      >
                        <Trash2 size={14} />
                      </button>
                    </div>
                    <div className="fav-list__sub">
                      {snap.event_date} ・ {snap.prefecture} {snap.venue}
                    </div>

                    <div className="attendance-pills">
                      {ATTENDANCE_OPTIONS.map((opt) => (
                        <button
                          key={opt.value}
                          type="button"
                          className={`att-pill ${
                            snap.attendance === opt.value ? `att-pill--${opt.value}` : ''
                          }`}
                          onClick={() => onUpdateSnapshot(snap.id, { attendance: opt.value })}
                        >
                          {opt.label}
                        </button>
                      ))}
                      {snap.url && (
                        <a
                          href={snap.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="att-link"
                        >
                          公式 <ExternalLink size={11} />
                        </a>
                      )}
                    </div>

                    <textarea
                      className="text-area review-memo"
                      rows={2}
                      placeholder="一言メモ（座席、神セトリ、推しのMCなど）..."
                      value={snap.memo}
                      onChange={(e) => onUpdateSnapshot(snap.id, { memo: e.target.value })}
                    />
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </section>

      {/* 3. 折叠收起：手机端自动云端同步（标题字体与上方所有卡片完全统一） */}
      <details className="panel-card panel-details">
        <summary className="panel-details__summary">
          <div className="panel-title">
            <Cloud size={18} />
            <h2>通知設定ワンタップ同期</h2>
          </div>
          <div className="details-right">
            <span className={`sync-status-pill ${hasToken && syncCfg.autoSync ? 'sync-status-pill--on' : ''}`}>
              {hasToken ? (syncCfg.autoSync ? '自動同期 ON' : '設定済み') : '未設定'}
            </span>
            <ChevronDown size={16} className="details-chevron" />
          </div>
        </summary>

        <div className="panel-details__body">
          <p className="panel-desc">
            この端末だけに GitHub トークンを保存すると、マイ推し・お気に入り・興味なしを自動で通知設定へ反映します。友達とURLを共有しても一切干渉しません。
          </p>

          <div className="sync-field">
            <label className="import-label" htmlFor="gh-token-input">
              <KeyRound size={12} style={{ verticalAlign: '-2px', marginRight: 4 }} />
              GitHub Fine-grained Token（この端末内のみ保存）
            </label>
            <input
              id="gh-token-input"
              type="password"
              className="text-input"
              placeholder="github_pat_...（未設定時はローカル専用動作）"
              value={syncCfg.token}
              onChange={(e) => onChangeSyncCfg({ ...syncCfg, token: e.target.value })}
            />
          </div>

          <label className="switch-row">
            <span>変更時に自動でクラウド同期する</span>
            <input
              type="checkbox"
              checked={syncCfg.autoSync}
              disabled={!hasToken}
              onChange={(e) => onChangeSyncCfg({ ...syncCfg, autoSync: e.target.checked })}
            />
          </label>

          <div className="action-row-2">
            <button
              type="button"
              className="btn-sync-primary"
              style={{ height: 40, fontSize: 13 }}
              disabled={!hasToken || busy || syncing}
              onClick={handleManualPush}
            >
              <CloudUpload size={15} />
              <span>{busy || syncing ? '同期中...' : '今すぐ同期'}</span>
            </button>
            <button
              type="button"
              className="btn-outline"
              disabled={busy || syncing}
              onClick={handlePull}
            >
              <CloudDownload size={15} />
              <span>クラウドから復元</span>
            </button>
          </div>

          {syncCfg.lastSyncedAt && (
            <div className="meta-foot">
              最終同期：{new Date(syncCfg.lastSyncedAt).toLocaleString('ja-JP')}
            </div>
          )}
        </div>
      </details>

      {/* 4. 折叠收起：手动备份与导入（标题字体与上方卡片完全统一） */}
      <details className="panel-card panel-details">
        <summary className="panel-details__summary">
          <div className="panel-title">
            <HardDrive size={18} />
            <h2>その他のバックアップ・手動同期</h2>
          </div>
          <ChevronDown size={16} className="details-chevron" />
        </summary>
        <div className="panel-details__body">
          <p className="panel-desc">
            トークンを使わない友人との共有や、機種変更・キャッシュ消去に備えた手動バックアップ用です。
          </p>
          <div className="action-stack">
            <button
              type="button"
              className="btn-outline btn-full"
              onClick={() =>
                copyText(
                  buildWatchlistJson(prefs),
                  'watchlist',
                  'watchlist.json の内容をコピーしました'
                )
              }
            >
              {copiedKey === 'watchlist' ? <Check size={15} /> : <Copy size={15} />}
              <span>watchlist.json を手動コピー</span>
            </button>

            <div className="action-row-2">
              <button
                type="button"
                className="btn-outline"
                onClick={() =>
                  copyText(
                    encodeBackupCode(prefs),
                    'backup',
                    'バックアップコードをコピーしました（振り返りメモ含む）'
                  )
                }
              >
                {copiedKey === 'backup' ? <Check size={15} /> : <Download size={15} />}
                <span>バックアップコード</span>
              </button>
              <button
                type="button"
                className="btn-outline"
                onClick={() => {
                  const base = window.location.href.split('#')[0];
                  const link = `${base}#config=${encodeURIComponent(encodeBackupCode(prefs))}`;
                  copyText(link, 'link', '復元用リンクをコピーしました');
                }}
              >
                {copiedKey === 'link' ? <Check size={15} /> : <Share2 size={15} />}
                <span>復元リンク</span>
              </button>
            </div>
          </div>

          <div className="import-box">
            <label htmlFor="backup-import-input" className="import-label">
              バックアップコード／JSON から復元
            </label>
            <textarea
              id="backup-import-input"
              className="text-area"
              rows={3}
              placeholder="ANIEVENT1:... または JSON を貼り付け"
              value={importText}
              onChange={(e) => setImportText(e.target.value)}
            />
            <button
              type="button"
              className="btn-outline btn-full"
              onClick={handleImport}
              disabled={!importText.trim()}
            >
              <Upload size={15} />
              <span>設定をインポートする</span>
            </button>
          </div>
        </div>
      </details>
    </div>
  );
};
