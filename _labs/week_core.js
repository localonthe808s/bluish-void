/* the hourly strip's sky functions, extracted from skyruns_lab.html for the week lab (2026-12-18) */
var T = {
  warm:  { fam:'front', key:'warm', L:'WARM FRONT', c:'#ff5252', icon:'warm', o:{ kind:'front', label:'WARM FRONT', icon:'▲', color:'#f44' }, sev:2 },
  cold:  { fam:'front', key:'cold', L:'COLD FRONT', c:'#4aa8ff', icon:'cold', o:{ kind:'front', label:'COLD FRONT', icon:'▼', color:'#4af' }, sev:2 },
  dry:   { fam:'front', key:'dry', L:'DRYLINE', c:'#e3a24a', icon:'dry', o:{ kind:'front', label:'DRYLINE', icon:'◆', color:'#f90' }, sev:2 },
  rb:    { fam:'rainbow', L:'RAINBOW', V:'LIKELY', c:'#ffab4a', icon:'rainbow', o:{ kind:'rainbow', a:'RAINBOW', b:'LIKELY' }, sev:1 },
  glory: { fam:'rainbow', L:'GLORY', V:'POSSIBLE', c:'#ffab4a', icon:'glory', o:{ kind:'rainbow', a:'GLORY', b:'POSSIBLE' }, sev:1 },
  fog:   { fam:'rainbow', L:'FOGBOW', V:'POSSIBLE', c:'#dfe6ee', icon:'fogbow', o:{ kind:'rainbow', a:'FOGBOW', b:'POSSIBLE' }, sev:1 },
  moon:  { fam:'rainbow', L:'MOONBOW', V:'LIKELY', c:'#cfd8ff', icon:'moonbow', o:{ kind:'rainbow', a:'MOONBOW', b:'LIKELY' }, sev:1 },
  wos:   { fam:'flood', L:'WATER ON STREET', V:'3 SENSORS', c:'#d6b88a', icon:'wave', o:{ kind:'flood', a:'◆ WATER ON STREET', b:'3 SENSORS · MEASURED' }, sev:4 },
  pud:   { fam:'flood', L:'PUDDLING', V:'UNDER 1 IN', c:'#d6b88a', icon:'wave', o:{ kind:'flood', a:'◆ PUDDLING · PEAK UNDER 1 IN', b:'ASTORIA · SUNNYSIDE' }, sev:4 },
  minor: { fam:'flood', L:'MINOR FLOODING', V:'5 IN', c:'#e0a560', icon:'wave2', o:{ kind:'flood', a:'◆ MINOR FLOODING · PEAK 5 IN', b:'RED HOOK · GOWANUS · DUMBO +2' }, sev:4 },
  major: { fam:'flood', L:'MAJOR FLOODING', V:'14 IN', c:'#ff7a45', icon:'wave3', o:{ kind:'flood', a:'◆ MAJOR FLOODING · PEAK 14 IN', b:'HOLLIS · JAMAICA · HOWARD BEACH +5' }, sev:4 },
  heavy: { fam:'rain', L:'HEAVY RAIN', V:'0.45"/HR', c:'#ff9440', icon:'rain', o:{ kind:'tier', flood:false, a:'HEAVY RAIN', b:'0.45"/hr · peak' }, sev:3 },
  flash: { fam:'rain', L:'FLASH FLOOD', V:'1.2× DRAIN', c:'#ff4747', icon:'flash', o:{ kind:'tier', flood:true, a:'FLASH FLOOD', b:'2.10"/hr · 1.2× DRAIN' }, sev:5 },
  first: { fam:'song', L:'FIRST SONG', c:'#3ddc97', icon:'song', o:{ kind:'plain', label:'FIRST SONG', color:'#a21caf' }, sev:0 },
  last:  { fam:'song', L:'LAST SONG', c:'#3ddc97', icon:'song', o:{ kind:'plain', label:'LAST SONG', color:'#a21caf' }, sev:0 },
  ecs:   { fam:'ecl', L:'ECLIPSE STARTS', c:'#ff8a4c', icon:'ecl0', o:{ kind:'plain', label:'ECLIPSE STARTS', color:'#9a3412' }, sev:2.5 },
  ecm:   { fam:'ecl', L:'ECLIPSE MAX', c:'#ff8a4c', icon:'ecl1', o:{ kind:'plain', label:'ECLIPSE MAX', color:'#9a3412' }, sev:2.5 },
  ece:   { fam:'ecl', L:'ECLIPSE ENDS', c:'#ff8a4c', icon:'ecl2', o:{ kind:'plain', label:'ECLIPSE ENDS', color:'#9a3412' }, sev:2.5 }
};
var RBW = ['#ff3b30','#ff9500','#ffd60a','#34c759','#0a84ff','#5e5ce6'];
var DEEP = [['https://bluishvoid.com/andromeda.webp', 44, 30, 8], ['https://bluishvoid.com/pleiades.webp', 28, 22, 0], ['https://bluishvoid.com/orion_neb.webp', 28, 28, 0]];
var SHOWERS = [
  { name:'Quadrantids', pk:[1,3,1,4], zhr:120, ra:230, dec:49, act:[12,28,1,12] }, { name:'Lyrids', pk:[4,22,4,22], zhr:18, ra:271, dec:34, act:[4,16,4,25] },
  { name:'Eta Aquariids', pk:[5,5,5,6], zhr:50, ra:338, dec:-1, act:[4,19,5,28] }, { name:'Delta Aquariids', pk:[7,29,7,30], zhr:25, ra:340, dec:-16, act:[7,12,8,23] },
  { name:'Perseids', pk:[8,12,8,13], zhr:100, ra:48, dec:58, act:[7,17,8,24] }, { name:'Draconids', pk:[10,8,10,9], zhr:10, ra:262, dec:54, act:[10,6,10,10] },
  { name:'Orionids', pk:[10,21,10,21], zhr:20, ra:95, dec:16, act:[10,2,11,7] }, { name:'Leonids', pk:[11,17,11,18], zhr:15, ra:152, dec:22, act:[11,6,11,30] },
  { name:'Geminids', pk:[12,13,12,14], zhr:150, ra:112, dec:33, act:[12,4,12,20] }, { name:'Ursids', pk:[12,22,12,23], zhr:10, ra:217, dec:76, act:[12,17,12,26] } ];
var NIGHTC = '#4a5260';
function cloudState(code){ return code === 2 ? 'partly' : code === 3 ? 'overcast' : (code === 45 || code === 48) ? 'fog' : null; }
function kindOf(c){ if (c.kind === 'night' || c.kind === 'day') return c.kind; var cs = cloudState(c.code); return cs ? 'cloud:' + cs : null; }
function runsOf(cols){ var out = [], cur = null;
  cols.forEach(function(c, i){ var k = kindOf(c);
    if (k && cur && cur.kind === k && cur.end === i - 1){ cur.end = i; } else { if (cur) out.push(cur); cur = k ? { kind:k, start:i, end:i } : null; } });
  if (cur) out.push(cur); return out.filter(function(r){ return r.end > r.start || r.kind === 'day' || r.kind === 'night'; }); }
function deepSkyAt(k, x, y, sc){ var d = DEEP[k % DEEP.length], w = d[1] * sc, h = d[2] * sc;
  return '<g transform="rotate(' + d[3] + ' ' + x.toFixed(0) + ' ' + y.toFixed(0) + ')" opacity=".95"><image href="' + d[0] + '" x="' + (x - w / 2).toFixed(1) + '" y="' + (y - h / 2).toFixed(1) + '" width="' + w.toFixed(1) + '" height="' + h.toFixed(1) + '"/></g>'; }
function mwBand(Wv, salt){ _srand(_hash('mwband|' + salt)); var off = _rnd(300, 900), span = Math.min(1500, Wv * 1.6);
  return '<svg x="0" y="14" width="' + Wv.toFixed(1) + '" height="72" viewBox="' + off.toFixed(0) + ' 50 ' + span.toFixed(0) + ' 180" preserveAspectRatio="none" opacity=".7"><g transform="rotate(-2 ' + (off + span / 2).toFixed(0) + ' 140)"><image href="https://bluishvoid.com/milkyway.webp" x="0" y="0" width="1800" height="279"/></g></svg>'; }
function nightRun(Wv, n, salt, sparse){ _srand(_hash('nightrun|' + salt)); var s = sparse ? mwBand(Wv, salt) : '', i, nS = Math.round(58 * Wv / 100 * (sparse ? .6 : 1.0));
  for (i = 0; i < nS; i++){ var x2 = _rnd(3, Wv - 3), y2 = _rnd(10, 88), r = _rnd(.3, 1.0), c = _rand() < .14 ? '#bcd0ff' : (_rand() > .88 ? '#fff1da' : '#eef4ff');
    s += '<circle class="twinkle" cx="' + x2.toFixed(1) + '" cy="' + y2.toFixed(1) + '" r="' + r.toFixed(2) + '" fill="' + c + '" style="animation-duration:' + _rnd(1.8, 3.8).toFixed(2) + 's;animation-delay:-' + _rnd(0, 3.5).toFixed(2) + 's"/>'; }
  var nc = Math.max(1, Math.round(n / (sparse ? 3 : 2))); for (i = 0; i < nc; i++) s += starCluster(Wv * (i + .5) / nc + _rnd(-15, 15), _rnd(35, 68), sparse ? 10 : 12, sparse ? 18 : 26);
  for (i = 0; i < Math.round(n * (sparse ? .8 : 1.3)); i++) s += _brightStar(_rnd(8, Wv - 8), _rnd(15, 82));
  if (!sparse) for (i = 0; i < Math.max(1, Math.round(n / 4)); i++) s += nebula(_rnd(20, Wv - 20), _rnd(30, 70), _rnd(11, 15));
  s += planet(_rnd(10, Wv - 10), _rnd(15, 40), 1.8, '#ffd9a0', true); if (n >= 4) s += planet(_rnd(10, Wv - 10), _rnd(55, 80), 1.3, '#ff9e86');
  _srand(_hash('deep|' + salt)); var nd = Math.max(1, Math.round(n / 2.5)), k0 = Math.floor(_rnd(0, 3));
  for (i = 0; i < nd; i++) s += deepSkyAt(k0 + i, Wv * (i + .5) / nd + _rnd(-14, 14), _rnd(36, 62), _rnd(1.35, 1.6));
  var nm = Math.max(1, Math.round(n / 2.5)); for (i = 0; i < nm; i++) s += meteor(Wv * (i + .3) / nm + _rnd(-10, 10), _rnd(8, 30), _rnd(12, 18), _rnd(6.5, 9.5), _rnd(0, 8));
  return s; }
function birdsFrom(salt){ _srand(_hash('birds|' + salt)); var all = _miniFlockBirds(1.3, 1), parts = all.split('<g transform="scale(1)">').filter(Boolean).map(function(p){
    /* the bird alone: its icon patrol (an-minifly / an-miniw) and its slot offset taken off -- the flock below moves it; its wingbeat and body bob stay */
    p = p.replace(/class="an-minifly" style="[^"]*"/, '').replace(/class="an-miniw" style="[^"]*"/, '').replace(/translate\([-\d.]+,[-\d.]+\) rotate\(-?\d+\)/, 'translate(0,0)');
    return '<g>' + p; }); return parts; }
function flockPlan(n, trio){ if (!trio){ var nb = Math.min(14, Math.max(3, Math.round(n * .9) + 1)), g = []; for (var i = 0; i < nb; i++) g.push(-1); return g; }
  var t = Math.max(1, Math.floor(n / 4)), lo = Math.max(2, Math.round(n / 3)), out = []; for (var a = 0; a < t; a++) out.push(a, a, a); for (var b = 0; b < lo; b++) out.push(-1); return out; }
function dayRun(Wv, n, salt, trio){ var s = '', plan = flockPlan(n, trio), nb = plan.length, pool = [];
  for (var r = 0; pool.length < nb + 2; r++) pool = pool.concat(birdsFrom(salt + '|' + r));
  for (var k = 0; k < nb; k++) s += '<g class="sb" data-k="' + k + '" data-g="' + plan[k] + '">' + pool[k] + '</g>';
  return s; }
