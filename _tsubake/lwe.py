"""Linear long-wave tsunami model (spherical, C-grid, forward-backward), terrarium bathymetry. Used to validate against DART, then for Cascadia."""
import os, io, math, json, gzip, urllib.request, numpy as np
from PIL import Image
UA = {'User-Agent': 'bluishvoid.com tsunami model'}
R = 6371000.0; g = 9.81
def get(u, fn=None):
    if fn and os.path.exists(fn): return open(fn, 'rb').read()
    os.makedirs(os.path.dirname(fn) or '.', exist_ok=True) if fn else None
    b = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=120).read()
    if fn: open(fn, 'wb').write(b)
    return b
def tile(z, x, y):
    n = 2 ** z; x %= n; b = get('https://s3.amazonaws.com/elevation-tiles-prod/terrarium/%d/%d/%d.png' % (z, x, y), 'tiles/%d_%d_%d.png' % (z, x, y))
    a = np.array(Image.open(io.BytesIO(b)).convert('RGB'), dtype=np.float64); return a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768
def bathy(lon0, lon1, lat0, lat1, d, z=5):
    """depth grid (m, + = water) on a regular lon/lat grid (lon may exceed 180)"""
    lons = np.arange(lon0, lon1 + 1e-9, d); lats = np.arange(lat0, lat1 + 1e-9, d); n = 2 ** z * 256
    X = ((lons + 180) / 360 * n); Y = ((1 - np.log(np.tan(np.radians(lats)) + 1 / np.cos(np.radians(lats))) / math.pi) / 2 * n)
    E = np.zeros((len(lats), len(lons))); cache = {}
    for j, y in enumerate(Y):
        ty, py = int(y // 256), int(y % 256)
        for i, x in enumerate(X):
            tx, px = int(x // 256), int(x % 256)
            k = (tx % (2 ** z), ty)
            if k not in cache: cache[k] = tile(z, tx, ty)
            E[j, i] = cache[k][py, px]
    return lons, lats, -E
class LWE:
    def __init__(s, lons, lats, h, hmin=10.0):
        s.lons, s.lats, s.d = lons, lats, lons[1] - lons[0]
        s.h = np.where(h > 2, np.maximum(h, hmin), 0.0); s.wet = s.h > 0
        s.ny, s.nx = h.shape; s.phi = np.radians(lats)
        s.dx = R * np.cos(s.phi)[:, None] * np.radians(s.d) * np.ones((1, s.nx)); s.dy = R * np.radians(s.d)
        hu = 0.5 * (s.h[:, 1:] + s.h[:, :-1]); hu[(s.h[:, 1:] == 0) | (s.h[:, :-1] == 0)] = 0; s.hu = hu
        hv = 0.5 * (s.h[1:, :] + s.h[:-1, :]); hv[(s.h[1:, :] == 0) | (s.h[:-1, :] == 0)] = 0; s.hv = hv
        s.cosv = np.cos(0.5 * (s.phi[1:] + s.phi[:-1]))[:, None]
        s.eta = np.zeros((s.ny, s.nx)); s.U = np.zeros((s.ny, s.nx - 1)); s.V = np.zeros((s.ny - 1, s.nx))   # volume fluxes per width
        cmax = math.sqrt(g * s.h.max()); s.dt = 0.45 * min(s.dx.min(), s.dy) / cmax
        # sponge at the open edges
        sp = np.ones((s.ny, s.nx)); w = 30
        for k in range(w): f = (k / w) ** 0.5; sp[k, :] *= f; sp[-1 - k, :] *= f; sp[:, k] *= f; sp[:, -1 - k] *= f
        s.sp = np.maximum(sp, 0.0)
    def step(s):
        dxu = 0.5 * (s.dx[:, 1:] + s.dx[:, :-1])
        s.U -= g * s.hu * (s.eta[:, 1:] - s.eta[:, :-1]) / dxu * s.dt
        s.V -= g * s.hv * (s.eta[1:, :] - s.eta[:-1, :]) / s.dy * s.dt
        div = np.zeros_like(s.eta)
        div[:, 1:-1] += (s.U[:, 1:] - s.U[:, :-1]) / s.dx[:, 1:-1]
        fv = s.V * s.cosv
        div[1:-1, :] += (fv[1:, :] - fv[:-1, :]) / s.dy / np.cos(s.phi[1:-1])[:, None]
        s.eta -= div * s.dt; s.eta[~s.wet] = 0; s.eta *= s.sp; s.U *= 0.5 * (s.sp[:, 1:] + s.sp[:, :-1]); s.V *= 0.5 * (s.sp[1:, :] + s.sp[:-1, :])
    def idx(s, lat, lon):
        lon = lon % 360 if s.lons[0] >= 0 else lon
        return int(round((lat - s.lats[0]) / s.d)), int(round((lon - s.lons[0]) / s.d))
def run(m, hours, gauges, every=60.0, rec_arrive=0.01):
    T = hours * 3600; n = int(T / m.dt) + 1; mx = np.zeros_like(m.eta); arr = np.full(m.eta.shape, np.nan)
    G = {k: [] for k in gauges}; gi = {}
    for k, (la, lo) in gauges.items():
        j, i = m.idx(la, lo); # nearest wet cell
        best = None
        for dj in range(-3, 4):
            for di in range(-3, 4):
                jj, ii = j + dj, i + di
                if 0 <= jj < m.ny and 0 <= ii < m.nx and m.wet[jj, ii] and (best is None or abs(dj) + abs(di) < best[0]): best = (abs(dj) + abs(di), jj, ii)
        gi[k] = best[1:] if best else (j, i)
    nextrec = 0.0
    for it in range(n):
        t = it * m.dt; m.step()
        a = np.abs(m.eta); np.maximum(mx, a, out=mx)
        newly = np.isnan(arr) & (a > rec_arrive); arr[newly] = t
        if t >= nextrec:
            for k, (jj, ii) in gi.items(): G[k].append((t, float(m.eta[jj, ii])))
            nextrec += every
    return mx, arr, G
