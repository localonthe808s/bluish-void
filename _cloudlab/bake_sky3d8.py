"""THE SKY BAKE (2026-12-01; user: the page freezes a work laptop on a fresh load -> "bake the new clouds more so its a lighter load" -> "do 1 2 3").

Every v8 sky, rendered BY THE ENGINE ITSELF on a local copy of the page, kept three ways on the CDN (sky/bake/v2/):
  <sky>-<d|n>.webp   the engine's own snapshot of the settled sky (what it would save for the next visit)
  <sky>-<d|n>.mp4    a loop of the same sky recorded off its canvas (end cross-faded into the start)
  noise64_f16.bin    the 64^3 noise volume as half floats (the same numbers the engine builds at launch)
and prints the colour under the hero for each sky (the engine's own read) -> paste into BAKED.c through port_sky3d8.py (bakedc.json).

Needs: the repo served at localhost:8000, a Chrome with --remote-debugging-port=9223, ffmpeg, websocket-client.
Run: python3 -I _cloudlab/bake_sky3d8.py ~/sky_bake [only-sky ...]
"""
import base64, datetime as dt, json, math, os, subprocess, sys, time, urllib.request
import websocket
OUT = os.path.expanduser(sys.argv[1]) if len(sys.argv) > 1 else os.path.expanduser('~/sky_bake'); ONLY = sys.argv[2:]
RAW = os.path.join(OUT, 'raw'); DST = os.path.join(OUT, 'out'); os.makedirs(RAW, exist_ok=True); os.makedirs(DST, exist_ok=True)
STATES = ['clear-day', 'partly', 'overcast', 'fog', 'drizzle', 'rain', 'rain-heavy', 'freezing', 'snow', 'sleet', 'storm', 'storm-hail']
REC_S, LOOP_S, FADE_S = 11.5, 8.0, 2.0; CRF = '18'

class C:
    def __init__(s):
        ws = [t for t in json.load(urllib.request.urlopen('http://127.0.0.1:%s/json' % os.environ.get('CDP', '9223'))) if t['type'] == 'page'][0]['webSocketDebuggerUrl']
        s.ws = websocket.create_connection(ws, suppress_origin=True, timeout=600); s.i = 0
    def cmd(s, m, **p):
        s.i += 1; s.ws.send(json.dumps({'id': s.i, 'method': m, 'params': p}))
        while True:
            r = json.loads(s.ws.recv())
            if r.get('id') == s.i: return r
    def ev(s, x, aw=False):
        r = s.cmd('Runtime.evaluate', expression=x, returnByValue=True, awaitPromise=aw)['result']
        if 'exceptionDetails' in r: raise RuntimeError(str(r['exceptionDetails'].get('exception', {}).get('description')))
        return r['result'].get('value')

def sun_alt(t, lat, lon):
    d = (t - dt.datetime(2000, 1, 1, 12, tzinfo=dt.timezone.utc)).total_seconds() / 86400.0
    g = math.radians((357.529 + 0.98560028 * d) % 360); q = (280.459 + 0.98564736 * d) % 360
    L = math.radians((q + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g)) % 360); e = math.radians(23.439 - 0.00000036 * d)
    ra = math.atan2(math.cos(e) * math.sin(L), math.cos(L)); dec = math.asin(math.sin(e) * math.sin(L))
    gmst = (18.697374558 + 24.06570982441908 * d) % 24; ha = math.radians((gmst * 15 + lon) % 360) - ra; la = math.radians(lat)
    return math.degrees(math.asin(math.sin(la) * math.sin(dec) + math.cos(la) * math.cos(dec) * math.cos(ha)))

