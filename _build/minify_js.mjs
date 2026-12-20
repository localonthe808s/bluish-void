#!/usr/bin/env node
// Build step for GitHub Pages: publish the site's own script files without their comments (2026-12-20, user: "do 2").
// Only the files index.html loads as <script src="/NAME.js?v=N">, and bv_texts.js. The SOURCE keeps every comment; only dist/ is changed.
//
//   node _build/minify_js.mjs index.html dist
//
// esbuild does not rename top-level names when it is not bundling, and property names (window.bvFlock, f.stats) are never touched.
// The build fails if a file does not parse afterwards, loses a window.* name, or barely shrinks.
// Browsers keep these files for a month (Cloudflare rule "versioned js"): ALWAYS bump ?v= when one changes.
import { readFile, writeFile } from 'node:fs/promises';
import { createRequire } from 'node:module';
import { gzipSync } from 'node:zlib';
const esbuild = createRequire(import.meta.url)('esbuild');
const [page, dist] = process.argv.slice(2);
if (!page || !dist) { console.error('usage: minify_js.mjs <index.html> <dist folder>'); process.exit(2); }
const fail = (m) => { console.error('MINIFY JS FAILED: ' + m); process.exit(1); };
const html = await readFile(page, 'utf8');
const files = [...new Set([...html.matchAll(/<script\b[^>]*\ssrc="\/([\w-]+\.js)\?v=\d+"/g)].map((m) => m[1]))];
if (/'\/bv_texts\.js\?v=\d+'/.test(html)) files.push('bv_texts.js');   // the explanations, fetched by the page itself
if (!files.length) fail('no script files found in ' + page);
const gz = (s) => gzipSync(Buffer.from(s)).length;
for (const f of files) {
  const src = await readFile(f, 'utf8');
  const { code } = await esbuild.transform(src, { loader: 'js', minify: true, target: 'es2019', charset: 'utf8', legalComments: 'none', logLevel: 'silent' });
  await esbuild.transform(code, { loader: 'js', logLevel: 'silent' });
  const bare = (await esbuild.transform(src, { loader: 'js', legalComments: 'none', charset: 'utf8', logLevel: 'silent' })).code;   // comments gone, names intact
  for (const m of bare.matchAll(/\bwindow\.([A-Za-z_$][\w$]*)\s*=[^=]/g)) if (!code.includes('.' + m[1])) fail(`${f}: window.${m[1]} is missing`);
  if (code.length >= src.length) fail(`${f}: did not shrink`);
  await writeFile(`${dist}/${f}`, code);
  console.log(`${f}  raw ${(src.length / 1e3).toFixed(0)} -> ${(code.length / 1e3).toFixed(0)} KB   gzip ${(gz(src) / 1e3).toFixed(1)} -> ${(gz(code) / 1e3).toFixed(1)} KB`);
}
