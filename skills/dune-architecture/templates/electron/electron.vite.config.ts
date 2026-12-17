import react from '@vitejs/plugin-react';
import { defineConfig } from 'electron-vite';

export default defineConfig({
  main: {
    build: { rollupOptions: { input: 'electron-main/index.ts' } },
  },
  preload: {
    build: {
      rollupOptions: {
        input: 'electron-preload/index.ts',
        output: { format: 'cjs', entryFileNames: '[name].cjs' },
      },
    },
  },
  renderer: {
    root: 'electron-renderer',
    plugins: [react()],
    build: { rollupOptions: { input: 'electron-renderer/index.html' } },
  },
});
