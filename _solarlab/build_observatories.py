#!/usr/bin/env python3
"""Bake what the great observatories are doing, for the SPACE tab's OBSERVATORIES NOW
row and EARTH VIEW (user 2026-09-23: "build all of it").

None of these sources can be read by the page directly -- STScI's schedule files and
JPL Horizons send no CORS headers -- so a scheduled Action runs this and commits small
files the page reads from its own origin.

Writes:
  observatories.json        Webb's published observing schedule (the newest week), Roman's
                            range + NASA's Roman mission-blog posts,
                            what Hubble and Webb observed in the last ~2 days (NASA MAST),
                            Parker Solar Probe's distance/speed series + perihelia
  _solarlab/_roman.js       Roman's delivered trajectory, launch -> end of the current
                            Horizons solution (same schema the EARTH VIEW already reads)
  _solarlab/_l2craft.js     JWST (-170) and Euclid (-680) geocentric ecliptic positions,
                            6-hourly, a week back to four months ahead

Every source is US-government / public domain (NASA, STScI for NASA, JPL). MAST's own
quick-look JPEGs were tried and dropped: they are raw detector frames (noise, chip gaps,
stripes) and read as broken next to the event cards' renders.

usage: build_observatories.py
"""
import datetime as dt, html, json, math, re, sys, time, urllib.parse, urllib.request

# a sentence ends at . ! ? -- but not after an initial ("Vera C. Rubin") or an abbreviation ("U.S.")
SENT = re.compile(r'(?<![\s.][A-Z]\.)(?<!\bSt\.)(?<!\bDr\.)(?<=[.!?])\s+(?=[A-Z\u201c"(])')


def first_sentence(t, cap=480):
    return (SENT.split(t) or [''])[0][:cap]
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UA = {'User-Agent': 'bluishvoid-bake (+https://bluishvoid.com)'}
NOW = dt.datetime.now(dt.timezone.utc)


def get(url, data=None, timeout=120, tries=3):
    # NASA image paths can hold a curly apostrophe; urllib refuses non-ASCII (2026-10-03: a NISAR volcano image was dropped)
    url = urllib.parse.quote(url, safe=":/?&=%#+,;@~!$'()*[]")
    for i in range(tries):
        try:
            req = urllib.request.Request(url, data=data, headers=UA)
            return urllib.request.urlopen(req, timeout=timeout).read()
        except Exception as e:
            # NRAO REFUSES DATA CENTRES (found 2026-10-23: 403 to GitHub's runners and to our Cloudflare proxy, 200 from a home
            # line -- its tab had silently frozen). Its pages come through r.jina.ai, whose X-Return-Format: html passes the
            # source bytes (the RSS XML) through unchanged
            if 'public.nrao.edu' in url and getattr(e, 'code', None) == 403 and data is None and not re.search(r'\.(?:jpe?g|png|webp|gif)(?:\?|$)', url, re.I):
                req = urllib.request.Request('https://r.jina.ai/' + url, headers=dict(UA, **{'X-Return-Format': 'html'}))
                return urllib.request.urlopen(req, timeout=timeout).read()
            if i == tries - 1: raise
            time.sleep(10 * (i + 1))


def ms(d): return int(d.timestamp() * 1000)


# ── JPL HORIZONS ─────────────────────────────────────────────────────────────
def horizons(cmd, center, start, stop, step):
    """[(datetime, x, y, z, vx, vy, vz)] ecliptic J2000, km and km/s; or raises with
    Horizons' own message (it names the end of a spacecraft's solution)."""
    p = {'format': 'json', 'COMMAND': "'%s'" % cmd, 'OBJ_DATA': 'NO', 'MAKE_EPHEM': 'YES',
         'EPHEM_TYPE': 'VECTORS', 'CENTER': "'%s'" % center, 'START_TIME': "'%s'" % start,
         'STOP_TIME': "'%s'" % stop, 'STEP_SIZE': "'%s'" % step, 'REF_PLANE': 'ECLIPTIC',
         'VEC_TABLE': '2', 'OUT_UNITS': 'KM-S', 'CSV_FORMAT': 'YES', 'TIME_TYPE': 'UT'}
    t = json.loads(get('https://ssd.jpl.nasa.gov/api/horizons.api?' + urllib.parse.urlencode(p)))['result']
    s, e = t.find('$$SOE'), t.find('$$EOE')
    if s < 0: raise RuntimeError(t[-600:])
    out = []
    for line in t[s + 5:e].strip().split('\n'):
        c = [x.strip() for x in line.split(',')]
        when = dt.datetime.strptime(c[1].replace('A.D. ', '')[:20], '%Y-%b-%d %H:%M:%S').replace(tzinfo=dt.timezone.utc)
        out.append((when,) + tuple(float(v) for v in c[2:8]))
    return out


def solution_end(cmd, center, start):
    """Horizons refuses past a spacecraft's delivered solution and says where it ends."""
    try:
        horizons(cmd, center, start, (NOW + dt.timedelta(days=400)).strftime('%Y-%m-%d'), '10d')
        return NOW + dt.timedelta(days=400)
    except RuntimeError as err:
        m = re.search(r'after A\.D\. (\d{4}-[A-Z]{3}-\d{2} \d{2}:\d{2})', str(err))
        if not m: raise
        return dt.datetime.strptime(m.group(1).title(), '%Y-%b-%d %H:%M').replace(tzinfo=dt.timezone.utc)


def lon_km(r):
    x, y = r[1], r[2]
    return [round(math.degrees(math.atan2(y, x)) % 360, 3), round(math.hypot(x, y), 1)]


def bake_roman():
    """Same schema as the 09-07 hand bake: hourly [ecliptic lon deg, in-plane range km]
    from the first whole hour after launch to the end of the current solution."""
    launch = dt.datetime(2026, 8, 30, 11, 26, 4, tzinfo=dt.timezone.utc)
    t0 = dt.datetime(2026, 8, 30, 12, 0, tzinfo=dt.timezone.utc)
    end = solution_end('-211', '500@399', t0.strftime('%Y-%m-%d %H:%M')) - dt.timedelta(hours=1)
    rows = horizons('-211', '500@399', t0.strftime('%Y-%m-%d %H:%M'), end.strftime('%Y-%m-%d %H:%M'), '1h')
    R = {'src': 'JPL Horizons, target -211, geocentric ecliptic vectors', 'launch': ms(launch),
         'built': NOW.strftime('%Y-%m-%d'), 'solution_end': ms(rows[-1][0]),
         't0': ms(rows[0][0]), 'step': 3600000, 'n': len(rows), 'p': [lon_km(r) for r in rows]}
    (ROOT / '_solarlab/_roman.js').write_text('window.ROMAN = ' + json.dumps(R, separators=(',', ':')) + ';\n')
    return len(rows), rows[-1][0]


def bake_l2():
    start = (NOW - dt.timedelta(days=7)).replace(minute=0, second=0, microsecond=0)
    stop = start + dt.timedelta(days=127)
    out = {'src': 'JPL Horizons, geocentric ecliptic vectors', 'built': NOW.strftime('%Y-%m-%d')}
    for key, cmd in (('jwst', '-170'), ('euclid', '-680')):
        rows = horizons(cmd, '500@399', start.strftime('%Y-%m-%d %H:%M'), stop.strftime('%Y-%m-%d %H:%M'), '6h')
        out[key] = {'t0': ms(rows[0][0]), 'step': 6 * 3600000, 'n': len(rows), 'p': [lon_km(r) for r in rows]}
    (ROOT / '_solarlab/_l2craft.js').write_text('window.L2CRAFT = ' + json.dumps(out, separators=(',', ':')) + ';\n')


def bake_parker():
    """Heliocentric distance (AU) and speed (km/s), 3-hourly, two days back to 150 ahead;
    perihelia are the local minima, refined to the hour."""
    AU = 149597870.7
    start = (NOW - dt.timedelta(days=2)).replace(minute=0, second=0, microsecond=0)
    rows = horizons('-96', '500@10', start.strftime('%Y-%m-%d %H:%M'),
                    (start + dt.timedelta(days=152)).strftime('%Y-%m-%d %H:%M'), '3h')
    ser = [[round(math.sqrt(r[1]**2 + r[2]**2 + r[3]**2) / AU, 5),
            round(math.sqrt(r[4]**2 + r[5]**2 + r[6]**2), 2)] for r in rows]
    peri = []
    for i in range(1, len(ser) - 1):
        if ser[i][0] < 0.2 and ser[i][0] <= ser[i - 1][0] and ser[i][0] < ser[i + 1][0]:
            c = rows[i][0]
            fine = horizons('-96', '500@10', (c - dt.timedelta(hours=4)).strftime('%Y-%m-%d %H:%M'),
                            (c + dt.timedelta(hours=4)).strftime('%Y-%m-%d %H:%M'), '10m')
            best = min(fine, key=lambda r: r[1]**2 + r[2]**2 + r[3]**2)
            peri.append({'t': ms(best[0]), 'au': round(math.sqrt(best[1]**2 + best[2]**2 + best[3]**2) / AU, 5),
                         'kms': round(math.sqrt(best[4]**2 + best[5]**2 + best[6]**2), 1)})
    return {'src': 'JPL Horizons, target -96, heliocentric', 't0': ms(rows[0][0]), 'step': 3 * 3600000,
            'n': len(ser), 's': ser, 'perihelia': peri}


# ── WEBB: STScI's published observing schedule ───────────────────────────────
SCHED_IDX = 'https://www.stsci.edu/jwst/science-execution/observing-schedules'


def bake_webb_schedule():
    idx = get(SCHED_IDX).decode('utf-8', 'replace')
    links = sorted(set(re.findall(r'href="([^"]*_documents/(\d{8})_report_\d{8}\.txt)"', idx)), key=lambda x: x[1])
    if not links: raise RuntimeError('no schedule links on the index page')
    # STScI posts next week's file before this week ends, and the newest can START in the future (2026-10-03: the
    # 10-05 file was newest; the card went blank and the WEBB tab vanished). Read the last two and merge them.
    rows = []
    for href, week in links[-2:]:
        url = href if href.startswith('http') else 'https://www.stsci.edu' + href
        try: rows += _sched_rows(url)
        except Exception as e: print('  schedule file failed', url[-40:], e)
    rows = sorted({(r['visit'], r['t']): r for r in rows}.values(), key=lambda r: r['t'])
    if len(rows) < 5: raise RuntimeError('schedule parsed to %d rows' % len(rows))
    return {'src': url, 'page': SCHED_IDX, 'week': week, 'start': rows[0]['t'],
            'end': max(r['t'] + r['dur'] * 1000 for r in rows), 'rows': rows}


