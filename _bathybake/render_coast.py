"""THE COAST AT CLOSE ZOOM (2026-12-28; the coastal lab, user: "is there a better way we can handle these deltas?", "so much
better", then "finish going live with ... the coastal-lab tiles (delta, marsh creeks, islands)"). render.py's bake with:
  - the water outline: OpenStreetMap's water plus USGS NHD lakes (BV_NHD); the holes OSM leaves in its marsh for the tidal creeks
    count as water unless the land there is built (parks, reserves, wetland and other nature do not count as built);
  - from z13, USGS 3DEP 1 m lidar (NAVD88) read RELATIVE to the ground round it: below it or well under mean tide = creek (water),
    above it or high in the tide = marsh, the rest inside the water outline = mudflat; hydro-flattened water (one exact height:
    marinas, ponds) is water; on the marsh only its creeks are cut, below mean high water;
  - the tide datums per coast (NOAA CO-OPS, NAVD88 m, "MTL,MHW,MHHW" in BV_TIDE): Charleston 8665530 -0.10,0.69,0.80 (default),
    Sandy Hook 8531680 -0.08,0.63,0.73, Los Angeles 9410660 0.80,1.39,1.61 (Santa Monica 9410840 0.80,1.37,1.60),
    Lewes 8557380 + Cape May 8536110 -0.13,0.55,0.68, Reedy Point 8551910 -0.04,0.78,0.87, Washington 8594900 0.05,0.47,0.54,
    Cambridge 8571892 -0.03,0.22,0.29;
  - A SURVEY THAT NEVER FLATTENED ITS WATER (2026-12-29): where under 15% of a z13 tile's mapped water is hydro-flattened
    (Bombay Hook, the Potomac) the lidar reads pools and rivers at the marsh's own height, so the map's water outline stays;
    z14-15 inherit their z13 tile's answer (OUT/_flat13);
  - one 3DEP request per 4 x 4 block of tiles (the same 1 m heights, fetched 16 at a time).
  - the tide per tile (2026-12-29): BV_TIDE_TABLE=<json of "z/x/y": [MTL, MHW, MHHW] NAVD88 m> from NOAA VDatum
    (vdatum_all_20261209; the regions VDatum moved to NAPGD2022 brought back to NAVD88 at 218 NOAA tide stations); without it
    BV_TIDE (or Charleston's) holds for the whole box, as before;
  - no usable tide (MHW - MTL under 0.30 m, no VDatum value, or South Florida's mangroves below 27N): no creeks, mud or marsh from
    the heights, only the map's water plus the water the survey flattened (the Gulf's tide is the size of the lidar's error);
  - BV_SKIP_BOXES="lon0,lat0,lon1,lat1,zmax;..." skips tiles inside boxes already baked (the page's own box test).
BV_COVER=<dir with cover.json and cover_deep.json> bakes only the tiles the site can show. Tiles that exist are skipped.

    BV_COVER=dl_cover python3 render_coast.py OUT -80.30 32.55 -79.55 33.00 11-15 3                                   # Charleston
    BV_COVER=dl_cover BV_TIDE=-0.08,0.63,0.73 python3 render_coast.py OUT -74.30 40.48 -73.55 40.92 11-15 3           # New York
    BV_COVER=dl_cover BV_TIDE=0.80,1.38,1.61 python3 render_coast.py OUT -118.95 33.55 -117.70 34.08 11-13 2          # Los Angeles
    BV_COVER=dl_cover BV_TIDE=-0.13,0.55,0.68 python3 render_coast.py OUT -75.65 38.45 -74.85 39.20 11-15 3          # lower Delaware Bay
    BV_COVER=dl_cover BV_TIDE=-0.04,0.78,0.87 python3 render_coast.py OUT -75.65 39.20 -75.10 39.75 11-15 2          # upper Delaware Bay
    BV_COVER=dl_cover BV_TIDE=0.05,0.47,0.54 python3 render_coast.py OUT -77.25 38.70 -76.90 38.95 11-15 1           # DC
    BV_COVER=dl_cover BV_TIDE=-0.03,0.22,0.29 python3 render_coast.py OUT -76.40 38.15 -75.80 38.60 11-15 2          # Chesapeake marshes
    BV_COVER=dl_cover BV_TIDE=-0.06,0.63,0.73 python3 render_coast.py OUT -79.55 32.95 -79.10 33.40 11-15 2          # Cape Romain
    BV_COVER=dl_cover BV_TIDE=-0.12,0.87,1.00 python3 render_coast.py OUT -81.10 32.05 -80.30 32.55 11-15 2          # SC Lowcountry
    BV_COVER=dl_cover BV_TIDE=-0.12,0.94,1.05 python3 render_coast.py OUT -81.60 31.45 -80.85 32.10 11-15 2          # Georgia north
    BV_COVER=dl_cover BV_TIDE=-0.20,0.76,0.87 python3 render_coast.py OUT -81.60 30.70 -80.85 31.45 11-15 2          # Georgia south
    BV_COVER=dl_cover BV_TIDE=-0.10,0.48,0.59 python3 render_coast.py OUT -74.85 38.95 -74.05 39.55 11-15 2          # NJ south
    BV_COVER=dl_cover BV_TIDE=0.01,0.33,0.41 python3 render_coast.py OUT -74.85 39.55 -74.05 39.90 11-15 2          # NJ Barnegat
    BV_COVER=dl_cover BV_TIDE=0.01,0.33,0.41 python3 render_coast.py OUT -73.55 40.58 -72.40 40.85 11-15 2          # Long Island south shore
    BV_COVER=dl_cover BV_TIDE=-0.13,1.32,1.45 python3 render_coast.py OUT -71.10 42.20 -70.75 42.85 11-15 2          # Boston and the North Shore
Live in bathy/v3c1 (index.html BV_COAST, the boxes above); an in-box tile the bake left empty got the old v3 tile copied.
    rclone copy OUT r2:bluishvoid-bg/bathy/v3c1 --include "*.webp" --s3-no-check-bucket --transfers 32 --checkers 32 --fast-list
"""
import math, os, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, mapbox_vector_tile as mvt
from PIL import Image, ImageDraw
import render as RD

