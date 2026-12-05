#!/usr/bin/env python3
"""THE TRENCHES (2026-12-04, user: "what can we do for the mariana trench in the ocean" -> "do all"): the world's deep trenches for
WATER > OCEAN's TRENCHES chip -> cdn ocean/trenches_v1.json.

For each named trench (a hand list: name, a box, the plates):
  o     its outline: where the sea floor is DEEPER THAN 6,500 M (21,300 ft). The hadal zone proper starts at 6,000 m, but at 6,000 the
        outline floods the broad basin floors of the northwest Pacific (looked at both, 2026-12-04); at 6,500 it is the trenches.
  deep  the deepest cell of the grid inside it (lat, lon, metres). A GRID VALUE, a few hundred metres shy of the surveyed deeps
        (the grid is ~1.2 km cells): the page says "in the world grid" and gives the surveyed figure separately where one is sure.
  ax    the trench's bearing at the deep (principal axis of the outline within 150 km)
  prof  a cross-section through the deep, at right angles to the trench, 200 km each side, a depth every 2 km

Grid: AWS Terrain Tiles (terrarium, z7, ~1.2 km at the equator; GEBCO / ETOPO1 in the ocean; public). For the Mariana Trench the
deep and the cross-section come from NOAA NCEI's multibeam bathymetry mosaic (3 arc-seconds, ~90 m, ships' sonar, public domain)
wherever it has soundings, the grid elsewhere.

Run: python3 _oceanbake/trenches_bake.py WORK   -> WORK/trenches_v1.json
     rclone copyto WORK/trenches_v1.json r2:bluishvoid-bg/ocean/trenches_v1.json --s3-no-check-bucket
"""
import concurrent.futures as cf, datetime as dt, io, json, math, os, sys, urllib.request
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
import cv2

UA = {'User-Agent': 'bluishvoid-bake/1.0 (ocean)'}
Z = 7; N = 2 ** Z; T = 256; THR = -6500
# key, name, box (S, W, N, E; W > E crosses the date line), the deep's name, what goes under what
TR = [
 ('mariana', 'MARIANA TRENCH', (10.4, 139.6, 24.9, 148.6), 'CHALLENGER DEEP', 'the Pacific plate sinks under the Mariana plate'),
 ('tonga', 'TONGA TRENCH', (-26.0, -177.5, -14.0, -171.0), 'HORIZON DEEP', 'the Pacific plate sinks under the Tonga plate'),
 ('kermadec', 'KERMADEC TRENCH', (-38.0, -180.0, -26.0, -174.5), '', 'the Pacific plate sinks under the Kermadec plate'),
 ('philippine', 'PHILIPPINE TRENCH', (3.5, 125.3, 15.5, 128.2), 'EMDEN DEEP', 'the Philippine Sea plate sinks under the Philippines'),
 ('izu', 'IZU-OGASAWARA TRENCH', (25.0, 140.8, 35.0, 144.6), '', 'the Pacific plate sinks under the Philippine Sea plate'),
 ('japan', 'JAPAN TRENCH', (35.0, 141.5, 41.0, 145.6), '', 'the Pacific plate sinks under northern Japan'),
 ('kuril', 'KURIL-KAMCHATKA TRENCH', (41.0, 145.0, 55.5, 165.0), '', 'the Pacific plate sinks under the Kuril Islands and Kamchatka'),
 ('aleutian', 'ALEUTIAN TRENCH', (48.0, 163.0, 57.0, -145.0), '', 'the Pacific plate sinks under Alaska and the Aleutian Islands'),
 ('puertorico', 'PUERTO RICO TRENCH', (18.4, -69.5, 20.6, -62.5), 'MILWAUKEE DEEP', 'the North American plate slides and sinks under the Caribbean plate'),
 ('sandwich', 'SOUTH SANDWICH TRENCH', (-61.5, -30.5, -54.0, -22.5), 'METEOR DEEP', 'the South American plate sinks under the South Sandwich plate'),
 ('atacama', 'PERU-CHILE TRENCH', (-35.0, -77.0, -5.0, -70.0), 'RICHARDS DEEP', 'the Nazca plate sinks under South America'),
 ('java', 'JAVA TRENCH', (-13.5, 104.0, -6.0, 121.5), '', 'the Australian plate sinks under Java and Sumatra'),
 ('newbritain', 'NEW BRITAIN TRENCH', (-8.6, 147.5, -4.5, 156.6), '', 'the Solomon Sea plate sinks under New Britain and Bougainville'),
 ('sancristobal', 'SAN CRISTOBAL TRENCH', (-12.6, 158.8, -9.4, 165.0), '', 'the Australian plate sinks under the Solomon Islands'),
 ('newhebrides', 'NEW HEBRIDES TRENCH', (-24.5, 165.2, -11.4, 173.2), '', 'the Australian plate sinks under Vanuatu'),
 ('yap', 'YAP TRENCH', (7.0, 137.2, 10.39, 139.5), '', 'the Caroline plate meets the Philippine Sea plate'),
 ('palau', 'PALAU TRENCH', (6.2, 133.9, 8.7, 135.7), '', 'the Caroline plate meets the Philippine Sea plate'),
 ('ryukyu', 'RYUKYU TRENCH', (22.3, 125.8, 30.0, 132.0), '', 'the Philippine Sea plate sinks under the Ryukyu Islands'),
]