def _sched_rows(url):
    txt = get(url).decode('utf-8', 'replace').split('\n')
    hi = next(i for i, l in enumerate(txt) if l.startswith('VISIT ID'))
    dashes = txt[hi + 1]
    spans = [(m.start(), m.end()) for m in re.finditer(r'-+', dashes)]
    names = [txt[hi][a:b + 2].strip() for a, b in spans]
    rows = []
    for line in txt[hi + 2:]:
        if not line.strip(): continue
        f = {names[k]: line[a:(spans[k + 1][0] if k + 1 < len(spans) else len(line))].strip() for k, (a, b) in enumerate(spans)}
        vt, start = f.get('VISIT TYPE', ''), f.get('SCHEDULED START TIME', '')
        if not vt.startswith('PRIME') or not re.match(r'\d{4}-\d\d-\d\dT', start): continue
        d = re.match(r'(\d+)/(\d+):(\d+):(\d+)', f.get('DURATION', ''))
        dur = (int(d[1]) * 86400 + int(d[2]) * 3600 + int(d[3]) * 60 + int(d[4])) if d else 0
        t = dt.datetime.strptime(start, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=dt.timezone.utc)
        rows.append({'t': ms(t), 'dur': dur, 'inst': f.get('SCIENCE INSTRUMENT AND MODE', ''),
                     'target': f.get('TARGET NAME', ''), 'cat': f.get('CATEGORY', ''),
                     'kw': f.get('KEYWORDS', ''), 'visit': f.get('VISIT ID', '')})
    return rows


# ── NASA MAST: what Hubble and Webb observed lately ──────────────────────────
def mast(coll, days=2):
    now_mjd = time.time() / 86400 + 40587
    req = {'service': 'Mast.Caom.Filtered', 'format': 'json', 'pagesize': 3000, 'page': 1,
           'params': {'columns': 'instrument_name,target_name,t_min,t_exptime,obs_id,jpegURL,dataRights,'
                                 'target_classification,obs_title,proposal_id,filters',
                      'filters': [{'paramName': 'obs_collection', 'values': [coll]},
                                  {'paramName': 'intentType', 'values': ['science']},
                                  {'paramName': 't_min', 'values': [{'min': now_mjd - days, 'max': now_mjd + 1}]}]}}
    j = json.loads(get('https://mast.stsci.edu/api/v0/invoke',
                       data=urllib.parse.urlencode({'request': json.dumps(req)}).encode(), timeout=180))
    if j.get('status') != 'COMPLETE': raise RuntimeError('MAST %s: %s' % (coll, j.get('msg')))
    return j['data']


def mjd_ms(m): return int((m - 40587) * 86400000)


def bake_mast(coll):
    rows = mast(coll)
    if not rows: rows = mast(coll, 6)              # Webb's MAST rows can lag past two days (0 on 2026-10-03)
    newest = {}
    for r in rows:                                  # one line per target: its latest visit
        k = r['target_name']
        if k not in newest or r['t_min'] > newest[k]['t_min']: newest[k] = r
    items = sorted(newest.values(), key=lambda r: -r['t_min'])[:14]
    out = []
    for r in items:
        it = {'target': r['target_name'], 'inst': r['instrument_name'], 't': mjd_ms(r['t_min']),
              'title': (r['obs_title'] or '').strip(), 'cls': r['target_classification'] or '',
              'prop': r['proposal_id'], 'public': r['dataRights'] == 'PUBLIC'}
        out.append(it)
    return {'n_obs': len(rows), 'n_targets': len(newest), 'newest': mjd_ms(max(r['t_min'] for r in rows)) if rows else None,
            'items': out}


# ── WHY: each programme's own abstract (user 2026-09-24: "could you add a reason/purpose") ──
# STScI publishes every Hubble and Webb programme as a PDF with an ABSTRACT section written by
# the proposers. The card quotes the sentence that states the aim, VERBATIM -- their words, not
# ours -- plus the category (GO = science, CAL = calibration, ...). Cached by programme id in
# observatories.json, so each PDF is fetched once. Results are not a thing we can show: these
# observations are hours old; findings come out in papers months or years later.
AIM_RX = re.compile(r'\b(we (?:propose|seek|will|aim|request|plan|use|intend)|this (?:program|proposal|project) (?:will|aims|is designed|seeks)|here we|our goal|the goal of|in order to|to (?:measure|determine|test|search|study|characteri[sz]e|map|constrain|monitor|detect|obtain|image|calibrate|track))', re.I)


def program_pdf(obs, pid):
    kind = 'jwst' if obs == 'JWST' else 'hst'
    return 'https://www.stsci.edu/%s-program-info/download/%s/pdf/%s/' % (kind, kind, pid)


def program_page(obs, pid):
    return ('https://www.stsci.edu/jwst/science-execution/program-information?id=%s' % pid if obs == 'JWST'
            else 'https://www.stsci.edu/hst-program-info/program/?program=%s' % pid)


def fetch_abstract(obs, pid):
    import io as _io
    from pypdf import PdfReader
    raw = get(program_pdf(obs, pid), timeout=60, tries=2)
    rd = PdfReader(_io.BytesIO(raw))
    pages = [(pg.extract_text() or '') for pg in rd.pages[:12]]
    t = '\n'.join(pages)
    cat = re.search(r'Proposal Category:\s*([A-Z/]+)', t)
    i = t.find('ABSTRACT')
    if i < 0: return {'cat': cat.group(1) if cat else '', 'aim': ''}
    # Some PDFs interleave the visit table with the abstract (HST 17734): keep prose lines only.
    TABLE = re.compile(r'\d{2}-[A-Z][a-z]{2}-\d{4}|^\s*\d{1,3} \(\d+\)|^\s*(?:(?:COS|STIS|WFC3|ACS|NICMOS|FGS|NIRCAM|NIRSPEC|MIRI|NIRISS)/\S+\s*)+$|^Visit|^with Visit|Proposal \d+ \(STScI|^\s*\d+\s*$|^Name Institution|\(PI\)|\(CoI\)', re.I)
    keep = []
    for ln in t[i + 8:].split('\n'):
        if re.match(r'\s*(?:OBSERVING DESCRIPTION|OBSERVATION SUMMARY|TARGETS|SCIENTIFIC JUSTIFICATION|Observing Description)\b', ln): break
        if TABLE.search(ln) or not ln.strip(): continue
        keep.append(ln.strip())
    body = re.sub(r'\s+', ' ', ' '.join(keep)).strip()
    sents = re.split(r'(?<=[.!?])\s+(?=[A-Z(])', body)
    aim = next((x for x in sents if AIM_RX.search(x)), sents[0] if sents else '')
    return {'cat': cat.group(1) if cat else '', 'aim': aim.strip()[:420]}


def attach_aims(out, prev):
    cache = dict(prev.get('aims') or {})
    want = []
    for key, obs in (('hubble_obs', 'HST'), ('webb_obs', 'JWST')):
        for it in (out.get(key) or {}).get('items', []):
            if it.get('prop'): want.append((obs, str(it['prop'])))
    for r in (out.get('webb') or {}).get('rows', []):
        m = re.match(r'(\d+):', r.get('visit', ''))
        if m and r['t'] + r['dur'] * 1000 > ms(NOW) - 86400000: want.append(('JWST', m.group(1)))
    fetched = 0
    for obs, pid in dict.fromkeys(want):
        k = obs + ':' + pid
        if k in cache or fetched >= 40: continue
        try:
            cache[k] = fetch_abstract(obs, pid); fetched += 1
        except Exception as e:
            print('  abstract failed', k, e)
        cache.setdefault(k, {'cat': '', 'aim': ''})
        cache[k]['page'] = program_page(obs, pid)
    for k in cache: cache[k].setdefault('page', program_page(*k.split(':')))
    out['aims'] = cache
    print('aims cached', len(cache), 'fetched', fetched)


# ── ROMAN: where it is and what the mission team says (user 2026-09-24: "add a 4th spot for roman updates") ──
ROMAN_BLOG = 'https://science.nasa.gov/blogs/roman/feed/'
ROMAN_FEEDS = ['https://science.nasa.gov/category/missions/roman-space-telescope/feed/', ROMAN_BLOG]


def bake_roman_card():
    """Distance from Earth (true 3-D range, 6-hourly across the delivered solution) and the
    newest posts from NASA's Roman mission blog -- titles and the lead sentence verbatim."""
    import html as _h
    launch = dt.datetime(2026, 8, 30, 11, 26, 4, tzinfo=dt.timezone.utc)
    end = solution_end('-211', '500@399', '2026-08-30 12:00') - dt.timedelta(hours=1)
    start = max(launch + dt.timedelta(hours=1), NOW - dt.timedelta(days=2)).replace(minute=0, second=0, microsecond=0)
    out = {'launch': ms(launch), 'arrive_approx': ms(dt.datetime(2026, 11, 30, 11, 26, tzinfo=dt.timezone.utc)),
           'solution_end': ms(end), 'blog': 'https://science.nasa.gov/mission/roman-space-telescope/'}
    if start < end:
        rows = horizons('-211', '500@399', start.strftime('%Y-%m-%d %H:%M'), end.strftime('%Y-%m-%d %H:%M'), '6h')
        out['range'] = {'t0': ms(rows[0][0]), 'step': 6 * 3600000, 'n': len(rows),
                        'km': [round(math.sqrt(r[1]**2 + r[2]**2 + r[3]**2)) for r in rows],
                        'kms': [round(math.sqrt(r[4]**2 + r[5]**2 + r[6]**2), 3) for r in rows]}
    posts = []
    items = []
    for feed in ROMAN_FEEDS:   # the mission's category feed and the blog, newest first (2026-12-07: the first images were mission articles, not blog posts)
        try: items += re.findall(r'<item>(.*?)</item>', get(feed).decode('utf-8', 'replace'), re.S)[:12]
        except Exception as e: print('  roman feed', feed, e)
    for it in items:
        g = lambda t: (re.search(r'<%s>(.*?)</%s>' % (t, t), it, re.S) or [None, ''])[1]
        desc = _h.unescape(re.sub(r'<[^>]+>', '', g('description').replace('<![CDATA[', '').replace(']]>', '')))
        desc = re.sub(r'\s+', ' ', desc).strip()
        lead = first_sentence(desc)
        try: when = ms(dt.datetime.strptime(g('pubDate').strip()[:25], '%a, %d %b %Y %H:%M:%S'))
        except Exception: when = None
        title = _h.unescape(re.sub(r'<[^>]+>', '', g('title'))).strip()
        if re.fullmatch(r'(?i)(roman )?(image |video )?(gallery|news)', title) or when is None: continue   # the feed's standing pages
        posts.append({'title': title, 'link': g('link').strip(), 't': when, 'lead': lead})
    seen = set(); posts = [q for q in sorted(posts, key=lambda q: -q['t']) if not (q['link'] in seen or seen.add(q['link']))][:5]
    if not posts: raise RuntimeError('no Roman blog posts parsed')
    out['posts'] = posts
    return out


