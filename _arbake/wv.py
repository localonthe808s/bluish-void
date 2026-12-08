"""SKY RIVERS > WATER VAPOR, LIVE (user 2026-12-08: "build the water vapor close-ups"): the geostationary ring's low-to-mid-level
water-vapor channel (7.3 um: GOES-19 and GOES-18 ABI band 10, Himawari AHI band 10, Meteosat-0deg and Meteosat-9 (IODC) SEVIRI
band 6, 7.35 um) from CIRA's SLIDER (the tile PNGs are palette images whose index is the measurement: a higher index is colder =
moister / higher cloud), each full disk mapped onto a 0.125-degree latitude-longitude grid through the geostationary viewing
geometry and blended in the overlaps by how directly each satellite sees the spot (cos of the satellite zenith angle).

Writes rivers/wv.png (2880 x 1440 gray + alpha, row 0 = 90N, column 0 = 180W; gray 0 = no view, else the blended index; alpha = how near the edge of the satellites' view) + rivers/wv.json
(each satellite's image time, the stretch for display) to R2."""
import io, json, math, os, subprocess, time, urllib.request
import numpy as np
from PIL import Image
UA = {'User-Agent': 'bluishvoid.com sky rivers'}; BUCKET = 'bluishvoid-bg'; B = 'https://slider.cira.colostate.edu/data/'
SATS = [('goes-19', -75.2, 'band_10'), ('goes-18', -137.0, 'band_10'), ('himawari', 140.7, 'band_10'), ('meteosat-0deg', 0.0, 'band_06'), ('meteosat-9', 45.5, 'band_06')]
H = 42164.16; REQ = 6378.137; RPOL = 6356.7523; E2 = 1 - RPOL * RPOL / (REQ * REQ)
W, HH, ZOOM = 2880, 1440, 1
OUT = 'out'; os.makedirs(OUT, exist_ok=True)

def get(u, tries=3):
    for k in range(tries):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=120).read()
        except Exception:
            if k == tries - 1: raise
            time.sleep(10)

def put(path, key, ctype, cache):
    if os.environ.get('R2_ACCOUNT_ID'):
        subprocess.run(['aws', 's3', 'cp', path, 's3://%s/%s' % (BUCKET, key), '--content-type', ctype, '--cache-control', cache,
                        '--endpoint-url', 'https://%s.r2.cloudflarestorage.com' % os.environ['R2_ACCOUNT_ID'], '--only-show-errors'], check=True)
    elif os.environ.get('RCLONE'):
        subprocess.run(['rclone', 'copyto', path, 'r2:%s/%s' % (BUCKET, key), '--s3-no-check-bucket', '--header-upload', 'Cache-Control: ' + cache, '--header-upload', 'Content-Type: ' + ctype], check=True)
    else: print('  (local only) ->', key)

def disk(sat, band):
    """the newest full disk at ZOOM (2^ZOOM x 2^ZOOM tiles), as the palette index array, and its time"""
    ts = json.loads(get(B + 'json/%s/full_disk/%s/latest_times.json' % (sat, band)))['timestamps_int']
    for t in ts[:4]:   # the newest can still be filling in
        t = str(t); n = 2 ** ZOOM; rows = []
        try:
            for r in range(n):
                row = [np.asarray(Image.open(io.BytesIO(get(B + 'imagery/%s/%s/%s/%s---full_disk/%s/%s/%02d/%03d_%03d.png' % (t[:4], t[4:6], t[6:8], sat, band, t, ZOOM, r, c), tries=2)))) for c in range(n)]
                rows.append(np.hstack(row))
            return np.vstack(rows), t
        except Exception as e: print('  ', sat, t, 'incomplete:', str(e)[:60])
    raise RuntimeError('no complete disk for ' + sat)

