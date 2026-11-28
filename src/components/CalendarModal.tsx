import React from 'react';
import { Calendar, Check, Copy, ExternalLink, Smartphone } from 'lucide-react';
import { getCalendarSubscribeUrls } from '../utils/ics';

interface CalendarViewProps {
  totalEvents: number;
  updatedAtLabel: string;
  onNotify: (msg: string) => void;
}

export const CalendarView: React.FC<CalendarViewProps> = ({
  totalEvents,
  updatedAtLabel,
  onNotify,
}) => {
  const [copied, setCopied] = React.useState(false);
  const { httpsUrl, webcalUrl } = getCalendarSubscribeUrls();

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(httpsUrl);
      setCopied(true);
      onNotify('カレンダー購読URLをコピーしました');
      setTimeout(() => setCopied(false), 2000);
    } catch {
      onNotify('URLのコピーに失敗しました');
    }
  };

  return (
    <div className="oshi-view">
      <section className="panel-card">
        <div className="panel-title">
          <Calendar size={18} />
          <h2>iPhoneカレンダー自動購読</h2>
        </div>
        <p className="panel-desc">
          一度購読すると、現在追跡中の全{totalEvents}件のイベント・チケット受付開始日時が iPhone 標準「カレンダー」アプリへ自動同期されます（受付開始1日前・1時間前・15分前通知付）。
        </p>

        <div className="action-stack">
          <a href={webcalUrl} className="btn-sync-primary">
            <Calendar size={16} />
            <span>iPhoneカレンダーで購読する</span>
            <ExternalLink size={14} />
          </a>

          <button type="button" className="btn-outline btn-full" onClick={handleCopy}>
            {copied ? <Check size={15} /> : <Copy size={15} />}
            <span>購読用 .ics URL をコピー</span>
          </button>
        </div>

        <div className="url-preview">{httpsUrl}</div>

        <ol className="guide-steps">
          <li>上の「iPhoneカレンダーで購読する」をタップし、「照会カレンダーを追加」を選びます。</li>
          <li>反応しない場合はURLをコピーし、iPhone の「カレンダー」→「カレンダー」→「照会カレンダーを追加」に貼り付けてください。</li>
          <li>個別の受付段階だけ登録したい場合は、各イベントカードの「カレンダー」ボタンから1タップで追加できます。</li>
        </ol>
      </section>

      <section className="panel-card">
        <div className="panel-title">
          <Smartphone size={18} />
          <h2>ホーム画面に追加（アプリ化）</h2>
        </div>
        <p className="panel-desc">
          Safari で開いて「ホーム画面に追加」すると、フルスクリーンでネイティブアプリのように利用でき、オフライン時でも前回取得したイベントを確認できます。
        </p>
        <ol className="guide-steps">
          <li>iPhone の Safari 下部にある共有ボタン（□に↑）をタップします。</li>
          <li>「ホーム画面に追加」を選択して「追加」をタップします。</li>
          <li>このページのURLを友達に共有しても、お互いの「マイ推し」設定はそれぞれの端末内に独立保存されます。</li>
        </ol>
        <div className="meta-foot">最終データ更新：{updatedAtLabel}</div>
      </section>
    </div>
  );
};