function startFlock(svg, Wv, trio, salt, Hv){ Hv = Hv || 100; var els = [].slice.call(svg.querySelectorAll('.sb')); _srand(_hash('flock|' + salt));
  var pxu = 100 / 48, S = (salt.indexOf('phone') === 0 ? .45 : 1) * (window.FLOCK_SPEED || 1);   /* (flock.js: S = panel width / 1180, .45 on a phone; the icon box is 48 px tall) */
  var VMIN = 60 * S * pxu * .45, VMAX = 125 * S * pxu * .45,   /* (slower again, user 2026-12-18 "slow the birds down a little more, less jump, more flowy") */   /* (a touch slower than the hero: user 2026-12-17 "slow them down slightly") */
      TURN = 1.5, Y0 = 24, Y1 = Hv - 12, EDGE = Wv < 300 ? Wv * .22 : 56, DOORS = Wv >= 300;   /* (one hour is too small for doors: its birds loop within it) */
  if (!DOORS){ VMIN *= .6; VMAX *= .6; } var gx = {}, gh = {};
  var B = els.map(function(el, k){ var gi = +el.getAttribute('data-g'), grp = gi >= 0; if (grp && gx[gi] == null){ gx[gi] = _rnd(50, Wv - 50); gh[gi] = _rand() < .5 ? 0 : Math.PI; }
    var home = grp ? gx[gi] : (DOORS ? 46 + (Wv - 92) * (k + .5) / els.length + _rnd(-8, 8) : Wv / 2);
    return { el:el, g:gi, home:home, x: grp ? gx[gi] + (k % 3) * 10 : home, y: grp ? 42 + (k % 3) * 8 : _rnd(30, 70), th: grp ? gh[gi] + _rnd(-.2, .2) : (_rand() < .5 ? _rnd(-.4, .4) : Math.PI + _rnd(-.4, .4)),
      v: _rnd(VMIN, VMAX), vt: _rnd(VMIN, VMAX), wa: 0, gl: 0, gt: _rnd(0, 2), wings: [].slice.call(el.querySelectorAll('.an-wingbeat, .an-birdbob')) }; });
  function ang(a){ while (a > Math.PI) a -= 6.2832; while (a < -Math.PI) a += 6.2832; return a; }
  var last = performance.now();
  function step(now){ var dt = Math.min(.04, (now - last) / 1000); last = now; if (!document.body.contains(svg)) return;
    B.forEach(function(b){
      /* GONE FOR A WHILE: a bird that flew out of the run comes back in a few seconds, from either end, heading in */
      if (b.gone > 0){ b.gone -= dt; if (b.gone > 0) return; var sd = _rand() < .5; b.x = sd ? -10 : Wv + 10; b.y = _rnd(32, 66); b.th = sd ? _rnd(-.2, .2) : Math.PI + _rnd(-.2, .2); b.face = sd ? 1 : -1; b.pd = 0; b.plan = 0; b.el.style.visibility = ''; }
      /* where it wants to go: its own wandering heading, kept roughly level */
      b.wa += (_rand() - .5) * 1.1 * dt; b.wa = Math.max(-.22, Math.min(.22, b.wa));
      var dirX = Math.cos(b.th) >= 0 ? 1 : -1, want = dirX > 0 ? b.wa : Math.PI - b.wa;
      /* a loose home stretch, so a long run stays covered */
      var hd = b.x - b.home; if (Math.abs(hd) > Math.max(Wv * .3, 90) && Math.sign(Math.cos(b.th)) === Math.sign(hd)) want = hd > 0 ? Math.PI - b.wa : b.wa;   /* (only once well out of its stretch: a nearer pull turned birds round every few seconds) */
      /* the icon band: climb or dive back into it */
      /* home is the icon strip; now and then a bird breaks out and swoops down through the numbers, then climbs back (user 2026-12-17: "keep them
         prioritized in their strip but allow them to be freer than that strip") */
      b.dip = (b.dip || 0) - dt; if (b.dip <= 0 && b.y < 70 && _rand() < .01 * dt) b.dip = _rnd(.5, 1);
      var vy = Math.sin(want) + (b.dip > 0 ? .32 : (b.y > 72 ? -(.5 + (b.y - 72) * .012) : 0)); if (b.y < Y0) vy = Math.max(vy, .45); if (b.y > Y1) vy = Math.min(vy, -.45);
      want = Math.atan2(vy, Math.cos(want) || (dirX * .01));
      /* company: apart from anyone too close; a trio flies as one */
      var sx = 0, sy = 0, ah = 0, an = 0, cx = 0, cy = 0;
      B.forEach(function(o){ if (o === b) return; var dx = b.x - o.x, dy = b.y - o.y, d = Math.hypot(dx, dy) || .01;
        if (d < 24){ sx += dx / d * (24 - d); sy += dy / d * (24 - d); }
        if (b.g >= 0 && o.g === b.g){ ah += o.th; an++; cx += o.x; cy += o.y; } });
      if (an){ var mh = ah / an, tx = cx / an - b.x, ty = cy / an - b.y; want = Math.atan2(Math.sin(mh) * 1.2 + ty * .02, Math.cos(mh) * 1.2 + tx * .02); }
      if (sx || sy) want = Math.atan2(Math.sin(want) + sy * .12 + (Math.abs(sy) < 1 && sx ? (b.y < 50 ? -.5 : .5) * Math.min(1, Math.abs(sx) * .08) : 0), (function(c0){ var c1 = c0 + sx * .015; return Math.sign(c1) === Math.sign(c0) ? c1 : c0 * .2; })(Math.cos(want)));   /* (pass by dodging up or down; a backward shove turned birds round, and it may never reverse one) */
      if (!(b.dip > 0) && b.y > 72) want = Math.atan2(Math.sin(want) - (.5 + (b.y - 72) * .012), Math.cos(want));   /* (the strip's pull, after company too: a trio's shared heading must not carry it off) */
      /* WALLS AND CORNERS (user 2026-12-17: "have them avoid crashing into the walls and corners"): look about 0.7 s ahead; when that point is past
         the run's end, above the strip or below the numbers, steer for open sky early -- inward, and in a corner toward the middle -- turning harder
         the closer the wall, so they curve away instead of running into it */
      var la = b.v * (DOORS ? .9 : .3), pxa = b.x + Math.cos(b.th) * la, pya = b.y + Math.sin(b.th) * la, ix = 0, iy = 0;
      /* THE RUN'S ENDS ARE DOORS (review 2026-12-17: in a short run a bird bounced end to end every three seconds): coming up on an end, a bird
         decides once -- usually to fly on out (the strip's fade takes it, and it comes back later), sometimes to loop back */
      var nearEnd = pxa < EDGE || pxa > Wv - EDGE; if (nearEnd && !b.plan) b.plan = 1;   /* (no doors: user 2026-12-17 "dont let birds emerge and appear just have them loop around" -- every bird turns back at the run's ends) */ if (!nearEnd && b.x > EDGE * 1.5 && b.x < Wv - EDGE * 1.5) b.plan = 0;
      if (b.plan !== 2){ if (pxa < EDGE) ix = (EDGE - pxa) / EDGE; else if (pxa > Wv - EDGE) ix = -(pxa - (Wv - EDGE)) / EDGE; }
      if (pya < Y0 + 6) iy = (Y0 + 6 - pya) / 18; else if (pya > Y1 - 4) iy = -(pya - (Y1 - 4)) / 18;
      if (ix || iy){ var urg = Math.min(1, Math.hypot(ix, iy) * (b.g >= 0 ? 2.6 : 1.8)), ox = ix || Math.cos(b.th) * .5, oy = iy || (50 - b.y) * .012;
        want = Math.atan2(Math.sin(want) * (1 - urg) + oy * urg * 2, Math.cos(want) * (1 - urg) + ox * urg * 2); b.wall = urg; } else b.wall = 0;
      /* turn toward it at a bird's rate */
      var dth = ang(want - b.th), mx = TURN * (1 + 1.6 * (b.wall || 0)) * dt;
      /* turning right round: commit to one way (a target straight behind flips left/right every frame and the bird dithers into the wall) */
      if (Math.abs(dth) > 2.4){ if (!b.tdir) b.tdir = b.y > 50 ? (Math.cos(b.th) >= 0 ? -1 : 1) : (Math.cos(b.th) >= 0 ? 1 : -1); dth = b.tdir * Math.abs(dth); } else if (Math.abs(dth) < 1.2) b.tdir = 0; b.th += Math.max(-mx, Math.min(mx, dth)); b.bank = (b.bank || 0) * .92 + dth * .08;
      /* flap and glide: flapping it holds or gains speed, gliding it coasts and sinks a little */
      b.gt -= dt; if (b.gt <= 0){ b.gl = (!b.gl && _rand() < .55) ? 1 : 0; b.gt = b.gl ? .35 + _rand() * .9 : .5 + _rand() * 1.5; if (!b.gl) b.vt = _rnd(VMIN, VMAX);
        b.wings.forEach(function(w){ if (w._st == null) w._st = w.getAttribute('style') || ''; if (b.gl){ w.style.animation = 'none'; if (w.classList.contains('an-wingbeat')) w.style.transform = 'scaleY(0.3)'; } else w.setAttribute('style', w._st); }); }   /* gliding: wings held out flat, no body bob */
      if (b.gl){ b.v = Math.max(VMIN, b.v - VMAX * .12 * dt); b.th += Math.cos(b.th) >= 0 ? .12 * dt : -.12 * dt; }
      else b.v += (b.vt - b.v) * Math.min(1, 1.1 * dt);
      b.x += Math.cos(b.th) * b.v * dt; b.y += Math.sin(b.th) * b.v * dt;
      if (b.x < -14 || b.x > Wv + 14){ b.gone = _rnd(1.2, 4.5); b.el.style.visibility = 'hidden'; return; } if (b.plan !== 2) b.x = Math.max(-6, Math.min(Wv + 6, b.x)); b.y = Math.max(Y0 - 16, Math.min(Y1 + 16, b.y));
      /* facing: flip only once it is clearly flying the other way (no flicker when it climbs or dives steeply); the drawn pitch eases after the
         flight path (it snapped up to 1000 deg/s), held within 30 degrees */
      var cth = Math.cos(b.th); if (!b.face) b.face = cth < 0 ? -1 : 1; if (cth > .3) b.face = 1; else if (cth < -.3) b.face = -1;
      var pt = Math.max(-20, Math.min(20, Math.atan2(Math.sin(b.th), Math.max(.3, Math.abs(cth))) * 57.3)); b.pd = b.pd == null ? pt : b.pd + (pt - b.pd) * Math.min(1, 3.5 * dt);
      b.el.setAttribute('transform', 'translate(' + b.x.toFixed(2) + ' ' + b.y.toFixed(2) + ') scale(' + b.face + ' 1) rotate(' + b.pd.toFixed(1) + ')'); });
    requestAnimationFrame(step); }
  requestAnimationFrame(step); }
function dayOfYear(y, m, d){ return Math.round((Date.UTC(y, m - 1, d) - Date.UTC(y, 0, 1)) / 864e5); }
function activeShowers(y, m, d){ var out = [], doy = dayOfYear(y, m, d);
  SHOWERS.forEach(function(S){ var a0 = dayOfYear(y, S.act[0], S.act[1]), a1 = dayOfYear(y, S.act[2], S.act[3]), wrap = a1 < a0, inA = wrap ? (doy >= a0 || doy <= a1) : (doy >= a0 && doy <= a1); if (!inA) return;
    var p0 = dayOfYear(y, S.pk[0], S.pk[1]), p1 = dayOfYear(y, S.pk[2], S.pk[3]), dd = doy < p0 ? doy - p0 : doy > p1 ? doy - p1 : 0; if (wrap && Math.abs(dd) > 180) dd += dd > 0 ? -365 : 365;
    out.push({ S:S, act: Math.exp(-Math.abs(dd) / (dd < 0 ? 2.5 : 1.6)), dd:dd }); }); return out; }
function radiantAlt(S, y, m, d, hLocal){ var t = Date.UTC(y, m - 1, d, hLocal - TZ, 30), jd = t / 864e5 + 2440587.5, gmst = (280.46061837 + 360.98564736629 * (jd - 2451545)) % 360, H = (gmst + LON - S.ra) * Math.PI / 180,
    la = LAT * Math.PI / 180, de = S.dec * Math.PI / 180; return Math.asin(Math.sin(la) * Math.sin(de) + Math.cos(la) * Math.cos(de) * Math.cos(H)) * 180 / Math.PI; }
function hourOf(t){ var n = parseInt(t, 10) % 12; return /PM/.test(t) ? n + 12 : n; }
function showerStreak(x, y, ang, len, dur, begin, br, gid){ var big = _rand() < .1; if (big) len *= 1.6;   /* (about one in ten a fireball: longer, brighter, a glowing head) */
  var f0 = .1, tf = Math.min(.2, .4 / dur);   /* A SHOWER IS AN EVENT (user 2026-12-17: "they should be faster and more populated than the general ones we always fire though, it should be a bit frenzied and special"): a streak flashes across in ~0.4 s, quicker than the everyday shooting stars */
  return '<g transform="translate(' + x.toFixed(1) + ' ' + y.toFixed(1) + ') rotate(' + ang.toFixed(0) + ')"><g opacity="0">'
    + '<animate attributeName="opacity" values="0;0;' + br + ';' + br + ';0;0" keyTimes="0;' + f0 + ';' + (f0 + .01).toFixed(3) + ';' + (f0 + tf * .7).toFixed(3) + ';' + (f0 + tf).toFixed(3) + ';1" dur="' + dur.toFixed(1) + 's" begin="-' + begin.toFixed(1) + 's" repeatCount="indefinite"/>'
    + '<animateTransform attributeName="transform" type="translate" values="0 0;0 0;' + len.toFixed(0) + ' 0;' + len.toFixed(0) + ' 0" keyTimes="0;' + f0 + ';' + (f0 + tf).toFixed(3) + ';1" dur="' + dur.toFixed(1) + 's" begin="-' + begin.toFixed(1) + 's" repeatCount="indefinite"/>'
    + (big ? '<circle r="3.2" fill="rgba(255,240,210,.35)"/>' : '') + '<rect x="' + (-len * .8).toFixed(1) + '" y="' + (big ? -.8 : -.45) + '" width="' + (len * .8).toFixed(1) + '" height="' + (big ? 1.6 : .9) + '" rx=".45" fill="url(#' + gid + ')"/><circle r="' + (big ? 1.5 : .95) + '" fill="' + (big ? '#fff4dc' : '#fff') + '"/></g></g>'; }
function showerLayer(runCols, Wv, salt){ var act = activeShowers(SHOWDATE[0], SHOWDATE[1], SHOWDATE[2]); if (!act.length) return '';
  _srand(_hash('shower|' + salt)); var gid = 'sg' + Math.random().toString(36).slice(2, 7), s = '<defs><linearGradient id="' + gid + '" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="rgba(255,255,255,0)"/><stop offset="1" stop-color="rgba(235,244,255,.95)"/></linearGradient></defs>';
  act.forEach(function(A){ var S = A.S, rates = runCols.map(function(c){ var h = hourOf(c.t), alt = radiantAlt(S, SHOWDATE[0], SHOWDATE[1], SHOWDATE[2], h); return Math.max(0, S.zhr * A.act * Math.sin(Math.max(0, alt) * Math.PI / 180)); });
    var best = 0; rates.forEach(function(r, i){ if (r > rates[best]) best = i; }); if (rates[best] < 3) return;   /* (a shower under ~3 an hour is not worth a mark: the Ursids five days out come to ~1) */
    var lbl = S.name.toUpperCase() + ' · ~' + Math.round(rates[best]) + '/HR', half = lbl.length * 4.9 + 22, xr = runCols[best].cx, yr = -26, xl = Math.max(half, Math.min(Wv - half, xr));   /* (clear of the run's faded ends: the label was clipped at 11 PM) */   /* the radiant: above the hour it stands highest */
    runCols.forEach(function(c, i){ var r = rates[i]; if (r < .5) return; var n = Math.min(10, Math.max(2, Math.round(r / 4)));   /* (about twice as many as before, two at least while the radiant is up) */
      for (var k = 0; k < n; k++){ var x = c.cx + _rnd(-c.w * .45, c.w * .45), y = _rnd(14, 62), dx = x - xr, dy = y - yr, ang = Math.atan2(dy, dx) * 57.3, L = _rnd(12, 22) * (.7 + .3 * r / (rates[best] || 1));
        var back = _rnd(4, 14); s += showerStreak(x - Math.cos(ang / 57.3) * back, y - Math.sin(ang / 57.3) * back, ang, L, _rnd(2.2, 5) * (60 / Math.max(10, r)) / 3, _rnd(0, 20), (.65 + .35 * r / (rates[best] || 1)).toFixed(2), gid); } });
    var rg = gid + 'r'; s += '<defs><radialGradient id="' + rg + '"><stop offset="0" stop-color="rgba(220,233,255,.55)"/><stop offset="1" stop-color="rgba(220,233,255,0)"/></radialGradient></defs>'
      + '<g opacity=".92"><circle cx="' + xr.toFixed(1) + '" cy="16" r="9" fill="url(#' + rg + ')"/><path d="M' + xr.toFixed(1) + ' 11.5l1.2 3.3 3.3 1.2-3.3 1.2-1.2 3.3-1.2-3.3-3.3-1.2 3.3-1.2z" fill="#eef4ff"/><text class="shlbl" data-n="' + S.name + '" data-r="' + rates[best].toFixed(1) + '" x="' + xl.toFixed(1) + '" y="12.5" text-anchor="middle" font-family="system-ui,sans-serif" font-weight="800" font-size="13" letter-spacing="1" fill="#dfe9ff" style="paint-order:stroke;stroke:rgba(5,8,18,.85);stroke-width:3px">'
      + lbl + '</text></g>'; });
  return s; }
