#!/usr/bin/env python3
"""DOWNTOWN LOS ANGELES FROM THE EAST (user 2026-12-11: "start a new lab and begin to upgrade LAs city skyline to resemble the quality weve done for NYC,
its time to give it a western skyline, only LA for now").

The golden hour widget's LA skyline (GH_LANDSCAPES['city-la'] in index.html), generated, the way _cloudlab/manhattan_skyline.py makes New York's. The NYC
drawing places each tower by hand along the island; this one is BUILT FROM THE MAP: every building OpenStreetMap gives a height (and every building part:
U.S. Bank Tower's stepped crown, the Wilshire Grand's spire, City Hall's pyramid) is projected in true perspective from one place in Boyle Heights, on the
bluff east of the Los Angeles River, looking west at sunset. The hills behind come from terrain heights (the Hollywood Hills, Griffith Park, the Santa
Monica Mountains), with the earth's curve. SOUTH IS ON THE LEFT, as in New York's.

    python3 _cloudlab/la_skyline.py --fetch       downloads OpenStreetMap + terrain again into la_skyline_data/raw (gitignored) and rebuilds the trimmed data
    python3 _cloudlab/la_skyline.py --prep        rebuilds the trimmed data (buildings.json, ridge.json) from raw/ (after changing the vantage)
    python3 _cloudlab/la_skyline.py --lab         writes skyline_la.lab.json at the repo root: the lab preview (shot into the real widget by the lab harness)
    python3 _cloudlab/la_skyline.py --write       uploads sky/skyline_la.<hash>.json to the CDN and points GH_LANDSCAPES['city-la'].src at it (shipping)

Output: the same markup the page already colors and lights for New York (data-depth silhouettes j/0/1/2, data-m materials from window._ghMAT, data-f window
styles, data-g glass layers, tex/ao shading, lit windows and beacons), so nothing in the page has to learn LA.
"""
import json, math, os, random, sys

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..')
DATA = os.path.join(HERE, 'la_skyline_data'); RAW = os.path.join(DATA, 'raw')

# ---- THE VIEW ----
V = (34.0420, -118.1950)        # where the picture is taken from: Boyle Heights, about two miles east of the river (lat, lon). Nearer (the bluff by the
                                # 4th Street bridge, the first try) put the Arts District's Alloy tower (2024, 35 floors) 3/4 mile off: it stood over all of Downtown
EYE = 25.0                      # the eye, meters above the ground there: a rooftop on the hill (at 10 m the houses on the rising ground to the north stood up into the view)
BBOX = (34.025, -118.285, 34.075, -118.225)   # the buildings fetched: Downtown, South Park, Bunker Hill, the Civic Center, the Arts District
BASE = 118.0                    # the horizon's y (eye level), as in NYC's drawing
XL, XR, STEP = -10.0, 220.0, 0.1
N = int(round((XR - XL) / STEP)) + 1
# bearing (degrees from north) -> how wide that stretch is drawn. Downtown's core (268-303) gets the most room; the hills to the right are wide, low shapes
# and keep their look squeezed; the panel runs from the Baldwin Hills (left, southwest) to Elysian Park (right, northwest)
ZONES = [(258.0, 266.0, 0.45), (266.0, 296.0, 1.0), (296.0, 322.0, 0.6)]
UPD = 220.0 / sum((b - a) * w for a, b, w in ZONES)       # units per degree in the core
VX = 2.2                        # heights drawn 2.2x their true angle (New York's are ~3x their width scale): the towers read
WX = 1.4                        # and every building drawn 1.4x its true width about its own middle (New York's drawing widens its towers too):
                                # without it the 2.2x height made U.S. Bank Tower's crown a needle
KM = 111320.0 * math.cos(math.radians(V[0])); KN = 110574.0
R_EARTH = 6371000.0; REFR = 0.13

def X(az):
    x = 0.0
    for a, b, w in ZONES:
        if az >= b: x += (b - a) * w * UPD
        elif az > a: x += (az - a) * w * UPD
    if az < ZONES[0][0]: x = (az - ZONES[0][0]) * ZONES[0][2] * UPD
    if az > ZONES[-1][1]: x += (az - ZONES[-1][1]) * ZONES[-1][2] * UPD
    return x
def bearing_dist(lat, lon):
    dx = (lon - V[1]) * KM; dy = (lat - V[0]) * KN
    return (math.degrees(math.atan2(dx, dy)) + 360.0) % 360.0, math.hypot(dx, dy)
def U(dz, d):                   # a height dz (m, relative to the eye) seen at d (m) -> units above the horizon line
    drop = d * d / (2 * R_EARTH) * (1 - REFR)
    return math.degrees(math.atan2(dz - drop, d)) * UPD * VX

# ================= --fetch / --prep: the trimmed data =================
def dem_sampler():
    from PIL import Image
    tiles = {}
    def elev(lat, lon, z=12):
        n = 2 ** z; x = (lon + 180) / 360 * n; la = math.radians(lat); y = (1 - math.log(math.tan(la) + 1 / math.cos(la)) / math.pi) / 2 * n
        tx, ty = int(x), int(y); k = (tx, ty)
        if k not in tiles:
            fn = os.path.join(RAW, 'dem_%d_%d_%d.png' % (z, tx, ty))
            tiles[k] = Image.open(fn).convert('RGB').load() if os.path.exists(fn) else None
        t = tiles[k]
        if t is None: return None
        r, g, b = t[min(255, int((x - tx) * 256)), min(255, int((y - ty) * 256))]; return r * 256 + g + b / 256 - 32768
    return elev
def fetch():
    import urllib.request, urllib.parse, time
    os.makedirs(RAW, exist_ok=True)
    s, w, n, e = BBOX[0], BBOX[1], BBOX[2], BBOX[3]; bb = '%s,%s,%s,%s' % (s, w, n, e)
    for name, q in (('dtla.json', '(way["building"]["height"](%s);way["building"]["building:levels"](%s);relation["building"]["height"](%s););' % (bb, bb, bb)),
                    ('parts.json', '(way["building:part"](%s);relation["building:part"](%s););' % (bb, bb))):
        wait = 30
        for i in range(6):
            try:
                req = urllib.request.Request('https://overpass-api.de/api/interpreter', data=urllib.parse.urlencode({'data': '[out:json][timeout:120];' + q + 'out tags geom;'}).encode(),
                                             headers={'User-Agent': 'bluish-skyline-lab/1.0'})
                b = urllib.request.urlopen(req, timeout=200).read(); json.loads(b); open(os.path.join(RAW, name), 'wb').write(b); print('fetched', name, len(b)); break
            except Exception as ex: print('overpass busy, retrying', i, str(ex)[:60]); time.sleep(wait); wait *= 2
    z = 12
    def tile(lat, lon):
        n_ = 2 ** z; la = math.radians(lat); return (lon + 180) / 360 * n_, (1 - math.log(math.tan(la) + 1 / math.cos(la)) / math.pi) / 2 * n_
    x0, y0 = tile(34.40, -118.80); x1, y1 = tile(33.90, -118.05)
    for x in range(int(x0), int(x1) + 1):
        for y in range(int(y0), int(y1) + 1):
            fn = os.path.join(RAW, 'dem_%d_%d_%d.png' % (z, x, y))
            if not os.path.exists(fn):
                req = urllib.request.Request('https://s3.amazonaws.com/elevation-tiles-prod/terrarium/%d/%d/%d.png' % (z, x, y), headers={'User-Agent': 'bluish-skyline-lab/1.0'})
                open(fn, 'wb').write(urllib.request.urlopen(req, timeout=60).read())
def num(v):
    try: return float(str(v).strip().split()[0].replace('m', '').replace(',', '.'))
    except Exception: return None
def rings(e):                   # a way's outline, or a relation's outer rings
    if e.get('geometry'): return [[(p['lat'], p['lon']) for p in e['geometry'] if p]]
    out = []
    for m in e.get('members', []):
        if m.get('role', 'outer') in ('outer', '') and m.get('geometry'): out.append([(p['lat'], p['lon']) for p in m['geometry'] if p])
    return out
