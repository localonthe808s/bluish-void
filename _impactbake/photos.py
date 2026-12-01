"""PHOTOS for the IMPACTS cards (2026-12-01; user: "are there photos of the craters in impacts like we did for volcanos?" -> "do 1 and 2").

For each structure in the bake's json (its Wikipedia article title in `t`): the article's lead image, when it is a PHOTO under an open
license. Maps, locators, diagrams and logos are refused by file name; a license that is not public domain / CC0 / CC BY / CC BY-SA is
refused. The picture is fetched at 960 px wide and written to <out>/impact/v1/<slug>.jpg (.png kept as is) for our own bucket; the
json gains ph (file), pc (who made it), pl (license) and pu (its Commons page).

Wikipedia rate-limits bursts (429): 40 titles a request, 2 s apart, pictures 1 s apart.
Run: python3 -I _impactbake/photos.py in.json out_dir out.json
"""
import html, json, os, re, sys, time, urllib.parse, urllib.request
UA = {'User-Agent': 'bluishvoid-bake/1.0 (impact structures; https://bluishvoid.com)'}
API = 'https://en.wikipedia.org/w/api.php?'
def api(**q):
    q.update(format='json', formatversion='2')
    for k in range(5):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(API + urllib.parse.urlencode(q), headers=UA), timeout=60))
        except Exception as e:
            print('  retry', k, e); time.sleep(8 + 10 * k)
    return {}
def plain(s): return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', s or ''))).strip()
BAD = re.compile(r'map|locat|locator|diagram|svg$|logo|icon|flag|coat_of|cross.?section|geolog|schema|chart|relief|topograph|position|blank|stub|question|commons-|symbol', re.I)
OK = re.compile(r'^(public domain|pd\b|cc0|cc by(-sa)?( |-)?[\d.]*)', re.I)
src, out_dir, out = sys.argv[1], sys.argv[2], sys.argv[3]
doc = json.load(open(src)); D = doc['d']; os.makedirs(out_dir + '/impact/v1', exist_ok=True)
titles = sorted(set(o['t'] for o in D if o.get('t'))); lead = {}
for i in range(0, len(titles), 40):
    j = api(action='query', prop='pageimages', piprop='name', pilimit='50', redirects='1', titles='|'.join(titles[i:i + 40]))
    q = j.get('query', {}); back = {}
    for n in q.get('normalized', []) + q.get('redirects', []): back[n['to']] = back.get(n['from'], n['from'])
    for p in q.get('pages', []):
        if p.get('pageimage'):
            t = p['title']
            while t in back and back[t] != t and back[t] not in titles: t = back[t]
            lead[back.get(p['title'], p['title'])] = p['pageimage']; lead[p['title']] = p['pageimage']
    time.sleep(2)
print(len(titles), 'articles;', len(set(lead.values())), 'lead images')
files = sorted(set(f for f in lead.values() if not BAD.search(f))); info = {}
for i in range(0, len(files), 40):
    j = api(action='query', prop='imageinfo', iiprop='url|extmetadata|mime', iiurlwidth='960', titles='|'.join('File:' + f for f in files[i:i + 40]))
    q = j.get('query', {}); norm = dict((n['to'], n['from']) for n in q.get('normalized', []))
    for p in q.get('pages', []):
        ii = (p.get('imageinfo') or [None])[0]
        if not ii: continue
        key = norm.get(p['title'], p['title'])[5:].replace(' ', '_'); info[key] = ii; info[p['title'][5:].replace(' ', '_')] = ii
    time.sleep(2)
# looked at, one by one, on a contact sheet (2026-12-01): these lead images are a map, a diagram, a stamp, a sign or a blank frame, not the crater
NOT_A_PHOTO = {'Tunnunik', 'Chicxulub', 'Ames', 'Manson', 'Rock Elm', 'Wetumpka', 'Decorah crater', 'Brushy Creek Feature', 'Ilyinets', 'Iso-Naakkima', 'Lumparn', 'Mjølnir', 'Rochechouart', 'Woodleigh'}
kept = 0; why = {}
for o in D:
    f = lead.get(o.get('t') or '')
    if o['n'] in NOT_A_PHOTO: why['not a photo (reviewed)'] = why.get('not a photo (reviewed)', 0) + 1; continue
    if not f: why['no lead image'] = why.get('no lead image', 0) + 1; continue
    if BAD.search(f): why['map or diagram'] = why.get('map or diagram', 0) + 1; continue
    ii = info.get(f.replace(' ', '_'))
    if not ii or not str(ii.get('mime', '')).startswith('image/') or ii.get('mime') == 'image/svg+xml': why['no info'] = why.get('no info', 0) + 1; continue
    m = ii.get('extmetadata') or {}; lic = plain((m.get('LicenseShortName') or {}).get('value'))
    if not OK.match(lic): why['license ' + lic[:20]] = why.get('license ' + lic[:20], 0) + 1; continue
    who = plain((m.get('Artist') or {}).get('value')) or plain((m.get('Credit') or {}).get('value'))
    who = re.sub(r'\s*\(talk\).*$', '', who)[:90]
    ext = '.png' if ii.get('mime') == 'image/png' else '.jpg'
    slug = re.sub(r'[^a-z0-9]+', '-', o['n'].lower()).strip('-') + ext; dst = out_dir + '/impact/v1/' + slug
    if not os.path.exists(dst):
        try:
            b = urllib.request.urlopen(urllib.request.Request(ii.get('thumburl') or ii['url'], headers=UA), timeout=90).read()
            if len(b) < 4000: raise ValueError('tiny')
            open(dst, 'wb').write(b); time.sleep(1)
        except Exception as e:
            why['fetch failed'] = why.get('fetch failed', 0) + 1; print('  no picture for', o['n'], e); continue
    o['ph'] = slug; o['pc'] = who or 'Wikimedia Commons'; o['pl'] = lic; o['pu'] = ii.get('descriptionurl') or ''; kept += 1
for o in D: o.pop('t', None)
doc['v'] = 2; doc['src'] += '; photos from Wikimedia Commons, each under its own open license'
json.dump(doc, open(out, 'w'), separators=(',', ':'), ensure_ascii=False)
print(kept, 'of', len(D), 'with a photo;', sum(1 for o in D if o.get('ph') and o['c']), 'confirmed;', why)
