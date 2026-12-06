#!/usr/bin/env python3
"""NEW YORK STATE'S LANDMARK LIGHTINGS (user 2026-12-05: "build the state landmarks reader, keep wtc white normally").
The Governor lights a set of state landmarks for occasions (Veterans Day green, Memorial Day red-white-blue, 9/11 blue ...); each lighting is
announced in a press release on governor.ny.gov/news, usually the same day. One World Trade Center's spire (listed as "1WTC") is on the list.
This reads the newest pages of the news listing, opens each release about landmarks being lit, and keeps {date: {t, c: [hex], wtc}}:
the night, the occasion, the colors, and whether 1WTC is among the landmarks. It merges with what it kept before (the listing only reaches
back a few days) and puts it on the CDN at sky/nys_landmarks.json for GOLDEN HOUR's skyline, whose 1WTC spire takes those colors on those
nights and is white otherwise. robots.txt leaves /news/ open.

    python3 _nysbake/bake.py            (no arguments; uploads with aws in the Action, rclone on the Mac)
"""
import datetime, html, json, os, re, subprocess, tempfile, time, urllib.request

BUCKET = 'bluishvoid-bg'; KEY = 'sky/nys_landmarks.json'
BASE = 'https://www.governor.ny.gov'
UA = {'User-Agent': 'bluishvoid.com landmark lights bake'}
MONTHS = ['january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december']
COLORS = [('dark blue', '#1f3a93'), ('navy', '#1f3a93'), ('light blue', '#7fb8ff'), ('teal', '#14b8a6'), ('turquoise', '#2dd4bf'), ('red', '#ff2a2a'),
          ('white', '#ffffff'), ('blue', '#2f6bff'), ('green', '#22c55e'), ('yellow', '#ffd21f'), ('gold', '#f5b800'), ('orange', '#ff8a1f'),
          ('pink', '#ff6fb5'), ('purple', '#9b5cff'), ('lavender', '#b9a2ff'), ('silver', '#d8dde3'), ('black', None)]   # black is lit as no color: skipped


def get(url):
    for k in range(3):
        try: return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read().decode('utf-8', 'replace')
        except Exception as e: print('retry', k, url, e); time.sleep(10 * (k + 1))
    return ''


def text(h):
    h = re.sub(r'<script.*?</script>|<style.*?</style>', '', h, flags=re.S)
    return re.sub(r'[ \t\r\f\v]+', ' ', re.sub(r'\n\s*\n+', '\n', html.unescape(re.sub(r'<[^>]+>', '\n', h))))


