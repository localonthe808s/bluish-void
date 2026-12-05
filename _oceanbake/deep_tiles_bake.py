#!/usr/bin/env python3
"""THE TRENCH FLOOR FROM SONAR, AS TILES (2026-12-04, user: "do all" -> let the globe zoom into the trench): the ocean globe's own
detail tiles stop at z8 (~600 m a pixel; the world sea floor is a ~450 m grid). Over the southern Mariana Trench, NOAA NCEI's
multibeam bathymetry mosaic has ships' soundings every 3 arc-seconds (~90 m): this bakes them as z9-z11 tiles in the world
pyramid's own look, so the globe can go on in to Challenger Deep and Sirena Deep.

  box    141.0-147.5 E, 10.4-13.2 N (all sea)
  DEM    the mosaic at 3", a 5 x 5 median over it (single bad pings read up to 180 m deep); where no ship has sounded, the world
         grid (AWS Terrain Tiles z9), blended over ~1.5 km so the join is not a step
  look   _reliefbake's: the depth tint (bake_world.ramp) under the sea-floor hillshade (render_sea.shade), flattened into ONE
         opaque tile. The world tint stops darkening at 4,000 m; here the floor goes on darkening from 6,000 m to 11,000 m so the
         pools read, faded out toward the box's edge so the tiles meet the world's without a line.
  out    OUT/{9,10,11}/{x}/{y}.webp + OUT/cover.json (the tile keys, for the client)

Run: python3 _oceanbake/deep_tiles_bake.py WORK OUT
     rclone copy OUT r2:bluishvoid-bg/ocean/deep/v1 --s3-no-check-bucket --transfers 16
"""
import json, math, os, sys
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', '_reliefbake'))
import trenches_bake as TB

W, S, E, N = 141.0, 10.4, 147.5, 13.2
RES = 1 / 1200.0
STOPS = [(0, (42, 92, 134)), (2, (36, 82, 124)), (5, (31, 72, 112)), (10, (27, 63, 102)), (20, (24, 55, 92)),
         (50, (21, 48, 83)), (100, (20, 44, 78)), (200, (19, 41, 74)), (1000, (17, 37, 68)), (4000, (14, 31, 60))]   # _reliefbake/bake_world.py
def ramp(d):
    ds = np.array([s[0] for s in STOPS], float); cs = np.array([s[1] for s in STOPS], float)
    ld = np.log1p(np.clip(d, 0, 6000)); lds = np.log1p(ds)
    return np.stack([np.interp(ld, lds, cs[:, c]) for c in range(3)], -1)

def shade(Z, ground_m, z):
    """render_sea.shade's lights and alphas, on a DEM that is all sea"""
    gy, gx = np.gradient(Z.astype(np.float64), ground_m)
    # render_sea's x2.2 was set for the smooth ~450 m world grid; sonar walls are far steeper, and at x2.2 every slope went to full
    # black or full pale (looked at z11, 2026-12-04): x1.5 at z10, x1.0 at z11
    ex = {9: 2.2, 10: 1.5, 11: 1.0}[z]; gx = gx * ex; gy = gy * ex
    slope = np.arctan(np.hypot(gx, gy)); aspect = np.arctan2(-gx, gy); alt = math.radians(45); hs = 0.0
    for az, w in ((315, .5), (270, .2), (360, .2), (225, .1)):
        a = math.radians(az); hs = hs + w * (math.sin(alt) * np.cos(slope) + math.cos(alt) * np.sin(slope) * np.cos(a - aspect))
    d = hs - math.sin(alt); depth = -Z
    lit = np.clip(d / 0.16, 0, 1) ** 0.85; dark = np.clip(-d / 0.30, 0, 1) ** 0.8
    a_lit = 0.40 * lit; a_dark = np.clip(0.72 * dark + np.clip((depth - 3000) / 3000, 0, 1) * 0.18, 0, 0.78)
    white = a_lit > a_dark; alpha = np.where(white, a_lit, a_dark)
    rgb = np.where(white[..., None], np.array([150, 190, 235], np.float32), np.array([2, 6, 18], np.float32))
    return rgb, alpha