# ── ROMAN VIDEOS (user 2026-12-09: "yes add the roman videos row") ──
# Every Roman science post on NASA's mission feed embeds a YouTube video; some also carry a short clip NASA hosts itself
# (assets.science.nasa.gov ... .mp4), which plays inline. Each post page is read once: a post already baked keeps its entry.
def bake_roman_videos(prev=None):
    import html as _h
    known = {v['link']: v for v in ((prev or {}).get('posts') or [])}
    items = []
    try: items = re.findall(r'<item>(.*?)</item>', get(ROMAN_FEEDS[0]).decode('utf-8', 'replace'), re.S)[:20]
    except Exception as e: print('  roman videos feed', e)
    posts = []
    for it in items:
        g = lambda t: (re.search(r'<%s>(.*?)</%s>' % (t, t), it, re.S) or [None, ''])[1]
        title = _h.unescape(re.sub(r'<[^>]+>', '', g('title').replace('<![CDATA[', '').replace(']]>', ''))).strip(); link = g('link').strip()
        try: when = ms(dt.datetime.strptime(g('pubDate').strip()[:25], '%a, %d %b %Y %H:%M:%S'))
        except Exception: when = None
        if not link or when is None or re.fullmatch(r'(?i)(roman )?(image |video )?(gallery|news)', title): continue
        if link in known: posts.append(known[link]); continue
        try: pg = _h.unescape(get(link).decode('utf-8', 'replace'))
        except Exception as e: print('  roman video page', link[-60:], e); continue
        yt = list(dict.fromkeys(re.findall(r'youtube(?:-nocookie)?\.com/embed/([\w-]{11})', pg)))
        mp4 = list(dict.fromkeys(re.findall(r'https://assets\.science\.nasa\.gov/content/dam/science/missions/rst/[^"\'\s<>]+\.mp4', pg)))
        if not yt and not mp4: continue
        og = re.search(r'<meta property="og:image" content="([^"]+)"', pg)
        posts.append({'title': title, 'link': link, 't': when, 'yt': yt[:1], 'mp4': mp4[:2], 'poster': og.group(1) if og else ''})
    if not posts and prev: return prev
    posts.sort(key=lambda q: -q['t'])
    return {'posts': posts[:12]}


# ── PHOTOS + NEWS per observatory (user 2026-09-24: "add a tab ... for their latest photos
#    and maybe another tab for latest news") ──────────────────────────────────────────────
# NASA's mission blogs (public domain; each post's own lead image) and ESA/Webb's image and
# release feeds (CC BY 4.0 -- the credit travels with every picture). Titles and lead
# sentences verbatim.
# Per-source credit and licence. ESA's own site (Euclid) is CC BY-SA 3.0 IGO; NOIRLab (Rubin) is
# CC BY 4.0 like ESA/Webb; NASA is public domain.
SRC = {'nasa':    {'from': 'NASA',     'credit': 'NASA',                  'lic': 'public domain'},
       'esa':     {'from': 'ESA/Webb', 'credit': 'ESA/Webb, NASA & CSA',  'lic': 'CC BY 4.0'},
       'esaint':  {'from': 'ESA',      'credit': 'ESA/Euclid/Euclid Consortium/NASA', 'lic': 'CC BY-SA 3.0 IGO'},
       'esasolo': {'from': 'ESA',      'credit': 'ESA & NASA/Solar Orbiter', 'lic': 'CC BY-SA 3.0 IGO'},
       'esabepi': {'from': 'ESA',      'credit': 'ESA/BepiColombo',       'lic': 'CC BY-SA 3.0 IGO'},
       'nrao':    {'from': 'NRAO',     'credit': 'NRAO/AUI/NSF',          'lic': 'CC BY 4.0'},
       'nso':     {'from': 'NSO',      'credit': 'NSF/NSO/AURA',          'lic': 'CC BY 4.0'},
       'esagaia': {'from': 'ESA',      'credit': 'ESA/Gaia/DPAC',         'lic': 'CC BY-SA 3.0 IGO'},
       'esahst':  {'from': 'ESA/Hubble', 'credit': 'ESA/Hubble & NASA',  'lic': 'CC BY 4.0'},
       'noirlab': {'from': 'NOIRLab',  'credit': 'NSF\u2013DOE Vera C. Rubin Observatory/NOIRLab/SLAC/AURA', 'lic': 'CC BY 4.0'}}
# NOIRLab's feeds cover all of its telescopes and its outreach: Rubin items only, and no event photos
RUBIN_ONLY = re.compile(r'\brubin\b', re.I)
NOT_RUBIN_SKY = re.compile(r'visitor|activit|colou?ring|workshop|panel|celebrat|graduat|recognition|career|student|school|outreach|construction|summit road|dome|mirror|camera|lsstcam', re.I)
# ESA's NEW SITE (2026-11-04): the rssfeed/ URLs and the /var/esa/storage/ pictures went 404 the day esa.int relaunched; the mission
# search API (www.esa.int/api/search) lists each mission's pictures and articles, read by esa_new_items below
EUCLID_FEED = 'esanew:img:158558'   # ESA subject ids: Euclid 158558, Solar Orbiter 158549, Gaia 158540
FEEDS = {
    'webb':   {'photos': [('esa', 'https://esawebb.org/images/feed/')],
               'news':   [('nasa', 'https://science.nasa.gov/blogs/webb/feed/'), ('esa', 'https://esawebb.org/news/feed/')]},
    # ESA/Hubble's picture of the month (weekly until 2025; its old /potw/ feed stopped at 2552a, this one is current)
    'hubble': {'photos': [('nasa', 'https://science.nasa.gov/category/missions/hubble/feed/'), ('esahst', 'https://feeds.feedburner.com/hubble_potw')],
               'news':   [('nasa', 'https://science.nasa.gov/category/missions/hubble/feed/')]},
    # the mission's own category feed as well as the blog (2026-12-07: the first images went out as mission articles; the blog never carried them)
    'roman':  {'photos': [('nasa', 'https://science.nasa.gov/category/missions/roman-space-telescope/feed/'), ('nasa', 'https://science.nasa.gov/blogs/roman/feed/')],
               'news':   [('nasa', 'https://science.nasa.gov/category/missions/roman-space-telescope/feed/'), ('nasa', 'https://science.nasa.gov/blogs/roman/feed/')]},
    'parker': {'photos': [('nasa', 'https://science.nasa.gov/blogs/parker-solar-probe/feed/')],
               'news':   [('nasa', 'https://science.nasa.gov/blogs/parker-solar-probe/feed/')]},
    # added 2026-09-24 (user: "add them"): Euclid, Rubin, SPHEREx, Chandra, Voyager
    'euclid':  {'photos': [('esaint', 'esanew:img:158558')], 'news': [('esaint', 'esanew:news:158558')]},
    'rubin':   {'photos': [('noirlab', 'https://noirlab.edu/public/images/feed/'), ('noirlab', 'https://noirlab.edu/public/news/feed/')],
                'news':   [('noirlab', 'https://noirlab.edu/public/news/feed/')]},
    'spherex': {'photos': [('nasa', 'https://science.nasa.gov/category/missions/spherex/feed/')],
                'news':   [('nasa', 'https://science.nasa.gov/category/missions/spherex/feed/')]},
    'chandra': {'photos': [('nasa', 'https://science.nasa.gov/category/missions/chandra/feed/')],
                'news':   [('nasa', 'https://science.nasa.gov/category/missions/chandra/feed/')]},
    # Voyager takes no new pictures (its cameras were switched off in 1990): news only
    'voyager': {'photos': [], 'news': [('nasa', 'https://science.nasa.gov/blogs/voyager/feed/')]},
    # added 2026-10-03 (user: "do all of them"): Juno at Jupiter, New Horizons in the Kuiper belt
    'juno':    {'photos': [('nasa', 'https://science.nasa.gov/category/missions/juno/feed/')],
                'news':   [('nasa', 'https://science.nasa.gov/category/missions/juno/feed/')]},
    # added 2026-10-03 (user: "more on satellites - ... NRAO, SOLAR ORBITER"): NRAO's own gallery is CC BY 4.0
    'solo':    {'photos': [('esasolo', 'esanew:img:158549')],
                'news':   [('esasolo', 'esanew:news:158549'),
                           ('nasa', 'https://science.nasa.gov/category/missions/solar-orbiter/feed/')]},
    # NRAO's gallery is site photography and illustrations (dropped 2026-10-03); its NEWS posts lead with the radio maps
    'nrao':    {'photos': [('nrao', 'https://public.nrao.edu/news/feed/')],
                'news':   [('nrao', 'https://public.nrao.edu/news/feed/')]},
    'inouye':  {'photos': [], 'news': [('nso', 'https://nso.edu/feed/')]},
    # added 2026-10-03 (user: "retired GAIA data / INSAR / NISAR volcanos?")
    'gaia':    {'photos': [('esagaia', 'esanew:img:158540')],
                'news':   [('esagaia', 'esanew:news:158540')]},
    'nisar':   {'photos': [('nasa', 'https://science.nasa.gov/category/missions/nisar/feed/')],
                'news':   [('nasa', 'https://science.nasa.gov/category/missions/nisar/feed/')]},
    # added 2026-11-30 (user: "do we track Bepicolombo going to mercury?" -> "do 1 and 2"): in Mercury orbit since 2026-11-21; ESA subject id 158543
    'bepi':    {'photos': [('esabepi', 'esanew:img:158543')], 'news': [('esabepi', 'esanew:news:158543')]},
    'nh':      {'photos': [('nasa', 'https://science.nasa.gov/category/missions/new-horizons/feed/')],
                'news':   [('nasa', 'https://science.nasa.gov/category/missions/new-horizons/feed/')]},
}


ESA_MON = {m: i + 1 for i, m in enumerate(('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'))}


def esa_new_items(spec):
    """ESA's relaunched site has no feeds; its own search API does the job: www.esa.int/api/search?category=multimedia&
    contentType=image&subjects[]=<mission id> (or category=news) returns the newest first, each with title, description, date
    ("30 Sep. 2025") and a resized thumbnail at its natural shape (~660 px; the originals run to 65 MB). spec is 'img:<id>' or
    'news:<id>'. For a picture's zoom the media page names a Micrio deep-zoom id; its IIIF service hands a 2400 px copy."""
    import html as _h
    kind, sid = spec.split(':', 1)
    q = 'category=multimedia&contentType=image' if kind == 'img' else 'category=news'
    j = json.loads(get('https://www.esa.int/api/search?%s&subjects%%5B%%5D=%s&pageSize=%d' % (q, sid, 48 if kind == 'img' else 12)).decode('utf-8'))
    res = next(iter((j.get('hits') or {}).values()), {}).get('results') or []
    out = []
    for r in res:
        link = next((c['url'] for c in r.get('cta') or [] if c.get('url', '').startswith('/')), '')
        if not link or not r.get('title'): continue
        link = 'https://www.esa.int' + link
        desc = re.sub(r'\s+', ' ', _h.unescape(re.sub(r'<[^>]+>', ' ', r.get('description') or ''))).strip()
        d = re.match(r'(\d{1,2}) (\w{3})\w*\.? (\d{4})', r.get('date') or '')
        when = ms(dt.datetime(int(d.group(3)), ESA_MON[d.group(2)], int(d.group(1)), 12, tzinfo=dt.timezone.utc)) if d and d.group(2) in ESA_MON else None
        th = ((r.get('thumbnail') or {}).get('single') or {}).get('url', '')
        cr = re.search(r'Credit[s]?:\s*([^.;]{3,160})', desc)
        out.append({'title': _h.unescape(r['title']).strip(), 'link': link, 't': when, 'lead': first_sentence(desc), 'img': th,
                    'credit': cr.group(1).strip() if cr else '', 'alt': '', 'desc': desc[:600], 'esa_zoom': kind == 'img'})
    return out