def parse(t):
    flat = re.sub(r'\s+', ' ', t)
    md = re.search(r'(%s) (\d{1,2}), (20\d\d)' % '|'.join(m.title() for m in MONTHS), flat)
    if not md: return None
    rel = datetime.date(int(md.group(3)), MONTHS.index(md.group(1).lower()) + 1, int(md.group(2)))
    body = flat[flat.find('Governor Kathy Hochul'):] if 'Governor Kathy Hochul' in flat else flat
    i0 = body.find(' today ') if ' today ' in body[:600] else 0; body = body[i0:]   # past the headline: the release's first sentence onward
    seg = None
    for lm in re.finditer(r'(illuminat\w*|be lit|lit up|light up)(.{0,90})', body, re.I):   # the first mention that names a color
        if any(re.search(r'\b%s\b' % n, lm.group(2).lower()) for n, hx in COLORS if hx): seg = lm.group(2).lower(); break
    if not seg: return None
    cols = []; rest = seg
    for name, hx in COLORS:   # in the order they are written: find each name's first place in the phrase
        for m in re.finditer(r'\b%s\b' % name, rest):
            if hx: cols.append((m.start(), hx))
            rest = rest[:m.start()] + '#' * len(name) + rest[m.end():]
    cols = [hx for _, hx in sorted(cols)]
    if not cols: return None
    nights = [rel]   # "this evening" / "tonight": the release's own day; a named date moves it; "through" makes a run of nights
    mn = re.search(r'(?:evening of|on|night of|evening,|tonight,)\s+(?:\w+day,\s+)?(%s)\s+(\d{1,2})(?:\s*(?:through|to|-|–)\s*(?:(%s)\s+)?(\d{1,2}))?' % ('|'.join(m.title() for m in MONTHS), '|'.join(m.title() for m in MONTHS)), body[:1500])
    if mn:
        y = rel.year; m0 = MONTHS.index(mn.group(1).lower()) + 1
        try:
            d0 = datetime.date(y, m0, int(mn.group(2)))
            if (d0 - rel).days < -200: d0 = d0.replace(year=y + 1)
            nights = [d0]
            if mn.group(4):
                m1 = MONTHS.index(mn.group(3).lower()) + 1 if mn.group(3) else m0; d1 = datetime.date(d0.year, m1, int(mn.group(4)))
                if d1 < d0: d1 = d1.replace(year=d0.year + 1)
                nights = [d0 + datetime.timedelta(days=k) for k in range(min(31, (d1 - d0).days + 1))]
        except ValueError: pass
    title = re.sub(r'\s+', ' ', body[:200])
    occ = re.search(r'(?:in (?:honor|recognition|observance|celebration|commemoration|tribute) of|to (?:honor|recognize|celebrate|commemorate|mark))\s+([^.,;]{3,80})', body[:1200], re.I)
    occ_t = re.split(r'\s+Governor\b|\s+Skip to\b', occ.group(1).strip())[0] if occ else ''
    return {'nights': [n.isoformat() for n in nights], 't': (occ_t or 'a state landmark lighting')[:100], 'c': cols[:6],
            'wtc': bool(re.search(r'\b1 ?WTC\b|One World Trade Center', t))}


def upload(path):
    cache = 'public, max-age=1800'
    if os.environ.get('R2_ACCOUNT_ID'):
        subprocess.run(['aws', 's3', 'cp', path, 's3://%s/%s' % (BUCKET, KEY), '--content-type', 'application/json', '--cache-control', cache,
                        '--endpoint-url', 'https://%s.r2.cloudflarestorage.com' % os.environ['R2_ACCOUNT_ID'], '--only-show-errors'], check=True)
    else:
        subprocess.run(['rclone', 'copyto', path, 'r2:%s/%s' % (BUCKET, KEY), '--s3-no-check-bucket',
                        '--header-upload', 'Content-Type: application/json', '--header-upload', 'Cache-Control: ' + cache], check=True)
    print('uploaded', KEY)


def main(argv):
    days = {}
    try: days = json.loads(get('https://cdn.bluishvoid.com/%s?n=%d' % (KEY, time.time()))).get('days', {})
    except Exception: pass
    slugs = argv[1:] or []
    if not slugs:
        for p in range(4):
            lst = get(BASE + '/news' + ('?page=%d' % p if p else ''))
            slugs += [s for s in re.findall(r'href="/news/([^"?#]+)"', lst) if re.search(r'illuminat|landmark|lit-|light-up', s)]
    seen = set()
    for s in slugs:
        if s in seen: continue
        seen.add(s); r = parse(text(get(BASE + '/news/' + s)))
        print(s[:90], '->', r)
        if not r: continue
        for n in r['nights']: days[n] = {'t': r['t'], 'c': r['c'], 'wtc': r['wtc'], 'src': '/news/' + s}
    cut = (datetime.date.today() - datetime.timedelta(days=400)).isoformat()
    days = {k: v for k, v in sorted(days.items()) if k >= cut}
    doc = {'updated': time.strftime('%Y-%m-%dT%H:%MZ', time.gmtime()), 'source': BASE + '/news', 'days': days}
    path = os.path.join(tempfile.gettempdir(), 'nys_landmarks.json'); json.dump(doc, open(path, 'w'), separators=(',', ':'))
    print(len(days), 'nights kept')
    if os.environ.get('NYS_DRY'): print(json.dumps(doc)[:1500]); return
    upload(path)


if __name__ == '__main__':
    import sys; main(sys.argv)