function cloudRun(state, Wv, n, salt){ _srand(_hash('cloudrun|' + salt)); var s = '', i;
  if (state === 'partly'){ var nc = Math.max(4, Math.round(n * 2.8)); for (i = 0; i < nc; i++){ var x = (i + .5) / nc * Wv + _rnd(-14, 14), y = _rnd(30, 64); s += _cloudAt(x, y, _rnd(.24, .37), 1 + Math.floor(_rnd(0, 13))); } }
  else if (state === 'overcast'){ var step = 64;   /* two offset rows of deck pieces, so the merged deck has the body of one hour's deck */
    for (i = -1; i * step < Wv + 40; i++) s += cloud(i * step + 14 + _rnd(-6, 6) - 18, -2 + _rnd(-2, 2), _rnd(.9, 1.0), 'grey', 1 + Math.floor(_rnd(0, 20)), 'deck');
    for (i = -1; i * step < Wv + 40; i++) s += cloud(i * step + _rnd(-6, 6) - 18, -12 + _rnd(-3, 3), _rnd(.95, 1.08), 'grey', 1 + Math.floor(_rnd(0, 20)), 'deck'); }
  else if (state === 'fog'){ var f = 'fg' + Math.random().toString(36).slice(2, 7), rows = [[44,1.6,.3],[52,2.4,.48],[60,2.8,.58],[68,2.9,.58],[76,2.5,.5],[84,2.0,.4],[90,1.6,.28]], bands = '';
    rows.forEach(function(r){ for (var x = -20; x < Wv + 40; x += _rnd(55, 80)) bands += '<ellipse cx="' + x.toFixed(0) + '" cy="' + r[0] + '" rx="' + _rnd(44, 60).toFixed(0) + '" ry="' + r[1] + '" fill="rgba(236,242,250,' + r[2] + ')"/>'; });
    s += '<defs><filter id="' + f + '" x="-5%" y="-35%" width="110%" height="170%"><feTurbulence type="fractalNoise" baseFrequency="0.045 0.1" numOctaves="3" seed="21" result="t"/><feDisplacementMap in="SourceGraphic" in2="t" scale="10" xChannelSelector="R" yChannelSelector="G" result="d"/><feGaussianBlur in="d" stdDeviation="2.1"/></filter></defs><g class="an-fog" filter="url(#' + f + ')">' + bands + '</g>'; }
  return s; }
function coverAt(cols, x, li){ var a = null, b = null; for (var i = 0; i < cols.length; i++){ var cx = cols[i].x + cols[i].w / 2; if (cx <= x) a = i; if (cx >= x && b == null) b = i; }
  var va = function(i){ return cols[i] && cols[i].hml ? cols[i].hml[li] / 100 : 0; }; if (a == null) return va(b); if (b == null || a === b) return va(a);
  var xa = cols[a].x + cols[a].w / 2, xb = cols[b].x + cols[b].w / 2, t = (x - xa) / (xb - xa); t = t * t * (3 - 2 * t); return va(a) * (1 - t) + va(b) * t; }
function cuSpecies(c){ var h = c.hml || [0, 0, 0, 0, 10, 0], cL = h[2], cape = h[3] || 0, li = h[4] == null ? 10 : h[4], pr = h[5] || 0, thunder = c.code >= 95;
  var conv = cape > 300 || li < 0;
  if (thunder || (cape > 1000 && cL > 30 && pr > .3)) return 'cb';
  if (conv && cL > 25 && cape > 300){ if (cape > 800 && cL > 40) return 'congestus'; if (cape > 200 || cL > 35) return 'mediocris'; }
  return 'humilis'; }
function cuDraw(sp, x, cl, puff, night){ var s = '', i, base = 64, sc;
  if (sp === 'humilis'){ var nb = 2 + Math.floor(_rnd(0, 2) + cl * 1.5); sc = _rnd(.3, .38) * (.9 + .4 * cl); for (i = 0; i < nb; i++) s += puff(x + (i - (nb - 1) / 2) * _rnd(6, 9), base - 4 + _rnd(-2, 1.5) - (i === Math.floor(nb / 2) ? 2 : 0), sc * _rnd(.8, 1.05)); return { s:s, w:nb * 8 }; }
  /* the bigger species as ONE built-up mass in the site's own 'heaped' cumulus shape (flat base, lumpy top, noise-lit), stretched upward:
     not stacked puffs (user 2026-12-17: "this can look better") */
  var seed = 1 + Math.floor(_rnd(0, 20)), heap = function(sx, sy, vr){ return '<g transform="translate(' + x.toFixed(1) + ' ' + base + ') scale(' + sx.toFixed(2) + ' ' + sy.toFixed(2) + ') translate(-50 -69)">' + cloud(0, 0, 1, vr, seed, 'heaped') + '</g>'; };
  if (sp === 'mediocris') return { s: heap(_rnd(.6, .7), _rnd(.58, .66), night ? NIGHTC : 'white'), w: 42 };
  if (sp === 'congestus') return { s: heap(_rnd(.78, .88), _rnd(.98, 1.08), night ? NIGHTC : 'white'), w: 52 };
  /* cumulonimbus: a taller, darker tower; its top spreads into a flat anvil */
  var sy = _rnd(1.25, 1.35), topY = base - 44 * sy;   /* (heaped spans y 25..69: its top lands at base - 44 sy) */
  var anvil = '<g transform="translate(' + (x + 8).toFixed(1) + ' ' + (topY + 6).toFixed(1) + ') scale(1.5 .6) translate(-50 -54)" opacity=".97">' + cloud(0, 0, 1, '#cfd4db', seed + 3, 'deck') + '</g>';
  return { s: heap(_rnd(.95, 1.05), sy, night ? NIGHTC : '#d3d8df') + anvil, w: 92 }; }
function rainShade(c, night){ var r = c && c.hml ? (c.hml[5] || 0) : 0, t = Math.max(0, Math.min(1, r / 1.5)), a = night ? [62, 68, 80] : [96, 104, 116], b = night ? [40, 44, 54] : [58, 64, 74];
  return '#' + a.map(function(v, i){ return Math.round(v + (b[i] - v) * t).toString(16).padStart(2, '0'); }).join(''); }
function deckShade(c){ var h = c && c.hml ? c.hml : [0, 0, 0, 0, 10, 0], low = h[2] / 100, mid = h[1] / 100, hi = h[0] / 100, rain = h[5] || 0;
  var t = Math.max(0, Math.min(1, (low - .55) / .45)) * .45 + mid * .3 + hi * .07 + (rain > .02 ? .2 + Math.min(.2, rain * .5) : 0) + (c && c.code >= 51 && c.code <= 67 ? .1 : 0);
  t = Math.max(0, Math.min(1, t)); var a = [214, 219, 226], b = [96, 104, 116];   /* (darker overall: user 2026-12-17 "i want the cloud to be darken") */
  return '#' + a.map(function(v, i){ return Math.round(v + (b[i] - v) * t).toString(16).padStart(2, '0'); }).join(''); }