def my(lat): return (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2
def lat_of(yf): return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * yf))))

def tile(work, x, y):
    p = os.path.join(work, 'tt7', '%d_%d.png' % (x, y))
    if not os.path.exists(p):
        for k in range(5):
            try:
                b = urllib.request.urlopen(urllib.request.Request('https://s3.amazonaws.com/elevation-tiles-prod/terrarium/%d/%d/%d.png' % (Z, x, y), headers=UA), timeout=60).read()
                open(p, 'wb').write(b); break
            except Exception as e: err = e
        else: raise err
    a = np.array(Image.open(p).convert('RGB')).astype(np.float32)
    return a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768

class Grid:
    """the terrarium mosaic for a lon/lat box (padded), unwrapped across the date line"""
    def __init__(self, work, S, W, Nn, E, pad=2.6):
        if E < W: E += 360
        self.x0 = math.floor((W - pad + 180) / 360 * N); x1 = math.floor((E + pad + 180) / 360 * N)
        self.y0 = max(0, math.floor(my(Nn + pad) * N)); y1 = min(N - 1, math.floor(my(S - pad) * N))
        nx, ny = x1 - self.x0 + 1, y1 - self.y0 + 1
        self.a = np.zeros((ny * T, nx * T), np.float32)
        jobs = [(i, j) for i in range(nx) for j in range(ny)]
        with cf.ThreadPoolExecutor(16) as ex:
            for (i, j), t in zip(jobs, ex.map(lambda q: tile(work, (self.x0 + q[0]) % N, self.y0 + q[1]), jobs)): self.a[j * T:(j + 1) * T, i * T:(i + 1) * T] = t
    def rc(self, lat, lon0):   # lon0 unwrapped (may exceed 180)
        return my(lat) * N * T - self.y0 * T - .5, (lon0 + 180) / 360 * N * T - self.x0 * T - .5
    def ll(self, r, c):
        return lat_of((r + .5 + self.y0 * T) / (N * T)), (c + .5 + self.x0 * T) / (N * T) * 360 - 180
    def at(self, lat, lon0):
        r, c = self.rc(lat, lon0); return ndi.map_coordinates(self.a, [[r], [c]], order=1, mode='nearest')[0]

def wrap(lo): return (lo + 540) % 360 - 180
def step(lat, lon, brg, km):
    R = 6371.0; d = km / R; b = math.radians(brg); la = math.radians(lat); lo = math.radians(lon)
    la2 = math.asin(math.sin(la) * math.cos(d) + math.cos(la) * math.sin(d) * math.cos(b))
    lo2 = lo + math.atan2(math.sin(b) * math.sin(d) * math.cos(la), math.cos(d) - math.sin(la) * math.sin(la2))
    return math.degrees(la2), math.degrees(lo2)

MB = 'https://gis.ngdc.noaa.gov/arcgis/rest/services/multibeam_mosaic/ImageServer/exportImage'
def multibeam(work, S, W, Nn, E, res=1 / 600):
    """NOAA's multibeam mosaic over a box (6 arc-seconds here, asked in strips), NaN where no ship has sounded"""
    p = os.path.join(work, 'mb_%g_%g_%g_%g.npy' % (S, W, Nn, E))
    if os.path.exists(p): return np.load(p)
    w = int(round((E - W) / res)); h = int(round((Nn - S) / res)); out = np.full((h, w), np.nan, np.float32); sh = 1800
    for r0 in range(0, h, sh):
        r1 = min(h, r0 + sh); n1 = Nn - r0 * res; s1 = Nn - r1 * res
        for c0 in range(0, w, 3600):
            c1 = min(w, c0 + 3600); w1 = W + c0 * res; e1 = W + c1 * res
            u = MB + '?bbox=%f,%f,%f,%f&bboxSR=4326&imageSR=4326&size=%d,%d&format=tiff&pixelType=F32&interpolation=RSP_BilinearInterpolation&f=image' % (w1, s1, e1, n1, c1 - c0, r1 - r0)
            for k in range(5):
                try: b = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=180).read(); a = np.array(Image.open(io.BytesIO(b))).astype(np.float32); break
                except Exception as e: err = e
            else: raise err
            a[(a >= 0) | (a < -11500)] = np.nan; out[r0:r1, c0:c1] = a
    np.save(p, out); return out