N = RD.N

_NHD = {}
def nhd_tile(z, x, y):
    """USGS NHD lakes (the map's BV_NHD archive) for one tile, decoded; None if the archive has none"""
    import gzip, threading
    from pmtiles.reader import Reader
    if 'r' not in _NHD:
        U = 'https://cdn.bluishvoid.com/nhd/v2/nhd_us.pmtiles'
        def get(off, ln):
            q = urllib.request.Request(U, headers={'Range': 'bytes=%d-%d' % (off, off + ln - 1), 'Origin': 'https://bluishvoid.com', 'User-Agent': 'BluishVoid/1.0 (https://bluishvoid.com)'})
            return urllib.request.urlopen(q, timeout=60).read()
        _NHD['r'] = Reader(get)
    try: b = _NHD['r'].get(z, x, y)
    except Exception: return None
    if not b: return None
    if b[:2] == b'\x1f\x8b': b = gzip.decompress(b)
    return mvt.decode(b)

def masks(z, x, y):
    """(water, wetland holes) for this tile at N px, from the basemap MVT (z14 data overzoomed past 14)"""
    zz = min(z, 14); k = 2 ** (z - zz); px, py = x // k, y // k
    req = urllib.request.Request(RD.MVT.format(z=zz, x=px, y=py), headers={'Origin': 'https://bluishvoid.com', 'User-Agent': 'BluishVoid/1.0 (https://bluishvoid.com)'})
    try: raw = urllib.request.urlopen(req, timeout=60).read()
    except Exception: raw = b''
    W = Image.new('L', (N * k, N * k), 0); Wo = Image.new('L', (N * k, N * k), 0); Wf = Image.new('L', (N * k, N * k), 0)
    if raw:
        t = mvt.decode(raw); ext = 4096; sc = N * k / ext
        def draw(img, feats, outer_only):
            d = ImageDraw.Draw(img)
            for f in feats:
                g = f['geometry']
                if g['type'] not in ('Polygon', 'MultiPolygon'): continue
                for poly in ([g['coordinates']] if g['type'] == 'Polygon' else g['coordinates']):
                    for i, ring in enumerate(poly):
                        if outer_only and i: continue
                        pts = [(p[0] * sc, (ext - p[1]) * sc) for p in ring]
                        if len(pts) > 2: d.polygon(pts, fill=255 if i == 0 else 0)
        draw(W, t.get('water', {}).get('features', []), False)
        nt = nhd_tile(zz, px, py)                                                        # + USGS's lakes, as the map draws them
        if nt: draw(W, nt.get('water', {}).get('features', []), False)
        lu = t.get('landuse', {}).get('features', [])
        draw(Wo, [f for f in lu if f['properties'].get('kind') == 'wetland'], False)    # Wo: the marsh
        NATURE = {'nature_reserve', 'national_park', 'park', 'protected_area', 'wetland', 'forest', 'wood', 'grass', 'grassland', 'meadow',
                  'scrub', 'heath', 'beach', 'sand', 'bare_rock'}
        draw(Wf, [f for f in lu if f['properties'].get('kind') not in NATURE], False)   # Wf: built land use (a reserve over the whole bay is not)
    if k > 1:
        ox, oy = (x - px * k) * N, (y - py * k) * N
        W, Wo, Wf = (im.crop((ox, oy, ox + N, oy + N)) for im in (W, Wo, Wf))
    from scipy import ndimage as nd
    w = np.asarray(W) > 127; marsh = np.asarray(Wo) > 127; used = np.asarray(Wf) > 127
    m_px = 40075016.686 * math.cos(0) / (2 ** z * N)                  # metres a pixel at the equator; the latitude is close enough here
    m_px *= math.cos(math.radians(math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (y + .5) / 2 ** z))))))
    r = max(1, int(round(40 / m_px)))
    near = nd.binary_dilation(marsh, iterations=r)
    cand = ~w & ~used & near
    lab, n = nd.label(cand | w)
    keep = np.zeros(n + 1, bool); keep[np.unique(lab[w])] = True; keep[0] = False
    hole = cand & keep[lab]
    return w, hole, cand