function wetKind(code){ if (code >= 95) return null; if ((code >= 71 && code <= 77) || code === 85 || code === 86) return 'snow'; if (code >= 51 && code <= 57) return 'drizzle'; if ((code >= 61 && code <= 67) || (code >= 80 && code <= 82)) return 'rain'; return null; }
function wetSim(wrap, g, opts){
  var W = g.W, H = g.H, dpr = Math.min(2, window.devicePixelRatio || 1), cv = document.createElement('canvas');
  cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); cv.style.cssText = 'position:absolute;left:0;top:0;width:' + W + 'px;height:' + H + 'px;pointer-events:none;';
  wrap.appendChild(cv); var x = cv.getContext('2d'); x.scale(dpr, dpr);
  var cols = g.cols.map(function(c){ var wk = opts.wetKind(c.code); return { x0:c.x, x1:c.x + c.w, top:c.iy + c.ih * .36, bot:(c.cb || (c.iy + c.ih)) + 4, kind:wk, rate:c.hml ? (c.hml[5] || 0) : 0, fl:opts.floodFrac(c) }; });
  var bot = Math.max.apply(null, cols.map(function(c){ return c.bot; }));
  /* the flood's rest depth along x (px), level across a flooded stretch, sloping out at its shores */
  var N = Math.ceil(W / 2) + 1, D = new Float32Array(N), h = new Float32Array(N), v = new Float32Array(N), sw2 = new Float32Array(N), i, k;
  var colAt = function(px){ for (var q = 0; q < cols.length; q++) if (px >= cols[q].x0 && px < cols[q].x1) return cols[q]; return null; };
  var raw = new Float32Array(N); for (i = 0; i < N; i++){ var px = i * 2, cA = null, cB = null, d = 0;
    for (k = 0; k < cols.length; k++){ var cx = (cols[k].x0 + cols[k].x1) / 2; if (cx <= px) cA = cols[k]; if (cx >= px && !cB) cB = cols[k]; }
    if (cA && cB && cA !== cB){ var t = (px - (cA.x0 + cA.x1) / 2) / ((cB.x0 + cB.x1) / 2 - (cA.x0 + cA.x1) / 2); t = t * t * (3 - 2 * t); d = cA.fl * (1 - t) + cB.fl * t; } else if (cA || cB) d = (cA || cB).fl;
    raw[i] = d; }
  var DEP = 19, fmax = 0;   /* (lower: the wind row stays readable above a flood -- user 2026-12-17) */ for (i = 0; i < N; i++) fmax = Math.max(fmax, raw[i]);
  (function(){ var q = 0; while (q < N){ if (raw[q] < .02){ q++; continue; } var a = q; while (q < N && raw[q] >= .02) q++; var b = q - 1, lev = 0, j;
    for (j = a; j <= b; j++) lev = Math.max(lev, raw[j]); var ramp = 26;
    for (j = a; j <= b; j++){ var e = Math.min(j - a, b - j) / ramp, sh = e >= 1 ? 1 : e * e * (3 - 2 * e); D[j] = lev * DEP * Math.max(.05, sh); } } })();
  var fl = Math.max(0, Math.min(1, (fmax - .35) / .55)), anyWater = fmax > .02;
  var mix = function(a, b, t){ return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t]; };
  var cTop = mix([96, 158, 226], [158, 136, 100], fl * .6), cBot = mix([22, 52, 98], [64, 50, 32], fl * .6);   /* (muddy, but still a little blue even at a flash flood) */
  var drops = [], sparks = [], foam = [], debris = [], rise = 0, last = performance.now(), wind = -.14, R = Math.random;
  if (anyWater && fl > .05) for (i = 0; i < Math.round(2 + 4 * fl); i++){ var di = Math.floor(R() * N); if (D[di] > 10) debris.push({ x: di * 2, a: R() * 6.28, s: R() < .55 ? 'stick' : 'leaf', c: ['#8a6a3c', '#6f7c34', '#9a5428'][Math.floor(R() * 3)], ph: R() * 6.28 }); }
  function surfY(px){ var j = Math.max(0, Math.min(N - 1, Math.round(px / 2))); return D[j] > .3 ? bot - D[j] * rise + h[j] + sw2[j] : null; }
  function spawn(dt){ cols.forEach(function(c){ if (!c.kind) return; var rate = c.kind === 'snow' ? 30 : c.kind === 'drizzle' ? 70 : 60 + Math.min(420, c.rate * 330), n = rate * dt * (c.x1 - c.x0) / 48;
      while (n > 0){ if (R() < n){ var z = R(); z = z * z;   /* most drops far, a few near */
        var sp = c.kind === 'snow' ? 22 + 24 * z : c.kind === 'drizzle' ? 110 + 70 * z : 240 + 200 * z;   /* (slower: user 2026-12-17 "the rain is falling too fast") */
        var dx = c.x0 + R() * (c.x1 - c.x0) + 6; if (g.rainSpans && g.rainSpans.length && !g.rainSpans.some(function(sp){ return dx >= sp[0] && dx <= sp[1]; })){ n -= 1; continue; }
        drops.push({ x: dx, y: c.top + R() * 10, z: z, vy: sp, kind: c.kind, sw: R() * 6.28, col: c }); } n -= 1; } }); }
  function step(now){ if (!document.body.contains(cv)) return; var dt = Math.min(.04, (now - last) / 1000); last = now; rise = Math.min(1, rise + dt / 3);
    spawn(dt);
    /* the water: springs to neighbours, damped; a flash flood's swells roll with the current */
    if (anyWater){   /* stable explicit wave step: c2 dt^2 well under 1/2, sub-stepped, damped, pulled back to rest, bounded */
      var subs = 3, sdt = dt / subs, c2 = 90, damp = 3.2, kRest = 7;
      for (var ss = 0; ss < subs; ss++){
        for (i = 1; i < N - 1; i++){ if (D[i] < .3){ h[i] = 0; v[i] = 0; continue; } v[i] += (c2 * (h[i - 1] + h[i + 1] - 2 * h[i]) - damp * v[i] - kRest * h[i]) * sdt; }
        for (i = 0; i < N; i++){ h[i] += v[i] * sdt; if (h[i] > 5) { h[i] = 5; v[i] *= -.3; } else if (h[i] < -5) { h[i] = -5; v[i] *= -.3; } } }
      /* a flash flood's swells rolling with the current (on top of the ripples, not fed into them) */
      for (i = 0; i < N; i++) sw2[i] = fl > .05 && D[i] > 2 ? (Math.sin(i * .05 - now * .0032 * (1 + fl)) * 2.4 + Math.sin(i * .16 - now * .0058) * 1.0) * fl * Math.min(1, D[i] / 12) : 0; }
    /* drops fall; on landing they splash, and on water they kick the surface */
    for (k = drops.length - 1; k >= 0; k--){ var d = drops[k];
      if (d.kind === 'snow'){ d.sw += dt * 1.6; d.x += Math.sin(d.sw) * 12 * dt - 6 * dt; } else d.x += wind * d.vy * dt;
      d.y += d.vy * dt; var sy = surfY(d.x), floor = sy != null ? sy : d.col.bot - 2;
      if (d.y >= floor){ drops.splice(k, 1);
        if (d.kind !== 'snow' && d.z > .45 && R() < .6){ var ns = d.kind === 'drizzle' ? 1 : 1 + Math.round(d.z * 1.5); for (var s = 0; s < ns; s++) sparks.push({ x: d.x, y: floor, vx: (R() - .5) * 70 * (.5 + d.z), vy: -(50 + R() * 90) * (.5 + d.z), t: 0, life: .16 + R() * .12, z: d.z }); }
        if (sy != null){ var j = Math.round(d.x / 2); if (j > 0 && j < N) v[j] -= (d.kind === 'snow' ? .8 : 9) * (.4 + d.z); } } }
    for (k = sparks.length - 1; k >= 0; k--){ var p = sparks[k]; p.t += dt; p.vy += 620 * dt; p.x += p.vx * dt; p.y += p.vy * dt; if (p.t > p.life) sparks.splice(k, 1); }
    /* foam: born on the crests of a flash flood, carried off downstream, fading */
    if (fl > .05) for (i = 2; i < N - 2; i += 3){ if (D[i] > 12 && sw2[i] < -.8 * fl && R() < fl * .005) foam.push({ x: i * 2, t: 0, life: 1 + R() * 1.5, r: .8 + R() * 1.4 }); }
    for (k = foam.length - 1; k >= 0; k--){ var f = foam[k]; f.t += dt; f.x += (18 + 26 * fl) * dt; var fj = Math.max(0, Math.min(N - 1, Math.round(f.x / 2))); if (f.t > f.life || f.x > W || D[fj] < 10) foam.splice(k, 1); }   /* (foam piled up at the shore as a white blob) */
    debris.forEach(function(b){ b.x += (14 + 22 * fl) * dt; b.a += dt * (.8 + R() * .3); if (b.x > W + 10 || surfY(b.x) == null || D[Math.max(0, Math.min(N - 1, Math.round(b.x / 2)))] < 9) { var di2 = 0, tries = 0; do { di2 = Math.floor(R() * N * .5); tries++; } while (D[di2] < 10 && tries < 40); b.x = di2 * 2; } });
    draw(now); requestAnimationFrame(step); }
  var rPts = [], rMax = 0, RSC = 36 / 2.4;   /* px per in/hr: 2.4 in/hr reaches ~64 px up */
  (function(){ var first = -1, last = -1; cols.forEach(function(c, q){ if (c.kind && c.kind !== 'snow'){ if (first < 0) first = q; last = q; } rMax = Math.max(rMax, c.kind ? c.rate : 0); });
    if (first < 0) return; for (var q = Math.max(0, first - 1); q <= Math.min(cols.length - 1, last + 1); q++){ var c = cols[q]; rPts.push([(c.x0 + c.x1) / 2, c.kind ? c.rate : 0]); } })();
  var rCol = function(r){ return r >= 1.75 ? [255, 71, 71] : r >= .3 ? [255, 148, 64] : [127, 182, 255]; };
  function rateLine(now){ if (rMax < .3 || rPts.length < 2) return; var yOf = function(r){ return bot - 2 - Math.min(2.6, r) * RSC; }, gr = x.createLinearGradient(rPts[0][0], 0, rPts[rPts.length - 1][0], 0);
    rPts.forEach(function(p){ var t = (p[0] - rPts[0][0]) / (rPts[rPts.length - 1][0] - rPts[0][0]), c = rCol(p[1]); gr.addColorStop(Math.max(0, Math.min(1, t)), 'rgb(' + c.join(',') + ')'); });
    var path = function(){ x.beginPath(); x.moveTo(rPts[0][0], yOf(rPts[0][1])); for (var q = 1; q < rPts.length; q++){ var p0 = rPts[q - 1], p1 = rPts[q], mx = (p0[0] + p1[0]) / 2; x.bezierCurveTo(mx, yOf(p0[1]), mx, yOf(p1[1]), p1[0], yOf(p1[1])); } };
    if (rMax > 1.2){ var dy = yOf(1.75); x.save(); x.setLineDash([3, 4]); x.strokeStyle = 'rgba(255,255,255,.35)'; x.lineWidth = .8; x.beginPath(); x.moveTo(rPts[0][0], dy); x.lineTo(rPts[rPts.length - 1][0], dy); x.stroke(); x.restore();
    }
    var pulse = .8 + .2 * Math.sin(now * .003);
    x.save(); x.strokeStyle = gr; x.lineCap = 'round'; x.lineJoin = 'round';
    x.globalAlpha = .35 * pulse; x.lineWidth = 6; x.filter = 'blur(3px)'; path(); x.stroke(); x.filter = 'none';
    x.globalAlpha = .95; x.lineWidth = 1.6; path(); x.stroke(); x.restore();
    var pk = rPts.reduce(function(a, b){ return b[1] > a[1] ? b : a; }), pc = rCol(pk[1]), py = yOf(pk[1]);
    x.save(); x.fillStyle = 'rgb(' + pc.join(',') + ')'; x.shadowColor = 'rgb(' + pc.join(',') + ')'; x.shadowBlur = 6; x.beginPath(); x.arc(pk[0], py, 2.1, 0, 6.283); x.fill(); x.shadowBlur = 0; x.fillStyle = '#fff'; x.beginPath(); x.arc(pk[0], py, .9, 0, 6.283); x.fill();
    x.restore(); }   /* (the peak's number rides in the FLASH FLOOD label: on the line it sat on the wind row) */
  function draw(now){ x.clearRect(0, 0, W, H);
    /* rain, far first */
    drops.sort(function(a, b){ return a.z - b.z; });
    for (k = 0; k < drops.length; k++){ var d = drops[k];
      if (d.kind === 'snow'){ var r = .7 + d.z * 1.4; x.fillStyle = 'rgba(245,248,255,' + (.35 + .55 * d.z).toFixed(2) + ')'; x.beginPath(); x.arc(d.x, d.y, r, 0, 6.283); x.fill(); continue; }
      var L = d.vy / 60 * (d.kind === 'drizzle' ? .5 : 1.15), a = (d.kind === 'drizzle' ? .22 : .18) + .5 * d.z;
      var gr = x.createLinearGradient(d.x, d.y - L, d.x + wind * L, d.y); gr.addColorStop(0, 'rgba(200,222,250,0)'); gr.addColorStop(1, 'rgba(214,232,255,' + a.toFixed(2) + ')');
      x.strokeStyle = gr; x.lineWidth = (d.kind === 'drizzle' ? .5 : .6) + d.z * .9; x.lineCap = 'round'; x.beginPath(); x.moveTo(d.x - wind * L, d.y - L); x.lineTo(d.x, d.y); x.stroke(); }
    for (k = 0; k < sparks.length; k++){ var p = sparks[k], al = (1 - p.t / p.life) * (.45 + .4 * p.z); x.fillStyle = 'rgba(225,240,255,' + al.toFixed(2) + ')'; x.fillRect(p.x - .4, p.y - .4, .8 + p.z * .4, .8 + p.z * .4); }
    if (!anyWater) return;
    /* the water body: depth-weighted opacity (clear shores), lit gradient */
    var segs = [], q = 0; while (q < N){ if (D[q] < .3){ q++; continue; } var s0 = q; while (q < N && D[q] >= .3) q++; segs.push([s0, q - 1]); }
    segs.forEach(function(sg){ var a0 = sg[0], a1 = sg[1];
      x.save(); x.beginPath(); x.moveTo(a0 * 2, bot); for (var j = a0; j <= a1; j++) x.lineTo(j * 2, bot - D[j] * rise + h[j] + sw2[j]); x.lineTo(a1 * 2, bot); x.closePath(); x.clip();
      var top = bot - DEP * rise - 4, gr2 = x.createLinearGradient(0, top, 0, bot);
      gr2.addColorStop(0, 'rgba(' + cTop.map(Math.round).join(',') + ',' + (.4 + .12 * fl).toFixed(2) + ')'); gr2.addColorStop(.55, 'rgba(' + mix(cTop, cBot, .5).map(Math.round).join(',') + ',' + (.55 + .12 * fl).toFixed(2) + ')'); gr2.addColorStop(1, 'rgba(' + cBot.map(Math.round).join(',') + ',' + (.72 + .1 * fl).toFixed(2) + ')');
      x.fillStyle = gr2; x.fillRect(a0 * 2 - 2, top - 10, (a1 - a0) * 2 + 4, bot - top + 12);
      /* the shores clear: fade the water out where it is shallow */
      x.globalCompositeOperation = 'destination-out';
      for (j = a0; j <= a1; j += 2){ var sh = Math.max(0, 1 - D[j] / 9); if (sh > .02){ x.fillStyle = 'rgba(0,0,0,' + (sh * .85).toFixed(2) + ')'; x.fillRect(j * 2 - 1, top - 10, 4.5, bot - top + 12); } }
      x.globalCompositeOperation = 'source-over';
      /* turbulence inside a flash flood: slow pale swirls drifting downstream */
      if (fl > .05){ for (var m = 0; m < 6; m++){ var mx2 = ((now * (.012 + .004 * m) * (1 + fl)) + m * 137) % ((a1 - a0) * 2 + 60) + a0 * 2 - 30, my = bot - DEP * rise * (.3 + .12 * (m % 4)); var rg = x.createRadialGradient(mx2, my, 0, mx2, my, 18 + m * 3); rg.addColorStop(0, 'rgba(230,214,180,' + (.1 * fl).toFixed(3) + ')'); rg.addColorStop(1, 'rgba(230,214,180,0)'); x.fillStyle = rg; x.fillRect(mx2 - 30, my - 30, 60, 60); } }
      /* a slow sheen drifting downstream through the water: long, faint, lighter bands at different depths */
      for (var bnd = 0; bnd < 5; bnd++){ var bw = 70 + bnd * 23, bx = ((now * (.018 + .006 * bnd) * (1 + fl)) + bnd * 211) % ((a1 - a0) * 2 + bw * 2) + a0 * 2 - bw, by = bot - DEP * rise * (.25 + .14 * bnd);
        var lg = x.createLinearGradient(bx, 0, bx + bw, 0); lg.addColorStop(0, 'rgba(235,240,245,0)'); lg.addColorStop(.5, 'rgba(235,240,245,' + (.07 + .05 * fl).toFixed(3) + ')'); lg.addColorStop(1, 'rgba(235,240,245,0)'); x.fillStyle = lg; x.fillRect(bx, by - 1.2, bw, 2.4); }
      /* a soft glow just under the waterline */
      for (j = a0; j <= a1; j += 1){ var yy = bot - D[j] * rise + h[j] + sw2[j], gl = Math.min(1, D[j] / 10); if (gl < .05) continue; x.fillStyle = 'rgba(220,236,255,' + (.16 * gl).toFixed(3) + ')'; x.fillRect(j * 2, yy, 2, 5); }
      x.restore();
      /* the highlight along the surface, brighter where it faces the light */
      for (j = a0 + 1; j <= a1; j++){ var y1 = bot - D[j - 1] * rise + h[j - 1] + sw2[j - 1], y2 = bot - D[j] * rise + h[j] + sw2[j], slope = (y2 - y1) / 2, gl2 = Math.min(1, D[j] / 8); if (gl2 < .05) continue;
        var lit = Math.max(0, Math.min(1, .55 - slope * 1.4)), glint = .3 + .7 * Math.pow(.5 + .5 * Math.sin(j * .09 - now * .0016 + Math.sin(j * .027 + now * .0007) * 2.2), 1.6); lit *= glint; gl2 *= .45 + .55 * glint; x.strokeStyle = 'rgba(' + (fl > .5 ? '250,242,225' : '225,240,255') + ',' + ((.25 + .6 * lit) * gl2).toFixed(2) + ')'; x.lineWidth = 1 + lit * .6; x.beginPath(); x.moveTo((j - 1) * 2, y1); x.lineTo(j * 2, y2); x.stroke(); } });
    /* THE RAIN-RATE LINE (user 2026-12-17: "the rain flooding animation should have the rain amount line on top of the animation or glowing through
       the puddle"): the hour's rain in inches an hour, drawn as a glowing curve rising from the strip's floor -- blue while light, orange heavy, red
       past the drains -- with the drains' 1.75 in/hr as a faint dashed level once the rain comes near it, and the peak's number at the peak */
    /* foam and debris on top */
    foam.forEach(function(f){ var y = surfY(f.x); if (y == null) return; var a = Math.sin(Math.PI * f.t / f.life) * .5; x.fillStyle = 'rgba(252,250,244,' + a.toFixed(2) + ')'; x.beginPath(); x.ellipse(f.x, y + .6, f.r * 2.6, f.r * .35, 0, 0, 6.283); x.fill(); });
    debris.forEach(function(b){ var y = surfY(b.x); if (y == null) return; var j = Math.round(b.x / 2), tilt = j > 0 && j < N - 1 ? Math.atan2((h[j + 1] + sw2[j + 1]) - (h[j - 1] + sw2[j - 1]), 4) : 0; x.save(); x.translate(b.x, y - .3); x.rotate(tilt + Math.sin(b.a) * .25);
      x.fillStyle = b.s === 'stick' ? '#5b4632' : b.c; if (b.s === 'stick'){ x.fillRect(-4, -.6, 8, 1.3); x.save(); x.rotate(-.5); x.fillRect(1.4, -1.8, 2.6, .8); x.restore(); } else { x.beginPath(); x.ellipse(0, 0, 2.4, 1.1, 0, 0, 6.283); x.fill(); } x.restore(); });
  }
  requestAnimationFrame(step);
}
function tagSky(g, u){ var Wv = g.W * u, L = g.tags || [], s = '', id = 'tg' + Math.random().toString(36).slice(2, 7);
  var colOf = function(h){ for (var i = 0; i < g.cols.length; i++) if (hourOf(g.cols[i].t) === h) return g.cols[i]; return null; };
  var tagH = function(tid){ var f = L.filter(function(q){ return q[0] === tid; })[0]; return f ? f[1] : null; };
  var hasLapse = tagH('ecs') != null && tagH('ece') != null && tagH('ecm') != null && colOf(tagH('ecs')) && colOf(tagH('ece'));
  /* THE ECLIPSE, START TO END (user 2026-12-17: "the full transition of the eclipse should be shown so they know when the important times are"):
     the moon every quarter hour from the hour it starts to the hour it ends, riding a shallow arc; Earth's shadow slides across it from the left,
     covers it (copper at the deepest, with a soft red glow) and leaves to the right. The key moments are drawn larger. */
  function eclipseLapse(){ var E = eclTimes(), X = function(m){ return xAtMin(g, m) * u; }, xa = X(E.start), xe = X(E.end), o = '', cp = id + 'el';
    /* THE MOON AT ITS REAL MOMENTS: one moon every ~15 units, but every contact lands exactly on one -- the start, totality beginning, the deepest
       moment, totality ending, the end -- each stretch between two contacts evenly filled. Earth's shadow is bigger than the Moon (radius ~1.8x, set
       so the share of the eclipse that is total matches: tm / pm), and slides across it left to right at a steady rate, so the partial moons show
       the shadow's gentle curve. Inside totality the whole Moon is copper. */
    var K = [E.start, E.ts, E.max, E.te, E.end], pts = [], kr = Math.min(.9, ECLX.tm / ECLX.pm), RS = (1 + kr) / (1 - kr);
    for (var j = 0; j < 4; j++){ var n = Math.max(1, Math.round((X(K[j + 1]) - X(K[j])) / 17)); for (var i = j ? 1 : 0; i <= n; i++){ /* (spacing below: one moon every ~17 units) */ var m = K[j] + (K[j + 1] - K[j]) * i / n; pts.push({ m:m, key:'' }); } }
    pts.forEach(function(P){ if (Math.abs(P.m - E.max) < .5) P.key = 'big'; if (Math.abs(P.m - E.start) < .5 || Math.abs(P.m - E.end) < .5) P.key = 'big'; if (Math.abs(P.m - E.ts) < .5 || Math.abs(P.m - E.te) < .5) P.key = 'mid'; });
    var rg = cp + 'rg'; o += '<defs><radialGradient id="' + rg + '"><stop offset="0" stop-color="rgb(255,140,80)" stop-opacity=".5"/><stop offset=".45" stop-color="rgb(255,120,70)" stop-opacity=".16"/><stop offset="1" stop-color="rgb(255,120,70)" stop-opacity="0"/></radialGradient>'
      + '<radialGradient id="' + rg + 'w"><stop offset="0" stop-color="rgb(235,240,255)" stop-opacity=".28"/><stop offset="1" stop-color="rgb(235,240,255)" stop-opacity="0"/></radialGradient></defs>';
    pts.forEach(function(P, i){ var x = X(P.m), r = P.key === 'big' ? 10 : P.key === 'mid' ? 8 : 6.2, y = 60 - Math.sin(Math.PI * (x - xa) / Math.max(1, xe - xa)) * 10,   /* (lower and a little bigger: room under the label row -- user 2026-12-17 "give the eclipse more space ... they seem squished at the top") */ sv = (P.m - E.max) / (ECLX.pm / 2), tot = Math.abs(P.m - E.max) <= ECLX.tm / 2 + .5, Rs = r * RS, sh = sv * (r + Rs);
      var X1 = x.toFixed(1), Y1 = y.toFixed(1);
      o += '<defs><clipPath id="' + cp + i + '"><circle cx="' + X1 + '" cy="' + Y1 + '" r="' + r + '"/></clipPath></defs>'
        + (P.key ? '<circle cx="' + X1 + '" cy="' + Y1 + '" r="' + (r * 2.6) + '" fill="url(#' + rg + (tot ? '' : 'w') + ')"/>' : '')
        + '<circle cx="' + X1 + '" cy="' + Y1 + '" r="' + r + '" fill="' + (tot ? '#e07a45' : '#e9ecf2') + '"/>'
        + (tot ? '<circle cx="' + (x + sh * .5).toFixed(1) + '" cy="' + Y1 + '" r="' + (r * 1.05) + '" fill="rgba(120,30,10,.32)" clip-path="url(#' + cp + i + ')" style="filter:blur(1.2px)"/><circle cx="' + X1 + '" cy="' + Y1 + '" r="' + (r - .4) + '" fill="none" stroke="#ffc49a" stroke-width=".9" opacity=".8"/>'
               : '<circle cx="' + (x + sh).toFixed(1) + '" cy="' + Y1 + '" r="' + Rs.toFixed(1) + '" fill="rgba(205,98,55,.92)" clip-path="url(#' + cp + i + ')" style="filter:blur(.5px)"/>'); });
    return o; }
  L.forEach(function(it, n){ var t = T[it[0]], c = colOf(it[1]); if (!c) return; var cx = (c.x + c.w / 2) * u, k = t.icon;
    if (k === 'rainbow' || k === 'moonbow' || k === 'fogbow'){
      /* THE BOW IN THE RAIN THAT JUST LEFT (user 2026-12-17, "do them all"): a late-day rainbow stands in the departing rain, opposite the low sun -- so
         when the hour before was wet it is centered on the edge where that rain ends, bigger (feet on the numbers), against a soft darker rain
         curtain, the sky inside the bow a little brighter than outside (as it is), the faint secondary outside it; it fades in as the rain stops */
      var ci = g.cols.indexOf(c), pw = ci > 0 && !!wetKind(g.cols[ci - 1].code), bx = k === 'rainbow' && pw ? c.x * u + 6 : cx;
      var R = k === 'rainbow' ? 64 : 50, base = 100, mk = id + 'm' + n, bands = k === 'rainbow' ? RBW.slice() : k === 'moonbow' ? ['#e9eeff', '#d4dcff', '#c3ceff'] : ['#ffffff', '#f2f5fa'], bw = k === 'fogbow' ? 4.2 : 1.9;
      s += '<defs><linearGradient id="' + mk + 'f" gradientUnits="userSpaceOnUse" x1="0" y1="' + (base - R) + '" x2="0" y2="' + base + '"><stop offset="0" stop-color="#fff" stop-opacity=".75"/><stop offset=".2" stop-color="#fff"/><stop offset=".72" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>'
        + '<radialGradient id="' + mk + 'c"><stop offset="0" stop-color="rgb(40,48,62)" stop-opacity=".34"/><stop offset=".7" stop-color="rgb(40,48,62)" stop-opacity=".16"/><stop offset="1" stop-color="rgb(40,48,62)" stop-opacity="0"/></radialGradient>'
        + '<mask id="' + mk + '" maskUnits="userSpaceOnUse" x="' + (bx - R - 24) + '" y="0" width="' + (2 * R + 48) + '" height="104"><rect x="' + (bx - R - 24) + '" y="0" width="' + (2 * R + 48) + '" height="104" fill="url(#' + mk + 'f)"/></mask></defs>'
        + '<g class="rbin">' + (pw && k === 'rainbow' ? '<g mask="url(#' + mk + ')"><ellipse cx="' + bx + '" cy="' + base + '" rx="' + (R + 20) + '" ry="' + (R + 16) + '" fill="url(#' + mk + 'c)"/></g>' : '')
        + '<g mask="url(#' + mk + ')" opacity="' + (k === 'rainbow' ? .78 : .55) + '" style="filter:blur(.35px)">'
        + '<path d="M' + (bx - R + 6 * bw) + ' ' + base + 'A' + (R - 6 * bw) + ' ' + (R - 6 * bw) + ' 0 0 1 ' + (bx + R - 6 * bw) + ' ' + base + 'Z" fill="rgba(255,255,255,.07)"/>';   /* (brighter inside the bow) */
      bands.forEach(function(col, j){ var r = R - j * bw; s += '<path d="M' + (bx - r).toFixed(1) + ' ' + base + 'A' + r + ' ' + r + ' 0 0 1 ' + (bx + r).toFixed(1) + ' ' + base + '" fill="none" stroke="' + col + '" stroke-width="' + (bw + .2) + '"/>'; });
      if (k === 'rainbow') RBW.slice().reverse().forEach(function(col, j){ var r = R + 11 + j * 1.5; s += '<path d="M' + (bx - r).toFixed(1) + ' ' + base + 'A' + r + ' ' + r + ' 0 0 1 ' + (bx + r).toFixed(1) + ' ' + base + '" fill="none" stroke="' + col + '" stroke-width="1.5" opacity=".32"/>'; });   /* (the faint secondary, colors reversed) */
      /* the odds, inside the bow under its arch (no name: the bow says what it is) */
      s += '</g>'; var odds = (L[n] && L[n][3]) || t.V; if (odds) s += '<text x="' + bx.toFixed(1) + '" y="' + (base - (POS === 'B' ? 54 : 10)) + '" text-anchor="middle" font-family="system-ui,sans-serif" font-weight="800" font-size="' + (6.6 * u).toFixed(1) + '" letter-spacing="' + (.5 * u).toFixed(1) + '" fill="rgba(255,255,255,.9)" style="paint-order:stroke;stroke:rgba(0,0,0,.35);stroke-width:' + (1.2 * u).toFixed(1) + 'px">' + odds + '</text>';
      s += '</g>'; }
    else if (k === 'glory'){ [9, 7, 5].forEach(function(r, j){ s += '<circle cx="' + cx.toFixed(1) + '" cy="40" r="' + r + '" fill="none" stroke="' + RBW[j * 2] + '" stroke-width="1.2" opacity=".6"/>'; }); }
    else if (k === 'warm' || k === 'cold' || k === 'dry'){   /* THE FRONT PASSING (user 2026-12-17: "drop the text if you visualize it better"): the air behind it (the later
         hours) washed in its own temperature -- cold blue after a cold front, warm after a warm front, dry tan after a dryline -- fading out over about
         an hour and a half, the air ahead faintly the other way; the map line through the whole sky, glowing, its symbols big enough to read as the
         front, on the side it moves toward (ahead = the earlier hours) */
      var x0 = cx + 5, x1 = cx - 4, col = t.c, sy = '', wg = id + 'w' + n, behind = k === 'cold' ? '205,232,255' : k === 'warm' ? '255,150,110' : '235,190,120', ahead = k === 'cold' ? '255,165,105' : '190,220,255';
      s += '<defs><linearGradient id="' + wg + '" gradientUnits="userSpaceOnUse" x1="' + (cx - 60) + '" y1="0" x2="' + (cx + 110) + '" y2="0"><stop offset="0" stop-color="rgba(' + ahead + ',0)"/><stop offset=".37" stop-color="rgba(' + ahead + ',.22)"/><stop offset=".375" stop-color="rgba(' + behind + ',.42)"/><stop offset=".62" stop-color="rgba(' + behind + ',.17)"/><stop offset="1" stop-color="rgba(' + behind + ',.07)"/></linearGradient>'
        + '<linearGradient id="' + wg + 'v" gradientUnits="userSpaceOnUse" x1="0" y1="-4" x2="0" y2="104"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".22" stop-color="#fff"/><stop offset=".68" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient><mask id="' + wg + 'm" maskUnits="userSpaceOnUse" x="' + (cx - 70) + '" y="-5" width="' + (Wv - cx + 80).toFixed(0) + '" height="115"><rect x="' + (cx - 70) + '" y="-5" width="' + (Wv - cx + 80).toFixed(0) + '" height="115" fill="url(#' + wg + 'v)"/></mask>'
        + '<filter id="' + wg + 'b" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="2.5"/></filter></defs>'
        /* (review 2026-12-17: the wash had a hard rectangular top: now it fades in from the top and out toward the numbers, softly blurred; the new air
           stays faintly in the sky for the rest of the strip instead of ending an hour and a half later) */
        + '<g mask="url(#' + wg + 'm)"><g filter="url(#' + wg + 'b)"><path d="M' + (cx - 60) + ' -4H' + x0 + 'L' + x1 + ' 104H' + (cx - 60) + 'Z" fill="url(#' + wg + ')"/><path d="M' + x0 + ' -4H' + (Wv + 10).toFixed(0) + 'V104H' + x1 + 'Z" fill="url(#' + wg + ')"/></g></g>';
      for (var y = 4; y < 92; y += 19){ var xa = x0 + (x1 - x0) * (y / 100), xb = x0 + (x1 - x0) * ((y + 13) / 100);
        sy += k === 'cold' ? '<path d="M' + xa.toFixed(1) + ' ' + y + 'L' + ((xa + xb) / 2 - 12).toFixed(1) + ' ' + (y + 6.5) + 'L' + xb.toFixed(1) + ' ' + (y + 13) + 'z" fill="' + col + '"/>'
            : '<path d="M' + xa.toFixed(1) + ' ' + y + 'A6.6 6.6 0 0 0 ' + xb.toFixed(1) + ' ' + (y + 13) + (k === 'warm' ? 'z" fill="' + col + '"' : '" fill="none" stroke="' + col + '" stroke-width="1.5"') + '/>'; }
      s += '<g style="filter:drop-shadow(0 0 3px ' + col + ')"><path d="M' + x0 + ' -4L' + x1 + ' 104" stroke="' + col + '" stroke-width="3.2" stroke-linecap="round"/>' + sy + '</g>'; }
    else if (k === 'song'){ /* (drawn live by songNotes: notes rising from the birds) */ }
    else if (k.indexOf('ecl') === 0 && hasLapse){ if (k !== 'ecl1') return; s += eclipseLapse(); }
    else if (k.indexOf('ecl') === 0){   /* the moon at that hour, in its phase of the eclipse */
      var ph = +k.slice(3), mx = cx, my = 30, r = 7.5, cp = id + 'c' + n, sx = ph === 0 ? -6 : ph === 1 ? 0 : 6;
      s += '<defs><clipPath id="' + cp + '"><circle cx="' + mx.toFixed(1) + '" cy="' + my + '" r="' + r + '"/></clipPath><radialGradient id="' + cp + 'h"><stop offset=".45" stop-color="' + (ph === 1 ? 'rgba(255,120,60,.45)' : 'rgba(235,240,255,.4)') + '"/><stop offset="1" stop-color="rgba(0,0,0,0)"/></radialGradient></defs>'
        + '<circle cx="' + mx.toFixed(1) + '" cy="' + my + '" r="' + (r * 2.4) + '" fill="url(#' + cp + 'h)"/><circle cx="' + mx.toFixed(1) + '" cy="' + my + '" r="' + r + '" fill="' + (ph === 1 ? '#a8492a' : '#e9ecf2') + '"/>'
        + '<circle cx="' + (mx + sx).toFixed(1) + '" cy="' + my + '" r="' + (r + .4) + '" fill="' + (ph === 1 ? 'rgba(60,14,6,.45)' : 'rgba(60,24,14,.9)') + '" clip-path="url(#' + cp + ')" style="filter:blur(.8px)"/>'; } });
  return s; }
