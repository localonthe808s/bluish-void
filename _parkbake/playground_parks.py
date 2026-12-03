"""PLAYGROUNDS TAGGED AS PARKS, LEFT UNCOLORED (2026-12-03, user: "there are some green patches that were just children playgrounds,
i want to stop that"): city parks departments call a fenced play lot a park, and OSM follows (leisure=park, name "... Playground").
The park fill already skips leisure=playground; this lists every park-class way and relation in the lower 48 whose NAME says it is a
playground, tot lot or play area, as the basemap's own feature ids (way id + 2^45, relation id + 3*2^45, as in private_parks.py)
-> playground_parks.json, a sorted id list the park fill skips. The block holding New York goes first.

Run: python3 _parkbake/playground_parks.py out.json"""
import json, subprocess, sys, time
EPS = ['https://overpass-api.de/api/interpreter', 'https://overpass.kumi.systems/api/interpreter']
CLS = '^(park|garden|recreation_ground|village_green|common|dog_park)$'
NAME = 'playground|tot lot|totlot|playlot|play lot|play area'
Q = '[out:json][timeout:180];(way["leisure"~"%s"]["name"~"%s",i]({s},{w},{n},{e});relation["leisure"~"%s"]["name"~"%s",i]({s},{w},{n},{e}););out ids;' % (CLS, NAME, CLS, NAME)
ids = set(); W2 = 2 ** 45; failed = []
CELLS = [(la, lo) for la in range(24, 50, 5) for lo in range(-125, -66, 5)]
CELLS.sort(key=lambda c: c != (39, -75))
for n, (lat, lon) in enumerate(CELLS):
    q = Q.format(s=lat, w=lon, n=min(50, lat + 5), e=min(-66, lon + 5)); el = None
    for k in range(6):
        try:
            d = subprocess.run(['curl', '-s', '-m', '240', '-A', 'bluishvoid.com map', '--data-urlencode', 'data=' + q, EPS[(n + k) % 2]], capture_output=True, check=True).stdout
            el = json.loads(d)['elements']; break
        except Exception as ex:
            print('  retry', lat, lon, str(ex)[:80], flush=True); time.sleep(15 + 15 * k)
    if el is None: failed.append((lat, lon)); print('FAILED block', lat, lon, flush=True); continue
    for x in el: ids.add(x['id'] + (W2 if x['type'] == 'way' else 3 * W2))
    print(lat, lon, len(el), 'total', len(ids), flush=True)
    json.dump(sorted(ids), open(sys.argv[1], 'w'), separators=(',', ':'))
    time.sleep(10)
print('done', len(ids), 'failed', failed)
