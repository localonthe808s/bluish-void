import math
#!/usr/bin/env python3
"""MANHATTAN FROM THE EAST (user 2026-12-05: "improve the city skyline to accurately resemble the manhattan skyline looking at it from the east";
then "improve the shaping further, we're going to work on structure and sizing/positioning of the skyline first").

The golden hour widget's NYC skyline (GH_LANDSCAPES.city in index.html), generated instead of hand-typed. The view is from across the East River
looking west, so SOUTH IS ON THE LEFT: the Battery at the left edge, the Upper East Side at the right.

STRUCTURE (v2). Three silhouettes, back to front, so towers that stand behind one another stay separate shapes and the page can haze the far ones:
    depth 0  the west side: the World Trade Center, Hudson Yards, Times Square, Billionaires' Row
    depth 1  the middle of the island: the Financial District, the Empire State, Park and Lexington Avenues
    depth 2  the East River's edge: the Water Street slabs, the river-front housing, Stuyvesant Town, the hospitals, the UN
Every named tower stands at its real place along the island (miles north of the Battery, read off the street grid: 20 blocks to a mile) and at its
real height (feet, to the tip). Between the towers each depth is filled at that strip's typical roof heights.

SIZING (v2). Up: 44 ft to a unit (it was 55), so One World Trade stands 40 units over the horizon. Across: the island is NOT drawn at one scale.
The two mile valley between the peaks (the Lower East Side and the Villages) is drawn at half the scale of the peaks, so Downtown and Midtown get
the width to show their towers: the ZONES table below. Towers keep their order and their relative spacing inside each zone.

    python3 -I _cloudlab/manhattan_skyline.py --write     writes GH_LANDSCAPES.city (L and R) into index.html
    python3 -I _cloudlab/manhattan_skyline.py --svg out   also writes out.svg, the three silhouettes alone, to look at
"""
import random, sys, os

FPU, BASE = 44.0, 118.0                             # feet per unit, the horizon's y
XL, XR, STEP = -10.0, 220.0, 0.1
N = int(round((XR - XL) / STEP)) + 1
# miles north of the Battery -> how wide that stretch is drawn, relative to the others
ZONES = [(-0.03, 0.90, 1.15),   # the Battery sits at the panel's left edge (user 2026-12-05: "show less of a gap below fidi on the left")
         (0.90, 2.90, 0.50), (2.90, 3.40, 0.90), (3.40, 5.00, 1.25), (5.00, 5.80, 0.80)]
TOT = sum((b - a) * w for a, b, w in ZONES); UPW = 220.0 / TOT      # units per weighted mile
def X(mi):
    x = 0.0
    for a, b, w in ZONES:
        if mi >= b: x += (b - a) * w * UPW
        elif mi > a: x += (mi - a) * w * UPW
    if mi < ZONES[0][0]: x = (mi - ZONES[0][0]) * ZONES[0][2] * UPW
    return x
def WF(mi):                                          # how much wider a building is drawn here than at the old 39 units a mile
    for a, b, w in ZONES:
        if a <= mi < b: return w * UPW / 39.0
    return 1.0

KEYS = ['j', '0', '1', '2', '3']                       # back to front: Jersey City, the west side, mid-island, the river's edge, Roosevelt Island
profs = {k: [0.0] * N for k in KEYS}; D = '1'         # D: the depth the next shapes go to
# THE SHORE IS NOT A RULED LINE (v4; user 2026-12-05: "improve the skyline coastline now too, its perfectly flat here, add FDR dr to the coast"). Manhattan's east shore swings toward
# the viewer at Corlears Hook and falls back toward the Battery and the Upper East Side; what is nearer sits lower in the picture. SHORE gives, per mile, how far below the horizon
# line (units) the water's edge is drawn; the river's-edge buildings stand on it.
SHORE = [(-0.2, 0.0), (0.3, 0.2), (0.8, 0.55), (1.3, 1.05), (1.7, 1.55), (2.2, 1.15), (2.8, 0.85), (3.4, 1.0), (3.9, 0.75), (4.5, 0.6), (5.2, 0.5), (5.9, 0.55)]
SX = [(X(m), v) for m, v in SHORE]
def sh(x):
    if x <= SX[0][0]: return SX[0][1]
    for (xa, va), (xb, vb) in zip(SX, SX[1:]):
        if x <= xb: t = (x - xa) / (xb - xa); t = t * t * (3 - 2 * t); return va + (vb - va) * t
    return SX[-1][1]
def put(x0, x1, f):
    p = profs[D]; i0, i1 = max(0, int((x0 - XL) / STEP)), min(N - 1, int((x1 - XL) / STEP))
    for i in range(i0, i1 + 1):
        h = f(XL + i * STEP)
        if h > p[i]: p[i] = h
# ---- FACADES (v3, "windows or refined architecture before we get to detailing"): every boxy part of a building is remembered with a window style, and each depth's facades are
# drawn over its silhouette as patterned rectangles (the page owns the patterns and their colors: window._ghCleanSky). g = a curtain-wall grid, v = vertical piers (the Art Deco
# and World Trade look), h = strip windows (the slabs), p = punched windows (the pre-war blocks)
facs = {k: [] for k in KEYS}; rs = random.Random(1916)
def pick(w, h):
    r = rs.random()
    if w >= 2.6 and h < 700: return 'h' if r < 0.6 else 'g'
    if h >= 750: return 'v' if r < 0.45 else 'g'
    return 'p' if r < 0.5 else ('g' if r < 0.8 else 'h')
# ---- MATERIALS (v6; user 2026-12-05: "lets add proper windows and glass to the right buildings in view"). Every facade also has what it is MADE of, and the page colors it:
#   G glass curtain wall (the World Trade Center, Hudson Yards, One Vanderbilt, Central Park Tower ...)   U the UN's green glass   D dark or bronze glass
#   M stone, the wall's own lit color (the Empire State, 40 Wall, 30 Rock ...)   B brick (the housing slabs, Stuyvesant Town, the pre-war blocks)
#   C concrete (432 Park, the MetLife Building)   S steel and aluminum (28 Liberty, Citigroup, 55 Water)   K copper
# and a window style: q = a curtain wall's panes edge to edge, g/v/h/p as before. NAMED says which real building gets what: (depth, from mile, to mile, style, material); the first
# rule that holds a building's mile wins. Everything unnamed is given a material by its neighborhood (fill's `mats`).
facs = {k: [] for k in KEYS}; rs = random.Random(1916); MATD = None
N1 = lambda d, m, st, mt: (d, m - 0.006, m + 0.006, st, mt)
NAMED = [N1('0', 0.47, 'q', 'G'), N1('0', 0.52, 'q', 'G'), N1('0', 0.58, 'q', 'G'), N1('0', 0.63, 'q', 'G'), N1('0', 0.66, 'q', 'G'), N1('0', 0.42, 'q', 'G'), N1('0', 0.69, 'p', 'M'), N1('0', 1.00, 'q', 'G'),
    ('0', 3.39, 3.72, 'q', 'G'), N1('0', 3.585, 'h', 'D'), N1('0', 3.93, 'h', 'S'), N1('0', 3.985, 'q', 'G'), N1('0', 4.03, 'q', 'G'), N1('0', 4.12, 'v', 'D'), N1('0', 4.40, 'v', 'M'), N1('0', 4.46, 'q', 'D'),
    N1('0', 4.76, 'v', 'M'), N1('0', 4.80, 'q', 'G'), N1('0', 4.84, 'q', 'G'), N1('0', 4.89, 'p', 'M'), N1('0', 4.36, 'p', 'B'), ('0', 4.90, 4.97, 'q', 'G'), N1('0', 1.55, 'q', 'G'), ('0', 2.0, 2.14, 'g', 'C'),
    N1('0', 2.35, 'p', 'B'), N1('0', 3.07, 'p', 'B'), N1('0', 3.15, 'q', 'G'), N1('0', 4.90, 'p', 'M'), N1('0', 4.96, 'p', 'M'), N1('0', 5.70, 'p', 'M'),
    N1('1', 0.33, 'v', 'M'), N1('1', 0.38, 'v', 'M'), N1('1', 0.43, 'v', 'S'), N1('1', 0.70, 'v', 'M'), N1('1', 0.74, 'g', 'S'), N1('1', 0.82, 'p', 'M'), N1('1', 0.27, 'p', 'M'), N1('1', 0.55, 'p', 'D'),
    N1('1', 0.61, 'q', 'G'), N1('1', 1.05, 'p', 'B'), N1('1', 3.03, 'q', 'G'), N1('1', 3.07, 'p', 'M'), N1('1', 3.12, 'q', 'G'), N1('1', 3.22, 'p', 'M'), N1('1', 3.62, 'v', 'M'), N1('1', 3.95, 'q', 'G'),
    N1('1', 4.01, 'v', 'M'), N1('1', 4.07, 'g', 'C'), N1('1', 4.30, 'q', 'D'), N1('1', 4.53, 'h', 'S'), N1('1', 4.60, 'h', 'K'), N1('1', 4.70, 'p', 'C'), N1('1', 4.88, 'q', 'G'), N1('1', 4.93, 'p', 'M'),
    N1('1', 3.34, 'q', 'G'), N1('1', 3.40, 'q', 'D'), N1('1', 4.17, 'p', 'M'), N1('1', 4.22, 'g', 'M'), ('1', 4.36, 4.41, 'p', 'M'), N1('1', 4.43, 'v', 'B'), N1('1', 4.63, 'v', 'M'), N1('1', 4.66, 'q', 'G'),
    N1('1', 4.735, 'q', 'D'), N1('1', 4.82, 'v', 'M'), ('1', 0.85, 0.92, 'h', 'C'), ('1', 1.57, 1.74, 'p', 'B'), N1('1', 1.86, 'q', 'G'), N1('1', 1.92, 'p', 'B'), ('1', 1.99, 2.16, 'p', 'B'), N1('1', 2.36, 'q', 'D'),
    N1('1', 2.60, 'p', 'B'), N1('1', 2.66, 'p', 'M'), N1('1', 3.30, 'p', 'B'), N1('1', 3.46, 'g', 'C'), N1('1', 3.50, 'g', 'C'), N1('1', 5.10, 'p', 'B'), N1('1', 5.35, 'p', 'B'),
    N1('2', 0.07, 'g', 'D'), N1('2', 0.27, 'h', 'S'), N1('2', 1.12, 'q', 'G'), N1('2', 1.55, 'q', 'G'), N1('2', 1.72, 'p', 'B'), N1('2', 3.22, 'p', 'B'), N1('2', 3.42, 'p', 'B'), ('2', 3.66, 3.71, 'g', 'K'),
    N1('2', 3.80, 'g', 'C'), N1('2', 4.15, 'q', 'U'), N1('2', 4.21, 'q', 'D'), N1('2', 4.62, 'q', 'G'), N1('2', 0.345, 'v', 'M'), N1('2', 0.47, 'q', 'G'), N1('2', 3.88, 'q', 'D'), N1('2', 4.195, 'q', 'U'),
    N1('2', 4.80, 'p', 'M'), ('2', 0.80, 2.56, 'p', 'B'), ('2', 2.56, 3.06, 'p', 'B'), N1('2', 3.30, 'p', 'B'), N1('2', 3.47, 'q', 'G'), ('2', 3.60, 3.78, 'p', 'B'), N1('2', 5.33, 'v', 'M'), N1('2', 5.27, 'p', 'B'),
    N1('2', 5.42, 'g', 'C'), ('2', 5.19, 5.57, 'p', 'B'),
    ('3', 4.56, 4.64, 'q', 'G'), ('3', 4.48, 4.70, 'h', 'S'), ('3', 4.90, 5.16, 'p', 'B'), ('3', 5.2, 5.5, 'p', 'B'), ('3', 5.55, 5.80, 'p', 'M')]
# ---- NEW YORK'S OWN STONES (v10; user 2026-12-05: "this is for NYC, not just a stone texture ... buildings are different with types of stones and material, i want to accurately
# reflect it"). The page gives each of these its own color and its own texture (cut stone, brick, concrete, granite, terra cotta); REAL says what each named building is built of.
#   LS Indiana limestone   MB white marble   GR gray granite   PG pink granite   RG red granite   TC cream terra cotta
#   WB white brick   BB buff brick   RB red brick   BR brown brick   OB salmon brick   CC cast concrete   WC white concrete
#   AL aluminum and stainless steel   CU copper   VG green (weathered) copper   GD gilding   NI nickel steel   (and the glasses G U D)
REAL = [  # (depth, mile, material)
    ('0', 0.69, 'LS'), ('0', 4.40, 'LS'), ('0', 4.76, 'TC'), ('0', 4.89, 'LS'), ('0', 4.36, 'PG'), ('0', 2.35, 'BR'), ('0', 3.07, 'RB'), ('0', 4.90, 'BB'), ('0', 4.96, 'WB'), ('0', 5.70, 'BB'),
    ('0', 3.93, 'AL'), ('0', 2.02, 'CC'), ('0', 2.07, 'CC'), ('0', 2.12, 'CC'),
    ('1', 0.33, 'LS'), ('1', 0.38, 'BB'), ('1', 0.43, 'AL'), ('1', 0.70, 'TC'), ('1', 0.74, 'AL'), ('1', 0.82, 'GR'), ('1', 0.27, 'LS'), ('1', 1.05, 'BR'), ('1', 3.07, 'MB'), ('1', 3.22, 'LS'),
    ('1', 3.62, 'LS'), ('1', 4.01, 'WB'), ('1', 4.07, 'CC'), ('1', 4.53, 'AL'), ('1', 4.60, 'RG'), ('1', 4.70, 'WC'), ('1', 4.93, 'LS'), ('1', 4.17, 'BB'), ('1', 4.22, 'GR'), ('1', 4.385, 'LS'),
    ('1', 4.37, 'LS'), ('1', 4.40, 'LS'), ('1', 4.43, 'OB'), ('1', 4.63, 'PG'), ('1', 4.82, 'MB'), ('1', 0.86, 'CC'), ('1', 0.91, 'CC'), ('1', 1.92, 'RB'), ('1', 2.60, 'BR'), ('1', 2.66, 'LS'),
    ('1', 3.30, 'RB'), ('1', 3.46, 'CC'), ('1', 3.50, 'CC'), ('1', 5.10, 'BB'), ('1', 5.35, 'BR'),
    ('2', 0.27, 'AL'), ('2', 1.72, 'RB'), ('2', 3.22, 'BR'), ('2', 3.42, 'RB'), ('2', 3.67, 'CU'), ('2', 3.70, 'CU'), ('2', 3.80, 'CC'), ('2', 0.345, 'GR'), ('2', 4.80, 'LS'), ('2', 3.30, 'RB'),
    ('2', 3.62, 'RB'), ('2', 3.74, 'BB'), ('2', 3.77, 'BR'), ('2', 5.33, 'WB'), ('2', 5.27, 'BB'), ('2', 5.42, 'CC'), ('2', 5.50, 'BB'), ('2', 5.56, 'WB'), ('2', 5.20, 'WB'), ('2', 5.45, 'RB'), ('2', 2.61, 'RB')]