function layerBand(g, salt){ g.rainSpans = []; _srand(_hash('layers|' + salt)); var c0 = g.cols[0], H = c0.ih, W = g.W, u = 100 / H, Wv = W * u, s = '', x, i;
  var isNight = function(px){ var k = 0, best = 1e9; g.cols.forEach(function(c, j){ var d = Math.abs(c.x + c.w / 2 - px); if (d < best){ best = d; k = j; } }); if (g.cols[k].night != null) return g.cols[k].night; var h = hourOf(g.cols[k].t); return h < 7 || h >= 17; };
  var ci = 'ci' + Math.random().toString(36).slice(2, 7);
  s += '<defs><filter id="' + ci + '" x="-10%" y="-50%" width="120%" height="200%"><feGaussianBlur stdDeviation=".8"/></filter></defs>';
  var nearCol0 = function(px){ var k = 0, best = 1e9; g.cols.forEach(function(c, j){ var d = Math.abs(c.x + c.w / 2 - px); if (d < best){ best = d; k = j; } }); return g.cols[k]; };
  var hi = '', hz = '';   /* HIGH: cirrus -- (redrawn 2026-12-18, user: "they look really cheap and broken") long tapered strands, thick in the middle and
     thinning to nothing at both ends, laid overlapping along the wind with a hooked tail (cirrus uncinus), over a faint haze that ties them into one veil;
     their density, length and brightness follow the high cover, so thin cover is a few wisps and thick cover a continuous fibrous sheet */
  var lens = function(x0, y0, x1, y1, bend, t){ var mx = (x0 + x1) / 2, my = (y0 + y1) / 2 + bend; return 'M' + x0.toFixed(1) + ' ' + y0.toFixed(1) + 'Q' + mx.toFixed(1) + ' ' + (my - t).toFixed(1) + ' ' + x1.toFixed(1) + ' ' + y1.toFixed(1) + 'Q' + mx.toFixed(1) + ' ' + (my + t).toFixed(1) + ' ' + x0.toFixed(1) + ' ' + y0.toFixed(1) + 'Z'; };
  for (x = -20; x < Wv + 20; x += 9){ var px = Math.max(0, Math.min(W - 1, x / u)), cov = coverAt(g.cols, px, 0), shut = wetKind(nearCol0(px).code) ? 1 : Math.max(0, Math.min(1, (coverAt(g.cols, px, 2) - .6) / .3)), vis = cov * (1 - shut); if (vis < .04 || _rand() > .25 + vis) continue;   /* (the cirrus above a closed deck can't be seen) */
    var nt = isNight(px) ? .3 : 1, y0 = _rnd(10, 32), L = _rnd(40, 70) * (.7 + vis * .6), slope = _rnd(-5, -1), bend = _rnd(-3, 3), t = _rnd(1.3, 2.6) * (.8 + vis * .5), op = (_rnd(.3, .62) * (.55 + .45 * vis) * nt).toFixed(2);   /* (cirrus at night is barely lit) */
    var x1 = x + L, y1 = y0 + slope;
    hi += '<path d="' + lens(x, y0, x1, y1, bend, t) + '" fill="rgba(246,249,255,' + op + ')"/>';
    if (_rand() < .6) hi += '<path d="' + lens(x + L * .15, y0 + t * 1.6 + .6, x1 - L * .2, y1 + t * 1.6 + .4, bend * .8, t * .55) + '" fill="rgba(246,249,255,' + (op * .7).toFixed(2) + ')"/>';   /* (a finer fibre alongside) */
    if (_rand() < .25) hi += '<path d="' + lens(x1 - 8, y1 + .5, x1 + _rnd(6, 10), y1 - _rnd(2, 3.5), -1.2, t * .5) + '" fill="rgba(246,249,255,' + (op * .8).toFixed(2) + ')"/>';   /* (the hooked tail) */
    if (_rand() < .8) hz += '<ellipse cx="' + (x + L / 2).toFixed(1) + '" cy="' + (y0 + slope / 2 + 1).toFixed(1) + '" rx="' + (L * .7).toFixed(1) + '" ry="' + _rnd(3, 5).toFixed(1) + '" fill="rgba(236,243,255,' + (.3 * vis * nt).toFixed(3) + ')"/>'; }
  var hzf = ci + 'h'; s += '<defs><filter id="' + hzf + '" x="-30%" y="-200%" width="160%" height="500%"><feGaussianBlur stdDeviation="3.2"/></filter></defs><g filter="url(#' + hzf + ')">' + hz + '</g>';
  s += '<g filter="url(#' + ci + ')">' + hi + '</g>';
  /* (review 2026-12-17, "thats not good": stray cotton balls, a lone deck that stopped dead, stars showing through) --
     the night sky behind cloud is veiled as far as the cover goes, so stars fade where it is cloudy; night cloud is grey and dim, not day-white */
  var puff = function(cx, cy, sc, seedOrVar, v2){ var seed = typeof seedOrVar === 'number' ? seedOrVar : 1 + Math.floor(_rnd(0, 13)), vr = typeof seedOrVar === 'string' ? seedOrVar : v2, nt = isNight(cx / u);
    if (nt) return '<g opacity=".9">' + cloud(cx - 50 * sc, cy - 54 * sc, sc, NIGHTC, seed, 'puff') + '</g>'; return vr === 'dark' ? cloud(cx - 50 * sc, cy - 54 * sc, sc, 'grey', seed, 'puff') : _cloudAt(cx, cy, sc, seed); };
  var nearCol = function(px){ var k = 0, best = 1e9; g.cols.forEach(function(c, j){ var d = Math.abs(c.x + c.w / 2 - px); if (d < best){ best = d; k = j; } }); return g.cols[k]; };
  /* MID: altocumulus -- patches of small puffs, more and closer as cover rises */
  for (x = 6; x < Wv; x += 18){ var cm = coverAt(g.cols, x / u, 1); if (_rand() > cm * 1.05) continue; var py = _rnd(36, 50), np = 3 + Math.floor(cm * 5);
    for (i = 0; i < np; i++) s += puff(x + _rnd(-10, 10) * (1.2 - cm * .5), py + _rnd(-4, 4), _rnd(.15, .22), 1 + Math.floor(_rnd(0, 13))); }
  /* LOW: cumulus that grows and crowds together as cover rises, fading into a continuous stratus deck past ~55% (every piece drawn, its opacity following the cover) */
  for (x = -10; x < Wv + 10; x += 16){ var cl = coverAt(g.cols, Math.max(0, x) / u, 2), spc = cuSpecies(nearCol(Math.max(0, x) / u)), wk = wetKind(nearCol(Math.max(0, x) / u).code), deckA = wk ? 1 : spc === 'humilis' ? Math.max(0, Math.min(1, (cl - .55) / .25)) : 0;
    var ncx = nearCol(Math.max(0, x) / u), ntx = isNight(Math.max(0, x) / u);
    if (deckA > 0) s += '<g opacity="' + deckA.toFixed(2) + '">' + cloud(x - 34, -6 + _rnd(-2, 2), _rnd(.72, .82), wk ? rainShade(ncx, ntx) : ntx ? NIGHTC : deckShade(ncx), 1 + Math.floor(_rnd(0, 20)), 'deck') + '</g>';
    /* a raining cloud hangs lower and thicker the harder it rains: a second, darker underside row; the rain falls only from under it */
    if (wk){ var rr2 = ncx.hml ? (ncx.hml[5] || 0) : 0, low2 = Math.min(1, .35 + rr2 / 1.2);
      /* (TALLER RAIN CLOUDS, the week only -- user 2026-12-18 "would those clouds have more height?": billowing tops that rise with the rain rate, up into the room under the range ribbon) */
      if (g.tall){ var tt2 = Math.min(1, rr2 / .12); if (tt2 > .08){ s += '<g opacity="' + (.8 + .2 * tt2).toFixed(2) + '">' + cloud(x - 32, -7 - 15 * tt2 + _rnd(-2, 2), _rnd(.66, .78) * (.9 + .3 * tt2), rainShade(ncx, ntx), 1 + Math.floor(_rnd(0, 20)), 'puff') + '</g>'; if (tt2 > .45) s += '<g opacity=".92">' + cloud(x - 28 + _rnd(-5, 5), -14 - 18 * tt2 + _rnd(-2, 2), _rnd(.56, .68), rainShade(ncx, ntx), 1 + Math.floor(_rnd(0, 20)), 'puff') + '</g>'; } }
      s += '<g opacity="' + (.75 + .25 * low2).toFixed(2) + '">' + cloud(x - 32, 2 + 9 * low2 + _rnd(-1.5, 1.5), _rnd(.66, .74), rainShade(Object.assign({}, ncx, { hml:[0, 0, 0, 0, 0, rr2 + .6] }), ntx), 1 + Math.floor(_rnd(0, 20)), 'deck') + '</g>';
      (g.rainSpans = g.rainSpans || []).push([(x - 24) / u, (x + 34) / u]); }
    /* a cumulus of the hour's species (count from the cover; humilis also gives way to the deck past ~55 %) */
    if (wk) continue;   /* (a wet hour is all rain cloud) */
    var want = spc === 'humilis' ? Math.min(1, cl * 1.6 + .05) * .55 : Math.min(1, cl * 1.3 + .1) * (spc === 'cb' ? .35 : spc === 'congestus' ? .5 : .6);
    if (cl > .03 && (spc !== 'humilis' || cl < .85) && _rand() < want){ var dr = cuDraw(spc, x + _rnd(-4, 4), cl, puff, isNight(Math.max(0, x) / u)); s += dr.s; x += Math.max(0, dr.w - 10); } }
  if (false) g.cols.forEach(function(c){ var wk2 = wetKind(c.code); if (!wk2) return; var x0 = (c.x + 2) * u, x1 = (c.x + c.w - 2) * u; s += precipFall(wk2, x0, x1, c.hml ? c.hml[5] : .05, 52, Math.max(30, (((c.cb || (c.iy + c.ih)) - c.iy) * u) - 52 - 4)); });   /* (down through the hour's numbers: user 2026-12-17 "have the rain and others fall further") */
  return '<svg class="ic" width="' + W + '" height="' + H + '" viewBox="0 0 ' + Wv.toFixed(1) + ' 100" preserveAspectRatio="none" style="position:absolute;left:0;top:' + c0.iy + 'px;overflow:visible;pointer-events:none">' + s + '</svg>'; }