STAT = {}; GAP = {}
MARSH = np.array([46, 52, 35], float)   # the marsh as the map draws it (F.wetland under the relief), sampled on screen
def water_mask_lab(z, x, y):
    w, hole, cand = masks(z, x, y)
    STAT[(z, x, y)] = int((hole & ~w).sum()); GAP[(z, x, y)] = (hole, cand)
    return w | hole

RD.water_mask = water_mask_lab
RD.MARSH = MARSH; RD.GAP = GAP
# THE DELTAS BY THE TIDE (user 2026-12-28: "is there a better way we can handle these deltas?"): inside the water outlines, where most
# ground within 60 m stands above the water, NOAA's heights split it by the local tide -- under a quarter of the way from mid-tide
# to mean high water is creek, over three quarters is marsh, between is mudflat. Lab: Charleston's levels (station 8665530, NAVD88)
from scipy.ndimage import uniform_filter as _uf
MUD = np.array([66, 60, 46], float)      # the map's sand (#8a7550), dimmed toward wet mud
DSTAT = {}
# the local tide, NAVD88 m: BV_TIDE="mid-tide,mean high,mean higher high" from the nearest NOAA station (default Charleston 8665530)
TIDE3 = tuple(float(v) for v in os.environ.get('BV_TIDE', '-0.10,0.69,0.80').split(','))
RD._uf = _uf; RD.MUD = MUD; RD.DSTAT = DSTAT; RD.TIDE = TIDE3[:2]
RD.GAP_CREEK = TIDE3[0] + .45 * (TIDE3[1] - TIDE3[0]); RD.GAP_TOP = TIDE3[2] + .5
# THE TIDE PER TILE (2026-12-29): BV_TIDE_TABLE=<tide_table.json> gives each tile its own (MTL, MHW, MHHW) from NOAA VDatum
# (build_tide_table.py; z15+ read their z14 parent); a tile with no entry has no tidal model (None). Without it, BV_TIDE everywhere.
import json
_TT = json.load(open(os.environ['BV_TIDE_TABLE'])) if os.environ.get('BV_TIDE_TABLE') else None
def TIDEAT(z, x, y):
    if _TT is None: return TIDE3
    if z > 14: x, y, z = x >> (z - 14), y >> (z - 14), 14
    t = _TT.get('%d/%d/%d' % (z, x, y))
    return tuple(t[:3]) if t else None
