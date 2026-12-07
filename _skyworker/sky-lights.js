// BLUISH SKYLINE TONIGHT (user 2026-12-06: "is there anything we can bake in cloudflare for the golden hour / city skyline?" -> "lets do it all").
// One Worker on a ten-minute clock bakes everything GOLDEN HOUR's NYC skyline reads about tonight into ONE small file on the CDN, sky/tonight.json:
//   esb    the Empire State's tower-light colors (its own published calendar), the nights round today
//   nys    the State's landmark lightings (the Governor's releases): colors, occasion, and WHICH landmarks (1WTC, Roosevelt Island Lighthouse ...)
//   ceil   the cloud ceiling and visibility over the East River now (LaGuardia, Central Park, JFK METARs): towers taller than it go into the cloud
//   occ    how full the offices are tonight: weekday / weekend / holiday, scaled by Kastle's weekly Occupancy Barometer
//   ev     known nights: Tribute in Light (9/11), the Fourth of July fireworks, New Year's Eve
// It also keeps writing sky/esb_lights.json and sky/nys_landmarks.json (the full calendars), which the GitHub Actions used to bake; those Actions
// are now manual fallbacks only (their cron started late by up to an hour, and the State announces lightings the same afternoon).
// Each part refreshes on its own schedule (stamps in tonight.json's `at`), so a source that fails keeps its last good answer.
// Deploy from this folder:  cd _skyworker && npx wrangler deploy

const UA = 'bluishvoid.com skyline tonight bake';
const CDN_CACHE = { esb: 'public, max-age=3600', nys: 'public, max-age=900', tonight: 'public, max-age=300' };
const MONTHS = ['january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december'];
const COLORS = [['dark blue', '#1f3a93'], ['navy', '#1f3a93'], ['light blue', '#7fb8ff'], ['teal', '#14b8a6'], ['turquoise', '#2dd4bf'], ['red', '#ff2a2a'],
  ['white', '#ffffff'], ['blue', '#2f6bff'], ['green', '#22c55e'], ['yellow', '#ffd21f'], ['gold', '#f5b800'], ['orange', '#ff8a1f'],
  ['pink', '#ff6fb5'], ['purple', '#9b5cff'], ['lavender', '#b9a2ff'], ['silver', '#d8dde3'], ['black', null]];   // black is lit as no color: skipped
/* the landmarks the releases list, as the skyline knows them (the rest are kept by name, for the record) */
const LANDMARK_KEYS = [[/\b1 ?WTC\b|One World Trade Center/i, 'wtc'], [/Roosevelt Island Lighthouse/i, 'rilh'], [/Kosciuszko Bridge/i, 'kosc'],
  [/Moynihan Train Hall/i, 'moyn'], [/Grand Central/i, 'gct'], [/East End Gateway/i, 'penn']];