function svgFor(run, boxW, boxH, v, salt, unitH, runCols){ unitH = unitH || boxH; var Wv = 100 * boxW / unitH, Hv = 100 * boxH / unitH, n = run.end - run.start + 1, id = 'f' + Math.random().toString(36).slice(2, 7);
  var sparse = v === 'B' || v === 'C', trio = v === 'B';   /* (C: B's night sky, the loose birds by day -- user 2026-12-17 "C lacks Bs night sky detail, merge those") */
  var body = run.kind.indexOf('cloud:') === 0 ? cloudRun(run.kind.slice(6), Wv, n, salt) : run.kind === 'night' ? nightRun(Wv, n, salt, sparse) + (runCols ? showerLayer(runCols, Wv, salt) : '') : dayRun(Wv, n, salt, trio);
  var fade = Math.min(.12, 18 / Wv);   /* the ends fade into the strip */
  return '<svg class="ic" width="' + boxW + '" height="' + boxH + '" viewBox="0 0 ' + Wv.toFixed(1) + ' ' + Hv.toFixed(1) + '" preserveAspectRatio="none" style="overflow:visible"><defs><linearGradient id="' + id + 'g" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset="' + fade + '" stop-color="#fff"/><stop offset="' + (1 - fade) + '" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>'
    + '<mask id="' + id + '" maskUnits="userSpaceOnUse" x="-40" y="-40" width="' + (Wv + 80) + '" height="' + (Hv + 80) + '"><rect x="-40" y="-40" width="' + (Wv + 80) + '" height="' + (Hv + 80) + '" fill="url(#' + id + 'g)"/></mask></defs><g mask="url(#' + id + ')">' + body + '</g></svg>'; }
function eclTimes(){ var h = ECLX.pm / 2, t = ECLX.tm / 2; return { start: ECLX.max - h, ts: ECLX.max - t, max: ECLX.max, te: ECLX.max + t, end: ECLX.max + h }; }
function t12(m){ m = Math.round(m); var h = Math.floor(m / 60) % 24, mi = m % 60; return (h % 12 || 12) + ':' + String(mi).padStart(2, '0') + (h >= 12 ? ' PM' : ' AM'); }
function xAtMin(g, m){ m = Math.round(m); var h = Math.floor(m / 60) % 24; for (var i = 0; i < g.cols.length; i++) if (hourOf(g.cols[i].t) === h) return g.cols[i].x + g.cols[i].w * (m % 60) / 60; return null; }
function labW(nm, V){ var c = labW.c || (labW.c = document.createElement('canvas').getContext('2d')); c.font = '800 6.8px system-ui,sans-serif'; var w = c.measureText(nm).width + nm.length * .41;
  if (V){ c.font = '600 6.8px system-ui,sans-serif'; w += 9 + c.measureText(V).width + V.length * .27; } return Math.ceil(w); }
function tagMarks(g, wrap){ var L = g.tags, c0 = g.cols[0], iy = c0.iy, ih = c0.ih, H = g.H, placed = [], rails = [];
  var mctx = document.createElement('canvas').getContext('2d'); mctx.font = '800 6.8px system-ui,sans-serif';
  var colIdx = function(h){ for (var i = 0; i < g.cols.length; i++) if (hourOf(g.cols[i].t) === h) return i; return -1; };
  var SHORT = { ecs:'TOTAL LUNAR ECLIPSE', ecm:'MAX', ece:'ENDS' }, NOTEXT = { cold:1, warm:1, dry:1, heavy:1, rb:1, glory:1, fog:1, moon:1 };   /* (bows: no name in the row -- the odds sit inside the bow, user 2026-12-17) */
  L = L.filter(function(q){ var f = T[q[0]].fam; return f !== 'rain' && f !== 'flood'; });   /* (rain and flooding live in the band under the strip now) */   /* (fronts: the sky shows them; heavy rain: the rain-rate line does) */
  var items = L.map(function(it){ var i0 = colIdx(it[1]); if (i0 < 0) return null; var kk = it[4]; var span = Math.min(it[2] || 1, g.cols.length - i0), a = g.cols[i0], b = g.cols[i0 + span - 1], t = T[it[0]];
    return { id:it[0], t:t, V:it[3] || t.V, x0:a.x, x1:b.x + b.w, cx:(a.x + b.x + b.w) / 2, sev:t.sev, span:span, k:kk }; }).filter(Boolean);
  /* an eclipse is one ruler from its start to its end, ticked at the deepest moment */
  var es = items.filter(function(q){ return q.id === 'ecs'; })[0], ee = items.filter(function(q){ return q.id === 'ece'; })[0], em = items.filter(function(q){ return q.id === 'ecm'; })[0], rItems = items;
  if (es && ee && em){ var E = eclTimes(); es.cx = xAtMin(g, E.start); em.cx = xAtMin(g, E.max); ee.cx = xAtMin(g, E.end); es.V = t12(E.start); var mer = function(m){ var v = t12(m); return v.slice(-2) === t12(E.start).slice(-2) ? v.slice(0, -3) : v; }; em.V = mer(E.max); ee.V = mer(E.end);
    rItems = items.filter(function(q){ return q.t.fam !== 'ecl'; }).concat([{ t:es.t, sev:2.5, span:9, x0:es.cx - 4, x1:ee.cx + 4, mid:em.cx, tot:[xAtMin(g, E.ts), xAtMin(g, E.te)] }]); }
  /* the ruler */
  rItems.slice().sort(function(a, b){ return b.sev - a.sev; }).forEach(function(it){ if (it.span === 1 || it.mid) return;   /* (no glow bar for an eclipse: its moons and times already show it -- user 2026-12-17 "redundant") */   /* (a single hour needs no ruler: the hour label above already says which -- user 2026-12-17) */ var k = 0; while (rails.some(function(r){ return r.k === k && it.x0 < r.x1 - 2 && r.x0 < it.x1 - 2; })) k++; rails.push({ k:k, x0:it.x0, x1:it.x1 });
    var x0 = it.x0 + 4, x1 = it.x1 - 4, y = iy - 3 + k * 3, c = it.t.c;
    /* A GLOW, not a line (user 2026-12-17: "try a glow instead of a line"): a soft wash of the tag's color across its hours just under the hour bar,
       brightest through the middle, fading out at both ends; an eclipse's deepest moment a brighter spot in it */
    var gw = x1 - x0, gid = 'gl' + Math.random().toString(36).slice(2, 7), fe = Math.min(.3, 18 / gw);
    wrap.insertAdjacentHTML('beforeend', '<svg class="tgrail" style="left:' + (x0 - 6) + 'px;top:' + (y - 5) + 'px;width:' + (gw + 12) + 'px;height:10px;overflow:visible"><defs><linearGradient id="' + gid + '"><stop offset="0" stop-color="' + c + '" stop-opacity="0"/><stop offset="' + fe + '" stop-color="' + c + '" stop-opacity="1"/><stop offset="' + (1 - fe) + '" stop-color="' + c + '" stop-opacity="1"/><stop offset="1" stop-color="' + c + '" stop-opacity="0"/></linearGradient></defs>'
      + '<rect x="6" y="4" width="' + gw + '" height="5" rx="2.5" fill="url(#' + gid + ')" opacity=".8" style="filter:blur(2.6px)"/><rect x="6" y="3.6" width="' + gw + '" height="1.3" rx=".65" fill="url(#' + gid + ')" style="filter:blur(.25px)"/>'
      + (it.tot ? '<rect x="' + (it.tot[0] - x0 + 6).toFixed(1) + '" y="2.6" width="' + (it.tot[1] - it.tot[0]).toFixed(1) + '" height="4.4" rx="2.2" fill="' + c + '" style="filter:blur(1.4px)"/><rect x="' + (it.tot[0] - x0 + 6).toFixed(1) + '" y="3.4" width="' + (it.tot[1] - it.tot[0]).toFixed(1) + '" height="1.6" rx=".8" fill="#ffd9bd" opacity=".85"/>' : '')   /* (totality: the brighter stretch) */
      + (it.mid ? '<circle cx="' + (it.mid - x0 + 6).toFixed(1) + '" cy="5" r="3.2" fill="' + c + '" style="filter:blur(1.6px)"/><circle cx="' + (it.mid - x0 + 6).toFixed(1) + '" cy="5" r="1" fill="#fff" opacity=".9"/>' : '') + '</svg>'); });
  /* a meteor shower's label joins the same row (it sat on top of the eclipse's) */
  [].forEach.call(wrap.querySelectorAll('.shlbl'), function(tx){ var run = tx.closest('.run'); if (!run) return; var cxp = parseFloat(run.style.left) + parseFloat(tx.getAttribute('x')) * ih / 100;
    items.push({ id:'shower', t:{ L:tx.getAttribute('data-n').toUpperCase(), c:'#dfe9ff', icon:'', sev:-1 }, V:'~' + Math.round(+tx.getAttribute('data-r')) + '/HR', cx:cxp, sev:-1 }); tx.remove(); });
  /* the labels, beside what the sky draws */
  items.sort(function(a, b){ return b.sev - a.sev; }).forEach(function(it){ if (NOTEXT[it.id]) return; var k = it.t.icon, nm = SHORT[it.id] || it.t.L, w = labW(nm, it.V), h = 7, x, y;
    /* ALL TEXT IN ONE ROW under the rulers, above the pictures (user 2026-12-17: "put all text above images but below their hour bars"), centered on
       the tag's hours; the eclipse's start and end labels lean outward so the three fit */
    var rows = rails.reduce(function(m, r){ return Math.max(m, r.k + 1); }, 1); y = iy - 3 + (rows - 1) * 3 + 4;
    x = k.indexOf('ecl') === 0 ? (it.id === 'ecs' ? it.cx + 6 - w : it.id === 'ece' ? it.cx - 6 : it.cx - w / 2) : it.cx - w / 2;
    x = Math.max(3, Math.min(g.W - 3 - w, x));
    var hit = function(yy){ return placed.some(function(p){ return x < p.x + p.w + 4 && p.x < x + w + 4 && yy < p.y + p.h + 2 && p.y < yy + h + 2; }); }, tries = 0;
    var SL = [0, 14, -14, 28, -28, 50, -50, 80, -80, 110, -110, 140, -140], slide = function(){ var x00 = x; return (it.id === 'shower' ? SL : [0, 14, -14, 28, -28]).some(function(dx){ x = Math.max(3, Math.min(g.W - 3 - w, x00 + dx)); return !hit(y); }) || (x = x00, false); };
    /* BY PRIORITY on a crowded day (user 2026-12-17): labels are placed most important first (warnings, measured, then sky events, the meteor shower
       last); one that can't slide into room drops its value, then its words -- the picture in the sky still says it. Never a second row. */
    if (!slide()){ it.V = ''; w = labW(nm); x = it.cx - w / 2; if (!slide()) return; }
    placed.push({ x:x, y:y, w:w, h:h });
    wrap.insertAdjacentHTML('beforeend', '<div class="tglb"' + (it.k != null ? ' data-k="' + it.k + '"' : '') + ' style="left:' + x.toFixed(1) + 'px;top:' + y.toFixed(1) + 'px;color:' + it.t.c + '">' + nm + (it.V ? '<i class="rule"></i><span class="vv">' + it.V + '</span>' : '') + '</div>'); }); }
