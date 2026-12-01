"""THE PALEOEQUATOR on THE ROCK (2026-12-01; user: "what is a paleoequator" -> "add the paleoequator line to the rock as a toggle").

Where the equator of a past age runs across TODAY's map. Method: a 1.5 degree grid of present-day points is carried back to each age
with the plate model DEEP TIME uses (Cao et al. 2024, through the GPlates Web Service); each point comes back with the latitude it
had then (ocean floor younger than the age comes back empty). The line is the zero contour of that latitude, traced cell by cell
(marching squares) -- only through cells whose four corners all existed and whose paleolatitudes differ by under 9 degrees, so a
jump across a suture between two blocks that were far apart is not drawn as a line. The segments are chained into runs.

It is a MODEL's line: good to a few degrees for the last 300 million years, looser before; drawn soft on the page.
Run: python3 -I _paleobake/bake.py out.json      -> cdn geo/paleoeq_v1.json
"""
import json, sys, time, urllib.parse, urllib.request
AGES = [50, 100, 150, 200, 250, 300, 350, 400, 450, 500]; STEP = 1.5
LONS = [-180 + STEP * i for i in range(int(360 / STEP))]; LATS = [-81 + STEP * j for j in range(int(162 / STEP) + 1)]
def recon(pts, T):
    out = []
    for i in range(0, len(pts), 1200):
        d = urllib.parse.urlencode({'points': ','.join('%g,%g' % p for p in pts[i:i + 1200]), 'time': T, 'model': 'CAO2024', 'return_null_points': ''}).encode()
        for k in range(5):
            try:
                r = json.load(urllib.request.urlopen(urllib.request.Request('https://gws.gplates.org/reconstruct/reconstruct_points/', data=d, headers={'User-Agent': 'bluishvoid-bake/1.0 (paleoequator)'}), timeout=180)); break
            except Exception as e:
                print('  retry', k, e); time.sleep(5 + 10 * k)
        else: raise SystemExit('the plate service did not answer')
        out += [None if c is None or abs(c[1]) > 90 else c[1] for c in r['coordinates']]; time.sleep(.5)
    return out
def chain(segs):
    key = lambda p: (round(p[0], 3), round(p[1], 3)); ends = {}; used = [False] * len(segs)
    for i, (a, b) in enumerate(segs): ends.setdefault(key(a), []).append(i); ends.setdefault(key(b), []).append(i)
    runs = []
    for i in range(len(segs)):
        if used[i]: continue
        used[i] = True; run = [segs[i][0], segs[i][1]]
        for side in (0, 1):
            while True:
                tip = run[-1] if side == 0 else run[0]; nxt = [j for j in ends.get(key(tip), []) if not used[j]]
                if not nxt: break
                j = nxt[0]; used[j] = True; a, b = segs[j]; other = b if key(a) == key(tip) else a
                if side == 0: run.append(other)
                else: run.insert(0, other)
        runs.append(run)
    return runs
doc = {'v': 1, 'made': time.strftime('%Y-%m-%d'), 'src': 'GPlates Web Service, plate model of Cao et al. 2024 (CC BY 4.0)', 'step': STEP, 'ages': {}}
pts = [(lo, la) for la in LATS for lo in LONS]; W = len(LONS)
for T in AGES:
    P = recon(pts, T); segs = []; g = lambda i, j: P[j * W + (i % W)]
    for j in range(len(LATS) - 1):
        for i in range(W):
            c = [g(i, j), g(i + 1, j), g(i + 1, j + 1), g(i, j + 1)]
            if any(v is None for v in c) or max(c) - min(c) > 9: continue
            xy = [(LONS[i], LATS[j]), (LONS[i] + STEP, LATS[j]), (LONS[i] + STEP, LATS[j + 1]), (LONS[i], LATS[j + 1])]; cross = []
            for a in range(4):
                b = (a + 1) % 4
                if (c[a] > 0) != (c[b] > 0):
                    t = c[a] / (c[a] - c[b]); cross.append((xy[a][0] + (xy[b][0] - xy[a][0]) * t, xy[a][1] + (xy[b][1] - xy[a][1]) * t))
            if len(cross) == 2: segs.append((cross[0], cross[1]))
            elif len(cross) == 4: segs.append((cross[0], cross[1])); segs.append((cross[2], cross[3]))
    runs = [r for r in chain(segs) if len(r) >= 4]
    doc['ages'][str(T)] = [[[round(x, 2), round(y, 2)] for x, y in r] for r in runs]
    print(T, 'Ma:', sum(1 for v in P if v is not None), 'points existed;', len(segs), 'segments ->', len(runs), 'runs', flush=True)
json.dump(doc, open(sys.argv[1], 'w'), separators=(',', ':'))
