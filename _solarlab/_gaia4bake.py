#!/usr/bin/env python3
"""GAIA DR4 IN THE NEIGHBORHOOD (2026-12-15). Gaia's fourth release (2 December 2026, 66 months of data) re-measures the
neighborhood: each naked-eye star of galaxy/neighborhood.json takes DR4's distance and motion where Gaia measured it well,
and Gaia's own planet candidates (a wobble in a star's path from an unseen companion) are added.

    python3 _solarlab/_gaia4bake.py /path/to/dir     (holding hyg.csv, bright.csv, exo.csv)

Downloads (keyless; ESA Gaia archive TAP, https://gea.esac.esa.int/tap-server/tap/sync, LANG=ADQL, FORMAT=csv):
  hyg.csv     HYG v4.1 (the same file build_galaxy.py uses; rows line up with the stored stars one for one)
  bright.csv  SELECT source_id, ref_epoch, ra, dec, parallax, parallax_over_error, pmra, pmdec, radial_velocity,
              phot_g_mean_mag, bp_rp, ruwe FROM gaiadr4.gaia_source WHERE phot_g_mean_mag < 8 AND parallax > 1.8
  exo.csv     SELECT e.source_id, e.gaia_candidate_id, e.gaia_confirmed_id, e.known_system, e.origin, e.solution_type,
              g.ra, g.dec, g.parallax, g.parallax_over_error, g.pmra, g.pmdec, g.radial_velocity, g.phot_g_mean_mag,
              g.bp_rp, g.ruwe FROM gaiadr4.gaia_exoplanet_candidates AS e JOIN gaiadr4.gaia_source AS g
              ON g.source_id = e.source_id
Gaia data: ESA/Gaia/DPAC, free to use with credit.

A star takes DR4 when: one DR4 source lies within 4 arcsec of it (DR4 positions carried back to J2000 by their own proper
motions), its G and the catalogue's V differ by under 1.5 mag, the parallax is measured to 5% (parallax_over_error >= 20)
and RUWE < 2 (a clean single-star fit). The brightest stars (G < 3) saturate Gaia's detectors and keep HYG's values.
Velocity needs a radial velocity: DR4's where it has one, else HYG's, else the motion stays tangential (as before)."""
import csv, json, math, os, sys
import numpy as np

SRC = sys.argv[1]
P = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'galaxy', 'neighborhood.json')
PC_LY = 3.26156
KMS_LYMYR = 1.02271 * PC_LY          # 1 km/s = 1.02271 pc per million years
EQ2GAL = np.array([[-0.0548755604, -0.8734370902, -0.4838350155], [0.4941094279, -0.4448296300, 0.7469822445], [-0.8676661490, -0.1980763734, 0.4559837762]])
def unit(lon, lat): lon, lat = math.radians(lon), math.radians(lat); return np.array([math.cos(lat)*math.cos(lon), math.cos(lat)*math.sin(lon), math.sin(lat)])
def fnum(s):
    try: return float(s)
    except (TypeError, ValueError): return None
def vel_gal(ra, dec, plx, pmra, pmdec, rv):
    """heliocentric Galactic velocity in light-years per million years; rv None -> tangential only"""
    a, d = math.radians(ra), math.radians(dec)
    r = np.array([math.cos(d)*math.cos(a), math.cos(d)*math.sin(a), math.sin(d)])
    ea = np.array([-math.sin(a), math.cos(a), 0.0]); ed = np.array([-math.sin(d)*math.cos(a), -math.sin(d)*math.sin(a), math.cos(d)])
    k = 4.74047 / plx
    v = (rv or 0.0) * r + k * pmra * ea + k * pmdec * ed
    return [round(float(c), 1) for c in EQ2GAL.dot(v) * KMS_LYMYR]
def r1(v): return round(float(v), 1)

d = json.load(open(P))
# 1. the catalogue rows, in the stored order (build_galaxy.py section 1's selection)
rows = []
with open(os.path.join(SRC, 'hyg.csv'), newline='') as f:
    for r in csv.DictReader(f):
        try: dist = float(r['dist']); mag = float(r['mag'])
        except ValueError: continue
        if dist >= 99999 or dist > 1750 / PC_LY or r['proper'] == 'Sol' or not (mag <= 6.5 or dist < 12): continue
        rows.append(r)
assert len(rows) == len(d['stars']), (len(rows), len(d['stars']))
for r, s in zip(rows, d['stars']):
    x = EQ2GAL.dot(unit(float(r['ra']) * 15, float(r['dec']))) * float(r['dist']) * PC_LY
    assert max(abs(x[k] - s[k]) for k in range(3)) < .2, (r['proper'], x, s[:3])

