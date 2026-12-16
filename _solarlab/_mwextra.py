#!/usr/bin/env python3
"""THE MILKY WAY, MORE MEASURED THINGS (2026-12-15). Adds to galaxy/milkyway.json (galactocentric kpc, Sun at (-R0, 0), y along l=90):
  pulsars  ATNF Pulsar Catalogue v2.6 (Manchester et al. 2005; free with citation), every pulsar with a distance:
           https://www.atnf.csiro.au/research/pulsar/psrcat/  ("Short without errors": JName P0 Dist Gl Gb Type Assoc) -> psr.html
           rows [X, Y, z, spin period s, name, in-a-globular-cluster 0/1]; distances mostly from the radio signal's delay
           through the Galaxy's free electrons (dispersion measure), good to ~20-40%
  hii      WISE Catalog of Galactic H II Regions v3.0 (Anderson et al. 2014; http://astro.phys.wvu.edu/wise/) -> wise_hii.csv
           the regions with a distance: rows [X, Y, z, name, parallax 1 / kinematic 0]; most distances are kinematic
           (from the gas's speed and a rotation curve), the rest trigonometric parallaxes
    python3 _solarlab/_mwextra.py /path/to/dir"""
import csv, json, math, os, re, sys
SRC = sys.argv[1]
P = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'galaxy', 'milkyway.json'); d = json.load(open(P)); R0 = d['R0']
def gc(l, b, dk):
    l, b = math.radians(l), math.radians(b)
    return [round(-R0 + dk * math.cos(b) * math.cos(l), 3), round(dk * math.cos(b) * math.sin(l), 3), round(dk * math.sin(b), 3)]
psr = []
for ln in open(os.path.join(SRC, 'psr.html'), errors='ignore'):
    m = re.match(r'^\s*\d+\s+(J\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s*(\S*)', ln)
    if not m: continue
    nm, p0, dist, gl, gb, typ, assoc = m.groups()
    try: p0f = float(p0); dk = float(dist); l = float(gl); b = float(gb)
    except ValueError: continue
    if not (0 < dk < 30): continue
    psr.append(gc(l, b, dk) + [p0f, nm, 1 if 'GC:' in assoc else 0])
hii = []
for r in csv.DictReader(open(os.path.join(SRC, 'wise_hii.csv'))):
    try: dk = float(r['Distance']); l = float(r['GLong']); b = float(r['GLat'])
    except (TypeError, ValueError): continue
    if not (0 < dk < 30): continue
    hii.append(gc(l, b, dk) + [r['Name_Observed'] or r['WISE_Name'], 1 if 'Parallax' in (r['DMethod'] or '') else 0])
d['pulsars'] = psr; d['hii'] = hii
d['credit'] = re.sub(r' · pulsars: .*$', '', d['credit']) + ' · pulsars: ATNF Pulsar Catalogue (Manchester+ 2005) · H II regions: WISE catalog v3.0 (Anderson+ 2014)'
json.dump(d, open(P, 'w'), separators=(',', ':'))
print('pulsars', len(psr), '(in globulars %d)' % sum(p[5] for p in psr), '· H II regions', len(hii), '(parallax %d)' % sum(h[4] for h in hii))
