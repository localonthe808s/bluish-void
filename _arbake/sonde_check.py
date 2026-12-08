"""SKY RIVERS REFEREE (review 2026-12-08): our IVT (from NOAA GFS, _arbake/bake.py) against weather balloons, an independent
measurement. Each sounding (University of Wyoming archive, full-resolution CSV): q = r / (1 + r) from the mixing ratio, the wind
vector, IVT = (1/g) * integral of q*V dp from the surface (or 1000 hPa) to 300 hPa. Ours: the published rivers/ivt.png frame
at the sounding time, bilinear at the station. Prints each station and the summary (correlation, median ratio, median error).
Usage: python3 sonde_check.py [YYYY-MM-DDTHH]  (default: the newest 00/12 UTC inside the published forecast)."""
import io, json, math, sys, time, urllib.request
import numpy as np
from PIL import Image
UA = {'User-Agent': 'bluishvoid.com sky rivers check'}; G = 9.80665
ST = {'70026': 'Utqiagvik AK', '70273': 'Anchorage AK', '70398': 'Annette AK', '72797': 'Quillayute WA', '72786': 'Spokane WA', '72694': 'Salem OR',
      '72597': 'Medford OR', '72493': 'Oakland CA', '72393': 'Vandenberg CA', '72293': 'San Diego CA', '72489': 'Reno NV', '72376': 'Flagstaff AZ',
      '72274': 'Tucson AZ', '72572': 'Salt Lake UT', '72469': 'Denver CO', '72250': 'Brownsville TX', '72240': 'Lake Charles LA', '72202': 'Miami FL',
      '72206': 'Jacksonville FL', '72208': 'Charleston SC', '72317': 'Greensboro NC', '72402': 'Wallops VA', '72403': 'Sterling VA', '72501': 'Upton NY',
      '72518': 'Albany NY', '74494': 'Chatham MA', '74389': 'Gray ME', '72712': 'Caribou ME', '72632': 'Detroit MI', '72649': 'Chanhassen MN',
      '72340': 'Little Rock AR', '72249': 'Fort Worth TX', '91285': 'Hilo HI', '91165': 'Lihue HI', '72230': 'Birmingham AL', '72327': 'Nashville TN',
      '72426': 'Wilmington OH', '72451': 'Dodge City KS', '72558': 'Omaha NE', '72764': 'Bismarck ND'}
def get(u):
    for k in range(3):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=90).read()
        except Exception:
            if k == 2: raise
            time.sleep(5)
J = json.loads(get('https://cdn.bluishvoid.com/rivers/ivt.json?x=%d' % time.time()))
im = np.asarray(Image.open(io.BytesIO(get('https://cdn.bluishvoid.com/rivers/ivt.png?v=%s' % J['made'])))).astype(int)
h, w = J['h'], J['w']
def ours(k, lat, lon):
    a = im[k * h:(k + 1) * h]; U = ((a[..., 0] << 4) | (a[..., 2] >> 4)) - J['off']; V = ((a[..., 1] << 4) | (a[..., 2] & 15)) - J['off']
    y = (J['lat0'] - lat) / J['d']; x = (lon - J['lon0']) / J['d']; y0, x0 = int(math.floor(y)), int(math.floor(x)); fy, fx = y - y0, x - x0
    def at(F): return (F[y0, x0 % w] * (1 - fx) + F[y0, (x0 + 1) % w] * fx) * (1 - fy) + (F[y0 + 1, x0 % w] * (1 - fx) + F[y0 + 1, (x0 + 1) % w] * fx) * fy
    return at(U), at(V)
times = [t[:13] for t in J['frames']]
want = sys.argv[1] if len(sys.argv) > 1 else [t for t in times if t[11:13] in ('00', '12') and time.strptime(t, '%Y-%m-%dT%H') < time.gmtime(time.time() - 3 * 3600)][-1]
k = times.index(want); print('our forecast run', J['run'], '| comparing frame', want, '(+%d h)' % (k * 6))
rows = []
for sid, name in ST.items():
    try:
        t = get('https://weather.uwyo.edu/wsgi/sounding?datetime=%s%%20%s:00:00&id=%s&type=TEXT:CSV' % (want[:10], want[11:13], sid)).decode('utf-8', 'replace').strip().split('\n')
        if len(t) < 50 or not t[0].startswith('time'): print('  %-16s no sounding' % name); continue
        P, Q, U, V, la, lo = [], [], [], [], None, None
        for l in t[1:]:
            c = [x.strip() for x in l.split(',')]
            try: p, r, dr, sp = float(c[3]), float(c[10]) / 1000, float(c[11]), float(c[12])
            except Exception: continue
            if p < 300: break
            la, lo = float(c[2]), float(c[1]); b = math.radians(dr); P.append(p * 100); Q.append(r / (1 + r)); U.append(-sp * math.sin(b)); V.append(-sp * math.cos(b))
        if len(P) < 50 or P[0] < 70000 or min(P) > 31000: print('  %-16s incomplete' % name); continue
        P, Q, U, V = map(np.array, (P, Q, U, V)); P0 = min(P[0], 100000); m = P <= P0
        P, Q, U, V = P[m], Q[m], U[m], V[m]; dp = -np.diff(P)
        iu = np.sum(0.5 * (Q[1:] * U[1:] + Q[:-1] * U[:-1]) * dp) / G; iv = np.sum(0.5 * (Q[1:] * V[1:] + Q[:-1] * V[:-1]) * dp) / G
        mu, mv = ours(k, la, lo); S, M = math.hypot(iu, iv), math.hypot(mu, mv)
        rows.append((name, S, M)); print('  %-16s balloon %5.0f  ours %5.0f  kg/m/s' % (name, S, M), flush=True)
        time.sleep(1)
    except Exception as e: print('  %-16s error %s' % (name, str(e)[:60]))
a = np.array([[r[1], r[2]] for r in rows]); ok = a[:, 0] > 50
print('SUMMARY n=%d stations | correlation %.2f | median ours/balloon %.2f (where balloon > 50) | median abs difference %.0f kg/m/s | rivers (>=250): balloon %d, ours %d, both %d'
      % (len(a), np.corrcoef(a[:, 0], a[:, 1])[0, 1], np.median(a[ok, 1] / a[ok, 0]), np.median(np.abs(a[:, 1] - a[:, 0])), (a[:, 0] >= 250).sum(), (a[:, 1] >= 250).sum(), ((a[:, 0] >= 250) & (a[:, 1] >= 250)).sum()))