# ---- NEW YORK'S GLASS (v11; user: "improve glass with the same mentality, this is NYC not just a flat texture"). Glass is not one thing either:
#   G blue-gray reflective   GS pale silver (4 and 7 World Trade, the Bank of America Tower)   GT blue-green   GB deep blue (One57, Bloomberg)
#   U the UN's green   D bronze (270 Park, the Trump towers)   GK near black (Deutsche Bank Center, 53 West 53rd)
# and it is built differently: q a plain curtain wall, s floors shown as light spandrel bands (the UN, 56 Leonard, One Vanderbilt), w vertical stripes of differing blues (One57),
# d a diagrid (270 Park, 53 West 53rd). GLASSY says which named tower is which: (depth, mile, glass, how it is built)
GLASS = ('G', 'GS', 'GT', 'GB', 'U', 'D', 'GK')
GLASSY = [('0', 0.47, 'GS', 'q'), ('0', 0.52, 'G', 'd'), ('0', 0.58, 'G', 'q'), ('0', 0.63, 'GS', 'q'), ('0', 0.66, 'G', 's'), ('0', 0.42, 'GT', 'q'), ('0', 1.00, 'G', 's'), ('0', 3.40, 'G', 'q'),
    ('0', 3.47, 'G', 's'), ('0', 3.51, 'GS', 's'), ('0', 3.55, 'G', 's'), ('0', 3.535, 'G', 's'), ('0', 3.60, 'GT', 'q'), ('0', 3.66, 'GS', 's'), ('0', 3.70, 'GT', 's'), ('0', 3.985, 'G', 's'),
    ('0', 4.03, 'GS', 'q'), ('0', 4.12, 'GK', 'q'), ('0', 4.46, 'GK', 'd'), ('0', 4.80, 'GB', 'w'), ('0', 4.84, 'GS', 'q'), ('0', 4.915, 'GK', 'q'), ('0', 4.955, 'GK', 'q'), ('0', 1.55, 'GS', 's'),
    ('0', 3.15, 'GT', 'q'), ('0', 3.585, 'GK', 's'),
    ('1', 0.61, 'G', 's'), ('1', 3.03, 'GK', 's'), ('1', 3.12, 'G', 'q'), ('1', 3.95, 'G', 's'), ('1', 4.30, 'D', 'd'), ('1', 4.88, 'GB', 's'), ('1', 3.34, 'GS', 'q'), ('1', 3.40, 'GK', 'q'),
    ('1', 4.66, 'GS', 's'), ('1', 4.735, 'D', 'w'), ('1', 1.86, 'GT', 'q'), ('1', 2.36, 'GK', 'q'), ('1', 0.55, 'GK', 's'),
    ('2', 0.07, 'GK', 's'), ('2', 1.12, 'GT', 's'), ('2', 1.55, 'G', 's'), ('2', 4.15, 'U', 's'), ('2', 4.21, 'D', 'q'), ('2', 4.62, 'G', 'q'), ('2', 0.47, 'G', 's'), ('2', 3.88, 'GK', 'w'),
    ('2', 4.195, 'U', 'q'), ('2', 3.47, 'GT', 's')]
def glassy(mi):
    for d, m, g, st in GLASSY:
        if d == D and abs(mi - m) < 0.007: return g, st
    return None
def real(mi):
    for d, m, mt in REAL:
        if d == D and abs(mi - m) < 0.007: return mt
    return None
roofs = {k: [] for k in KEYS}; crowns = {k: [] for k in KEYS}
def named(mi):
    for d, a, b, st, mt in NAMED:
        if d == D and a <= mi <= b: return st, mt
    return None
def pick(w, h):
    r = rs.random()
    if w >= 2.6 and h < 700: return 'h' if r < 0.6 else 'g'
    if h >= 750: return 'v' if r < 0.45 else 'g'
    return 'p' if r < 0.5 else ('g' if r < 0.8 else 'h')
def fac(x0, x1, h, st, mt='M'):
    if D != 'j' and x1 - x0 >= 0.4 and h >= 70: facs[D].append((x0, x1, h, st, mt))
def box(mi, w, h, st=None, mt=None):
    c = X(mi); w *= WF(mi); put(c - w / 2, c + w / 2, lambda x: h); nm = named(mi); forced = mt if (mt and len(mt) == 2 and mt[0] == '!') else None
    if nm: st, mt = nm
    rm = real(mi)
    if rm: mt = rm
    gz = glassy(mi)
    if gz: mt, st = gz
    if forced: mt = forced[1:] if False else mt
    fac(c - w / 2, c + w / 2, h, st or pick(w, h), mt or 'M')
def crown(mi, w, h0, h1, mt, st='v', arch=0.0):
    """a part of a building in a different material from the shaft under it (the Chrysler's steel crown): a box from h0 to h1 whose facade is forced to `mt`.
    arch > 0 rounds the top: its shoulders drop by that share of the height along an ellipse (the Chrysler's sunburst tiers, 2026-12-05)"""
    c = X(mi); w *= WF(mi)
    if arch: put(c - w / 2, c + w / 2, lambda x: h1 - (h1 - h0) * arch * (1 - math.sqrt(max(0.0, 1 - ((x - c) / (w / 2)) ** 2))))
    else: put(c - w / 2, c + w / 2, lambda x: h1)
    crowns[D].append((c - w / 2, c + w / 2, h0, h1, st, mt))   # kept apart from the facades: a crown covers only its own height (as a facade it took the whole column, and the Chrysler was steel to the ground)
def stack(mi, tiers, st=None, mt=None):
    st = st or pick(tiers[0][0], tiers[-1][1])
    for w, h in tiers: box(mi, w, h, st, mt)
def taper(mi, w0, h0, w1, h1, lean=0.0, mt=None):    # a top narrowing from w0 at h0 to w1 at h1; lean +1 keeps the right side straight; mt = what the roof is made of
    c = X(mi); k = WF(mi); w0 *= k; w1 *= k
    if not mt and D != 'j':
        gz = glassy(mi); nm = named(mi); mt = (gz[0] if gz else None) or real(mi) or (nm[1] if nm else None)
    if mt: mt = {'B': 'RB', 'C': 'CC', 'S': 'AL', 'K': 'CU', 'M': 'LS'}.get(mt, mt); s1 = (w0 - w1) / 2 * lean; roofs[D].append(([(c - w0 / 2, h0), (c - w1 / 2 + s1, h1), (c + w1 / 2 + s1, h1), (c + w0 / 2, h0)], mt))
    def f(x):
        d = x - c; best = 0.0
        for q in range(0, 41):
            t = q / 40.0; w = w0 + (w1 - w0) * t; sh = (w0 - w) / 2 * lean
            if -w / 2 + sh <= d <= w / 2 + sh: best = h0 + (h1 - h0) * t
        return best
    put(c - w0, c + w0, f)
def slant(mi, w, hl, hr, hb=0):   # hb: where its solid roof material starts (0 = the whole height; the Citigroup Center's crown, 2026-12-05)
    c = X(mi); w *= WF(mi); put(c - w / 2, c + w / 2, lambda x: hl + (hr - hl) * (x - (c - w / 2)) / w)
    gz = glassy(mi); nm = named(mi); mt = (gz[0] if gz else None) or real(mi) or (nm[1] if nm else None)
    if mt and D != 'j': roofs[D].append(([(c - w / 2, hb), (c - w / 2, hl), (c + w / 2, hr), (c + w / 2, hb)], {'B': 'RB', 'C': 'CC', 'S': 'AL', 'K': 'CU', 'M': 'LS'}.get(mt, mt)))
def spire(mi, h0, h1, w=0.22, sides=None, collar=None):
    """a mast. Plain: one width to the tip. `sides` (0..1): only the middle column reaches the tip, the columns beside it stop that far up (a mast that thins: the Empire State's
    antenna, One World Trade's spire). `collar` (width, ft): a ring platform at the mast's foot (One World Trade's communications rings)."""
    c = X(mi)
    if collar: put(c - collar[0] / 2, c + collar[0] / 2, lambda x: h0 + collar[1])
    if sides is None: put(c - w / 2, c + w / 2, lambda x: h1)
    else: put(c - w / 2, c + w / 2, lambda x: h1 if abs(x - c) <= 0.051 else h0 + (h1 - h0) * sides)
rnd = random.Random(1865)
def fill(m0, m1, lo, hi, wlo=0.9, whi=2.4, plain=False, mats=(('M', 0.55), ('B', 0.25), ('G', 0.2))):
    """a strip's ordinary buildings. v3 ("improve the city structure further now that the solo space is bigger"): each one may step back near its top the way the 1916 zoning
    made New York's towers do, carry a roof bulkhead, a water tank (the low ones) or a mast (the tall ones), so the roofline is not a row of plain boxes"""
    x = X(m0)
    while x < X(m1):
        w = rnd.uniform(wlo, whi); h = rnd.uniform(lo, hi); put(x, x + w, lambda q, h=h: h); st = pick(w, h); rr = rs.random(); mt = 'M'
        for mk, pr in mats:
            if rr < pr: mt = mk; break
            rr -= pr
        if mt == 'G':     # an unnamed glass block: one of the city's glasses, built one of the plain ways
            g2 = rs.random(); mt = 'G' if g2 < 0.46 else 'GS' if g2 < 0.62 else 'GT' if g2 < 0.76 else 'GB' if g2 < 0.88 else 'GK'
        if mt in GLASS: st = rs.choice(['q', 'q', 's', 's', 'w'])
        elif mt in ('RB', 'BR', 'BB', 'WB', 'OB') and st == 'h': st = 'p'
        _f = fac; fac_ = lambda a, b, c, d: _f(a, b, c, d, mt); fac_(x, x + w, h, st)
        if not plain:
            r = rnd.random(); c = x + w / 2 + rnd.uniform(-0.12, 0.12) * w
            if r < 0.34: put(c - w * 0.33, c + w * 0.33, lambda q, h=h: h * 1.10 + 12); fac_(c - w * 0.33, c + w * 0.33, h * 1.10 + 12, st)   # one setback
            elif r < 0.52:                                                                                   # two, the wedding cake
                put(c - w * 0.36, c + w * 0.36, lambda q, h=h: h * 1.08 + 10); put(c - w * 0.2, c + w * 0.2, lambda q, h=h: h * 1.16 + 22); fac_(c - w * 0.36, c + w * 0.36, h * 1.08 + 10, st); fac_(c - w * 0.2, c + w * 0.2, h * 1.16 + 22, st)
            elif r < 0.70: put(c - w * 0.18, c + w * 0.18, lambda q, h=h: h + 22)                            # a bulkhead
            if h < 420 and rnd.random() < 0.38: t = x + rnd.uniform(0.15, 0.85) * w; put(t - 0.13, t + 0.13, lambda q, h=h: h + 30)   # a water tank
            if h > 470 and rnd.random() < 0.22: t = x + rnd.uniform(0.3, 0.7) * w; put(t - 0.06, t + 0.06, lambda q, h=h: h * 1.1 + 70)     # a mast
        x += w

# ================= depth j: Jersey City, across the Hudson, seen past Downtown and over Tribeca's low blocks =================
# a mile and more behind the island, so everything is drawn at 0.62 of its height and width (the view is otherwise drawn without perspective)
D = 'j'; JS = 0.62
def jbox(mi, w, h): box(mi, w * JS, h * JS)
fill(0.15, 1.75, 90, 260, 0.8, 1.6, plain=True)       # the Jersey shore's ordinary blocks, far and small
jbox(0.52, 1.6, 900)                                  # 99 Hudson
jbox(0.60, 1.8, 781)                                  # 30 Hudson Street, the Goldman Sachs tower
jbox(0.70, 1.4, 713); jbox(0.77, 1.3, 635)            # the Urby, 70 Greene
jbox(0.90, 1.5, 550); jbox(1.02, 1.4, 590); jbox(1.12, 1.3, 520)                                   # Exchange Place and Harborside
jbox(1.25, 1.5, 531); jbox(1.33, 1.2, 480); jbox(1.42, 1.3, 600); jbox(1.50, 1.2, 450)             # Newport
jbox(1.66, 1.0, 667)                                  # Journal Squared, farther back

# ================= depth 0: the west side =================
D = '0'
fill(-0.03, 0.90, 280, 520, mats=(('G', 0.34), ('BB', 0.2), ('RB', 0.16), ('LS', 0.16), ('GR', 0.14)))   # Battery Park City, Tribeca
fill(0.90, 2.90, 70, 190, 1.0, 2.2, mats=(('RB', 0.46), ('BR', 0.2), ('BB', 0.14), ('WB', 0.1), ('LS', 0.1)))   # SoHo, the West Village
fill(2.90, 3.40, 160, 340, mats=(('RB', 0.4), ('BB', 0.22), ('BR', 0.16), ('LS', 0.12), ('G', 0.1)))   # Chelsea
fill(3.40, 5.00, 430, 760, mats=(('G', 0.42), ('LS', 0.2), ('BB', 0.14), ('D', 0.08), ('WB', 0.08), ('CC', 0.08)))   # the Garment District, Times Square, Midtown West
fill(5.00, 5.80, 200, 330, mats=(('BB', 0.34), ('RB', 0.24), ('LS', 0.22), ('WB', 0.2)))   # across the park: the Upper West Side
box(0.47, 2.8, 978)                                   # 4 World Trade Center
box(0.52, 2.8, 1079)                                  # 3 World Trade Center
stack(0.58, [(3.2, 186)]); taper(0.58, 3.2, 186, 2.9, 1368); box(0.58, 1.3, 1400); spire(0.58, 1400, 1776, 0.36, sides=0.5, collar=(0.8, 34))                                       # One World Trade Center, 1,776 ft
box(0.63, 2.3, 743)                                   # 7 World Trade Center
box(0.66, 3.0, 749)                                   # 200 West Street
box(0.42, 1.2, 912)                                   # 125 Greenwich
stack(0.69, [(1.6, 700), (1.2, 926)])                 # 30 Park Place
stack(1.00, [(1.5, 700), (1.8, 760), (1.3, 821)])     # 56 Leonard, the stacked "Jenga" top
box(3.40, 1.7, 917)                                   # 15 Hudson Yards
box(3.47, 2.1, 935)                                   # Two Manhattan West
box(3.585, 2.1, 750)                                  # One Penn Plaza
box(3.60, 2.6, 1011)                                  # 50 Hudson Yards
stack(3.93, [(2.8, 748)]); spire(3.93, 748, 1046, 0.3, sides=0.12)                                             # the New York Times Building and its mast
stack(3.985, [(1.9, 809)]); spire(3.985, 809, 1118, 0.4, sides=0.5, collar=(0.6, 18))                                           # 4 Times Square and its antenna
stack(4.36, [(2.1, 650)]); taper(4.36, 2.1, 650, 0.2, 778, mt='VG')                                         # One Worldwide Plaza's pyramid
box(4.915, 1.3, 750); box(4.955, 1.3, 750)            # Deutsche Bank Center, the twin towers at Columbus Circle
box(3.66, 1.8, 1010)                                  # 35 Hudson Yards
slant(3.55, 2.5, 1270, 1150); box(3.535, 0.5, 1100)   # 30 Hudson Yards, its top cut on the slant, the Edge deck jutting from its south side
box(3.70, 2.2, 1031)                                  # The Spiral
box(3.51, 2.2, 995)                                   # One Manhattan West
stack(4.03, [(2.4, 945)]); spire(4.045, 945, 1200, 0.36, sides=0.45)                                            # the Bank of America Tower and its spire
box(4.12, 2.0, 809)                                   # One Astor Plaza / Times Square's towers
box(4.40, 1.45, 850)                                   # 30 Rockefeller Plaza, end on
taper(4.46, 1.4, 650, 0.12, 1050)                     # 53 West 53rd, the tapering point
box(4.76, 0.9, 800); taper(4.76, 0.9, 800, 0.12, 1428, lean=1.0)                                 # 111 West 57th, stepping back on its south side
box(4.80, 1.2, 1004)                                  # One57
stack(4.84, [(1.7, 300), (1.4, 1300), (1.2, 1450), (0.9, 1550)])  # Central Park Tower: the cantilevered base, the highest roof
box(4.89, 1.1, 952)                                   # 220 Central Park South

# ---- the low blocks' own landmarks, west side ----
box(1.55, 1.6, 454)                                   # the Dominick, alone over SoHo
box(2.02, 1.2, 275); box(2.07, 1.2, 275); box(2.12, 1.2, 275)                                      # NYU's Silver Towers
stack(2.35, [(1.8, 260), (1.0, 340)])                 # One Fifth Avenue
box(3.07, 3.2, 220)                                   # London Terrace
box(3.15, 1.0, 480)                                   # the Chelsea Stratus
stack(4.90, [(1.2, 480)]); taper(4.90, 0.8, 480, 0.12, 560, mt='VG')                                        # the Sherry-Netherland's needle
stack(4.96, [(1.4, 440)]); taper(4.96, 1.2, 440, 0.4, 525, mt='VG')                                         # the Pierre's copper roof
stack(5.70, [(1.2, 330)]); taper(5.70, 0.8, 330, 0.12, 426, mt='GD')                                        # the Carlyle

