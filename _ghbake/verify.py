"""HOW IT TURNED OUT (2026-12-20, user: "do them all"). Once a day after both cities' sunsets: what GOES saw along the sun's line at sunset
(the same fan the page samples: the city, ~40/90/150 mi out, +-24 deg) next to what the forecast had there (Open-Meteo, the page's own
light-path points). One JSON line per city per sunset in _ghbake/verify_log.jsonl, for tuning the golden-hour score's far canvas and the
satellite blend. Internal: not published (the build skips /_*bake/), never shown on the page."""
import json, math, os, sys, time, io, urllib.request, urllib.parse, datetime as dt
from PIL import Image
UA = {'User-Agent': 'bluishvoid.com golden-hour check'}
CITIES = {'nyc': (40.7427, -73.9927, 'America/New_York'), 'la': (34.0522, -118.2437, 'America/Los_Angeles')}
SATS = {'e': ('goes-19', -75.2, -0.101360, 0.128240), 'w': ('goes-18', -137.0, -0.069986, 0.128226)}
REQ, RPOL, HS, E2, DR, PAD = 6378137.0, 6356752.31414, 42164160.0, 0.0066943800699785, 56e-6, 500
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'verify_log.jsonl')

def get(u, raw=False):
    for k in range(3):
        try:
            b = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=40).read()
            return b if raw else json.loads(b)
        except Exception as e:
            if k == 2: raise
            time.sleep(5 * (k + 1))

def sun_alt(t, lat, lon):  # degrees; NOAA short formula (same as the page's _ghSunAltAt)
    r = math.pi / 180; n = (t - dt.datetime(t.year, 1, 1, tzinfo=dt.timezone.utc)).days + 1
    B = r * 360 / 365 * (n - 81); e = 9.87 * math.sin(2 * B) - 7.53 * math.cos(B) - 1.5 * math.sin(B)
    dc = -23.44 * math.cos(r * 360 / 365 * (n + 10)); h = (t.hour + t.minute / 60 + t.second / 3600 + lon / 15 + e / 60 - 12) * 15
    return math.asin(math.sin(r * lat) * math.sin(r * dc) + math.cos(r * lat) * math.cos(r * dc) * math.cos(r * h)) / r

def sun_az(lat, t):  # the page's _sunAz for a sunset
    doy = t.timetuple().tm_yday; dec = 23.44 * math.sin(2 * math.pi / 365 * (doy - 81)) * math.pi / 180
    return 360 - math.degrees(math.acos(max(-1, min(1, math.sin(dec) / math.cos(math.radians(lat))))))

def sunset(lat, lon, day):  # the minute the sun's center crosses -0.83 deg, local afternoon of `day` (UTC date window)
    t = dt.datetime(day.year, day.month, day.day, 12, tzinfo=dt.timezone.utc) - dt.timedelta(hours=lon / 15)
    prev = sun_alt(t, lat, lon)
    for m in range(1, 12 * 60):
        u = t + dt.timedelta(minutes=m); a = sun_alt(u, lat, lon)
        if prev >= -0.83 > a: return u
        prev = a
    return None

def dest(lat, lon, az, mi):
    dl = mi * 1.609 / 6371; a = math.radians(az); l1 = math.radians(lat); o1 = math.radians(lon)
    l2 = math.asin(math.sin(l1) * math.cos(dl) + math.cos(l1) * math.sin(dl) * math.cos(a))
    return math.degrees(l2), math.degrees(o1 + math.atan2(math.sin(a) * math.sin(dl) * math.cos(l1), math.cos(dl) - math.sin(l1) * math.sin(l2)))

def px(lat, lon, sat):
    _, lon0, X0, Y0 = sat; la = math.radians(lat); lo = math.radians(lon - lon0)
    pc = math.atan(RPOL ** 2 / REQ ** 2 * math.tan(la)); rc = RPOL / math.sqrt(1 - E2 * math.cos(pc) ** 2)
    sx = HS - rc * math.cos(pc) * math.cos(lo); sy = -rc * math.cos(pc) * math.sin(lo); sz = rc * math.sin(pc)
    return (math.asin(-sy / math.sqrt(sx * sx + sy * sy + sz * sz)) - X0) / DR, (Y0 - math.atan(sz / sx)) / DR + PAD

