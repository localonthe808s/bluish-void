"""LANDFORMS for THE ROCK (2026-12-01; user: "does our geology tab label things like the canada shield / niagara escarpment" ->
"add the landforms switch" -> "find more landforms to highlight" -> "look for global info too").

Named ground, worldwide, from four open sources, into one file (cdn geo/landforms_v1.json):

  USGS    Physiographic Divisions of the Conterminous U.S. (Fenneman & Johnson 1946), public domain:
          the 24 provinces (dissolved) and their named sections.   water.usgs.gov/GIS/dsdl/physio_shp.zip
  NE      Natural Earth 10m geography regions (public domain): ranges, plateaus, plains, deserts, basins, peninsulas...
          worldwide -- the Canadian Shield is here. Islands, continents and lakes are left out.
  GMBA    GMBA Mountain Inventory v2, the 300-range selection (Snethlage et al. 2022, CC BY 4.0): names + centers only.
  OSM     OpenStreetMap named escarpments (ODbL), mapped cliff by cliff: only those with 20 km or more mapped. They are
          INCOMPLETE where volunteers have not traced them (Niagara: 141 km of ~725) and the page says so.

Each region: [name, kind, minzoom, lon, lat, rings|0, src].  kind: prov sect range plat plain desert basin pen other
Each line:   [name, [[lon,lat]...] parts..., km mapped]

Run (a private venv with pyshp + shapely):  python -I _landformbake/bake.py <download dir> <out.json>
"""
import glob, json, math, re, sys
import shapefile
from shapely.geometry import shape, Point
from shapely.ops import unary_union, polylabel

D, OUT = sys.argv[1], sys.argv[2]
WORDS = [(r'\bMTS?\.', 'MOUNTAINS'), (r'\bMTNS?\.?(?=\s|$)', 'MOUNTAINS'), (r'\bPLAT\.', 'PLATEAU'), (r'\bPEN\.', 'PENINSULA'), (r'\bPÉN\.', 'PÉNINSULE'), (r'\bIS\.', 'ISLANDS'), (r'\bI\.', 'ISLAND'),
         (r'\bRA\.', 'RANGE'), (r'\bDES\.', 'DESERT'), (r'\bST\.', 'SAINT'), (r'\bC\.', 'CAPE'), (r'\bARCH\.', 'ARCHIPELAGO'), (r'\bPT\.', 'POINT'), (r'\bHTS\.', 'HEIGHTS'), (r'\bHIGHL\.', 'HIGHLANDS')]
def name(s):
    s = re.sub(r'\s+', ' ', s.strip().upper())
    for a, b in WORDS: s = re.sub(a, b, s)
    return s
def norm(s): return re.sub(r'[^A-Z]', '', name(s).replace('MOUNTAINS', '').replace('PLATEAUS', 'PLATEAU').replace('THE ', ''))

def label(g):
    big = max(g.geoms, key=lambda p: p.area) if g.geom_type == 'MultiPolygon' else g
    try: p = polylabel(big, tolerance=.05)
    except Exception: p = big.representative_point()
    return round(p.x, 2), round(p.y, 2)
def rings(g, tol, nd=2, minarea=.02):
    g = g.simplify(tol, preserve_topology=True); out = []
    for p in (g.geoms if g.geom_type == 'MultiPolygon' else [g]):
        if p.area < minarea: continue
        out.append([[round(x, nd), round(y, nd)] for x, y in p.exterior.coords])
    return out

R = []; taken = []          # taken: (norm name, lon, lat) for de-duplication
def add(n, kind, z, g, tol, src, poly=True, nd=2):
    lo, la = label(g); R.append([n, kind, z, lo, la, rings(g, tol, nd) if poly else 0, src]); taken.append((norm(n), lo, la))
def dup(n, lo, la, deg=8):
    k = norm(n); return any(t[0] == k and abs(t[1] - lo) < deg and abs(t[2] - la) < deg for t in taken)

# Fenneman's section names are adjectives on his map ("Catskill section"); written out as the ground is known
SECT = {'CATSKILL': 'CATSKILL MOUNTAINS', 'MOHAWK': 'MOHAWK VALLEY', 'KANAWHA': 'KANAWHA PLATEAU', 'TACONIC': 'TACONIC MOUNTAINS', 'GREEN MOUNTAIN': 'GREEN MOUNTAINS', 'WHITE MOUNTAIN': 'WHITE MOUNTAINS',
        'ALLEGHENY MOUNTAIN': 'ALLEGHENY MOUNTAINS', 'CUMBERLAND MOUNTAIN': 'CUMBERLAND MOUNTAINS', 'BLUE MOUNTAIN': 'BLUE MOUNTAINS', 'WISCONSIN DRIFTLESS': 'DRIFTLESS AREA', 'SEA ISLAND': 'SEA ISLANDS',
        'EMBAYED': 'EMBAYED COAST', 'EASTERN LAKE': 'EASTERN LAKE SECTION', 'WESTERN LAKE': 'WESTERN LAKE SECTION', 'FLORIDIAN': 'FLORIDA PENINSULA', 'SOUTHERN NEW YORK': 'SOUTHERN NEW YORK PLATEAU',
        'CENTRAL TEXAS': 'CENTRAL TEXAS UPLIFT', 'NAVAJO': 'NAVAJO SECTION', 'DATIL': 'DATIL SECTION', 'RATON': 'RATON SECTION', 'HARNEY': 'HARNEY BASIN', 'PAYETTE': 'PAYETTE SECTION', 'SACRAMENTO': 'SACRAMENTO SECTION',
        'CHAMPLAIN': 'CHAMPLAIN VALLEY', 'TENNESSEE': 'TENNESSEE SECTION', 'BOSTON "MOUNTAINS"': 'BOSTON MOUNTAINS'}