# ================= depth 1: the middle of the island =================
D = '1'
fill(-0.03, 0.75, 330, 640, mats=(('LS', 0.3), ('G', 0.26), ('GR', 0.16), ('BB', 0.16), ('D', 0.12)))   # the Financial District
fill(0.75, 1.10, 130, 300, mats=(('RB', 0.36), ('BB', 0.24), ('LS', 0.2), ('GR', 0.12), ('BR', 0.08)))   # the Civic Center, Chinatown
fill(1.10, 2.90, 60, 170, 1.0, 2.4, mats=(('RB', 0.52), ('BR', 0.2), ('BB', 0.16), ('WB', 0.06), ('G', 0.06)))   # the Lower East Side, the East Village, Gramercy's low blocks
fill(2.90, 3.90, 250, 520, mats=(('LS', 0.28), ('BB', 0.24), ('RB', 0.2), ('WB', 0.14), ('G', 0.14)))   # Madison Square, Murray Hill
fill(3.90, 4.95, 430, 760, mats=(('G', 0.4), ('LS', 0.2), ('WB', 0.14), ('D', 0.1), ('BB', 0.08), ('CC', 0.08)))   # Midtown East
fill(4.95, 5.80, 240, 420, mats=(('WB', 0.3), ('BB', 0.26), ('RB', 0.2), ('LS', 0.16), ('G', 0.08)))   # the Upper East Side
stack(0.33, [(2.3, 700), (1.6, 800)]); taper(0.33, 1.6, 800, 0.2, 900, mt='VG'); spire(0.33, 900, 927)      # 40 Wall Street: the green pyramid
stack(0.38, [(2.0, 650), (1.4, 800), (0.8, 880)]); spire(0.38, 880, 952)                           # 70 Pine: the needle
box(0.43, 2.3, 813)                                   # 28 Liberty
stack(0.70, [(1.3, 600), (0.8, 720)]); taper(0.70, 0.8, 720, 0.1, 792, mt='VG')                    # the Woolworth Building, its green copper roof
stack(0.74, [(1.8, 800), (1.3, 870)])                 # 8 Spruce Street
box(0.82, 1.6, 580)                                   # the Municipal Building
stack(0.27, [(1.6, 560), (1.0, 680), (0.6, 741)])     # 20 Exchange Place
box(0.55, 1.5, 800)                                   # 130 William
box(0.61, 1.0, 758)                                   # 19 Dutch
box(3.34, 0.7, 860)                                   # 262 Fifth Avenue
box(3.40, 0.8, 673)                                   # 277 Fifth Avenue
stack(4.17, [(1.6, 480)]); taper(4.17, 0.9, 480, 0.2, 565, mt='GD')                                         # the Helmsley Building's cupola
stack(4.22, [(2.0, 650), (1.3, 755)])                 # 383 Madison
box(4.385, 1.8, 540); box(4.37, 0.5, 625); box(4.40, 0.5, 625)                                     # the Waldorf Astoria's twin tops
stack(4.43, [(1.0, 520), (0.7, 600)]); taper(4.43, 0.7, 600, 0.15, 640, mt='OB')                            # 570 Lexington's gothic crown
box(4.63, 1.3, 647)                                   # 550 Madison
stack(4.66, [(1.4, 600), (1.1, 760), (0.9, 897)])     # 425 Park Avenue
box(4.735, 1.4, 664)                                  # Trump Tower
box(4.82, 2.2, 705)                                   # the GM Building
box(1.05, 1.8, 433)                                   # Confucius Plaza
box(3.03, 0.8, 618)                                   # One Madison
stack(3.07, [(1.4, 500)]); taper(3.07, 1.4, 500, 0.3, 660, mt='MB'); spire(3.07, 660, 700, 0.18)            # the Met Life clock tower
box(3.12, 0.9, 777)                                   # Madison Square Park Tower
stack(3.22, [(2.6, 330), (1.6, 488)]); taper(3.22, 1.42, 488, 0.32, 572, mt='GD'); box(3.22, 0.3, 590); taper(3.22, 0.28, 590, 0.03, 615, mt='GD')   # New York Life (user 2026-12-05 photos): the wide lower block, the tower, its gold pyramid, the Gothic lantern and its gilded spirelet
for u_ in (-0.68, 0.0, 0.68): taper(3.22 + u_ / 39.0, 0.2, 488, 0.02, 512, mt='GD')                                # the gilded pinnacles at its corners and the middle of the face
stack(3.62, [(4.0, 90), (3.3, 300), (2.6, 380), (2.15, 930), (1.8, 1010), (1.4, 1050)]); [crown(3.62, w_, 1050, h_, 'AL') for w_, h_ in ((0.95, 1056), (0.64, 1090), (0.58, 1130), (0.5, 1170), (0.42, 1205), (0.34, 1232), (0.4, 1246))]   # the 86th-floor deck, the mooring mast tapering smoothly, and its round lantern cap at the top (the photos); spire(3.62, 1250, 1454, 0.36, sides=0.62)   # the Empire State Building
# One Vanderbilt (user 2026-12-05: "this building is still lacking detail"): it was one smooth wedge with no floors. It is four interlocking glass shafts that step back as they rise,
#  each setback a sloped glass shoulder, on a terracotta base, ending in a tapered open crown and the spire; its floors show as light spandrel bands
crown(3.95, 2.8, 0, 120, 'TC', 'p')                                                                         # the terracotta base along Vanderbilt Avenue
for w0_, h0_, w1_, h1_ in ((2.8, 120, 2.55, 620), (2.4, 680, 2.1, 940), (1.95, 1000, 1.6, 1160)):
    box(3.95, w0_, h1_ if False else h0_); box(3.95, w1_, h1_)                                              # each shaft, a little narrower than the one under it
def shoulder(mi, w0, w1, h0, h1):   # a sloped glass shoulder at a setback: only the two side slivers slope, the shaft above carries on in the middle
    c = X(mi); k = WF(mi); a0, a1 = w0 * k / 2, w1 * k / 2
    put(c - a0, c + a0, lambda x: h0 + (h1 - h0) * max(0.0, min(1.0, (a0 - abs(x - c)) / max(1e-6, a0 - a1))))
    for sg in (-1, 1): roofs[D].append(([(c + sg * a0, h0), (c + sg * a1, h1), (c + sg * a1, h0)], 'GS'))
shoulder(3.95, 2.55, 2.4, 620, 700); shoulder(3.95, 2.1, 1.95, 940, 1010)                                  # the sloped glass shoulders at the setbacks
taper(3.95, 1.6, 1160, 1.15, 1300, lean=0.4)                                                                 # the tapered crown
spire(3.95, 1300, 1401, 0.3, sides=0.4)
stack(4.01, [(1.6, 780)]); [crown(4.01, w_, h0_, h_, 'NI', arch=0.85) for w_, h0_, h_ in ((1.4, 780, 836), (1.2, 812, 874), (1.0, 850, 904), (0.75, 884, 928), (0.5, 912, 948))]   # each tier an arch (the photos); spire(4.01, 945, 1046, 0.3, sides=0.3)   # the Chrysler Building
box(4.07, 2.0, 808)                                   # the MetLife Building: its long faces look north and south, so from the east it is seen end on
stack(4.30, [(2.6, 900), (2.0, 1100), (1.5, 1250), (1.0, 1388)])                                   # 270 Park Avenue (2025)
box(4.53, 2.2, 762); slant(4.53, 2.2, 800, 915, hb=762)   # the Citigroup Center (user 2026-12-05 photos): white aluminum bands of ribbon windows up to a solid crown, its roof cut on the slant
if D != 'j': _c = X(4.53); _k = WF(4.53); roofs[D].append(([(_c + 0.25 * _k, 772), (_c + 0.25 * _k, 786), (_c + 0.85 * _k, 786), (_c + 0.85 * _k, 772)], 'D'))   # the dark slot in the crown's face
box(4.60, 1.3, 628)                                   # the Lipstick Building's block
box(4.70, 1.3, 1396)                                  # 432 Park Avenue, the square pencil
box(4.88, 1.6, 806)                                   # the Bloomberg Tower
box(4.93, 0.7, 781)                                   # 520 Park Avenue

# ---- the low blocks' own landmarks, mid-island ----
box(0.86, 1.4, 240); box(0.91, 1.4, 240)              # Chatham Towers
box(1.58, 1.3, 205); box(1.63, 1.3, 205); box(1.68, 1.3, 205); box(1.73, 1.3, 205)                 # the Seward Park co-ops, four slabs
box(1.86, 0.9, 210); box(1.92, 1.0, 240)              # the Hotel on Rivington, the Ludlow
box(2.00, 1.2, 190); box(2.05, 1.2, 190); box(2.10, 1.2, 190); box(2.15, 1.2, 190)                 # Village View, down First Avenue
box(2.36, 1.3, 200)                                   # 51 Astor Place
stack(2.60, [(2.2, 300)]); taper(2.585, 0.6, 300, 0.1, 345); taper(2.615, 0.6, 300, 0.1, 345)      # the Zeckendorf Towers' pyramid tops
stack(2.66, [(1.6, 330), (0.9, 420)]); taper(2.66, 0.9, 420, 0.2, 476, mt='LS')                             # the Con Edison Building's clock tower and lantern
box(3.30, 1.6, 300); box(3.46, 1.2, 330)              # Kips Bay Court, the Future
box(3.50, 2.6, 210)                                   # Kips Bay Towers
box(5.10, 1.0, 490)                                   # the Royale
stack(5.35, [(1.4, 480), (0.9, 623)])                 # Trump Palace, the tallest thing on the Upper East Side

# ================= depth 2: the East River's edge =================
D = '2'
fill(-0.03, 0.70, 180, 420, mats=(('RB', 0.3), ('G', 0.26), ('BB', 0.2), ('GR', 0.14), ('LS', 0.1)))   # South Street, the Seaport's blocks
fill(0.70, 2.55, 120, 215, 1.4, 2.6, mats=(('RB', 0.62), ('BR', 0.26), ('BB', 0.12)))   # the river-front housing: Smith, LaGuardia, Baruch, Wald, Riis, slab after slab
fill(2.55, 3.00, 120, 135, 1.6, 2.2, mats=(('RB', 1.0),))  # Stuyvesant Town and Peter Cooper Village: one height, block after block
# THE EAST RIVER GENERATING STATION (user 2026-12-05, a photo from the river: "same here"): Con Edison's plant on the FDR at 14th Street: brick halls and a pale turbine
#  house, and four tan concrete stacks with sooty dark tops, the two to the north the tallest. (Heights read off the photo against the ~150-ft halls; approximate.)
for mi_, w_, h_, m_ in ((2.40, 2.6, 110, 'RB'), (2.44, 2.2, 150, 'RB'), (2.48, 1.6, 120, 'SG'), (2.52, 2.4, 140, 'RB')): box(mi_, w_, h_, 'p', m_)
ER_STACKS = ((2.425, 300), (2.45, 310), (2.485, 350), (2.51, 360))
for mi_, h_ in ER_STACKS:
    c_ = X(mi_); w_ = 0.42 * WF(mi_); put(c_ - w_ / 2, c_ + w_ / 2, lambda q, h_=h_: h_)
    crown(mi_, 0.42, 120, h_ - 22, 'ST', 'n'); crown(mi_, 0.42, h_ - 22, h_, 'SK', 'n')
fill(3.00, 3.90, 170, 330, mats=(('RB', 0.3), ('WB', 0.26), ('BB', 0.22), ('BR', 0.12), ('G', 0.1)))   # Kips Bay, the First Avenue hospitals' low wings
fill(3.90, 4.20, 200, 330)             # Tudor City and the UN's lawn (kept low, so the Secretariat stands clear)
fill(4.20, 4.95, 260, 480, mats=(('BB', 0.3), ('WB', 0.26), ('RB', 0.2), ('LS', 0.14), ('G', 0.1)))   # Beekman and Sutton Place
fill(4.95, 5.80, 220, 400, mats=(('WB', 0.34), ('BB', 0.26), ('RB', 0.24), ('BR', 0.16)))   # York Avenue: the hospitals, the river-front towers
box(0.07, 2.2, 640)                                   # One New York Plaza, at the island's tip
box(0.27, 3.6, 687)                                   # 55 Water Street, the wide slab on the river
box(1.12, 2.6, 847)                                   # One Manhattan Square, the glass tower at the Manhattan Bridge
box(1.55, 1.2, 300); box(1.72, 1.4, 285)              # Essex Crossing, the Seward Park towers
box(3.22, 2.2, 370)                                   # Waterside Plaza
box(3.42, 2.4, 420)                                   # Bellevue and NYU Langone
box(3.67, 0.9, 540); box(3.70, 0.9, 470)              # the American Copper Buildings, the bent pair
box(3.80, 1.4, 550)                                   # the Corinthian
box(4.15, 2.1, 505)                                   # the UN Secretariat, broadside to the river
box(4.21, 1.0, 861)                                   # Trump World Tower
box(4.62, 0.9, 712)                                   # 252 East 57th
box(0.345, 1.8, 745)                                  # 60 Wall Street
box(0.47, 0.8, 670)                                   # 161 Maiden Lane, on the river
box(3.88, 1.2, 460)                                   # 685 First Avenue
box(4.195, 1.4, 505)                                  # One and Two UN Plaza, the green slabs
box(4.80, 0.9, 847)                                   # Sutton 58
box(5.20, 0.9, 520); box(5.45, 1.0, 560)              # two Upper East Side towers

f = lambda v: ('%.2f' % v).rstrip('0').rstrip('.')
RI_BASE = BASE + 2.5                                # Roosevelt Island's shore: nearer still, so lower in the picture than any of Manhattan's
def path(d, shift):
    p = profs[d]; pts = []; last = None; base = RI_BASE if d == '3' else BASE
    for i in range(N):
        bx = base + (sh(XL + i * STEP) if d == '2' else 0.0)
        y = round(bx - p[i] / FPU, 2) if (d != '3' or p[i] > 0) else 210.0; x = round(XL + i * STEP + shift, 2)
        if last is None: pts.append((x, y))
        elif y != last: pts.append((x, last)); pts.append((x, y))
        last = y
    pts.append((round(XR + shift, 2), last))
    bot = RI_BASE + 0.3 if d == '3' else 210; pts = [(x, min(y, bot)) for x, y in pts]
    dd = 'M%s %s L%s %s' % (f(XL + shift), f(bot), f(XL + shift), f(pts[0][1])) + ''.join(' L%s %s' % (f(x), f(y)) for x, y in pts[1:]) + ' L%s %s Z' % (f(XR + shift), f(bot))
    pid = 'ghSk%s%s' % ('L' if shift == 0 else 'R', d)
    out = '<path id="%s" data-depth="%s" d="%s" fill="rgba(12,15,25,.96)"/>' % (pid, d, dd)
    if d in '0123':   # TEXTURE AND SHADING (v9; user: "lets give the city real texture and shading now"): over the layer, clipped to its own outline, a masonry grain (the page's
        # ghTex pattern) and a shadow that gathers toward the street (ghAO); the facades' glass washes are drawn after, so glass stays smooth
        out += '<clipPath id="%sc"><use href="#%s"/></clipPath>' % (pid, pid)
        for kind in ('tex', 'ao'): out += '<rect data-%s="%s" clip-path="url(#%sc)" x="%s" y="70" width="%s" height="54" fill="none"/>' % (kind, d, pid, f(XL + shift), f(XR - XL))
    return out