def inside(pt, poly):
    y, x = pt; c = False; j = len(poly) - 1
    for i in range(len(poly)):
        yi, xi = poly[i]; yj, xj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi + 1e-15) + xi: c = not c
        j = i
    return c
def prep():
    elev = dem_sampler(); ve = elev(*V)
    B = json.load(open(os.path.join(RAW, 'dtla.json')))['elements']; P = json.load(open(os.path.join(RAW, 'parts.json')))['elements']
    parts = []
    for e in P:
        t = e.get('tags', {}); h = num(t.get('height'))
        if h is None and t.get('building:levels'): h = num(t['building:levels']) * 3.6
        rs = rings(e)
        if not h or not rs or not rs[0]: continue
        parts.append((e, t, h, rs))
    pc = [(sum(p[0] for p in rs[0]) / len(rs[0]), sum(p[1] for p in rs[0]) / len(rs[0])) for _, _, _, rs in parts]
    out = []; skipped = 0
    def add(t, h, rs, kind):
        ring = max(rs, key=len); la = sum(p[0] for p in ring) / len(ring); lo = sum(p[1] for p in ring) / len(ring)
        g = elev(la, lo); mh = num(t.get('min_height')) or 0.0
        if t.get('building:min_level') and not t.get('min_height'): mh = num(t['building:min_level']) * 3.6
        rec = {'n': t.get('name', ''), 'h': round(h, 1), 'mh': round(mh, 1), 'g': round(g, 1), 'k': kind}
        for a, b in (('roof:shape', 'roof'), ('roof:height', 'rh'), ('building:colour', 'col'), ('building:material', 'mat')):
            if t.get(a): rec[b] = t[a]
        if h >= 40 or kind == 'p': rec['poly'] = [[round(p[0], 6), round(p[1], 6)] for p in ring]
        else:                        # a low building: its corners are enough
            az_d = [bearing_dist(*p) for p in ring]; azs = [a for a, _ in az_d]
            rec['box'] = [round(min(azs), 3), round(max(azs), 3), round(min(d for _, d in az_d), 1)]
        out.append(rec)
    for e in B:
        t = e.get('tags', {}); h = num(t.get('height'))
        if h is None and t.get('building:levels'): h = num(t['building:levels']) * 3.6
        rs = rings(e)
        if not h or h < 5 or not rs or not rs[0]: continue
        ring = max(rs, key=len)
        if len(ring) >= 3 and any(inside(c, ring) for c in pc): skipped += 1; continue    # a building drawn by its parts: the outline is not drawn (OSM's 3-D rule)
        add(t, h, rs, 'b')
    for e, t, h, rs in parts: add(t, h, rs, 'p')
    json.dump({'v': V, 'eye': EYE, 've': round(ve, 1), 'b': out}, open(os.path.join(DATA, 'buildings.json'), 'w'), separators=(',', ':'))
    # THE HILLS: for each bearing, the highest angle any ground reaches between 3 and 50 km (the curve of the earth taken off, with refraction)
    rid = []; az = ZONES[0][0] - 4.0
    while az <= ZONES[-1][1] + 4.0:
        best, bd, n12, n15 = -9.0, 0.0, -9.0, -9.0; d = 3000.0; s, c = math.sin(math.radians(az)), math.cos(math.radians(az))
        while d <= 50000.0:
            la = V[0] + d * c / KN; lo = V[1] + d * s / KM; z = elev(la, lo)
            if z is not None:
                a = math.degrees(math.atan2(z - ve - EYE - d * d / (2 * R_EARTH) * (1 - REFR), d))
                if a > best: best, bd = a, d
                if d < 12500 and a > n12: n12 = a
                if d < 15000 and a > n15: n15 = a
            d += 40.0 if d < 12000 else 80.0
        rid.append([round(az, 2), round(best, 4), round(bd), round(n12, 4), round(n15, 4)]); az += 0.05
    # THE GROUND NEAR US (Boyle Heights, falling toward the river): elevations along each bearing, 150 m to 3 km, every 50 m
    fg = []; az = ZONES[0][0] - 4.0
    while az <= ZONES[-1][1] + 4.0:
        s, c = math.sin(math.radians(az)), math.cos(math.radians(az))
        fg.append([round(az, 2)] + [round(elev(V[0] + d * c / KN, V[1] + d * s / KM) or ve, 1) for d in range(150, 3001, 50)]); az += 0.5
    # THE HILLS, SURFACE BY SURFACE (user 2026-12-11: "improve the mountain detailing"): for each column of the picture, a ray out along its bearing; every stretch of
    # ground that rises above everything nearer is seen, and fills the angles between. Kept: those spans with their distance (for the haze) and how their slope faces
    # the afternoon light from the southwest (a hillshade: canyons and the shaded sides of spurs darker)
    LZ = (-0.62, -0.62, 0.48)                       # toward the light: southwest, about 29 degrees up
    def shade(la, lo):
        e0 = 60.0; zx = (elev(la, lo + e0 / KM) or 0) - (elev(la, lo - e0 / KM) or 0); zy = (elev(la + e0 / KN, lo) or 0) - (elev(la - e0 / KN, lo) or 0)
        nx, ny, nz = -zx / (2 * e0), -zy / (2 * e0), 1.0; n = math.sqrt(nx * nx + ny * ny + nz * nz); return (nx * LZ[0] + ny * LZ[1] + nz * LZ[2]) / n
    cols = []; x = XL
    while x <= XR + 0.01:
        lo_, hi_ = ZONES[0][0] - 6.0, ZONES[-1][1] + 6.0
        for _ in range(40):
            mid = (lo_ + hi_) / 2
            if X(mid) < x: lo_ = mid
            else: hi_ = mid
        az = (lo_ + hi_) / 2; s_, c_ = math.sin(math.radians(az)), math.cos(math.radians(az)); A = -9.0; spans = []; d = 2500.0
        while d <= 50000.0:
            la = V[0] + d * c_ / KN; lo = V[1] + d * s_ / KM; z = elev(la, lo)
            if z is not None:
                a = math.degrees(math.atan2(z - ve - EYE - d * d / (2 * R_EARTH) * (1 - REFR), d))
                if a > A:
                    cl = 0 if A < -8 else (lambda h: 0 if h > 0.80 else 1 if h > 0.6 else 2 if h > 0.38 else 3)(shade(la, lo))
                    if spans and spans[-1][3] == cl and abs(spans[-1][1] - A) < 1e-9 and d - spans[-1][4] < 400: spans[-1][1] = a; spans[-1][4] = d
                    else: spans.append([max(A, -3.0), a, d, cl, d])
                    A = a
            d += 30.0 if d < 12000 else 60.0
        cols.append([round(x, 2), [[round(p_[0], 4), round(p_[1], 4), round(p_[2]), p_[3]] for p_ in spans if p_[1] - p_[0] > 0.0015]]); x += 0.25
    json.dump({'v': V, 'ridge': rid, 'fg': fg, 'cols': cols}, open(os.path.join(DATA, 'ridge.json'), 'w'), separators=(',', ':'))
    print('prep: %d buildings and parts (%d outlines left to their parts), ridge %d bearings, eye at %.0f m' % (len(out), skipped, len(rid), ve + EYE))

if '--fetch' in sys.argv: fetch(); prep()
elif '--prep' in sys.argv: prep()
BD = json.load(open(os.path.join(DATA, 'buildings.json'))); RD = json.load(open(os.path.join(DATA, 'ridge.json')))
VE = BD['ve'] + EYE

# ================= THE SILHOUETTES =================
KEYS = ['j', '0', '1', '2', '3']                  # back to front: the hills, the far towers (South Park, Figueroa), mid (Bunker Hill), near (the Civic Center, the Arts District),
                                                  # and 3, Boyle Heights' own roofs in front of us
