#!/usr/bin/env python3
"""Add each neighborhood star's motion to galaxy/neighborhood.json without re-running the whole galaxy bake (2026-12-14,
WATCH THE SKY CHANGE). Same HYG v4.1 file and the same selection as build_galaxy.py's section 1, so the rows line up one for
one (checked against the stored positions); appends [vx, vy, vz] (Galactic, light-years per million years) to every star and
named star.      python3 _solarlab/_nbmotion.py /path/to/hyg.csv"""
import csv, json, math, os, sys
import numpy as np
PC_LY = 3.26156
EQ2GAL = np.array([[-0.0548755604, -0.8734370902, -0.4838350155], [0.4941094279, -0.4448296300, 0.7469822445], [-0.8676661490, -0.1980763734, 0.4559837762]])
def unit(lon, lat): lon, lat = math.radians(lon), math.radians(lat); return np.array([math.cos(lat)*math.cos(lon), math.cos(lat)*math.sin(lon), math.sin(lat)])
P = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'galaxy', 'neighborhood.json'); d = json.load(open(P))
rows = []
with open(sys.argv[1], newline='') as f:
    for r in csv.DictReader(f):
        try: dist = float(r['dist']); mag = float(r['mag'])
        except ValueError: continue
        if dist >= 99999 or dist > 1750 / PC_LY or r['proper'] == 'Sol' or not (mag <= 6.5 or dist < 12): continue
        x = EQ2GAL.dot(unit(float(r['ra']) * 15, float(r['dec']))) * dist * PC_LY
        try: v = [round(float(c), 1) for c in EQ2GAL.dot(np.array([float(r['vx']), float(r['vy']), float(r['vz'])])) * PC_LY * 1e6]
        except ValueError: v = [0, 0, 0]
        rows.append((x, v, r['proper']))
assert len(rows) == len(d['stars']), (len(rows), len(d['stars']))
bad = sum(1 for (x, v, nm), s in zip(rows, d['stars']) if max(abs(x[k] - s[k]) for k in range(3)) > .15)
assert bad == 0, bad
d['stars'] = [s[:5] + v for (x, v, nm), s in zip(rows, d['stars'])]
vn = {nm: v for x, v, nm in rows if nm}
d['named'] = [n[:5] + vn.get(n[0], [0, 0, 0]) for n in d['named']]
d['what'] += '; each star ends with its velocity relative to the Sun, Galactic vx vy vz in light-years per million years (HYG; tangential only where no radial velocity is known)'
json.dump(d, open(P, 'w'), separators=(',', ':'))
sp = [math.hypot(*s[5:8]) for s in d['stars']]; print('stars', len(sp), 'median speed', round(sorted(sp)[len(sp) // 2], 1), 'ly/Myr', 'still', sum(1 for v in sp if v == 0))