def esa_zoom(it):
    """The 2400 px copy for a picture that made the strip (one page read each, only for those): Micrio IIIF, else the thumb."""
    try:
        y = get(it['link'], timeout=40, tries=2).decode('utf-8', 'replace')
        mi = re.search(r'<micr-io id="([A-Za-z0-9]+)"', y)
        if mi: return 'https://iiif.micr.io/%s/full/2400,/0/default.jpg' % mi.group(1)
        fl = [u for u in re.findall(r'https://media\.esa\.int/[^"\' ]+?/image-thumb__\d+__fit_large/[^"\' ]+?\.webp', y) if '~-~' not in u and '@2x' not in u]
        if fl: return fl[0]
    except Exception as e: print('  esa zoom failed', it['link'][-50:], e)
    return it['img']


VIDEO_CARD = re.compile(r'yt[-_]?thumb|youtube[-_]?thumb|video[-_]?thumb|[-_]yt[-_]|thumbnail[-_]?yt', re.I)   # a video's cover art, lettered


def _items(url):
    import html as _h
    if url.startswith('esanew:'): return esa_new_items(url[7:])
    x = get(url).decode('utf-8', 'replace')
    out = []
    for it in re.findall(r'<item>(.*?)</item>', x, re.S)[:30]:
        g = lambda t: re.sub(r'^\s*<!\[CDATA\[(.*)\]\]>\s*$', r'\1', (re.search(r'<%s>(.*?)</%s>' % (t, t), it, re.S) or [None, ''])[1], flags=re.S)
        raw = g('description') + g('content:encoded')
        raw = raw.replace('<![CDATA[', '').replace(']]>', '')
        raw = re.sub(r'<p>\s*The post .*?appeared first on .*?</p>', '', raw, flags=re.S)   # WordPress feed boilerplate (NRAO) was read as a credit
        rawu = _h.unescape(raw)
        img = re.search(r'<img[^>]+src="([^"]+)"', raw) or re.search(r'<img[^>]+src="([^"]+)"', rawu)
        tag = re.search(r'<img[^>]*>', rawu)
        alt = re.search(r'alt="([^"]*)"', tag.group(0)) if tag else None
        enc = re.search(r'<enclosure[^>]+url="([^"]+)"', it) or re.search(r'<media:content[^>]+url="([^"]+)"', it)   # NRAO's gallery carries its picture only as media:content
        # A STORY LED BY A VIDEO (2026-10-09: four strips showed a YouTube embed as a broken picture): NASA's feed puts the
        # embed in media:content medium="video"; that is no picture, so the body's first <img> stands in for it.
        if enc and (re.search(r'medium="video"', enc.group(0)) or re.search(r'youtube\.com|youtu\.be|vimeo\.com', enc.group(1))): enc = None
        txt = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', rawu)).strip()
        lead = first_sentence(txt)
        # THE CREDIT ENDS AT ITS OWN ELEMENT (2026-10-09: "Artwork: NASA, ESA, Leah Hustak (STScI) Diligent sleuthing by
        # astronomers has broken open..." -- the old search ran on the tag-stripped text, where the caption and the first
        # paragraph had become one run, and cut "L. Jenkins" at the initial). Read it from the HTML, up to the next tag.
        # Every tag becomes a line break: a caption's text stays on its own line, NASA's "<span>Credits: </span><span>Artwork:
        # ...</span>" joins across the break, and a credit buried in an alt attribute vanishes with its tag.
        lines = _h.unescape(re.sub(r'<[^>]+>', '\n', raw))
        cr = re.search(r'Credit[s]?:\s*([^\n]{3,220}?)\s*(?:\n|$)', lines)
        if not cr: cr = re.search(r'Credit[s]?:\s*([^\n<]{3,160}?)(?:\s{2,}|$|\[|\. )', txt)
        if cr and re.search(r'Navigation|Photojournal\s+\w+\s+Photojournal|Share|Download', cr.group(1)): cr = None   # page menus scraped as a credit
        try:
            pd = g('pubDate').strip()
            when = ms(dt.datetime.strptime(pd[:25], '%a, %d %b %Y %H:%M:%S'))
            z = re.search(r'([+-])(\d\d)(\d\d)$', pd)          # ESA stamps +0200: honour the offset
            if z: when -= (1 if z.group(1) == '+' else -1) * (int(z.group(2)) * 60 + int(z.group(3))) * 60000
        except Exception: when = None
        _t = _h.unescape(re.sub(r'<[^>]+>', '', g('title'))).strip()
        if re.fullmatch(r'(?i)([\w ]{0,30} )?(image |video )?(gallery|news)', _t): continue   # a mission feed's standing pages (Roman Image Gallery, News), not posts (2026-12-07)
        pic = enc.group(1) if enc else (img.group(1) if img else '')
        # A VIDEO'S TITLE CARD IS NOT THE SKY (user 2026-12-09, of Roman's Beta Carinae post: "this one isnt right" -- the strip showed
        # "Roman-Coronagraph-YT-Thumb", the YouTube cover with ROMAN FIRST IMAGES lettered on it): take the body's next picture, else
        # the post page's other picture from the same asset folder (there: Roman-Beta-Carina-Thumb, the coronagraph image itself)
        if pic and VIDEO_CARD.search(pic):
            # only a picture from the video card's own asset folder: the body's other pictures can be stock stills (there: a 2023 spacecraft frame)
            fold = re.sub(r'\?.*$', '', pic).rsplit('/', 1)[0]; same = lambda tx: [u for u in re.findall(re.escape(fold) + r'/[^"\'\s<)?]+\.(?:jpe?g|png|webp)', tx) if not VIDEO_CARD.search(u)]
            alts = same(rawu)
            if not alts and g('link').strip():
                try: alts = same(_h.unescape(get(g('link').strip()).decode('utf-8', 'replace')))
                except Exception as e: print('  video-card swap', g('link')[:60], e)
            pic = alts[0] if alts else ''
        out.append({'title': _t, 'link': g('link').strip(), 't': when,
                    'lead': lead, 'img': pic, 'credit': cr.group(1).strip() if cr else '',
                    'alt': alt.group(1) if alt else '', 'desc': txt[:600]})
    return out


def _thumb(src, img):
    # animated GIFs ignore ?w= and run to 3-8 MB (measured 2026-09-24): never on a card
    if not img or re.search(r'\.gif(?:\?|$)', img, re.I): return ''
    if re.search(r'youtube\.com|youtu\.be|vimeo\.com', img, re.I): return ''   # a video page is not a picture
    # a post that only carries the agency logo has no photo to show
    if re.search(r'meatball|logo|insignia|nasa-worm', img, re.I): return ''
    if src == 'esa':
        m = re.search(r'/archives/images/[^/]+/([^/?]+)\.(?:jpg|png|tif)', img)
        return 'https://cdn.esawebb.org/archives/images/thumb300y/%s.jpg' % m.group(1) if m else img
    if src == 'esahst':
        m = re.search(r'/archives/images/[^/]+/([^/?]+)\.(?:jpg|png|tif)', img)
        return 'https://cdn.esahubble.org/archives/images/thumb300y/%s.jpg' % m.group(1) if m else img
    if src == 'noirlab':
        m = re.search(r'/archives/images/[^/]+/([^/?]+)\.(?:jpg|png|tif)', img)
        return 'https://storage.noirlab.edu/media/archives/images/thumb300y/%s.jpg' % m.group(1) if m else img
    if src in ('esaint', 'esasolo', 'esagaia', 'esabepi', 'nrao'): return img
    return re.sub(r'\?.*$', '', img).replace(' ', '%20') + '?w=640'


# ONLY DEEP SPACE AND DATA (user 2026-09-24: "dont show rockets and take offs, i only want deep
# space and data analysis / visuals"). Anything that reads as the mission rather than the sky is
# dropped; NASA's blog images must also name a science subject, because those blogs mix launch,
# hardware and team photos in with the science. ESA/Webb's image feed is science by construction.
NOT_SKY = re.compile(r'launch|rocket|falcon|booster|lift-?off|launch ?pad|clean ?room|technician|engineer|\bcrew\b|\bteam\b|'
                     r'ceremony|briefing|amendment|\broses\b|solicitation|funding|proposals? due|landing|install|assembl|integrat|deploy|antenna|visor|hardware|thermal protection|'
                     r'\btps\b|heat shield|fitting|spacecraft|mission control|logo|meatball|insignia|astronaut|facility|'
                     r'trajectory animation|mid-course|artist.s (?:concept|illustration|rendering) of (?:the )?(?:roman|parker|webb|hubble)|'
                     # 2026-10-10 (user: "hubble has a model of itself in the latest photos, i dont want that for any of them, just space photos"):
                     # NASA's education turntable of two telescopes, a citizen-science cartoon, a bridge, an infographic
                     r'turntable|/education/|transparent background|\bvs\.? |citizen scien|\bbridges?\b|infographic|checks? in\b|'
                     # ESA's new search API (2026-11-04) names its infographics and control-room shots plainly: a fleet chart, a journey diagram, a stats card
                     r'science fleet|final commands|sky-scanning complete|journey around|in numbers|by the numbers', re.I)
NOT_SKY_DESC = re.compile(r'laborator|planetary scientist|\bscientists? (?:on|at|in|from)\b|photo was (?:captured|taken) at|\bsimulant\b|samples? (?:of|prepared|packed)|'
                          r'packed for delivery|the making of|control room|mission control|celebrat|\bcheers?\b|competition|cartoon|puppet|postcard|collage|'
                          r'\bposed?\b|portrait of|\binterview', re.I)
ESA_REAL = re.compile(r"\b(?:image|images|imaged|taken|captured|acquired|measured|measurement|observ\w*|photograph\w*|camera|cameras|selfie|M-CAM|data|sees?|seen|views?|viewed|mosaic)\b", re.I)
IS_SKY = re.compile(r'galax|nebula|cluster|supernova|\bstars?\b|stellar|planet|exoplanet|\bmoons?\b|jupiter|saturn|uranus|neptune|'
                    r'volcan|erupt|lava|comet|asteroid|kuiper|\bio\b|europa|ganymede|callisto|pluto|charon|arrokoth|aurora|\bsun\b|solar wind|corona|\bcme\b|wispr|flare|spectr|light curve|\bdata\b|chart|graph|'
                    r'\bplot\b|\bmap\b|visuali|simulat|deep field|universe|cosmic|\bdust\b|black hole|quasar|lens|potm|infrared|'
                    r'x-ray|ultraviolet|protostar|disk|jet\b|remnant|dwarf|milky way|heliosphere|magnetic', re.I)


# NO ARTIST'S CONCEPTS (user 2026-10-03: "make a rule to never show artist concepts as photos for the satellites"). A
# picture strip under a telescope reads as what it SAW; an illustration there is a fake photo. Dropped when the title,
# alt text or the opening of the description says so, or the credit is an art studio (ESA/ATG medialab).
ARTIST = re.compile(r"artist\W{0,3}s?\W+(?:concept|impression|illustration|rendering|depiction|conception|view|representation|interpretation|animation)|"
                    r"\billustration\b|\bconcept art\b|\banimation still\b|\brendering of\b|\bartwork\b|\billustrated\b", re.I)