def facades(d, shift):
    """each column of the depth belongs to the tallest facade standing on it; runs of one owner become one rectangle, set in a little from the building's edges and its top.
    The rect is written with a translate to the building's own corner, so its window pattern starts at that corner and not on one grid shared by the whole city"""
    F = facs[d]; base = RI_BASE if d == '3' else BASE; own = [-1] * N; glares = []
    hsh = lambda v: (__import__('math').sin(v * 12.9898) * 43758.5453) % 1.0
    for n, (x0, x1, h, st, mt) in enumerate(F):
        for i in range(max(0, int((x0 - XL) / STEP) + 1), min(N - 1, int((x1 - XL) / STEP)) + 1):
            if own[i] < 0 or F[own[i]][2] < h: own[i] = n
    out = []; i = 0
    while i < N:
        if own[i] < 0: i += 1; continue
        k = i
        while k + 1 < N and own[k + 1] == own[i]: k += 1
        x0, x1, h, st, mt = F[own[i]]; mt = {'B': 'RB', 'C': 'CC', 'S': 'AL', 'K': 'CU', 'M': 'LS'}.get(mt, mt); a = XL + i * STEP + 0.09; b = XL + k * STEP + STEP - 0.09; lb = base + (min(sh(a), sh(b)) if d == '2' else 0.0); top = lb - h / FPU + 0.3; ht = (lb - 0.12) - top
        if 0.08 <= b - a < 0.3 and ht >= 0.8 and b > 0 and a < 220:   # a sliver (a setback's shoulder): too narrow for windows, but it is still made of what the tower is made of
            out.append('<rect data-m="%s"%s x="%s" y="%s" width="%s" height="%s" fill="none"/>' % (mt, ' data-z="0"' if d == '0' else '', f(a + shift - 0.09), f(top - 0.3), f(b - a + 0.18), f(ht + 0.42)))
        if b - a >= 0.3 and ht >= 0.8 and b > 0 and a < 220:
            ox, oy = x0 + shift, top
            zz = ' data-z="0"' if d == '0' else ''
            if True: out.append('<rect data-m="%s"%s x="%s" y="%s" width="%s" height="%s" fill="none"/>' % (mt, zz, f(a + shift - 0.09), f(top - 0.3), f(b - a + 0.18), f(ht + 0.42)))
            if mt in GLASS:   # GLASS: over the body's color go what it mirrors (x: the page's reflection tile, broken up pane by pane), a diagonal sheen and a bright edge toward the light
                gx, gy, gw, gh = a + shift - 0.09, top - 0.3, b - a + 0.18, ht + 0.42
                out.append('<rect data-g="x" transform="translate(%s %s)" x="0" y="0" width="%s" height="%s" fill="none"/>' % (f(gx), f(gy), f(gw), f(gh)))
                out.append('<rect data-g="s" x="%s" y="%s" width="%s" height="%s" fill="none"/>' % (f(gx), f(gy), f(gw), f(gh)))
                out.append('<rect data-g="l" x="%s" y="%s" width="%s" height="%s" fill="none"/>' % (f(gx), f(gy), f(min(0.1, gw * 0.14)), f(gh)))
                if h >= 480 and (b - a) >= 0.7 and hsh(n * 3.7 + i) < 0.3: glares.append((gx + gw / 2, gy, gy + gh, gw))
            out.append('<rect data-f="%s" transform="translate(%s %s)" x="%s" y="0" width="%s" height="%s" fill="none"/>' % (st, f(ox), f(oy), f(a + shift - ox), f(b - a), f(ht)))
            if mt not in GLASS and (b - a) >= 0.9: out.append('<rect data-g="k" x="%s" y="%s" width="%s" height="0.11" fill="none"/>' % (f(a + shift - 0.09), f(top - 0.3), f(b - a + 0.18)))   # the parapet catching the light
            # THE SHADOWED SIDE (v8, from the user's sunrise video: every tower shows a lit front and a dark flank): a strip down the right of every facade, which the page darkens
            sw_ = max(0.12, min(0.55, (b - a) * 0.2)); out.append('<rect data-g="r" x="%s" y="%s" width="%s" height="%s" fill="none"/>' % (f(b + shift + 0.09 - sw_), f(top - 0.3), f(sw_), f(ht + 0.42)))
        i = k + 1
    for x0, x1, h0, h1, st, mt in sorted(crowns[d], key=lambda q: q[3]):
        lb = base + (sh((x0 + x1) / 2) if d == '2' else 0.0); yt, yb = lb - h1 / FPU, lb - h0 / FPU
        out.append('<rect data-m="%s"%s x="%s" y="%s" width="%s" height="%s" fill="none"/>' % (mt, ' data-z="0"' if d == '0' else '', f(x0 + shift), f(yt), f(x1 - x0), f(yb - yt)))
        if x1 - x0 >= 0.5: out.append('<rect data-f="%s" transform="translate(%s %s)" x="0.08" y="0.12" width="%s" height="%s" fill="none"/>' % (st, f(x0 + shift), f(yt), f(x1 - x0 - 0.16), f(max(0.1, yb - yt - 0.12))))
    if d == '0':
        c = X(0.58) + shift; k = WF(0.58); wb, wt = 2.6 * k, 1.85 * k; yb, yt = base - 186 / FPU, base - 1368 / FPU
        out.append('<path data-gf="a" d="M%s %s L%s %s L%s %s Z"/>' % (f(c - wb / 2), f(yb), f(c), f(yt), f(c + wb / 2), f(yb)))
        out.append('<path data-gf="b" d="M%s %s L%s %s L%s %s Z M%s %s L%s %s L%s %s Z"/>' % (f(c - wb / 2), f(yb), f(c - wt / 2), f(yt), f(c), f(yt), f(c + wb / 2), f(yb), f(c + wt / 2), f(yt), f(c), f(yt)))
    for pts, mt in roofs[d]:
        bb = base + (sh(pts[0][0]) if d == '2' else 0.0)
        out.append('<path data-m="%s"%s d="%s"/>' % (mt, ' data-z="0"' if d == '0' else '', 'M' + ' L'.join('%s %s' % (f(x + shift), f(bb - hh / FPU)) for x, hh in pts) + ' Z'))
    for cx, gt, gb, gw in glares:
        for kind in ('b', 'c', 'h', 'v'): out.append('<ellipse data-gl="%s" data-t="%s" data-b="%s" data-w="%s" cx="%s" cy="%s" rx="0" ry="0" fill="none"/>' % (kind, f(gt), f(gb), f(gw), f(cx), f(gt)))
    return ''.join(out)

# ================= THE WATERFRONT (v4) =================
def poly(pts, shift): return 'M' + ' L'.join('%s %s' % (f(x + shift), f(y)) for x, y in pts) + ' Z'
def el(depth, d, stroke=None): return ('<path data-depth="%s" data-sw="%s" d="%s" fill="none" stroke="rgba(12,15,25,.96)" stroke-width="%s" stroke-linecap="round" stroke-linejoin="round"/>' % (depth, stroke, d, stroke)) if stroke else ('<path data-depth="%s" fill-rule="evenodd" d="%s" fill="rgba(12,15,25,.96)"/>' % (depth, d))
def shoreline(a=0.0):                                # the water's edge as points, left to right
    return [(XL + i * 0.5, BASE + sh(XL + i * 0.5) + a) for i in range(int((XR - XL) / 0.5) + 1)]
def water(shift): pts = shoreline(0.0); return el('w', poly(pts + [(XR, 210), (XL, 210)], shift))
def coast(shift):
    """the bulkhead: a low wall along the whole shore, with the piers that stand out from it (nearer, so lower): Pier 11, the Seaport's piers and Pier 17's shed, Piers 35 and 36,
    the Con Edison dock, the 23rd Street marina, the 34th Street ferry landing and heliport, the 60th Street heliport"""
    top = shoreline(-0.34); d = poly(top + [(x, y + 0.5) for x, y in reversed(top)], shift)
    for mi, w, hft, drop in ((0.22, 1.6, 22, 0.55), (0.50, 1.2, 20, 0.6), (0.56, 2.2, 62, 0.75), (0.62, 1.0, 18, 0.55), (1.20, 2.4, 26, 0.6), (1.30, 1.8, 30, 0.6), (2.62, 1.6, 24, 0.5),
                             (3.05, 2.6, 16, 0.6), (3.60, 1.8, 28, 0.6), (3.66, 1.6, 14, 0.5), (4.88, 1.4, 14, 0.5)):
        c = X(mi); b = BASE + sh(c) + drop; d += ' ' + poly([(c - w / 2, b), (c - w / 2, b - hft / FPU), (c + w / 2, b - hft / FPU), (c + w / 2, b)], shift)
    return el('c', d)
def fdr(shift):
    """THE FDR DRIVE (v5; user: "improve the bridges and FDR drive more"). Along the whole shore, built the way each stretch is built:
       the Battery to Jackson St   the South Street viaduct: a deck with a parapet on capped columns, the lower street under it, lamp posts along it
       Jackson St to 23rd          at the water's edge behind East River Park: a low road, its lamps, and the three footbridges that cross it to the park
       23rd to 30th                at grade past Stuyvesant Cove and Waterside Plaza, which stands on its own platform over the water
       30th to 42nd                a viaduct again, climbing to the UN
       42nd to 48th                under the UN's deck: a wall with the roadway's openings in it
       48th to 53rd                at grade under Beekman Place
       53rd to 60th                under Sutton Place's apartment houses: a wall with openings
       60th north                  at grade below the hospitals and the John Finley Walk"""
    fills = ''; lines = ''; thin = ''
    top = lambda x: BASE + sh(x) - 0.34                # the bulkhead's top
    def band(m0, m1, up, th):                           # a deck: a filled band `up` over the bulkhead, `th` thick
        nonlocal fills; xs = []; x = X(m0)
        while x < X(m1): xs.append(x); x += 0.5
        xs.append(X(m1)); a = [(x, top(x) - up - th) for x in xs]; fills += ' ' + poly(a + [(x, y + th) for x, y in reversed(a)], shift); return xs
    def lamps(m0, m1, up, every):
        nonlocal thin; x = X(m0) + every / 2
        while x < X(m1): y = top(x) - up; thin += ' M%s %s L%s %s L%s %s' % (f(x + shift), f(y), f(x + shift), f(y - 0.42), f(x + 0.16 + shift), f(y - 0.42)); x += every
    def viaduct(m0, m1, up):
        nonlocal fills, lines; xs = band(m0, m1, up, 0.17)
        lines += ' M' + ' L'.join('%s %s' % (f(x + shift), f(top(x) - up - 0.26)) for x in xs)                   # the parapet rail
        x = X(m0) + 0.4
        while x < X(m1):                                # a column and its cap beam
            fills += ' ' + poly([(x - 0.07, top(x) - up), (x - 0.07, top(x) + 0.02), (x + 0.07, top(x) + 0.02), (x + 0.07, top(x) - up)], shift) + ' ' + poly([(x - 0.2, top(x) - up - 0.01), (x - 0.2, top(x) - up + 0.07), (x + 0.2, top(x) - up + 0.07), (x + 0.2, top(x) - up - 0.01)], shift); x += 0.85
        lamps(m0, m1, up + 0.17, 1.7)
    def grade(m0, m1):
        nonlocal lines; xs = band(m0, m1, 0.0, 0.07); lines += ' M' + ' L'.join('%s %s' % (f(x + shift), f(top(x) - 0.2)) for x in xs); lamps(m0, m1, 0.07, 2.3)
    def wall(m0, m1, up, every, ow, oh):                # a deck's face with openings (evenodd holes)
        nonlocal fills; xs = band(m0, m1, 0.0, 0.0); a = [(x, top(x) - up) for x in xs]; d = poly(a + [(x, top(x) + 0.02) for x in reversed(xs)], shift); x = X(m0) + every / 2
        while x < X(m1) - ow: d += ' ' + poly([(x - ow / 2, top(x) - 0.04), (x - ow / 2, top(x) - 0.04 - oh), (x + ow / 2, top(x) - 0.04 - oh), (x + ow / 2, top(x) - 0.04)], shift); x += every
        fills += ' ' + d
    viaduct(0.03, 1.58, 0.62); grade(1.58, 2.98); grade(2.98, 3.42); viaduct(3.42, 3.98, 0.6); wall(3.98, 4.32, 0.85, 0.62, 0.34, 0.42); grade(4.32, 4.58); wall(4.58, 4.86, 1.0, 0.8, 0.4, 0.46); grade(4.86, 5.85)
    for mi in (1.74, 2.06, 2.38):                       # East River Park's footbridges: Delancey, 6th and 10th Streets
        x = X(mi); y = top(x) - 0.1; lines += ' M%s %s Q%s %s %s %s' % (f(x - 1.0 + shift), f(y), f(x + shift), f(y - 0.75), f(x + 1.0 + shift), f(y))
        for q in (-0.5, 0, 0.5): thin += ' M%s %s L%s %s' % (f(x + q + shift), f(y - (0.37 if q == 0 else 0.28)), f(x + q + shift), f(y + 0.02))
    # Waterside Plaza's platform, standing in the river on piles outboard of the drive
    a, b = X(3.165), X(3.275); yb = BASE + sh((a + b) / 2) + 0.42
    fills += ' ' + poly([(a, yb - 0.5), (a, yb - 0.3), (b, yb - 0.3), (b, yb - 0.5)], shift)
    x = a + 0.2
    while x < b: fills += ' ' + poly([(x - 0.05, yb - 0.3), (x - 0.05, yb), (x + 0.05, yb), (x + 0.05, yb - 0.3)], shift); x += 0.45
    # the Battery Maritime Building at the island's tip: three arched ferry slips under a long roof
    c = X(0.015); b0 = BASE + sh(c) + 0.3; w = 3.0; h = 78 / FPU; d = poly([(c - w / 2, b0), (c - w / 2, b0 - h), (c + w / 2, b0 - h), (c + w / 2, b0)], shift)
    for q in (-1, 0, 1):
        ax = c + q * w * 0.3; aw = w * 0.11; d += ' ' + poly([(ax - aw, b0), (ax - aw, b0 - h * 0.5), (ax - aw * 0.6, b0 - h * 0.72), (ax, b0 - h * 0.8), (ax + aw * 0.6, b0 - h * 0.72), (ax + aw, b0 - h * 0.5), (ax + aw, b0)], shift)
    fills += ' ' + d
    return el('c', fills.strip()) + el('f', lines.strip(), 0.11) + el('f', thin.strip(), 0.06)
def trees(m0, m1, basefn, lo, hi, seed, shift, gap=(0.45, 0.9)):
    """a tree line as one filled shape: round crowns of uneven size on short trunks"""
    tr = random.Random(seed); x = X(m0); pts = []; first = None
    while x < X(m1):
        r = tr.uniform(0.3, 0.55); h = tr.uniform(lo, hi) / FPU; b = basefn(x)
        if first is None: first = (x - r, b)
        for q in range(0, 9): a = 3.14159 * (1 - q / 8.0); pts.append((x + r * __import__('math').cos(a), b - h * 0.45 - h * 0.55 * __import__('math').sin(a)))
        last = (x + r, b); x += tr.uniform(*gap)
    return el('g', poly([first] + pts + [last], shift)) if pts else ''
def greens(shift):
    mb = lambda x: BASE + sh(x) - 0.3
    return (trees(1.60, 2.56, mb, 30, 48, 11, shift)               # East River Park, a mile and a half of London planes
            + trees(2.80, 2.98, mb, 24, 36, 12, shift)             # Stuyvesant Cove
            + trees(4.02, 4.30, lambda x: mb(x) - 0.85, 26, 40, 13, shift)   # the UN's garden, on its deck
            + trees(5.30, 5.85, mb, 26, 42, 14, shift))            # the John Finley Walk
def ri_greens(shift):
    rb = lambda x: RI_BASE - 0.28
    return trees(4.30, 4.47, rb, 26, 40, 21, shift) + trees(4.74, 4.90, rb, 24, 38, 22, shift, (0.6, 1.1)) + trees(5.12, 5.24, rb, 24, 40, 23, shift) + trees(5.52, 5.70, rb, 26, 44, 24, shift)

