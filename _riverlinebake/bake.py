#!/usr/bin/env python3
"""EACH GAUGE'S RIVER, BAKED (user 2026-12-24: "fix 1 and 2" -- the RIVER FLOW map asked USGS NLDI for every lit gauge's river,
two requests a gauge, up to 180 a view, out of the 1,000 an hour USGS allows each browser). The rivers do not move, so they are
asked for here once and served from our CDN:

  rivers/lines/l_<LAT>_<LON>.json   every stream gauge in that 2-degree cell (LAT/LON = its south-west corner):
                                    {"<USGS-id>": [[lat, lon], ...] | null}, about 19 miles up and down the main stem from the
                                    gauge (NLDI UM + DM flowlines, distance 30 km), ordered the way the water runs, simplified to
                                    ~15 m; null = NLDI has no river for that gauge (not asked again for 30 days)
  rivers/lines/index.json           {"built", "cells": [...], "done", "total"}

The page uses the baked line when its cell has the gauge and asks NLDI itself (at most 40 a view) only when it does not.
USGS allows this runner 1,000 requests an hour too, so each call takes up to RUN_MAX gauges not yet baked (nearest Charleston,
New York and Los Angeles first) and stops at the first rate limit, keeping what it has, and writes OUTDIR/left (how many are
still to do). The workflow calls it up to 5 times a run, an hour apart on the same runner (user 2026-12-26: "do the multi-batch
bake"; GitHub starts the hourly schedule only about 5 times a day); after the country is done a run only picks up new gauges.

    python3 bake.py OUTDIR [RUN_MAX]
"""
import datetime, json, math, os, sys, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
UA = {'User-Agent': 'BluishVoid/1.0 (https://bluishvoid.com)'}
API = 'https://api.waterdata.usgs.gov/ogcapi/v1/collections/'
NLDI = 'https://api.water.usgs.gov/nldi/linked-data/nwissite/'
CDN = 'https://cdn.bluishvoid.com/rivers/lines/'
SEEDS = [(32.78, -79.93), (40.71, -74.0), (34.05, -118.25)]
class Limit(Exception): pass
def get(u, tries=3, limit_ok=False):
    for a in range(tries):
        try: return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60).read())
        except urllib.error.HTTPError as e:
            if e.code == 429: raise Limit()
            if e.code == 404: return None
        except Exception: pass
        time.sleep(3 * (a + 1))
    return None
def cell(la, lo): return 'l_%d_%d' % (math.floor(la / 2) * 2, math.floor(lo / 2) * 2)
def rdp(pts, eps):
    if len(pts) < 3: return pts
    keep = [False] * len(pts); keep[0] = keep[-1] = True; st = [(0, len(pts) - 1)]
    while st:
        i, j = st.pop(); ax, ay = pts[i]; bx, by = pts[j]; dx, dy = bx - ax, by - ay; L = dx * dx + dy * dy; best, bi = -1, -1
        for k in range(i + 1, j):
            px, py = pts[k]
            if L == 0: d = (px - ax) ** 2 + (py - ay) ** 2
            else:
                t = max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / L)); d = (px - ax - t * dx) ** 2 + (py - ay - t * dy) ** 2
            if d > best: best, bi = d, k
        if best > eps * eps: keep[bi] = True; st += [(i, bi), (bi, j)]
    return [p for p, k in zip(pts, keep) if k]
def line(gid):
    up = (get(NLDI + gid + '/navigation/UM/flowlines?distance=30&f=json') or {}).get('features') or []
    dn = (get(NLDI + gid + '/navigation/DM/flowlines?distance=30&f=json') or {}).get('features') or []
    up = up[::-1]; seen = {(f.get('properties') or {}).get('nhdplus_comid') for f in up}
    out = []
    for f in up + [f for f in dn if (f.get('properties') or {}).get('nhdplus_comid') not in seen]:
        g = f.get('geometry') or {}; cs = g.get('coordinates') or []
        if g.get('type') == 'MultiLineString': cs = [c for part in cs for c in part]
        for c in cs:
            if out and abs(out[-1][0] - c[1]) < 1e-7 and abs(out[-1][1] - c[0]) < 1e-7: continue
            out.append((c[1], c[0]))
    if len(out) < 2: return None
    k = math.cos(math.radians(out[0][0]))   # simplify in a local flat frame, ~15 m
    pl = rdp([(p[0], p[1] * k) for p in out], 15 / 111320)
    return [[round(p[0], 5), round(p[1] / k, 5)] for p in pl]
