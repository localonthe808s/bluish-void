#!/usr/bin/env node
// Build step for GitHub Pages: the LOCAL and EARTH maps' script block (<script id="bv-maps-js">, a third of the page) is published as its
// own file, so browsers keep it for a month instead of downloading it again with every change to the page (2026-12-20, user: "go for it").
// The SOURCE index.html stays one file. Runs after minify.mjs, on dist/ only.
//
//   node _build/split_maps.mjs dist [live page to keep the previous file of]
//
// FETCHED ONCE THE PAGE IS PARSED (2026-12-20, user: "do it"): in its old place the file held up the sky engine's start, so on a phone the
// clouds came 3.5 s after the page. Now nothing waits for it. The order still matters: the blocks marked <script data-after-maps> wrap
// window.switchCiraTab over the maps' own wraps or use what the maps build, so they are published asleep and run right after the maps, in
// their order (also when the maps cannot be fetched, as before). A new block that needs the maps at load must carry that mark.
// On a phone it is asked for when the page has appeared (at most 1.5 s after parsing): before that it took the line from the sky (2026-12-20).
// LATER STILL ON A PHONE (2026-12-21, user: "do ... 2", first-visit load): once the page has appeared, the phone waits for the reader's first
// touch, tap, wheel or key, for the map's widget (CLOUDS) to reach the screen, or 6 s -- whichever is first -- so the hero, its birds and the strips have
// the line to themselves. Desktop unchanged. (The map check starts once the page has appeared and settled. No margin: on a phone CLOUDS starts ~140 px below the first screen.)
// The phone's setInterval throttle is installed by a block that used to run AFTER the maps: the file takes the plain one while it runs.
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
const name = `bv-maps.${createHash('sha256').update('2' + code).digest('hex').slice(0, 12)}.js`;
const file = `(function(){var w=window;w._bvSI1=w.setInterval;if(w._bvSetInterval0)w.setInterval=w._bvSetInterval0})();\n${code}\n;(function(){window.setInterval=window._bvSI1;window._bvMapsIn=1})();\n`;
// one more try, past any bad cached answer, if the file does not arrive; the timers are put back even if the maps stop on an error
const loader = `<script id="bv-maps-load">(function(){var U='/${name}?v=1',done=0,fin=function(){if(done)return;done=1;window._bvMapsWait=0;if(window._bvSI1)window.setInterval=window._bvSI1;
[].slice.call(document.querySelectorAll('script[data-after-maps]')).forEach(function(o){var n=document.createElement('script');n.text=o.textContent;o.parentNode.replaceChild(n,o)})},
go=function(u,again){var e=document.createElement('script');e.id='bv-maps-js';e.charset='utf-8';e.src=u;e.onload=fin;e.onerror=function(){e.remove();if(again)go(U+'&r='+Date.now(),false);else fin()};document.head.appendChild(e)};
window._bvMapsWait=1;var t0=0,started=0,start=function(){if(started)return;started=1;go(U,true)},
later=function(){if(matchMedia('(min-width:769px)').matches){start();return}var ev=['touchstart','pointerdown','wheel','keydown'],h=function(){ev.forEach(function(n){removeEventListener(n,h,true)});start()};ev.forEach(function(n){addEventListener(n,h,{capture:true,passive:true})});setTimeout(start,6000);
var watch=function(){if(started)return;var d=document.getElementById('dashboard-content');if(d&&d.style.opacity!=='1'){setTimeout(watch,250);return}setTimeout(function(){if(started)return;try{var io=new IntersectionObserver(function(es){for(var i=0;i<es.length;i++)if(es[i].isIntersecting){io.disconnect();start();return}},{rootMargin:'0px'});[].forEach.call(document.querySelectorAll('#clouds-radar-widget'),function(el){io.observe(el)})}catch(e){start()}},800)};watch()},
ask=function(){if(!t0)t0=Date.now();var d=document.getElementById('dashboard-content');if(matchMedia('(min-width:769px)').matches||!d||d.style.opacity==='1'||Date.now()-t0>1500)later();else setTimeout(ask,50)};
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',ask);else ask()})();</script>`;
await writeFile(`${dist}/${name}`, file);
let rest = html.slice(0, i) + loader + html.slice(j + 9), asleep = 0;
rest = rest.replace(/<script data-after-maps(?:="")?>/g, () => { asleep++; return '<script type="text/plain" data-after-maps>'; });
if (asleep !== 6) fail(`${asleep} blocks marked data-after-maps, 6 expected (change this number when one is added or removed)`);   // (7 -> 6, 2026-12-21: the off-screen pause no longer waits)
await writeFile(page, rest);
console.log(`maps -> ${name}  ${(code.length / 1e6).toFixed(2)} MB; page ${(html.length / 1e6).toFixed(2)} -> ${((html.length - code.length) / 1e6).toFixed(2)} MB`);
if (live) try {
  const was = /\/(bv-maps\.[0-9a-f]{12}\.js)\?v=1/.exec(await (await fetch(live + '/?split=' + Date.now())).text());
  if (was && was[1] !== name) { const r = await fetch(`${live}/${was[1]}?v=1`); if (r.ok) { await writeFile(`${dist}/${was[1]}`, await r.text()); console.log('kept the live one too: ' + was[1]); } }
} catch (e) { console.log('previous maps file not kept: ' + e.message); }
