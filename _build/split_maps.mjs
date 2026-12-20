#!/usr/bin/env node
// Build step for GitHub Pages: the LOCAL and EARTH maps' script block (<script id="bv-maps-js">, a third of the page) is published as its
// own file, so browsers keep it for a month instead of downloading it again with every change to the page (2026-12-20, user: "go for it").
// The SOURCE index.html stays one file. Runs after minify.mjs, on dist/ only.
//
//   node _build/split_maps.mjs dist [live page to keep the previous file of]
//
// SAME PLACE, NOT defer/async: later blocks wrap window.switchCiraTab over the maps' own wraps, so the order of the scripts is part of
// how the tabs work. A plain <script src> in the same spot runs exactly when the inline block did.
// The name carries the content's hash, so a page can never run with another build's maps. A visitor holding the page from before a deploy
// still asks for the old name, so the file the live page uses now is copied along. ?v=1 is what the Cloudflare rule "versioned js" matches.
import { readFile, writeFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
const [dist, live] = process.argv.slice(2);
if (!dist) { console.error('usage: split_maps.mjs <dist folder> [live url]'); process.exit(2); }
const fail = (m) => { console.error('SPLIT MAPS FAILED: ' + m); process.exit(1); };
const page = `${dist}/index.html`, html = await readFile(page, 'utf8'), open = '<script id="bv-maps-js">';
if (html.split(open).length !== 2) fail('the maps block is not there exactly once');
const i = html.indexOf(open), j = html.indexOf('</script>', i), code = html.slice(i + open.length, j);
if (code.length < 1e6) fail(`the maps block is only ${code.length} characters`);
for (const bad of ['document.currentScript', 'document.write(']) if (code.includes(bad)) fail(`the block uses ${bad}, which needs it inline`);
new Function(code.replace(/<\\\/script/g, '</script'));   // it parses on its own
const name = `bv-maps.${createHash('sha256').update(code).digest('hex').slice(0, 12)}.js`;
// one more try, past any bad cached answer, if the file does not arrive
const retry = "this.onerror=null;var s=document.createElement('script');s.src=this.src+'&amp;r='+Date.now();document.head.appendChild(s)";
await writeFile(`${dist}/${name}`, code);
await writeFile(page, html.slice(0, i) + `<script id="bv-maps-js" charset="utf-8" src="/${name}?v=1" onerror="${retry}"></script>` + html.slice(j + 9));
console.log(`maps -> ${name}  ${(code.length / 1e6).toFixed(2)} MB; page ${(html.length / 1e6).toFixed(2)} -> ${((html.length - code.length) / 1e6).toFixed(2)} MB`);
if (live) try {
  const was = /\/(bv-maps\.[0-9a-f]{12}\.js)\?v=1/.exec(await (await fetch(live + '/?split=' + Date.now())).text());
  if (was && was[1] !== name) { const r = await fetch(`${live}/${was[1]}?v=1`); if (r.ok) { await writeFile(`${dist}/${was[1]}`, await r.text()); console.log('kept the live one too: ' + was[1]); } }
} catch (e) { console.log('previous maps file not kept: ' + e.message); }
