#!/usr/bin/env node
// Build step for GitHub Pages: the market sheet (<script id="bv-sheet-js">) is published as its own file and fetched the first time
// somebody opens it (2026-12-20, user: "do the market"). Every visitor used to download it, 5% of the page, and almost none open it.
// The SOURCE index.html stays one file. Runs after minify.mjs, on dist/ only, like split_maps.mjs (same naming, same month-long cache).
//
//   node _build/split_sheet.mjs dist [live page to keep the previous file of]
//
// The page keeps stand-ins for the sheet's way in: _cwKalshiOpen, _bvKalshiFloat and _bvKx.tap fetch the file and then call the real one
// (the file puts the real ones in their place as it runs). _bvKx.close does nothing, there is no sheet yet, and _bvKx.city says 'ny', the
// sheet's own default, until then. The private key in an address (?kt=) is stored and taken off the address at once, by the page itself, as the
// sheet does (cwkToken in index.html: keep the two the same).
import { readFile, writeFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
const [dist, live] = process.argv.slice(2);
if (!dist) { console.error('usage: split_sheet.mjs <dist folder> [live url]'); process.exit(2); }
const fail = (m) => { console.error('SPLIT SHEET FAILED: ' + m); process.exit(1); };
const page = `${dist}/index.html`, html = await readFile(page, 'utf8'), open = '<script id="bv-sheet-js">';
if (html.split(open).length !== 2) fail('the sheet block is not there exactly once');
const i = html.indexOf(open), j = html.indexOf('</script>', i), code = html.slice(i + open.length, j);
if (code.length < 1e5 || code.length > 1e6) fail(`the sheet block is ${code.length} characters`);
for (const need of ['window._cwKalshiOpen=', 'window._bvKalshiFloat=', 'window._bvKx={']) if (!code.includes(need)) fail(`the block no longer sets ${need}`);
for (const bad of ['document.currentScript', 'document.write(']) if (code.includes(bad)) fail(`the block uses ${bad}, which needs it inline`);
new Function(code.replace(/<\\\/script/g, '</script'));   // it parses on its own
const name = `bv-sheet.${createHash('sha256').update(code).digest('hex').slice(0, 12)}.js`;
const loader = `<script id="bv-sheet-load">(function(){var U='/${name}?v=1',st=0,q=[],
add=function(u,again){var e=document.createElement('script');e.charset='utf-8';e.src=u;e.onload=function(){st=2;q.splice(0).forEach(function(f){try{f()}catch(x){}})};
e.onerror=function(){e.remove();if(again)add(U+'&r='+Date.now(),false);else{st=0;q=[]}};document.head.appendChild(e)},
get=function(f){if(f)q.push(f);if(!st){st=1;add(U,true)}};
window._cwKalshiOpen=function(){if(st!==1)get(function(){window._cwKalshiOpen()})};
window._bvKalshiFloat=function(){if(st!==1)get(function(){window._bvKalshiFloat()})};
window._bvKx={tap:function(){if(st!==1)get(function(){window._bvKx.tap()})},close:function(){},city:function(){return 'ny'}};
try{var m=location.search.match(/[?&]kt=([^&]+)/);if(m){localStorage.setItem('bv_kalshi_token',decodeURIComponent(m[1]));history.replaceState(null,'',location.pathname+location.hash)}}catch(e){}})();</script>`;
await writeFile(`${dist}/${name}`, code);
await writeFile(page, html.slice(0, i) + loader + html.slice(j + 9));
console.log(`sheet -> ${name}  ${(code.length / 1e3).toFixed(0)} KB, fetched when it is opened`);
if (live) try {
  const was = /\/(bv-sheet\.[0-9a-f]{12}\.js)\?v=1/.exec(await (await fetch(live + '/?split=' + Date.now())).text());
  if (was && was[1] !== name) { const r = await fetch(`${live}/${was[1]}?v=1`); if (r.ok) { await writeFile(`${dist}/${was[1]}`, await r.text()); console.log('kept the live one too: ' + was[1]); } }
} catch (e) { console.log('previous sheet file not kept: ' + e.message); }
