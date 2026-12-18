"""PUBLISHED FRONTS FOR THE WEEK LAB (2026-12-18): WPC's coded surface analysis (CODSUS, tenths of a degree) and its 12/24-h coded forecast
(CODSRP, whole degrees), both free from the NWS text server. For each front type, NYC's distance and side at 0, 12 and 24 h: a side flip = the
front passes, its time interpolated by distance; a cold/warm front reaching within 60 km, or a stationary/occluded one within 100 km, = at NYC
then. Writes week_fronts.json for the lab (UTC times). Beyond 24 h WPC publishes fronts only as map images, so the lab infers the rest."""
import json, math, re, urllib.request, datetime as dt
UA = {'User-Agent': 'bluishvoid.com'}; LAT, LON = 40.74, -73.99
def get(u): return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60).read().decode('utf-8', 'replace')
def pt(tok):
    if not tok.isdigit(): return None
    if len(tok) == 7: return int(tok[:3]) / 10, -int(tok[3:]) / 10          # analysis: tenths
    if len(tok) in (4, 5): return int(tok[:2]), -int(tok[2:])                 # forecast: whole degrees
    return None
def blocks(txt, now):
    """[(valid time, [(type, points)])] -- joins wrapped lines"""
    out = []; cur = None; last = None
    for raw in txt.splitlines():
        line = raw.strip()
        m = re.search(r'(PROG )?VALID (\d{2})(\d{2})(\d{2})Z', line)
        if m:
            a1, a2, a3 = int(m.group(2)), int(m.group(3)), int(m.group(4))
            if m.group(1): t = dt.datetime(now.year, now.month, a1, a2, a3)   # forecasts: DDHHMMZ
            else: t = dt.datetime(now.year, a1, a2, a3)                        # analysis: MMDDHHZ
            if (t - now).days > 20: t = (t.replace(day=1) - dt.timedelta(days=1)).replace(day=a1) if m.group(1) else t
            if (t - now).days < -200: t = t.replace(year=now.year + 1)
            cur = (t, []); out.append(cur); last = None; continue
        if cur is None or not line: continue
        w = line.split()
        if w[0] in ('HIGHS', 'LOWS', 'TROF'): last = None; continue
        if w[0] in ('COLD', 'WARM', 'STNRY', 'OCFNT'):
            last = [w[0], [p for p in map(pt, w[1:]) if p]]; cur[1].append(last); continue
        if last is not None and all(x.isdigit() for x in w): last[1] += [p for p in map(pt, w) if p]
    return out
def side_dist(pts):
    best = None; k = math.cos(math.radians(LAT))
    for a, b in zip(pts, pts[1:]):
        ax, ay, bx, by, px, py = a[1] * k, a[0], b[1] * k, b[0], LON * k, LAT
        dx, dy = bx - ax, by - ay; L2 = dx * dx + dy * dy or 1e-9; t = max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / L2))
        d = math.hypot(px - (ax + t * dx), py - (ay + t * dy)) * 111; s = 1 if dx * (py - ay) - dy * (px - ax) > 0 else -1
        if best is None or d < best[1]: best = (s, d)
    return best
now = dt.datetime.utcnow()
times = blocks(get('https://tgftp.nws.noaa.gov/data/raw/as/asus02.kwbc.cod.sus.txt'), now) + blocks(get('https://tgftp.nws.noaa.gov/data/raw/fs/fsus02.kwbc.cod.srp.txt'), now)
times.sort(key=lambda x: x[0]); ev = []; src = {0: 'WPC ANALYSIS'}
for i, (t, f) in enumerate(times):
    src[t] = 'WPC ANALYSIS' if i == 0 else 'WPC %dH FORECAST' % round((t - times[0][0]).total_seconds() / 3600)
for typ in ('COLD', 'WARM', 'STNRY', 'OCFNT'):
    near = 60 if typ in ('COLD', 'WARM') else 100; seq = []
    for t, f in times:
        sd = [side_dist(p) for k, p in f if k == typ and len(p) > 1]; sd = [x for x in sd if x and x[1] < 400]
        seq.append((t, min(sd, key=lambda x: x[1]) if sd else None))
    for (t0, a), (t1, b) in zip(seq, seq[1:]):
        if a and b and a[0] != b[0] and typ in ('COLD', 'WARM'):
            f = a[1] / max(1e-6, a[1] + b[1]); ev.append({'type': typ.lower(), 't': (t0 + (t1 - t0) * f).isoformat() + 'Z', 'src': src[t1], 'km': 0})
    for t, a in seq:
        if a and a[1] < near and not any(e['type'] == typ.lower() for e in ev): ev.append({'type': typ.lower(), 't': t.isoformat() + 'Z', 'src': src[t], 'km': round(a[1])})
json.dump({'made': now.isoformat() + 'Z', 'times': [t.isoformat() + 'Z' for t, f in times], 'fronts': ev}, open(__file__.replace('.py', '.json'), 'w'), indent=1)
print(len(times), 'charts:', [t.isoformat() for t, f in times]); print(json.dumps(ev, indent=1))