# ---- THE BRIDGES (v4; user: "add bridge points", then "improve the bridges"). Each East River suspension bridge is its two towers and what hangs between them. The Manhattan
# tower stands at the shore; the far-shore tower is nearer the viewer, so it is drawn half again as large, standing in the water lower in the picture and to the left. Towers are
# filled shapes with their real openings (the Brooklyn Bridge's two pointed arches, the Manhattan and Williamsburg bridges' braced steel legs); the main cables, the hangers and the
# deck are lines.
BL = []   # the bridges' night lights (x, y, kind), filled by bridges() for lights(): 'n' a necklace lamp on a cable or chord, 'r' a red light on a tower top
def elm(mat, d): return '<path data-m="%s" fill-rule="evenodd" d="%s"/>' % (mat, d) if d.strip() else ''
def ell(key, d, sw): return ('<path data-depth="b" data-bc="%s" data-sw="%s" d="%s" fill="none" stroke="rgba(12,15,25,.96)" stroke-width="%s" stroke-linecap="round" stroke-linejoin="round"/>' % (key, sw, d, sw)) if d.strip() else ''
import math as _m
def tower(kind, cx, base, S):
    """EACH BRIDGE'S OWN TOWER (v12; user 2026-12-05: "manhattan and williamsburg bridges look the same, they dont in real life, each bridge should match its real one"), as it
    faces along the roadway:
      B  the Brooklyn Bridge, 1883: granite, in three stages stepping in as it rises, a heavy cornice, two tall pointed arches over the roadways
      M  the Manhattan Bridge, 1909: slender steel, four thin legs on a stone pier, braced, crowned with an arch and four ball finials
      W  the Williamsburg Bridge, 1903: plain steel on a stone pier, its legs splayed wide at the foot, heavily cross-braced, a flat cap and no ornament"""
    H = {'B': 276, 'M': 336, 'W': 335}[kind] * S / FPU; dk = 135 * S / FPU
    R = lambda x0, y0, x1, y1: [(x0, y0), (x0, y1), (x1, y1), (x1, y0)]
    steel = []; stone = []; br = []
    if kind == 'B':
        w = 2.0 * S; L = [(-0.56, 0), (-0.56, 0.30), (-0.50, 0.30), (-0.50, 0.62), (-0.45, 0.62), (-0.45, 0.92), (-0.53, 0.92), (-0.53, 1.0)]
        stone.append([(cx + a * w, base - H * b) for a, b in L] + [(cx - a * w, base - H * b) for a, b in reversed(L)])
        for sg in (-1, 1):
            ax = cx + sg * w * 0.215; aw = w * 0.125
            stone.append([(ax - aw, base - dk), (ax - aw, base - H * 0.70), (ax - aw * 0.55, base - H * 0.80), (ax, base - H * 0.87), (ax + aw * 0.55, base - H * 0.80), (ax + aw, base - H * 0.70), (ax + aw, base - dk)])
        for fr in (0.30, 0.62, 0.92): br.append((cx - w * 0.5, base - H * fr, cx + w * 0.5, base - H * fr))
    elif kind == 'M':
        w = 1.8 * S; lw = w * 0.135; pier = 0.10   # v13 ("the bridges still look flimsy"): every member about half again as heavy
        stone.append([(cx - w * 0.72, base), (cx - w * 0.64, base - H * pier), (cx + w * 0.64, base - H * pier), (cx + w * 0.72, base)])
        for o in (-0.5, -0.17, 0.17, 0.5): steel.append(R(cx + o * w - lw / 2, base - H * pier, cx + o * w + lw / 2, base - H))
        for fr in (0.41, 0.62, 0.80, 0.95): steel.append(R(cx - w * 0.5, base - H * fr, cx + w * 0.5, base - H * fr - 0.2 * S))
        steel.append(R(cx - w * 0.17, base - H * 0.62, cx + w * 0.17, base - H * 0.95))                  # the plated panel between the middle legs
        arc = lambda ry, n=14: [(cx - w * 0.54 * _m.cos(_m.pi * q / n), base - H - ry * _m.sin(_m.pi * q / n)) for q in range(n + 1)]
        steel.append(arc(0.6 * S) + list(reversed(arc(0.3 * S))))                                    # the arched crown
        for o in (-0.5, -0.17, 0.17, 0.5):                                                               # the ball finials
            yy = base - H - (0.18 if abs(o) > 0.3 else 0.66) * S; steel.append([(cx + o * w + 0.17 * S * _m.cos(_m.tau * q / 10), yy + 0.17 * S * _m.sin(_m.tau * q / 10)) for q in range(10)])
            steel.append(R(cx + o * w - 0.03 * S, yy, cx + o * w + 0.03 * S, yy + 0.2 * S))
        for a, b2 in ((0.62, 0.80), (0.80, 0.95)):
            for o0, o1 in ((-0.5, -0.17), (-0.17, 0.17), (0.17, 0.5)):
                br.append((cx + o0 * w, base - H * a, cx + o1 * w, base - H * b2)); br.append((cx + o1 * w, base - H * a, cx + o0 * w, base - H * b2))
    else:
        w = 2.0 * S; pier = 0.09; hw = lambda fr: w * (0.64 - 0.28 * max(0.0, (fr - pier)) / (1 - pier)); lt = w * 0.18
        stone.append([(cx - w * 0.74, base), (cx - w * 0.68, base - H * pier), (cx + w * 0.68, base - H * pier), (cx + w * 0.74, base)])
        for sg in (-1, 1): steel.append([(cx + sg * hw(pier), base - H * pier), (cx + sg * (hw(pier) - lt), base - H * pier), (cx + sg * (hw(1) - lt), base - H), (cx + sg * hw(1), base - H)])
        FR = (0.24, 0.40, 0.55, 0.70, 0.85, 0.98)
        for fr in FR: steel.append(R(cx - hw(fr), base - H * fr, cx + hw(fr), base - H * fr - 0.2 * S))
        steel.append(R(cx - hw(1) - 0.14 * S, base - H - 0.24 * S, cx + hw(1) + 0.14 * S, base - H))        # the flat cap, the saddles' housing
        for a, b2 in zip(FR, FR[1:]):
            br.append((cx - hw(a), base - H * a, cx + hw(b2), base - H * b2)); br.append((cx + hw(a), base - H * a, cx - hw(b2), base - H * b2))
    return steel, stone, br, H, dk
BRIDGES = [('B', 0.80, -5.2), ('M', 1.07, -4.4), ('W', 1.95, -4.8)]      # Brooklyn, Manhattan, Williamsburg: the mile of the Manhattan tower, how far left (units) the near tower stands
PAINT = {'B': 'XB', 'M': 'XM', 'W': 'XW'}                                 # each in its own paint: the Brooklyn's tan, the Manhattan's blue, the Williamsburg's gray
def bridges(shift):
    """THE BRIDGES. Each East River suspension bridge is its two towers and what hangs between them; the Manhattan tower stands at the shore, the far-shore tower nearer the viewer
    (half again as large, in the water, to the left). What differs between them, as in life:
      Brooklyn      four cables and, with the hangers, a fan of diagonal stays from each tower, which makes its web; a slender deck with the promenade's rail over it
      Manhattan     a deep Warren truss the length of the deck, hangers on the main span AND the side spans
      Williamsburg  the deepest truss of the three, cross-laced; its side spans are NOT hung: the cables run straight from the tower tops to the anchorages and the side-span deck
                    stands on a pier of its own"""
    A = {}; NS = 1.5; del BL[:]
    def acc(key): return A.setdefault(key, {'f': '', 'l': '', 't': '', 'm': ''})
    for kind, mi, off in BRIDGES:
        fx = X(mi); fb = BASE + sh(fx) + 0.05; nx = fx + off; nb = BASE + sh(fx) + 2.7; P = acc(PAINT[kind]); G = acc('GR')
        tw = []
        for cx, b, S in ((fx, fb, 1.0), (nx, nb, NS)):
            steel, stone, br, H, dk = tower(kind, cx, b, S); tw.append((H, dk))
            for q in steel: P['f'] += ' ' + poly(q, shift)
            Gs = acc('XS') if kind == 'B' else G; Gs['f'] += ' ' + ' '.join(poly(q, shift) for q in stone) if stone else ''   # the Brooklyn's towers are granite (XS); the others' piers stone
            for x1, y1, x2, y2 in br: (G if kind == 'B' else P)['m' if kind != 'B' else 't'] += ' M%s %s L%s %s' % (f(x1 + shift), f(y1), f(x2 + shift), f(y2))
        (Hf, df), (Hn, dn) = tw
        fy, ny = fb - Hf, nb - Hn; dfy, dny = fb - df, nb - dn; mxp, myp = (fx + nx) / 2, (dfy + dny) / 2 - 0.25; cyc = 2 * myp - (fy + ny) / 2
        ex, ey = nx - 8.5, nb - dn + 1.3
        # the main cables over the main span (two planes), and its hangers
        P['l'] += ' M%s %s Q%s %s %s %s' % (f(fx + shift), f(fy), f(mxp + shift), f(cyc), f(nx + shift), f(ny))
        P['t'] += ' M%s %s Q%s %s %s %s' % (f(fx + 0.3 + shift), f(fy + 0.05), f(mxp + 0.38 + shift), f(cyc + 0.06), f(nx + 0.45 + shift), f(ny + 0.06))
        # THE BRIDGE AT NIGHT (user 2026-12-05: "improve the bridge lights"; it was one row of large white dots). As the real ones are lit: a necklace of small lamps on BOTH
        # cable planes, evenly spaced along the cable, growing toward the near tower; a row of warm roadway lamps along the deck; each tower floodlit in its own light (the Brooklyn's
        # granite warm, the Manhattan's blue steel cool, the Williamsburg's grey barely); a red light on each tower top. (x, y, kind, color, size)
        NK = {'B': '255,246,226', 'M': '216,232,255', 'W': '255,246,226'}[kind]; FL = {'B': ('255,214,160', 0.5), 'M': ('196,218,255', 0.42), 'W': ('226,232,240', 0.22)}[kind]
        for q in range(0, 37):
            t = q / 36.0; cx_ = (1 - t) ** 2 * fx + 2 * (1 - t) * t * mxp + t * t * nx; cy_ = (1 - t) ** 2 * fy + 2 * (1 - t) * t * cyc + t * t * ny; rr_ = 0.05 + 0.035 * t
            BL.append((cx_, cy_, 'n', NK, rr_)); BL.append((cx_ + 0.3 + 0.15 * t, cy_ + 0.06, 'n2', NK, rr_ * 0.75))
        for q in range(1, 19):
            t = q / 18.0
            if kind == 'W': BL.append((nx + (ex - nx) * t, ny + (ey - 0.1 - ny) * t, 'n', NK, 0.085 + 0.02 * t))
            else: BL.append(((1 - t) ** 2 * nx + 2 * (1 - t) * t * (nx - 4.0) + t * t * ex, (1 - t) ** 2 * ny + 2 * (1 - t) * t * (ey - 0.2) + t * t * (ey - 0.15), 'n', NK, 0.085 + 0.02 * t))
        for (xa, ya, ka), (xb, yb_, kb) in (((fx, dfy, 1.0), (nx, dny, 1.5)), ((nx, dny, 1.5), (ex, ey, 2.0))):   # the roadway's lamps
            n_ = max(4, int(abs(xb - xa) / 0.55))
            for q in range(n_ + 1):
                t = q / float(n_); BL.append((xa + (xb - xa) * t, ya + (yb_ - ya) * t - 0.3 - 0.1 * (ka + (kb - ka) * t), 'd', '255,204,128', 0.04 + 0.02 * (ka + (kb - ka) * t)))
        for cx_, top_, bot_, S_ in ((fx, fy, fb, 1.0), (nx, ny, nb, NS)):
            BL.append((cx_, (top_ + bot_) / 2 - 0.3 * S_, 'f', FL[0], (1.0 * S_, (bot_ - top_) * 0.62, FL[1]))); BL.append((cx_, top_ - 0.25 * S_, 'r', '', 0.13 * S_))
        nh = 16 if kind == 'B' else 12
        for q in range(1, nh):
            t = q / float(nh); cxq = (1 - t) ** 2 * fx + 2 * (1 - t) * t * mxp + t * t * nx; cyq = (1 - t) ** 2 * fy + 2 * (1 - t) * t * cyc + t * t * ny; dyq = dfy + (dny - dfy) * (cxq - fx) / (nx - fx)
            if dyq - cyq > 0.15: P['t'] += ' M%s %s L%s %s' % (f(cxq + shift), f(cyq), f(cxq + shift), f(dyq))
        # the side span toward the viewer's shore
        if kind == 'W':
            P['l'] += ' M%s %s L%s %s' % (f(nx + shift), f(ny), f(ex + shift), f(ey - 0.1))                    # straight to the anchorage: nothing hangs from it
            px_ = (nx + ex) / 2; pyd = (nb - dn + ey) / 2; G['f'] += ' ' + poly([(px_ - 0.3, nb + 0.4), (px_ - 0.22, pyd), (px_ + 0.22, pyd), (px_ + 0.3, nb + 0.4)], shift)   # the side span's own pier
        else:
            P['l'] += ' M%s %s Q%s %s %s %s' % (f(nx + shift), f(ny), f(nx - 4.0 + shift), f(ey - 0.2), f(ex + shift), f(ey - 0.15))
            for q in range(1, 8):
                t = q / 8.0; cxq = (1 - t) ** 2 * nx + 2 * (1 - t) * t * (nx - 4.0) + t * t * ex; cyq = (1 - t) ** 2 * ny + 2 * (1 - t) * t * (ey - 0.2) + t * t * (ey - 0.15); dyq = (nb - dn) + (ey - (nb - dn)) * (nx - cxq) / 8.5
                if dyq - cyq > 0.15: P['t'] += ' M%s %s L%s %s' % (f(cxq + shift), f(cyq), f(cxq + shift), f(dyq))
        if kind == 'B':                                # the Brooklyn Bridge's diagonal stays, fanning from each tower over the hangers
            for cx, ty, S, dirs in ((fx, fy, 1.0, (-1,)), (nx, ny, NS, (-1, 1))):
                for sg in dirs:
                    for q in (0.9, 1.7, 2.5, 3.3, 4.1):
                        xx = cx + sg * q * S
                        if sg > 0 and xx > fx: continue
                        dy_ = dfy + (dny - dfy) * (xx - fx) / (nx - fx) if xx >= nx else (nb - dn) + (ey - (nb - dn)) * (nx - xx) / 8.5
                        P['t'] += ' M%s %s L%s %s' % (f(cx + shift), f(ty + 0.25 * S), f(xx + shift), f(dy_))
        # the deck and what stiffens it
        tr = {'B': 0.15, 'M': 0.34, 'W': 0.5}[kind]; pA = [(fx, dfy - 0.16, 1.0), (nx, dny - 0.26, 1.5), (ex, ey - 0.3, 2.0)]
        P['l'] += ' M' + ' L'.join('%s %s' % (f(x + shift), f(y - tr * k)) for x, y, k in pA)
        if kind in 'MW':
            for (xa, ya, ka), (xb, yb2, kb) in zip(pA, pA[1:]):
                n = max(6, int(abs(xb - xa) / (0.5 if kind == 'M' else 0.42)))
                for q in range(n):
                    t0, t1 = q / float(n), (q + 1) / float(n); x0 = xa + (xb - xa) * t0; x1 = xa + (xb - xa) * t1; y0 = ya + (yb2 - ya) * t0; y1 = ya + (yb2 - ya) * t1; k0 = ka + (kb - ka) * t0; k1 = ka + (kb - ka) * t1
                    if kind == 'M': P['t'] += ' M%s %s L%s %s L%s %s' % (f(x0 + shift), f(y0), f((x0 + x1) / 2 + shift), f((y0 + y1) / 2 - tr * (k0 + k1) / 2), f(x1 + shift), f(y1))
                    else: P['t'] += ' M%s %s L%s %s M%s %s L%s %s M%s %s L%s %s' % (f(x0 + shift), f(y0), f(x1 + shift), f(y1 - tr * k1), f(x0 + shift), f(y0 - tr * k0), f(x1 + shift), f(y1), f(x0 + shift), f(y0), f(x0 + shift), f(y0 - tr * k0))
        P['f'] += ' ' + poly([(fx, dfy - 0.2), (nx, dny - 0.3), (ex, ey - 0.36), (ex, ey + 0.3), (nx, dny + 0.3), (fx, dfy + 0.2)], shift)                    # the deck, a solid band
        P['f'] += ' ' + poly([(x, y - tr * k - 0.07 * k) for x, y, k in pA] + [(x, y - tr * k + 0.07 * k) for x, y, k in reversed(pA)], shift)   # the truss's top chord, a band too
    # THE QUEENSBORO, 1909: a double cantilever, no cables: two chords, high over each pier and low between, laced; two roadways; stone piers; finials. In its tan.
    Q = acc('XQ'); G = acc('GR')
    piers = [(X(4.80), BASE + sh(X(4.80)), 1.0), (X(4.868), RI_BASE, 1.3), (X(4.915), RI_BASE, 1.38), (X(5.03), RI_BASE + 1.6, 1.7)]
    topc = []; botc = []; st = [(X(4.75), BASE + sh(X(4.75)), 0.95)] + piers + [(X(5.11), RI_BASE + 2.4, 1.9)]
    for n, (x, b, S) in enumerate(st):
        isp = 0 < n < len(st) - 1; topc.append((x, b - (310 if isp else 185) * S / FPU)); botc.append((x, b - 135 * S / FPU))
        if n < len(st) - 1:
            x2, b2, S2 = st[n + 1]; xm = (x + x2) / 2; bm = (b + b2) / 2; Sm = (S + S2) / 2
            if isp and n + 1 < len(st) - 1: topc.append((xm, bm - 200 * Sm / FPU)); botc.append((xm, bm - 135 * Sm / FPU))
    for (x1, y1), (x2, y2) in zip(topc, topc[1:]):      # the Queensboro's necklace runs along its upper chords
        n_ = max(3, int(abs(x2 - x1) / 0.4))
        for q in range(0, n_): BL.append((x1 + (x2 - x1) * q / float(n_), y1 + (y2 - y1) * q / float(n_) - 0.12, 'n', '255,240,214', 0.06))
    for (x1, y1), (x2, y2) in zip(botc, botc[1:]):      # and its roadway's lamps
        n_ = max(3, int(abs(x2 - x1) / 0.6))
        for q in range(0, n_): BL.append((x1 + (x2 - x1) * q / float(n_), y1 + (y2 - y1) * q / float(n_) - 0.2, 'd', '255,204,128', 0.05))
    Q['f'] += ' ' + poly([(x, y - 0.12) for x, y in botc] + [(x, y + 0.34) for x, y in reversed(botc)], shift)
    Q['f'] += ' ' + poly([(x, y - 0.1) for x, y in topc] + [(x, y + 0.12) for x, y in reversed(topc)], shift)
    Q['l'] += ' M' + ' L'.join('%s %s' % (f(x + shift), f(y)) for x, y in topc)
    Q['t'] += ' M' + ' L'.join('%s %s' % (f(x + shift), f(y + 0.42 * (1.0 + 0.25 * n))) for n, (x, y) in enumerate(botc))
    for (x1, y1), (x2, y2), (bx1, by1), (bx2, by2) in zip(topc, topc[1:], botc, botc[1:]):
        for q in range(0, 5):
            ta, tb = q / 5.0, (q + 1) / 5.0
            Q['t'] += ' M%s %s L%s %s L%s %s' % (f(bx1 + (bx2 - bx1) * ta + shift), f(by1 + (by2 - by1) * ta), f(x1 + (x2 - x1) * (ta + tb) / 2 + shift), f(y1 + (y2 - y1) * (ta + tb) / 2), f(bx1 + (bx2 - bx1) * tb + shift), f(by1 + (by2 - by1) * tb))
            Q['t'] += ' M%s %s L%s %s' % (f(bx1 + (bx2 - bx1) * ta + shift), f(by1 + (by2 - by1) * ta), f(x1 + (x2 - x1) * ta + shift), f(y1 + (y2 - y1) * ta))
    for x, b, S in piers:
        G['f'] += ' ' + poly([(x - 0.36 * S, b + 0.02), (x - 0.32 * S, b - 0.3 * S), (x - 0.22 * S, b - 0.3 * S), (x - 0.16 * S, b - 135 * S / FPU), (x + 0.16 * S, b - 135 * S / FPU), (x + 0.22 * S, b - 0.3 * S), (x + 0.32 * S, b - 0.3 * S), (x + 0.36 * S, b + 0.02)], shift)
        Q['f'] += ' ' + poly([(x - 0.13 * S, b - 135 * S / FPU), (x - 0.13 * S, b - 310 * S / FPU), (x + 0.13 * S, b - 310 * S / FPU), (x + 0.13 * S, b - 135 * S / FPU)], shift)   # the tower post
        Q['l'] += ' M%s %s L%s %s' % (f(x + shift), f(b - 310 * S / FPU), f(x + shift), f(b - 352 * S / FPU))                                                              # its finial
    # the Roosevelt Island tramway: its cable from the Manhattan station over a tower on the island, and one cabin
    W = acc('XW')
    t0 = (X(4.77), BASE + sh(X(4.77)) - 60 / FPU); t1 = (X(4.835), BASE + 1.2 - 250 / FPU); t2 = (X(4.885), RI_BASE - 40 * 1.3 / FPU)
    W['t'] += ' M%s %s L%s %s L%s %s' % (f(t0[0] + shift), f(t0[1]), f(t1[0] + shift), f(t1[1]), f(t2[0] + shift), f(t2[1]))
    W['f'] += ' ' + poly([(t1[0] - 0.14, BASE + 1.2), (t1[0] - 0.05, t1[1]), (t1[0] + 0.05, t1[1]), (t1[0] + 0.14, BASE + 1.2)], shift)
    cab = ((t0[0] + t1[0]) / 2, (t0[1] + t1[1]) / 2 + 0.12); acc('RG')['f'] += ' ' + poly([(cab[0] - 0.22, cab[1]), (cab[0] - 0.22, cab[1] + 0.3), (cab[0] + 0.22, cab[1] + 0.3), (cab[0] + 0.22, cab[1])], shift)   # the cabin is red
    out = ''
    cabg = A.pop('RG')['f'].strip()
    out += '<g class="gh-mv" style="--dx:%s;--dy:%s;--dur:70s;--st:70">%s</g>' % (f((t1[0] - t0[0]) * 0.8), f((t1[1] - t0[1]) * 0.8), elm('RG', cabg))   # the cabin rides its cable, there and back
    for key in ('GR', 'XS', 'XQ', 'XB', 'XM', 'XW'):
        if key in A: out += elm(key, A[key]['f'].strip()) + ell(key, A[key]['l'].strip(), 0.36) + ell(key, A[key]['m'].strip(), 0.2) + ell(key, A[key]['t'].strip(), 0.12)
    return out