def main(out, run_max):
    od = os.path.join(out, 'lines'); os.makedirs(od, exist_ok=True)
    # every gauge reporting discharge in the last week, from the same feed the page reads
    G, url = {}, API + 'latest-continuous/items?f=json&parameter_code=00060&limit=10000&properties=monitoring_location_id,time&skipGeometry=false'
    while url:
        j = get(url)
        if not j: break
        for f in j.get('features') or []:
            p = f.get('properties') or {}; c = (f.get('geometry') or {}).get('coordinates')
            try: fresh = datetime.datetime.fromisoformat(p['time'].replace('Z', '+00:00')) > datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=7)
            except Exception: fresh = False
            if c and fresh: G[p['monitoring_location_id']] = (c[1], c[0])
        url = next((l['href'] for l in j.get('links') or [] if l.get('rel') == 'next'), None)
    print('gauges with flow', len(G))
    if len(G) < 3000: print('gauge list looks short, nothing written'); sys.exit(1)
    # what the CDN already holds
    idx = get(CDN + 'index.json?v=%d' % time.time()) or {}
    cells, stamp = {}, {}
    for k in idx.get('cells') or []: cells[k] = get(CDN + k + '.json?v=%d' % time.time()) or {}
    for k, v in (get(CDN + 'misses.json?v=%d' % time.time()) or {}).items(): stamp[k] = v
    have = {i for c in cells.values() for i, v in c.items() if v is not None}
    now = int(time.time()); retry = now - 30 * 86400
    todo = [i for i in G if i not in have and stamp.get(i, 0) < retry]
    todo.sort(key=lambda i: min((G[i][0] - a) ** 2 + ((G[i][1] - b) * math.cos(math.radians(a))) ** 2 for a, b in SEEDS))
    nall = len(todo); todo = todo[:run_max]; print('to bake this run', len(todo), 'of', nall, 'to do')
    stop = [False]; made = 0
    def one(gid):
        if stop[0]: return gid, 'skip'
        try: return gid, line(gid)
        except Limit: stop[0] = True; return gid, 'skip'
    with ThreadPoolExecutor(4) as ex:
        for gid, ln in ex.map(one, todo):
            if ln == 'skip': continue
            la, lo = G[gid]; c = cells.setdefault(cell(la, lo), {})
            if ln: c[gid] = ln; made += 1
            else: c[gid] = None; stamp[gid] = now   # the page then knows not to ask NLDI either
    print('baked', made, 'misses', sum(1 for v in stamp.values() if v == now), 'rate-limited' if stop[0] else '')
    for k, v in cells.items(): json.dump(v, open(os.path.join(od, k + '.json'), 'w'), separators=(',', ':'))
    json.dump(stamp, open(os.path.join(od, 'misses.json'), 'w'), separators=(',', ':'))
    done = sum(1 for c in cells.values() for v in c.values() if v)
    json.dump({'built': datetime.datetime.utcnow().strftime('%Y-%m-%dT%H:%MZ'), 'cells': sorted(k for k, v in cells.items() if v), 'done': done, 'total': len(G)},
              open(os.path.join(od, 'index.json'), 'w'), separators=(',', ':'))
    print('cells', len(cells), 'lines', done, 'of', len(G))
    # how many are still to do, for the workflow's batch loop (0 = it stops early)
    open(os.path.join(out, 'left'), 'w').write(str(nall - made - sum(1 for v in stamp.values() if v == now)))
if __name__ == '__main__': main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 420)