function songNotes(g, wrap){ var src = (g.tags || []).map(function(it){ if (T[it[0]].fam !== 'song') return null; for (var i = 0; i < g.cols.length; i++) if (hourOf(g.cols[i].t) === it[1]) return { c:g.cols[i], col:T[it[0]].c }; return null; }).filter(Boolean); if (!src.length) return;
  var NOTE = function(col, two){ return '<svg width="11" height="13" viewBox="-3 -6 ' + (two ? 13 : 9) + ' 13" style="overflow:visible;filter:drop-shadow(0 0 2.5px ' + col + ')">' + (two ? '<ellipse cx="0" cy="5" rx="2.3" ry="1.7" fill="' + col + '" transform="rotate(-20 0 5)"/><ellipse cx="6" cy="4" rx="2.3" ry="1.7" fill="' + col + '" transform="rotate(-20 6 4)"/><path d="M2 4.6V-4.4L8 -5.4V3.6M2 -2.2L8 -3.2" fill="none" stroke="' + col + '" stroke-width="1.1"/>' : '<ellipse cx="0" cy="5" rx="2.4" ry="1.8" fill="' + col + '" transform="rotate(-20 0 5)"/><path d="M2.1 4.6V-4.5l3.6 2.2" fill="none" stroke="' + col + '" stroke-width="1.1"/>') + '</svg>'; };
  var seen = false, tick = function(){ var on = document.body.contains(wrap); if (!on && seen) return; if (on){ seen = true; var wr = wrap.getBoundingClientRect(), birds = wrap.querySelectorAll('.run .sb');
      src.forEach(function(S){ var cx = S.c.x + S.c.w / 2, best = null, bd = S.c.w * 1.2;
        [].forEach.call(birds, function(b){ var r = b.getBoundingClientRect(); if (!r.width) return; var bx = r.left + r.width / 2 - wr.left, d = Math.abs(bx - cx); if (d < bd){ bd = d; best = [bx, r.top - wr.top]; } });
        var p = best || [cx + (Math.random() - .5) * S.c.w * .7, S.c.iy + S.c.ih * (.84 + Math.random() * .14)], e = document.createElement('div'); e.className = 'snote';
        p[1] = Math.max(S.c.iy + 40, p[1]);   /* (notes start low and rise ~16 px, so they stay under the label row -- user 2026-12-17) */
        e.style.left = (p[0] - 3).toFixed(1) + 'px'; e.style.top = (p[1] - 10).toFixed(1) + 'px'; e.style.setProperty('--dx', ((Math.random() - .5) * 16).toFixed(1) + 'px'); e.innerHTML = NOTE(S.col, Math.random() < .3);
        wrap.appendChild(e); setTimeout(function(){ e.remove(); }, 2900); }); }
    setTimeout(tick, 600 + Math.random() * 400); };
  setTimeout(tick, 200); }
function overDrain(g){ var pts = [], i; g.cols.forEach(function(c){ pts.push([c.x + c.w / 2, wetKind(c.code) && c.hml ? (c.hml[5] || 0) : 0]); });
  var a = null, b = null; for (var px = pts[0][0]; px <= pts[pts.length - 1][0]; px += 1){ var r = 0; for (i = 1; i < pts.length; i++) if (px <= pts[i][0]){ var t = (px - pts[i - 1][0]) / (pts[i][0] - pts[i - 1][0]); t = t * t * (3 - 2 * t); r = pts[i - 1][1] + (pts[i][1] - pts[i - 1][1]) * t; break; }
    if (r >= 1.75){ if (a == null) a = px; b = px; } } return a == null ? null : [a, b]; }
function bandTags(g, y0){ var W = g.W, placed = [], out = [], od = overDrain(g), items = (g.tags || []).map(function(it){ var t = T[it[0]]; if (t.fam !== 'rain' && t.fam !== 'flood') return null; var i0 = -1; g.cols.forEach(function(c3, q){ if (hourOf(c3.t) === it[1]) i0 = q; }); if (i0 < 0 || it[0] === 'heavy') return null;
      var span = Math.min(it[2] || 1, g.cols.length - i0), a2 = g.cols[i0], b2 = g.cols[i0 + span - 1], x0 = a2.x + 4, x1 = b2.x + b2.w - 4;
      if (it[0] === 'flash' && od){ x0 = od[0]; x1 = Math.max(od[1], od[0] + 6); }
      return { id:it[0], t:t, x0:x0, x1:x1, cx:(x0 + x1) / 2, meas:t.fam === 'flood' }; })
    .filter(Boolean).sort(function(a3, b3){ return b3.t.sev - a3.t.sev || a3.cx - b3.cx; });
  var LV = { wos:1, pud:1, minor:2, major:3 };
  items = items.filter(function(it){ return !it.meas || !items.some(function(o){ return o !== it && o.meas && (LV[o.id] || 0) > (LV[it.id] || 0) && o.x0 < it.x1 && it.x0 < o.x1; }); });
  items.forEach(function(it){ var nm = it.t.L, w = labW(nm), lx;
    var ok = [0, 14, -14, 28, -28, 48, -48].some(function(dx){ lx = Math.max(3, Math.min(W - 3 - w, it.cx - w / 2 + dx)); return !placed.some(function(p){ return lx < p.x + p.w + 8 && p.x < lx + w + 8; }); });
    if (ok && false){ placed.push({ x:lx, w:w }); out.push('<div class="tglb" style="left:' + lx.toFixed(1) + 'px;top:' + y0 + 'px;color:' + it.t.c + '">' + nm + '</div>'); } });   /* (no names -- user 2026-12-17: "remove the text for both ... rely on the visual"): the red water + red stretch say flash flood, the crisp bar says flooding */
  /* the track */
  var y = g.flip ? g.floorY - 1.5 : (g.floorY || (g.cols[0].cb || g.H - 8)) + 1.5, fl = items.filter(function(q){ return !q.meas; })[0], ms = items.filter(function(q){ return q.meas; }).sort(function(a3, b3){ return a3.x0 - b3.x0; });
  if (false && fl && ms.length && ms[0].x0 > fl.x1 + 2){   /* (no joining line: glows only -- user 2026-12-17) */ var gx0 = fl.x1, gx1 = ms[0].x0, gid = 'lk' + Math.random().toString(36).slice(2, 7);
    out.push('<svg class="tgrail" style="left:' + gx0 + 'px;top:' + (y - 2) + 'px;width:' + (gx1 - gx0) + 'px;height:5px"><defs><linearGradient id="' + gid + '"><stop offset="0" stop-color="' + fl.t.c + '"/><stop offset="1" stop-color="' + ms[0].t.c + '"/></linearGradient></defs><rect x="0" y="2" width="' + (gx1 - gx0) + '" height=".7" fill="url(#' + gid + ')" opacity=".55"/></svg>'); }
  items.slice().sort(function(a3, b3){ return b3.meas - a3.meas; }).forEach(function(it){ var c = it.t.c, x0 = it.x0, x1 = it.x1;
    /* (user 2026-12-17: "remove the hard bar and just have that flooding risk times glow in those areas at the bottom"): flooding is a glow on the
       floor across its hours, like the flash flood's, in its own color */
    out.push(false
      ? '<svg class="tgrail" style="left:' + x0 + 'px;top:' + (y - 2) + 'px;width:' + (x1 - x0) + 'px;height:5px;z-index:31"><rect x="0" y="1.5" width="' + (x1 - x0) + '" height="1.6" fill="' + c + '" style="filter:drop-shadow(0 0 1.5px ' + c + ')"/><rect x="0" y="0" width="1.4" height="4.6" fill="' + c + '"/><rect x="' + (x1 - x0 - 1.4) + '" y="0" width="1.4" height="4.6" fill="' + c + '"/></svg>'
      : '<svg class="tgrail" style="left:' + (x0 - 6) + 'px;top:' + (y - 4) + 'px;width:' + (x1 - x0 + 12) + 'px;height:9px;overflow:visible"><rect x="6" y="1.5" width="' + (x1 - x0) + '" height="6" rx="3" fill="' + c + '" opacity=".95" style="filter:blur(2.4px)"/><rect x="6" y="3.6" width="' + (x1 - x0) + '" height="1.6" rx=".8" fill="' + c + '" style="filter:blur(.5px)"/></svg>'); });
  return { html: out.join(''), n: items.length, h: placed.length ? 9 : 0 }; }
