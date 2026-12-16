#!/usr/bin/env python3
"""ALL THE MATTER BETWEEN US AND THE OLDEST LIGHT (2026-12-15). Planck 2018 lensing (Planck Collaboration 2020, A&A 641, A8; ESA and
the Planck Collaboration, free with credit; via NASA IRSA):
  https://irsa.ipac.caltech.edu/data/Planck/release_3/all-sky-maps/maps/component-maps/lensing/COM_Lensing_4096_R3.00.tgz
The microwave background's ripples are bent on their way to us by everything in between -- galaxies, gas and dark matter -- and
Planck measured the bending across the sky: the lensing convergence (kappa), the projected matter, weighted toward a few billion
light-years out. The raw map is mostly noise at small scales, so it is Wiener-filtered with Planck's own signal and noise curves
(f_l = C_l / (C_l + N_l), from MV/nlkk.dat) and smoothed to 3 degrees, keeping what the data can see. The masked sky (our
galaxy's plane, bright sources) is left dark.

Outputs (same layout as cmb_eq.webp: equatorial, RA 0 at left increasing right, Dec +90 at top):
  galaxy/kappa_eq.webp   1536 x 768
Run: python3 _lensbake.py <dir where the tgz was unpacked (holds MV/ and mask.fits.gz)>"""
import os, sys
import numpy as np, healpy as hp
from PIL import Image
SRC = sys.argv[1]; HERE = os.path.dirname(os.path.abspath(__file__))
klm = hp.read_alm(os.path.join(SRC, 'MV', 'dat_klm.fits'))
lmax = hp.Alm.getlmax(len(klm))
nl = np.loadtxt(os.path.join(SRC, 'MV', 'nlkk.dat'))          # columns: L, N_L, C_L + N_L
L = nl[:, 0].astype(int); N = nl[:, 1]; CN = nl[:, 2]
f = np.zeros(lmax + 1); ok = (L <= lmax); Ls = L[ok]
f[Ls] = np.clip((CN[ok] - N[ok]) / CN[ok], 0, 1)             # Wiener filter
f[:2] = 0
klm_f = hp.almxfl(klm, f)
NS = 512
m = hp.alm2map(hp.almxfl(hp.resize_alm(klm_f, lmax, lmax, 3 * NS - 1, 3 * NS - 1), hp.gauss_beam(np.radians(3.0), lmax=3 * NS - 1)), NS)   # + 3 deg smoothing: the scales Planck measures well
mask = hp.smoothing(hp.ud_grade(hp.read_map(os.path.join(SRC, 'mask.fits.gz')), NS), fwhm=np.radians(4.0))   # (smoothed: the small holes round bright sources fill in, the Galactic band stays)
good = mask > .5; sd = np.std(m[good])
print('lmax', lmax, 'filter max', f.max().round(3), 'kappa sd (filtered, unmasked)', sd)
rot = hp.Rotator(coord=['C', 'G'])
W, H = 1536, 768
ra = (np.arange(W) + .5) / W * 360.0; dec = 90.0 - (np.arange(H) + .5) / H * 180.0
RA, DEC = np.meshgrid(ra, dec)
th, ph = rot(np.radians(90.0 - DEC).ravel(), np.radians(RA).ravel())
K = hp.get_interp_val(m, th, ph).reshape(H, W) / sd
Mk = hp.get_interp_val(mask, th, ph).reshape(H, W)
# palette: less matter than average deep blue-black, more matter warm gold to white; masked sky near black
t = np.clip(K / 2.6, -1, 1)
r = np.where(t < 0, 22 + 18 * (1 + t), 40 + 215 * t ** .8)
g = np.where(t < 0, 26 + 30 * (1 + t), 56 + 170 * t ** .9)
b = np.where(t < 0, 60 + 40 * (1 + t), 100 + 60 * t)
img = np.stack([r, g, b], -1)
a = np.clip((Mk - .3) / .5, 0, 1)[..., None]               # soft mask edge
img = img * a + np.array([10, 12, 20]) * (1 - a)
Image.fromarray(img.clip(0, 255).astype(np.uint8)).save(os.path.join(HERE, 'galaxy', 'kappa_eq.webp'), quality=88, method=6)
print('wrote galaxy/kappa_eq.webp; sky unmasked %.0f%%' % (100 * good.mean()))