def main():
    c = C(); c.cmd('Page.enable'); c.cmd('Runtime.enable'); c.cmd('Network.enable'); c.cmd('Network.setCacheDisabled', cacheDisabled=True)
    c.cmd('Emulation.setDeviceMetricsOverride', width=1440, height=900, deviceScaleFactor=float(os.environ.get('DPR', '1')), mobile=False); c.cmd('Page.bringToFront')
    c.cmd('Page.navigate', url=os.environ.get('PAGE', 'http://localhost:8000/index.html?') + '&bake=%d' % time.time()); time.sleep(16)
    lat, lon = c.ev('[+(window.LOCATION||{}).lat||40.7, +(window.LOCATION||{}).lon||-74]')
    # a spring morning with the sun 38 degrees up at the page's place, and that day's darkest hour
    base = dt.datetime(dt.date.today().year, 4, 10, tzinfo=dt.timezone.utc); best = None; dark = None
    for m in range(0, 1440, 2):
        t = base + dt.timedelta(minutes=m); a = sun_alt(t, lat, lon); a2 = sun_alt(t + dt.timedelta(minutes=2), lat, lon)
        if a2 > a and (best is None or abs(a - 38) < abs(best[0] - 38)): best = (a, t)
        if dark is None or a < dark[0]: dark = (a, t)
    if os.environ.get('NIGHT'):   # the engine lights nights by the real moon (2026-12): pick an hour with it up, or the clouds come out flat and brown, e.g. NIGHT=2026-04-02T05:00
        t = dt.datetime.strptime(os.environ['NIGHT'], '%Y-%m-%dT%H:%M').replace(tzinfo=dt.timezone.utc); dark = (sun_alt(t, lat, lon), t)
    print('place', lat, lon, 'day', best, 'night', dark)
    codes = {'clear-day': 0, 'partly': 2, 'overcast': 3, 'fog': 45, 'drizzle': 53, 'rain': 63, 'rain-heavy': 65, 'freezing': 66, 'snow': 73, 'sleet': 77, 'storm': 95, 'storm-hail': 96}   # index.html heroState()
    KEY = {'drizzle': 's-st-dz', 'rain': 's-ns-rn', 'rain-heavy': 's-ns-rn-heavy', 'freezing': 's-ns-fz', 'snow': 's-ns-sn', 'sleet': 's-ns-sl', 'storm': 's-cb-ov', 'storm-hail': 's-cb-hl'}   # sky3d8 weatherScene()
    # the page's own re-syncs must not change the sky under the bake: no live cloud reading, a fixed sun
    c.ev("""(function(){ try { Object.defineProperty(window, '_bvCloudNow', { get: function(){ return null; }, set: function(){}, configurable: true }); } catch(e){}
      var real = bvSky3D.sync; bvSky3D.sync = function(h, o){ var b = window.__bk; if (!b) return real(h, o); var q = Object.assign({}, o, { sunAlt: b.alt, eve: false, night: b.night });
        if (o.pal && window._tlSkyColors) q.pal = window._tlSkyColors(b.alt, { cL: 0, cM: 0, cH: 0, pr: 0, rh: 50, vis: 30000, sn: 0 }, false); return real(h, q); }; })()""")
    cols = {}
    try: cols = json.load(open(os.path.join(OUT, 'bakedc.json')))
    except Exception: pass
    for st in STATES:
        for dn in ('d', 'n'):
            night = dn == 'n'; code = codes[st]
            if ONLY and (KEY.get(st, st) + '-' + dn) not in ONLY: continue
            if os.environ.get('RESUME') and os.path.exists(os.path.join(DST, KEY.get(st, st) + '-' + dn + '.mp4')) and (KEY.get(st, st) + '-' + dn) in cols: continue
            T = (dark if night else best)[1]; alt = (dark if night else best)[0]
            c.ev("window.BV_S3D_NOW=%d; window.__bk={alt:%f,night:%s}; caches.delete('bv-hero-snap-v4'); bvSky3D.stop(); window._updateHeroWx(%d,%s); 0" % (T.timestamp() * 1000, alt, 'true' if night else 'false', code, 'true' if night else 'false'), aw=False)
            key = None
            for i in range(60):
                time.sleep(1.5)
                key = c.ev("caches.open('bv-hero-snap-v4').then(function(c){return c.keys()}).then(function(k){k=k.map(function(r){return new URL(r.url).pathname}).filter(function(p){return !/last$/.test(p)});return k[0]||null})", aw=True)
                if key: break
            if not key: print('NO SNAPSHOT', st, dn); continue
            name = key.split('/__hero_snap/')[1].replace('+', '-')
            if name != KEY.get(st, st) + '-' + dn: print('UNEXPECTED KEY', st, dn, name)
            time.sleep(4)   # let the frame history and the colour under the hero settle past the snapshot
            b64 = c.ev("caches.open('bv-hero-snap-v4').then(function(c){return c.match('%s')}).then(function(r){return r.blob()}).then(function(b){return new Promise(function(ok){var f=new FileReader();f.onload=function(){ok(f.result.split(',')[1])};f.readAsDataURL(b)})})" % key, aw=True)
            open(os.path.join(DST, name + '.webp'), 'wb').write(base64.b64decode(b64))
            info = c.ev("(function(){var cv=document.querySelector('canvas.hero-s3d:not(.hero-s3d-glow)'),g=document.querySelector('canvas.hero-s3d-glow');return {w:cv.width,h:cv.height,col:g?g.style.backgroundColor:'',fps:bvSky3D.stats().fps}})()")
            # the loop: every finished frame read off the canvas as a PNG through the engine's tap (MediaRecorder's real-time VP9 banded the
            # dark skies into blocks and dragged the stars into dashes -- user 12-01: "the stars are straight lines all in the same direction")
            c.ev("""(function(){ window.__fr = []; window.__ft = []; var t0 = 0; window.BV_S3D_TAP = function(cv, t){ var n = performance.now(); if (!t0) t0 = n; if (n - t0 > %d){ window.BV_S3D_TAP = null; window.__frDone = 1; return; }
              window.__ft.push(n - t0); window.__fr.push(cv.toDataURL('image/png').split(',')[1]); }; window.__frDone = 0; })()""" % int(REC_S * 1000))
            for i in range(120):
                time.sleep(.5)
                if c.ev("window.__frDone"): break
            n = c.ev("window.__fr.length"); ft = c.ev("window.__ft"); fdir = os.path.join(RAW, name); os.makedirs(fdir, exist_ok=True)
            for old_f in os.listdir(fdir): os.remove(os.path.join(fdir, old_f))
            for i in range(n): open(os.path.join(fdir, 'f%04d.png' % i), 'wb').write(base64.b64decode(c.ev("window.__fr[%d]" % i)))
            c.ev("window.__fr=null;0")
            with open(os.path.join(fdir, 'list.txt'), 'w') as lf:   # each frame held for the time the engine held it
                for i in range(n):
                    lf.write("file 'f%04d.png'\nduration %.4f\n" % (i, ((ft[i + 1] if i + 1 < n else ft[i] + 33.3) - ft[i]) / 1000.0))
                lf.write("file 'f%04d.png'\n" % (n - 1))
            raw = os.path.join(fdir, 'list.txt')
            # the loop: LOOP_S seconds whose first FADE_S are a blend from the take's tail into its head, so the last frame runs into the first
            mp4 = os.path.join(DST, name + '.mp4'); s0 = 1.0
            fc = ("[0:v]fps=30,scale=trunc(iw/2)*2:trunc(ih/2)*2,split=2[a][b];[a]trim=start=%g:end=%g,setpts=PTS-STARTPTS[head];[b]trim=start=%g:end=%g,setpts=PTS-STARTPTS[tail];"
                  "[tail][head]xfade=transition=fade:duration=%g:offset=0,format=yuv420p[v]") % (s0, s0 + LOOP_S, s0 + LOOP_S, s0 + LOOP_S + FADE_S, FADE_S)
            r = subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', raw, '-filter_complex', fc, '-map', '[v]', '-an', '-c:v', 'libx264', '-preset', 'slower', '-crf', CRF, '-x264-params', 'aq-mode=3:aq-strength=1.1:deblock=-1,-1', '-profile:v', 'high', '-movflags', '+faststart', '-g', '60', mp4], capture_output=True, text=True)
            print(name, 'canvas %dx%d' % (info['w'], info['h']), 'fps', info['fps'], 'col', info['col'], 'webp %d KB' % (os.path.getsize(os.path.join(DST, name + '.webp')) // 1024), '%d frames' % n,
                  'mp4 %d KB' % (os.path.getsize(mp4) // 1024) if r.returncode == 0 else 'FFMPEG FAILED ' + r.stderr[-300:], flush=True)
            if r.returncode == 0: cols[name] = info['col']; json.dump(cols, open(os.path.join(OUT, 'bakedc.json'), 'w'), indent=0, sort_keys=True)   # after each sky: a crash keeps what is done
    old = {}
    try: old = json.load(open(os.path.join(OUT, 'bakedc.json')))
    except Exception: pass
    old.update(cols); json.dump(old, open(os.path.join(OUT, 'bakedc.json'), 'w'), indent=0, sort_keys=True); print('colours ->', os.path.join(OUT, 'bakedc.json'))

if __name__ == '__main__':
    main()
