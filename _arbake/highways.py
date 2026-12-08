"""THE SKY'S WATER HIGHWAYS (user 2026-12-07, "do 1"): from PIKART (CC BY-NC 4.0), every atmospheric river 1980-2025.
Per 2-degree cell: how often a river is over it (share of days, from the daily footprints) and which way rivers travel through it
(the mean step of every river's centre, 6 h apart, as km/day east and north). Written as one opaque PNG for the globe:
  R = frequency, 0..255 over 0..FMAX share of days
  G, B = mean motion east / north, 128 +- 127 over +-VMAX km/day
plus highways.json (the scales, years, river count, and the busiest crossings)."""
import glob, json, math, os, numpy as np
from PIL import Image
S = os.path.dirname(os.path.abspath(__file__))
FILES = sorted(glob.glob(os.path.join(S, 'pik', '*.npz')))
NX, NY = 180, 91                 # the footprints at 2 deg: 180 columns from 180W, 91 rows (order checked below)
FMAX, VMAX = 0.30, 1500.0
freq = np.zeros((NY, NX)); days = 0
su = np.zeros((NY, NX)); sv = np.zeros((NY, NX)); n = np.zeros((NY, NX)); rivers = 0; years = []
for fn in FILES:
    z = np.load(fn); years.append(int(os.path.basename(fn)[:4]))
    freq += z['freq']; days += int(z['ndays'])
    c = z['centroid']; T, K, _ = c.shape
    for k in range(K):
        la = c[:, k, 0]; lo = c[:, k, 1]; ok = np.isfinite(la) & np.isfinite(lo)
        if ok.sum() < 2: continue
        rivers += 1; idx = np.where(ok)[0]
        for a, b in zip(idx[:-1], idx[1:]):
            if b - a != 1: continue
            dlo = ((lo[b] - lo[a] + 540) % 360) - 180; dla = la[b] - la[a]; mla = (la[a] + la[b]) / 2; mlo = ((lo[a] + dlo / 2 + 540) % 360) - 180
            if abs(mla) > 89: continue
            u = dlo * 111.32 * math.cos(math.radians(mla)) * 4; v = dla * 110.57 * 4     # km a day (4 steps)
            j = int(round((90 - mla) / 2)); i = int(math.floor((mlo + 180) / 2)) % NX
            su[j, i] += u; sv[j, i] += v; n[j, i] += 1
F = (freq / days)[::-1]   # PIKART's latitude runs 90S -> 90N (checked: latitude[0] = -90); flip so row 0 = 90N like the motion grid
print('years', years[0], '-', years[-1], len(years), 'rivers', rivers, 'freq max %.3f' % F.max())
U = np.where(n > 0, su / np.maximum(n, 1), 0); V = np.where(n > 0, sv / np.maximum(n, 1), 0)
img = np.zeros((NY, NX, 3), np.uint8)
img[..., 0] = np.clip(np.round(F / FMAX * 255), 0, 255)
img[..., 1] = np.clip(np.round(128 + U / VMAX * 127), 1, 255); img[..., 2] = np.clip(np.round(128 + V / VMAX * 127), 1, 255)
out = '/Users/vvvaa/bluish-void/rivers'; os.makedirs(out, exist_ok=True)
Image.fromarray(img, 'RGB').save(os.path.join(out, 'highways.png'), optimize=True)
json.dump({'years': [years[0], years[-1]], 'nyears': len(years), 'rivers': rivers, 'fmax': FMAX, 'vmax': VMAX, 'w': NX, 'h': NY, 'lat0': 90, 'lon0': -180, 'd': 2,
           'src': 'PIKART v1.1 (ERA5), Vallejo-Bernal, Braun et al., Potsdam Institute for Climate Impact Research, CC BY-NC 4.0'},
          open(os.path.join(out, 'highways.json'), 'w'))
print('busiest cells:', [(round(90 - j * 2), round(-180 + i * 2 + 1), round(float(F[j, i]), 3)) for j, i in zip(*np.unravel_index(np.argsort(F.ravel())[::-1][:6], F.shape))])