# ---- the low blocks' own landmarks, on the river ----
D = '2'                                               # (the bridges above leave the depth on the foreground)
for k in range(6): box(0.84 + k * 0.035, 1.5, 165)    # the Alfred E. Smith Houses, by the Brooklyn Bridge
for k in range(4): box(1.20 + k * 0.045, 1.6, 200)    # the LaGuardia and Rutgers Houses
box(1.47, 2.4, 70)                                    # the Vladeck Houses, six floors
for k in range(4): box(1.60 + k * 0.05, 2.0, 205)     # the East River co-ops at Corlears Hook, broad slabs
for k in range(5): box(1.82 + k * 0.035, 1.4, 135)    # the Baruch Houses, north of the Williamsburg Bridge
for k in range(4): box(2.03 + k * 0.045, 1.6, 120)    # the Lillian Wald Houses
for k in range(5): box(2.25 + k * 0.05, 1.5, 130)     # the Jacob Riis Houses
box(2.61, 3.0, 185)                                   # the Con Edison plant at 14th Street
for k in range(4): spire(2.585 + k * 0.018, 185, 370, 0.26)                                        # and its four stacks, the tallest things on the river for a mile
for k in range(4): box(2.92 + k * 0.035, 1.5, 150)    # Peter Cooper Village
box(3.30, 1.8, 350)                                   # Bellevue's tower
box(3.47, 1.6, 374)                                   # NYU Langone's Kimmel Pavilion
box(3.62, 1.2, 400); box(3.74, 1.0, 380); box(3.77, 1.0, 440)                                      # Rivergate, Manhattan Place, the Horizon
stack(5.33, [(2.4, 280), (1.4, 380)])                 # New York Hospital's stepped tower
box(5.27, 1.6, 420)                                   # Memorial Sloan Kettering
box(5.42, 1.2, 300)                                   # the Hospital for Special Surgery
box(5.50, 1.0, 500); box(5.56, 1.0, 450)              # One East River Place, the Belaire

# ================= depth 3: Roosevelt Island, in the river in front of the 40s to the 80s =================
# nearer than the island behind it, so drawn 1.35 times as large, on its own shore well below Manhattan's (RI_BASE). v4: the island tapers to its southern point, its seawall is
# uneven, and it carries its own landmarks from the point north
D = '3'; RS = 1.35
def rbox(mi, w, h, st=None): box(mi, w * RS, h * RS, st)
ri = random.Random(1969); x = X(4.27)
while x < X(5.85):                                    # the island's ground: riprap and seawall, 8 to 20 ft, rising from the water at the southern tip
    w = ri.uniform(0.5, 1.4); g = ri.uniform(9, 20) * min(1.0, (x - X(4.27)) / 2.0 + 0.25); put(x, x + w, lambda q, g=g: g); x += w
put(X(4.285), X(4.345), lambda q: 16)                 # Four Freedoms Park: the granite room at the point
stack(4.375, [(1.5 * RS, 45 * RS), (0.5 * RS, 62 * RS)], 'p')                                     # the Smallpox Hospital's ruin
rbox(4.50, 2.6, 80, 'h'); rbox(4.57, 1.2, 270, 'g'); rbox(4.62, 1.3, 220, 'g'); rbox(4.68, 2.2, 95, 'h')   # Cornell Tech: the Bloomberg Center, the House, the Graduate hotel, the Tata Center
for k, hh in enumerate((210, 255, 290, 240, 270, 200, 230)): rbox(4.93 + k * 0.035, 1.1, hh, 'p')         # Southtown's seven towers
stack(5.19, [(0.7 * RS, 40 * RS)], 'p'); spire(5.19, 40 * RS, 95 * RS, 0.16)                       # the Chapel of the Good Shepherd
rbox(5.25, 3.4, 110, 'h'); rbox(5.32, 1.6, 190, 'p'); rbox(5.40, 3.0, 120, 'h'); rbox(5.48, 1.4, 180, 'p')  # Eastwood, Westview, Island House, Rivercross
rbox(5.60, 2.6, 60, 'h')                               # Motorgate
stack(5.74, [(2.4 * RS, 60 * RS), (0.9 * RS, 95 * RS)], 'p'); taper(5.74, 0.9 * RS, 95 * RS, 0.2 * RS, 125 * RS)   # the Octagon and its dome
# THE ROOSEVELT ISLAND LIGHTHOUSE (2026-12-06): the 50-ft gray stone tower at the island's north tip, one of the State's landmarks; on nights the Governor lights
#  the landmarks its lantern takes the colors (the page reads them from sky/tonight.json, key rilh). The tip is just past the panel's edge, so it is drawn at its last stretch.
LH_MI = 5.795; put(X(LH_MI) - 0.16 * RS * WF(LH_MI), X(LH_MI) + 0.16 * RS * WF(LH_MI), lambda q: 42 * RS); taper(LH_MI, 0.22 * RS, 42 * RS, 0.12 * RS, 54 * RS)
# RAVENSWOOD (user 2026-12-05: "i think theres a building here that should be the electric plant"): the Ravenswood Generating Station on the Queens shore just north of the
#  Queensboro, nearer than Roosevelt Island, so drawn larger. Gray boiler houses and turbine halls, and its stacks: three tall ones banded red and white at the top, the fourth
#  shorter; red obstruction lights on each at night. (Heights from photos against the 150-ft boiler house; approximate.)
RV = RS * 1.2
for mi_, w_, h_ in ((5.13, 3.0, 120), (5.19, 2.4, 165), (5.25, 2.2, 150), (5.31, 2.6, 135), (5.37, 1.8, 95)): box(mi_, w_ * RV, h_ * RV, 'h', 'SG')
RV_STACKS = ((5.16, 330), (5.215, 420), (5.27, 455), (5.325, 490))
for mi_, h_ in RV_STACKS:
    c_ = X(mi_); w_ = 0.26 * RV * WF(mi_); put(c_ - w_ / 2, c_ + w_ / 2, lambda q, h_=h_: h_ * RV)
    bands = 5 if h_ > 400 else 3; bh = h_ * 0.075
    for b_ in range(bands):   # the bands from the top down: red, white, red ...
        h1_ = h_ - b_ * bh; crown(mi_, 0.26 * RV, (h1_ - bh) * RV, h1_ * RV, 'SR' if b_ % 2 == 0 else 'SW', 'n')
    crown(mi_, 0.26 * RV, 150 * RV, (h_ - bands * bh) * RV, 'SW', 'n')

# ---- the lit windows and the red beacons (shown by the page only when the sun is down: window._ghCleanSky lights the skyline) ----
def extras(shift):
    wr = random.Random(1931); out = []; tries = 0
    top = [max(profs['0'][i], profs['1'][i], profs['2'][i]) for i in range(N)]
    while len(out) < 90 and tries < 8000:
        tries += 1; x = wr.uniform(0, 219); i = int((x - XL) / STEP); hu = min(top[max(0, i - 3):i + 9]) / FPU
        if hu < 2.4: continue
        y = BASE - wr.uniform(0.5, hu - 0.9)
        out.append('<rect x="%s" y="%s" width="%s" height="0.5" fill="none"/>' % (f(x + shift), f(y), f(wr.choice([0.45, 0.5, 0.6, 0.8]))))
    for mi, tip in ((0.58, 1776), (3.62, 1454), (3.95, 1401), (4.01, 1046), (4.045, 1200), (4.84, 1550), (4.70, 1396), (4.30, 1388), (3.93, 1046), (3.985, 1118)):
        out.append('<circle cx="%s" cy="%s" r="0.14" fill="none"/>' % (f(X(mi) + shift), f(BASE - tip / FPU - 0.25)))
    return ''.join(out)
