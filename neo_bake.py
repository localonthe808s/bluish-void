#!/usr/bin/env python3
"""ASTEROIDS PASSING EARTH (2026-12-15). JPL's Center for Near-Earth Object Studies close-approach list (public domain), the
next 30 days within 0.05 AU (19.5 times the Moon's distance), for the solar map's PASSING EARTH card. JPL's API sends no CORS
header, so the page cannot read it directly: baked twice a day to cdn.bluishvoid.com/solar/neo/close.json by neo-close.yml.
    https://ssd-api.jpl.nasa.gov/cad.api?date-min=now&date-max=%2B30&dist-max=0.05&sort=date&fullname=true&diameter=true
Size: JPL's measured diameter where there is one; otherwise an estimate from brightness (H) for a typical reflectivity
(albedo 0.25 to 0.05), marked as an estimate.      python3 neo_bake.py out"""
import json, math, os, sys, time, urllib.request
OUT = sys.argv[1] if len(sys.argv) > 1 else 'out'; os.makedirs(OUT, exist_ok=True)
U = 'https://ssd-api.jpl.nasa.gov/cad.api?date-min=now&date-max=%2B30&dist-max=0.05&sort=date&fullname=true&diameter=true'
for a in range(3):
    try:
        d = json.loads(urllib.request.urlopen(urllib.request.Request(U, headers={'User-Agent': 'bluishvoid.com'}), timeout=60).read()); break
    except Exception as e:
        print('try', a + 1, 'failed:', e); time.sleep(30)
else: sys.exit(1)
f = d['fields']; ix = {k: f.index(k) for k in f}
AU_MI, LD_AU = 92955807.3, 0.00256955529
rows = []
for r in d.get('data', []):
    dist = float(r[ix['dist']]); H = float(r[ix['h']]) if r[ix['h']] else None
    dia = r[ix['diameter']]
    if dia: size = [round(float(dia) * 3280.84), round(float(dia) * 3280.84), 1]          # measured, feet
    elif H is not None: size = [round(1329 / math.sqrt(.25) * 10 ** (-H / 5) * 3280.84), round(1329 / math.sqrt(.05) * 10 ** (-H / 5) * 3280.84), 0]   # estimate range, feet
    else: size = None
    rows.append({'name': r[ix['fullname']].strip().strip('()') if r[ix['fullname']] else r[ix['des']], 'when': r[ix['cd']], 'jd': float(r[ix['jd']]),
                 'ld': round(dist / LD_AU, 2), 'mi': round(dist * AU_MI), 'mph': round(float(r[ix['v_rel']]) * 2236.94), 'size_ft': size})
json.dump({'stamp': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'source': 'JPL CNEOS close-approach data', 'rows': rows}, open(os.path.join(OUT, 'close.json'), 'w'), separators=(',', ':'))
print(len(rows), 'approaches in the next 30 days within 0.05 AU')
