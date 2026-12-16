#!/usr/bin/env python3
"""THE DUST AROUND US, MEASURED (2026-12-15). Edenhofer et al. 2024 (A&A 685, A82), a parsec-scale 3D map of interstellar dust
out to 1.25 kpc, reconstructed from the extinction of 54 million stars (Gaia XP; Zhang, Green & Rix 2023). CC BY 4.0,
Zenodo doi:10.5281/zenodo.10658339 -- the file used is mean_and_std_healpix.fits (3.25 GB, not committed):

    python3 _solarlab/_dustbake.py /path/to/mean_and_std_healpix.fits

The posterior-mean dust density (HEALPix nside 256 x log-spaced distance shells) is sampled onto a 10 pc grid around the
Sun, |x|,|y| <= 800 pc, |z| <= 300 pc (8 samples averaged per cell), and the densest cells are kept: galaxy/dust.bin holds
4 bytes per cell (x, y, z grid index, density as a log-scaled byte), sorted by density; galaxy/neighborhood.json gets a
'dust' entry with the grid. Cells nearer than the map's inner limit (where it has no 3D information) stay empty."""
import json, math, os, sys
import numpy as np
import healpy as hp
from astropy.io import fits

FITS = sys.argv[1]
HERE = os.path.dirname(os.path.abspath(__file__)); OUTB = os.path.join(HERE, 'galaxy', 'dust.bin'); NB = os.path.join(HERE, 'galaxy', 'neighborhood.json')
STEP, XY, ZH = 10.0, 800.0, 300.0
KEEP = 90000

h = fits.open(FITS, memmap=True)
data = None; radii = None
for u in h:
    nm = u.name.lower()
    if data is None and isinstance(u, (fits.PrimaryHDU, fits.ImageHDU)) and u.data is not None and u.header.get('NSIDE') and nm in ('primary', 'mean', 'samples', 'healpix times distance'):
        data = u.data; nside = u.header['NSIDE']; nest = u.header['ORDERING'].lower().startswith('nest'); print('density HDU', u.name, data.shape, 'nside', nside, 'nest', nest)
    if isinstance(u, fits.BinTableHDU) and u.data.names == ['radial pixel centers']: radii = np.asarray(u.data['radial pixel centers'], dtype=float)
assert data is not None and radii is not None
if data.ndim == 3: data = data[0]          # (mean, std) stacked -> the mean
print('shells', len(radii), 'from %.1f to %.1f pc' % (radii[0], radii[-1]))

nx, nz = int(2 * XY / STEP), int(2 * ZH / STEP)
xs = -XY + STEP * (np.arange(nx) + .5); zs = -ZH + STEP * (np.arange(nz) + .5)
acc = np.zeros((nx, nx, nz), np.float32)
offs = [(a, b, c) for a in (-.25, .25) for b in (-.25, .25) for c in (-.25, .25)]
X, Y, Z = np.meshgrid(xs, xs, zs, indexing='ij')
for (a, b, c) in offs:
    px, py, pz = (X + a * STEP).ravel(), (Y + b * STEP).ravel(), (Z + c * STEP).ravel()
    r = np.sqrt(px**2 + py**2 + pz**2)
    ok = (r >= radii[0]) & (r <= radii[-1])
    l = np.degrees(np.arctan2(py, px)) % 360; bb = np.degrees(np.arcsin(np.clip(pz / np.maximum(r, 1e-9), -1, 1)))
    pix = hp.ang2pix(nside, l, bb, nest=nest, lonlat=True)
    ri = np.clip(np.searchsorted(radii, r), 1, len(radii) - 1); ri = np.where(np.abs(radii[ri - 1] - r) < np.abs(radii[ri] - r), ri - 1, ri)
    val = np.zeros(px.size, np.float32)
    idx = np.nonzero(ok)[0]; order = idx[np.argsort(ri[idx], kind='stable')]
    rs = ri[order]; cuts = np.nonzero(np.diff(rs))[0] + 1; starts = np.r_[0, cuts]; ends = np.r_[cuts, len(rs)]
    for s0, s1 in zip(starts, ends):
        shell = np.asarray(data[rs[s0]]); sel = order[s0:s1]; val[sel] = shell[pix[sel]]
    acc += val.reshape(acc.shape) / len(offs)
    print('pass done', (a, b, c))
flat = acc.ravel(); keep = np.argsort(flat)[::-1][:KEEP]; keep = keep[flat[keep] > 0]
vmax = float(flat[keep[0]]); vmin = float(flat[keep[-1]])
lv = np.log(flat[keep] / vmin) / math.log(vmax / vmin)
q = np.clip(np.round(1 + lv * 254), 1, 255).astype(np.uint8)
ii, jj, kk = np.unravel_index(keep, acc.shape)
out = np.stack([ii.astype(np.uint8), jj.astype(np.uint8), kk.astype(np.uint8), q], axis=1)
out = out[np.argsort(out[:, 3], kind='stable')]   # faint first, dense last (drawn on top)
out.tofile(OUTB)
d = json.load(open(NB))
d['dust'] = {'file': 'dust.bin', 'n': int(len(out)), 'step_pc': STEP, 'origin_pc': [-XY, -XY, -ZH], 'shape': [nx, nx, nz], 'vmin': vmin, 'vmax': vmax,
             'note': 'Edenhofer+ 2024 3D dust (CC BY 4.0), posterior mean on a 10 pc grid; per cell x,y,z index + log density byte (1..255); heliocentric Galactic, pc'}
d['credit'] = d['credit'].replace(' · Local Bubble shell', ' · 3D dust: Edenhofer+ 2024 (CC BY 4.0) · Local Bubble shell')
json.dump(d, open(NB, 'w'), separators=(',', ':'))
print('kept %d cells (%.0f KB), density %.3g..%.3g; %.1f%% of the box nonzero' % (len(out), os.path.getsize(OUTB) / 1024, vmin, vmax, 100 * (flat > 0).mean()))
