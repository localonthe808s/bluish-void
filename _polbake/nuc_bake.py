#!/usr/bin/env python3
"""NUCLEAR on LAND > POLLUTION (user 2026-12-13: "is there nuclear test sites we could add to pollution?" -> "do 1 2 3").

One small file, pol/nuc_v1.json (the page's PLD module, sets nt and ns):

  t  every nuclear explosion 1945-1998 from SIPRI's list (Bergkvist & Ferm 2000, "Nuclear Explosions 1945-1998", as published
     by data-is-plural: github.com/data-is-plural/nuclear-explosions), plus North Korea's six tests at Punggye-ri (2006-2017),
     whose yields are seismic ESTIMATES with wide ranges (marked as such on the card).
     row: [lat, lon, yyyymmdd, country, site, yield_lo_kt, yield_hi_kt, purpose, name, type, est]
  s  the US Department of Energy's Office of Legacy Management sites (its public site pins: gems.lm.doe.gov Site_Features/11),
     the places the bomb was made, milled or tested that are now in cleanup or long-term care, plus the Santa Susana Field
     Laboratory (its 1959 reactor accident; cleanup run by DOE and California, so not on LM's list).
     row: [lat, lon, name, program, transfer_year, url]

The test list is history and the site list changes a few times a year: run by hand.
    python3 _polbake/nuc_bake.py OUTDIR            then rclone OUTDIR/nuc_v1.json to r2:bluishvoid-bg/pol/
(Fallout by county, item 2 of the request, waits on Philippe et al.'s county data on Dryad, doi:10.5061/dryad.cvdncjtkc,
 still unpublished on 2026-12-13; NCI's 1997 county tables are not downloadable.)
"""
import sys, os, csv, io, json, re, urllib.request

UA = {'User-Agent': 'Mozilla/5.0 (bluishvoid nuclear bake)'}
def get(u): return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=120).read()

SIPRI = 'https://raw.githubusercontent.com/data-is-plural/nuclear-explosions/master/data/sipri-report-explosions.csv'
SIPRI_ALT = 'https://raw.githubusercontent.com/rfordatascience/tidytuesday/master/data/2019/2019-08-20/nuclear_explosions.csv'
LM = 'https://gems.lm.doe.gov/arcgis/rest/services/Site_Features/MapServer/11/query?where=1%3D1&outFields=*&returnGeometry=true&outSR=4326&f=json'
# North Korea, Punggye-ri (41.28 N, 129.08 E): yields from seismic estimates, which differ widely between agencies
NK = [('20061009', 0.5, 2, 'FIRST TEST'), ('20090525', 2, 5.4, 'SECOND TEST'), ('20130212', 6, 16, 'THIRD TEST'),
      ('20160106', 7, 16, 'FOURTH TEST'), ('20160909', 10, 25, 'FIFTH TEST'), ('20170903', 70, 280, 'SIXTH TEST')]
# DOWNWIND (user 2026-12-13: "fallout shouldnt be dots, make a radius or county drawing like weather uses"): the areas the Radiation Exposure
# Compensation Act names as downwind of the Nevada tests (and Trinity), as the Justice Department lists them after Public Law 119-21 (July 4, 2025):
# all of Idaho, New Mexico and Utah; in Arizona Apache, Coconino, Gila, Mohave, Navajo, Yavapai; in Nevada Eureka, Lander, Lincoln, Nye, White Pine,
# and Clark County townships 13-16 S, ranges 63-71 E (drawn as an approximate block). Shapes: US Census counties via us-atlas (public domain).
ATLAS = 'https://cdn.jsdelivr.net/npm/us-atlas@3/counties-10m.json'
DW_STATES = {'16': 'Idaho', '35': 'New Mexico', '49': 'Utah'}
DW_COUNTIES = {'04001': 'Apache County, AZ', '04005': 'Coconino County, AZ', '04007': 'Gila County, AZ', '04015': 'Mohave County, AZ', '04017': 'Navajo County, AZ', '04025': 'Yavapai County, AZ',
               '32011': 'Eureka County, NV', '32015': 'Lander County, NV', '32017': 'Lincoln County, NV', '32023': 'Nye County, NV', '32033': 'White Pine County, NV'}
# Mount Diablo meridian survey: T13S-T16S lie 72-96 miles south of the base line (37.8817 N), R63E-R71E 372-426 miles east of the meridian (121.9131 W)
CLARK_BLOCK = [[36.84, -115.22], [36.84, -114.24], [36.49, -114.24], [36.49, -115.22]]

def topo_rings(j, geom):
    tr = j['transform']; sx, sy = tr['scale']; tx, ty = tr['translate']; A = j['arcs']; cache = {}
    def arc(i):
        if i in cache: return cache[i]
        a = A[i if i >= 0 else ~i]; x = y = 0; pts = []
        for dx, dy in a: x += dx; y += dy; pts.append((round(y * sy + ty, 4), round(x * sx + tx, 4)))
        if i < 0: pts = pts[::-1]
        cache[i] = pts; return pts
    def ring(ids):
        out = []
        for i in ids: seg = arc(i); out.extend(seg if not out else seg[1:])
        return out
    polys = geom['arcs'] if geom['type'] == 'MultiPolygon' else [geom['arcs']]
    return [ring(p[0]) for p in polys]   # outer rings (holes do not matter at this scale)