def lights(shift):
    """THE TOWERS' OWN NIGHT LIGHTING (user 2026-12-05: "lets improve the skyscrapers antennas and colored lights, a lot of these have unique details and colors, i want them to be
    accurate"). One generic glow under every beacon said nothing. Each landmark is lit as it is: the color is the building's usual one on an ordinary night (several change color for
    occasions; that is not followed). Shown by the page only after dark (data-nl = a lit surface, data-nlg = a soft glow, data-off = the hour its lights go out).
    A light hidden behind a nearer building is clipped or left out."""
    out = []; Y = lambda h: BASE - h / FPU
    W, CW, GOLD, GREEN, RED, BLUE = '255,244,222', '226,236,255', '255,196,92', '150,232,190', '255,60,50', '150,196,255'
    def occ(d, x):
        i = int((x - XL) / STEP); return max(profs[k][i] for k in {'0': ('1', '2'), '1': ('2',)}[d])
    def bar(d, mi, w, h0, h1, col, a, off=None, w1=None, dx=0.0):
        k = WF(mi); c = X(mi) + dx * k; lo = max(h0, occ(d, c) + 4)
        if lo >= h1: return
        wa, wb = w * k, (w if w1 is None else w1) * k; wa = wa + (wb - wa) * (lo - h0) / (h1 - h0)
        pts = [(c - wa / 2, Y(lo)), (c - wb / 2, Y(h1)), (c + wb / 2, Y(h1)), (c + wa / 2, Y(lo))]
        out.append('<polygon data-nl="%s,%s"%s%s points="%s" fill="none"/>' % (col, a, ' data-off="%s"' % off if off else '', ' data-esb="%d"' % (0 if h0 < 1000 else 1 if h0 < 1050 else 2) if abs(mi - 3.62) < 0.001 else ' data-owt="%d"' % (0 if h0 < 1550 else 1 if h0 < 1660 else 2) if abs(mi - 0.58) < 0.001 else '', ' '.join('%s,%s' % (f(x + shift), f(y)) for x, y in pts)))
    def glow(d, mi, h, rx, ry, col, a, off=None):
        # (user 2026-12-05: "improve the oval lighting at the top of buildings") the glows were tall ovals hanging in the sky; light spilling off a lit top is a low, tight
        # halo that sits ON the building: narrower, no taller than about twice its width, centered a little below the lit part, and fainter
        rx = rx * 0.75; ry = min(ry * 0.6, rx * 1.9); a = round(a * 0.6, 2); h = h - ry * FPU * 0.25
        c = X(mi)
        if occ(d, c) > h: return
        out.append('<ellipse data-nlg="%s,%s"%s cx="%s" cy="%s" rx="%s" ry="%s" fill="none"/>' % (col, a, ' data-off="%s"' % off if off else '', f(c + shift), f(Y(h)), f(rx), f(ry)))
    def dot(d, mi, h, col, r=0.22, dx=0.0):
        c = X(mi) + dx
        if occ(d, c) > h: return
        out.append('<ellipse data-nl="%s,1" cx="%s" cy="%s" rx="%s" ry="%s" fill="none"/>' % (col, f(c + shift), f(Y(h)), f(r), f(r)))
    # 30 Hudson Yards (user 2026-12-05, a rendering of Hudson Yards at night: "this is this one"): its slanted crown is an open frame lit white, a triangle -- the slanted roof
    #  edge, the tall corner, and the line across the foot of the slope -- and the Edge deck juts from its side with its glass rim lit
    def seg(d, mi, u0, h0, u1, h1, t, col, a):
        k = WF(mi); c = X(mi); x0, x1 = c + u0 * k, c + u1 * k
        if min(h0, h1) < max(occ(d, x0), occ(d, x1)) + 4: return
        y0, y1 = Y(h0), Y(h1); dx, dy = x1 - x0, y1 - y0; L = math.hypot(dx, dy) or 1; nx, ny = -dy / L * t / 2, dx / L * t / 2
        pts = [(x0 + nx, y0 + ny), (x1 + nx, y1 + ny), (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)]
        out.append('<polygon data-nl="%s,%s" points="%s" fill="none"/>' % (col, a, ' '.join('%s,%s' % (f(x + shift), f(y)) for x, y in pts)))
    # (12-05, "improve this triangle further, it looks cheap": an even white outline is a drawing, not a building. The crown is a glass frame: the slanted edge is a fine bright
    #  line, the corner and foot fainter; inside it the frame's fins catch a little light; the glass holds a faint glow, stronger toward the lit top edge; the Edge's rim fine)
    # (round 3, two night photos: "make it thicker ... it needs to look more like a V from our angle".) The crown frame is a triangle hung from the roof's slope with its point DOWN:
    #  from here the two lower edges make a V under the slanted top. Its edges are thick bars of light, warm gold on the top and the left, blue down the right; inside, the
    #  truss is a lattice of thin blue lines.
    P1, P2, P3 = (-1.25, 1266), (1.25, 1150), (0.3, 1098)
    GLD, BLU = '255,206,120', '96,150,255'
    for t_ in (0.25, 0.5, 0.75):   # the truss lattice: lines across the triangle parallel to each edge
        a_ = (P1[0] + (P3[0] - P1[0]) * t_, P1[1] + (P3[1] - P1[1]) * t_); b_ = (P2[0] + (P3[0] - P2[0]) * t_, P2[1] + (P3[1] - P2[1]) * t_)
        seg('0', 3.55, a_[0], a_[1], b_[0], b_[1], 0.025, BLU, 0.4)
        c_ = (P1[0] + (P2[0] - P1[0]) * t_, P1[1] + (P2[1] - P1[1]) * t_); seg('0', 3.55, c_[0], c_[1], P3[0] + (c_[0] - P3[0]) * 0.0, P3[1], 0.02, BLU, 0.0)
        d_ = (P1[0] + (P2[0] - P1[0]) * t_, P1[1] + (P2[1] - P1[1]) * t_); e_ = (P1[0] + (P3[0] - P1[0]) * t_, P1[1] + (P3[1] - P1[1]) * t_); f_ = (P2[0] + (P3[0] - P2[0]) * (1 - t_), P2[1] + (P3[1] - P2[1]) * (1 - t_))
        seg('0', 3.55, d_[0], d_[1], e_[0], e_[1], 0.02, BLU, 0.32); seg('0', 3.55, d_[0], d_[1], f_[0], f_[1], 0.02, BLU, 0.32)
    seg('0', 3.55, P1[0], P1[1], P2[0], P2[1], 0.11, GLD, 1.0)     # the slanted top edge
    seg('0', 3.55, P1[0], P1[1], P3[0], P3[1], 0.1, GLD, 0.95)     # the left arm of the V
    seg('0', 3.55, P3[0], P3[1], P2[0], P2[1], 0.1, BLU, 0.95)     # the right arm, blue
    seg('0', 3.55, -1.25, 1101, -1.8, 1101, 0.03, CW, 0.55)              # the Edge's glass rim
    # One World Trade Center: the spire lit white-blue its whole height, a white beacon turning at the tip, red obstruction lights on the rings, the parapet a line of light
    OWB = CW   # its usual white (user 2026-12-05: "keep wtc white normally"); on the state's announced landmark nights the page paints the spire's parts (data-owt) in that night's colors
    glow('0', 0.58, 1540, 1.0, 4.2, OWB, 0.3); bar('0', 0.58, 0.16, 1434, 1550, OWB, 0.6); bar('0', 0.58, 0.13, 1550, 1660, OWB, 0.42); bar('0', 0.58, 0.1, 1660, 1776, OWB, 0.28); bar('0', 0.58, 2.9, 1362, 1370, OWB, 0.5); dot('0', 0.58, 1410, RED, 0.08, -0.3); dot('0', 0.58, 1410, RED, 0.08, 0.3); dot('0', 0.58, 1778, '255,255,255', 0.12)
    # the Empire State Building: the top thirty floors floodlit in its signature white, brighter up each setback, the mast lit; off at 2 AM
    # (as photographed from the east at night, user 2026-12-05: the light is the upper setbacks, in two bright blocks with a dark band between, and the tapered mooring mast
    #  above them glowing on its ribs; the antenna over the mast is a thin dark line with a few small lights, not a lit column -- "we use too much white in the antenna")
    # (12-05, the user's close photo of a colored night: "the empire lacks the layering of colored lights". The floodlights stand on each setback and shine UP, so every tier
    #  is brightest at its top edge and fades down its face; the top of the shaft glows faintly above the dark office floors; a bright band at the 86th-floor deck; the mast
    #  lit on three vertical ribs with a bright ring at its top; the antenna lit only near its foot.) data-esb = which part takes which of the night's colors (0 low, 1 upper, 2 mast)
    # (12-05, round 3 with five photos: "i need these layers to show". What the photos show, and what the earlier versions had wrong:
    #  - the floodlights stand on each setback's roof and shine UP the wall above, so each lit block is brightest at its FOOT and fades up (it was drawn the other way);
    #  - the lit wall is the stone piers, bright, with the window columns between them darker: vertical stripes, not a flat fill;
    #  - the line between the dark office shaft and the lit crown is sharp: the top of the shaft is the biggest lit block, its foot a bright edge;
    #  - each setback above is its own narrower block with the same bright foot, so the tiers read as layers; then the deck, then the mast on its ribs with a lit ring at the top)
    def tier(w, h0, h1, a_foot, a_top, cols, n=4):
        for k_ in range(n):
            ha, hb = h0 + (h1 - h0) * k_ / n, h0 + (h1 - h0) * (k_ + 1) / n; a_ = a_foot + (a_top - a_foot) * (k_ + 0.5) / n
            for q_ in range(cols):   # piers bright, window columns between them dimmer
                cw = w / cols; u_ = -w / 2 + cw * (q_ + 0.5); pier = q_ % 2 == 0
                bar('1', 3.62, cw, ha, hb, W, round(a_ * (1.0 if pier else 0.5), 2), 2, None, u_)
        bar('1', 3.62, w, h0, h0 + 4, W, min(1.0, a_foot + 0.08), 2)                     # the bright foot where the floodlights stand
    glow('1', 3.62, 960, 1.8, 4.2, W, 0.34, 2)
    tier(2.15, 820, 930, 0.95, 0.5, 9, 5)                                               # the top of the shaft: the big lit block over the dark office floors
    tier(1.8, 934, 1006, 0.95, 0.55, 7, 4)                                              # the first setback
    tier(1.4, 1012, 1046, 0.95, 0.6, 5, 3)                                              # the second, up to the 86th-floor deck
    bar('1', 3.62, 0.95, 1048, 1055, W, 1.0, 2)                                         # the deck's lit rim
    bar('1', 3.62, 0.62, 1058, 1236, W, 0.3, 2, 0.2)                                    # the mooring mast's faces
    for dx_ in (-0.2, -0.07, 0.07, 0.2): bar('1', 3.62, 0.04, 1060, 1232, W, 0.85, 2, 0.025, dx_ * (1.0))   # its lit ribs
    bar('1', 3.62, 0.24, 1234, 1244, W, 1.0, 2)                                           # the ring at the mast's top
    bar('1', 3.62, 0.05, 1246, 1320, W, 0.4, 2, 0.03)                                     # the antenna's foot, lit; above it dark
    for h_ in (1300, 1360, 1420): dot('1', 3.62, h_, W, 0.07)          # the antenna: three small lights on a thin line
    # the Chrysler Building (user 2026-12-05, two night photos: "its very specific"): the crown is seven stacked sunburst arches, each a row of TRIANGULAR windows lit warm
    #  from inside, the triangles set along the curve of the arch (higher at its middle) and pointing up; fewer per row going up (7, 6, 5, 4, 3), then pairs and single lights up
    #  the needle; a floodlit band on the setback under the crown. Warm, not cool white.
    CHW = '255,226,178'
    glow('1', 4.01, 880, 1.4, 3.2, CHW, 0.32)
    bar('1', 4.01, 1.6, 768, 779, CHW, 0.42)
    for w_, a_, b_, n_ in ((1.4, 780, 836, 7), (1.2, 812, 874, 6), (1.0, 850, 904, 5), (0.75, 884, 928, 4), (0.5, 912, 948, 3)):   # the crown's tiers (see the structure): triangles just under each arch
        hh = b_ - a_; th = 15 if w_ > 0.6 else 12
        for t_ in range(n_):
            u = -0.8 + 1.6 * (t_ + 0.5) / n_; top = b_ - hh * 0.85 * (1 - math.sqrt(max(0.0, 1 - u * u))) - 4
            bar('1', 4.01, min(0.12, w_ * 0.11), top - th, top, CHW, 0.95, None, 0.006, u * w_ / 2)
    for h_, pr in ((952, 2), (970, 2), (988, 1), (1004, 1)):
        for t_ in range(pr): bar('1', 4.01, 0.06, h_, h_ + 10, CHW, 0.85, None, 0.004, (t_ - (pr - 1) / 2) * 0.12)
    bar('1', 4.01, 0.05, 1012, 1040, CHW, 0.35, None, 0.01)
    # One Vanderbilt: the crown and spire in white
    glow('1', 3.95, 1300, 1.3, 3.6, W, 0.5); bar('1', 3.95, 0.14, 1300, 1401, W, 0.9)
    # the Bank of America Tower: the faceted spire, lit white
    glow('0', 4.045, 1080, 0.9, 3.4, CW, 0.45); bar('0', 4.045, 0.14, 950, 1200, CW, 0.9)
    # 4 Times Square and the Times Building: working masts, unlit, red obstruction lights up them
    for h_ in (880, 960, 1040): dot('0', 3.985, h_, RED, 0.08)
    for h_ in (850, 950): dot('0', 3.93, h_, RED, 0.08)
    # 432 Park Avenue: the open mechanical floors, a band of white every twelve stories
    for h_ in (310, 480, 650, 820, 990, 1160, 1330): bar('1', 4.70, 1.3, h_, h_ + 14, W, 0.75)
    # Central Park Tower and 111 West 57th: a lit top and a lit feathered crown
    bar('0', 4.84, 0.9, 1528, 1550, W, 0.6); glow('0', 4.70, 1380, 0.6, 1.8, W, 0.4)   # (was at 4.76, beside the tower: an oval floating in the sky)
    # 30 Rockefeller Plaza: the top floodlit white
    glow('0', 4.40, 830, 1.2, 2.2, W, 0.4); bar('0', 4.40, 1.45, 770, 850, W, 0.42)
    # One Worldwide Plaza: the glass point of its pyramid glowing
    glow('0', 4.36, 765, 0.8, 1.4, W, 0.6); bar('0', 4.36, 0.5, 740, 778, W, 0.8, None, 0.12)
    # New York Life and the Helmsley Building: gilded tops lit gold
    # New York Life at night (user's photos): the pyramid floodlit gold, one face brighter than the other and brightest at its foot; the top floors' arcade of arched windows a
    #  band of gold light under it; the corner pinnacles and the lantern lit; the spirelet a thin gold line
    NYG, NYG2 = '255,196,92', '255,214,140'
    glow('1', 3.22, 520, 1.4, 2.2, GOLD, 0.45)
    def quad(d, mi, pts, col, a):   # a lit surface given as (u, h) corners: u in width units from the building's center
        k = WF(mi); c = X(mi)
        if min(h for _, h in pts) < max(occ(d, c + u * k) for u, _ in pts) + 4: return
        out.append('<polygon data-nl="%s,%s" points="%s" fill="none"/>' % (col, a, ' '.join('%s,%s' % (f(c + u * k + shift), f(Y(h))) for u, h in pts)))
    for k_ in range(4):   # the two faces of the pyramid we see, each in four bands: brightest at the foot where the floodlights stand
        ta, tb = k_ / 4, (k_ + 1) / 4; ha, hb = 488 + 84 * ta, 488 + 84 * tb; wa, wb = 0.71 + (0.16 - 0.71) * ta, 0.71 + (0.16 - 0.71) * tb
        quad('1', 3.22, [(-wa, ha), (0, ha), (0, hb), (-wb, hb)], NYG, round(0.92 - 0.1 * k_, 2))   # the face toward the light
        quad('1', 3.22, [(0, ha), (wa, ha), (wb, hb), (0, hb)], NYG, round(0.6 - 0.08 * k_, 2))     # the face turned from it
    bar('1', 3.22, 1.5, 470, 486, NYG2, 0.9)                                                     # the arcade band under the pyramid
    for u_ in (-0.5, -0.25, 0.0, 0.25, 0.5): bar('1', 3.22, 0.12, 452, 466, NYG2, 0.7, None, 0.12, u_)   # the tall arched windows of the floors below it
    for u_ in (-0.68, 0.0, 0.68): bar('1', 3.22, 0.18, 488, 510, NYG, 0.85, None, 0.02, u_)       # the pinnacles
    bar('1', 3.22, 0.3, 574, 590, NYG2, 0.85); bar('1', 3.22, 0.05, 590, 614, NYG, 0.8, None, 0.01)   # the lantern and the spirelet
    glow('1', 4.17, 525, 1.0, 1.8, GOLD, 0.45); bar('1', 4.17, 0.9, 480, 565, GOLD, 0.75, None, 0.2)
    # the Met Life clock tower: the top in white, the cupola gold, the clock face
    bar('1', 3.07, 1.4, 500, 660, W, 0.5, None, 0.3); bar('1', 3.07, 0.2, 660, 700, W, 0.95); dot('1', 3.07, 445, W, 0.3)
    # the Con Edison lantern, 570 Lexington's crown, the Waldorf's twin tops
    glow('1', 2.66, 450, 0.9, 1.6, W, 0.5); bar('1', 2.66, 0.9, 420, 476, W, 0.7, None, 0.2)
    glow('1', 4.43, 615, 0.8, 1.4, '255,170,90', 0.5); bar('1', 4.43, 0.7, 600, 640, '255,170,90', 0.8, None, 0.15)
    bar('1', 4.37, 0.5, 590, 625, GOLD, 0.7); bar('1', 4.40, 0.5, 590, 625, GOLD, 0.7)
    # downtown: the Woolworth's crown floodlit, 40 Wall's copper pyramid green, 70 Pine's lantern and needle
    glow('1', 0.70, 760, 1.0, 1.8, '226,246,232', 0.45); bar('1', 0.70, 0.8, 720, 792, '226,246,232', 0.6, None, 0.1)
    glow('1', 0.33, 850, 1.3, 2.2, GREEN, 0.45); bar('1', 0.33, 1.6, 800, 900, GREEN, 0.6, None, 0.2); bar('1', 0.33, 0.1, 900, 927, W, 0.8)
    bar('1', 0.38, 0.8, 850, 880, W, 0.75); bar('1', 0.38, 0.1, 880, 952, W, 0.8)
    # the Citigroup Center: the edge of its slanted roof; the MetLife Building's sign; the Bloomberg Tower's band
    for mi_, h_ in ER_STACKS: out.append('<ellipse data-nl="%s,1" cx="%s" cy="%s" rx="0.08" ry="0.08" fill="none"/>' % (RED, f(X(mi_) + shift), f(BASE + sh(X(mi_)) - (h_ - 4) / FPU)))   # the East River station's stacks: a red light at each top
    # the lighthouse's lantern: warm white most nights, the State's colors on its landmark nights (data-lm, read by the page)
    out.append('<ellipse data-nlg="255,226,170,0.8" data-lm="rilh" cx="%s" cy="%s" rx="0.9" ry="0.7" fill="none"/>' % (f(X(LH_MI) + shift), f(RI_BASE - 47 * RS / FPU)))
    out.append('<ellipse data-nl="255,236,200,1" data-lm="rilh" cx="%s" cy="%s" rx="0.12" ry="0.1" fill="none"/>' % (f(X(LH_MI) + shift), f(RI_BASE - 47 * RS / FPU)))
    for mi_, h_ in RV_STACKS:   # Ravenswood's stacks: a red light at the top and one two-thirds up
        for hh_ in (h_, h_ * 0.66): out.append('<ellipse data-nl="%s,1" cx="%s" cy="%s" rx="0.09" ry="0.09" fill="none"/>' % (RED, f(X(mi_) + shift), f(RI_BASE - hh_ * RV / FPU - 0.05)))
    # the Citigroup Center at night (photos): the whole slanted crown floodlit white, brightest along its top edge, the solid band under it lit too; the ribbon floors below glow
    quad('1', 4.53, [(-1.1, 764), (1.1, 764), (1.1, 905), (-1.1, 795)], '236,242,250', 0.5)
    quad('1', 4.53, [(-1.1, 795), (1.1, 905), (1.1, 915), (-1.1, 800)], '250,252,255', 0.95)   # the lit top edge of the slope
    bar('1', 4.88, 1.6, 780, 792, W, 0.5)   # (the MetLife sign is on the north and south faces: none faces east. The Bloomberg crown glows softly; its color is not published, so white)
    # the bridges: necklace lamps along the cables (and the Queensboro's upper chords), a red light on each tower
    for x, y, kd, col, sz in sorted(BL, key=lambda b: 0 if b[2] == 'f' else 1):          # the floodlight glows first, the lamps over them
        if not (0 <= x <= 220): continue
        if kd == 'f': out.append('<ellipse data-nlg="%s,%s" cx="%s" cy="%s" rx="%s" ry="%s" fill="none"/>' % (col, sz[2], f(x + shift), f(y), f(sz[0]), f(sz[1])))
        elif kd == 'r': out.append('<ellipse data-nl="%s,1" cx="%s" cy="%s" rx="%s" ry="%s" fill="none"/>' % (RED, f(x + shift), f(y), f(min(sz, 0.1)), f(min(sz, 0.1))))
        else: out.append('<ellipse data-nl="%s,%s" cx="%s" cy="%s" rx="%s" ry="%s" fill="none"/>' % (col, {'n': 0.95, 'n2': 0.6, 'd': 0.8}[kd], f(x + shift), f(y), f(sz), f(sz)))
    return ''.join(out)