profs = {k: [-99.0] * N for k in KEYS}            # per column, the top in units above the horizon line
def put(d, x0, x1, f):
    p = profs[d]; i0, i1 = max(0, int(round((x0 - XL) / STEP))), min(N - 1, int(round((x1 - XL) / STEP)))
    if i0 > N - 1 or i1 < 0 or x1 < XL or x0 > XR: return
    if i1 < i0: i1 = i0                           # a mast thinner than a column still gets one
    for i in range(i0, i1 + 1):
        h = f(XL + i * STEP)
        if h > p[i]: p[i] = h
# the hills
for i in range(N):
    x = XL + i * STEP
    # invert X: bearing for this column
    lo, hi = ZONES[0][0] - 4.0, ZONES[-1][1] + 4.0
    for _ in range(40):
        mid = (lo + hi) / 2
        if X(mid) < x: lo = mid
        else: hi = mid
    az = (lo + hi) / 2; r = RD['ridge']; k = max(0, min(len(r) - 2, int((az - r[0][0]) / 0.05)))
    t = (az - r[k][0]) / 0.05; a = r[k][1] + (r[k + 1][1] - r[k][1]) * max(0.0, min(1.0, t))
    profs['j'][i] = a * UPD * VX

# ---- MATERIALS: what the named towers are made of (from photos and descriptions; each one to be checked against photos, as New York's were) ----
#   style: q glass panes edge to edge, s glass with floors as light bands, w glass in vertical stripes, d diagrid; g curtain-wall grid, v vertical piers, h strip windows, p punched
GLASS = ('G', 'GS', 'GT', 'GB', 'U', 'D', 'GK')
NAMED = {   # OSM name (start of it) -> (material, style)
    'Wilshire Grand': ('GS', 's'), 'U.S. Bank Tower': ('GR', 'v'), 'Aon Center': ('D', 'v'), 'Two California Plaza': ('GK', 's'), 'One California Plaza': ('GK', 's'),
    'Gas Company Tower': ('GT', 's'), 'Wells Fargo Tower': ('RG', 'v'), 'Wells Fargo Center': ('RG', 'v'), 'Bank of America': ('RG', 'v'), '777 Tower': ('AL', 'h'),
    'City National Tower': ('GK', 'g'), 'Phoenix Construction': ('GK', 'g'), 'Figueroa at Wilshire': ('GR', 'v'), 'Ritz-Carlton': ('GB', 's'), 'The Ritz-Carlton': ('GB', 's'),
    'Oceanwide Plaza': ('CC', 'g'), 'Metropolis': ('GS', 'q'), 'KPMG Tower': ('GR', 'v'), 'Citigroup Center': ('GR', 'v'), 'Union Bank Plaza': ('D', 'g'),
    'Ernst & Young Plaza': ('D', 'g'), 'The Beaudry': ('GS', 's'), '611 Place': ('D', 'g'), 'Olympic and Hill': ('G', 's'), 'Hope + Flower': ('GT', 's'),
    'Figueroa Eight': ('G', 'q'), 'Moxy & AC Hotels': ('GS', 'q'), '825 South Hill': ('G', 's'), 'Circa LA': ('GS', 's'), 'Manulife': ('D', 'g'), 'Arco Tower': ('GK', 'g'),
}
PLACES = [  # parts without names, by where they stand: (lat, lon, radius m, material, style)
    (34.0511, -118.2544, 45, 'GR', 'v'),     # U.S. Bank Tower's tiers
    (34.0500, -118.2599, 60, 'GS', 's'),     # the Wilshire Grand
    (34.0537, -118.2428, 70, 'TC', 'v'),     # City Hall: cream terra cotta
]
def look(r, la, lo):
    for k, v in NAMED.items():
        if r['n'].startswith(k): return v
    for pla, plo, rad, mt, st in PLACES:
        if math.hypot((la - pla) * KN, (lo - plo) * KM) < rad: return mt, st
    return None
rs = random.Random(1781)                          # El Pueblo de Los Ángeles, 1781
def mix(r):
    col = (r.get('col') or '').lower(); mat = (r.get('mat') or '').lower()
    if mat in ('glass', 'mirror'):
        if col.startswith('#') and len(col) >= 7:
            v = sum(int(col[i:i + 2], 16) for i in (1, 3, 5)) / 3
            return ('GK' if v < 90 else 'GS' if v > 190 else 'G'), rs.choice(['q', 's', 's'])
        return 'G', 's'
    q = rs.random()
    if r['h'] >= 90:                              # a downtown tower: mostly glass
        g = rs.random(); m = 'G' if g < 0.34 else 'GS' if g < 0.58 else 'GT' if g < 0.74 else 'GK' if g < 0.88 else 'D'
        if q < 0.7: return m, rs.choice(['q', 's', 's', 'w'])
        return rs.choice(['GR', 'WC', 'CC', 'PG']), rs.choice(['g', 'v', 'h'])
    # the low and mid-rise city: stucco and concrete in pale colors, old brick lofts, some glass
    if q < 0.28: return 'WC', rs.choice(['p', 'h', 'g'])
    if q < 0.48: return 'XS', rs.choice(['p', 'p', 'h'])
    if q < 0.64: return 'CC', rs.choice(['h', 'g'])
    if q < 0.80: return rs.choice(['RB', 'BB', 'BR']), 'p'
    return rs.choice(['G', 'GS']), 's'

facs = {k: [] for k in KEYS}; roofs = {k: [] for k in KEYS}; tips = []; REC = []; SAIL = []
def depth_of(d):                                  # by distance (m)
    return '0' if d >= 5600 else '1' if d >= 4900 else '2'
for r in BD['b']:
    h, g, mh = r['h'], r['g'], r['mh']
    if 'poly' in r:
        pts = [bearing_dist(la, lo) for la, lo in r['poly']]; la0 = sum(p[0] for p in r['poly']) / len(r['poly']); lo0 = sum(p[1] for p in r['poly']) / len(r['poly'])
        azs = [a for a, _ in pts]; dn = min(d for _, d in pts); dc = sum(d for _, d in pts) / len(pts); a0, a1 = min(azs), max(azs)
    else:
        a0, a1, dn = r['box']; dc = dn + 15; la0 = lo0 = None
    if a1 < ZONES[0][0] - 2 or a0 > ZONES[-1][1] + 2: continue
    x0, x1 = X(a0), X(a1); c_ = (x0 + x1) / 2; hw_ = max((x1 - x0) / 2 * WX, 0.11 if h >= 150 else 0.03); x0, x1 = c_ - hw_, c_ + hw_   # widened; a spire at least 0.22 (New York's masts)
    top = U(g + h - VE, dn); bot = U(g + mh - VE, dn); d = depth_of(dc)
    if top < -6: continue                         # sunk out of sight below the bluff's edge
    roof = r.get('roof', '')
    if roof in ('pyramidal', 'pyramid', 'hipped', 'dome', 'cone', 'onion'):
        rh = num(r.get('rh')) or min(h * 0.15, 18.0); hb = U(g + h - rh - VE, dn); c = (x0 + x1) / 2; hw = (x1 - x0) / 2
        if roof in ('dome', 'onion'): f = lambda x, c=c, hw=hw, hb=hb, top=top: hb + (top - hb) * math.sqrt(max(0.0, 1 - ((x - c) / hw) ** 2))
        else: f = lambda x, c=c, hw=hw, hb=hb, top=top: hb + (top - hb) * max(0.0, 1 - abs(x - c) / hw)
        put(d, x0, x1, f); top_box = hb
    elif la0 is not None and abs(h - 262.8) < 0.5 and math.hypot((la0 - 34.0501) * KN, (lo0 + 118.2599) * KM) < 40:
        # THE WILSHIRE GRAND'S SAIL: its roof is a glass sail rising toward the spire (to ~1,000 ft; OSM stops these parts at 262.8 m, the Aon Center's height),
        # the spire standing at its peak, a little south of the tower's middle (seen from the east: left of it)
        sx = X(bearing_dist(34.04998, -118.2597)[0]); lo_ = U(g + 285 - VE, dn); hi_ = U(g + 305 - VE, dn)
        put(d, x0, x1, lambda x, sx=sx, x0=x0, x1=x1, lo_=lo_, hi_=hi_: hi_ - (hi_ - lo_) * min(1.0, abs(x - sx) / max(1e-6, (x1 - sx) if x > sx else (sx - x0))))
        roofs[d].append(([(x0, lo_ - 1.2), (x0, lo_), (sx, hi_), (x1, lo_), (x1, lo_ - 1.2)], 'GS')); top_box = lo_; SAIL.append((d, x0, x1, sx, lo_, hi_))
    else:
        put(d, x0, x1, lambda x, top=top: top); top_box = top
    lk = look(r, la0, lo0) if la0 is not None else None
    mt, st = lk if lk else mix(r)
    if roof in ('pyramidal', 'pyramid', 'hipped') and top - top_box > 0.3:
        roofs[d].append(([(x0, top_box), ((x0 + x1) / 2, top), (x1, top_box)], 'MB' if mt == 'TC' else ('CU' if mt in GLASS else mt)))
    if x1 - x0 >= 0.3 and top_box - max(bot, -4) >= 0.8: facs[d].append((x0, x1, top_box, max(bot, -4), st, mt))
    if h >= 190: tips.append(((x0 + x1) / 2, top, h))
    if la0 is not None: REC.append((la0, lo0, x0, x1, top, top_box, d, h))


