"""SKY RIVERS (atmospheric rivers), live (bluishvoid.com, 2026-12-07; user: "animate sky rivers", "do 2").

Every 6 hours: the newest complete NOAA GFS run (0.5 deg, through Unidata THREDDS' subset service), specific humidity and wind at
eight pressure levels (1000-300 hPa), every 6 hours from now to 5 days out. Integrated vapor transport (IVT, the standard measure of
an atmospheric river) = (1/g) * integral of q*V dp, by trapezoids over the levels, on a 1-degree grid.

Writes rivers/ivt.png + rivers/ivt.json to R2 (cdn.bluishvoid.com):
  ivt.png  = 360 x (181 * N) strip, one frame per forecast time stacked top to bottom; row 0 of a frame = 90N, column 0 = 180W.
             IVT east (u) and north (v) components in kg/m/s, each clipped to +-2047 and offset by 2048 (12 bits):
             R = U >> 4, G = V >> 4, B = (U & 15) << 4 | (V & 15). Opaque (no alpha: browsers premultiply it away).
  ivt.json = run time, the frame times, the grid, and the IVT threshold used for a river (250 kg/m/s).
"""
import os, io, json, time, calendar, subprocess, urllib.request
import numpy as np, h5py
from PIL import Image

UA = {'User-Agent': 'bluishvoid.com sky rivers'}; BUCKET = 'bluishvoid-bg'
TDS = 'https://thredds.ucar.edu/thredds'
LEV = [100000, 92500, 85000, 70000, 60000, 50000, 40000, 30000]   # Pa
HOURS = 120; STEP = 6; G = 9.80665
OUT = 'out'; os.makedirs(OUT, exist_ok=True)

def get(u, tries=3):
    for k in range(tries):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=240).read()
        except Exception as e:
            if k == tries - 1: raise
            time.sleep(20 * (k + 1))

def put(path, key, ctype, cache):
    if os.environ.get('R2_ACCOUNT_ID'):
        subprocess.run(['aws', 's3', 'cp', path, 's3://%s/%s' % (BUCKET, key), '--content-type', ctype, '--cache-control', cache,
                        '--endpoint-url', 'https://%s.r2.cloudflarestorage.com' % os.environ['R2_ACCOUNT_ID'], '--only-show-errors'], check=True)
    elif os.environ.get('RCLONE'):
        subprocess.run(['rclone', 'copyto', path, 'r2:%s/%s' % (BUCKET, key), '--s3-no-check-bucket', '--header-upload', 'Cache-Control: ' + cache, '--header-upload', 'Content-Type: ' + ctype], check=True)
    else: print('  (local only) ->', key)

def runs():
    """the named runs, newest first (a named run, never 'Best': its times can be from different runs)"""
    x = get(TDS + '/catalog/grib/NCEP/GFS/Global_0p5deg/catalog.xml').decode()
    import re
    return sorted(set(re.findall(r'(GFS_Global_0p5deg_\d{8}_\d{4}\.grib2)', x)), reverse=True)

def field(run, var, lev, t0, t1):
    u = (TDS + '/ncss/grid/grib/NCEP/GFS/Global_0p5deg/' + run + '?var=' + var + '&vertCoord=' + str(lev) + '&horizStride=2'
         + '&time_start=' + t0 + '&time_end=' + t1 + '&timeStride=2&accept=netcdf4')
    d = h5py.File(io.BytesIO(get(u)), 'r'); a = d[var][:].astype(np.float64)[:, 0]
    lat = d['latitude'][:]; lon = d['longitude'][:]; tk = [k for k in d if k.startswith('time')][0]; tt = d[tk][:]
    return a, lat, lon, tt

def current():
    try: return json.loads(get('https://cdn.bluishvoid.com/rivers/ivt.json?x=%d' % time.time(), tries=1)).get('run')
    except Exception: return None

