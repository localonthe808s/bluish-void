#!/usr/bin/env python3
"""THE COSMIC WEB FROM DESI (2026-12-15). The cosmic web frame's slice -- galaxies within 1.25 deg of the celestial equator, out to
z 0.32 (the frame's edge, ~4 billion light-years) -- from DESI Data Release 1 (DESI Collaboration 2025; public, NOIRLab Astro Data Lab
TAP https://datalab.noirlab.edu/tap/sync) instead of SDSS: 455,204 galaxies against SDSS's 50,000 in the same slice.
  SELECT mean_fiber_ra, mean_fiber_dec, z FROM desi_dr1.zpix WHERE zcat_primary = 'true' AND zwarn = 0 AND spectype = 'GALAXY'
    AND mean_fiber_dec BETWEEN -1.25 AND 1.25 AND z BETWEEN 0.002 AND 0.32                                   -> slice.csv
A random 320,000 are kept (seeded) so the file stays ~1.3 MB: galaxy/desi_slice.bin, little-endian uint16 pairs (RA * 180, z * 200,000).
universe.json keeps its distance table and drops the SDSS rows (the lab reads the galaxies from the .bin).
    python3 _solarlab/_desibake.py /path/to/slice.csv"""
import csv, json, os, random, sys
import numpy as np
rows = [(float(r['mean_fiber_ra']) % 360, float(r['z'])) for r in csv.DictReader(open(sys.argv[1]))]
random.Random(20261215).shuffle(rows); keep = rows[:320000]
a = np.array([[min(65535, round(ra * 180)), min(65535, round(z * 200000))] for ra, z in keep], dtype='<u2')
HERE = os.path.dirname(os.path.abspath(__file__)); a.tofile(os.path.join(HERE, 'galaxy', 'desi_slice.bin'))
P = os.path.join(HERE, 'galaxy', 'universe.json'); d = json.load(open(P))
d['galaxies'] = []; d['desi'] = {'file': 'desi_slice.bin', 'n': len(keep), 'of': len(rows), 'enc': 'uint16 LE pairs: RA*180, z*200000'}
d['what'] = 'DESI DR1 spectroscopic galaxies within 1.25 deg of the celestial equator, z < 0.32 (galaxy/desi_slice.bin, %d of %d); distance from the comoving table (flat LCDM, H0 70, Om 0.3), in billions of light-years' % (len(keep), len(rows))
d['credit'] = 'DESI Data Release 1 (DESI Collaboration 2025), via NOIRLab Astro Data Lab · comoving distances, flat LCDM'
json.dump(d, open(P, 'w'), separators=(',', ':'))
print('kept %d of %d -> %.0f KB; universe.json %.0f KB' % (len(keep), len(rows), os.path.getsize(os.path.join(HERE, 'galaxy', 'desi_slice.bin')) / 1024, os.path.getsize(P) / 1024))