def trains(shift):
    """SUBWAY TRAINS ON THE BRIDGES (user 2026-12-05: "can you add trains to the manhattan and queensboro bridges"). The Queensboro carries no trains (it has the tramway beside it);
    the two East River bridges that do are the Manhattan (B, D, N, Q) and the Williamsburg (J, M, Z), so those two get one each: eight stainless cars on the deck, a band of
    windows along them (dark glass by day, lit after dark), growing toward the near tower as the bridge does."""
    outs = ''
    for kind, mi, off in BRIDGES:
        body = ''; win = ''
        if kind == 'B': continue
        fx = X(mi); fb = BASE + sh(fx) + 0.05; nx = fx + off; nb = BASE + sh(fx) + 2.7
        dfy, dny = fb - 135 / FPU - 0.2, nb - 135 * 1.5 / FPU - 0.3
        t0, t1 = (0.34, 0.80) if kind == 'M' else (0.12, 0.56); n = 8
        for k in range(n):
            ta = t0 + (t1 - t0) * (k + 0.04) / n; tb = t0 + (t1 - t0) * (k + 0.96) / n
            xa, xb = fx + (nx - fx) * ta, fx + (nx - fx) * tb; ya, yb = dfy + (dny - dfy) * ta, dfy + (dny - dfy) * tb; ha, hb = 0.27 * (1 + 0.5 * ta), 0.27 * (1 + 0.5 * tb)
            body += ' ' + poly([(xa, ya), (xa, ya - ha), (xb, yb - hb), (xb, yb)], shift)
            win += ' ' + poly([(xa + (xb - xa) * 0.1, ya + (yb - ya) * 0.1 - ha * 0.42), (xa + (xb - xa) * 0.1, ya + (yb - ya) * 0.1 - ha * 0.78), (xb - (xb - xa) * 0.1, yb - (yb - ya) * 0.1 - hb * 0.78), (xb - (xb - xa) * 0.1, yb - (yb - ya) * 0.1 - hb * 0.42)], shift)
        outs += '<g class="gh-mv" style="--dx:%s;--dy:%s;--dur:%s;--st:90"><path data-m="AL" d="%s"/><path data-tw="1" d="%s"/></g>' % (f((nx - fx) * 0.2), f((dny - dfy) * 0.2), '90s' if kind == 'M' else '120s', body.strip(), win.strip())   # each train creeps along its deck and back
    return outs
def reflect(shift):
    """THE CITY'S LIGHTS ON THE RIVER (2026-12-05: the night water was a flat dark band). Under every stretch of lit skyline a broken streak of its light lies on the water: longer
    under taller buildings, warm mostly, a few cool, each in two or three dashes as ripples break it. Shown only after dark (data-nl)."""
    rr = random.Random(2026); out = []; x = 0.4
    while x < 219.5:
        i = int((x - XL) / STEP); hft = max(profs['1'][i], profs['2'][i], profs['0'][i] * 0.6)
        if hft > 120 and rr.random() < 0.8:
            y0 = BASE + sh(x) + 0.28; ln = min(3.4, 0.7 + hft / 380.0) * rr.uniform(0.7, 1.1); w = rr.uniform(0.3, 0.7); c = rr.random()
            col = '255,206,140' if c < 0.6 else '255,228,180' if c < 0.86 else '214,228,255'; a = rr.uniform(0.16, 0.34); y = y0
            for k in range(2):
                seg = ln * (0.55, 0.32)[k]; ww = w * (1.0, 0.7)[k]; dx = rr.uniform(-0.08, 0.08)
                out.append('<polygon data-nl="%s,%s" points="%s" fill="none"/>' % (col, f(a * (1.0, 0.6)[k]), ' '.join('%s,%s' % (f(px + shift), f(py)) for px, py in [(x - ww / 2 + dx, y), (x + ww / 2 + dx, y), (x + ww / 2 + dx, y + seg), (x - ww / 2 + dx, y + seg)])))
                y += seg + 0.12
        x += rr.uniform(1.0, 1.9)
    return ''.join(out)
def ferry(shift):
    """A FERRY ON THE RIVER: a white double-ended boat, two decks of windows (lit after dark), crossing below the Williamsburg Bridge and back."""
    x, y = 62.0, BASE + 3.6
    hull = poly([(x - 1.5, y), (x - 1.25, y - 0.24), (x + 1.25, y - 0.24), (x + 1.5, y), (x + 1.3, y + 0.16), (x - 1.3, y + 0.16)], shift) + ' ' + poly([(x - 0.95, y - 0.24), (x - 0.85, y - 0.5), (x + 0.85, y - 0.5), (x + 0.95, y - 0.24)], shift) + ' ' + poly([(x - 0.2, y - 0.5), (x - 0.2, y - 0.66), (x + 0.2, y - 0.66), (x + 0.2, y - 0.5)], shift)
    win = poly([(x - 1.1, y - 0.17), (x + 1.1, y - 0.17), (x + 1.1, y - 0.07), (x - 1.1, y - 0.07)], shift) + ' ' + poly([(x - 0.75, y - 0.43), (x + 0.75, y - 0.43), (x + 0.75, y - 0.33), (x - 0.75, y - 0.33)], shift)
    return '<g class="gh-mv" style="--dx:46;--dy:0;--dur:240s;--st:480"><path data-m="XW" d="%s"/><path data-tw="1" d="%s"/></g>' % (hull, win)
def sparkles(shift):
    sr_ = random.Random(606); out = []; top = [max(profs['1'][i], profs['2'][i]) for i in range(N)]; tries = 0
    while len(out) < 46 and tries < 4000:
        tries += 1; x = sr_.uniform(2, 218); i = int((x - XL) / STEP); hu = top[i] / FPU
        if hu < 3: continue
        out.append('<ellipse data-sp="1" cx="%s" cy="%s" rx="0.2" ry="0.2" fill="none"/>' % (f(x + shift), f(BASE - sr_.uniform(1.0, hu - 0.6))))
    return ''.join(out)
def panel(shift): return (path('j', shift) + path('0', shift) + facades('0', shift) + path('1', shift) + facades('1', shift) + path('2', shift) + facades('2', shift)
        + water(shift) + reflect(shift) + ferry(shift) + coast(shift) + fdr(shift) + greens(shift) + path('3', shift) + facades('3', shift) + ri_greens(shift) + bridges(shift) + trains(shift) + sparkles(shift) + extras(shift) + lights(shift))
L, R = panel(0), panel(220)   # the right panel shows x 220 to 440 (a shift of 230, as the old drawing had, left a ten-unit gap at its left edge)
if '--svg' in sys.argv:
    out = sys.argv[sys.argv.index('--svg') + 1]
    svg = L.replace('data-depth="j" ', 'fill-x="#b4927a" ').replace('data-depth="0" ', 'fill-x="#9aa0b4" ').replace('data-depth="1" ', 'fill-x="#c5c8d6" ').replace('data-depth="2" ', 'fill-x="#eceef4" ').replace('data-depth="w" ', 'fill-x="#7f8fb0" ').replace('data-depth="3" ', 'fill-x="#ffffff" ')
    import re
    COL = {'j': '#b4927a', '0': '#9aa0b4', '1': '#c5c8d6', '2': '#eceef4', '3': '#ffffff', 'w': '#3e6fc0', 'c': '#8d8f9c', 'g': '#5f8a55', 'B': '#6b5a52'}
    svg = re.sub(r'<path data-depth="(\w)"( fill-rule="evenodd")? d="([^"]*)" fill="rgba\(12,15,25,\.96\)"/>', lambda m: '<path%s d="%s" fill="%s"/>' % (m.group(2) or '', m.group(3), COL.get(m.group(1), '#eceef4')), L)
    svg = re.sub(r'<path data-depth="\w" d="([^"]*)" fill="none" stroke="[^"]*"', lambda m: '<path d="%s" fill="none" stroke="#4a3c38"' % m.group(1), svg)
    MC = {'G': 'rgba(96,150,205,.62)', 'U': 'rgba(110,170,160,.6)', 'D': 'rgba(46,52,64,.7)', 'B': 'rgba(176,96,66,.55)', 'C': 'rgba(196,196,190,.35)', 'S': 'rgba(176,188,200,.4)', 'K': 'rgba(170,110,70,.6)'}
    svg = re.sub(r'<rect data-m="(.)"( data-z="0")? ([^>]*?) fill="none"/>', lambda m: '<rect ' + m.group(3) + ' fill="' + MC[m.group(1)] + '"/>', svg)
    svg = re.sub(r'<rect data-f="(.)" ([^>]*?) fill="none"/>', lambda m: '<rect ' + m.group(2) + ' fill="url(#w' + ('g' if m.group(1) == 'q' else m.group(1)) + ')"/>', svg)
    open(out + '.svg', 'w').write('<svg xmlns="http://www.w3.org/2000/svg" viewBox="-2 72 224 56" width="1792" height="448"><defs><pattern id="wg" patternUnits="userSpaceOnUse" width="0.5" height="0.46"><rect x="0.1" y="0.1" width="0.3" height="0.24" fill="rgba(20,28,48,.3)"/></pattern><pattern id="wv" patternUnits="userSpaceOnUse" width="0.36" height="3"><rect x="0.1" y="0" width="0.16" height="3" fill="rgba(20,28,48,.3)"/></pattern><pattern id="wh" patternUnits="userSpaceOnUse" width="3" height="0.5"><rect x="0" y="0.14" width="3" height="0.2" fill="rgba(20,28,48,.3)"/></pattern><pattern id="wp" patternUnits="userSpaceOnUse" width="0.7" height="0.62"><rect x="0.2" y="0.16" width="0.28" height="0.3" fill="rgba(20,28,48,.3)"/></pattern></defs><rect x="-10" y="60" width="240" height="70" fill="#c98a4a"/>' + svg + '</svg>')
if '--write' in sys.argv:
    # THE SKYLINE LIVES ON THE CDN (2026-12-06, user: "lets do it all"): 876 KB of drawing in index.html went to every visitor, golden hour open or not.
    # --write puts L and R in a file named by its own hash (sky/skyline_nyc.<hash>.json, cached for a year: a new drawing is a new name), uploads it with
    # rclone, writes a same-named copy at the repo root for the localhost preview (gitignored: the CDN only answers bluishvoid.com), and puts only the
    # file's name into index.html (GH_LANDSCAPES.city.src); the page fetches it when the city skyline is first shown.
    import hashlib, json, subprocess, glob
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
    blob = json.dumps({'L': L, 'R': R}, separators=(',', ':')); hx = hashlib.sha1(blob.encode()).hexdigest()[:10]; name = 'skyline_nyc.%s.json' % hx
    for old in glob.glob(os.path.join(root, 'skyline_nyc.*.json')): os.remove(old)
    lp = os.path.join(root, name); open(lp, 'w', encoding='utf-8').write(blob)
    if '--no-upload' not in sys.argv:
        subprocess.run(['rclone', 'copyto', lp, 'r2:bluishvoid-bg/sky/' + name, '--s3-no-check-bucket', '--header-upload', 'Content-Type: application/json',
                        '--header-upload', 'Cache-Control: public, max-age=31536000, immutable'], check=True)
        print('uploaded sky/' + name)
    p = os.path.join(root, 'index.html'); s = open(p, encoding='utf-8').read()
    a = s.index("    city: {\n"); b = s.index("\n    },", a)
    new = ("    city: {\n      // MANHATTAN FROM THE EAST (2026-12-05), south on the left: generated by _cloudlab/manhattan_skyline.py from each tower's place along the island and its height.\n"
           "      // Do not edit by hand: change the script and run it with --write, which uploads the drawing (L and R) to the CDN as the file named here and fetched by\n"
           "      // setGHLandscape when the city skyline is first shown. Silhouettes back to front (data-depth j, 0, 1, 2, w, 3), then the lights window._ghCleanSky turns on after dark.\n"
           "      src: '" + name + "',\n"
           "      L: GH_LANDSCAPES_PENDING_L,\n      R: GH_LANDSCAPES_PENDING_R")
    s = s[:a] + new + s[b:]; open(p, 'w', encoding='utf-8').write(s)
print('L', len(L), 'R', len(R), 'tallest y', round(min(BASE - max(h) / FPU for h in zip(*profs.values())), 1), 'WTC x', round(X(0.58), 1), 'ESB x', round(X(3.62), 1), 'CPT x', round(X(4.84), 1))
