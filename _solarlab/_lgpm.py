#!/usr/bin/env python3
"""MEASURED MOTIONS FOR THE MILKY WAY'S SATELLITES (2026-12-15). SEE THE FUTURE started every dwarf galaxy on a random orbit round its
host; the Milky Way's satellites now start on their MEASURED 3D motion: proper motion (mostly Gaia) plus line-of-sight speed from
the Local Volume Database (Pace 2024, CC0; https://github.com/apace7/local_volume_database, release v1.1.3, comb_all.csv).
Each is turned into a velocity relative to the Milky Way's centre, in the lab's heliocentric Galactic axes (x to the centre, y
toward l=90, z to the north Galactic pole): heliocentric velocity + the Sun's motion round the centre (11.1, 245.6, 7.3 km/s;
Schoenrich+ 2010 peculiar motion + Reid+ 2019 rotation). Andromeda's satellites keep the random start (few measured motions).
Adds localgroup.json 'vgc': {name: [vx, vy, vz] km/s}.        python3 _solarlab/_lgpm.py /path/to/comb_all.csv"""
import csv, json, math, os, sys
import numpy as np
EQ2GAL = np.array([[-0.0548755604, -0.8734370902, -0.4838350155], [0.4941094279, -0.4448296300, 0.7469822445], [-0.8676661490, -0.1980763734, 0.4559837762]])
VSUN = np.array([11.1, 245.6, 7.3])
P = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'galaxy', 'localgroup.json'); d = json.load(open(P))
mw = {g[0] for g in d['galaxies'] if g[6] == 'MW'}
def f(x):
    try: return float(x)
    except (TypeError, ValueError): return None
vgc = {}
for r in csv.DictReader(open(sys.argv[1])):
    nm = r['name']
    if nm not in mw: continue
    ra, dec, dist, pmra, pmdec, vl = (f(r[k]) for k in ('ra', 'dec', 'distance', 'pmra', 'pmdec', 'vlos_systemic'))
    if None in (ra, dec, dist, pmra, pmdec, vl): continue
    a, b = math.radians(ra), math.radians(dec)
    rh = np.array([math.cos(b) * math.cos(a), math.cos(b) * math.sin(a), math.sin(b)])
    ea = np.array([-math.sin(a), math.cos(a), 0.0]); ed = np.array([-math.sin(b) * math.cos(a), -math.sin(b) * math.sin(a), math.cos(b)])
    k = 4.74047 * dist                                   # dist in kpc, pm in mas/yr -> km/s
    v = EQ2GAL.dot(vl * rh + k * pmra * ea + k * pmdec * ed) + VSUN
    vgc[nm] = [round(float(c), 1) for c in v]
d['vgc'] = vgc
d['what'] = d['what'].split('; vgc')[0] + '; vgc = measured 3D velocity of Milky Way satellites relative to its centre, km/s, same axes (LVDB proper motions + line-of-sight)'
json.dump(d, open(P, 'w'), separators=(',', ':'))
print('Milky Way satellites in the frame %d, with measured 3D motion %d' % (len(mw), len(vgc)))
for nm in ('LMC', 'SMC', 'Sagittarius', 'Fornax', 'Leo I', 'Crater II'):
    if nm in vgc: print(nm, vgc[nm], round(float(np.linalg.norm(vgc[nm]))), 'km/s')
