"""TSUNAMI RUNS for new undersea quakes (bluishvoid.com, 2026-12-07). Every 6 h: the USGS events with a finite-fault model in the last
400 days; each new one whose model lifts or drops the sea floor (surface_deformation.disp, >= 0.2 m) under water gets a run of the linear
long-wave model (lwe.py; validated on Japan 2011 against DART: arrivals ~2.5% early (Japan 2011, Kamchatka 2025, Chile 2010: 30 buoys) -> x1.025, heights 40-90% -> shown as relative strength).
Writes tsunami/runs/<id>/{anim.png, energy.png, run.json} and tsunami/runs/index.json to R2 (cdn.bluishvoid.com). Three new runs at most per pass."""
import os, io, re, json, math, time, subprocess, urllib.request, numpy as np
from PIL import Image
from scipy.interpolate import griddata
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
from lwe import bathy, LWE, run, get
UA = {'User-Agent': 'bluishvoid.com tsunami runs'}; BUCKET = 'bluishvoid-bg'; CDN = 'https://cdn.bluishvoid.com/'; LAG = 1.025
OUT = 'out'; os.makedirs(OUT, exist_ok=True); os.makedirs('tiles', exist_ok=True)
def jget(u):
    return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=90).read())
def put(path, key, ctype, cache):
    if os.environ.get('R2_ACCOUNT_ID'):
        subprocess.run(['aws', 's3', 'cp', path, 's3://%s/%s' % (BUCKET, key), '--content-type', ctype, '--cache-control', cache,
                        '--endpoint-url', 'https://%s.r2.cloudflarestorage.com' % os.environ['R2_ACCOUNT_ID'], '--only-show-errors'], check=True)
    elif os.environ.get('RCLONE'):
        subprocess.run(['rclone', 'copyto', path, 'r2:%s/%s' % (BUCKET, key), '--s3-no-check-bucket', '--header-upload', 'Cache-Control: ' + cache, '--header-upload', 'Content-Type: ' + ctype], check=True)
    else: print('  (local only) ->', key)
PLACES = {'HILO, HAWAII': (19.73, -155.06), 'HONOLULU': (21.31, -157.87), 'KODIAK, ALASKA': (57.73, -152.5), 'SITKA, ALASKA': (57.05, -135.35), 'CRESCENT CITY, CALIFORNIA': (41.74, -124.2),
    'SAN FRANCISCO': (37.8, -122.6), 'LOS ANGELES': (33.7, -118.3), 'ACAPULCO, MEXICO': (16.8, -99.9), 'PANAMA CITY': (8.9, -79.5), 'LIMA, PERU': (-12.05, -77.2), 'VALPARAISO, CHILE': (-33.0, -71.7),
    'KUSHIRO, JAPAN': (42.95, 144.4), 'MIYAKO, JAPAN': (39.64, 142.05), 'TOKYO BAY ENTRANCE': (35.1, 139.85), 'PETROPAVLOVSK, KAMCHATKA': (52.95, 158.8), 'MANILA BAY': (14.45, 120.6), 'TAIPEI (KEELUNG)': (25.2, 121.75),
    'APIA, SAMOA': (-13.8, -171.75), 'SUVA, FIJI': (-18.15, 178.45), 'NUKU’ALOFA, TONGA': (-21.1, -175.2), 'NOUMEA': (-22.3, 166.4), 'PORT VILA, VANUATU': (-17.75, 168.3), 'HONIARA': (-9.4, 159.95),
    'PORT MORESBY': (-9.5, 147.1), 'DARWIN': (-12.4, 130.8), 'BRISBANE': (-27.3, 153.3), 'SYDNEY': (-33.85, 151.35), 'AUCKLAND, NEW ZEALAND': (-36.7, 175.0), 'WELLINGTON': (-41.35, 174.85),
    'GUAM': (13.45, 144.6), 'JAKARTA': (-6.05, 106.85), 'BALI (DENPASAR)': (-8.8, 115.25), 'MANADO': (1.5, 124.8), 'BANDA ACEH': (5.6, 95.3), 'COLOMBO, SRI LANKA': (6.95, 79.8), 'PHUKET': (7.85, 98.25),
    'CHENNAI': (13.1, 80.35), 'SAN JUAN, PUERTO RICO': (18.5, -66.1), 'KINGSTON, JAMAICA': (17.9, -76.8), 'MIAMI': (25.75, -80.1), 'LISBON': (38.65, -9.3), 'ATHENS (PIRAEUS)': (37.9, 23.6), 'ISTANBUL': (40.95, 28.95)}
