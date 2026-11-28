import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './App';
import './styles.css';

// 注册 Service Worker，实现断网/弱网离线查看上次已加载的活动列表
if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('./sw.js').catch(() => {
      // 本地开发或不支持 SW 的环境静默跳过
    });
  });
}

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
