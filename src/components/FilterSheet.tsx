import React from 'react';
import { RotateCcw, X } from 'lucide-react';
import {
  CATEGORY_LABELS,
  JAPAN_REGIONS,
  type EventCategory,
} from '../types';

interface FilterSheetProps {
  open: boolean;
  selectedCategories: EventCategory[];
  selectedPrefectures: string[];
  onlyOpenOrSoon: boolean;
  onToggleCategory: (cat: EventCategory) => void;
  onTogglePrefecture: (pref: string) => void;
  onToggleRegionAll: (prefs: string[]) => void;
  onToggleOnlyOpenOrSoon: () => void;
  onReset: () => void;
  onClose: () => void;
  resultCount: number;
  hasOtherEvents?: boolean;
}

const CORE_CATEGORIES: EventCategory[] = [
  'live',
  'seiyu',
  'stage',
  'movie',
  'exhibition',
  'figure',
];

export const FilterSheet: React.FC<FilterSheetProps> = ({
  open,
  selectedCategories,
  selectedPrefectures,
  onlyOpenOrSoon,
  onToggleCategory,
  onTogglePrefecture,
  onToggleRegionAll,
  onToggleOnlyOpenOrSoon,
  onReset,
  onClose,
  resultCount,
  hasOtherEvents = false,
}) => {
  if (!open) return null;

  const visibleCategories: EventCategory[] = hasOtherEvents
    ? [...CORE_CATEGORIES, 'other']
    : CORE_CATEGORIES;

  return (
    <div className="sheet-backdrop" onClick={onClose} role="dialog" aria-modal="true" aria-label="絞り込み条件">
      <div className="sheet-panel" onClick={(e) => e.stopPropagation()}>
        <div className="sheet-handle" />
        <div className="sheet-header">
          <h2>絞り込み条件</h2>
          <button type="button" className="icon-btn" onClick={onClose} aria-label="閉じる">
            <X size={20} />
          </button>
        </div>

        <div className="sheet-content">
          {/* 活动分类 */}
          <section className="filter-section">
            <h3>イベント種別</h3>
            <div className="chip-grid">
              {visibleCategories.map((cat) => {
                const active = selectedCategories.includes(cat);
                return (
                  <button
                    key={cat}
                    type="button"
                    className={`select-chip ${active ? 'select-chip--active' : ''}`}
                    onClick={() => onToggleCategory(cat)}
                  >
                    {CATEGORY_LABELS[cat]}
                  </button>
                );
              })}
            </div>
          </section>

          {/* 受付状态快速过滤 */}
          <section className="filter-section">
            <h3>受付状況</h3>
            <label className="switch-row">
              <span>受付中・まもなく開始のみ表示</span>
              <input
                type="checkbox"
                checked={onlyOpenOrSoon}
                onChange={onToggleOnlyOpenOrSoon}
              />
            </label>
          </section>

          {/* 日本 8 大地方 + 47 都道府県 */}
          <section className="filter-section">
            <div className="section-head-row">
              <h3>開催エリア（8地方・47都道府県）</h3>
              {selectedPrefectures.length > 0 && (
                <span className="selected-count">{selectedPrefectures.length}件選択中</span>
              )}
            </div>

            <div className="region-groups">
              {JAPAN_REGIONS.map(({ region, prefectures }) => {
                const allSelected = prefectures.every((p) => selectedPrefectures.includes(p));
                return (
                  <div key={region} className="region-block">
                    <div className="region-block__head">
                      <span className="region-block__title">{region}</span>
                      <button
                        type="button"
                        className="region-all-btn"
                        onClick={() => onToggleRegionAll(prefectures)}
                      >
                        {allSelected ? 'すべて解除' : `${region}を一括選択`}
                      </button>
                    </div>
                    <div className="pref-grid">
                      {prefectures.map((pref) => {
                        const active = selectedPrefectures.includes(pref);
                        return (
                          <button
                            key={pref}
                            type="button"
                            className={`pref-chip ${active ? 'pref-chip--active' : ''}`}
                            onClick={() => onTogglePrefecture(pref)}
                          >
                            {pref}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                );
              })}
            </div>
          </section>
        </div>

        <div className="sheet-footer">
          <button type="button" className="btn-reset" onClick={onReset}>
            <RotateCcw size={15} />
            <span>条件をリセット</span>
          </button>
          <button type="button" className="btn-apply" onClick={onClose}>
            {resultCount}件を表示
          </button>
        </div>
      </div>
    </div>
  );
};