def simplify(pts, tol=0.01):
    if len(pts) < 4: return pts
    def rdp(a, b):
        (ya, xa), (yb, xb) = pts[a], pts[b]; dx, dy = xb - xa, yb - ya; L = (dx * dx + dy * dy) ** .5 or 1e-12; best, bi = 0, -1
        for i in range(a + 1, b):
            y, x = pts[i]; d = abs(dy * x - dx * y + xb * ya - yb * xa) / L
            if d > best: best, bi = d, i
        return rdp(a, bi)[:-1] + rdp(bi, b) if best > tol else [pts[a], pts[b]]
    if pts[0] == pts[-1]:   # a closed ring: its ends coincide, so split it at the point farthest from them
        y0, x0 = pts[0]; far = max(range(len(pts)), key=lambda i: (pts[i][0] - y0) ** 2 + (pts[i][1] - x0) ** 2)
        return rdp(0, far)[:-1] + rdp(far, len(pts) - 1)
    return rdp(0, len(pts) - 1)

def downwind():
    j = json.loads(get(ATLAS)); D = []
    for g in j['objects']['states']['geometries']:
        if g['id'] in DW_STATES: D.append([DW_STATES[g['id']], 'S', [[list(p) for p in simplify(r, 0.02)] for r in topo_rings(j, g)]])
    for g in j['objects']['counties']['geometries']:
        if g['id'] in DW_COUNTIES: D.append([DW_COUNTIES[g['id']], 'C', [[list(p) for p in simplify(r)] for r in topo_rings(j, g)]])
    D.append(['Part of Clark County, NV (townships 13\u201316, ranges 63\u201371)', 'P', [CLARK_BLOCK]])
    return D

SSFL = [34.2318, -118.7027, 'Santa Susana Field Laboratory, CA', 'SSFL', 0, 'https://www.energy.gov/em/etec']

def num(v):
    try: return round(float(v), 3)
    except Exception: return 0.0

def main(out):
    try: raw = get(SIPRI).decode('utf-8', 'replace'); src = 'data-is-plural'
    except Exception: raw = get(SIPRI_ALT).decode('utf-8', 'replace'); src = 'tidytuesday copy'
    R = list(csv.DictReader(io.StringIO(raw)))
    k = lambda r, *names: next((r[n] for n in names if n in r and r[n] not in (None, '')), '')
    T = []; nloc = [0]
    for r in R:
        la, lo = num(k(r, 'latitude')), num(k(r, 'longitude'))
        if not (la or lo): nloc[0] += 1; continue   # 24 Soviet peaceful explosions have no location in the list
        nm = k(r, 'name').strip(); nm = '' if nm.upper() in ('NA', 'N/A', '') else nm
        T.append([la, lo, int(k(r, 'date_long', 'date') or 0), k(r, 'country').strip(), k(r, 'region').strip(), num(k(r, 'yield_lower', 'yield_1')), num(k(r, 'yield_upper', 'yield_u')),   # (data-is-plural names them yield_1 / yield_u)
                  k(r, 'purpose').strip(), nm, k(r, 'type').strip(), 0])
    FIX = {'TRINITY': (33.6773, -106.4754), 'LITTLEBOY': (34.3955, 132.4536), 'FATMAN': (32.7737, 129.8633)}   # SIPRI's points are coarse; these three are known to the meter
    for r in T:
        if r[8] in FIX and r[2] in (19450716, 19450805, 19450809): r[0], r[1] = FIX[r[8]]
    for d, lo_, hi_, nm in NK: T.append([41.28, 129.08, int(d), 'NKOREA', 'PUNGGYE-RI', lo_, hi_, 'WR', nm, 'TUNNEL', 1])
    T.sort(key=lambda r: r[6])   # small first, so the big ones paint on top
    j = json.loads(get(LM)); S = []
    for f in j['features']:
        a = f['attributes']; m = re.search(r'href="([^"]+)"', a.get('factSheet') or '') or re.search(r'href="([^"]+)"', a.get('webPage') or '')
        if not a.get('regulatoryDriver') or a['regulatoryDriver'] == 'State Water Quality Standards' or 'Records Focused' in (a.get('name') or ''): continue   # (a records program pinned at LM's Grand Junction office is not a place: user 2026-12-14)   # calibration pads and a geothermal plant: not nuclear contamination
        S.append([round(a['latitude'], 5), round(a['longitude'], 5), a['name'], a.get('regulatoryDriver') or '', a.get('transferYear') or 0, m.group(1) if m else 'https://www.energy.gov/lm/office-legacy-management'])
    S.append(SSFL)
    os.makedirs(out, exist_ok=True); p = os.path.join(out, 'nuc_v1.json')
    W = downwind()
    json.dump({'t': T, 's': S, 'w': W, 'src': src, 'n': len(T), 'noloc': nloc[0]}, open(p, 'w'), separators=(',', ':'))
    print('wrote', p, len(T), 'tests,', len(S), 'sites,', len(W), 'downwind areas,', os.path.getsize(p) // 1024, 'KB')

if __name__ == '__main__': main(sys.argv[1] if len(sys.argv) > 1 else 'out')