ART_CREDIT = re.compile(r"ATG medialab|ATG Europe|Science Office|illustration|^\s*(?:artwork|animation|concept|rendering)\s*:", re.I)


# ONLY WHAT THEY SEE (user 2026-10-03: "i dont like the land based photos either, i dont want to show the equipment and
# sites, i mostly want to focus on the data and photos theyre getting"). Telescopes at night, signs, antennas, buildings,
# staff and event graphics are dropped from every strip -- by title/alt words and by the tell-tale filenames (NRAO's
# PIG-nnn public-information graphics are its illustrations; *_pano, DSC0000 camera files, headers and collages).
SITE = re.compile(r"\b(?:antennas?|dish(?:es)?|signs?|street ?light|tower|transporter|control building|workers?|suit up|"
                  r"model for ar|construction|dedication|sundial|panoramic|blue hour|moonrise|moonset|lightning|operations support|"
                  r"facility|clean ?room|open house|staff|meeting|ceremony|summit|dome|mirrors?|technicians?|engineers?|"
                  r"under the stars|at night)\b", re.I)
# + array "config" shots (VLA in D configuration), planes, pre-2000 years (historic photos), camera file codes (J3B6463, IMG 1234)
SITE_FN = re.compile(r"config|mirror|\bplane\b|aircraft|\b(?:18|19)\d\d\b|\b[a-z]\d[a-z]\d{4}\b|\bimg \d{3,}|night|pano|moonset|moonrise|\bdsc\s?\d|header|graphic|collage|open house|staff|\baas\b|\bill\s?\d|\bill\b|pig\s?\d", re.I)


# people at work (the alt text describes them -- NOT NASA's crop=faces URL hint, which is on every image), a spacecraft drawn "in space", and
# aurora photographed from the ground ("Aurora near Mallorca") are not what the telescope took either
PEOPLE_ALT = re.compile(r"\b(?:women|men|people|person|team members?|seen from behind|monitors|in space)\b", re.I)
GROUND_SKY = re.compile(r"aurora\W+(?:near|over|above|in|from|at)\W", re.I)


def is_site(it):
    raw = it.get('img') or it.get('thumb') or ''
    fn = re.sub(r'[_\-]+', ' ', re.sub(r'\?.*$', '', raw).rsplit('/', 1)[-1])
    return bool(SITE.search(it.get('title', '') + ' ' + it.get('alt', '')) or SITE_FN.search(fn)
                or PEOPLE_ALT.search(it.get('alt', ''))
                or re.search(r'\bStories$', it.get('title', ''))   # a NASA listing page: its lead picture is whatever post is on top (a team photo)
                or GROUND_SKY.search(it.get('title', '') + ' ' + fn))


def is_artwork(it):
    # the picture's own filename often says it when no caption does (ESA: LKH_Milky_Way_merger_artist_s_impression.jpg)
    fn = re.sub(r'[_\-]+', ' ', re.sub(r'\?.*$', '', it.get('img') or it.get('thumb') or '').rsplit('/', 1)[-1])
    return bool(ARTIST.search(' '.join([it.get('title', ''), it.get('alt', ''), (it.get('desc', '') or '')[:600], fn]))
                or ART_CREDIT.search(it.get('credit', '') or ''))


# CHARTS ARE NOT THE SKY (user 2026-10-23: "james webb is showing two graphs"): ESA's release pages type each picture -- Chart
# (a spectrum, a plot), Artwork, Simulation -- and only what a telescope took belongs in the strip. Titles catch the rest.
CHART = re.compile(r"\bposters?\b|\bspectr(?:um|a)\b|\bcharts?\b|\bgraphs?\b|\bplots?\b|\bdiagram|infographic|across time|\btimeline\b|light curve", re.I)
_ESA_TYPE = {}


def esa_type(link):
    m = re.match(r'https://(?:esawebb|esahubble)\.org/images/[^/]+/', link or '')
    if not m: return ''
    if m.group(0) not in _ESA_TYPE:
        try:
            t = re.sub(r'<[^>]+>', '\n', get(m.group(0), timeout=40, tries=2).decode('utf-8', 'replace'))
            k = re.search(r'Type:\s*\n\s*([A-Za-z ]+?)\s*\n', t)
            _ESA_TYPE[m.group(0)] = k.group(1).strip() if k else ''
        except Exception as e:
            print('  esa type failed', link[-40:], e); _ESA_TYPE[m.group(0)] = ''
    return _ESA_TYPE[m.group(0)]


# A NASA STORY'S FIGURE CAPTION says what its picture is ("This animation shows ... iron-25's spectral line", XRISM in Chandra's
# strip, 2026-10-23): the text right after the media file's last mention on the article page
CHART_CAP = re.compile(r"spectral line|\bspectr(?:um|a)\b|\bgraphs?\b|\bcharts?\b|\bplot(?:ted|s)?\b|\bdiagram|infographic|\billustration\b|artist.s concept", re.I)
_CAP = {}


def nasa_caption(it, th):
    link = it.get('link', ''); fn = re.sub(r'\?.*$', '', th or '').rsplit('/', 1)[-1].rsplit('.', 1)[0]
    if 'science.nasa.gov' not in link or len(fn) < 6: return ''
    if (link, fn) not in _CAP:
        try:
            t = get(link, timeout=40, tries=2).decode('utf-8', 'replace'); i = t.rfind(fn)
            _CAP[(link, fn)] = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', t[i:i + 1500]))).replace('To view this video please enable JavaScript, and consider upgrading to a web browser that supports HTML5 video', '')[:500] if i >= 0 else ''
        except Exception as e:
            print('  caption failed', link[-40:], e); _CAP[(link, fn)] = ''
    return _CAP[(link, fn)]


# THE RIGHT MISSION (user 2026-10-23: "filter the wrong mission posts too"): NASA's category feeds and ESA's science feeds also carry
# posts about other missions -- a Webb story in Hubble's strip, a TESS movie in SPHEREx's, IXPE in Chandra's, XMM-Newton in
# Euclid's, the Io Volcano Observer proposal in New Horizons'. A post goes when its title names another mission and not this one,
# when its picture's path or file name belongs to another mission, or when it is a roundup of several ("8 ... Missions").
OWN = {'webb': r'webb|jwst', 'hubble': r'hubble', 'chandra': r'chandra', 'euclid': r'euclid', 'rubin': r'rubin', 'spherex': r'spherex',
       'roman': r'roman', 'parker': r'parker', 'juno': r'juno', 'solo': r'solar orbiter', 'nrao': r'nrao|\bvla\b|vlba|alma|green bank|\bgbt\b',
       'bepi': r'bepicolombo|\bbepi\b|mercury', 'gaia': r'gaia', 'nisar': r'nisar', 'nh': r'new.horizons', 'voyager': r'voyager', 'inouye': r'inouye'}
OTHER = (r'webb|jwst|hubble|chandra|euclid|spherex|\btess\b|ixpe|xrism|xmm|nustar|\bswift\b|fermi|neowise|\bwise\b|kepler|cheops|plato|lisa|'
         r'io volcano observer|europa clipper|psyche|\blucy\b|osiris|\bdart\b|hera|juice|perseverance|curiosity|insight|maven|'
         r'\bmro\b|cassini|messenger|bepicolombo|soho|\bsdo\b|stereo|punch|proba|smile|landsat|sentinel|goes|\bpace\b|swot|icesat|grace')


def wrong_mission(key, it, th):
    own = OWN.get(key)
    if not own: return False
    title = it.get('title', '')
    if re.search(own, title, re.I): return False
    m = re.search(r'/missions/([a-z0-9-]+)/', th or '')
    if m and not re.search(own, m.group(1).replace('-', ' '), re.I): return True
    fn = re.sub(r'[_\-]+', ' ', re.sub(r'\?.*$', '', th or '').rsplit('/', 1)[-1])
    if re.search(OTHER, title, re.I) or re.search(OTHER, fn, re.I) and not re.search(own, fn, re.I): return True
    return bool(re.search(r'\bmissions\b', title, re.I))


def _is_sky(src, it):
    if CHART.search(it.get('title', '') + ' ' + it.get('alt', '')): return False
    if esa_type(it.get('link', '')) in ('Chart', 'Artwork', 'Simulation', 'Illustration'): return False
    if src == 'noirlab':
        blob = it.get('title', '') + ' ' + it.get('desc', '')
        if not RUBIN_ONLY.search(blob) or NOT_RUBIN_SKY.search(it.get('title', '') + ' ' + it.get('alt', '')): return False
    words = ' '.join([it.get('alt', ''), it.get('title', ''), it.get('img', ''), it.get('desc', '')[:300]])
    if NOT_SKY.search(it.get('alt', '') + ' ' + it.get('img', '') + ' ' + it.get('title', '')): return False
    # THE DESCRIPTION SAYS WHAT IT IS (user 2026-12-17, BepiColombo's strip: a lab rig, a scientist, a jar of test dust, a control room, a
    # celebration): ESA's new API gives no alt text, but each description opens by saying what the picture shows. ("team" is left out:
    # the real first image of Mercury's caption mentions the science operations team.)
    if NOT_SKY_DESC.search(it.get('title', '') + ' ' + (it.get('desc', '') or '')[:260]): return False
    # A PICTURE ESA TOOK SAYS SO (same day: two spacecraft renders and two flyby infographics stayed): from ESA's new search API a picture is
    # kept only when its title or the opening of its description speaks of an image, a camera, an observation or data, and is not a flyby
    # preview card written ahead of time ("will fly past")
    if src in ('esaint', 'esasolo', 'esagaia', 'esabepi'):
        dsc = (it.get('desc', '') or '')
        if not ESA_REAL.search(it.get('title', '') + ' ' + dsc[:400]) or re.search(r'\bwill (?:fly|pass|make|be)\b', dsc[:260]): return False
    # an ESA explainer card ("Why Solar Orbiter is angling towards the Sun's poles") is an infographic, not a picture of the sky
    if src.startswith('esa') and re.match(r'why\b', it.get('title', ''), re.I): return False
    # a NASA mission blog's illustrations are of the SPACECRAFT (e.g. Parker drawn against the Sun)
    if src == 'nasa' and re.search(r'illustrat|artist|concept|swingby|closeup|rendering', it.get('alt', '') + ' ' + it.get('img', ''), re.I): return False
    return src == 'esa' or bool(IS_SKY.search(words))


_HASH = {}
_GRAY = {}      # th -> a small grayscale copy, for the crop-tolerant test below


# THE SAME PICTURE, CROPPED OR REHOSTED (2026-11-13, user: "the satellite has a lot of duplicate photos" -> "check the other
# observatories for duplicates too"). SPHEREx's strip showed its Cygnus X ice map twice (NASA ran it full and cropped under two
# headlines) and three GREATEST HITS pictures again: the 8x8 hash cannot see a crop, and the hits are rehosted .webp copies
# whose titles and links differ from the feed's. Test: fine detail only (each image minus a 2.5 px blur, so a bright blob on
# black is not "the same" as another), one image slid over the other at seven scales (a crop down to 40% of the width), best
# normalised cross-correlation. Measured over every observatory's strip and hits, 2026-11-13: the real repeats 0.91-1.00; the
# closest DIFFERENT pair 0.77 (Voyager's Io and Triton); Webb's and Hubble's highest 0.45 and 0.60. Cut at 0.86.
SAME_CUT = 0.86