# 2. DR4 sources on a coarse sky grid, carried back to J2000
G = {}
with open(os.path.join(SRC, 'bright.csv'), newline='') as f:
    for g in csv.DictReader(f):
        ra, dec, ep = float(g['ra']), float(g['dec']), float(g['ref_epoch'] or 2016)
        dt = 2000.0 - ep; cd = max(1e-6, math.cos(math.radians(dec)))
        ra0 = ra + (fnum(g['pmra']) or 0) * dt / 3.6e6 / cd; dec0 = dec + (fnum(g['pmdec']) or 0) * dt / 3.6e6
        g['ra0'], g['dec0'] = ra0, dec0
        G.setdefault((int(dec0 // 1), int((ra0 % 360) // 1)), []).append(g)
def match(ra, dec, mag):
    best, bd = None, 4.0
    for dd in (-1, 0, 1):
        for da in (-1, 0, 1):
            for g in G.get((int(dec // 1) + dd, (int((ra % 360) // 1) + da) % 360), []):
                cd = math.cos(math.radians(dec)); sep = math.hypot(((g['ra0'] - ra + 540) % 360 - 180) * cd, g['dec0'] - dec) * 3600
                if sep < bd and abs(float(g['phot_g_mean_mag']) - mag) < 1.5: best, bd = g, sep
    return best

took = moved = rvn = 0; shifts = []
stars, vn = [], {}
for r, s in zip(rows, d['stars']):
    ra, dec, mag = float(r['ra']) * 15, float(r['dec']), float(r['mag'])
    g = match(ra, dec, mag); new = s[:]
    if g and (fnum(g['parallax_over_error']) or 0) >= 20 and (fnum(g['ruwe']) or 9) < 2 and float(g['phot_g_mean_mag']) >= 3 and float(g['parallax']) > 0:
        plx = float(g['parallax']); dist_ly = 1000.0 / plx * PC_LY
        u = EQ2GAL.dot(unit(ra, dec)); x = u * dist_ly
        rv = fnum(g['radial_velocity']); rv_src = 'dr4'
        if rv is None: rv = fnum(r.get('rv')); rv_src = 'hyg' if rv not in (None, 0.0) else None
        if rv == 0.0 and rv_src is None: rv = None
        v = vel_gal(ra, dec, plx, fnum(g['pmra']) or 0, fnum(g['pmdec']) or 0, rv)
        old = math.sqrt(s[0]**2 + s[1]**2 + s[2]**2); shifts.append(dist_ly - old)
        new = [r1(x[0]), r1(x[1]), r1(x[2]), s[3], s[4]] + v; took += 1; rvn += rv_src == 'dr4'
    stars.append(new)
    if r['proper']: vn[r['proper']] = new
d['stars'] = stars
d['named'] = [[n[0]] + vn[n[0]][:3] + [n[4]] + vn[n[0]][5:8] if n[0] in vn else n for n in d['named']]

# 3. Gaia's planet candidates out to the frame's corners
exo = []
with open(os.path.join(SRC, 'exo.csv'), newline='') as f:
    for e in csv.DictReader(f):
        plx = fnum(e['parallax'])
        if not plx or plx <= 0 or 1000.0 / plx * PC_LY > 1750: continue
        x = EQ2GAL.dot(unit(float(e['ra']), float(e['dec']))) * 1000.0 / plx * PC_LY
        name = (e['gaia_confirmed_id'] or '').strip() or (e['known_system'] or '').strip()
        status = 2 if (e['gaia_confirmed_id'] or '').strip() else 1 if (e['known_system'] or '').strip() else 0
        exo.append([r1(x[0]), r1(x[1]), r1(x[2]), round(float(e['phot_g_mean_mag']), 1), e['gaia_candidate_id'], name, status])
exo.sort(key=lambda q: q[0]**2 + q[1]**2 + q[2]**2)
d['gexo'] = exo
d['what'] = d['what'].split('; GAIA DR4')[0] + ('; GAIA DR4 (2026-12-15): %d of the %d stars take DR4 distances and motions (parallax to 5%%, clean fit); '
  'gexo = Gaia DR4 planet candidates within 1,750 ly, [x, y, z, G mag, candidate id, name, status 0 candidate / 1 star with known planets / 2 confirmed]' % (took, len(stars)))
d['credit'] = 'HYG v4.1 (CC BY-SA) · Gaia DR4, ESA/Gaia/DPAC (distances, motions, planet candidates) · Gaia DR3 clusters: Hunt & Reffert 2023 · Local Bubble shell: Pelgrims+ 2020 · Radcliffe Wave: Alves+ 2020'
json.dump(d, open(P, 'w'), separators=(',', ':'))
sh = sorted(abs(x) for x in shifts)
print('stars %d, DR4 for %d (%d with a DR4 radial velocity); distance change median %.1f ly, 90th pct %.1f ly, max %.0f ly'
      % (len(stars), took, rvn, sh[len(sh)//2], sh[int(len(sh)*.9)], sh[-1]))
print('planet candidates within 1,750 ly: %d (confirmed %d, known systems %d); nearest %s at %.1f ly'
      % (len(exo), sum(1 for e in exo if e[6] == 2), sum(1 for e in exo if e[6] == 1), exo[0][4], math.sqrt(sum(c*c for c in exo[0][:3]))))