# ================= THE LANDMARKS' OWN SHAPES, THE FOREGROUND, THE HILLS' LANDMARKS (round 2, user: "improve further") =================
def az_of_x(x):
    lo, hi = ZONES[0][0] - 6.0, ZONES[-1][1] + 6.0
    for _ in range(40):
        mid = (lo + hi) / 2
        if X(mid) < x: lo = mid
        else: hi = mid
    return (lo + hi) / 2
def lm(la, lo, rad):
    """a landmark as drawn: (x0, x1, top, top of its box, depth) over every building and part standing within rad m of (la, lo)"""
    rs_ = [r for r in REC if math.hypot((r[0] - la) * KN, (r[1] - lo) * KM) < rad]
    if not rs_: return None
    t = max(rs_, key=lambda r: r[4]); return (min(r[2] for r in rs_), max(r[3] for r in rs_), t[4], t[5], t[6], t)
def ridge_at(x, col=1):
    r = RD['ridge']; az = az_of_x(x); k = max(0, min(len(r) - 2, int((az - r[0][0]) / 0.05))); return r[k][col] * UPD * VX
# ---- BOYLE HEIGHTS IN FRONT OF US: bungalows and two-story stucco blocks on the slope down toward the river. Each is projected like the towers; their roofs make the
#      ragged line just under the horizon where the city floor begins, and they fill the strip under the info card (it showed the city's stray towers through it)
FG = RD['fg']
def ground(az, d):
    k = max(0, min(len(FG) - 1, int(round((az - FG[0][0]) / 0.5)))); i = max(0, min(len(FG[k]) - 2, int((d - 150) / 50)))
    return FG[k][1 + i]
fr = random.Random(1923)                          # Boyle Heights' bungalows, mostly the 1910s and 1920s
D3 = '3'
for _ in range(2600):
    az = fr.uniform(ZONES[0][0] - 3, ZONES[-1][1] + 3); d = 650 + 1950 * fr.random() ** 1.4   # nearer than ~650 m they filled the strip under the card with loose roofs; it is plain ground now
    w = fr.uniform(9, 20); hh = fr.choice([4.5, 5, 5.5, 6, 6.5, 7.5, 9, 11]) * (1.6 if fr.random() < 0.06 else 1.0); g = ground(az, d)
    top = U(g + hh - VE, d); bot = U(g - VE, d); ang = math.degrees(w / d)
    if top < -10.5: continue                      # under the info card's lower edge (~11 units below the horizon) a house only litters the plain strip
    cap = -0.7 - 1.6 * fr.random()
    if top + U(2.0, d) > cap: dl_ = top + U(2.0, d) - cap; top -= dl_; bot -= dl_   # on the rising ground to the north the roofs would stand into the city: they are
    else: dl_ = 0.0                                                                     # kept under it (an artist's liberty), so the strip under the card stays filled
    x0 = X(az - ang / 2); x1 = X(az + ang / 2); c_ = (x0 + x1) / 2; hw_ = (x1 - x0) / 2 * WX; x0, x1 = c_ - hw_, c_ + hw_
    gable = hh <= 7.5 and fr.random() < 0.45
    if gable:
        rt = U(g + hh + fr.uniform(1.0, 1.8) - VE, d) - dl_; put(D3, x0, x1, lambda x, c_=c_, hw_=hw_, top=top, rt=rt: top + (rt - top) * max(0.0, 1 - abs(x - c_) / hw_))
        roofs[D3].append(([(x0, top), (c_, rt), (x1, top)], fr.choice(['OB', 'CU', 'OB', 'SK', 'SK', 'XS'])))   # weathered clay tile, dark composition shingle (signal red read as a field of flags)
    else: put(D3, x0, x1, lambda x, top=top: top)
    q = fr.random(); mt = 'XS' if q < 0.4 else 'WC' if q < 0.66 else 'OB' if q < 0.78 else 'BB' if q < 0.9 else 'GD' if q < 0.93 else 'TC'   # stucco in pale colors, a few painted bright
    if x1 - x0 >= 0.3 and top - bot >= 0.6: facs[D3].append((x0, x1, top, bot, 'p', mt))
# ---- PALMS: Mexican fan palms, tall and thin, in twos and threes along the streets below us (the picture of LA from its east side)
def palm(xc, base_u, top_u, lean, seed):
    pr = random.Random(seed); tw = 0.09 + pr.uniform(0, 0.03); pts_l, pts_r = [], []
    for q in range(0, 11):
        t = q / 10.0; y = base_u + (top_u - base_u) * t; x = xc + lean * t * t; w_ = tw * (1.25 - 0.45 * t)
        pts_l.append((x - w_, BASE - y)); pts_r.append((x + w_, BASE - y))
    d = poly_(pts_l + list(reversed(pts_r)))
    cx, cy = xc + lean, BASE - top_u; R_ = 0.8 + pr.uniform(0, 0.3)
    for k in range(15):                           # the fronds: a dense round head, drooping at the sides
        a = math.radians(-180 + 12.8 * k + pr.uniform(-5, 5)); ex, ey = cx + R_ * math.cos(a) * 1.15, cy + R_ * math.sin(a) * 0.7 + (0.38 if abs(math.cos(a)) > 0.55 else 0.0)
        mx, my = (cx + ex) / 2, (cy + ey) / 2 - 0.12; n_ = (-(ey - cy), ex - cx); L_ = math.hypot(*n_) or 1; n_ = (n_[0] / L_ * 0.12, n_[1] / L_ * 0.12)
        d += ' ' + poly_([(cx, cy), (mx + n_[0], my + n_[1]), (ex, ey), (mx - n_[0], my - n_[1])])
    d += ' ' + poly_([(cx - 0.16, cy), (cx - 0.12, cy + 0.42), (cx + 0.12, cy + 0.42), (cx + 0.16, cy)])   # the skirt of dead fronds under the head
    return d
def poly_(pts): return 'M' + ' L'.join('%s %s' % (f(x), f(y)) for x, y in pts) + ' Z'
PALMS = []                                         # (x, distance m, height m): framing the picture, never in front of the core's towers
for xc, d, hh in ((4.0, 760, 24), (6.2, 800, 27), (9.5, 900, 22), (31.0, 1050, 25), (33.1, 1000, 21), (118.0, 950, 26), (120.6, 1000, 23), (126.0, 1150, 27),
                  (152.0, 900, 25), (154.4, 870, 28), (157.2, 940, 22), (176.0, 1100, 24), (205.0, 780, 26), (208.3, 820, 23), (212.0, 760, 28)):
    az = az_of_x(xc); g = ground(az, d); PALMS.append((xc, U(g - VE, d), U(g + hh - VE, d), d))