def okay_ocean(lon, lat):
    lons, lats, h = bathy(lon - .3, lon + .3, lat - .3, lat + .3, .1, z=6); return float(np.nanmax(h)) > 50
def one(ev):
    eid = ev['id']; p = ev['properties']; c = ev['geometry']['coordinates']; mag = float(p['mag']); lon, lat = c[0], c[1]
    d = jget(p['detail']) if p.get('detail') else ev; ff = d['properties']['products'].get('finite-fault'); u = ff and ff[0]['contents'].get('surface_deformation.disp', {}).get('url')
    if not u: return {'id': eid, 'skip': 'no deformation model'}
    D = np.array([[float(v) for v in l.split()] for l in urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=90).read().decode().splitlines() if l.strip() and l[0] != '#'])
    if np.abs(D[:, 5]).max() < 0.2: return {'id': eid, 'skip': 'sea floor moved < 0.2 m'}
    if not okay_ocean(lon, lat): return {'id': eid, 'skip': 'not under the sea'}
    big = mag >= 8; mid = mag >= 7.5
    dl, dla, res, hrs = (80, 55, 0.15, 16) if big else (45, 32, 0.10, 10) if mid else (28, 20, 0.08, 6)
    lo0, lo1 = lon - dl, lon + dl; la0, la1 = max(-70, lat - dla), min(70, lat + dla)
    lons, lats, h = bathy(lo0, lo1, la0, la1, res, z=5)
    m = LWE(lons, lats, h); LO, LA = np.meshgrid(lons, lats)
    src = griddata(((D[:, 0] - lo0) % 360 + lo0, D[:, 1]), D[:, 5], (LO, LA), method='linear', fill_value=0.0); m.eta = np.where(m.wet, src, 0.0)
    pl = {k: v for k, v in PLACES.items() if la0 + 2 < v[0] < la1 - 2 and lo0 + 2 < ((v[1] - lo0) % 360 + lo0) < lo1 - 2}
    pl = {k: (v[0], (v[1] - lo0) % 360 + lo0) for k, v in pl.items()}
    t0 = time.time(); mx, arr, G = run(m, hrs, pl, every=60.0, rec_arrive=0.01); print('  run %.0f s, grid %s' % (time.time() - t0, mx.shape))
    out = os.path.join(OUT, eid); os.makedirs(out, exist_ok=True)
    def mery(l): return math.log(math.tan(math.pi / 4 + math.radians(l) / 2))
    ny, nx = mx.shape; step = max(1, int(math.ceil(nx / 800))); Wd = nx // step; H = int(ny / step)
    ys = np.linspace(mery(la1), mery(la0), H); latm = np.degrees(2 * np.arctan(np.exp(ys)) - math.pi / 2)
    rows = np.clip(np.round((latm - la0) / res).astype(int), 0, ny - 1); cols = np.clip(np.arange(Wd) * step, 0, nx - 1)
    Mx = mx[rows][:, cols]; A = arr[rows][:, cols] * LAG / 60.0
    lo = 0.01; hi = max(lo * 10, float(np.nanpercentile(Mx[Mx > lo], 99.5)) if (Mx > lo).any() else lo * 10)   # from 1 cm to this quake's strongest 0.5%
    f = np.clip(np.log10(np.maximum(Mx, 1e-5) / lo) / np.log10(hi / lo), 0, 1); ok = np.isfinite(A) & (Mx > lo)
    am = np.where(ok, np.clip(np.round(A), 1, 65535), 0).astype(np.uint16)
    img = np.zeros((H, Wd, 4), np.uint8); img[..., 0] = am >> 8; img[..., 1] = am & 255; img[..., 2] = np.where(ok, np.round(f * 255), 0).astype(np.uint8); img[..., 3] = 255
    Image.fromarray(img).save(os.path.join(out, 'anim.png'), optimize=True)
    lines = []; Ah = arr * LAG / 3600.0; lev = [0.5, 1, 1.5, 2, 3, 4, 5, 6] if hrs <= 6 else list(range(1, hrs + 1))
    cs = plt.contour(lons, lats, np.where(np.isfinite(Ah), Ah, np.nan), levels=lev)
    for lv, segs in zip(cs.levels, cs.allsegs):
        for sg in segs:
            sg = [q for q in sg if la0 + 1.5 < q[1] < la1 - 1.5 and lo0 + 1.5 < q[0] < lo1 - 1.5]
            if len(sg) > 5: sg = sg[::max(1, len(sg) // 250)]; lines.append({'h': float(lv), 'c': [[round(float(q[1]), 2), round(float(q[0]), 2)] for q in sg]})
    plt.close('all')
    places = {}
    for k, ser in G.items():
        s = np.array(ser); a = np.abs(s[:, 1] - s[0, 1]); pk = a.max()   # the change in sea level: a static offset at t=0 is not an arrival
        if pk < 0.01: continue
        i0 = int(np.argmax(a > max(0.01, 0.05 * pk))); places[k] = round(float(s[i0, 0]) / 60 * LAG)
    J = {'id': eid, 'mag': mag, 'place': p.get('place'), 'time': p['time'], 'b': [la0, lo0, la1, lo1], 'hours': hrs, 'lag': LAG, 'lines': lines, 'places': places,
         'uplift_m': round(float(D[:, 5].max()), 2), 'drop_m': round(float(D[:, 5].min()), 2), 'res': res}
    json.dump(J, open(os.path.join(out, 'run.json'), 'w'), separators=(',', ':'))
    put(os.path.join(out, 'anim.png'), 'tsunami/runs/%s/anim.png' % eid, 'image/png', 'public, max-age=31536000, immutable')
    put(os.path.join(out, 'run.json'), 'tsunami/runs/%s/run.json' % eid, 'application/json', 'public, max-age=86400')
    return {'id': eid, 'ok': True, 'mag': mag, 'hours': hrs}
def main():
    try: idx = jget(CDN + 'tsunami/runs/index.json?x=%d' % time.time())
    except Exception: idx = {'runs': {}}
    if os.environ.get('ONLY'): evs = [jget('https://earthquake.usgs.gov/fdsnws/event/1/query?format=geojson&eventid=' + os.environ['ONLY'])]; evs[0].setdefault('id', os.environ['ONLY'])
    else:
        q = jget('https://earthquake.usgs.gov/fdsnws/event/1/query?format=geojson&producttype=finite-fault&orderby=magnitude&limit=60&starttime=%s' % time.strftime('%Y-%m-%d', time.gmtime(time.time() - 400 * 864e2)))
        evs = [e for e in q['features'] if e['id'] not in idx['runs']]
    done = 0
    for e in evs:
        if done >= int(os.environ.get('MAXRUNS', 3)): break
        print(e['id'], e['properties']['mag'], e['properties']['place'])
        try: r = one(e)
        except Exception as ex: print('  failed', ex); continue
        idx['runs'][e['id']] = {k: v for k, v in r.items() if k != 'id'}; print(' ', r)
        if r.get('ok'): done += 1
    json.dump(idx, open(os.path.join(OUT, 'index.json'), 'w'))
    put(os.path.join(OUT, 'index.json'), 'tsunami/runs/index.json', 'application/json', 'public, max-age=600')
if __name__ == '__main__': main()
