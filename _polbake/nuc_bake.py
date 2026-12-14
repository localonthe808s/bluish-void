#!/usr/bin/env python3
"""NUCLEAR on LAND > POLLUTION (user 2026-12-13: "is there nuclear test sites we could add to pollution?" -> "do 1 2 3").

One small file, pol/nuc_v1.json (the page's PLD module, sets nt and ns):

  t  every nuclear explosion 1945-1998 from SIPRI's list (Bergkvist & Ferm 2000, "Nuclear Explosions 1945-1998", as published
     by data-is-plural: github.com/data-is-plural/nuclear-explosions), plus North Korea's six tests at Punggye-ri (2006-2017),
     whose yields are seismic ESTIMATES with wide ranges (marked as such on the card).
     row: [lat, lon, yyyymmdd, country, site, yield_lo_kt, yield_hi_kt, purpose, name, type, est]
  s  the US Department of Energy's Office of Legacy Management sites (its public site pins: gems.lm.doe.gov Site_Features/11),
     the places the bomb was made, milled or tested that are now in cleanup or long-term care, plus the Santa Susana Field
     Laboratory (its 1959 reactor accident; cleanup run by DOE and California, so not on LM's list).
     row: [lat, lon, name, program, transfer_year, url]

The test list is history and the site list changes a few times a year: run by hand.
    python3 _polbake/nuc_bake.py OUTDIR            then rclone OUTDIR/nuc_v1.json to r2:bluishvoid-bg/pol/
(Fallout by county, item 2 of the request, waits on Philippe et al.'s county data on Dryad, doi:10.5061/dryad.cvdncjtkc,
 still unpublished on 2026-12-13; NCI's 1997 county tables are not downloadable.)
"""
import sys, os, csv, io, json, re, urllib.request

UA = {'User-Agent': 'Mozilla/5.0 (bluishvoid nuclear bake)'}
def get(u): return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=120).read()

SIPRI = 'https://raw.githubusercontent.com/data-is-plural/nuclear-explosions/master/data/sipri-report-explosions.csv'
SIPRI_ALT = 'https://raw.githubusercontent.com/rfordatascience/tidytuesday/master/data/2019/2019-08-20/nuclear_explosions.csv'
LM = 'https://gems.lm.doe.gov/arcgis/rest/services/Site_Features/MapServer/11/query?where=1%3D1&outFields=*&returnGeometry=true&outSR=4326&f=json'
# North Korea, Punggye-ri (41.28 N, 129.08 E): yields from seismic estimates, which differ widely between agencies
NK = [('20061009', 0.5, 2, 'FIRST TEST'), ('20090525', 2, 5.4, 'SECOND TEST'), ('20130212', 6, 16, 'THIRD TEST'),
      ('20160106', 7, 16, 'FOURTH TEST'), ('20160909', 10, 25, 'FIFTH TEST'), ('20170903', 70, 280, 'SIXTH TEST')]
SSFL = [34.2318, -118.7027, 'Santa Susana Field Laboratory, CA', 'SSFL', 0, 'https://www.energy.gov/em/etec']

def num(v):
    try: return round(float(v), 3)
    except Exception: return 0.0

def main(out):
    try: raw = get(SIPRI).decode('utf-8', 'replace'); src = 'data-is-plural'
    except Exception: raw = get(SIPRI_ALT).decode('utf-8', 'replace'); src = 'tidytuesday copy'
    R = list(csv.DictReader(io.StringIO(raw)))
    k = lambda r, *names: next((r[n] for n in names if n in r and r[n] not in (None, '')), '')
    T = []; nloc = [0]
    for r in R:
        la, lo = num(k(r, 'latitude')), num(k(r, 'longitude'))
        if not (la or lo): nloc[0] += 1; continue   # 24 Soviet peaceful explosions have no location in the list
        nm = k(r, 'name').strip(); nm = '' if nm.upper() in ('NA', 'N/A', '') else nm
        T.append([la, lo, int(k(r, 'date_long', 'date') or 0), k(r, 'country').strip(), k(r, 'region').strip(), num(k(r, 'yield_lower', 'yield_1')), num(k(r, 'yield_upper', 'yield_u')),   # (data-is-plural names them yield_1 / yield_u)
                  k(r, 'purpose').strip(), nm, k(r, 'type').strip(), 0])
    FIX = {'TRINITY': (33.6773, -106.4754), 'LITTLEBOY': (34.3955, 132.4536), 'FATMAN': (32.7737, 129.8633)}   # SIPRI's points are coarse; these three are known to the meter
    for r in T:
        if r[8] in FIX and r[2] in (19450716, 19450805, 19450809): r[0], r[1] = FIX[r[8]]
    for d, lo_, hi_, nm in NK: T.append([41.28, 129.08, int(d), 'NKOREA', 'PUNGGYE-RI', lo_, hi_, 'WR', nm, 'TUNNEL', 1])
    T.sort(key=lambda r: r[6])   # small first, so the big ones paint on top
    j = json.loads(get(LM)); S = []
    for f in j['features']:
        a = f['attributes']; m = re.search(r'href="([^"]+)"', a.get('factSheet') or '') or re.search(r'href="([^"]+)"', a.get('webPage') or '')
        if not a.get('regulatoryDriver') or a['regulatoryDriver'] == 'State Water Quality Standards': continue   # calibration pads and a geothermal plant: not nuclear contamination
        S.append([round(a['latitude'], 5), round(a['longitude'], 5), a['name'], a.get('regulatoryDriver') or '', a.get('transferYear') or 0, m.group(1) if m else 'https://www.energy.gov/lm/office-legacy-management'])
    S.append(SSFL)
    os.makedirs(out, exist_ok=True); p = os.path.join(out, 'nuc_v1.json')
    json.dump({'t': T, 's': S, 'src': src, 'n': len(T), 'noloc': nloc[0]}, open(p, 'w'), separators=(',', ':'))
    print('wrote', p, len(T), 'tests,', len(S), 'sites,', os.path.getsize(p) // 1024, 'KB')

if __name__ == '__main__': main(sys.argv[1] if len(sys.argv) > 1 else 'out')