f = lambda v: ('%.2f' % v).rstrip('0').rstrip('.')
def palms(shift):
    out = []
    for n, (xc, b, t, d) in enumerate(PALMS):
        dd = palm(xc + shift, b, t, (0.35 if n % 3 == 0 else -0.25 if n % 3 == 1 else 0.12), 300 + n)
        out.append('<path data-depth="g" data-sw="None" d="%s" fill="none" stroke="rgba(12,15,25,.96)" stroke-width="0.02" stroke-linecap="round" stroke-linejoin="round"/>' % dd)
    return ''.join(out)
# ---- ON THE HILLS: the Hollywood Sign on Mt Lee's south face, and Griffith Observatory on its spur of Mt Hollywood. Small, as they are from five and eight miles
def glyph(ch, x, y, w, h):
    """a block letter in the box (x, y) w x h (y down), as one path; O and D are rings (evenodd)"""
    t = w * 0.26; P = lambda pts: 'M' + ' L'.join('%s %s' % (f(x + px * w), f(y + py * h)) for px, py in pts) + 'Z'
    R = lambda a, b, c, d: P([(a, b), (c, b), (c, d), (a, d)])
    tx, ty = t / w, t / h
    # H and L as ONE outline each (user 2026-12-13: "fix the H and Ls, theyre missing white in spots"): built of overlapping bars, the word's evenodd fill (for O and D's holes)
    # cancelled the paint where the bars crossed
    if ch == 'H': return P([(0, 0), (tx, 0), (tx, 0.5 - ty / 2), (1 - tx, 0.5 - ty / 2), (1 - tx, 0), (1, 0), (1, 1), (1 - tx, 1), (1 - tx, 0.5 + ty / 2), (tx, 0.5 + ty / 2), (tx, 1), (0, 1)])
    if ch == 'L': return P([(0, 0), (tx, 0), (tx, 1 - ty), (0.92, 1 - ty), (0.92, 1), (0, 1)])
    if ch == 'Y': return P([(0, 0), (tx * 1.1, 0), (0.5, 0.5), (1 - tx * 1.1, 0), (1, 0), (0.5 + tx / 2, 0.58), (0.5 + tx / 2, 1), (0.5 - tx / 2, 1), (0.5 - tx / 2, 0.58)])
    if ch == 'W': return P([(0, 0), (tx, 0), (0.26, 0.72), (0.5 - tx / 2, 0.1), (0.5 + tx / 2, 0.1), (0.74, 0.72), (1 - tx, 0), (1, 0), (0.8, 1), (0.68, 1), (0.5, 0.42), (0.32, 1), (0.2, 1)])
    def ring(cx, rx, ry, ix, iy, half=False):
        if half:   # D: a straight back and a round front
            o = 'M%s %s L%s %s A%s %s 0 0 1 %s %s L%s %sZ' % (f(x), f(y), f(x + w * 0.45), f(y), f(w * 0.55), f(h / 2), f(x + w * 0.45), f(y + h), f(x), f(y + h))
            i_ = 'M%s %s L%s %s A%s %s 0 0 1 %s %s L%s %sZ' % (f(x + t), f(y + h * ty), f(x + w * 0.45), f(y + h * ty), f(w * 0.55 - t), f(h / 2 - h * ty), f(x + w * 0.45), f(y + h - h * ty), f(x + t), f(y + h - h * ty))
            return o + ' ' + i_
        cx_, cy_ = x + w / 2, y + h / 2
        e = lambda a, b: 'M%s %s A%s %s 0 1 0 %s %s A%s %s 0 1 0 %s %sZ' % (f(cx_ - a), f(cy_), f(a), f(b), f(cx_ + a), f(cy_), f(a), f(b), f(cx_ - a), f(cy_))
        return e(w / 2, h / 2) + ' ' + e(w / 2 - t, h / 2 - h * ty)
    if ch == 'O': return ring(0, 0, 0, 0, 0)
    if ch == 'D': return ring(0, 0, 0, 0, 0, True)
    return R(0, 0, 1, 1)