def _detail(im, w):
    from PIL import Image, ImageFilter
    import numpy as np
    h = max(8, round(im.size[1] * w / im.size[0]))
    a = im.resize((w, h), Image.BILINEAR)
    return np.asarray(a, float) - np.asarray(a.filter(ImageFilter.GaussianBlur(2.5)), float)


def _crop_score(A, B, W=96):
    import numpy as np
    from numpy.lib.stride_tricks import sliding_window_view as swv
    best = 0.0
    for X, Y in ((A, B), (B, A)):
        big = _detail(Y, W)
        for sc in (1.0, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4):
            sm = _detail(X, int(W * sc))[:big.shape[0]]
            hh, ww = sm.shape
            if hh > big.shape[0] or ww > big.shape[1]: continue
            win = swv(big, (hh, ww))[::2, ::2]
            s0 = sm - sm.mean(); ns = math.sqrt(float((s0 * s0).sum()))
            wm = win - win.mean(axis=(2, 3), keepdims=True); nw = np.sqrt((wm * wm).sum(axis=(2, 3)))
            den = nw * ns
            if ns <= 0: continue
            v = np.einsum('ijkl,kl->ij', wm, s0) / np.maximum(den, 1e-9)
            best = max(best, float(v.max()))
            if best >= SAME_CUT: return best
    return best


def _same_crop(th, kept, extra=()):
    """(True, what) when the picture at `th` repeats a kept thumb or one of `extra` (title, grayscale image) -- a crop counts."""
    a = _GRAY.get(th)
    if a is None: return False, None
    try:
        for k in kept:
            b = _GRAY.get(k)
            if b is not None and _crop_score(a, b) >= SAME_CUT: return True, k
        for t, b in extra:
            if _crop_score(a, b) >= SAME_CUT: return True, t
    except Exception as e:
        print('  crop test skipped', e)
    return False, None


def _classic_grays(cl):
    out = []
    try:
        from PIL import Image
        for c in cl:
            p = ROOT / c.get('img', '').lstrip('/')
            if c.get('img') and p.exists():
                g = Image.open(p).convert('L'); g.thumbnail((320, 320)); out.append(('GREATEST HITS: ' + c.get('title', ''), g))
    except Exception as e:
        print('  classics not loaded for the crop test', e)
    return out


def _fam(th):
    m = re.search(r'/archives/images/[a-z0-9]+/([a-z]+\d+)[a-z]?\.jpg', th or '')
    return m.group(1) if m else None


def _same_picture(th, kept):
    h = _HASH.get(th)
    return h is not None and any(_HASH.get(k) is not None and bin(h ^ _HASH[k]).count('1') <= 6 for k in kept)


def _looks_like_sky(th, maps_ok=False):
    """The picture itself: a text slide or banner is not the sky. Drops images wider than 3:1
    and near-white, colourless ones (measured on the "Hubble vs. Roman" quote card, 2026-09-24)."""
    try:
        import io as _io
        from PIL import Image, ImageStat
        im = Image.open(_io.BytesIO(get(th, timeout=40, tries=2))).convert('RGB')
        w, h = im.size
        if w > 3 * h or h > 3 * w: return False
        _g = im.convert('L'); _g.thumbnail((320, 320)); _GRAY[th] = _g
        g = im.convert('L').resize((8, 8))
        px = list(g.getdata()); avg = sum(px) / 64
        _HASH[th] = sum(1 << i for i, v in enumerate(px) if v > avg)
        im.thumbnail((96, 96))
        st = ImageStat.Stat(im)
        mean = sum(st.mean) / 3
        spread = sum(st.stddev) / 3
        if mean > 200 and spread < 45: return False
        # A FIGURE, NOT THE SKY (user 2026-10-23: "check hubble and the other telescopes for graphs"): the sky is never white,
        # a paper figure sits on white (Juno's Io maps with axes 48%/19%, SPHEREx's comet panels 44%, the Charon-light plate
        # 53%; every sky picture in the strips measured 0-1%). NISAR's radar maps are its pictures and keep their legends
        wf = sum(1 for r, g_, b in im.getdata() if r > 235 and g_ > 235 and b > 235) / (im.size[0] * im.size[1])
        if wf > 0.12 and not maps_ok: return False
        # LOOKS BROKEN (user 2026-10-03: "some look incomplete"): a panel padded with a big flat mid-grey (Juno JIRAM's
        # half-grey frame: 48% one value). A near-empty dark frame (Juno's tiny Thebe) is NOT tested: by brightness it is
        # indistinguishable from Rubin's faint deep field (0.16% vs 0.09% bright pixels), so a rule would drop real data
        from collections import Counter
        gp = list(im.convert('L').resize((96, 96)).getdata()); n = len(gp)
        mode, cnt = Counter(gp).most_common(1)[0]
        if 40 < mode < 220 and cnt / n > 0.4: return False
        return True
    except Exception as e:
        print('  thumb check failed', th[:80], e)
        return True


def esa_lead(url):
    import html as _h
    x = get(url, timeout=40, tries=2).decode('utf-8', 'replace')
    for p in re.findall(r'<p[^>]*>(.*?)</p>', x, re.S):
        t = re.sub(r'\s+', ' ', _h.unescape(re.sub(r'<[^>]+>', '', p))).strip()
        if len(t) > 80:
            t = re.sub(r'^Video:\s*[\d:]+\s*', '', t)          # an ESA video page opens with its running time
            t = re.sub(r'^\d{1,2} \w{3,9}\.? \d{4} publication date\s*(?:\d[\d,]* Views\s*)?', '', t, flags=re.I)   # the new site's page furniture ran into the first paragraph (2026-11-30: "24 SEP. 2026 publication date 563 Views Get ready...")
            if len(t) < 60: continue
            return first_sentence(t)
    return ''


# ── ZOOM RENDITION (2026-10-03; tap-to-zoom in the panel). ESA/Webb, ESA/Hubble and NOIRLab keep several sizes of each
#    picture beside the 300 px thumb; "large" runs from 1 MB to 777 MB (noirlab2618a), so it is never assumed: HEAD the
#    publication JPEG, then large under 8 MB, then the 1280 px screen copy. NASA's resizer takes ?w=2400 (no probe needed).
_FULL_CACHE = {}
def _full_for(url):
    m = re.match(r'(https://(?:cdn\.esawebb\.org|cdn\.esahubble\.org|storage\.noirlab\.edu/media)/archives/images)/[a-z0-9]+/([^/?]+)\.jpg', url or '')
    if not m:
        m2 = re.match(r'https://(esawebb|esahubble)\.org/images/([^/]+)/', url or '') or re.match(r'https://(noirlab)\.edu/public/images/([^/]+)/', url or '')
        if not m2: return None
        base = {'esawebb': 'https://cdn.esawebb.org/archives/images', 'esahubble': 'https://cdn.esahubble.org/archives/images',
                'noirlab': 'https://storage.noirlab.edu/media/archives/images'}[m2.group(1)]
        key = (base, m2.group(2))
    else:
        key = (m.group(1), m.group(2))
    if key in _FULL_CACHE: return _FULL_CACHE[key]
    best = None
    for size, cap in (('publicationjpg', 8e6), ('large', 8e6), ('screen', 3e6)):
        u = '%s/%s/%s.jpg' % (key[0], size, key[1])
        try:
            r = urllib.request.urlopen(urllib.request.Request(u, method='HEAD', headers=UA), timeout=30)
            n = int(r.headers.get('Content-Length') or 0)
            if r.status == 200 and 0 < n <= cap: best = u; break
        except Exception: pass
    _FULL_CACHE[key] = best
    return best


