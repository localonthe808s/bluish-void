"""SKY RIVERS, SEEN BY SATELLITE (bluishvoid.com, 2026-12-07; user: "do 3"): MIMIC-TPW2 (University of Wisconsin SSEC/CIMSS), total
precipitable water stitched hourly from the microwave satellites' passes and carried between them by the wind. The last 24 hours, every
hour, at half a degree. Writes rivers/tpw.png (720 x 361*N grayscale strip, row 0 of a frame = 90N, column 0 = 180W; 0 = no reading,
1..255 = 0..80 mm) + rivers/tpw.json (frame times, scale) to R2.
Their files: https://bin.ssec.wisc.edu/pub/mtpw2/data/YYYYMM/compYYYYMMDD.HH0000.nc (netCDF4, 0.25 deg, south-first rows)."""
import os, io, re, json, time, calendar, subprocess, urllib.request
import numpy as np, h5py
from PIL import Image
UA = {'User-Agent': 'bluishvoid.com sky rivers'}; BUCKET = 'bluishvoid-bg'; BASE = 'https://bin.ssec.wisc.edu/pub/mtpw2/data/'
N = 24; MM = 80.0; OUT = 'out'; os.makedirs(OUT, exist_ok=True)

def get(u, tries=3):
    for k in range(tries):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=180).read()
        except Exception:
            if k == tries - 1: raise
            time.sleep(15 * (k + 1))

def put(path, key, ctype, cache):
    if os.environ.get('R2_ACCOUNT_ID'):
        subprocess.run(['aws', 's3', 'cp', path, 's3://%s/%s' % (BUCKET, key), '--content-type', ctype, '--cache-control', cache,
                        '--endpoint-url', 'https://%s.r2.cloudflarestorage.com' % os.environ['R2_ACCOUNT_ID'], '--only-show-errors'], check=True)
    elif os.environ.get('RCLONE'):
        subprocess.run(['rclone', 'copyto', path, 'r2:%s/%s' % (BUCKET, key), '--s3-no-check-bucket', '--header-upload', 'Cache-Control: ' + cache, '--header-upload', 'Content-Type: ' + ctype], check=True)
    else: print('  (local only) ->', key)

def newest():
    now = time.gmtime(); months = [time.strftime('%Y%m', now), time.strftime('%Y%m', time.gmtime(time.time() - 32 * 86400))]
    names = []
    for m in months:
        try: names += [(m, f) for f in re.findall(r'href="(comp\d{8}\.\d{6}\.nc)"', get(BASE + m + '/').decode())]
        except Exception as e: print('month', m, e)
    names = sorted(set(names), key=lambda x: x[1]); return names[-N:]

def bake():
    L = newest()
    if len(L) < N: raise SystemExit('only %d files' % len(L))
    try:   # hourly since 2026-12-08 (GitHub drops scheduled runs): stop at once when the newest hour is already up
        have = json.loads(get('https://cdn.bluishvoid.com/rivers/tpw.json?x=%d' % time.time(), tries=1))['frames'][-1]
        if have == time.strftime('%Y-%m-%dT%H:%M:00Z', time.strptime(L[-1][1][4:19], '%Y%m%d.%H%M%S')): print('up to date with', have); return
    except Exception as e: print('no current tpw.json', e)
    frames, times = [], []
    for m, f in L:
        d = h5py.File(io.BytesIO(get(BASE + m + '/' + f)), 'r'); t = d['tpwGrid'][:]          # 721 x 1440, row 0 = 90S
        t = t[::-1]                                                                            # row 0 = 90N
        h = t[:720].reshape(360, 2, 720, 2).mean(axis=(1, 3)); h = np.vstack([h, t[720:721, ::2]])   # 361 x 720 at 0.5 deg
        b = np.where(np.isfinite(h), np.clip(np.round(h / MM * 254) + 1, 1, 255), 0).astype(np.uint8); frames.append(b)
        tm = time.strptime(f[4:19], '%Y%m%d.%H%M%S'); times.append(time.strftime('%Y-%m-%dT%H:%M:00Z', tm))
    Image.fromarray(np.vstack(frames), 'L').save(os.path.join(OUT, 'tpw.png'), optimize=True)
    json.dump({'frames': times, 'w': 720, 'h': 361, 'lat0': 90, 'lon0': -180, 'd': 0.5, 'mm': MM, 'made': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
               'src': 'MIMIC-TPW2, University of Wisconsin-Madison SSEC/CIMSS'}, open(os.path.join(OUT, 'tpw.json'), 'w'))
    put(os.path.join(OUT, 'tpw.png'), 'rivers/tpw.png', 'image/png', 'public, max-age=1800')
    put(os.path.join(OUT, 'tpw.json'), 'rivers/tpw.json', 'application/json', 'public, max-age=600')
    print('tpw', times[0], '->', times[-1])

if __name__ == '__main__': bake()
