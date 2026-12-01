#!/usr/bin/env python3
"""THE ICE AGE FOR ANY PLACE (user 2026-10-17: "can geology have glacial info like NYC did"). THE CITY shows where the ice
stopped (the Harbor Hill moraine), its kettles, erratics and flow; for the continent the equivalent is the ice sheet itself:
NADI-1, North American Deglacial Isochrones version 1 (Dalton et al. 2023, Quaternary Science Reviews; Zenodo
10.5281/zenodo.8161764, CC BY 4.0) -- the ice sheet's margin every 500 years from 25,000 to 1,000 calendar years ago, best
estimate ('OPTIMAL'). Each time step dissolved, holes kept, simplified to ~2 km, coordinates to 3 decimals.

    python3 bake.py NADI_DIR OUT.json
"""
import json, os, re, sys
import shapefile
from shapely.geometry import shape, mapping
from shapely.ops import unary_union

def rings(g):
    out = []
    for p in (g.geoms if g.geom_type == 'MultiPolygon' else [g]):
        if p.is_empty or p.area < 0.01: continue
        out.append([[[round(x, 3), round(y, 3)] for x, y in p.exterior.coords]] + [[[round(x, 3), round(y, 3)] for x, y in r.coords] for r in p.interiors if len(r.coords) > 4])
    return out

def main(src, dst):
    steps = []
    for f in os.listdir(src):
        m = re.match(r'([\d.]+)ka_cal_OPTIMAL_.*\.shp$', f)
        if not m: continue
        ka = float(m.group(1))
        g = unary_union([shape(s.__geo_interface__).buffer(0) for s in shapefile.Reader(os.path.join(src, f)).iterShapes()])
        g = g.simplify(0.02, preserve_topology=True).buffer(0)
        steps.append({'ka': ka, 'p': rings(g)})
    steps.sort(key=lambda s: -s['ka'])
    # THE GREATEST REACH (2026-11-30): no single step holds it -- the edge peaked at different times in different places (New York's
    # at 25 ka, the most ice overall at 22 ka). `max` is every step merged; holes under half a square degree dropped. Upload as a NEW
    # file name (the page asks for geo/ice_na_v2.json; the old one is cached for a week).
    from shapely.geometry import Polygon
    u = unary_union([Polygon(p[0], [h for h in p[1:] if len(h) > 3]).buffer(0) for st in steps for p in st['p']]).buffer(0)
    mx = [[[[round(x, 3), round(y, 3)] for x, y in g.exterior.coords]] + [[[round(x, 3), round(y, 3)] for x, y in r.coords] for r in g.interiors if Polygon(r).area > 0.5]
          for g in sorted(u.geoms if u.geom_type == 'MultiPolygon' else [u], key=lambda g: -g.area) if g.area >= 0.05]
    json.dump({'src': 'NADI-1, Dalton et al. 2023 (QSR), CC BY 4.0, zenodo.org/records/8161764', 's': steps, 'max': {'p': mx}}, open(dst, 'w'), separators=(',', ':'))
    print(len(steps), 'steps', [s['ka'] for s in steps][:6], '...', os.path.getsize(dst) // 1024, 'KB')

if __name__ == '__main__': main(*sys.argv[1:3])