def bake_media(prev_media=None):
    # EACH OBSERVATORY ON ITS OWN (2026-10-09: NRAO answered GitHub's runners with 403 and the exception left the news
    # loop, so the WHOLE media block fell back to the previous bake -- four strips kept a YouTube embed as a broken
    # picture for a day). A source that fails keeps only its own last good copy; the others refresh.
    out = {}
    for key, f in FEEDS.items():
      try:
            photos, news, seen = [], [], set()
            # VIEW MORE (user 2026-09-27): a deeper list -- NASA's WordPress feeds carry 10 a page, so read page 2 too
            pages = []
            for src, url in f['photos']:
                pages.append((src, url))
                if src in ('nasa', 'nrao'): pages.append((src, url + ('&' if '?' in url else '?') + 'paged=2'))   # NRAO: few data images per page
            # never repeat a GREATEST HITS picture in the latest strip
            try: cl = json.loads((ROOT / '_solarlab/classics.json').read_text()).get(key, [])
            except Exception: cl = []
            clk = set(re.sub(r'\W+', '', c.get('title', '').lower()) for c in cl) | set(c.get('link', '') for c in cl)
            clg = _classic_grays(cl)        # and by the picture itself: the hits are rehosted copies
            page_items = []
            for src, url in pages:
                try: page_items.append((src, _items(url)))
                except Exception as e: print('  feed page failed', url[-60:], e)
            if key == 'nrao':
                # NRAO reuses gallery illustrations under news headlines that never say so: the gallery's own title for the
                # same file, and the caption on the news page ("This artist's representation ..."), decide
                gal = []
                for gp in ('https://public.nrao.edu/gallery/feed/', 'https://public.nrao.edu/gallery/feed/?paged=2'):
                    try: gal += _items(gp)
                    except Exception as e: print('  nrao gallery failed', e)
                page_items.append(('nrao-ban', gal))
                for _, its in page_items:
                    for it in its:
                        if _ != 'nrao-ban' and it.get('link'):
                            try:
                                t = re.sub(r'<[^>]+>', ' ', re.sub(r'<script.*?</script>|<style.*?</style>', '', get(it['link'], timeout=40, tries=2).decode('utf-8', 'replace'), flags=re.S))
                                raw_t = html.unescape(t)
                                cm = re.search(r'Credit:[ \t]*([^\n]{3,220}?)(?:\s{3,}|\n|$)', raw_t)   # the credit line, before the article's whitespace
                                t = re.sub(r'\s+', ' ', raw_t); i = t.find('Credit:')
                                it['desc'] = (t[max(0, i - 300):i] + ' ' + it.get('desc', '')) if i > 0 else it.get('desc', '')
                                # the page's own credit: NRAO posts carry other observatories' pictures
                                if cm:
                                    it['credit'] = cm.group(1).strip()
                                    if not re.match(r'(?:NSF/)?(?:AUI/)?NSF NRAO|NRAO/AUI/NSF|NSF/AUI/NSF', it['credit']): it['lic'] = 'licence: see source'
                            except Exception as e: print('  nrao page failed', it['link'][-50:], e)
            _base = lambda u: re.sub(r'-\d+x\d+$', '', re.sub(r'\?.*$', '', u or '').rsplit('/', 1)[-1].rsplit('.', 1)[0]).lower()
            banned = set(_base(it['img']) for _, its in page_items for it in its if it.get('img') and (is_artwork(it) or is_site(it)))
            for src, items in page_items:
                if src == 'nrao-ban': continue
                for it in items:
                    if re.sub(r'\W+', '', it['title'].lower()) in clk or it['link'] in clk: continue
                    if is_artwork(it) or is_site(it) or _base(it.get('img')) in banned: continue
                    # NISAR's feed also carries NASA's airborne radar campaigns: a jet on a runway is not the satellite's picture
                    # NRAO's tab shows what ITS telescopes took: the credit must name one (a Rubin photo led one radio story)
                    if key == 'nrao' and not re.search(r'NRAO|ALMA|\bVLA\b|VLBA|Green Bank|GBT', it.get('credit', '')): continue
                    if key == 'nisar' and re.search(r'\bflights?\b|aircraft|C-20A|airborne|UAVSAR', it['title'] + ' ' + it.get('alt', ''), re.I): continue
                    th = _thumb(src, it['img'])
                    if not th or th in seen or it['title'] in seen or not _is_sky(src, it) or not _looks_like_sky(th, key == 'nisar'): continue
                    if src == 'nasa' and CHART_CAP.search(nasa_caption(it, th)): continue
                    if wrong_mission(key, it, th): continue
                    if _same_picture(th, [p['thumb'] for p in photos]): continue
                    dup, what = _same_crop(th, [p['thumb'] for p in photos], clg)
                    if dup:
                        print('  %s: same picture as %s, dropped: %s' % (key, (what or '')[:60], it['title'][:60])); continue
                    # ONE PICTURE PER RELEASE (user 2026-10-23: "review latest and greatest", Webb's strip showed potm2610a and
                    # potm2610b -- a crop and the wide view of one nebula -- side by side, and a deep field with and without
                    # its inset): ESA/Webb, ESA/Hubble and NOIRLab name a release's images <id>a, <id>b...; the first stands
                    if _fam(th) and any(_fam(q['thumb']) == _fam(th) for q in photos): continue
                    seen.add(th); seen.add(it['title'])      # ESA posts a release's image and its video under one title
                    full = (esa_zoom(it) if it.get('esa_zoom') else None) or (th.replace('?w=640', '?w=2400') if th.endswith('?w=640') else _full_for(th))
                    # A STORY'S LEAD MEDIA CAN BE A MOVIE (2026-10-05: Parker's WISPR footage of comet 3I/ATLAS came through as
                    # .../Parker-atlas_3i_WISPR_Processed.mp4?w=640 and the page put it in an <img> -- a broken picture). Mark it
                    # so the page draws a muted looping <video>; the ?w= resize means nothing to a movie, so it goes.
                    vid = bool(re.search(r'\.(?:mp4|webm|mov|m4v)(?:\?|$)', th, re.I))
                    if vid: th = full = re.sub(r'\?.*$', '', th)
                    photos.append({'thumb': th, 'full': full, 'title': it['title'], 'link': it['link'], 't': it['t'],
                                   'credit': it['credit'] or SRC[src]['credit'], 'lic': it.get('lic') or SRC[src]['lic'], **({'video': True} if vid else {})})
            for src, url in f['news']:
                for it in _items(url):
                    if src == 'noirlab' and not RUBIN_ONLY.search(it['title'] + ' ' + it['desc']): continue
                    news.append({'title': it['title'], 'link': it['link'], 't': it['t'], 'lead': it['lead'],
                                 'from': SRC[src]['from'], 'src': src})
            news = sorted({n['link']: n for n in news}.values(), key=lambda n: -(n['t'] or 0))
            news = list({n['title']: n for n in reversed(news)}.values())[::-1][:5]   # one per title, the newest
            for n in news:                    # ESA's feed carries only a picture: the lead is the article's first paragraph
                n['lead'] = re.sub(r'^Video:\s*[\d:]+\s*', '', n['lead'])      # an ESA video item opens with its running time
                if n.pop('src', '') in ('esaint', 'esasolo', 'esagaia', 'esabepi') and len(n['lead']) < 60:
                    try: n['lead'] = esa_lead(n['link'])
                    except Exception as e: print('  esa lead failed', n['link'][-60:], e)
            photos = sorted(photos, key=lambda n: -(n['t'] or 0))[:18]   # six in the strip, twelve more behind VIEW MORE
            out[key] = {'photos': photos, 'news': news}
            print('  media', key, len(photos), 'photos', len(news), 'news')
      except Exception as e:
        print('  media', key, 'FAILED', e)
        if prev_media and key in prev_media: out[key] = prev_media[key]
    return out


# ── CHANDRA: the CXC short-term schedule (the week's plan, public, fixed-width) ────────────
CXO_SCHED = 'https://cxc.harvard.edu/target_lists/stscheds/'


def cxo_abstract(obsid):
    """Proposal title + the aim sentence of its abstract, from the Chandra Data Archive."""
    import html as _h
    x = get('https://cda.harvard.edu/srservices/propAbstract.do?obsid=%s' % obsid, timeout=40, tries=2).decode('latin-1')
    t = re.sub(r'\s+', ' ', _h.unescape(re.sub(r'<[^>]+>', ' ', x))).strip()
    title = re.search(r'Proposal Title:\s*(.+?)\s+Proposal Number:', t)
    pi = re.search(r'Principal Investigator:\s*(.+?)\s+Abstract:', t)
    ab = (re.search(r'Abstract:\s*(.+)$', t) or [None, ''])[1].strip()
    sents = re.split(r'(?<=[.!?])\s+(?=[A-Z(])', ab)
    aim = next((x for x in sents if AIM_RX.search(x)), sents[0] if sents else '')
    return {'title': title.group(1).strip() if title else '', 'pi': pi.group(1).strip() if pi else '', 'aim': aim.strip()[:420],
            'page': 'https://cda.harvard.edu/chaser/startViewer.do?menuItem=details&obsid=%s' % obsid}


def bake_chandra(prev):
    import html as _h
    x = get(CXO_SCHED).decode('latin-1')
    week = re.search(r'<H4[^>]*>\s*([A-Z]{3}\d{4}[A-Z]?)\s*</H4>', x, re.I)
    pre = re.search(r'<pre id="schedule">(.*?)(?:</pre>|<!--\s*END|<H4|$)', x, re.S | re.I)   # the page never closes its <pre>
    if not pre: raise RuntimeError('no schedule block')
    L = _h.unescape(re.sub(r'<[^>]+>', '', pre.group(1))).split('\n')
    hi = next(i for i, l in enumerate(L) if l.startswith('Seq #'))
    spans = [(m.start(), m.end()) for m in re.finditer(r'-+', L[hi + 1])]
    rows = []
    for ln in L[hi + 2:]:
        if not ln.strip(): continue
        c = [ln[a:(spans[k + 1][0] if k + 1 < len(spans) else len(ln))].strip() for k, (a, b) in enumerate(spans)]
        m = re.match(r'(\d{4}):(\d{3}):(\d\d):(\d\d):(\d\d)', c[5])
        if not m: continue
        t = dt.datetime(int(m[1]), 1, 1, int(m[3]), int(m[4]), int(m[5]), tzinfo=dt.timezone.utc) + dt.timedelta(days=int(m[2]) - 1)
        try: ks = float(c[6])
        except ValueError: ks = 0
        rows.append({'t': ms(t), 'ks': ks, 'target': c[4], 'obsid': c[2], 'si': c[7] if c[7] != '--' else '',
                     'grat': c[8] if c[8] not in ('--', 'NONE') else '', 'too': c[1] in ('TOO', 'DDT'), 'cal': c[4].startswith('CAL-')})
    if len(rows) < 5: raise RuntimeError('schedule parsed to %d rows' % len(rows))
    rows.sort(key=lambda r: r['t'])
    # abstracts for the science rows around now (cached by ObsID across bakes)
    cache = dict((prev.get('chandra') or {}).get('abs') or {})
    now = ms(NOW)
    near = [r for r in rows if not r['cal'] and r['t'] + r['ks'] * 1000 > now - 86400000][:8]
    for r in near:
        if r['obsid'] in cache: continue
        try: cache[r['obsid']] = cxo_abstract(r['obsid'])
        except Exception as e: print('  cxo abstract failed', r['obsid'], e)
    keep = {r['obsid'] for r in rows}
    return {'src': CXO_SCHED, 'week': week.group(1) if week else '', 'rows': rows,
            'abs': {k: v for k, v in cache.items() if k in keep}}


# ── VOYAGER 1 + 2: distance from Earth and Sun, daily, off JPL Horizons ─────────────────
def bake_voyager(pairs=(('v1', '-31'), ('v2', '-32'))):
    start = (NOW - dt.timedelta(days=2)).replace(hour=0, minute=0, second=0, microsecond=0)
    stop = start + dt.timedelta(days=62)
    out = {'src': 'JPL Horizons, targets ' + ' and '.join(c for _, c in pairs)}
    for key, cmd in pairs:
        e = horizons(cmd, '500@399', start.strftime('%Y-%m-%d'), stop.strftime('%Y-%m-%d'), '1d')
        h = horizons(cmd, '500@10', start.strftime('%Y-%m-%d'), stop.strftime('%Y-%m-%d'), '1d')
        out[key] = {'t0': ms(e[0][0]), 'step': 86400000, 'n': len(e),
                    'earth_km': [round(math.sqrt(r[1]**2 + r[2]**2 + r[3]**2)) for r in e],
                    'sun_km': [round(math.sqrt(r[1]**2 + r[2]**2 + r[3]**2)) for r in h],
                    'kms': round(math.sqrt(h[0][4]**2 + h[0][5]**2 + h[0][6]**2), 2)}
    return out


# ── JUNO + NEW HORIZONS (2026-10-03): same daily Earth/Sun ranges as Voyager -- light-time is the card's number.
#    Juno also gets its range from Jupiter, which says where in its 33-day orbit it is (perijove = the close pass).
def bake_far():
    out = bake_voyager((('juno', '-61'), ('nh', '-98')))
    start = (NOW - dt.timedelta(days=2)).replace(hour=0, minute=0, second=0, microsecond=0)
    j = horizons('-61', '500@599', start.strftime('%Y-%m-%d'), (start + dt.timedelta(days=62)).strftime('%Y-%m-%d'), '1h')
    rj = [math.sqrt(r[1]**2 + r[2]**2 + r[3]**2) for r in j]
    out['juno']['perijoves'] = [ms(j[i][0]) for i in range(1, len(rj) - 1) if rj[i] < 200000 and rj[i] <= rj[i - 1] and rj[i] < rj[i + 1]]
    out['juno']['jup_km'] = [round(rj[i]) for i in range(0, len(rj), 24)]
    return out