RD.TIDEAT = TIDEAT   # Charleston: +0.25 and +1.3, as tuned
# THE 1 M HEIGHTS (user 2026-12-28: "so much better"): NOAA's 3 m coastal model draws a delta as blobs; USGS 3DEP's 1 m lidar
# (the source of the map's lidar shading) draws its creek mesh. From z13 the delta is split on 3DEP, each pixel against the
# ground within ~25 m: cut 15 cm below it (or very low) is creek; standing 8 cm above it, or over 70% of the way from mid-tide
# to mean high water, is marsh; between is mudflat. Over 0.6 m above mean high water is no tidal ground at all: left alone.
U3 = 'https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer/exportImage'
import threading as _th, json
_CELLS = {}; _CELLS_LOCK = _th.Lock(); _CELL_ORDER = []
def _cell_raw(z, bx, by, P):
    """the tile's (N + 2P)^2 window of USGS 3DEP 1 m, cut from one exportImage of its 4 x 4 block of tiles (with the margin)"""
    import tifffile, io, time, urllib.parse
    cx, cy = bx >> 2, by >> 2; key = (z, cx, cy)
    with _CELLS_LOCK:
        ent = _CELLS.get(key)
        if ent is None: ent = _CELLS[key] = {'lock': _th.Lock(), 'h': None, 'done': False}; _CELL_ORDER.append(key)
        while len(_CELL_ORDER) > 12: _CELLS.pop(_CELL_ORDER.pop(0), None)
    with ent['lock']:
        if not ent['done']:
            b0 = RD.tile_bounds(z, cx * 4, cy * 4); b1 = RD.tile_bounds(z, cx * 4 + 3, cy * 4 + 3)
            px = (b0[2] - b0[0]) / N; b = (b0[0] - P * px, b1[1] - P * px, b1[2] + P * px, b0[3] + P * px); n = 4 * N + 2 * P
            q = dict(bbox=','.join('%.3f' % v for v in b), bboxSR=3857, imageSR=3857, size='%d,%d' % (n, n), format='tiff', pixelType='F32',
                     interpolation='RSP_BilinearInterpolation', f='image')
            for k in range(5):
                try:
                    raw = urllib.request.urlopen(urllib.request.Request(U3 + '?' + urllib.parse.urlencode(q), headers={'User-Agent': 'BluishVoid/1.0 (https://bluishvoid.com)'}), timeout=240).read()
                    a = tifffile.imread(io.BytesIO(raw)).astype(np.float32)
                    if a.shape == (n, n):
                        ent['h'] = a; f = a.astype(np.float64); fin = (f > -100) & (f < 5000); hz = np.where(fin, f, 0)
                        from scipy.ndimage import uniform_filter as _u9
                        ent['flat'] = float((((_u9(hz * hz, 9) - _u9(hz, 9) ** 2) < 0.004 ** 2) & fin).mean())   # the survey's flattened share
                    break
                except Exception as e:
                    print('3dep fail', z, cx, cy, 'cell', repr(e)[:200], flush=True)
                    if k < 4: time.sleep(2 + 4 * k)
            ent['done'] = True
    a = ent['h']
    if a is None: return None
    RD.UNFLAT[(z, bx, by)] = ent.get('flat', 1.0) < 0.05
    i0 = (by - cy * 4) * N; j0 = (bx - cx * 4) * N
    return a[i0:i0 + N + 2 * P, j0:j0 + N + 2 * P].copy()

