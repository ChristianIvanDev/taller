import { cpSync, mkdirSync } from 'node:fs';
import { svelte } from '@sveltejs/vite-plugin-svelte';
import { defineConfig } from 'vite';

// Dos páginas con las mismas piezas: el sitio que sirve FastAPI y la demostración, que lleva Python adentro.
export default defineConfig(({ mode }) => {
  const demo = mode === 'demo';
  return {
    root: demo ? 'web/demo' : 'web', base: './', publicDir: demo ? '../public' : 'public',
    plugins: [svelte(), {
      name: 'python',
      closeBundle() {
        if (!demo) return;
        mkdirSync('dist/python', { recursive: true });
        for (const f of ['pyodide.mjs', 'pyodide.asm.mjs', 'pyodide.asm.wasm', 'python_stdlib.zip', 'pyodide-lock.json']) cpSync(`node_modules/pyodide/${f}`, `dist/python/${f}`);
      },
    }],
    build: { outDir: demo ? '../../dist' : '../taller/sitio', emptyOutDir: true, assetsInlineLimit: 0, modulePreload: { polyfill: false } },
  };
});
