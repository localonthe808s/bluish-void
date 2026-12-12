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
EYE = 10.0                      # the eye, meters above the ground there (a rooftop / the bridge deck)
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
        best, bd = -9.0, 0.0; d = 3000.0; s, c = math.sin(math.radians(az)), math.cos(math.radians(az))
        while d <= 50000.0:
            la = V[0] + d * c / KN; lo = V[1] + d * s / KM; z = elev(la, lo)
            if z is not None:
                a = math.degrees(math.atan2(z - ve - EYE - d * d / (2 * R_EARTH) * (1 - REFR), d))
                if a > best: best, bd = a, d
            d += 40.0 if d < 12000 else 80.0
        rid.append([round(az, 2), round(best, 4), round(bd)]); az += 0.05
    json.dump({'v': V, 'ridge': rid}, open(os.path.join(DATA, 'ridge.json'), 'w'), separators=(',', ':'))
    print('prep: %d buildings and parts (%d outlines left to their parts), ridge %d bearings, eye at %.0f m' % (len(out), skipped, len(rid), ve + EYE))

if '--fetch' in sys.argv: fetch(); prep()
elif '--prep' in sys.argv: prep()
BD = json.load(open(os.path.join(DATA, 'buildings.json'))); RD = json.load(open(os.path.join(DATA, 'ridge.json')))
VE = BD['ve'] + EYE

# ================= THE SILHOUETTES =================
KEYS = ['j', '0', '1', '2']                       # back to front: the hills, the far towers (South Park, Figueroa), mid (Bunker Hill), near (the Civic Center, the Arts District)
profs = {k: [-99.0] * N for k in KEYS}            # per column, the top in units above the horizon line
def put(d, x0, x1, f):
    p = profs[d]; i0, i1 = max(0, int(round((x0 - XL) / STEP))), min(N - 1, int(round((x1 - XL) / STEP)))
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
    'Wilshire Grand': ('GS', 's'), 'U.S. Bank Tower': ('GR', 'v'), 'Aon Center': ('D', 'g'), 'Two California Plaza': ('GK', 's'), 'One California Plaza': ('GK', 's'),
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

facs = {k: [] for k in KEYS}; roofs = {k: [] for k in KEYS}; tips = []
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
        roofs[d].append(([(x0, lo_ - 1.2), (x0, lo_), (sx, hi_), (x1, lo_), (x1, lo_ - 1.2)], 'GS')); top_box = lo_
    else:
        put(d, x0, x1, lambda x, top=top: top); top_box = top
    lk = look(r, la0, lo0) if la0 is not None else None
    mt, st = lk if lk else mix(r)
    if roof in ('pyramidal', 'pyramid', 'hipped') and top - top_box > 0.3:
        roofs[d].append(([(x0, top_box), ((x0 + x1) / 2, top), (x1, top_box)], 'MB' if mt == 'TC' else ('CU' if mt in GLASS else mt)))
    if x1 - x0 >= 0.3 and top_box - max(bot, -4) >= 0.8: facs[d].append((x0, x1, top_box, max(bot, -4), st, mt))
    if h >= 190: tips.append(((x0 + x1) / 2, top, h))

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
    if d in '012':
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
    for x, t, h in tips: out.append('<circle cx="%s" cy="%s" r="0.14" fill="none"/>' % (f(x + shift), f(BASE - t - 0.25)))
    return ''.join(out)
def panel(shift): return (path('j', shift) + path('0', shift) + facades('0', shift) + path('1', shift) + facades('1', shift) + path('2', shift) + facades('2', shift) + extras(shift))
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
    print('wrote', name, '(point GH_LANDSCAPES[\'city-la\'].src at it)')
print('L %d KB, tallest %.1f units, x of: Wilshire Grand %.1f, U.S. Bank %.1f, City Hall %.1f, Mt Lee %.1f' % (len(L) // 1024, max(max(profs[k]) for k in '012'),
      X(bearing_dist(34.0500, -118.2600)[0]), X(bearing_dist(34.0511, -118.2544)[0]), X(bearing_dist(34.0537, -118.2428)[0]), X(bearing_dist(34.1347, -118.3214)[0])))
