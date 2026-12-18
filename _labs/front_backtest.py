"""FRONT BACKTEST (2026-12-18): how well does the week lab's inferred-front rule find the fronts WPC actually analyzed crossing NYC?

Published side: every WPC coded surface analysis (CODSUS, 3-hourly) from the Iowa Environmental Mesonet's text archive; a cold or warm front
"passes NYC" when its distance to NYC reaches a local minimum under 75 km (the analysis time; coded positions are whole degrees).
Inferred side: Open-Meteo's historical hourly weather at NYC run through the lab's rule (18-h means of the dew point before and after, the wind
after, the pressure trough for a cold front / falling pressure for a warm one), over a grid of thresholds.
A hit = same type within +-6 h. Prints recall, precision and timing error for each setting, best first. Free, public sources only."""
import json, math, re, sys, urllib.request, datetime as dt

UA = {'User-Agent': 'bluishvoid.com'}
LAT, LON = 40.74, -73.99
START, END = sys.argv[1] if len(sys.argv) > 1 else '2026-10-10', sys.argv[2] if len(sys.argv) > 2 else '2026-12-12'

def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120).read().decode('utf-8', 'replace')

def pt(tok):
    tok = tok.strip()
    if not tok.isdigit() or len(tok) < 4: return None
    return int(tok[:2]), -int(tok[2:])          # coded: lat deg, lon deg west

def parse(prod, year_hint):
    m = re.search(r'VALID (\d{2})(\d{2})(\d{2})Z', prod)
    if not m: return None
    mo, dy, hh = int(m.group(1)), int(m.group(2)), int(m.group(3))
    yr = year_hint if mo <= 12 else year_hint
    t = dt.datetime(yr, mo, dy, hh)
    fronts = []
    for line in prod.splitlines():
        w = line.split()
        if w and w[0] in ('COLD', 'WARM', 'STNRY', 'OCFNT'):
            pts = [p for p in (pt(x) for x in w[1:]) if p]
            if len(pts) >= 2: fronts.append((w[0], pts))
    return t, fronts

def side_dist(pts):
    """signed side of NYC relative to the nearest segment, and the distance (km)"""
    best = None
    for (a, b) in zip(pts, pts[1:]):
        k = math.cos(math.radians(LAT))
        ax, ay, bx, by, px, py = a[1] * k, a[0], b[1] * k, b[0], LON * k, LAT
        dx, dy = bx - ax, by - ay; L2 = dx * dx + dy * dy or 1e-9
        t = max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / L2)); cx, cy = ax + t * dx, ay + t * dy
        d = math.hypot(px - cx, py - cy) * 111
        s = 1 if (dx * (py - ay) - dy * (px - ax)) > 0 else -1
        if best is None or d < best[1]: best = (s, d)
    return best

def published():
    txt = get('https://mesonet.agron.iastate.edu/cgi-bin/afos/retrieve.py?pil=CODSUS&sdate=%s&edate=%s&limit=9999&fmt=text' % (START, END))
    prods = re.split(r'\n\s*\d{3}\s*\n', '\n' + txt)
    year = int(START[:4]); out = []
    for p in prods:
        r = parse(p, year)
        if r:
            t = r[0]
            if t.month < int(START[5:7]) - 1: t = t.replace(year=year + 1)
            out.append((t, r[1]))
    out.sort(key=lambda x: x[0])
    seen = {}; ev = []
    uniq = []
    for t, f in out:
        if t not in seen: seen[t] = 1; uniq.append((t, f))
    # (a passage = the nearest cold/warm front's distance to NYC reaching a local minimum under 75 km; side flips were unreliable because WPC
    #  does not keep a front's point order from one analysis to the next)
    for typ in ('COLD', 'WARM'):
        ds = []
        for t, f in uniq:
            d = [side_dist(p)[1] for k, p in f if k == typ and side_dist(p)]
            ds.append((t, min(d) if d else 9e9))
        for i in range(1, len(ds) - 1):
            if ds[i][1] < 75 and ds[i][1] <= ds[i - 1][1] and ds[i][1] <= ds[i + 1][1]: ev.append((typ.lower(), ds[i][0]))
    ev.sort(key=lambda e: e[1]); dedup = []
    for e in ev:
        if not dedup or e[0] != dedup[-1][0] or (e[1] - dedup[-1][1]).total_seconds() > 12 * 3600: dedup.append(e)
    return dedup, len(uniq)