const ymd = (d) => new Intl.DateTimeFormat('en-CA', { timeZone: 'America/New_York' }).format(d);
const addDays = (s, n) => { const d = new Date(s + 'T12:00:00Z'); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
const ageMin = (t) => (t ? (Date.now() - Date.parse(t)) / 6e4 : 1e9);

async function get(url, type) {
  for (let k = 0; k < 2; k++) {
    try {
      const r = await fetch(url, { headers: { 'User-Agent': UA }, cf: { cacheTtl: 0 } });
      if (r.ok) return type === 'json' ? await r.json() : await r.text();
    } catch (_) {}
  }
  return null;
}
async function readR2(env, key) { try { const o = await env.BG.get(key); return o ? await o.json() : null; } catch (_) { return null; } }
async function writeR2(env, key, obj, cache) {
  await env.BG.put(key, JSON.stringify(obj), { httpMetadata: { contentType: 'application/json', cacheControl: cache } });
}

/* ------------------------------------------------ TSUNAMI MESSAGES (2026-12-07) ------------------------------------------------
   The NWS tsunami warning centers' official messages, kept as they are issued: tsunami.gov's Atom feeds hold only each center's newest
   message and its event folders cannot be listed, so every tick reads both feeds, parses any message not yet kept, and appends it to
   tsunami/messages.json (newest 400). The GEOLOGY quake cards match a quake to its messages by place and time. */
const TSU_FEEDS = [['PHEB', 'PACIFIC TSUNAMI WARNING CENTER'], ['PAAQ', 'NATIONAL TSUNAMI WARNING CENTER']];
function tsuSections(txt) {
  const out = {}, re = /\n([A-Z][A-Za-z0-9 \-\/,.()']{3,60})\n-{3,}\n/g; let m, last = null, lastEnd = 0;
  while ((m = re.exec(txt))) { if (last) out[last] = txt.slice(lastEnd, m.index).trim(); last = m[1].trim().toUpperCase(); lastEnd = m.index + m[0].length; }
  if (last) out[last] = txt.slice(lastEnd).trim();
  return out;
}
function tsuParse(txt, center, url, issued) {
  const T = txt.replace(/\r/g, ''), lines = T.split('\n').map((l) => l.trim());
  const kindL = lines.find((l) => /^TSUNAMI [A-Z ]+?(NUMBER \d+)?$/i.test(l)) || '';
  const head = lines.filter((l) => /^\.\.\..*\.\.\.$/.test(l)).map((l) => l.replace(/^\.+|\.+$/g, '').trim()).join(' / ');
  const mag = (T.match(/MAGNITUDE\s+([\d.]+)/i) || [])[1];
  const co = T.match(/COORDINATES\s+([\d.]+)\s+(NORTH|SOUTH)\s+([\d.]+)\s+(EAST|WEST)/i);
  const sec = tsuSections('\n' + T + '\n'), clip = (s2, n) => (s2 ? s2.replace(/\n\s*\n/g, '\n').slice(0, n) : null);
  const threat = Object.keys(sec).filter((k) => /THREAT FORECAST|POTENTIAL IMPACTS|EVALUATION/.test(k));
  return { center, url, t: issued, kind: kindL.toUpperCase().replace(/\s+NUMBER\s+\d+$/, ''), num: +((kindL.match(/NUMBER\s+(\d+)/i) || [])[1] || 0), head,
    mag: mag ? +mag : null, lat: co ? (+co[1]) * (/S/i.test(co[2]) ? -1 : 1) : null, lon: co ? (+co[3]) * (/W/i.test(co[4]) ? -1 : 1) : null,
    loc: ((T.match(/LOCATION\s+(.+)/i) || [])[1] || '').trim().replace(/\s+/g, ' '),
    sections: Object.fromEntries(threat.map((k) => [k, clip(sec[k], 1600)])), eta: clip(sec['ESTIMATED TIMES OF ARRIVAL'] || null, 2400),
    text: T.slice(0, 5000) };   /* the opening, with the coasts each message names: the site's top alerts match the reader's place against it */
}
async function bakeTsunamiMsgs(env) {
  const arch = (await readR2(env, 'tsunami/messages.json')) || { msgs: [] }, have = new Set(arch.msgs.map((m) => m.url)); let added = 0;
  for (const [code, center] of TSU_FEEDS) {
    const x = await get('https://www.tsunami.gov/events/xml/' + code + 'Atom.xml', 'text'); if (!x) continue;
    for (const e of x.split('<entry>').slice(1)) {
      const url = (e.match(/href="([^"]+\.txt)"/) || [])[1], upd = (e.match(/<updated>([^<]+)<\/updated>/) || [])[1];
      if (!url || have.has(url)) continue;
      const txt = await get(url, 'text'); if (!txt) continue;
      arch.msgs.push(tsuParse(txt, center, url, upd || new Date().toISOString())); have.add(url); added++;
    }
  }
  if (added || !arch.updated) { arch.msgs = arch.msgs.slice(-400); arch.updated = new Date().toISOString(); await writeR2(env, 'tsunami/messages.json', arch, 'public, max-age=120'); }
  return added;
}

/* ------------------------------------------------ THE EMPIRE STATE (was _esbbake/bake.py) ------------------------------------------------ */
async function bakeEsb(env) {
  const html = await get('https://www.esbnyc.com/about/tower-lights/calendar');
  if (!html) throw new Error('esb: no answer');
  const days = {};
  for (const chunk0 of html.split('{\\"date\\":\\"').slice(1)) {   // the data sits inside a script string, its quotes escaped: one chunk a night
    const date = chunk0.slice(0, 10), chunk = chunk0.slice(0, 3000);
    if (!/^20\d\d-\d\d-\d\d$/.test(date)) continue;
    const tm = /\\"title\\":\\"(.*?)\\",\\"/.exec(chunk), bm = /\\"colorBar\\":\\"(.*?)\\"/.exec(chunk);
    if (!tm) continue;
    const title = tm[1].split('\\\\u0026').join('&').replace(/\\/g, ''), bar = bm ? bm[1] : '';
    const cols = /signature white/i.test(title) ? [] : (bar.match(/#[0-9a-fA-F]{6}\b/g) || []).map((c) => c.toLowerCase());
    const out = []; for (const c of cols) if (!out.length || out[out.length - 1] !== c) out.push(c);   // a gradient repeats its stops
    days[date] = { t: title.slice(0, 120), c: out.slice(0, 8) };
  }
  if (Object.keys(days).length < 20) throw new Error('esb: calendar page changed, ' + Object.keys(days).length + ' nights');
  await writeR2(env, 'sky/esb_lights.json', { updated: new Date().toISOString().slice(0, 16) + 'Z', source: 'https://www.esbnyc.com/about/tower-lights/calendar', days }, CDN_CACHE.esb);
  return days;
}

/* ------------------------------------------------ THE STATE'S LANDMARKS (was _nysbake/bake.py) ------------------------------------------------ */
const unent = (s) => s.replace(/&#(\d+);/g, (_, n) => String.fromCharCode(+n)).replace(/&#x([0-9a-f]+);/gi, (_, n) => String.fromCharCode(parseInt(n, 16)))
  .replace(/&nbsp;/g, ' ').replace(/&rsquo;|&lsquo;/g, "'").replace(/&ldquo;|&rdquo;/g, '"').replace(/&ndash;/g, '–').replace(/&mdash;/g, '—').replace(/&amp;/g, '&');
const pageText = (h) => unent(h.replace(/<script[\s\S]*?<\/script>|<style[\s\S]*?<\/style>/g, '').replace(/<[^>]+>/g, '\n')).replace(/\s+/g, ' ');
const MON_RE = MONTHS.map((m) => m[0].toUpperCase() + m.slice(1)).join('|');

function parseRelease(flat) {
  const md = new RegExp('(' + MON_RE + ') (\\d{1,2}), (20\\d\\d)').exec(flat);
  if (!md) return null;
  const rel = `${md[3]}-${String(MONTHS.indexOf(md[1].toLowerCase()) + 1).padStart(2, '0')}-${md[2].padStart(2, '0')}`;
  let body = flat.includes('Governor Kathy Hochul') ? flat.slice(flat.indexOf('Governor Kathy Hochul')) : flat;
  const i0 = body.slice(0, 600).includes(' today ') ? body.indexOf(' today ') : 0; body = body.slice(i0);   // past the headline
  let seg = null;
  for (const lm of body.matchAll(/(illuminat\w*|be lit|lit up|light up)(.{0,90})/gi)) {   // the first mention that names a color
    const s = lm[2].toLowerCase();
    if (COLORS.some(([n, hx]) => hx && new RegExp('\\b' + n + '\\b').test(s))) { seg = s; break; }
  }
  if (!seg) return null;
  let rest = seg; const cols = [];
  for (const [name, hx] of COLORS) {   // in the order they are written
    for (const m of [...rest.matchAll(new RegExp('\\b' + name + '\\b', 'g'))]) {
      if (hx) cols.push([m.index, hx]);
      rest = rest.slice(0, m.index) + '#'.repeat(name.length) + rest.slice(m.index + name.length);
    }
  }
  cols.sort((a, b) => a[0] - b[0]);
  if (!cols.length) return null;
  let nights = [rel];   // "this evening" / "tonight": the release's own day; a named date moves it; "through" makes a run
  const mn = new RegExp('(?:evening of|on|night of|evening,|tonight,)\\s+(?:\\w+day,\\s+)?(' + MON_RE + ')\\s+(\\d{1,2})(?:\\s*(?:through|to|-|–)\\s*(?:(' + MON_RE + ')\\s+)?(\\d{1,2}))?').exec(body.slice(0, 1500));
  if (mn) {
    const y = +rel.slice(0, 4), m0 = MONTHS.indexOf(mn[1].toLowerCase()) + 1;
    let d0 = `${y}-${String(m0).padStart(2, '0')}-${mn[2].padStart(2, '0')}`;
    if ((Date.parse(d0) - Date.parse(rel)) / 864e5 < -200) d0 = (y + 1) + d0.slice(4);
    if (!isNaN(Date.parse(d0))) {
      nights = [d0];
      if (mn[4]) {
        const m1 = mn[3] ? MONTHS.indexOf(mn[3].toLowerCase()) + 1 : m0;
        let d1 = `${d0.slice(0, 4)}-${String(m1).padStart(2, '0')}-${mn[4].padStart(2, '0')}`;
        if (d1 < d0) d1 = (+d0.slice(0, 4) + 1) + d1.slice(4);
        const n = Math.min(31, Math.round((Date.parse(d1) - Date.parse(d0)) / 864e5) + 1);
        nights = []; for (let k = 0; k < n; k++) nights.push(addDays(d0, k));
      }
    }
  }
  const occ = /(?:in (?:honor|recognition|observance|celebration|commemoration|tribute) of|to (?:honor|recognize|celebrate|commemorate|mark))\s+([^.,;]{3,80})/i.exec(body.slice(0, 1200));
  const occT = occ ? occ[1].trim().split(/\s+Governor\b|\s+Skip to\b/)[0] : '';
  /* WHICH LANDMARKS: the release lists them after "landmarks will be illuminated ...:" (one name after another); keep the ones the skyline
     knows as keys, and the list's text for the record */
  const li = /landmarks will be (?:illuminated|lit)[^:]{0,160}:\s*(.{0,900})/i.exec(flat);
  const lmText = li ? li[1].split(/\s+[A-Z][\w.]+(?: [A-Z][\w.]+){0,6} said,/)[0] : '';
  const lm = LANDMARK_KEYS.filter(([re]) => re.test(lmText || flat)).map(([, k]) => k);
  return { nights, t: (occT || 'a state landmark lighting').slice(0, 100), c: cols.map((x) => x[1]).slice(0, 6), lm, wtc: lm.includes('wtc') };
}

async function bakeNys(env) {
  const B = 'https://www.governor.ny.gov';
  const prev = await readR2(env, 'sky/nys_landmarks.json'); const days = (prev && prev.days) || {};
  const slugs = new Set();
  for (let p = 0; p < 4; p++) {
    const lst = await get(B + '/news' + (p ? '?page=' + p : ''));
    if (!lst) continue;
    for (const m of lst.matchAll(/href="\/news\/([^"?#]+)"/g)) if (/illuminat|landmark|lit-|light-up/.test(m[1])) slugs.add(m[1]);
  }
  const seenBefore = new Set(Object.values(days).map((d) => d.src));
  let read = 0;
  for (const s of slugs) {
    if (seenBefore.has('/news/' + s) && read > 0) continue;   // a release already kept does not change; still read the newest one each run
    const h = await get(B + '/news/' + s); read++;
    if (!h) continue;
    const r = parseRelease(pageText(h));
    if (!r) continue;
    for (const n of r.nights) days[n] = { t: r.t, c: r.c, wtc: r.wtc, lm: r.lm, src: '/news/' + s };
  }
  const cut = addDays(ymd(new Date()), -400), kept = {};
  for (const k of Object.keys(days).sort()) if (k >= cut) kept[k] = days[k];
  await writeR2(env, 'sky/nys_landmarks.json', { updated: new Date().toISOString().slice(0, 16) + 'Z', source: B + '/news', days: kept }, CDN_CACHE.nys);
  return kept;
}

/* ------------------------------------------------ THE CLOUD CEILING ------------------------------------------------
   The towers sit between LaGuardia (the view's own side of the river), Central Park and JFK. The ceiling is the lowest broken, overcast or
   obscured layer (VV) at LaGuardia and Central Park (JFK only if both are missing); below a ceiling, a FEW/SCT layer under 2,000 ft is kept as
   `low` (wisps on the tallest tops). Heights are feet above ground, as the skyline's buildings are. */
async function bakeCeil() {
  const j = await get('https://aviationweather.gov/api/data/metar?ids=KLGA,KNYC,KJFK&format=json', 'json');
  if (!Array.isArray(j) || !j.length) throw new Error('metar: no answer');
  const by = {}; for (const m of j) by[m.icaoId] = m;
  const use = ['KLGA', 'KNYC'].filter((k) => by[k]); if (!use.length && by.KJFK) use.push('KJFK');
  let ceil = null, low = null, vis = 10, wx = '', st = '', obs = 0;
  for (const k of use) {
    const m = by[k]; obs = Math.max(obs, m.obsTime || 0);
    const v = parseFloat(String(m.visib).replace('+', '')); if (isFinite(v)) vis = Math.min(vis, v);
    if (m.wxString) wx = wx || m.wxString;
    for (const c of m.clouds || []) {
      const base = c.cover === 'VV' ? (m.vertVis != null ? m.vertVis * 100 : c.base) : c.base;
      if (base == null) continue;
      if (/BKN|OVC|VV|OVX/.test(c.cover)) { if (ceil == null || base < ceil.ft) { ceil = { ft: base, cover: c.cover }; st = k; } }
      else if (/FEW|SCT/.test(c.cover) && base < 2000 && (low == null || base < low.ft)) low = { ft: base, cover: c.cover };
    }
  }
  return { ft: ceil ? ceil.ft : null, cover: ceil ? ceil.cover : null, low, vis, wx, st, obs: obs ? new Date(obs * 1000).toISOString().slice(0, 16) + 'Z' : null };
}

/* ------------------------------------------------ OFFICES TONIGHT ------------------------------------------------
   Kastle's weekly Occupancy Barometer: its report's national weekly average ("... to 42.0% ...") against a usual week (~54%) says whether this
   is a light or a full week (the pre-Thanksgiving week read 42.0%). The day itself: Tuesday to Thursday the full days, Monday and Friday lighter,
   weekends and holidays the city's offices mostly dark, the week between Christmas and New Year's thin. `f` multiplies the office windows; `h`
   the homes' (more people home on a holiday). */
async function bakeKastle() {
  const h = await get('https://www.kastle.com/safety-wellness/getting-america-back-to-work');
  if (!h) throw new Error('kastle: no answer');
  const t = pageText(h);
  const m = /Barometer national average[^%]{0,60}?\bto (\d{2}\.\d)%/i.exec(t) || /national average[^%]{0,60}?\bto (\d{2}\.\d)%/i.exec(t);
  if (!m) throw new Error('kastle: no weekly average in the report');
  /* the report's own date: the newest "Thursday, November 19" it names. A report older than 12 days is not this week's: kept for the record, not used */
  let asOf = null; const now = new Date();
  for (const d of t.matchAll(new RegExp('(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday), (' + MON_RE + ') (\\d{1,2})', 'g'))) {
    let iso = `${now.getUTCFullYear()}-${String(MONTHS.indexOf(d[1].toLowerCase()) + 1).padStart(2, '0')}-${d[2].padStart(2, '0')}`;
    if (Date.parse(iso) > now.getTime() + 864e5 * 2) iso = (now.getUTCFullYear() - 1) + iso.slice(4);
    if (!asOf || iso > asOf) asOf = iso;
  }
  return { pct: +m[1], asOf };
}
function nthDow(y, mo, dow, n) { const d = new Date(Date.UTC(y, mo - 1, 1)); const off = (dow - d.getUTCDay() + 7) % 7; return `${y}-${String(mo).padStart(2, '0')}-${String(1 + off + (n - 1) * 7).padStart(2, '0')}`; }
function lastDow(y, mo, dow) { const d = new Date(Date.UTC(y, mo, 0)); const off = (d.getUTCDay() - dow + 7) % 7; return `${y}-${String(mo).padStart(2, '0')}-${String(d.getUTCDate() - off).padStart(2, '0')}`; }
function holidays(y) {
  const fixed = (mo, d) => { const s = `${y}-${String(mo).padStart(2, '0')}-${String(d).padStart(2, '0')}`, w = new Date(s + 'T12:00:00Z').getUTCDay(); return w === 6 ? addDays(s, -1) : w === 0 ? addDays(s, 1) : s; };
  const thx = nthDow(y, 11, 4, 4);
  return { [fixed(1, 1)]: "New Year's Day", [nthDow(y, 1, 1, 3)]: 'Martin Luther King Jr. Day', [nthDow(y, 2, 1, 3)]: "Presidents' Day", [lastDow(y, 5, 1)]: 'Memorial Day',
    [fixed(6, 19)]: 'Juneteenth', [fixed(7, 4)]: 'Independence Day', [nthDow(y, 9, 1, 1)]: 'Labor Day', [thx]: 'Thanksgiving', [addDays(thx, 1)]: 'the day after Thanksgiving',
    [fixed(12, 25)]: 'Christmas', [`${y}-12-24`]: 'Christmas Eve', [`${y}-12-31`]: "New Year's Eve" };
}
function occTonight(today, kastle) {
  const y = +today.slice(0, 4), hol = Object.assign(holidays(y), holidays(y + 1))[today], dow = new Date(today + 'T12:00:00Z').getUTCDay(), md = today.slice(5);
  const fresh = kastle && kastle.pct && kastle.asOf && (Date.parse(today) - Date.parse(kastle.asOf)) / 864e5 <= 12;
  const wk = fresh ? Math.max(0.7, Math.min(1.15, kastle.pct / 54)) : 1;
  let f, h = 1, why;
  if (hol) { f = 0.4; h = 1.12; why = hol; }
  else if (dow === 0 || dow === 6) { f = 0.5; h = 1.08; why = 'the weekend'; }
  else if (md >= '12-26' || md <= '01-02') { f = 0.6; h = 1.05; why = 'the holiday week'; }
  else { f = [1, 0.9, 1.05, 1.05, 1.0, 0.8, 1][dow] * wk; why = 'a workday'; }
  return { f: Math.round(f * 100) / 100, h, why, kastle: kastle ? Object.assign({ used: !!fresh }, kastle) : null };
}

/* ------------------------------------------------ EVENT NIGHTS ------------------------------------------------
   Fixed, known nights the skyline shows: times are New York local, `at` where along the island (miles north of the Battery, as the skyline's X()). */
function events(today) {
  const y = today.slice(0, 4), md = today.slice(5), ev = [];
  if (md === '09-11') ev.push({ k: 'tribute', t: 'Tribute in Light', from: 'dusk', to: 'dawn', at: 0.62 });   // two beams from the Battery Parking Garage, dusk to dawn
  if (md === '07-04') ev.push({ k: 'fireworks', t: "Macy's Fourth of July Fireworks", from: '21:25', to: '21:50', at: (FIREWORKS[y] || FIREWORKS.def).at, pal: ['#ff3b3b', '#ffffff', '#3b6bff'] });
  if (md === '12-31') ev.push({ k: 'fireworks', t: "New Year's Eve in Central Park", from: '23:59', to: '24:20', at: 5.2, pal: ['#ffd27a', '#ffffff', '#ff7a5c', '#7fd0ff'] });
  return ev;   // (24:20 is 12:20 AM: the page keeps a night's entry until 6 AM)
}
const FIREWORKS = { def: { at: 0.9 } };   // the Fourth's barges: the East River off the Seaport by default; a year Macy's moves them gets its own entry here

/* ------------------------------------------------ THE TICK ------------------------------------------------ */
async function tick(env, when) {
  const prev = (await readR2(env, 'sky/tonight.json')) || {}, at = Object.assign({}, prev.at || {}), errs = [];
  const utcH = new Date(when).getUTCHours();
  let esbDays = null, nysDays = null, kastle = prev.occ ? prev.occ.kastle : null, ceil = prev.ceil || null;
  try { ceil = await bakeCeil(); at.ceil = new Date().toISOString(); } catch (e) { errs.push(String(e.message || e)); }
  if (ageMin(at.esb) > 360) { try { esbDays = await bakeEsb(env); at.esb = new Date().toISOString(); } catch (e) { errs.push(String(e.message || e)); } }
  const nysEvery = utcH >= 14 || utcH <= 3 ? 50 : 300;   // hourly through the New York afternoon and evening, when lightings are announced
  if (ageMin(at.nys) > nysEvery) { try { nysDays = await bakeNys(env); at.nys = new Date().toISOString(); } catch (e) { errs.push(String(e.message || e)); } }
  if (ageMin(at.kastle) > 720 || !(kastle && 'asOf' in kastle)) { try { kastle = await bakeKastle(); at.kastle = new Date().toISOString(); } catch (e) { errs.push(String(e.message || e)); } }
  try { at.tsunami = new Date().toISOString(); await bakeTsunamiMsgs(env); } catch (e) { errs.push('tsunami: ' + String(e.message || e)); }
  if (!esbDays) { const f = await readR2(env, 'sky/esb_lights.json'); esbDays = (f && f.days) || {}; }
  if (!nysDays) { const f = await readR2(env, 'sky/nys_landmarks.json'); nysDays = (f && f.days) || {}; }
  const today = ymd(new Date(when)), keys = [addDays(today, -1), today, addDays(today, 1)];
  const pick = (src) => { const o = {}; for (const k of keys) if (src[k]) o[k] = src[k]; return o; };
  const doc = { updated: new Date().toISOString().slice(0, 16) + 'Z', today, esb: pick(esbDays), nys: pick(nysDays), ceil, occ: occTonight(today, kastle),
    ev: Object.fromEntries(keys.map((k) => [k, events(k)]).filter((e) => e[1].length)), at, errs };
  await writeR2(env, 'sky/tonight.json', doc, CDN_CACHE.tonight);
  return doc;
}

export default {
  async scheduled(event, env, ctx) { ctx.waitUntil(tick(env, event.scheduledTime || Date.now())); },
  async fetch(req, env) {   /* a status page: what the last tick baked (read-only) */
    const d = await readR2(env, 'sky/tonight.json');
    return new Response(JSON.stringify(d || { none: true }, null, 1), { headers: { 'content-type': 'application/json' } });
  },
};