def geo_to_scan(lat, lon, lon0):
    """GOES-R / geostationary forward projection: latitude, longitude (deg) -> scan angles x, y (rad), visible mask, cos zenith"""
    la = np.radians(lat); dl = np.radians(lon - lon0)
    pc = np.arctan(RPOL * RPOL / (REQ * REQ) * np.tan(la)); rc = RPOL / np.sqrt(1 - E2 * np.cos(pc) ** 2)
    sx = H - rc * np.cos(pc) * np.cos(dl); sy = -rc * np.cos(pc) * np.sin(dl); sz = rc * np.sin(pc)
    vis = H * (H - sx) > sy * sy + REQ * REQ / (RPOL * RPOL) * sz * sz
    x = np.arcsin(-sy / np.sqrt(sx * sx + sy * sy + sz * sz)); y = np.arctan(sz / sx)
    # cos of the satellite zenith angle at the ground point: the angle between the local vertical and the line to the satellite
    gx, gy, gz = rc * np.cos(pc) * np.cos(dl), rc * np.cos(pc) * np.sin(dl), rc * np.sin(pc)
    vx, vy, vz = H - gx, -gy, -gz; nv = np.sqrt(vx * vx + vy * vy + vz * vz); ng = np.sqrt(gx * gx + gy * gy + gz * gz)
    cz = (gx * vx + gy * vy + gz * vz) / (ng * nv)
    return x, y, vis, cz

def bake():
    lats = 90 - (np.arange(HH) + 0.5) * 180 / HH; lons = -180 + (np.arange(W) + 0.5) * 360 / W
    LO, LA = np.meshgrid(lons, lats)
    acc = np.zeros((HH, W)); wsum = np.zeros((HH, W)); czmax = np.zeros((HH, W)); times = {}
    for sat, lon0, band in SATS:
        try: a, t = disk(sat, band)
        except Exception as e: print('skip', sat, e); continue
        times[sat] = t; n = a.shape[0]
        # the disk's own size in the picture: its widest row (the equator) spans 2 * asin(REQ / H) of scan angle
        m = a > 0; cols = np.where(m.any(0))[0]; rws = np.where(m.any(1))[0]
        cx, cy = (cols[0] + cols[-1]) / 2.0, (rws[0] + rws[-1]) / 2.0; rpx = (cols[-1] - cols[0]) / 2.0
        k = math.asin(REQ / H) / rpx   # radians per pixel
        x, y, vis, cz = geo_to_scan(LA, LO, lon0)
        col = np.round(cx + x / k).astype(int); row = np.round(cy - y / k).astype(int)
        ok = vis & (col >= 0) & (col < n) & (row >= 0) & (row < n) & (cz > 0.08)
        v = np.zeros((HH, W)); v[ok] = a[row[ok], col[ok]]; ok &= v > 0
        w = np.where(ok, (cz - 0.08) ** 2, 0.0)
        acc += w * v; wsum += w; czmax = np.maximum(czmax, np.where(ok, cz, 0.0))
        print('%-14s %s  disk r=%.0f px  covers %.0f%% of the grid' % (sat, t, rpx, 100 * ok.mean()), flush=True)
    img = np.where(wsum > 0, np.clip(np.round(acc / np.maximum(wsum, 1e-9)), 1, 255), 0).astype(np.uint8)
    seen = img[img > 0]; lo, hi = (int(np.percentile(seen, 2)), int(np.percentile(seen, 99.5))) if seen.size else (0, 255)
    edge = np.clip((czmax - 0.08) / 0.14, 0, 1); edge = edge * edge * (3 - 2 * edge)   # alpha: fades out over the last few degrees of the satellites' view, not a blocky cutoff
    alpha = np.where(img > 0, np.maximum(1, np.round(edge * 255)), 0).astype(np.uint8)
    Image.fromarray(np.dstack([img, alpha]), 'LA').save(os.path.join(OUT, 'wv.png'), optimize=True)
    J = {'made': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'times': times, 'w': W, 'h': HH, 'lat0': 90, 'lon0': -180, 'd': 360 / W, 'lo': lo, 'hi': hi,
         'channel': '7.3 um water vapor (GOES/Himawari band 10, Meteosat SEVIRI 7.35 um)', 'src': 'NOAA GOES-19/18, JMA Himawari, EUMETSAT Meteosat via CIRA SLIDER'}
    json.dump(J, open(os.path.join(OUT, 'wv.json'), 'w'))
    put(os.path.join(OUT, 'wv.png'), 'rivers/wv.png', 'image/png', 'public, max-age=900')
    put(os.path.join(OUT, 'wv.json'), 'rivers/wv.json', 'application/json', 'public, max-age=300')
    print('wv done', J['made'], 'stretch', lo, hi, 'coverage %.0f%%' % (100 * (img > 0).mean()))

if __name__ == '__main__': bake()