# ── THE NEWEST PUBLIC FRAME (2026-10-03): what MAST released in the last ten days -- a calibrated, combined image (Webb
#    i2d / Hubble drz), never a raw flt or a parallel field -- downsized here and committed, so the page never hotlinks a
#    multi-MB preview. One filter, so it is greyscale: the card says which. Public domain (NASA/STScI).
def bake_newest(coll):
    from PIL import Image
    import io
    now = time.time() / 86400 + 40587
    req = {'service': 'Mast.Caom.Filtered', 'format': 'json', 'pagesize': 2000, 'page': 1,
           'params': {'columns': 'instrument_name,target_name,t_min,obs_id,jpegURL,t_obs_release,filters,target_classification,proposal_id,obs_title',
                      'filters': [{'paramName': 'obs_collection', 'values': [coll]}, {'paramName': 'intentType', 'values': ['science']},
                                  {'paramName': 'dataproduct_type', 'values': ['image']}, {'paramName': 'calib_level', 'values': [3]},
                                  {'paramName': 't_obs_release', 'values': [{'min': now - 10, 'max': now}]}]}}
    j = json.loads(get('https://mast.stsci.edu/api/v0/invoke', data=urllib.parse.urlencode({'request': json.dumps(req)}).encode(), timeout=180))
    rows = [r for r in j.get('data') or [] if r.get('jpegURL') and re.search(r'_(i2d|drz|drc)\.jpg$', r['jpegURL'])
            and (r['target_name'] or 'ANY').upper() not in ('ANY', 'NONE') and not re.search(r'CALIB|DARK|FLAT|BIAS|PARALLEL|UNIDENTIFIED', (r['target_classification'] or '').upper())]
    for r in sorted(rows, key=lambda r: -r['t_obs_release'])[:6]:
        try:
            raw = get('https://mast.stsci.edu/api/v0.1/Download/file?uri=' + urllib.parse.quote(r['jpegURL'], safe=':/'), timeout=120)
            im = Image.open(io.BytesIO(raw)).convert('L')
        except Exception as e:
            print('  newest', coll, r['obs_id'], e); continue
        px = list(im.resize((64, 64)).getdata())
        if max(px) - min(px) < 40: continue                     # a blank or saturated preview
        # MAST pads the mosaic with white: flood it dark from the border only -- a blanket threshold also
        # punched black holes in every saturated star core
        from PIL import ImageDraw
        W, H = im.size
        for xy in [(0, 0), (W - 1, 0), (0, H - 1), (W - 1, H - 1), (W // 2, 0), (W // 2, H - 1), (0, H // 2), (W - 1, H // 2)]:
            if im.getpixel(xy) >= 245: ImageDraw.floodfill(im, xy, 0, thresh=12)
        im.thumbnail((900, 900))
        rel = '_solarlab/newest/%s.jpg' % coll.lower()
        (ROOT / '_solarlab/newest').mkdir(exist_ok=True)
        im.save(ROOT / rel, 'JPEG', quality=80, optimize=True, progressive=True)
        return {'img': '/' + rel, 'v': mjd_ms(r['t_obs_release']) // 1000, 'target': r['target_name'], 'inst': r['instrument_name'], 'filter': r['filters'],
                't_obs': mjd_ms(r['t_min']), 't_rel': mjd_ms(r['t_obs_release']), 'obs_id': r['obs_id'], 'prop': r['proposal_id'],
                'title': (r['obs_title'] or '').strip(), 'cls': r['target_classification'] or ''}
    raise RuntimeError('no usable %s frame in the last 10 days' % coll)


# ── SOLAR ORBITER (2026-10-03): distance from the Sun, and its latitude above the Sun's equator -- the point of the
#    mission, which Venus flybys keep tilting so it can see the poles. Frame IAU_SUN (Horizons REF_PLANE BODY).
def bake_solo():
    AU = 149597870.7
    start = (NOW - dt.timedelta(days=2)).replace(hour=0, minute=0, second=0, microsecond=0)
    stop = start + dt.timedelta(days=200)
    p = {'format': 'json', 'COMMAND': "'-144'", 'OBJ_DATA': 'NO', 'MAKE_EPHEM': 'YES', 'EPHEM_TYPE': 'VECTORS',
         'CENTER': "'500@10'", 'REF_PLANE': 'BODY', 'START_TIME': "'%s'" % start.strftime('%Y-%m-%d'),
         'STOP_TIME': "'%s'" % stop.strftime('%Y-%m-%d'), 'STEP_SIZE': "'1d'", 'VEC_TABLE': '2', 'OUT_UNITS': 'KM-S', 'CSV_FORMAT': 'YES'}
    t = json.loads(get('https://ssd.jpl.nasa.gov/api/horizons.api?' + urllib.parse.urlencode(p)))['result']
    a, b = t.find('$$SOE'), t.find('$$EOE')
    if a < 0: raise RuntimeError(t[-400:])
    rows = []
    for line in t[a + 5:b].strip().split('\n'):
        c = [x.strip() for x in line.split(',')]
        x, y, z = (float(v) for v in c[2:5]); r = math.sqrt(x * x + y * y + z * z)
        rows.append([round(r / AU, 4), round(math.degrees(math.asin(z / r)), 2)])
    e = horizons('-144', '500@399', start.strftime('%Y-%m-%d'), stop.strftime('%Y-%m-%d'), '1d')
    peri = [i for i in range(1, len(rows) - 1) if rows[i][0] < rows[i - 1][0] and rows[i][0] <= rows[i + 1][0]]
    return {'src': 'JPL Horizons, target -144, Sun-centred, IAU_SUN equator', 't0': ms(start), 'step': 86400000, 'n': len(rows),
            's': rows, 'earth_km': [round(math.sqrt(r[1]**2 + r[2]**2 + r[3]**2)) for r in e],
            'max_lat': max(abs(r[1]) for r in rows), 'perihelia': [ms(start) + i * 86400000 for i in peri]}


# ── EUCLID: range from Earth (it sits in a halo round L2, like Webb) ────────────────────
def bake_euclid():
    start = (NOW - dt.timedelta(days=2)).replace(minute=0, second=0, microsecond=0)
    rows = horizons('-680', '500@399', start.strftime('%Y-%m-%d %H:%M'), (start + dt.timedelta(days=40)).strftime('%Y-%m-%d %H:%M'), '6h')
    return {'src': 'JPL Horizons, target -680', 'survey_start': ms(dt.datetime(2024, 2, 14, tzinfo=dt.timezone.utc)),
            'range': {'t0': ms(rows[0][0]), 'step': 6 * 3600000, 'n': len(rows),
                      'km': [round(math.sqrt(r[1]**2 + r[2]**2 + r[3]**2)) for r in rows]}}


# ── BEPICOLOMBO at Mercury: range from Earth off JPL's trajectory (-121) ─────────────────
# ONLY THE RANGE FROM EARTH. JPL's Mercury-relative trajectory is still the mission's PLAN (58.7 h between its first close passes,
# stepping down to 9.3 h by Dec 6), not what was flown: the Nov 21 burn ended early and left a longer orbit than planned (ESA,
# Nov 23). A height over Mercury read from it would be a number nobody measured. From Earth the craft is Mercury's distance to
# within 0.03 % either way. If JPL's file is ever seen to match ESA's reported orbit, the height can come back.
def bake_bepi():
    start = (NOW - dt.timedelta(hours=12)).replace(minute=0, second=0, microsecond=0); stop = start + dt.timedelta(days=12)
    e = horizons('-121', '500@399', start.strftime('%Y-%m-%d %H:%M'), stop.strftime('%Y-%m-%d %H:%M'), '6h')
    return {'src': 'JPL Horizons, target -121 (BepiColombo), from Earth', 'arrived': ms(dt.datetime(2026, 11, 21, 18, 24, tzinfo=dt.timezone.utc)),
            'launch': ms(dt.datetime(2018, 10, 20, 1, 45, tzinfo=dt.timezone.utc)),
            'earth': {'t0': ms(e[0][0]), 'step': 6 * 3600000, 'n': len(e), 'km': [round(math.sqrt(r[1]**2 + r[2]**2 + r[3]**2)) for r in e]}}


# ── RUBIN: the survey clock, and the Fink broker's nightly alert tally when it is fresh ─
def bake_rubin():
    # "Its 10-year Legacy Survey of Space and Time (LSST) began earlier this year on 29 June 2026"
    # -- NOIRLab, Image of the Week iotw2638a
    out = {'lsst_start': ms(dt.datetime(2026, 6, 29, tzinfo=dt.timezone.utc)), 'site': {'lat': -30.2446, 'lon': -70.7494}}
    try:
        j = json.loads(_fink(NOW.year))
        last = max(j, key=lambda r: r['f:night'])
        night = dt.datetime.strptime(last['f:night'], '%Y%m%d').replace(tzinfo=dt.timezone.utc)
        out['fink'] = {'night': ms(night), 'alerts': int(last['f:alerts']), 'objects': int(last['f:objects']),
                       'visits': int(last['f:visits']), 'new': int(last.get('f:is_first') or 0)}
    except Exception as e:
        print('  fink failed', e)
    return out


def _fink(year):
    req = urllib.request.Request('https://api.lsst.fink-portal.org/api/v1/statistics', data=json.dumps({'date': str(year)}).encode(),
                                 headers=dict(UA, **{'Content-Type': 'application/json'}))
    return urllib.request.urlopen(req, timeout=120).read()


def main():
    prev = {}
    try: prev = json.loads((ROOT / 'observatories.json').read_text())
    except Exception: pass
    out = {'built': ms(NOW)}
    # each piece is independent: one source down keeps the last good copy of that piece
    for key, fn in (('webb', bake_webb_schedule), ('parker', bake_parker), ('roman_card', bake_roman_card), ('roman_videos', lambda: bake_roman_videos(prev.get('roman_videos'))), ('media', lambda: bake_media(prev.get('media') or {})),
                    ('hubble_obs', lambda: bake_mast('HST')),
                    ('chandra', lambda: bake_chandra(prev)), ('voyager', bake_voyager),
                    ('euclid', bake_euclid), ('rubin', bake_rubin), ('far', bake_far), ('solo', bake_solo), ('bepi', bake_bepi),
                    ('webb_new', lambda: bake_newest('JWST')), ('hubble_new', lambda: bake_newest('HST')),
                    ('webb_obs', lambda: bake_mast('JWST'))):
        try:
            out[key] = fn(); print('ok', key)
        except Exception as e:
            print('FAILED', key, e)
            if key in prev: out[key] = prev[key]
    # GREATEST HITS: the hand-picked list build_classics.py resolved (static; folded in so the page reads one file)
    try:
        out['classics'] = json.loads((ROOT / '_solarlab/classics.json').read_text())
        old = {c['link']: c.get('full') for v in (prev.get('classics') or {}).values() for c in v}
        out['classics'] = {k: [c for c in v if not (is_artwork(c) or is_site(c))] for k, v in out['classics'].items()}
        for v in out['classics'].values():
            for c in v: c['full'] = old.get(c['link']) or _full_for(c['link'])
    except Exception as e: print('FAILED classics', e)
    try: attach_aims(out, prev)
    except Exception as e:
        print('FAILED aims', e)
        if 'aims' in prev: out['aims'] = prev['aims']
    for label, fn in (('roman', bake_roman), ('l2', bake_l2)):
        try: print('ok', label, fn())
        except Exception as e: print('FAILED', label, e)
    (ROOT / 'observatories.json').write_text(json.dumps(out, separators=(',', ':')))
    print('wrote observatories.json', len(json.dumps(out)), 'bytes')


if __name__ == '__main__':
    main()