def hourly():
    j = json.loads(get('https://archive-api.open-meteo.com/v1/archive?latitude=%s&longitude=%s&start_date=%s&end_date=%s&hourly=dew_point_2m,wind_direction_10m,pressure_msl&temperature_unit=fahrenheit&timezone=GMT' % (LAT, LON, START, END)))
    h = j['hourly']; return [dt.datetime.fromisoformat(x) for x in h['time']], h['dew_point_2m'], h['wind_direction_10m'], h['pressure_msl']

def mean(a, i, j):
    v = [x for x in a[max(0, i):min(len(a), j)] if x is not None]; return sum(v) / len(v) if v else None

def infer(T, TD, WD, PR, thr, win, ptr_req):
    fr = []
    for i in range(win, len(T) - win):
        b, a = mean(TD, i - win, i), mean(TD, i, i + win)
        if b is None or a is None: continue
        d = a - b; wd = mean(WD, i + 3, i + 12); pw = [x for x in PR[i - 8:i + 9] if x is not None]
        trough = PR[i] is not None and pw and PR[i] - min(pw) <= 1
        if d <= -thr and wd and 240 <= wd <= 350 and (trough or not ptr_req): fr.append(('cold', i, -d))
        elif d >= thr and wd and 130 <= wd <= 250 and PR[i] is not None and PR[i - 8] is not None and PR[i] - PR[i - 8] <= -1: fr.append(('warm', i, d))
    fr.sort(key=lambda x: -x[2]); keep = []
    for f in fr:
        if not any(abs(f[1] - k[1]) < 18 for k in keep): keep.append(f)
    return [(k, T[i]) for k, i, s in sorted(keep, key=lambda x: x[1])]

def score(pub, inf):
    used = set(); hits = [];
    for k, t in pub:
        m = [(abs((t2 - t).total_seconds()) / 3600, n) for n, (k2, t2) in enumerate(inf) if k2 == k and n not in used and abs((t2 - t).total_seconds()) <= 6 * 3600]
        if m: e, n = min(m); used.add(n); hits.append(e)
    rec = len(hits) / max(1, len(pub)); prec = len(hits) / max(1, len(inf)); return rec, prec, (sum(hits) / len(hits) if hits else None), len(hits)

if __name__ == '__main__':
    pub, n = published(); T, TD, WD, PR = hourly()
    print('WPC analyses read: %d   fronts crossing NYC: %d (%d cold, %d warm)' % (n, len(pub), sum(1 for e in pub if e[0] == 'cold'), sum(1 for e in pub if e[0] == 'warm')))
    rows = []
    for thr in (4, 5, 6, 7, 8, 10):
        for win in (12, 18, 24):
            for ptr in (True, False):
                inf = infer(T, TD, WD, PR, thr, win, ptr); r, p, e, h = score(pub, inf)
                f1 = 2 * r * p / (r + p) if r + p else 0
                rows.append((f1, thr, win, ptr, r, p, e, h, len(inf)))
    rows.sort(key=lambda x: -x[0])
    print('F1    dew  win  trough  recall  precision  timing(h)  hits/inferred')
    for f1, thr, win, ptr, r, p, e, h, ni in rows[:12]:
        print('%.2f  %3d  %3d  %-6s  %5.0f%%  %8.0f%%  %8s  %d/%d' % (f1, thr, win, ptr, r * 100, p * 100, '%.1f' % e if e is not None else '-', h, ni))
    json.dump({'best': {'thr': rows[0][1], 'win': rows[0][2], 'trough': rows[0][3]}, 'recall': rows[0][4], 'precision': rows[0][5], 'timing_h': rows[0][6], 'published_crossings': len(pub), 'period': [START, END]}, open(__file__.replace('.py', '.json'), 'w'), indent=1)
