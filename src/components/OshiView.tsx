import React, { useState } from 'react';
import {
  Check,
  Cloud,
  CloudDownload,
  CloudUpload,
  Copy,
  Download,
  Heart,
  KeyRound,
  Plus,
  Share2,
  Sparkles,
  Upload,
  X,
} from 'lucide-react';
import type { AnimeEvent, UserPreferences } from '../types';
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
  favoriteEvents: AnimeEvent[];
  syncCfg: GitHubSyncConfig;
  syncing: boolean;
  onChangePrefs: (next: UserPreferences) => void;
  onChangeSyncCfg: (next: GitHubSyncConfig) => void;
  onNotify: (msg: string) => void;
  onJumpToEvent: (keyword: string) => void;
}

const PRESET_KEYWORDS = [
  'ラブライブ',
  'BanG Dream',
  'ホロライブ',
  '水瀬いのり',
  '花澤香菜',
  '鬼滅の刃',
  '呪術廻戦',
  'AnimeJapan',
  'アニサマ',
];

export const OshiView: React.FC<OshiViewProps> = ({
  prefs,
  favoriteEvents,
  syncCfg,
  syncing,
  onChangePrefs,
  onChangeSyncCfg,
  onNotify,
  onJumpToEvent,
}) => {
  const [inputKw, setInputKw] = useState('');
  const [importText, setImportText] = useState('');
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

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
      onChangePrefs(restored);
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
    onNotify('設定を復元しました');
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

        <div className="preset-block">
          <span className="preset-label">定番キーワードから追加：</span>
          <div className="preset-chips">
            {PRESET_KEYWORDS.filter((k) => !prefs.keywords.includes(k)).map((kw) => (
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
      </section>

      {/* 2. 收藏的活动（同样参与推送与月历，且被「興味なし」自动排除） */}
      <section className="panel-card">
        <div className="panel-title">
          <Heart size={18} />
          <h2>お気に入りイベント（{favoriteEvents.length}件）</h2>
        </div>
        <p className="panel-desc">
          お気に入り登録したイベントもカレンダー表示・QQ/Bark通知の対象になります（「興味なし」が最優先で除外されます）。
        </p>
        {favoriteEvents.length === 0 ? (
          <div className="empty-hint">イベントを展開してハートアイコンから登録できます</div>
        ) : (
          <ul className="fav-list">
            {favoriteEvents.map((ev) => (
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
        )}
      </section>

      {/* 3. 手机端一键直连云端同步（Token 仅存本机，多人共享链接互不干扰） */}
      <section className="panel-card">
        <div className="panel-title">
          <Cloud size={18} />
          <h2>通知設定ワンタップ同期（自分専用）</h2>
        </div>
        <p className="panel-desc">
          この端末だけに GitHub トークンを保存すると、マイ推し・お気に入り・興味なしをワンタップ（または自動）で通知設定へ反映できます。友達とURLを共有してもトークンのない端末とは一切干渉しません。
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
      </section>

      {/* 4. 折叠收起：给无 Token 的朋友使用的手动备份/导入与 JSON 复制 */}
      <details className="panel-card panel-details">
        <summary className="panel-details__summary">
          その他のバックアップ・手動同期（友人共有・機種変更向け）
        </summary>
        <div className="panel-details__body">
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
                    'バックアップコードをコピーしました'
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
