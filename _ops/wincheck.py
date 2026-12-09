"""WINDOWS CHECK (2026-12-07, user: "make sure this works on windows too and that the issue wasnt because it was windows earlier").
Real Chrome on a GitHub Windows runner (ANGLE -> Direct3D 11, the work laptop's path; no GPU, so WARP or SwiftShader) loads
bluishvoid.com and saves: the WebGL renderer, the sky engine's state and timings, console errors, the hero, and the golden-hour
stills (NOW and the sunrise/sunset view) exactly as the engine made them. Artifacts in out/."""
import base64, json, os, sys, time
from playwright.sync_api import sync_playwright
URL = os.environ.get('URL', 'https://bluishvoid.com/') + '?n=%d' % time.time()
OUT = 'out'; os.makedirs(OUT, exist_ok=True)
rep = {'url': URL, 'errors': [], 'log': []}
with sync_playwright() as p:
    b = p.chromium.launch(channel='chrome', headless=True, args=['--use-angle=d3d11', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader'])
    pg = b.new_page(viewport={'width': 1400, 'height': 1000}, device_scale_factor=2); pg.set_default_timeout(180000)
    pg.on('console', lambda m: rep['log'].append([m.type, m.text[:300]]) if m.type in ('error', 'warning') else None)
    pg.on('pageerror', lambda e: rep['errors'].append(str(e)[:400]))
    t0 = time.time(); pg.goto(URL, wait_until='domcontentloaded', timeout=120000)
    rep['gl'] = pg.evaluate("""() => { const c = document.createElement('canvas'), g = c.getContext('webgl2'); if (!g) return { webgl2: false };
        const d = g.getExtension('WEBGL_debug_renderer_info'); return { webgl2: true, vendor: d ? g.getParameter(d.UNMASKED_VENDOR_WEBGL) : '', renderer: d ? g.getParameter(d.UNMASKED_RENDERER_WEBGL) : '',
        float_linear: !!g.getExtension('OES_texture_float_linear'), cbf: !!g.getExtension('EXT_color_buffer_float'), par: !!g.getExtension('KHR_parallel_shader_compile') }; }""")
    print('GL', rep['gl'], flush=True)
    ready = None
    for i in range(120):
        time.sleep(1)
        if pg.evaluate("() => !!(window.bvSky3D8 && bvSky3D8.ready && bvSky3D8.ready())"): ready = round(time.time() - t0, 1); break
    rep['engine_ready_s'] = ready; print('engine ready', ready, flush=True)
    time.sleep(8)
    rep['engine'] = pg.evaluate("() => { try { return { stats: window.bvSky3D && bvSky3D.stats ? bvSky3D.stats() : null, v8: !!window.bvSky3D7, lite: document.documentElement.className, cloudNow: (window._bvCloudNow || []).map(t => [t.genus, t.species, t.cover]), heroState: window._heroState || null } } catch (e) { return String(e) } }")
    def shot(path, clip):
        try: pg.screenshot(path=path, clip=clip, timeout=180000, animations='disabled')
        except Exception as e: rep['errors'].append('screenshot ' + path + ': ' + str(e)[:120])
    shot(OUT + '/hero.png', {'x': 0, 'y': 0, 'width': 1400, 'height': 1000})
    pg.evaluate("() => { const b = document.getElementById('tl-gh-bar'); if (b && !b.classList.contains('open')) b.click(); }")
    t1 = time.time()
    for i in range(300):
        time.sleep(1)
        if pg.evaluate("() => { const i = document.querySelector('image.gen-cloud-ghFc.cloud-gpu'); return !!(i && (i.getAttribute('href') || '').length > 5000); }"): break
    rep['gh_fc_s'] = round(time.time() - t1, 1)
    time.sleep(8)   # the quick 2-sample sky first, then the full one: save the full one, before NOW redraws anything
    h0 = pg.evaluate("() => { const i = document.querySelector('image.gen-cloud-ghFc.cloud-gpu'); return i ? i.getAttribute('href') : '' }")
    if h0 and h0.startswith('data:image'): open(OUT + '/ghFc_day.png', 'wb').write(base64.b64decode(h0.split(',', 1)[1]))
    rep['engine_f16'] = pg.evaluate("() => { try { return window.bvSky3D8 && bvSky3D8.stats ? JSON.stringify(bvSky3D8.stats()).slice(0, 300) : null } catch (e) { return String(e) } }")
    pg.evaluate("() => { const n = [...document.querySelectorAll('button')].find(x => /^NOW$/.test(x.textContent.trim())); if (n) n.click(); }")
    t2 = time.time()
    for i in range(300):
        time.sleep(1)
        if pg.evaluate("() => { const i = document.querySelector('image.gen-cloud-ghNow.cloud-gpu'); return !!(i && (i.getAttribute('href') || '').length > 5000); }"): break
    rep['gh_now_s'] = round(time.time() - t2, 1)
    for k in ('ghFc', 'ghNow'):
        h = pg.evaluate("(k) => { const i = document.querySelector('image.gen-cloud-' + k + '.cloud-gpu'); return i ? i.getAttribute('href') : '' }", k)
        if h and h.startswith('data:image'): open(OUT + '/%s.png' % k, 'wb').write(base64.b64decode(h.split(',', 1)[1])); rep[k] = len(h)
        else: rep[k] = (h or '')[:60]
    box = pg.evaluate("() => { const i = document.querySelector('image.gen-cloud-ghNow.cloud-gpu'); if (!i) return null; const r = i.closest('svg').getBoundingClientRect(); return [r.x, r.y + scrollY, r.width, r.height]; }")
    if box:
        pg.evaluate("(y) => window.scrollTo(0, y)", box[1] - 10); time.sleep(2)
        r = pg.evaluate("() => { const r = document.querySelector('image.gen-cloud-ghNow.cloud-gpu').closest('svg').getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; }")
        shot(OUT + '/gh_panel.png', {'x': r[0], 'y': r[1], 'width': r[2], 'height': r[3]})
    rep['total_s'] = round(time.time() - t0, 1)
    b.close()
json.dump(rep, open(OUT + '/report.json', 'w'), indent=1)
print(json.dumps({k: v for k, v in rep.items() if k != 'log'}, indent=1)); print('console errors/warnings:', len(rep['log'])); [print(' ', l) for l in rep['log'][:25]]
