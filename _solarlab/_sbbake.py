#!/usr/bin/env python3
"""THE BELTS, REAL (2026-12-15). The solar map's two belts were rocks scattered at random; now each rock is a real body, drawn where
its orbit puts it on the map's date. Orbits from JPL's Small-Body Database query API (public domain):
  https://ssd-api.jpl.nasa.gov/sbdb_query.api?fields=full_name,a,e,i,om,w,ma,epoch,H,class&sb-kind=a&sb-class=<C>&sb-cdata=<H limit>
    mb.json   sb-class=MBA,IMB,OMB  H < 11.5   (main belt; the Hildas ride along in the outer belt)
    tj.json   sb-class=TJN          H < 12.5   (Jupiter Trojans, the two swarms 60 deg ahead of and behind Jupiter)
    tno.json  sb-class=TNO          H < 7.5    (trans-Neptunian objects)
The brightest (largest) of each are kept: 900 main belt, 300 Trojans, 1,000 beyond Neptune.
Out: _solarlab/belts.json  {asteroid: [[a, e, i, node, peri, M, epoch JD, H, name]...], kuiper: [...]}
    python3 _solarlab/_sbbake.py /path/to/dir"""
import json, os, sys
SRC = sys.argv[1]
def rows(tag, n):
    d = json.load(open(os.path.join(SRC, tag + '.json'))); out = []
    for r in d['data']:
        try: a, e, i, om, w, ma, ep, H = (float(x) for x in r[1:9])
        except (TypeError, ValueError): continue
        nm = r[0].strip(); nm = nm.split('(')[0].strip() if '(' in nm else nm
        parts = nm.split(None, 1); nm = parts[1] if len(parts) > 1 and parts[0].isdigit() else nm
        out.append([round(a, 4), round(e, 4), round(i, 2), round(om, 2), round(w, 2), round(ma, 2), ep, round(H, 2), nm])
    out.sort(key=lambda q: q[7]); return out[:n]
mb, tj, tno = rows('mb', 900), rows('tj', 300), rows('tno', 1000)
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'belts.json')
json.dump({'what': 'real small bodies for the solar map belts: [a AU, e, i deg, node deg, arg of perihelion deg, mean anomaly deg at epoch, epoch JD (TDB), H, name]; JPL SBDB',
           'asteroid': mb + tj, 'kuiper': tno}, open(OUT, 'w'), separators=(',', ':'))
print('main belt %d (H %.1f..%.1f) · Trojans %d · beyond Neptune %d (a %.0f..%.0f AU) -> %.0f KB' % (len(mb), mb[0][7], mb[-1][7], len(tj), len(tno), min(r[0] for r in tno), max(r[0] for r in tno), os.path.getsize(OUT) / 1024))
