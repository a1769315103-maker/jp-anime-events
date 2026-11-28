import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// 使用相对路径 base: './'，部署到任意 GitHub Pages 仓库路径均可免配置开箱即用
export default defineConfig({
  base: './',
  plugins: [react()],
  build: {
    outDir: 'dist',
    assetsDir: 'assets',
    sourcemap: false,
  },
});