def hills_marks(shift):
    """(user 2026-12-13: "make them read better") in their own colors through the page's data-lm paint, larger than life so they read: nine separate white letters, and the
    observatory as a white building with its big middle dome and two small ones in green copper"""
    out = []; OBS.clear(); SIGN.clear(); lmk = lambda col, d: '<path data-keep="1" data-lc="%s" d="%s"/>' % (col, d)
    box_ = lambda x, y, w, h: 'M%s %sh%sv%sh-%sZ' % (f(x + shift), f(y), f(w), f(h), f(w))
    az, d = bearing_dist(34.13410, -118.32170); xs = X(az)
    hu = U(480 + 13.7 * 1.95 - VE, d) - U(480 - VE, d); yt = U(468 - VE, d); yb = yt - hu   # (2.6x read as oversized, user 2026-12-13: a quarter smaller)   # hung on the slope below the summit (at its true height, drawn this tall, its tops reached the sky)
    ws_ = hu * 0.86 * 9; SIGN[:] = [xs + ws_ / 2]   # its right end: the observatory, a degree to the right and nearer, steps clear of it (both drawn larger than life, its domes covered the LY)
    rt = min(ridge_at(xs + dx_) for dx_ in (-ws_ / 2, -ws_ / 4, 0, ws_ / 4, ws_ / 2)) - 0.15
    if yt > rt: yt = rt; yb = yt - hu              # and the letters' tops stay under the ridge (lowered, never squeezed)
    if yt > ridge_at(xs, 3) + 0.05:               # not hidden by a nearer ridge
        # THE WORD ITSELF (user 2026-12-13: "that doesnt say hollywood"): nine bars said nothing. Block letters, each about as wide as 3/4 of its height; seen from here the
        # sign is nearly edge-on and at true proportions the letters were slivers, so its face is drawn as if turned toward us
        cell = hu * 0.86; ws = cell * 9; x0 = xs - ws / 2; dd = ''.join(glyph(ch, x0 + shift + cell * i + cell * 0.1, BASE - yt, cell * 0.76, hu) for i, ch in enumerate('HOLLYWOOD'))
        out.append(lmk('248,246,238', dd).replace('<path ', '<path fill-rule="evenodd" '))
        # LIT AT NIGHT (user 2026-12-13, with a night photo: "the hollywood sign is lit at night"): floodlights at the letters' feet light them white, brightest low; a row of warm
        # lamps along the base, and their light spilling onto the brush beneath
        out.append('<path data-keep="1" data-nl="250,246,236,0.92" fill-rule="evenodd" d="%s"/>' % dd)
        for i in range(9):
            lx_ = x0 + shift + cell * i + cell * 0.48
            out.append('<ellipse data-nlg="255,214,150,0.55" cx="%s" cy="%s" rx="%s" ry="%s" fill="none"/>' % (f(lx_), f(BASE - yb + 0.04), f(cell * 0.42), f(hu * 0.16)))
        out.append('<ellipse data-nlg="255,220,170,0.22" cx="%s" cy="%s" rx="%s" ry="%s" fill="none"/>' % (f(xs + shift), f(BASE - yb + hu * 0.25), f(ws * 0.58), f(hu * 0.55)))
    az, d = bearing_dist(34.11840, -118.30040); xo = X(az); wo_ = math.degrees(60.0 / d) * ZONES[2][2] * UPD * WX * 2.2; xo = max(xo, (SIGN[0] if SIGN else -99) + 0.35 + wo_ / 2); wo = math.degrees(60.0 / d) * ZONES[2][2] * UPD * WX * 2.2; gb = U(346 - VE, d); gt = gb + (U(362 - VE, d) - gb) * 2.0   # (at 3.2x wide it read as a slab)
    if gt > ridge_at(xo, 3) + 0.05:
        # GRIFFITH OBSERVATORY FROM THE SOUTH (user 2026-12-13: "add details to this white block"): the Art Deco building as it stands. A taller central block on a drum under the
        # planetarium's big copper dome; lower wings either side, their colonnades a row of shadowed openings; at each end a tower under a small telescope dome; tall windows
        # in the central block, a cornice along every roof
        H = gt - gb; L_ = xo - wo / 2; W_ = wo; Y = lambda fr: BASE - (gb + H * fr)    # fr: a fraction of the building's height, up from its foot
        def bx(a, b, fb, ft): return box_(L_ + W_ * a, Y(ft), W_ * (b - a), Y(fb) - Y(ft))
        walls = bx(0.30, 0.70, 0, 0.92) + bx(0.08, 0.92, 0, 0.62) + bx(0.0, 0.12, 0, 0.80) + bx(0.88, 1.0, 0, 0.80) + bx(0.33, 0.67, 0.92, 1.0)   # center, wings, end towers, the drum
        out.append(lmk('238,234,224', walls))
        sh_ = ''                                       # what is in shadow: the colonnades' openings, the central windows, the line under each cornice
        for i in range(5): a = 0.135 + i * 0.033; sh_ += bx(a, a + 0.018, 0.1, 0.46)            # west colonnade
        for i in range(5): a = 0.715 + i * 0.033; sh_ += bx(a, a + 0.018, 0.1, 0.46)            # east colonnade
        for a in (0.41, 0.475, 0.54): sh_ += bx(a, a + 0.04, 0.16, 0.72)                          # the central block's tall windows
        sh_ += bx(0.30, 0.70, 0.86, 0.885) + bx(0.08, 0.30, 0.565, 0.585) + bx(0.70, 0.92, 0.565, 0.585) + bx(0.0, 0.12, 0.74, 0.76) + bx(0.88, 1.0, 0.74, 0.76)   # under the cornices
        sh_ += bx(0.03, 0.09, 0.12, 0.6) + bx(0.91, 0.97, 0.12, 0.6)                              # the towers' tall slots
        out.append(lmk('132,130,124', sh_))
        dm = ''
        for cx_, r_, hk, ft in ((0.5, 0.19, 1.25, 1.0), (0.06, 0.055, 0.9, 0.80), (0.94, 0.055, 0.9, 0.80)):   # the planetarium's dome on its drum, the two telescope domes on the towers
            x_ = L_ + W_ * cx_; rr = W_ * r_; dm += 'M%s %s A%s %s 0 0 1 %s %sZ' % (f(x_ - rr + shift), f(Y(ft) + 0.01), f(rr), f(rr * hk), f(x_ + rr + shift), f(Y(ft) + 0.01))
        out.append(lmk('112,150,128', dm))
        out.append(lmk('84,116,98', 'M%s %s A%s %s 0 0 1 %s %s L%s %sZ' % (f(xo + shift), f(Y(1.0) - W_ * 0.19 * 1.25 + 0.01), f(W_ * 0.19), f(W_ * 0.19 * 1.25), f(xo + W_ * 0.19 + shift), f(Y(1.0) + 0.01), f(xo + shift), f(Y(1.0) + 0.01))))   # the big dome's shaded half (east, away from the afternoon sun)
        # ITS FOOT IS HIDDEN (user 2026-12-13: "is it entirely flat from that view? theres not obscurities to the view of the foundation?"): seen from below and eight miles off, the
        # spur's own shoulder and its pines and brush cover the base; the walls and domes rise out of them. A rounded line of hillside and treetops in the hill's color
        tr_ = random.Random(1935); pts = []; xa, xb = L_ - 0.45, L_ + W_ + 0.45; n_ = 46
        tufts = [(L_ + W_ * u, W_ * tr_.uniform(0.05, 0.09), H * tr_.uniform(0.16, 0.34)) for u in (-0.06, 0.04, 0.17, 0.26, 0.36, 0.63, 0.74, 0.85, 0.95, 1.05)]
        for i in range(n_ + 1):
            x_ = xa + (xb - xa) * i / n_; edge = min(1.0, (x_ - xa) / 0.4, (xb - x_) / 0.4)
            hgt = H * (0.13 + 0.05 * math.sin(i * 1.7)) * max(0.0, edge) + max([th * math.exp(-((x_ - tx) / tw) ** 2) for tx, tw, th in tufts])
            pts.append((x_ + shift, BASE - (gb + hgt - H * 0.08)))
        dd = 'M%s %s L' % (f(xa + shift), f(BASE - gb + 1.2)) + ' L'.join('%s %s' % (f(px), f(py)) for px, py in pts) + ' L%s %sZ' % (f(xb + shift), f(BASE - gb + 1.2))
        out.append('<path data-depth="h2" d="%s" fill="rgba(12,15,25,.96)"/>' % dd)
        out.append('<path data-keep="1" d="%s" fill="rgba(10,14,30,0.15)"/>' % dd)   # in the hillside's shade there: in the plain hill color it showed as a paler block
        OBS.append((xo, wo, gb, gt))
    return ''.join(out)
OBS = []; SIGN = []

# ================= THE MARKUP (as New York's, so the page colors and lights it unchanged) =================
f = lambda v: ('%.2f' % v).rstrip('0').rstrip('.')
def path(d, shift):
    p = profs[d]; pts = []; last = None
    for i in range(N):
        y = round(BASE - p[i], 2) if p[i] > -98 else 210.0; x = round(XL + i * STEP + shift, 2)
        if last is None: pts.append((x, y))
        elif y != last: pts.append((x, last)); pts.append((x, y))
        last = y
    pts.append((round(XR + shift, 2), last)); bot = 210; pts = [(x, min(y, bot)) for x, y in pts]
    dd = 'M%s %s L%s %s' % (f(XL + shift), f(bot), f(XL + shift), f(pts[0][1])) + ''.join(' L%s %s' % (f(x), f(y)) for x, y in pts[1:]) + ' L%s %s Z' % (f(XR + shift), f(bot))
    pid = 'ghSk%s%s' % ('L' if shift == 0 else 'R', d)
    out = '<path id="%s" data-depth="%s" d="%s" fill="rgba(12,15,25,.96)"/>' % (pid, d, dd)
    if d in '0123':
        out += '<clipPath id="%sc"><use href="#%s"/></clipPath>' % (pid, pid)
        for kind in ('tex', 'ao'): out += '<rect data-%s="%s" clip-path="url(#%sc)" x="%s" y="70" width="%s" height="54" fill="none"/>' % (kind, d, pid, f(XL + shift), f(XR - XL))
    return out
def facades(d, shift):
    """each column of the depth belongs to the tallest facade standing on it; runs of one owner become one rectangle (New York's rule)"""
    F = facs[d]; own = [-1] * N; out = []
    for n, (x0, x1, h, b, st, mt) in enumerate(F):
        for i in range(max(0, int((x0 - XL) / STEP) + 1), min(N - 1, int((x1 - XL) / STEP)) + 1):
            if own[i] < 0 or F[own[i]][2] < h: own[i] = n
    i = 0
    while i < N:
        if own[i] < 0: i += 1; continue
        k = i
        while k + 1 < N and own[k + 1] == own[i]: k += 1
        x0, x1, h, b, st, mt = F[own[i]]; a = XL + i * STEP + 0.09; bx = XL + k * STEP + STEP - 0.09
        top = BASE - h + 0.25; ht = (h - b) - 0.25
        if bx - a >= 0.3 and ht >= 0.8 and bx > 0 and a < 220:
            out.append('<rect data-m="%s"%s x="%s" y="%s" width="%s" height="%s" fill="none"/>' % (mt, ' data-z="0"' if d == '0' else '', f(a + shift - 0.09), f(top - 0.3), f(bx - a + 0.18), f(ht + 0.42)))
            if mt in GLASS:
                gx, gy, gw, gh = a + shift - 0.09, top - 0.3, bx - a + 0.18, ht + 0.42
                out.append('<rect data-g="x" transform="translate(%s %s)" x="0" y="0" width="%s" height="%s" fill="none"/>' % (f(gx), f(gy), f(gw), f(gh)))
                out.append('<rect data-g="s" x="%s" y="%s" width="%s" height="%s" fill="none"/>' % (f(gx), f(gy), f(gw), f(gh)))
                out.append('<rect data-g="l" x="%s" y="%s" width="%s" height="%s" fill="none"/>' % (f(gx), f(gy), f(min(0.1, gw * 0.14)), f(gh)))
            out.append('<rect data-f="%s" transform="translate(%s %s)" x="%s" y="0" width="%s" height="%s" fill="none"/>' % (st, f(x0 + shift), f(top), f(a - x0), f(bx - a), f(ht)))
            if d == '3': i = k + 1; continue          # a house: its color and windows only (a parapet line and a shaded edge at this size were 2,600 x 2 invisible strips)
            if mt not in GLASS and (bx - a) >= 0.9: out.append('<rect data-g="k" x="%s" y="%s" width="%s" height="0.11" fill="none"/>' % (f(a + shift - 0.09), f(top - 0.3), f(bx - a + 0.18)))
            sw_ = max(0.12, min(0.55, (bx - a) * 0.2)); out.append('<rect data-g="r" x="%s" y="%s" width="%s" height="%s" fill="none"/>' % (f(bx + shift + 0.09 - sw_), f(top - 0.3), f(sw_), f(ht + 0.42)))
        i = k + 1
    for pts, mt in roofs[d]:
        out.append('<path data-m="%s"%s d="%s"/>' % (mt, ' data-z="0"' if d == '0' else '', 'M' + ' L'.join('%s %s' % (f(x + shift), f(BASE - hh)) for x, hh in pts) + ' Z'))
    return ''.join(out)