def main():
    work = sys.argv[1]; os.makedirs(os.path.join(work, 'tt7'), exist_ok=True); OUT = []
    for k, name, (S, W, Nn, E), dname, plates in TR:
        G = Grid(work, S, W, Nn, E); E2 = E + 360 if E < W else E
        r0, c0 = G.rc(Nn, W); r1, c1 = G.rc(S, E2); r0, c0, r1, c1 = int(max(0, r0)), int(max(0, c0)), int(r1), int(c1)
        box = np.zeros(G.a.shape, bool); box[r0:r1, c0:c1] = True
        L, n = ndi.label((G.a < THR) & box)
        if not n: print(k, 'NOTHING below', THR); continue
        idx = np.arange(1, n + 1); mn = ndi.minimum(G.a, L, idx); sz = ndi.sum(box, L, idx)
        keep = [i + 1 for i in range(n) if sz[i] >= 40 or mn[i] < -7500]          # the trench's pieces; specks dropped
        M = np.isin(L, keep)
        M = ndi.binary_closing(M, iterations=1) | M
        dr, dc = np.unravel_index(np.where(M, G.a, 0).argmin(), G.a.shape); dla, dlo = G.ll(dr, dc); dm = float(G.a[dr, dc]); dsrc = 'grid'
        # outline rings (outer only), lightly simplified, in lon/lat (lon unwrapped then wrapped)
        cs, _ = cv2.findContours(M.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE); rings = []
        for c in cs:
            if cv2.contourArea(c) < 25: continue
            c = cv2.approxPolyDP(c, 0.8, True)[:, 0, :]
            if len(c) < 4: continue
            rings.append([[round(wrap(G.ll(p[1], p[0])[1]), 3), round(G.ll(p[1], p[0])[0], 3)] for p in c])
        # the trench's bearing at the deep: principal axis of the outline's cells within ~150 km
        rr, cc = np.nonzero(M); kmpx = 40075.0 * math.cos(math.radians(dla)) / (N * T)
        near = np.hypot(rr - dr, cc - dc) * kmpx < 150
        X = np.stack([cc[near] - dc, -(rr[near] - dr)], 1).astype(float); ev, evec = np.linalg.eigh(np.cov(X.T)); v = evec[:, ev.argmax()]
        ax = (math.degrees(math.atan2(v[0], v[1])) + 360) % 180
        if k == 'japan':   # v2: the Japan and Izu-Ogasawara outlines are one trough cut by the box edge at 35 N, and the deepest cell sat on that cut;
            # the Japan Trench's own deep is the deepest cell north of 36 N
            Mj = M.copy(); rj, _ = G.rc(36.0, W); Mj[int(rj):, :] = False
            if Mj.any(): dr, dc = np.unravel_index(np.where(Mj, G.a, 0).argmin(), G.a.shape); dla, dlo = G.ll(dr, dc); dm = float(G.a[dr, dc])
        mbg = None; cov = None
        if k not in ('mariana', 'aleutian'):
            # v2 (2026-12-04, "give the other seventeen real numbers"): NOAA's multibeam mosaic over the trench's box at 15 arc-seconds. If ships
            # have sounded at least 60% of the outline, the deep is looked for in the sonar (3 x 3 median), then re-read at 3 arc-seconds
            # (5 x 5 median) in the half degree round it, as the Mariana Trench's is; otherwise the world grid's cell stands.
            try:
                r15 = 1 / 240.0; m15 = multibeam(work, S, W, Nn, E, r15); f15 = np.isfinite(m15)
                rr0, cc0 = np.nonzero(M); la_o = np.array([G.ll(a, b)[0] for a, b in zip(rr0[::7], cc0[::7])]); lo_o = np.array([wrap(G.ll(a, b)[1]) for a, b in zip(rr0[::7], cc0[::7])])
                ii = np.clip(((Nn - la_o) / r15).astype(int), 0, m15.shape[0] - 1); jj = np.clip(((lo_o - W) / r15).astype(int), 0, m15.shape[1] - 1); cov = float(f15[ii, jj].mean())
                if cov >= 0.6:
                    md = ndi.median_filter(np.where(f15, m15, 0), size=3); om = np.zeros(m15.shape, bool); om[ii, jj] = True; om = ndi.binary_dilation(om, iterations=12) & f15
                    if k == 'japan': om[int((Nn - 36.0) / r15):, :] = False
                    i0 = np.unravel_index(np.where(om, md, 0).argmin(), md.shape); la0, lo0 = Nn - (i0[0] + .5) * r15, W + (i0[1] + .5) * r15
                    mS, mW, mN, mE = round(la0 - .25, 2), round(lo0 - .25, 2), round(la0 + .25, 2), round(lo0 + .25, 2); res = 1 / 1200.0
                    hi = multibeam(work, mS, mW, mN, mE, res); fh = np.isfinite(hi); hi = ndi.median_filter(np.where(fh, hi, 0), size=5); hi[~fh] = np.nan
                    if fh.mean() > 0.5:
                        i = np.unravel_index(np.nanargmin(hi), hi.shape); sla, slo, sm = mN - (i[0] + .5) * res, mW + (i[1] + .5) * res, float(hi[i])
                        # THE SONAR MUST AGREE WITH THE WORLD GRID (first run, 2026-12-04: Tonga came out at -10,820 m on Horizon Deep, where the surveys
                        # put it, but the Puerto Rico Trench at -9,365 m, a patch of bad soundings ~1,000 m too deep that the medians do not remove,
                        # and Izu-Ogasawara 550 km from the grid's deep). Kept only within 300 m and 60 km of the grid's own deepest cell.
                        far = math.hypot((sla - dla) * 111.0, (slo - wrap(dlo)) * 111.0 * math.cos(math.radians(dla)))
                        if abs(sm - dm) > 300 or far > 60: raise ValueError('sonar deep %.0f m, %.0f km from the grid deep %.0f m: not used' % (sm, far, dm))
                        dla, dlo, dm, dsrc = sla, slo, sm, 'multibeam'
                        mbg = np.where(f15, md, np.nan); mS, mW, mN, mE, res = S, W, Nn, E, r15      # the cross-section reads the 15" sonar where it has soundings
            except Exception as ex: print('  sonar skipped for', k, ex)
        if k == 'mariana':
            mS, mW, mN, mE = 10.6, 141.0, 12.6, 145.5; mbg = multibeam(work, mS, mW, mN, mE); res = 1 / 600
            # single bad pings read up to 180 m too deep (the raw minimum was -11,096 m, 80 km west of Challenger Deep): a 5 x 5 median
            # (~900 m) removes them and lands on the eastern pool at -10,919 m, where the surveys put it
            fin = np.isfinite(mbg); mbg = ndi.median_filter(np.where(fin, mbg, 0), size=5); mbg[~fin] = np.nan
            i = np.unravel_index(np.nanargmin(mbg), mbg.shape); dla, dlo, dm, dsrc = mN - (i[0] + .5) * res, mW + (i[1] + .5) * res, float(mbg[i]), 'multibeam'
        km = list(range(-200, 201, 2)); prof = []; src = []
        for d in km:
            la, lo = step(dla, dlo, ax + 90, d); z = None
            if mbg is not None and mS < la < mN and mW < lo < mE:
                q = ndi.map_coordinates(np.nan_to_num(mbg, nan=1e6), [[(mN - la) / res - .5], [(lo - mW) / res - .5]], order=1, mode='nearest')[0]
                if q < 0: z = float(q)
            src.append(1 if z is not None else 0)
            if z is None: z = float(G.at(la, lo if lo >= W - 3 else lo + 360))
            prof.append(int(round(z)))
        ea, eo = step(dla, dlo, ax + 90, 200); wa, wo = step(dla, dlo, ax + 90, -200)
        o = dict(k=k, n=name, pl=plates, deep=dict(n=dname, la=round(dla, 4), lo=round(wrap(dlo), 4), m=int(round(dm)), src=dsrc), ax=round(ax), o=rings,
                 prof=dict(km0=-200, step=2, m=prof, brg=round((ax + 90) % 360), a=[round(wa, 2), round(wrap(wo), 2)], b=[round(ea, 2), round(wrap(eo), 2)]))
        if mbg is not None: o['prof']['mb'] = src
        if cov is not None: o['cov'] = round(cov, 2)
        OUT.append(o)
        print('%-13s deep %6d m (%s) at %.2f, %.2f  axis %3d  rings %d  sonar cover %s' % (k, dm, dsrc, dla, wrap(dlo), ax, len(rings), cov if cov is None else round(cov, 2)), flush=True)
    doc = dict(v=2, made=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), thr=THR, T=OUT,
               src='AWS Terrain Tiles (GEBCO / ETOPO1 ocean), z7; Mariana deep and cross-section: NOAA NCEI multibeam bathymetry mosaic')
    p = os.path.join(work, 'trenches_v2.json'); json.dump(doc, open(p, 'w'), separators=(',', ':')); print(p, os.path.getsize(p), 'bytes')

if __name__ == '__main__':
    main()