def fetch_3dep(z, bx, by, B):
    import tifffile, io, time, urllib.parse
    from scipy import ndimage as nd
    b = RD.block_bounds(z, bx, by, B); px = (b[2] - b[0]) / (B * N); P = 48; P0 = RD.PAD   # a wide margin: neighbours judge the same ground
    b = (b[0] - P * px, b[1] - P * px, b[2] + P * px, b[3] + P * px); n = B * N + 2 * P
    h = _cell_raw(z, bx, by, P) if B == 1 else None   # ONE REQUEST PER 4 x 4 TILES (2026-12-28): USGS renders a 2144 px block about as
    if h is None: return None, None                     # fast as one 608 px tile; the tile's window is cut from it (same heights to 0.3 mm)
    if h.shape != (n, n): return None, None
    h[(h < -100) | (h > 5000)] = np.nan
    # FLATTENED WATER: 3DEP sets each water body to one exact height (hydro-flattening): its surveyors judged it water. It is left out
    # of the ground estimate and then drawn as water (a marina's surface sat at +0.4 m and read as mudflat; Jamaica Bay's drowned
    # marsh, flattened, fell between the rules and showed holes)
    from scipy.ndimage import uniform_filter as uf9
    hz = np.where(np.isfinite(h), h, 0).astype(np.float64)
    sd = np.sqrt(np.maximum(uf9(hz * hz, 9) - uf9(hz, 9) ** 2, 0))
    flatw = (sd < 0.004) & np.isfinite(h)
    if flatw.any():       # ...grown to the shore: the window straddling the bank misses the water's last pixels, at the same flat height
        from scipy.ndimage import distance_transform_edt
        dist, (iy, ix) = distance_transform_edt(~flatw, return_indices=True)
        flatw |= (dist <= 7) & np.isfinite(h) & (np.abs(h - h[iy, ix]) < 0.02)
    h[flatw] = np.nan
    mpp = px * math.cos(math.radians(RD.tile_lonlat(z, bx * B, by * B)[1]))
    hh = np.where(np.isfinite(h), h, (RD.TIDEAT(z, bx, by) or TIDE3)[0])                        # no lidar: mid-tide, the same in every tile
    m2 = hh[:n - n % 2, :n - n % 2].reshape(n // 2, 2, n // 2, 2).mean((1, 3))
    k = max(3, int(round(25 / (2 * mpp))) | 1)
    med = np.repeat(np.repeat(nd.median_filter(m2, size=k), 2, 0), 2, 1)
    if med.shape != h.shape: med = np.pad(med, ((0, n - med.shape[0]), (0, n - med.shape[1])), mode='edge')
    h[flatw] = -50.0              # flattened water: marked below any tide, so the rule calls it creek (water), after the ground estimate
    c = P - P0
    return h[c:n - c, c:n - c], med[c:n - c, c:n - c]
RD.fetch_3dep = fetch_3dep; RD.STAT3 = {}; RD.UNFLAT = {}
def SURVEYFLAT(z, x, y, share, nw):
    """the share of the mapped water its survey flattened, judged over the z13 tile (~3 mi) and shared down to z14-15, so all zooms agree"""
    d = os.path.join(OUTDIR, '_flat13'); os.makedirs(d, exist_ok=True); X, Y = x >> (z - 13), y >> (z - 13); f = os.path.join(d, '%d_%d.txt' % (X, Y))
    if z == 13:
        if nw >= 200: open(f, 'w').write('%.4f' % share)
        return share if nw >= 200 else 1.0
    try: return float(open(f).read())
    except Exception: return share if nw >= 200 else 1.0   # no z13 answer (outside its cover): the tile's own
RD.SURVEYFLAT = SURVEYFLAT; OUTDIR = '.'
# THE GAPS BY HEIGHT: a gap joined to the water and under +0.25 m (NAVD88) is creek; any gap next to the marsh at +0.25 to
# +1.3 m is marsh the map never drew; higher is a hammock or upland, left as it was
import inspect
src = inspect.getsource(RD.render_block)
rep = [("    A = fetch_dem(z, bx, by, B)\n", "    A = fetch_dem(z, bx, by, B)\n    H3, H3m = fetch_3dep(z, bx, by, B) if z >= 13 else (None, None)\n    STAT3[(z, bx, by)] = H3 is not None\n"),
       ("        a = A[PAD:-PAD, PAD:-PAD][sl]; w = W[sl]\n",
        "        a = A[PAD:-PAD, PAD:-PAD][sl]; w = W[sl]\n        gc, ga = GAP.get((z, x, y), (None, None))\n        _td = TIDEAT(z, x, y)   # this tile's tide (VDatum table, or BV_TIDE); None: no tidal model here, the map's water stays\n        _nt = _td is None or (_td[1] - _td[0]) < 0.30   # NO USABLE TIDE (2026-12-29): no VDatum model, or mean high only 0-0.3 m over mean tide (the Gulf,\n                                                         # the NC sounds): the lidar's own error (~0.1 m) is the tide, so no marsh/mud split and no creeks read from it\n        _bb = tile_lonlat(z, x, y); _lo, _la = (_bb[0] + _bb[2]) / 2, (_bb[1] + _bb[3]) / 2\n        if _la < 27.0 and _lo > -82.5: _nt = True   # SOUTH FLORIDA'S MANGROVES: the lidar cannot see through their canopy (Shark River's 0.5 m tide drew creeks in it)\n        if _nt: gc = ga = None\n        else: _gcl = _td[0] + .45 * (_td[1] - _td[0]); _gtl = _td[2] + .5\n"),
       ("        ok = w & np.isfinite(depth) & (depth > 0.05)",
        "        ok = w & np.isfinite(depth) & (depth > 0.05)\n        mr = None\n        if gc is not None:\n            ok = ok | (gc & np.isfinite(a) & (a < _gcl))\n            mr = ga & np.isfinite(a) & (a >= _gcl) & (a < _gtl) & ~ok\n        mud = None\n        if _nt and H3 is not None:   # ...but water its surveyors flattened is water, tide or not (open water the map still draws as marsh)\n            ok = ok | (H3[PAD:-PAD, PAD:-PAD][sl] <= -49)\n        if not _nt:\n            _mt, _mh = _td[0], _td[1]; T1 = _mt + .25 * (_mh - _mt); T2 = _mt + .75 * (_mh - _mt)\n            _mpp = 40075016.7 * np.cos(np.radians(tile_lonlat(z, x, y)[1])) / 2 ** z / N\n            if H3 is not None:\n                h = H3[PAD:-PAD, PAD:-PAD][sl]; hm = H3m[PAD:-PAD, PAD:-PAD][sl]; v = np.isfinite(h); wp = w & ~gc if gc is not None else w   # the true water outline; w also carries the marsh gaps joined to it\n                zoneW = wp & v & ~(np.isfinite(depth) & (depth >= 1.0)); zoneG = ((ga if ga is not None else np.zeros_like(w)) | (w & ~wp)) & ~wp & v\n                _fs = SURVEYFLAT(z, x, y, ((h <= -49) & wp).sum() / max(int(wp.sum()), 1), int(wp.sum()))   # A SURVEY THAT NEVER FLATTENED ITS WATER (2026-12-28):\n                if _fs < 0.15: zoneW = zoneW & False   # its pools and rivers read at the marsh's own height (Bombay Hook: 3% of the mapped water flat, the Potomac 0%;\n                                                       # Charleston 61%, Jamaica Bay 74%), so the lidar cannot see them and the map's water outline stays\n                zone = zoneW | zoneG\n                T2b = _mt + .7 * (_mh - _mt)\n                ck = (h < hm - .15) | (h < _mt - .6)\n                mk = ~ck & ((h >= T2b) | (h > hm + .08)) & (h < _mh + .6)\n                uk = ~ck & ~mk & (h < _mh + .6)\n                ok = (ok & ~zone) | (zoneW & ck) | (zoneG & ck & (h < _mh)); mud = zoneW & uk; m2 = zoneW & mk   # on the marsh: its creeks only, the marsh stays the map's\n                mr = m2 if mr is None else (((mr & ~zoneW) | m2) & ~ok)\n                DSTAT[(z, x, y)] = (int((zone & ck).sum()), int(mud.sum()), int(m2.sum()))\n            else:\n             dry = w & np.isfinite(a) & (depth <= 0.05)\n             flat = dry & (_uf(dry.astype(np.float32), size=max(3, int(round(60 / _mpp)))) > .5)\n             ok = ok | (flat & (a < T1))\n             mud = flat & (a >= T1) & (a < T2) & ~ok\n             mud &= (a < _mh + .6)\n             m2 = flat & (a >= T2) & (a < _mh + .6)\n             mr = m2 if mr is None else (mr | m2)\n             DSTAT[(z, x, y)] = (int((flat & (a < T1)).sum()), int(mud.sum()), int(m2.sum()))"),
       ("        if ok.sum() < 20: out[(x, y)] = (None, False); continue",
        "        if ok.sum() + (mr.sum() if mr is not None else 0) + (mud.sum() if mud is not None else 0) < 20: out[(x, y)] = (None, False); continue"),
       ("        alpha = np.where(ok, 255, 0).astype(np.uint8)",
        "        if mr is not None: rgb[mr] = MARSH\n        if mud is not None: rgb[mud] = MUD\n        alpha = np.where(ok | (mr if mr is not None else False) | (mud if mud is not None else False), 255, 0).astype(np.uint8)")]
for a0, b0 in rep:
    assert src.count(a0) == 1, a0
    src = src.replace(a0, b0)
exec(compile(src, 'render_block_lab', 'exec'), RD.__dict__)

def tiles(lon0, lat0, lon1, lat1, z):
    n = 2 ** z; X = lambda lo: int((lo + 180) / 360 * n)
    Y = lambda la: int((1 - math.log(math.tan(math.radians(la)) + 1 / math.cos(math.radians(la))) / math.pi) / 2 * n)
    return [(z, x, y) for x in range(X(lon0), X(lon1) + 1) for y in range(Y(lat1), Y(lat0) + 1)]

if __name__ == '__main__':
    out = sys.argv[1]; globals()['OUTDIR'] = out; lon0, lat0, lon1, lat1 = (float(v) for v in sys.argv[2:6]); z0, z1 = (int(v) for v in sys.argv[6].split('-'))
    workers = int(sys.argv[7]) if len(sys.argv) > 7 else 4
    todo = [t for z in range(z0, z1 + 1) for t in tiles(lon0, lat0, lon1, lat1, z)]
    todo.sort(key=lambda t: (t[0], t[1] >> 2, t[2] >> 2, t[1], t[2]))   # a block's 16 tiles together: they share one lidar request
    if os.environ.get('BV_COVER'):   # only tiles the site can show: z<=13 under cover.json's z8 cells, z14-15 under cover_deep.json's z13 cells
        import json as _j; _cv = set(_j.load(open(os.path.join(os.environ['BV_COVER'], 'cover.json')))); _cd = set(_j.load(open(os.path.join(os.environ['BV_COVER'], 'cover_deep.json'))))
        todo = [(z, x, y) for (z, x, y) in todo if (('%d/%d' % (x >> (z - 8), y >> (z - 8))) in _cv if z <= 13 else ('%d/%d' % (x >> (z - 13), y >> (z - 13))) in _cd)]
        print('cover-gated', len(todo), flush=True)
    if os.environ.get('BV_SKIP_BOXES'):   # tiles an earlier box already baked (the page's own test: the box's corner tiles' range at that zoom)
        _sb = [[float(v) for v in b.split(',')] for b in os.environ['BV_SKIP_BOXES'].split(';') if b]
        def _inbox(z, x, y):
            for b in _sb:
                if z > b[4]: continue
                x0, y0 = tiles(b[0], b[3], b[0], b[3], z)[0][1:]; x1, y1 = tiles(b[2], b[1], b[2], b[1], z)[0][1:]
                if x0 <= x <= x1 and y0 <= y <= y1: return True
            return False
        n0 = len(todo); todo = [t for t in todo if not _inbox(*t)]; print('skipped in earlier boxes', n0 - len(todo), flush=True)
    def one(t):
        z, x, y = t; p = os.path.join(out, str(z), str(x), '%d.webp' % y)
        if os.path.exists(p): return 'skip'
        for k in range(3):
            try:
                im, shelf = RD.render_block(z, x, y, 1)[(x, y)]; break
            except Exception as e:
                if k == 2: return 'err %s' % e
        if im is None: return 'empty'
        os.makedirs(os.path.dirname(p), exist_ok=True); im.save(p, 'WEBP', quality=82, method=6); return 'ok'
    with ThreadPoolExecutor(workers) as ex:
        res = list(ex.map(one, todo))
    from collections import Counter
    print(len(todo), 'tiles', dict(Counter(r.split()[0] for r in res)), 'hole px', sum(STAT.values()))
    import numpy as _n; d = _n.array(list(DSTAT.values()) or [[0,0,0]]).sum(0); print('delta px creek/mud/marsh', d.tolist())
    errs = [r for r in res if r.startswith('err')]
    if errs: print(errs[:3])
