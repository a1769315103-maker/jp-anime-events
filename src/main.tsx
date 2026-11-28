import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './App';
import './styles.css';

// 注册 Service Worker，并在新版 SW 接管时自动刷新，确保 iPhone 桌面 PWA 及时更新
if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    let refreshing = false;
    navigator.serviceWorker.addEventListener('controllerchange', () => {
      if (refreshing) return;
      refreshing = true;
      window.location.reload();
    });

    navigator.serviceWorker
      .register('./sw.js')
      .then((reg) => {
        // 每次从后台切回桌面 App 时主动检查一次更新
        document.addEventListener('visibilitychange', () => {
          if (document.visibilityState === 'visible') {
            reg.update().catch(() => {});
          }
        });
      })
      .catch(() => {
        // 本地开发或不支持 SW 的环境静默跳过
      });
  });
}

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