def main():
    work, out = sys.argv[1], sys.argv[2]; os.makedirs(os.path.join(work, 'tt7'), exist_ok=True)
    mb = TB.multibeam(work, S, W, N, E, RES); fin = np.isfinite(mb); print('multibeam', mb.shape, 'sounded %.1f%%' % (100 * fin.mean()), flush=True)
    med = ndi.median_filter(np.where(fin, mb, 0), size=5)
    # the world grid under the gaps: terrarium z9 over the box, sampled onto the 3" lattice
    TB.Z, TB.N = 9, 2 ** 9; os.makedirs(os.path.join(work, 'tt9'), exist_ok=True)
    _tile = TB.tile
    def tile9(work_, x, y, _p=os.path.join(work, 'tt9')):
        p = os.path.join(_p, '%d_%d.png' % (x, y))
        if not os.path.exists(p):
            import urllib.request
            open(p, 'wb').write(urllib.request.urlopen(urllib.request.Request('https://s3.amazonaws.com/elevation-tiles-prod/terrarium/9/%d/%d.png' % (x, y), headers=TB.UA), timeout=60).read())
        a = np.array(Image.open(p).convert('RGB')).astype(np.float32); return a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768
    TB.tile = tile9; G = TB.Grid(work, S, W, N, E, pad=0.4); TB.tile = _tile
    h, w = mb.shape; lat = N - (np.arange(h) + .5) * RES; lon = W + (np.arange(w) + .5) * RES
    rr = np.array([G.rc(la, W)[0] for la in lat]); cc = np.array([G.rc(N, lo)[1] for lo in lon])
    world = ndi.map_coordinates(G.a, np.meshgrid(rr, cc, indexing='ij'), order=1, mode='nearest').astype(np.float32)
    wgt = np.clip(ndi.distance_transform_edt(fin) / 16.0, 0, 1)               # 0 in the gaps, 1 from 16 cells (~1.5 km) inside the soundings
    dem = np.minimum(world * (1 - wgt) + np.where(fin, med, world) * wgt, -1.0)
    print('dem min %.0f m' % dem.min(), flush=True)
    # how far inside the box (degrees), for fading the extra darkening
    keys = []
    for z in (9, 10, 11):
        n = 2 ** z; x0 = int((W + 180) / 360 * n); x1 = int((E + 180) / 360 * n - 1e-9); y0 = int(TB.my(N) * n); y1 = int(TB.my(S) * n - 1e-9); P = 6
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                px = (np.arange(-P, 256 + P) + .5) / 256.0
                lo = (x + px) / n * 360 - 180; la = np.array([TB.lat_of((y + q) / n) for q in px])
                if lo[P] < W or lo[-P - 1] > E or la[P] > N or la[-P - 1] < S: continue          # only tiles wholly inside the box
                r = (N - la) / RES - .5; c = (lo - W) / RES - .5
                Zt = ndi.map_coordinates(dem, np.meshgrid(r, c, indexing='ij'), order=1, mode='nearest')
                if z < 11: Zt = ndi.gaussian_filter(Zt, 0.6)
                ground = 40075016.686 / (n * 256) * math.cos(math.radians(la[len(la) // 2]))
                rgb, al = shade(Zt, ground, z); sl = slice(P, -P); Zc = Zt[sl, sl]; rgb = rgb[sl, sl]; al = al[sl, sl][..., None]
                LA, LO = np.meshgrid(la[sl], lo[sl], indexing='ij'); edge = np.clip(np.minimum.reduce([LO - W, E - LO, LA - S, N - LA]) / 0.35, 0, 1)
                deepen = 1 - 0.38 * np.clip((-Zc - 6000) / 5000, 0, 1) * edge
                im = (ramp(-Zc) * deepen[..., None]) * (1 - al) + rgb * al
                if z >= 10:   # depth lines below 6,000 m: every 500 m faint, and 10,800 m (35,400 ft) white -- it closes round the pools
                    import cv2
                    for lev, a2 in [(L, .16) for L in range(-10500, -6000, 500)] + [(-10800, .8)]:
                        cs, _ = cv2.findContours((Zt < lev).astype(np.uint8), cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE); ov = np.zeros(Zt.shape, np.uint8); cv2.drawContours(ov, cs, -1, 255, 1, cv2.LINE_AA)
                        ov[:2, :] = 0; ov[-2:, :] = 0; ov[:, :2] = 0; ov[:, -2:] = 0                 # the padded block's own border is not a contour
                        k = (ov[sl, sl] / 255.0 * a2 * edge)[..., None]; im = im * (1 - k) + np.array([235, 245, 255]) * k
                p = os.path.join(out, str(z), str(x), '%d.webp' % y); os.makedirs(os.path.dirname(p), exist_ok=True)
                Image.fromarray(np.clip(im, 0, 255).astype(np.uint8)).save(p, 'WEBP', quality=80, method=4); keys.append('%d/%d/%d' % (z, x, y))
        print('z%d done, %d tiles so far' % (z, len(keys)), flush=True)
    json.dump(dict(v=1, box=[W, S, E, N], zmin=9, zmax=11, tiles=keys), open(os.path.join(out, 'cover.json'), 'w'), separators=(',', ':'))

if __name__ == '__main__':
    main()