# ---- USGS provinces and sections
sf = shapefile.Reader(D + '/physio/physio.shp'); prov = {}; sect = {}
for sr in sf.iterShapeRecords():
    r = sr.record; p = r['PROVINCE'].strip(); s = r['SECTION'].strip()
    if not p: continue
    g = shape(sr.shape.__geo_interface__).buffer(0)
    prov.setdefault(p, []).append(g)
    if s: sect.setdefault((p, s), []).append(g)
for p, gs in sorted(prov.items()): add(name(p), 'prov', 4, unary_union(gs), .03, 'USGS')
for (p, s), gs in sorted(sect.items()):
    g = unary_union(gs)
    if norm(s) == norm(p): continue
    if s.upper() in ('NORTHERN', 'SOUTHERN', 'MIDDLE', 'CENTRAL', 'EASTERN', 'WESTERN'): continue    # a direction alone names nothing
    s = SECT.get(s.upper(), s)
    add(name(s), 'sect', 6.5 if g.area > 2 else 7.5, g, .02, 'USGS')
US = unary_union([unary_union(v) for v in prov.values()]).buffer(.2).simplify(.1)

# ---- Natural Earth regions
KIND = {'Range/mtn': 'range', 'Plateau': 'plat', 'Plain': 'plain', 'Desert': 'desert', 'Basin': 'basin', 'Valley': 'basin', 'Lowland': 'plain', 'Depression': 'basin', 'Tundra': 'other', 'Delta': 'plain',
        'Pen/cape': 'pen', 'Peninsula': 'pen', 'Isthmus': 'pen', 'Geoarea': 'other', 'Wetlands': 'plain', 'Gorge': 'basin', 'Foothills': 'range'}
sf = shapefile.Reader(D + '/ne/ne_10m_geography_regions_polys.shp'); seen = {}
for sr in sf.iterShapeRecords():
    r = sr.record; k = KIND.get(r['FEATURECLA'])
    if not k or not r['NAME']: continue
    g = shape(sr.shape.__geo_interface__).buffer(0); n = name(r['NAME_EN'] or r['NAME'])
    c = g.representative_point()
    if US.contains(c) and dup(n, c.x, c.y, 12): continue          # the USGS province of the same name stands
    seen.setdefault((n, k, float(r['MIN_LABEL'] or 3)), []).append(g)
for (n, k, z), gs in sorted(seen.items(), key=lambda x: x[0][2]):
    g = unary_union(gs)                                           # the Canadian Shield comes in two pieces: one name
    add(n, k, max(2, min(8, z)), g, .08 if g.area > 40 else .04, 'NE')

# ---- GMBA 300: names and centers only
f = [x for x in glob.glob(D + '/gmba/**/*.shp', recursive=True) if '__MACOSX' not in x][0]
for sr in shapefile.Reader(f).iterShapeRecords():
    r = sr.record
    if 'Ocean' in (r['Feature'] or '') or r['Hier_Lvl'] < 2: continue
    n = name(r['Name_EN'] or r['MapName'])
    if re.search(r'\(NN\)|UNNAMED|OCEAN|ISLANDS?$|MICRONESIA|CARIBBEAN|^GREENLAND$|^ICELAND$|TASMANIA|^FIJI$|NEW CALEDONIA|NEW HEBRIDES|PERIPHERAL|GROUP OF', n) or len(n) > 38: continue
    g = shape(sr.shape.__geo_interface__).buffer(0); lo, la = label(g)
    if dup(n, lo, la, 10): continue
    a = r['Area'] or 0
    R.append([n, 'range', 4 if a > 300000 else 5 if a > 80000 else 6, lo, la, 0, 'GMBA']); taken.append((norm(n), lo, la))

# ---- OSM escarpments (the query is in the header of dl/q.txt; rerun it for a refresh)
LN = {}
def km(g): return sum(math.hypot((a[1] - b[1]) * 111, (a[0] - b[0]) * 111 * math.cos(math.radians(a[1]))) for a, b in zip(g, g[1:]))
for e in json.load(open(D + '/osm_scarps.json'))['elements']:
    n = name(e['tags'].get('name:en') or e['tags']['name']); n = re.sub(r'^.* - (NIAGARA ESCARPMENT)$', r'\1', n)
    gs = [e['geometry']] if e['type'] == 'way' else [m['geometry'] for m in e.get('members', []) if m.get('geometry')]
    for g in gs: LN.setdefault(n, []).append([[round(q['lon'], 4), round(q['lat'], 4)] for q in g])
LINES = []
for n, parts in sorted(LN.items()):
    t = sum(km(p) for p in parts)
    if t >= 20: LINES.append([n, parts, round(t)])

doc = dict(v=1, made='2026-12-01', src='USGS Physiographic Divisions (public domain); Natural Earth (public domain); GMBA Mountain Inventory v2 (CC BY 4.0); OpenStreetMap contributors (ODbL)', r=R, l=LINES)
json.dump(doc, open(OUT, 'w'), separators=(',', ':'), ensure_ascii=False)
import collections
print(len(R), 'regions', dict(collections.Counter(x[6] for x in R)), dict(collections.Counter(x[1] for x in R)), '|', len(LINES), 'lines', [(x[0], x[2]) for x in LINES])