def extras(shift):
    """the lit windows (the page shows them after dark) and a red beacon on each tower over ~620 ft"""
    wr = random.Random(1932); out = []; tries = 0; top = [max(profs['0'][i], profs['1'][i], profs['2'][i]) for i in range(N)]
    while len(out) < 70 and tries < 8000:
        tries += 1; x = wr.uniform(0, 219); i = int((x - XL) / STEP); hu = min(top[max(0, i - 3):i + 9])
        if hu < 2.4: continue
        out.append('<rect x="%s" y="%s" width="%s" height="0.5" fill="none"/>' % (f(x + shift), f(BASE - wr.uniform(0.5, hu - 0.9)), f(wr.choice([0.45, 0.5, 0.6, 0.8]))))
    keep = []
    for x, t, h in sorted(tips, key=lambda q: -q[1]):   # one beacon a tower: its parts each reached 190 m and U.S. Bank wore eight
        if all(abs(x - k[0]) > 2.2 for k in keep): keep.append((x, t))
    for x, t in keep: out.append('<circle cx="%s" cy="%s" r="0.14" fill="none"/>' % (f(x + shift), f(BASE - t - 0.25)))
    return ''.join(out)
def lights(shift):
    """THE TOWERS' OWN NIGHT LIGHTING, as each is lit on an ordinary night (they change colors for occasions; that is not followed). Shown by the page after dark."""
    out = []; CW, WARM, BLUE = '226,236,255', '255,224,170', '110,170,255'
    def occ(d, x):
        i = max(0, min(N - 1, int(round((x - XL) / STEP)))); ks = KEYS[KEYS.index(d) + 1:] if d in KEYS else [k for k in KEYS if k != 'j']; return max([profs[k][i] for k in ks] or [-99.0])
    def seg(d, xa, ya, xb, yb, t, col, a):
        if min(ya, yb) < max(occ(d, xa), occ(d, xb)) + 0.2: return
        Ya, Yb = BASE - ya, BASE - yb; dx, dy = xb - xa, Yb - Ya; L_ = math.hypot(dx, dy) or 1; nx, ny = -dy / L_ * t / 2, dx / L_ * t / 2
        out.append('<polygon data-nl="%s,%s" points="%s" fill="none"/>' % (col, a, ' '.join('%s,%s' % (f(x + shift), f(y)) for x, y in ((xa + nx, Ya + ny), (xb + nx, Yb + ny), (xb - nx, Yb - ny), (xa - nx, Ya - ny)))))
    def band(d, xa, xb, y0, y1, col, a, x1a=None, x1b=None):
        lo_ = max(y0, occ(d, (xa + xb) / 2) + 0.2)
        if lo_ >= y1: return
        x1a = xa if x1a is None else x1a; x1b = xb if x1b is None else x1b
        out.append('<polygon data-nl="%s,%s" points="%s,%s %s,%s %s,%s %s,%s" fill="none"/>' % (col, a, f(xa + shift), f(BASE - lo_), f(x1a + shift), f(BASE - y1), f(x1b + shift), f(BASE - y1), f(xb + shift), f(BASE - lo_)))
    def glow(d, x, y, rx, ry, col, a):
        if occ(d, x) > y: return
        out.append('<ellipse data-nlg="%s,%s" cx="%s" cy="%s" rx="%s" ry="%s" fill="none"/>' % (col, a, f(x + shift), f(BASE - y), f(rx), f(ry)))
    # the Wilshire Grand: LED lines along the sail's two edges, the spire lit white to its tip
    for d, x0, x1, sx, lo_, hi_ in SAIL:
        seg(d, x0, lo_, sx, hi_, 0.1, CW, 0.9); seg(d, sx, hi_, x1, lo_, 0.1, CW, 0.9)
        w = lm(34.0500, -118.2598, 60)
        if w: seg(d, sx, hi_, sx, w[2], 0.07, CW, 0.5); glow(d, sx, hi_ - 0.4, 0.9, 1.4, CW, 0.22)
    # U.S. Bank Tower: its glass crown, the top tier, lit white
    u = lm(34.0511, -118.2544, 20)
    if u: band(u[4], u[0] + 0.1, u[1] - 0.1, u[2] - 1.1, u[2] - 0.05, CW, 0.6); glow(u[4], (u[0] + u[1]) / 2, u[2] - 0.6, 0.9, 1.2, CW, 0.22)
    # the Gas Company Tower: its crown lit blue, a gas flame
    gc = lm(34.0501, -118.2533, 25)
    if gc: band(gc[4], gc[0] + 0.1, gc[1] - 0.1, gc[2] - 0.9, gc[2] - 0.05, BLUE, 0.7); glow(gc[4], (gc[0] + gc[1]) / 2, gc[2] - 0.5, 1.0, 1.0, BLUE, 0.28)
    # City Hall: the tower floodlit warm white from its setbacks up, the pyramid brightest
    ch = lm(34.0537, -118.2428, 70)
    if ch:
        c_ = (ch[5][2] + ch[5][3]) / 2; hw_ = (ch[5][3] - ch[5][2]) / 2
        band(ch[4], c_ - hw_ * 0.8, c_ + hw_ * 0.8, ch[3] * 0.62, ch[3], WARM, 0.62)
        band(ch[4], c_ - hw_, c_ + hw_, ch[3], ch[2], WARM, 0.7, c_, c_)
        glow(ch[4], c_, ch[3], 0.9, 1.6, WARM, 0.2)
    # Griffith Observatory, floodlit warm white until late (open to 10 PM): its walls and domes a soft glow on the dark hill (the sign itself is not lit at night)
    for xo, wo, gb, gt in OBS[:1]:
        H = gt - gb; L_ = xo - wo / 2   # the walls lit piece by piece, the colonnades' openings and the windows left dark (one lit rectangle hid the building)
        for a_, b_, fb, ft in ((0.30, 0.41, 0, 0.92), (0.58, 0.70, 0, 0.92), (0.41, 0.58, 0.72, 0.92), (0.41, 0.58, 0, 0.16), (0.08, 0.30, 0.46, 0.62), (0.70, 0.92, 0.46, 0.62),
                               (0.08, 0.30, 0, 0.1), (0.70, 0.92, 0, 0.1), (0.0, 0.03, 0, 0.8), (0.09, 0.12, 0, 0.8), (0.88, 0.91, 0, 0.8), (0.97, 1.0, 0, 0.8), (0.0, 0.12, 0.6, 0.8), (0.88, 1.0, 0.6, 0.8)):
            fb = max(fb, 0.3)                          # the lit walls start above the brush and trees that hide the foot (lights draw over everything)
            if ft > fb: band('h2', L_ + wo * a_, L_ + wo * b_, gb + H * fb, gb + H * ft, WARM, 0.62)
        glow('h2', xo, gt + wo * 0.12, wo * 0.3, wo * 0.2, WARM, 0.18)
    return ''.join(out)
