#!/usr/bin/env python3
"""GREENLAND'S ICE SHEET, LIVE (user 2026-11-30, after asking about the GIANT project: "could you just add those visuals to the cold
blob area in OCEAN as a toggle?"). GEUS's PROMICE and GC-Net automatic weather stations stand on and around the ice sheet and send
an hourly reading by satellite (thredds.geus.dk, "freely available"; Fausto et al. 2021 and How et al. 2026, ESSD). Each site's
hourly file is the whole record (tens of MB), so only its head (the column names) and its last few kilobytes are read.

Out: R2 ice/greenland_aws.json = { built, src, s: [[site, lat, lon, alt_m, time_ms, air_C, wind_ms, type], ...] } -- a site is
listed only if it has an air temperature in the last 48 hours. Run: python3 _greenbake/bake.py [--dry]
"""
import csv, io, json, os, subprocess, sys, tempfile, time, calendar, urllib.request
from concurrent.futures import ThreadPoolExecutor

B = 'https://thredds.geus.dk/thredds/fileServer/aws/'
UA = {'User-Agent': 'bluishvoid.com greenland stations bake'}

def get(url, rng=None, tries=3):
    h = dict(UA)
    if rng: h['Range'] = 'bytes=%d-%d' % rng
    for i in range(tries):
        try: return urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=60).read()
        except Exception as e: err = e; time.sleep(3 + 4 * i)
    raise err

def size(url):
    for i in range(3):
        try: return int(urllib.request.urlopen(urllib.request.Request(url, headers=UA, method='HEAD'), timeout=40).headers['Content-Length'])
        except Exception as e: err = e; time.sleep(3)
    raise err

def one(site):
    sid = site['site_id']; url = B + 'l3sites/csv/hour/%s_hour.csv' % sid
    try:
        n = size(url); cols = get(url, (0, 2999)).decode('utf-8', 'replace').split('\n', 1)[0].strip().split(',')
        rows = get(url, (max(0, n - 60000), n - 1)).decode('utf-8', 'replace').split('\n')[1:]
        it, iw = cols.index('t_u'), cols.index('wspd_u') if 'wspd_u' in cols else -1
        il = cols.index('t_l') if 't_l' in cols else -1                     # a two-boom station whose upper sensor is out still has the lower one
        for ln in reversed(rows):
            c = ln.split(',')
            if len(c) <= it: continue
            if not c[it] and il >= 0 and len(c) > il and c[il]: c[it] = c[il]
            if not c[it]: continue
            t = calendar.timegm(time.strptime(c[0][:19], '%Y-%m-%d %H:%M:%S'))
            if time.time() - t > 48 * 3600: return None
            ws = round(float(c[iw]), 1) if iw >= 0 and len(c) > iw and c[iw] else None
            return [sid, round(float(site['latitude_last_valid'] or site['latitude_installation']), 4), round(float(site['longitude_last_valid'] or site['longitude_installation']), 4),
                    round(float(site['altitude_last_valid'] or site['altitude_installation'] or 0)), t * 1000, round(float(c[it]), 1), ws, site.get('location_type') or '']
    except Exception as e:
        print('skip', sid, str(e)[:120], flush=True)
    return None

def main():
    sites = list(csv.DictReader(io.StringIO(get(B + 'metadata/AWS_sites_metadata.csv').decode('utf-8', 'replace'))))
    with ThreadPoolExecutor(8) as ex: got = [r for r in ex.map(one, sites) if r]
    if len(got) < 10: raise SystemExit('only %d of %d sites reported: not publishing' % (len(got), len(sites)))
    got.sort(key=lambda r: -r[1])
    out = {'built': int(time.time() * 1000), 'src': 'GEUS PROMICE and GC-Net automatic weather stations, thredds.geus.dk', 'sites': len(sites), 's': got}
    warm = max(got, key=lambda r: r[5]); print(len(got), 'of', len(sites), 'sites; above freezing', sum(1 for r in got if r[5] > 0), '; warmest', warm[0], warm[5], 'C', flush=True)
    p = os.path.join(tempfile.mkdtemp(), 'greenland_aws.json'); json.dump(out, open(p, 'w'), separators=(',', ':'))
    if '--dry' in sys.argv: print(p, os.path.getsize(p), 'bytes'); print(json.dumps(got[:3])); return
    cmd = (['aws', 's3', 'cp', p, 's3://bluishvoid-bg/ice/greenland_aws.json', '--content-type', 'application/json', '--cache-control', 'public, max-age=900',
            '--endpoint-url', 'https://%s.r2.cloudflarestorage.com' % os.environ['R2_ACCOUNT_ID'], '--only-show-errors'] if os.environ.get('R2_ACCOUNT_ID')
           else ['rclone', 'copyto', p, 'r2:bluishvoid-bg/ice/greenland_aws.json', '--s3-no-check-bucket', '--header-upload', 'Content-Type: application/json', '--header-upload', 'Cache-Control: public, max-age=900'])
    subprocess.run(cmd, check=True); print('uploaded')

if __name__ == '__main__': main()