def bake():
    have = None if os.environ.get('FORCE') else current()   # hourly since 2026-12-08 (GitHub drops scheduled runs): nothing to do until NOAA publishes a newer complete run
    for run in runs()[:3]:
        ref0 = time.strftime('%Y-%m-%dT%H:%M:00Z', time.strptime(run[18:31], '%Y%m%d_%H%M'))
        if have and ref0 <= have: print('up to date with', have); return
        ref = time.strptime(run[18:31], '%Y%m%d_%H%M'); ref_s = time.strftime('%Y-%m-%dT%H:%M:00Z', ref)
        t1 = time.strftime('%Y-%m-%dT%H:%M:00Z', time.gmtime(calendar.timegm(ref) + HOURS * 3600))
        try:
            q0, lat, lon, tt = field(run, 'Specific_humidity_isobaric', LEV[0], ref_s, t1)
        except Exception as e:
            print('skip', run, e); continue
        if len(tt) < HOURS // STEP + 1: print('incomplete', run, len(tt)); continue
        print('run', run, 'frames', len(tt), 'grid', q0.shape)
        IU = np.zeros_like(q0); IV = np.zeros_like(q0); prev = None
        for i, p in enumerate(LEV):
            q = q0 if i == 0 else field(run, 'Specific_humidity_isobaric', p, ref_s, t1)[0]
            u = field(run, 'u-component_of_wind_isobaric', p, ref_s, t1)[0]
            v = field(run, 'v-component_of_wind_isobaric', p, ref_s, t1)[0]
            cur = (q * u, q * v, p)
            if prev is not None:
                dp = prev[2] - p; IU += 0.5 * (prev[0] + cur[0]) * dp / G; IV += 0.5 * (prev[1] + cur[1]) * dp / G
            prev = cur
        # rows north -> south, columns 180W -> 180E
        if lat[0] < lat[-1]: IU = IU[:, ::-1]; IV = IV[:, ::-1]; lat = lat[::-1]
        # '>=': 180 must become -180 (with '>', 180 stayed and column 0 was 179W while the page reads 180W: everything sat 1 degree west; found by the balloon check 2026-12-08)
        lon = np.where(lon >= 180, lon - 360, lon); o = np.argsort(lon, kind='stable'); IU = IU[:, :, o]; IV = IV[:, :, o]; lon = lon[o]
        if len(lon) == 361: IU = IU[:, :, :360]; IV = IV[:, :, :360]; lon = lon[:360]
        mag = np.hypot(IU, IV); print('IVT max %.0f kg/m/s, share of the globe over 250: %.1f%%' % (mag.max(), 100 * (mag[0] > 250).mean()))
        U = np.clip(np.round(IU) + 2048, 0, 4095).astype(np.uint16); V = np.clip(np.round(IV) + 2048, 0, 4095).astype(np.uint16)
        n, h, w = U.shape
        rgb = np.zeros((n * h, w, 3), np.uint8)
        rgb[..., 0] = (U >> 4).reshape(n * h, w); rgb[..., 1] = (V >> 4).reshape(n * h, w); rgb[..., 2] = (((U & 15) << 4) | (V & 15)).reshape(n * h, w)
        Image.fromarray(rgb, 'RGB').save(os.path.join(OUT, 'ivt.png'), optimize=True)
        base = calendar.timegm(ref)
        J = {'run': ref_s, 'made': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'frames': [time.strftime('%Y-%m-%dT%H:%M:00Z', time.gmtime(base + float(h0) * 3600)) for h0 in tt],
             'w': int(w), 'h': int(h), 'lat0': float(lat[0]), 'lon0': float(lon[0]), 'd': 1.0, 'off': 2048, 'river': 250,
             'src': 'NOAA GFS 0.5 deg via Unidata THREDDS (' + run + '); IVT from q, u, v at 1000-300 hPa'}
        json.dump(J, open(os.path.join(OUT, 'ivt.json'), 'w'))
        put(os.path.join(OUT, 'ivt.png'), 'rivers/ivt.png', 'image/png', 'public, max-age=1800')
        put(os.path.join(OUT, 'ivt.json'), 'rivers/ivt.json', 'application/json', 'public, max-age=600')
        print('done', run); return
    raise SystemExit('no complete run')

if __name__ == '__main__': bake()
