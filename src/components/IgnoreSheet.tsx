import React, { useMemo, useState } from 'react';
import { EyeOff, Plus, Tag, X } from 'lucide-react';
import type { AnimeEvent } from '../types';

interface IgnoreSheetProps {
  event: AnimeEvent | null;
  onClose: () => void;
  onIgnoreSingle: (event: AnimeEvent) => void;
  onIgnoreKeyword: (keyword: string) => void;
}

export const IgnoreSheet: React.FC<IgnoreSheetProps> = ({
  event,
  onClose,
  onIgnoreSingle,
  onIgnoreKeyword,
}) => {
  const [customKw, setCustomKw] = useState('');

  // 从该活动的标签、出演者、标题括号词中提取候选屏蔽关键词
  const suggestedKeywords = useMemo(() => {
    if (!event) return [];
    const set = new Set<string>();
    const quoted = event.title.match(/[『「【]([^』」】]{2,18})[』」】]/g) || [];
    quoted.forEach((q) => set.add(q.slice(1, -1).trim()));
    (event.tags || []).forEach((t) => {
      if (t.length >= 2 && t !== 'アニメイベント' && t !== '声優イベント') set.add(t);
    });
    (event.cast || []).slice(0, 4).forEach((c) => set.add(c));
    if (event.venue && !event.venue.includes('参照') && !event.venue.includes('未定')) {
      set.add(event.venue.slice(0, 16));
    }
    return Array.from(set).slice(0, 10);
  }, [event]);

  if (!event) return null;

  const submitCustom = (e: React.FormEvent) => {
    e.preventDefault();
    const clean = customKw.trim();
    if (!clean) return;
    onIgnoreKeyword(clean);
    setCustomKw('');
    onClose();
  };

  return (
    <div
      className="sheet-backdrop"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label="興味なし設定"
    >
      <div className="sheet-panel sheet-panel--compact" onClick={(e) => e.stopPropagation()}>
        <div className="sheet-handle" />
        <div className="sheet-header">
          <h2>興味なしに設定</h2>
          <button type="button" className="icon-btn" onClick={onClose} aria-label="閉じる">
            <X size={20} />
          </button>
        </div>

        <div className="sheet-content">
          <div className="ignore-target-title">{event.title}</div>

          <button
            type="button"
            className="btn-ignore-single"
            onClick={() => {
              onIgnoreSingle(event);
              onClose();
            }}
          >
            <EyeOff size={16} />
            <span>このイベントのみ非表示（次回更新時もスキップ）</span>
          </button>

          <section className="filter-section">
            <div className="ignore-subhead">
              <Tag size={14} />
              <h3>キーワードでまとめて非表示</h3>
            </div>
            <p className="panel-desc">
              タップした語句を含むイベント（今後の新規取得分も含む）を自動で「興味なし」へ移動します。
            </p>

            {suggestedKeywords.length > 0 && (
              <div className="chip-grid" style={{ marginTop: 8 }}>
                {suggestedKeywords.map((kw) => (
                  <button
                    key={kw}
                    type="button"
                    className="select-chip"
                    onClick={() => {
                      onIgnoreKeyword(kw);
                      onClose();
                    }}
                  >
                    「{kw}」を非表示
                  </button>
                ))}
              </div>
            )}

            <form className="kw-form" style={{ marginTop: 10 }} onSubmit={submitCustom}>
              <input
                type="text"
                className="text-input"
                placeholder="任意の非表示キーワードを入力..."
                value={customKw}
                onChange={(e) => setCustomKw(e.target.value)}
              />
              <button type="submit" className="btn-primary-sm" disabled={!customKw.trim()}>
                <Plus size={15} />
                <span>追加</span>
              </button>
            </form>
          </section>
        </div>
      </div>
    </div>
  );
};
