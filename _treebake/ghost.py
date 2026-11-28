#!/usr/bin/env python3
"""GHOST FORESTS (user 2026-11-28: "could we map ghost forests?" -> "go for it"). Yeung et al. 2025, Nature Sustainability
(doi 10.1038/s41893-025-01691-w), data on Zenodo 10.5281/zenodo.16380867, CC BY 4.0: standing dead trees counted one by one in
sub-metre NAIP air photos (2018-2022 by state), SC to NH, coastal forest below 50 m and within 10 km of the coast, summed to
100 m squares (EPSG:5070, float32, NaN outside forest). Two files: the density (dead trees per hectare, 0-650) and the hotspot
mask (1 = a statistically significant cluster).
Cut to web-mercator palette PNGs z10 (about a 100 m square a pixel) down to z4. Palette index = trees per hectare capped at 120
(1-120), +125 inside a hotspot (126-245): a tap reads both back from the pixel's color. Under LO trees a hectare is clear.
    python3 ghost.py DENSITY_TIF HOTSPOT_TIF OUT"""
import math, os, sys
import numpy as np, rasterio
from rasterio.warp import reproject
from rasterio.transform import from_origin
from rasterio.enums import Resampling
from PIL import Image
Z = 10; BL = 8; LO = 3; CAP = 120; HOT = 125
W0, S0, E0, N0 = -82.0, 31.8, -69.5, 43.8
R = 6378137.0
def ramp(i):   # MUST match the page's FLS.hC: t = sqrt of the density over the cap
    hot = i > HOT; d = i - HOT if hot else i; t = min(1.0, math.sqrt(d / CAP))
    if hot: return (255, round(170 - 120 * t), round(60 - 30 * t))        # amber -> red-orange: the clusters
    return (round(225 + 30 * t), round(228 + 27 * t), round(215 + 40 * t))   # bone -> white: scattered snags
def palette():
    pal = np.zeros((256, 3), np.int32); seen = set()
    for i in list(range(LO, CAP + 1)) + list(range(HOT + LO, HOT + CAP + 1)):
        c = ramp(i)
        while c in seen: c = (c[0], c[1], (c[2] + 1) % 256)   # every index its own color
        pal[i] = c; seen.add(c)
    return pal
def alpha(i):
    hot = i > HOT; d = i - HOT if hot else i
    if d < LO or d > CAP: return 0
    t = min(1.0, math.sqrt(d / CAP)); return int(round((150 if hot else 26) + (100 if hot else 124) * t))   # v2 (user 2026-11-28, "do 1"): the scattered snags dimmed so the clusters lead; the speckle made the whole coastal strip read as ghost forest
ALPHA = bytes(alpha(i) for i in range(256))
def tx(lo, z): return (lo + 180) / 360 * 2 ** z
def ty(la, z): r = math.radians(la); return (1 - math.log(math.tan(r) + 1 / math.cos(r)) / math.pi) / 2 * 2 ** z
def merc(t, z): return t / 2 ** z * 2 * math.pi * R - math.pi * R
def half(a):   # each 2x2 keeps its densest square (a cluster is a few squares wide: a mean erased it by z7); the hotspot flag rides with it
    h, w = a.shape; b = a.reshape(h // 2, 2, w // 2, 2).transpose(0, 2, 1, 3).reshape(h // 2, w // 2, 4)
    return b.max(axis=2)
def main(den, hot, out):
    pal = palette(); flat = []; [flat.extend(int(v) for v in pal[i]) for i in range(256)]
    json_pal = [[int(v) for v in pal[i]] for i in range(256)]
    def save(arr, z, x, y):
        if not arr.any(): return 0
        d = os.path.join(out, str(z), str(x)); os.makedirs(d, exist_ok=True)
        im = Image.fromarray(arr, 'P'); im.putpalette(flat); im.save(os.path.join(d, '%d.png' % y), optimize=True, transparency=ALPHA); return 1
    dd, dh = rasterio.open(den), rasterio.open(hot)
    bx0, bx1 = int(tx(W0, Z)) // BL, int(tx(E0, Z)) // BL + 1; by0, by1 = int(ty(N0, Z)) // BL, int(ty(S0, Z)) // BL + 1
    z7 = {}; n = 0; P = BL * 256
    for by in range(by0, by1):
        for bx in range(bx0, bx1):
            X0, Y0 = bx * BL, by * BL
            l, r_ = merc(X0, Z), merc(X0 + BL, Z); t, b = -merc(Y0, Z), -merc(Y0 + BL, Z)
            tr = from_origin(l, t, (r_ - l) / P, (t - b) / P)
            a = np.full((P, P), np.nan, np.float32); h = np.full((P, P), np.nan, np.float32)
            reproject(rasterio.band(dd, 1), a, src_nodata=np.nan, dst_nodata=np.nan, dst_crs='EPSG:3857', dst_transform=tr, resampling=Resampling.nearest)
            if not np.isfinite(a).any() or np.nanmax(a) < LO: continue
            reproject(rasterio.band(dh, 1), h, src_nodata=np.nan, dst_nodata=np.nan, dst_crs='EPSG:3857', dst_transform=tr, resampling=Resampling.nearest)
            d = np.where(np.isfinite(a), np.minimum(np.round(a), CAP), 0).astype(np.uint8); d[d < LO] = 0
            m = np.where((h == 1) & (d > 0), d + HOT, d).astype(np.uint8)
            lv = m
            for z in range(Z, 6, -1):
                k = 2 ** (Z - z); tt = BL // k
                for j in range(tt):
                    for i in range(tt): n += save(lv[j * 256:(j + 1) * 256, i * 256:(i + 1) * 256], z, X0 // k + i, Y0 // k + j)
                if z > 7: lv = half(lv)
            z7[(X0 // BL, Y0 // BL)] = lv
            print('block', bx, by, 'tiles', n, flush=True)
    for z in range(6, 3, -1):
        nxt = {}
        for (x, y), a in z7.items():
            k = (x // 2, y // 2); big = nxt.get(k)
            if big is None: big = nxt[k] = np.zeros((512, 512), np.uint8)
            big[(y % 2) * 256:(y % 2 + 1) * 256, (x % 2) * 256:(x % 2 + 1) * 256] = a
        z7 = {}
        for (x, y), big in nxt.items(): a = half(big); n += save(a, z, x, y); z7[(x, y)] = a
    print('done', n, flush=True)
if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], sys.argv[3])
