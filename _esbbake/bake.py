#!/usr/bin/env python3
"""THE EMPIRE STATE BUILDING'S TOWER LIGHTS, NIGHT BY NIGHT (user 2026-12-05, GOLDEN HOUR: "do everything": follow the building's
published colors). The building posts its lighting calendar at esbnyc.com/about/tower-lights/calendar; the page carries every
night of about three months as data ({date, title, colorBar}), colorBar being the night's colors as a CSS color or gradient.
robots.txt leaves /about/ open. Read once a day, cut down to {date: {t: title, c: [hex, ...]}} and put on the CDN at
sky/esb_lights.json for GOLDEN HOUR's skyline, which paints the tower's lit tiers with them (white when a night has none).

    python3 _esbbake/bake.py            (no arguments; uploads with aws in the Action, rclone on the Mac)
"""
import json, os, re, subprocess, tempfile, time, urllib.request

BUCKET = 'bluishvoid-bg'
URL = 'https://www.esbnyc.com/about/tower-lights/calendar'


def upload(path, key, cache):
    if os.environ.get('R2_ACCOUNT_ID'):
        subprocess.run(['aws', 's3', 'cp', path, 's3://%s/%s' % (BUCKET, key), '--content-type', 'application/json', '--cache-control', cache,
                        '--endpoint-url', 'https://%s.r2.cloudflarestorage.com' % os.environ['R2_ACCOUNT_ID'], '--only-show-errors'], check=True)
    else:
        subprocess.run(['rclone', 'copyto', path, 'r2:%s/%s' % (BUCKET, key), '--s3-no-check-bucket',
                        '--header-upload', 'Content-Type: application/json', '--header-upload', 'Cache-Control: ' + cache], check=True)
    print('uploaded', key)


def main():
    html = None
    for k in range(3):
        try:
            html = urllib.request.urlopen(urllib.request.Request(URL, headers={'User-Agent': 'bluishvoid.com tower lights bake'}), timeout=60).read().decode('utf-8', 'replace'); break
        except Exception as e:
            print('retry', k, e); time.sleep(15 * (k + 1))
    if not html: raise SystemExit('the calendar did not answer')
    days = {}
    for chunk in re.split(r'\{\\"date\\":\\"', html)[1:]:   # the data sits inside a script string, its quotes escaped: one chunk a night
        date = chunk[:10]; chunk = chunk[:3000]
        if not re.match(r'20\d\d-\d\d-\d\d$', date): continue
        tm = re.search(r'\\"title\\":\\"(.*?)\\",\\"', chunk); bm = re.search(r'\\"colorBar\\":\\"(.*?)\\"', chunk)
        if not tm: continue
        title = tm.group(1).replace('\\\\u0026', '&').replace('\\', ''); bar = bm.group(1) if bm else ''
        cols = [] if re.search(r'signature white', title, re.I) else [c.lower() for c in re.findall(r'#[0-9a-fA-F]{6}\b', bar)]
        out = []
        for c in cols:                                   # a gradient repeats its stops: keep the run of colors, not the repeats
            if not out or out[-1] != c: out.append(c)
        days[date] = {'t': title[:120], 'c': out[:8]}
    if len(days) < 20: raise SystemExit('the calendar page changed: only %d nights read' % len(days))
    doc = {'updated': time.strftime('%Y-%m-%dT%H:%MZ', time.gmtime()), 'source': URL, 'days': days}
    path = os.path.join(tempfile.gettempdir(), 'esb_lights.json')
    json.dump(doc, open(path, 'w'), separators=(',', ':'))
    print(len(days), 'nights;', sum(1 for d in days.values() if d['c']), 'in color')
    upload(path, 'sky/esb_lights.json', 'public, max-age=3600')


if __name__ == '__main__':
    main()