def satellite(lat, lon, ev):
    sat = SATS['w' if lon < -100 else 'e']
    ts = [str(x) for x in get('https://slider.cira.colostate.edu/data/json/%s/conus/band_13/latest_times.json' % sat[0])['timestamps_int']]
    ts.sort(key=lambda s: abs((dt.datetime.strptime(s, '%Y%m%d%H%M%S').replace(tzinfo=dt.timezone.utc) - ev).total_seconds()))
    best = ts[0]; tt = dt.datetime.strptime(best, '%Y%m%d%H%M%S').replace(tzinfo=dt.timezone.utc)
    if abs((tt - ev).total_seconds()) > 1200: return None
    az = sun_az(lat, ev); D = [0, 40, 90, 150]; pts = {}
    for mi in D:
        g = []
        if not mi:
            for a in range(-12, 13, 4):
                for s in range(-12, 13, 4):
                    p0 = dest(lat, lon, 0, a); p3 = dest(p0[0], p0[1], 90, s); g.append(px(p3[0], p3[1], sat))
        else:
            for fz in range(-24, 25, 6):
                for a2 in range(-8, 9, 4):
                    p4 = dest(lat, lon, az + fz, mi + a2); g.append(px(p4[0], p4[1], sat))
        pts[mi] = g
    tiles = {}
    def val(x, y):
        x, y = int(round(x)), int(round(y)); k = (y // 625, x // 625)
        if k not in tiles:
            u = 'https://slider.cira.colostate.edu/data/imagery/%s/%s/%s/%s---conus/band_13/%s/02/%03d_%03d.png' % (best[:4], best[4:6], best[6:8], sat[0], best, k[0], k[1])
            try: tiles[k] = Image.open(io.BytesIO(get(u, True)))
            except Exception: tiles[k] = None
        im = tiles[k]; return None if im is None else im.getpixel((x % 625, y % 625))  # palette index = the temperature scale
    vals = {mi: [v for v in (val(*p) for p in g) if v is not None] for mi, g in pts.items()}
    allv = sorted(v for vs in vals.values() for v in vs)
    if not allv: return None
    base = min(120, allv[int(len(allv) * 0.15)]); out = {'ts': best, 'base': base, 'pts': {}}
    for mi, vs in vals.items():  # each point against its own clear surface, kept near the line's (as the page)
        n = len(vs) or 1; sv = sorted(vs); b0 = max(base, min(sv[int(len(sv) * 0.1)] if sv else base, base + 20))
        cl = [v - b0 for v in vs if v - b0 >= 12]; md = sum(1 for v in vs if v - b0 >= 23); hi = sum(1 for v in vs if v - b0 >= 40 or v >= 150)
        out['pts'][mi] = {'cov': round(len(cl) / n * 100), 'hi': round(hi / n * 100), 'canvas': round((hi + 0.5 * max(0, md - hi)) / n * 100), 'base': b0,
                          'topFt': min(40000, round(sum(cl) / len(cl) * 0.6 / 6.5 * 3281 / 500) * 500) if cl else None}
    return out

def forecast(lat, lon, ev):
    az = sun_az(lat, ev); KM = [0, 60, 150, 250, 400]; P = [dest(lat, lon, az, k / 1.609) if k else (lat, lon) for k in KM]
    u = 'https://api.open-meteo.com/v1/forecast?' + urllib.parse.urlencode({'latitude': ','.join('%.3f' % p[0] for p in P), 'longitude': ','.join('%.3f' % p[1] for p in P),
        'hourly': 'cloud_cover_low,cloud_cover_mid,cloud_cover_high', 'past_days': 1, 'forecast_days': 1, 'timezone': 'UTC'})
    d = get(u); d = d if isinstance(d, list) else [d]; out = {}
    for k, r in zip(KM, d):
        h = r['hourly']; T = [dt.datetime.fromisoformat(x).replace(tzinfo=dt.timezone.utc) for x in h['time']]
        i = max(j for j, t in enumerate(T) if t <= ev); f = (ev - T[i]).total_seconds() / 3600
        g = lambda a: round(a[i] + (a[i + 1] - a[i]) * f) if a[i] is not None and a[i + 1] is not None else None
        out[k] = {'low': g(h['cloud_cover_low']), 'mid': g(h['cloud_cover_mid']), 'high': g(h['cloud_cover_high'])}
    FW = {60: 0.85, 150: 1, 250: 0.8}; far = max((FW[k] * ((out[k]['mid'] or 0) + (out[k]['high'] or 0)) / 2, k) for k in FW)
    W = {60: 0.7, 150: 1, 250: 1, 400: 0.8}; blk = max([W[k] * (out[k]['low'] or 0) / 100 for k in W] + [0.6 * max(0, (out[k]['mid'] or 0) - 60) / 40 for k in (250, 400)])
    return {'pts': out, 'far': round(far[0]), 'farKm': far[1], 'block': round(min(1, blk), 2)}

def main():
    now = dt.datetime.now(dt.timezone.utc); seen = set()
    if os.path.exists(OUT):
        for ln in open(OUT):
            try: j = json.loads(ln); seen.add((j['city'], j['date']))
            except Exception: pass
    rows = []
    for city, (lat, lon, tz) in CITIES.items():
        for back in (0, 1):  # today's and yesterday's sunsets (UTC dates); only those already past and within the image list
            day = (now - dt.timedelta(days=back)).date(); ev = sunset(lat, lon, day)
            if not ev or ev > now - dt.timedelta(minutes=20) or now - ev > dt.timedelta(hours=8): continue
            key = (city, ev.strftime('%Y-%m-%d'))
            if key in seen: continue
            row = {'city': city, 'date': key[1], 'sunset': ev.strftime('%Y-%m-%dT%H:%MZ'), 'az': round(sun_az(lat, ev), 1)}
            try: row['sat'] = satellite(lat, lon, ev)
            except Exception as e: row['sat_err'] = str(e)[:120]
            try: row['model'] = forecast(lat, lon, ev)
            except Exception as e: row['model_err'] = str(e)[:120]
            rows.append(row); seen.add(key); print(json.dumps(row))
    if rows:
        with open(OUT, 'a') as f:
            for r in rows: f.write(json.dumps(r, separators=(',', ':')) + '\n')
    else: print('nothing new')

if __name__ == '__main__': main()