# ---- THE HILLS IN LAYERS: the whole range in the farthest haze, then each nearer stretch of ridges drawn over it, less hazed; then the shaded slopes and canyons from the
#      hillshade, fainter with distance; then Mt Lee's broadcast tower. (Built from ridge.json's cols: what each column of the picture sees, span by span.)
HB = [('h1', 99e9), ('h2', 20000), ('h3', 12000), ('h4', 7000)]      # (tone, nearer than)
COLS = RD['cols']; CW_ = 0.25
def hills(shift):
    out = []
    for key, cut in HB:
        prof = []
        for x, sp in COLS:
            v = max([q[1] for q in sp if q[2] < cut and q[1] > -2.5] or [-99.0]); prof.append((x, v * UPD * VX))
        K_ = (1, 2, 3, 2, 1); sm = []                 # smoothed over five columns: at 2.2x height the terrain data's small bumps stood up as needles; these hills are rounded chaparral
        for i, (x, v) in enumerate(prof):
            nb = [(prof[j][1], K_[j - i + 2]) for j in range(i - 2, i + 3) if 0 <= j < len(prof) and prof[j][1] > -50]
            sm.append((x, sum(a_ * w_ for a_, w_ in nb) / sum(w_ for _, w_ in nb) if v > -50 and nb else v))
        pts = [(x, min(210.0, round(BASE - v, 2) if v > -50 else 210.0)) for x, v in sm]   # a ridge is a line through the columns, not steps (steps read as pixels)
        pts.append((XR + 0.2, pts[-1][1]))
        d = 'M%s 210 L' % f(pts[0][0] + shift) + ' L'.join('%s %s' % (f(px + shift), f(py)) for px, py in pts) + ' L%s 210 Z' % f(XR + 0.2 + shift)
        hid = ' id="ghHk%s"' % ('L' if shift == 0 else 'R') if key == 'h1' else ''   # the whole range's outline: the shading is clipped to it
        out.append('<path%s data-depth="%s" d="%s" fill="rgba(12,15,25,.96)"/>' % (hid, key, d))
    # the shading: one path per (distance, darkness), each a set of thin column strips
    A_ = {2: 0.2, 3: 0.34}; groups = {}; W2 = CW_ * 2   # (every other column, the faintest class dropped: 636 KB a panel became ~1/4; the blur hides the coarser strips)
    for x, sp in COLS[::2]:
        for a0, a1, dist, cl in sp:
            if cl < 2 or a1 < -1.5: continue
            k = 0 if dist >= 20000 else 1 if dist >= 12000 else 2 if dist >= 7000 else 3
            y0, y1 = BASE - a1 * UPD * VX, BASE - max(a0, -1.5) * UPD * VX
            if y1 - y0 < 0.1: continue
            r1 = lambda v: ('%.1f' % v).rstrip('0').rstrip('.')   # one decimal: blurred, finer is wasted bytes
            groups.setdefault((k, cl), []).append('M%s %sh%sv%sh-%sZ' % (f(x - W2 / 2 + shift), r1(y0), f(W2), r1(max(0.1, y1 - y0)), f(W2)))
    fid = 'ghHB' + ('L' if shift == 0 else 'R')
    cid = fid + 'c'; out.append('<defs><filter id="%s" x="-0.05" y="-0.2" width="1.1" height="1.4"><feGaussianBlur stdDeviation="0.22 0.12"/></filter><clipPath id="%s"><use href="#ghHk%s"/></clipPath></defs>' % (fid, cid, 'L' if shift == 0 else 'R'))   # (blurred, the shading crept over the crests)
    for (k, cl), segs in sorted(groups.items()):
        a = A_[cl] * (0.45, 0.65, 0.85, 1.0)[k]
        out.append('<g clip-path="url(#%s)"><path data-keep="1" filter="url(#%s)" d="%s" fill="rgba(10,14,30,%.3f)"/></g>' % (cid, fid, ''.join(segs), a))
    # Mt Lee's broadcast tower, on the summit above the sign
    az, d = bearing_dist(34.13470, -118.32140); xt = X(az); yb = ridge_at(xt); ht = U(45, d) * 1.6
    out.append('<path data-depth="h2" d="M%s %s L%s %s L%s %s L%s %s Z M%s %s h%s v0.08 h-%sZ"/>' % (f(xt - 0.09 + shift), f(BASE - yb), f(xt - 0.03 + shift), f(BASE - yb - ht), f(xt + 0.03 + shift), f(BASE - yb - ht),
               f(xt + 0.09 + shift), f(BASE - yb), f(xt - 0.18 + shift), f(BASE - yb - ht * 0.55), f(0.36), f(0.36)))
    # its red aviation light at the tip, after dark (user 2026-12-13: "yes add the red light"), a soft red halo around it
    out.append('<ellipse data-nlg="255,60,50,0.35" cx="%s" cy="%s" rx="0.32" ry="0.32" fill="none"/>' % (f(xt + shift), f(BASE - yb - ht - 0.04)))
    out.append('<ellipse data-nl="255,60,50,1" cx="%s" cy="%s" rx="0.1" ry="0.1" fill="none"/>' % (f(xt + shift), f(BASE - yb - ht - 0.04)))
    return ''.join(out)
def panel(shift): return (hills(shift) + hills_marks(shift) + path('0', shift) + facades('0', shift) + path('1', shift) + facades('1', shift) + path('2', shift) + facades('2', shift)
                          + path('3', shift) + facades('3', shift) + palms(shift) + extras(shift) + lights(shift))
L, R = panel(0), panel(220)
blob = json.dumps({'L': L, 'R': R}, separators=(',', ':'))
if '--lab' in sys.argv:
    open(os.path.join(ROOT, 'skyline_la.lab.json'), 'w', encoding='utf-8').write(blob); print('lab: skyline_la.lab.json', len(blob) // 1024, 'KB')
if '--write' in sys.argv:
    import hashlib, subprocess, glob
    hx = hashlib.sha1(blob.encode()).hexdigest()[:10]; name = 'skyline_la.%s.json' % hx
    for old in glob.glob(os.path.join(ROOT, 'skyline_la.[0-9a-f]*.json')): os.remove(old)
    lp = os.path.join(ROOT, name); open(lp, 'w', encoding='utf-8').write(blob)
    if '--no-upload' not in sys.argv:
        subprocess.run(['rclone', 'copyto', lp, 'r2:bluishvoid-bg/sky/' + name, '--s3-no-check-bucket', '--header-upload', 'Content-Type: application/json',
                        '--header-upload', 'Cache-Control: public, max-age=31536000, immutable'], check=True); print('uploaded sky/' + name)
    p = os.path.join(ROOT, 'index.html'); s = open(p, encoding='utf-8').read()
    a = s.index("    'city-la': {\n"); b = s.index("\n    },", a)
    s = s[:a] + ("    'city-la': {\n      // DOWNTOWN LOS ANGELES FROM BOYLE HEIGHTS (2026-12-11): generated by _cloudlab/la_skyline.py from OpenStreetMap's building heights and parts, in true\n"
                 "      // perspective, the hills from terrain heights. Do not edit by hand: change the script and run it with --write, which uploads the drawing (L and R) to the CDN\n"
                 "      // as the file named here, fetched only for a visitor in the LA area and only once golden hour's skyline is on screen (_ghWantSkyNow).\n"
                 "      src: '" + name + "',\n      L: GH_LANDSCAPES_PENDING_L,\n      R: GH_LANDSCAPES_PENDING_R") + s[b:]
    open(p, 'w', encoding='utf-8').write(s); print('wrote', name, 'and pointed GH_LANDSCAPES[\'city-la\'].src at it')
print('L %d KB, tallest %.1f units, x of: Wilshire Grand %.1f, U.S. Bank %.1f, City Hall %.1f, Mt Lee %.1f' % (len(L) // 1024, max(max(profs[k]) for k in '012'),
      X(bearing_dist(34.0500, -118.2600)[0]), X(bearing_dist(34.0511, -118.2544)[0]), X(bearing_dist(34.0537, -118.2428)[0]), X(bearing_dist(34.1347, -118.3214)[0])))
