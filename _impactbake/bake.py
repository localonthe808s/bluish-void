"""IMPACT STRUCTURES for BOLIDES (2026-12-01; user: "I want to show all historical asteroid impacts mapped on the BOLIDES map").

Wikipedia's six continental "List of impact structures in ..." pages (CC BY-SA 4.0), which follow the Earth Impact Database's
confirmed list: name, place, diameter in km, age, coordinates. Tables under a heading that says unconfirmed are kept apart
(c = 0). Ages are free text on those pages ("342 ± 15" in millions on the North America page, "about 590 million" elsewhere):
kept as written, with the unit added where the page's column states it, and a rough number of years parsed for sorting only.

Run: python3 -I _impactbake/bake.py out.json [dir of saved API answers]      -> cdn geo/impacts_v1.json
"""
import json, re, sys, time, urllib.request
PAGES = ['North_America', 'South_America', 'Europe', 'Africa', 'Asia_and_Russia', 'Australia']
def get(t):
    import os
    f = (sys.argv[2] if len(sys.argv) > 2 else '.') + '/List_of_impact_structures_in_%s.json' % t        # a saved copy (Wikipedia rate-limits bursts: 429)
    if os.path.exists(f): return json.load(open(f))['parse']['wikitext']['*']
    u = 'https://en.wikipedia.org/w/api.php?action=parse&page=List_of_impact_structures_in_%s&prop=wikitext&format=json&redirects=1' % t
    return json.load(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'bluishvoid-bake/1.0 (impact structures)'}), timeout=60))['parse']['wikitext']['*']
def clean(s):
    s = re.sub(r'\{\{sort\s*\|[^{}]*?\|\s*(?:2\s*=\s*)?([^{}|]*)\}\}', r'\1', s, flags=re.I)          # {{sort|1=15000000|2=15 ± 1 million}} -> the words
    s = re.sub(r'\{\{age\|(\d{4})[^{}]*\}\}', r'fell in \1', s, flags=re.I)                                # Sikhote-Alin: {{age|1947|2|12}}
    s = re.sub(r'<ref[^>]*/>', '', s); s = re.sub(r'<ref.*?</ref>', '', s, flags=re.S); s = re.sub(r'\{\{(?!coord)[^{}]*\}\}', '', s, flags=re.I)
    s = re.sub(r'\[\[(?:[^\]|]*\|)?([^\]]*)\]\]', r'\1', s); s = re.sub(r"'{2,}", '', s); s = re.sub(r'<[^>]+>', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()
def cell(s):                                    # drop "align=right|" / "data-sort-value=..|" prefixes
    s = s.lstrip('|').strip()
    if '{{coord' not in s.lower(): s = re.sub(r'^(?:[a-z\-]+\s*=\s*"?[^|"]*"?\s*)+\|', '', s)
    return s
def coord(s):
    m = re.search(r'\{\{coord\|([^}]*)\}\}', s, re.I)
    if not m: return None
    p = [x.strip() for x in m.group(1).split('|') if '=' not in x and ':' not in x]
    try:
        if 'N' in p or 'S' in p:
            i = p.index('N') if 'N' in p else p.index('S'); j = max(k for k, x in enumerate(p) if x in ('E', 'W'))
            f = lambda a: sum(float(x) / 60 ** n for n, x in enumerate(a) if x)
            return round(f(p[:i]) * (1 if p[i] == 'N' else -1), 3), round(f(p[i + 1:j]) * (1 if p[j] == 'E' else -1), 3)
        return round(float(p[0]), 3), round(float(p[1]), 3)
    except Exception: return None
def years(t, ma):
    f = re.match(r'fell in (\d{4})', t)
    if f: return float(time.gmtime().tm_year - int(f.group(1)))
    x = t.lower().replace(',', ''); m = re.search(r'(\d+(?:\.\d+)?)', x)
    if not m: return None
    v = float(m.group(1))
    if ma or 'million' in x or re.search(r'\bma\b', x): return v * 1e6
    if 'billion' in x or re.search(r'\bga\b', x): return v * 1e9
    if re.search(r'\bka\b', x) or 'thousand' in x: return v * 1e3
    return v
out = []
for pg in PAGES:
    w = get(pg); ma = 'Ma/millions' in w; conf = 1
    for sec in re.split(r'\n(?===)', w):
        h = re.match(r'=+\s*(.*?)\s*=+', sec)
        if h: conf = 0 if re.search(r'unconfirmed|possible|probable|suspected', h.group(1), re.I) else 1
        for row in sec.split('\n|-'):
            cs = [cell(c) for c in re.split(r'\n\|(?!\})', '\n' + row.strip()) if c.strip()]
            cs = [c for c in cs if not c.startswith('!')]
            ci = [k for k, c in enumerate(cs) if '{{coord' in c.lower()]
            if not ci or ci[0] < 3: continue
            k = ci[0]; ll = coord(cs[k])
            if not ll: continue
            nm, loc, dia, age = clean(cs[k - 4]) if k >= 4 else clean(cs[0]), clean(cs[k - 3]), clean(cs[k - 2]), clean(cs[k - 1])
            tm = re.search(r'\[\[([^\]|#]+)', cs[k - 4] if k >= 4 else cs[0]); title = tm.group(1).strip() if tm else ''        # its own article, for the photo bake
            dm = re.search(r'(\d+(?:\.\d+)?)', dia.replace(',', '')); d = float(dm.group(1)) if dm else None
            if age and ma and re.search(r'\d', age) and not re.search(r'[a-zA-Z]{2}', age): age += ' million years'
            elif age and re.search(r'\d', age) and not re.search(r'year|ka\b|ma\b|ga\b|fell in', age, re.I): age += ' years'
            out.append(dict(n=nm, w=loc, d=d, a=age, y=years(age, ma), lat=ll[0], lon=ll[1], c=conf, r=pg.replace('_', ' '), t=title))
seen = set(); res = []
for o in out:
    k = (o['n'].lower(), round(o['lat']), round(o['lon']))
    if k in seen or not o['n']: continue
    seen.add(k); res.append(o)
json.dump(dict(v=1, made=time.strftime('%Y-%m-%d'), src='Wikipedia, Lists of impact structures by continent (CC BY-SA 4.0), after the Earth Impact Database', d=res), open(sys.argv[1], 'w'), separators=(',', ':'), ensure_ascii=False)
import collections
print(len(res), 'structures', dict(collections.Counter((o['r'], o['c']) for o in res)))
for o in sorted(res, key=lambda o: -(o['d'] or 0))[:8]: print(o)
print([o for o in res if o['d'] is None][:5]); print([ (o['n'],o['a'],o['y']) for o in res[::23]])
