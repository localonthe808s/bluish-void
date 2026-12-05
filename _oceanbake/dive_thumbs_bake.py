#!/usr/bin/env python3
"""A PICTURE FOR EVERY ROBOT DIVE (2026-12-04, user on the TRENCHES panel's ROBOT DIVES list: "i want a visual on the right for each at least").
For every NOAA Okeanos Explorer ROV dive in or near a trench (the dive list RESEARCH SHIPS reads, cut to each trench's outline box + 1.5 degrees),
one frame from NOAA's own highlight imagery for that cruise (NCEI: .../oer/video/<CRUISE>/Products/HighlightImagery/, public domain), chosen from the
frames whose UTC time stamp falls inside the dive (start = the list's date + time, length = DiveDuration): only the robot's own camera (ROVHD) where
there are any, up to four candidates spread through the dive, the most colorful one kept. 2010 cruises: the dive's own Imagery folder. Written 640 x 360 WebP.

  python3 _oceanbake/dive_thumbs_bake.py WORK/trenches_v3.json OUT     -> OUT/<CRUISE>_<DIVEnn>.webp, OUT/index.json {"v":1,"have":[keys]}
  rclone copy OUT r2:bluishvoid-bg/ocean/dives/v1 --s3-no-check-bucket
"""
import datetime as dt, io, json, os, re, sys, time, urllib.parse, urllib.request
import numpy as np
from PIL import Image
UA = {'User-Agent': 'bluishvoid-bake/1.0 (ocean)'}
FS = 'https://services2.arcgis.com/C8EMgrsFcRFL6LrL/arcgis/rest/services/EX_ROV_Dive_Pts/FeatureServer/0/query'
NCEI = 'https://www.ncei.noaa.gov/data/oceans/oer/video/%s/Products/HighlightImagery/'
def get(u, t=90):
    for k in range(4):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=t).read()
        except urllib.error.HTTPError as e:
            if e.code in (403, 404): raise
            err = e
        except Exception as e: err = e
        time.sleep(3 * (k + 1))
    raise err
def dives(T):
    out = {}
    for t in T:
        lo0 = t['deep']['lo']; los = [(c[0] - lo0 + 540) % 360 - 180 + lo0 for R in t['o'] for c in R]; las = [c[1] for R in t['o'] for c in R]
        W, E, S, N = min(los) - 1.5, max(los) + 1.5, min(las) - 1.5, max(las) + 1.5
        lonq = '(longitude>=%.2f OR longitude<=%.2f)' % (W + 360, E) if W < -180 else '(longitude>=%.2f OR longitude<=%.2f)' % (W, E - 360) if E > 180 else '(longitude>=%.2f AND longitude<=%.2f)' % (W, E)
        q = 'latitude>=%.2f AND latitude<=%.2f AND %s' % (S, N, lonq)
        j = json.loads(get(FS + '?where=' + urllib.parse.quote(q) + '&outFields=cruise_id,dive_id,date,time,DiveDuration&returnGeometry=false&f=json'))
        for f in j.get('features', []): a = f['attributes']; out[(a['cruise_id'], a['dive_id'])] = a
    return out
def score(im):
    a = np.asarray(im.convert('HSV').resize((96, 54))).astype(float); s, v = a[..., 1] / 255, a[..., 2] / 255
    return float((s * v).mean() + 0.6 * v.std())            # color where it is lit, and contrast; a murky blue frame scores low
def main():
    T = json.load(open(sys.argv[1]))['T']; out = sys.argv[2]; os.makedirs(out, exist_ok=True); D = dives(T); print(len(D), 'dives'); lists = {}; have = []
    for (cr, dv), a in sorted(D.items()):
        key = '%s_%s' % (cr, dv); p = os.path.join(out, key + '.webp')
        if os.path.exists(p): have.append(key); continue
        if cr not in lists:
            try: lists[cr] = re.findall(r'href="([^"]+\.jpe?g)"', get(NCEI % cr).decode('utf-8', 'replace'), re.I)
            except Exception as e: lists[cr] = []; print('  no highlight imagery for', cr, e)
        hh, mm = (str(a.get('time') or '0:0').split(':') + ['0'])[:2]
        t0 = dt.datetime.utcfromtimestamp(a['date'] / 1000) + dt.timedelta(hours=int(hh), minutes=int(mm)); d = [int(x) for x in str(a.get('DiveDuration') or '8:0:0').split(':')] + [0, 0]
        t1 = t0 + dt.timedelta(hours=d[0], minutes=d[1]) + dt.timedelta(minutes=30); t0 -= dt.timedelta(minutes=30); C = []
        for f in lists[cr]:
            m = re.search(r'_(\d{8}T\d{6})Z_', f)
            if not m or re.search(r'TEAM|CRROBO|SHIP|DECK|CTD|_MAP', f, re.I): continue
            ts = dt.datetime.strptime(m.group(1), '%Y%m%dT%H%M%S')
            if t0 <= ts <= t1: C.append(f)
        base = NCEI % cr
        rov = [f for f in C if re.search(r'ROVHD', f, re.I)]            # the robot's own HD camera; deck, ship and screen shots also sit in the folder (seen on the first run)
        if rov: C = rov
        if not C:   # older cruises (2010) have no highlight folder: the dive's own image folder, .../<CRUISE>/Imagery/<CRUISE>_<DIVEnn>_<date>/
            try:
                root = 'https://www.ncei.noaa.gov/data/oceans/oer/video/%s/Imagery/' % cr
                if (cr, 'img') not in lists: lists[(cr, 'img')] = re.findall(r'href="(%s_DIVE\d+_\d+/)"' % cr, get(root).decode('utf-8', 'replace'))
                sub = [d2 for d2 in lists[(cr, 'img')] if ('_%s_' % dv) in d2]
                if sub:
                    base = root + sub[0]; C = [f for f in re.findall(r'href="([^"?]+\.jpe?g)"', get(base).decode('utf-8', 'replace'), re.I) if not re.search(r'TEAM|CRROBO|SHIP|DECK|CTD|_MAP', f, re.I)]
            except Exception as e: print('  ', key, e)
        if not C: print('  no frame for', key); continue
        pick = [C[int(i * (len(C) - 1) / 3)] for i in range(4)] if len(C) > 4 else C; best = None
        for f in dict.fromkeys(pick):
            try: im = Image.open(io.BytesIO(get(base + f))).convert('RGB')
            except Exception as e: print('  ', f, e); continue
            sc = score(im)
            if best is None or sc > best[0]: best = (sc, im, f)
        if not best: continue
        im = best[1]; w, h = im.size; th = round(w * 9 / 16)
        if th < h: im = im.crop((0, (h - th) // 2, w, (h - th) // 2 + th))
        im.resize((640, 360), Image.LANCZOS).save(p, 'WEBP', quality=78, method=6); have.append(key); print(key, best[2], 'of', len(C), flush=True)
    json.dump(dict(v=1, have=sorted(have)), open(os.path.join(out, 'index.json'), 'w'), separators=(',', ':')); print(len(have), 'of', len(D), 'dives have a picture')
if __name__ == '__main__':
    main()