function rainBand(g, wrap, src){ var wet = g.cols.filter(function(c){ return wetKind(c.code) && c.hml && c.hml[5] > 0; }); if (!wet.length) return;
  src = src._clean || src; var over = wet.some(function(c){ return c.hml[5] >= 1.75; }); var W = g.W, H = g.H, AM = 10, BT = bandTags(g, H + AM), TB = g.newTxt ? 0 : AM + (BT.h ? BT.h + 2 : 0) + 1, WH = g.flip ? Math.max(14, g.H - g.floorY + 12) : g.newTxt ? 20 : 32, SOFT = 7;   /* (flipped: it may hang ~12 px past the strip's edge into the page -- user 2026-12-17 "it can be longer ... avoid hitting the moon line", which sits ~20 px below) */   /* (new column text: the water rests on the new last line, the amounts sit under it inside the strip -- user 2026-12-17 "move the flooding animation up to its new correct line") */   /* (32: the peak back where it sat before the floor moved up; SOFT: the water rounds down past the floor and fades) */
  var sw0 = src.naturalWidth || src.width, k = sw0 / W, dpr = Math.min(2, window.devicePixelRatio || 1);
  /* the text band's ground: the strip's own bottom row carried down, darkening */
  var bgc = document.createElement('canvas'); bgc.width = W * dpr; bgc.height = TB * dpr; bgc.style.cssText = 'position:absolute;left:0;top:' + H + 'px;width:' + W + 'px;height:' + TB + 'px;'; var bx = bgc.getContext('2d'); bx.scale(dpr, dpr);
  bx.drawImage(src, 0, (H - 5) * k, sw0, 1, 0, 0, W, TB); var sh = bx.createLinearGradient(0, 0, 0, TB); sh.addColorStop(0, 'rgba(0,0,0,0)'); sh.addColorStop(1, 'rgba(0,0,0,.35)'); bx.fillStyle = sh; bx.fillRect(0, 0, W, TB);
  /* the water, over the strip's bottom rows */
  var cv = document.createElement('canvas'); cv.width = W * dpr; cv.height = (WH + SOFT) * dpr; var FL = g.floorY || Math.max.apply(null, g.cols.map(function(c){ return c.cb || H; }));   /* (the water's floor at the bottom of the numbers, not the strip's edge -- user 2026-12-17: "it nudges too low") */
  cv.style.cssText = 'position:absolute;left:0;top:' + (g.flip ? FL - SOFT : FL - WH) + 'px;' + (g.flip ? 'transform:scaleY(-1);' : '') + 'width:' + W + 'px;height:' + (WH + SOFT) + 'px;pointer-events:none;z-index:28'; var x = cv.getContext('2d'); x.scale(dpr, dpr);
  var rMax = Math.max.apply(null, wet.map(function(c){ return c.hml[5]; })), top = 3, base = WH, sc = (base - top) / Math.sqrt(Math.max(g.rRef || 2.2, rMax * 1.05)), yOf = function(r){ return base - Math.sqrt(Math.max(0, r)) * sc; };
  /* (a SQUARE-ROOT scale: on a light-rain day a straight scale sized for flash floods was a flat line; the drains' 1.75"/hr still sits at its true place) */
  var first = g.cols.indexOf(wet[0]), last = g.cols.indexOf(wet[wet.length - 1]), pts = [];
  for (var i = Math.max(0, first - 1); i <= Math.min(g.cols.length - 1, last + 1); i++){ var c = g.cols[i], r = wetKind(c.code) && c.hml ? (c.hml[5] || 0) : 0; pts.push([c.x + c.w / 2, r]); }
  if (g.flip){ if (first > 0) pts[0][0] = g.cols[first].x; if (last < g.cols.length - 1) pts[pts.length - 1][0] = g.cols[last].x + g.cols[last].w; }   /* (the pool ends at the rainy hours' edges, not the next hours' centers) */
  var X0 = pts[0][0], X1 = pts[pts.length - 1][0];
  var rateAt = function(px){ if (px <= X0) return pts[0][1]; if (px >= X1) return pts[pts.length - 1][1]; for (var q = 1; q < pts.length; q++) if (px <= pts[q][0]){ var t = (px - pts[q - 1][0]) / (pts[q][0] - pts[q - 1][0]); t = t * t * (3 - 2 * t); return pts[q - 1][1] + (pts[q][1] - pts[q - 1][1]) * t; } return 0; };
  var col = function(r){ return r >= 1.75 ? [255, 71, 71] : r >= .3 ? [255, 148, 64] : [127, 182, 255]; }, gr = x.createLinearGradient(X0, 0, X1, 0);
  pts.forEach(function(p){ gr.addColorStop((p[0] - X0) / (X1 - X0), 'rgb(' + col(p[1]).join(',') + ')'); });
  var tint = x.createLinearGradient(X0, 0, X1, 0); pts.forEach(function(p){ var c2 = col(p[1]); tint.addColorStop((p[0] - X0) / (X1 - X0), 'rgba(' + c2.join(',') + ',.3)'); });
  var wat = x.createLinearGradient(0, top, 0, base); wat.addColorStop(0, 'rgba(0,0,0,0)'); wat.addColorStop(1, 'rgba(0,10,30,.16)');
  var watF = x.createLinearGradient(0, top, 0, base); watF.addColorStop(0, 'rgba(0,14,38,.34)'); watF.addColorStop(1, 'rgba(0,0,0,0)');   /* (flipped: deepest color toward the hanging edge) */
  var rings = [], drips = [], last2 = performance.now(), R = Math.random;
  var surf = function(px, now){ var r = rateAt(px), amp = Math.min(1.6, .25 + r * .6); return yOf(r) + Math.sin(px * .11 - now * .0026) * amp * .6 + Math.sin(px * .047 + now * .0017) * amp * .5; };
  function frame(now){ if (!document.body.contains(cv)) return; if (g.fps30 && now - (cv._lt || 0) < 32){ requestAnimationFrame(frame); return; } cv._lt = now; var dt = Math.min(.05, (now - last2) / 1000); last2 = now;
    x.clearRect(0, 0, W, WH + SOFT);
    /* (flipped: a swelling drop is a bulge of the water's own edge before it lets go) */
    var hang = g.flip ? drips.filter(function(q){ return q.t < .5; }) : [], surfB = function(px){ var y = surf(px, now); for (var hi = 0; hi < hang.length; hi++){ var q = hang[hi], dd = (px - q.x) / (1.4 + q.r); if (dd > -3 && dd < 3) y -= q.r * 2.6 * (q.t / .5) * Math.exp(-dd * dd); } return y; };
    /* THE POOL HAS A BOTTOM (user 2026-12-17: "add more detail to the bottom ... it looks uncomplete"): a shallow basin -- the floor a lit line on the
       wet street, the ends curving up into the surface; inside, slow caustic light near the floor; under it, the water's colors reflected on the street */
    var fy = base + 1.5, RC = 9;
    x.beginPath(); x.moveTo(X0, surfB(X0)); for (var px = X0 + 1; px <= X1; px += 1) x.lineTo(px, surfB(px)); x.quadraticCurveTo(X1, fy, X1 - RC, fy); x.lineTo(X0 + RC, fy); x.quadraticCurveTo(X0, fy, X0, surfB(X0)); x.closePath();
    x.save(); x.fillStyle = tint; x.fill(); x.fillStyle = g.flip ? watF : wat; x.fill(); x.clip();
    for (var cl = 0; cl < 3; cl++){ x.beginPath(); for (var q3 = X0; q3 <= X1; q3 += 3){ var yc = fy - 2.5 - cl * 2.8 + Math.sin(q3 * (.08 + cl * .03) + now * .0016 * (1 + cl * .5) + cl * 2) * 1.1 + Math.sin(q3 * .21 - now * .0023) * .5; q3 === X0 ? x.moveTo(q3, yc) : x.lineTo(q3, yc); }
      x.strokeStyle = 'rgba(225,240,255,' + (.16 - cl * .04).toFixed(2) + ')'; x.lineWidth = .7; x.stroke(); }
    /* OVER THE DRAINS, RED (user 2026-12-17: "remove the drain label text and line but still have the visual go red when it goes over that line"):
       whatever water stands above the drains' 1.75"/hr level is red, exactly where it crosses -- no line drawn, the color change is the line */
    var yd = yOf(1.75); if (rMax >= 1.75){ var rgd = x.createLinearGradient(0, yd + 2.5, 0, yd - 2.5); rgd.addColorStop(0, 'rgba(255,71,71,0)'); rgd.addColorStop(1, 'rgba(255,71,71,.46)'); x.fillStyle = rgd; x.fillRect(X0, 0, X1 - X0, yd + 2.5); }   /* (blended in over ~5 px, not a hard line) */
    for (var m = 0; m < 3; m++){ var sx = ((now * (.02 + .007 * m)) + m * 190) % (X1 - X0 + 120) + X0 - 60, lg = x.createLinearGradient(sx, 0, sx + 60, 0); lg.addColorStop(0, 'rgba(235,242,255,0)'); lg.addColorStop(.5, 'rgba(235,242,255,.08)'); lg.addColorStop(1, 'rgba(235,242,255,0)'); x.fillStyle = lg; x.fillRect(sx, 0, 60, WH + SOFT); } x.restore();
    var sp = function(dy){ dy = dy || 0; x.beginPath(); for (var q = X0; q <= X1; q += 1) q === X0 ? x.moveTo(q, surfB(q) + dy) : x.lineTo(q, surfB(q) + dy); };
    x.save(); x.strokeStyle = gr; x.lineCap = 'round'; x.globalAlpha = .45; x.lineWidth = 5; x.filter = 'blur(2.5px)'; sp(); x.stroke(); x.filter = 'none'; x.globalAlpha = 1; x.lineWidth = g.flip ? 1.1 : 1.5; sp(); x.stroke();
    if (g.flip){ x.strokeStyle = 'rgba(240,248,255,.38)'; x.lineWidth = .6; sp(.8); x.stroke();   /* (the rim: surface tension catching the light, just inside the edge) */
      for (var gi = 0; gi < 4; gi++){ var gx = X0 + ((now * .011 * (1 + gi * .3) + gi * .29 * (X1 - X0)) % (X1 - X0)); if (rateAt(gx) < .05) continue; var gy = surfB(gx) + .4, rg2 = x.createRadialGradient(gx, gy, 0, gx, gy, 2.2); rg2.addColorStop(0, 'rgba(255,255,255,.85)'); rg2.addColorStop(1, 'rgba(255,255,255,0)'); x.fillStyle = rg2; x.fillRect(gx - 2.5, gy - 2.5, 5, 5); } }   /* (glints sliding along it) */
    x.restore();
    if (rMax >= 1.75){ x.save(); x.beginPath(); x.rect(X0 - 4, -4, X1 - X0 + 8, yd + 4); x.clip(); x.strokeStyle = 'rgb(255,71,71)'; x.lineCap = 'round'; x.globalAlpha = .5; x.lineWidth = 5; x.filter = 'blur(2.5px)'; sp(); x.stroke(); x.filter = 'none'; x.globalAlpha = 1; x.lineWidth = 1.5; sp(); x.stroke(); x.restore(); }
    /* the strip's rain lands on it: rings where drops hit, more the harder it rains */
    if (!g.flip) wet.forEach(function(c2){ var n = (6 + c2.hml[5] * 30) * dt * c2.w / 48; while (n > 0){ if (R() < n) rings.push({ x: c2.x + R() * c2.w, t: 0 }); n -= 1; } });
    for (var j = rings.length - 1; j >= 0; j--){ var rg = rings[j]; rg.t += dt; if (rg.t > .6){ rings.splice(j, 1); continue; } var yy = surf(rg.x, now); x.strokeStyle = 'rgba(225,240,255,' + (.6 * (1 - rg.t / .6)).toFixed(2) + ')'; x.lineWidth = .6; x.beginPath(); x.ellipse(rg.x, yy + .5, 1 + rg.t * 7, .4 + rg.t * 1.6, 0, 0, 6.283); x.stroke(); }
    /* DRIPS (flipped only): beads swell on the hanging edge, more and faster the harder it rains (most where it tops the drains), let go and fall */
    if (g.flip){ for (var dn = 0; dn < 2; dn++){ var dx2 = X0 + R() * (X1 - X0), rr3 = rateAt(dx2); if (rr3 > .03 && R() < dt * (1.2 + rr3 * 5)) drips.push({ x: dx2, t: 0, y: 0, v: 0, r: Math.min(1.6, .8 + rr3 * .4), red: rr3 >= 1.75 }); }
      for (var di = drips.length - 1; di >= 0; di--){ var D2 = drips[di], sy2 = surf(D2.x, now); D2.t += dt;
        if (D2.t < .5){ var gw2 = D2.t / .5; D2.y = sy2 - D2.r * 2.2 * gw2; }   /* (swelling, still hanging on) */
        else { D2.v += 160 * dt; D2.y -= D2.v * dt; if (D2.y < -4){ drips.splice(di, 1); continue; } }
        var dc = D2.red ? '255,120,110' : '190,220,255', fall = D2.t >= .5;
        if (!fall){ if (D2.t > .3){ x.fillStyle = 'rgba(255,255,255,.5)'; x.fillRect(D2.x - .3, D2.y + D2.r * .6, .6, .6); } }   /* (the bulge is the edge itself; just its highlight) */
        else { x.fillStyle = 'rgba(' + dc + ',.7)'; x.beginPath(); x.ellipse(D2.x, D2.y, D2.r * .75, D2.r * (1 + Math.min(1.2, D2.v / 120)), 0, 0, 6.283); x.fill(); x.fillStyle = 'rgba(255,255,255,.55)'; x.fillRect(D2.x - .25, D2.y - .2, .5, .5); } } }
    /* the floor: a soft lit line in the water's colors, brighter at its core; the reflection just under it */
    x.save(); x.strokeStyle = gr; x.lineCap = 'round'; x.globalAlpha = .4; x.lineWidth = 3; x.filter = 'blur(1.6px)'; x.beginPath(); x.moveTo(X0 + RC * .6, fy); x.lineTo(X1 - RC * .6, fy); x.stroke();
    x.filter = 'none'; x.globalAlpha = .55; x.lineWidth = .8; x.strokeStyle = 'rgba(225,238,255,1)'; x.beginPath(); x.moveTo(X0 + RC, fy); x.lineTo(X1 - RC, fy); x.stroke();
    x.globalAlpha = .22; x.fillStyle = tint; x.filter = 'blur(1.5px)'; x.fillRect(X0 + RC, fy + 1, X1 - X0 - 2 * RC, 4); x.restore();
    x.save(); x.globalCompositeOperation = 'destination-in'; x.fillStyle = fade; x.fillRect(0, 0, W, WH + SOFT); x.restore();
    requestAnimationFrame(frame); }
  var fade = x.createLinearGradient(0, 0, 0, WH + SOFT); fade.addColorStop(0, '#000'); fade.addColorStop((WH + 2.5) / (WH + SOFT), '#000'); fade.addColorStop(1, 'rgba(0,0,0,0)');
  wrap.style.height = (H + TB) + 'px'; if (TB) wrap.appendChild(bgc); if (g.flip){ wrap.style.overflow = 'visible'; wrap.style.zIndex = '2'; } wrap.appendChild(cv); requestAnimationFrame(frame);
  /* each wet hour's amount, under its own column, in the scale's color -- flipped: inside the water where it's deep enough (12 px), else on one level row
     just under the deepest of the shallow hours (it zigzagged) */
  var allIn = pts.every(function(p){ return p[1] <= 0 || Math.sqrt(p[1]) * sc >= 12; }), shallow = allIn ? 0 : Math.max.apply(null, pts.map(function(p){ return Math.sqrt(p[1]) * sc; }));   /* (all inside, or all on the row under it -- never mixed) */
  pts.forEach(function(p){ if (p[1] <= 0) return; var c3 = col(p[1]), v = (p[1] < 1 ? p[1].toFixed(2).replace(/^0/, '') : p[1].toFixed(2)) + '"';
    var ex = p[1] >= 1.75 ? ' <span class="vv" style="color:#ff9a9a">' + (p[1] / 1.75).toFixed(1) + '\u00d7</span>' : '';   /* (the drain excess, inline) */
    wrap.insertAdjacentHTML('beforeend', '<div class="tglb" style="left:' + (p[0] - 24) + 'px;width:48px;text-align:center;top:' + (g.flip ? (allIn ? FL + 3 : FL + shallow + 3) : g.newTxt ? g.amtY : H + 2) + 'px;font-size:8px;color:rgb(' + c3.map(function(v2){ return Math.round(v2 + (255 - v2) * .45); }).join(',') + ')">' + v + ex + '</div>');
  });
  /* THE DAY'S TOTAL at the pool's end, where the RAIN dial's number went (user 2026-12-18, the dials review) */
  if (DIALS !== 'A' && g.flip){ var tot = wet.reduce(function(a4, c4){ return a4 + c4.hml[5]; }, 0), tv = (tot < 1 ? tot.toFixed(2).replace(/^0/, '') : tot.toFixed(2)) + '"', pk = wet.reduce(function(a4, c4){ return c4.hml[5] > a4.hml[5] ? c4 : a4; }), dep = Math.sqrt(pk.hml[5]) * sc;
    /* (hung under the pool's deepest drip: the day's sum of what drips) */
    wrap.insertAdjacentHTML('beforeend', '<div class="tglb" style="left:' + (pk.x + pk.w / 2 - 40).toFixed(1) + 'px;width:80px;text-align:center;top:' + (FL + dep + 7).toFixed(1) + 'px;font-size:8px;color:#bcd9ff">' + tv + ' <span class="vv" style="color:rgba(200,222,255,.7);font-size:6.8px">TODAY</span></div>'); }
  wrap.insertAdjacentHTML('beforeend', BT.html); }