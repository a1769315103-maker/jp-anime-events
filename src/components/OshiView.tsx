import React, { useState } from 'react';
import {
  Check,
  Copy,
  Download,
  Heart,
  Plus,
  Share2,
  Sparkles,
  Upload,
  X,
} from 'lucide-react';
import { JAPAN_REGIONS, type AnimeEvent, type UserPreferences } from '../types';
import {
  buildWatchlistJson,
  decodeBackupCode,
  encodeBackupCode,
} from '../utils/storage';

interface OshiViewProps {
  prefs: UserPreferences;
  favoriteEvents: AnimeEvent[];
  onChangePrefs: (next: UserPreferences) => void;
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
  onChangePrefs,
  onNotify,
  onJumpToEvent,
}) => {
  const [inputKw, setInputKw] = useState('');
  const [importText, setImportText] = useState('');
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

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

  const toggleRegion = (region: string) => {
    const exists = prefs.regions.includes(region);
    onChangePrefs({
      ...prefs,
      regions: exists
        ? prefs.regions.filter((r) => r !== region)
        : [...prefs.regions, region],
    });
  };

  const copyText = async (text: string, key: string, successMsg: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedKey(key);
      onNotify(successMsg);
      setTimeout(() => setCopiedKey(null), 2000);
    } catch {
      onNotify('クリップボードへのコピーに失敗しました。手動で選択してコピーしてください');
    }
  };

  const handleCopyBackup = () => {
    const code = encodeBackupCode(prefs);
    copyText(code, 'backup', 'バックアップコードをコピーしました');
  };

  const handleCopyShareConfigLink = () => {
    const code = encodeBackupCode(prefs);
    const base = window.location.href.split('#')[0];
    const link = `${base}#config=${encodeURIComponent(code)}`;
    copyText(link, 'link', '復元用リンクをコピーしました（メモ帳などに保存してください）');
  };

  const handleCopyWatchlist = () => {
    const jsonText = buildWatchlistJson(prefs);
    copyText(
      jsonText,
      'watchlist',
      'watchlist.json の内容をコピーしました。GitHubに貼り付けて通知を更新できます'
    );
  };

  const handleImport = () => {
    const parsed = decodeBackupCode(importText);
    if (!parsed) {
      onNotify('バックアップコードまたはJSONの形式が正しくありません');
      return;
    }
    onChangePrefs(parsed);
    setImportText('');
    onNotify('マイ推し設定を復元しました');
  };

  return (
    <div className="oshi-view">
      {/* マイ推し关键词管理 */}
      <section className="panel-card">
        <div className="panel-title">
          <Sparkles size={18} />
          <h2>マイ推しキーワード</h2>
        </div>
        <p className="panel-desc">
          作品名・漫画名・声優・アーティストを登録すると、一致するイベントが一覧の先頭に優先表示されます。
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

      {/* 关注地区 */}
      <section className="panel-card">
        <h2 className="panel-subtitle">よく行くエリア（任意）</h2>
        <p className="panel-desc">
          未選択の場合は全国が対象になります。通知用 watchlist.json にも反映されます。
        </p>
        <div className="chip-grid">
          {JAPAN_REGIONS.map(({ region }) => {
            const active = prefs.regions.includes(region);
            return (
              <button
                key={region}
                type="button"
                className={`select-chip ${active ? 'select-chip--active' : ''}`}
                onClick={() => toggleRegion(region)}
              >
                {region}
              </button>
            );
          })}
        </div>
      </section>

      {/* 收藏的活动 */}
      <section className="panel-card">
        <div className="panel-title">
          <Heart size={18} />
          <h2>お気に入りイベント（{favoriteEvents.length}件）</h2>
        </div>
        {favoriteEvents.length === 0 ? (
          <div className="empty-hint">イベントカードのハートアイコンから保存できます</div>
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

      {/* GitHub 后台主动推送同步 + 本地备份导出/导入 */}
      <section className="panel-card">
        <h2 className="panel-subtitle">通知同期＆バックアップ</h2>
        <p className="panel-desc">
          この端末のローカル設定をそのまま GitHub の自動通知（QQボット / Bark）へ反映したり、機種変更・キャッシュ消去に備えてバックアップできます。
        </p>

        <div className="action-stack">
          <button type="button" className="btn-sync-primary" onClick={handleCopyWatchlist}>
            {copiedKey === 'watchlist' ? <Check size={16} /> : <Copy size={16} />}
            <span>GitHub通知用 watchlist.json をコピー</span>
          </button>

          <div className="action-row-2">
            <button type="button" className="btn-outline" onClick={handleCopyBackup}>
              {copiedKey === 'backup' ? <Check size={15} /> : <Download size={15} />}
              <span>バックアップコード</span>
            </button>
            <button type="button" className="btn-outline" onClick={handleCopyShareConfigLink}>
              {copiedKey === 'link' ? <Check size={15} /> : <Share2 size={15} />}
              <span>復元リンクをコピー</span>
            </button>
          </div>
        </div>

        <div className="import-box">
          <label htmlFor="backup-import-input" className="import-label">
            バックアップコード／watchlist.json から復元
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
      </section>
    </div>
  );
};
