/* bvFlock -- a murmuration, a peregrine and a contrail jet on ONE canvas (2026-10-04, user: "do we now have better
   abilities at doing the bird flock on blue sky moments? ... it was really buggy and struggled to load properly"; then
   "lets bring back the plane/contrail too for it to react to, it used to flee from the plane"; then "do 1 2 3": the
   real wind aloft, real contrail persistence, the flock's day; then "the falcon would come from above ... try something
   that resembles the peregrine falcon / dont let the birds go below the hero, if you want them to disappear have them
   go behind the moon that will always be on top of this hero on the right").
   The old clear-sky flock and jet (removed 08-08, c3d8cea6) were SVG moved by CSS animations: every hero rebuild or DOM
   move restarted them, boot jank started them late, the browser repainted every bird every frame, and the contrail's
   turbulence filter re-rendered per frame. Here everything is drawn from our own clock, so nothing outside can restart
   it, and the cost is a handful of strokes per frame.
   THE FLOCK is simulated, not keyframed: 3-D boids (separation / alignment / cohesion over a spatial grid, neighbour
   count capped the way starlings watch ~7), a slowly roaming roost point that keeps them one body, an orthographic
   camera so a flock turning edge-on thins to a sliver. On top of that:
     - STARTLE that spreads bird to bird (the agitation waves of real murmurations): a bird near the falcon or the jet
       is startled, its neighbours catch it a beat later, so a dark ripple runs through the flock;
     - BANKING shows: a bird turning hard presents its wings, drawn darker -- the turn waves read as dark bands;
     - FLAP AND GLIDE: each bird alternates beats and glides, startled birds beat hard.
   THE MOON (o.moon = { x, y, r }, the hero's moon disc, drawn ABOVE this canvas) is the roost: every bird that leaves
   the sky flies into it and vanishes behind it, every bird that arrives comes out from behind it. Nothing appears or
   disappears at the edges, nothing ever goes below the floor (o.floor, a share of H: the planet bars). The flock
   otherwise keeps off the disc, so it does not hide there by accident.
   THE DAY (set({ sun: { alt, eve, month } }), plan in bvFlock.dayPlan): a loose daytime flock; through the afternoon
   groups come out of the moon and it swells to the full murmuration in the last hour of sun; around sunset it streams
   back into the moon a group at a time and the last are in by the time the hero turns to night; at sunrise it bursts
   out of the moon. Starlings murmurate most in autumn and winter: the month scales the peak.
   THE PEREGRINE stoops: it enters from above, dives at the flock with its wings tucked (a teardrop), punches through,
   then pulls out, opens its long pointed wings, circles a loop or two in flap-and-glide, banked into the turn, and
   leaves off the nearer side.
   THE JET (the old _heroPlane's airliner, its exact paths) crosses every ~30-50 s on a gentle climb, aimed near the
   flock's height; its path runs well past both edges so its trail does too. The contrail follows the air at cruise
   height: none when the air is too warm, a short-lived pair of lines in dry air, a long spreading trail in
   ice-supersaturated air; it drifts with the real wind aloft. The haze is soft puffs on a quarter-resolution canvas
   scaled up (a free blur, lumpy, no seams). The flock DODGES the jet (the old 14 % dodge), birds near it scatter.
   Usage:  var f = bvFlock(canvas, { W, H, n, seed, fps, falcon, showFalcon, size, band, floor, moon, jet, wind, trail,
                                     spread, contrail, sun });
           f.set({...}); f.stats(); f.jetNow(); f.falconNow(); f.destroy();     bvFlock.dayPlan(alt, eve, month)
           bvFlock.contrail(tC, rhIce) -> { forms, life, spread, kind }
   Lab: _cloudlab/clear_sky_lab.html (the master copy -- edit there, then copy here). LIVE from 2026-10-05: the controller
   at the end of this file (window._bvFlockSync), called by _updateHeroWx, runs it over the clear-day hero. */
(function(){
  function rng(seed){ var s = seed >>> 0 || 1; return function(){ s = (s * 1664525 + 1013904223) >>> 0; return s / 4294967296; }; }
  function ramp(a, a0, a1){ return a <= a0 ? 0 : a >= a1 ? 1 : (a - a0) / (a1 - a0); }
  function wrap(a){ while (a > Math.PI) a -= 6.283185; while (a < -Math.PI) a += 6.283185; return a; }

  /* the airliner from below, pointing +x, in the old _heroPlane's units (about 9.7 long) */
  var JET = [
    ['M0.9 -0.45 L-1.65 -4.25 Q-1.9 -4.62 -2.25 -4.42 L-2.62 -4.1 L-0.78 -0.42 Z', '#3b4860'],
    ['M0.9 0.45 L-1.65 4.25 Q-1.9 4.62 -2.25 4.42 L-2.62 4.1 L-0.78 0.42 Z', '#36425a'],
    ['M-3.1 -0.38 L-4.1 -1.78 Q-4.25 -1.98 -4.45 -1.86 L-4.62 -1.7 L-4.0 -0.32 Z', '#38455e'],
    ['M-3.1 0.38 L-4.1 1.78 Q-4.25 1.98 -4.45 1.86 L-4.62 1.7 L-4.0 0.32 Z', '#333f57'],
    ['M-3.35 -0.04 L-4.68 -0.72 Q-4.88 -0.8 -4.92 -0.58 L-3.92 0.06 Z', '#4d5c78'],
    ['M4.8 0 Q4.62 -0.4 3.5 -0.47 L-3.0 -0.5 L-4.55 -0.24 Q-4.85 0 -4.55 0.24 L-3.0 0.5 L3.5 0.47 Q4.62 0.4 4.8 0 Z', 'FUSE'],
    ['M4.8 0 Q4.7 -0.28 4.15 -0.4 Q4.45 -0.12 4.5 0 Q4.45 0.12 4.15 0.4 Q4.7 0.28 4.8 0 Z', '#242e44'],
    ['M0.77 -2.16 L1.53 -2.16 A0.27 0.27 0 0 1 1.53 -1.62 L0.77 -1.62 A0.27 0.27 0 0 1 0.77 -2.16 Z', '#2c374e'],
    ['M0.77 1.62 L1.53 1.62 A0.27 0.27 0 0 1 1.53 2.16 L0.77 2.16 A0.27 0.27 0 0 1 0.77 1.62 Z', '#28324a']
  ], JETP = null;
  var ENG = 1.89;   /* the nacelles' offset from the centreline: the contrails come from here */

  /* THE FLOCK'S DAY. frac = share of the peak flock in the sky; mode: 'day' | 'murmur' | 'roost' | 'emerge' | 'none'.
     alt = sun altitude (deg), eve = past solar noon, month 1-12. */
  /* THE LIGHT ON THE BIRDS. The view faces WEST: x = north, y = down, z = toward the viewer (east). So the evening sun stands in front of us and the
     birds are back-lit, a wing catching it only as it banks; in the morning it is behind us and lights the side we see. a = the sun's height. */
  function birdLight(alt, eve, month, lat, cover){
    var r = Math.PI / 180, dc = -23.44 * Math.cos(r * 360 / 365 * ((month || 6) * 30.4 - 5)) * r, la = (lat == null ? 40.7 : lat) * r, a = alt * r;
    var ca = Math.max(-1, Math.min(1, (Math.sin(dc) - Math.sin(a) * Math.sin(la)) / (Math.cos(a) * Math.cos(la) || 1))), sa = Math.sqrt(1 - ca * ca);   /* azimuth from north */
    var ST0 = [[-1, [255, 138, 84]], [2, [255, 168, 98]], [6, [255, 206, 132]], [14, [255, 234, 190]], [30, [255, 250, 238]]], c = ST0[4][1];
    for (var i = 0; i < 4; i++) if (alt < ST0[i + 1][0]){ var f = Math.max(0, (alt - ST0[i][0]) / (ST0[i + 1][0] - ST0[i][0])); c = ST0[i][1].map(function(v, k){ return Math.round(v + (ST0[i + 1][1][k] - v) * f); }); break; }
    var k = ramp(alt, -2.5, 1) * (1 - 0.45 * ramp(alt, 10, 35)) * (cover === 'overcast' ? 0.1 : cover === 'partly' ? 0.75 : 1);
    return { d: [Math.cos(a) * ca, -Math.sin(a), (eve ? -1 : 1) * Math.cos(a) * sa], c: c, k: k };
  }
  window.bvBirdLight = birdLight;
  function season(month){ return [1, 1, 0.85, 0.6, 0.4, 0.4, 0.4, 0.4, 0.75, 1, 1, 1][((month || 10) - 1) % 12]; }
  function dayPlan(alt, eve, month){
    var se = season(month), DAY = 0.3;
    if (eve){
      if (alt > 15) return { frac: DAY * se, mode: 'day', season: se };
      if (alt > 4)  return { frac: (DAY + (1 - DAY) * (1 - (alt - 4) / 11)) * se, mode: 'murmur', season: se };   /* gathering */
      if (alt > 2) return { frac: se, mode: 'murmur', season: se };                                            /* the peak */
      if (alt > -0.3) return { frac: se * (alt + 0.3) / 2.3, mode: 'roost', season: se };   /* home in groups; the last are in by -0.8, where the hero turns to night */
      return { frac: 0, mode: 'none', season: se };
    }
    if (alt < -0.8) return { frac: 0, mode: 'none', season: se };
    if (alt < 4) return { frac: DAY * se * 1.6 * ramp(alt, -0.8, 1.5), mode: 'emerge', season: se };          /* the dawn burst */
    if (alt < 12) return { frac: DAY * se * (1.6 - 0.6 * (alt - 4) / 8), mode: 'day', season: se };           /* some go off to feed */
    return { frac: DAY * se, mode: 'day', season: se };
  }
  /* THE CONTRAIL from the air at cruise height. Schmidt-Appleman, simplified for ~250 hPa: an engine trail forms only
     when the air is colder than about -40 C. It PERSISTS and spreads only where the air is supersaturated with
     respect to ice (RH over ice >= 100 %); in drier air it sublimates within seconds. The lifetimes are a display
     scale, not physics: the panel is ~10 s of flight across. */
  function contrail(tC, rhIce){
    if (tC == null || rhIce == null) return { forms: true, life: 24, spread: 1, kind: 'no data' };
    if (tC > -40) return { forms: false, life: 0, spread: 0, kind: 'none (air too warm at cruise height)' };
    /* every trail that forms spans the whole panel before it fades (user 2026-10-04: "i enjoyed the contrails that went
       across the full screen more ... they can be thinner"): the air sets how thin and how long it stays, not whether
       it reaches across. A crossing is ~10 s, so 14 s is the floor. */
    if (rhIce >= 100) return { forms: true, life: 45, spread: 1.1, kind: 'persistent, spreading' };
    if (rhIce >= 70) { var f = (rhIce - 70) / 30; return { forms: true, life: 14 + f * 20, spread: 0.5 + f * 0.5, kind: 'lingering' }; }
    return { forms: true, life: 14, spread: 0.35, kind: 'thin, fading once across' };
  }

  window.bvFlock = function(cv, o){
    o = Object.assign({ W: 1180, H: 620, n: 600, seed: 7, fps: 30, falcon: true, showFalcon: true, size: 1, band: [0.10, 0.55], floor: 0.78,
                        moon: null, jet: true, wind: 12, trail: 24, spread: 1, contrail: true, jetFirst: 5, sun: null }, o || {});
    if (!JETP && window.Path2D) JETP = JET.map(function(p){ return [new Path2D(p[0]), p[1]]; });
    var ctx = cv.getContext('2d'), R = rng(o.seed), dpr = Math.min(2, window.devicePixelRatio || 1);
    var fc = document.createElement('canvas'), fx2 = fc.getContext('2d'), FQ = 0.25;   /* the contrail haze, quarter res */
    var N = 0, MAX = 3000;
    var px = new Float32Array(MAX), py = new Float32Array(MAX), pz = new Float32Array(MAX);
    var vx = new Float32Array(MAX), vy = new Float32Array(MAX), vz = new Float32Array(MAX);
    var ph = new Float32Array(MAX), fr = new Float32Array(MAX), gt = new Float32Array(MAX), gl = new Uint8Array(MAX);
    var hd = new Float32Array(MAX), bk = new Float32Array(MAX), sk = new Float32Array(MAX), sk2 = new Float32Array(MAX);
    var role = new Uint8Array(MAX);                     /* 0 in the flock, 2 going home (into the moon) */
    var uk = new Float32Array(MAX), lt = new Float32Array(MAX);   /* the form: each bird's rank along a ribbon (0 = head) and its side offset */
    var kr = new Float32Array(MAX), ka = new Float32Array(MAX), uh = new Float32Array(MAX), ph2 = new Float32Array(MAX);   /* its fixed slot in the ball (radius, angle) and phases, worked out once */
    /* THE FLIGHT MODEL: each bird's up vector (which way its back points: its bank), the steering it is acting on (its reaction lags),
       its effort and how far its wings are beating, and its own cruising speed */
    var ux3 = new Float32Array(MAX), uy3 = new Float32Array(MAX), uz3 = new Float32Array(MAX), dax = new Float32Array(MAX), day = new Float32Array(MAX), daz = new Float32Array(MAX);
    var ef = new Float32Array(MAX), am = new Float32Array(MAX), cr = new Float32Array(MAX), far = new Float32Array(MAX), ek = new Uint8Array(MAX), exx = new Float32Array(MAX), exy = new Float32Array(MAX);
    var sxA = new Float32Array(MAX), syA = new Float32Array(MAX), skA = new Float32Array(MAX);   /* where each bird is on the panel, and its scale */
    var ALL = [px, py, pz, vx, vy, vz, ph, fr, gt, gl, hd, bk, sk, role, uk, lt, kr, ka, uh, ph2, ux3, uy3, uz3, dax, day, daz, ef, am, cr, far, ek, exx, exy, sxA, syA, skA];
    var W, H, S, ZD, RN, RS, VMIN, VMAX;
    var t = 0, dodge = 0, rome = { dil: 0, wave: 6, pulses: 0, pt: 0, side: 1 };   /* the Rome escape patterns' clocks */
    var hawk = { on: false, x: 0, y: 0, vx: 0, vy: 0, next: 9, phase: 0, w: 0.1, pt: 0, roll: 0, flap: 1, fph: 0, gt: 0, gliding: true, dir: 1, loops: 1 };   /* phase 0 stoop, 1 pull-out, 2 circling, 3 leaving */
    var plan = { frac: 1, mode: 'murmur' }, pop = { arrive: 0, leave: 0 };
    var jet = { on: false, t0: 0, dur: 10, x0: 0, y0: 0, x1: 0, y1: 0, ux: 1, uy: 0, x: 0, y: 0, next: o.jetFirst, lastS: -1 };
    var TR = { x: [], y: [], t: [], ux: 1, uy: 0 };      /* contrail samples: where the engines were, and when */
    var st = { sim: 0, draw: 0, fps: 0, frames: 0, steps: 0 };

    function dims(w, h){
      W = w; H = h; S = Math.max(0.45, Math.min(1, W / 1180));      /* phone ~ .45: distances and speeds shrink with the panel */
      ZD = (o.moon ? 110 : 270) * S; RN = 30 * S; RS = 15 * S; VMIN = 60 * S; VMAX = 125 * S;
      cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
      cv.style.width = W + 'px'; cv.style.height = H + 'px';
      fc.width = Math.max(1, Math.round(W * FQ)); fc.height = Math.max(1, Math.round(H * FQ));
    }
    function target(){ return act === 1 || act === 2 ? 0 : Math.round(o.n * plan.frac); }
    function floorY(){ return H * o.floor; }
    /* where birds go home to and come out of: the moon, or (no moon given) just past the top right corner */
    function home(){ var m = o.moon; return m ? { x: m.x, y: m.y, r: m.r } : { x: W + 60, y: -60, r: 50 }; }
    /* ======== THE BODY IN FLIGHT ========
       GUIDES: points that fly like a bird -- one speed, limited turns -- over the whole sky and through its depth. The flock keeps its places round the
         first; the second carries half of it away in a split; two more lead small parties.
       EQUAL-RADIUS TURNS (Attanasi et al. 2015): every bird flies the same curve side by side, so the body does NOT swing round with its heading. A flock
         crossing broadside comes out of the turn flying lengthwise, then slowly spreads broad again. That is why murmurations keep changing shape.
       TURNS START AT A TIP (same paper) and cross the flock at ~3x flying speed (Attanasi 2014): a bird answers the guide as it was d / CW ago.
       THE SHEET: thin, broad and long (~1 : 2.5 : 5), level when cruising, tipping into the turn; edge-on to us it goes dark (blackening, the commonest pattern
         in the Rome films, Storms et al. 2019). Slow waves run through it, so its outline never holds still.
       DEPTH: the sky is ~500 px deep. Nearer = higher, larger, darker; farther = lower, smaller, paler (PX). */
    var ZK = 0.53, PF = 900;
    function PX(i){ var k = PF * S / (PF * S - Math.max(-520 * S, Math.min(400 * S, pz[i]))), f0 = H * o.floor; skA[i] = k; sxA[i] = W / 2 + (px[i] - W / 2) * k; syA[i] = f0 + (py[i] - ZK * pz[i] - f0) * k; }
    var CW = 330, HN = 120, BDY = { on: false, al: 0, be: 0, ep: 0, e: 1, et: 1, spw: 0, sp: 0, spT: 0, c0: 0.1, ra: 26, rb: 66, rc: 130, mo: 1, ot: 0, side: 1 }, GD = [], TG = new Float64Array(6);
    function newGuide(x, y, z, h){ var g = { x: x, y: y, z: z, h: h, p: 0, om: 0, v: 104 * S, wx: 0, wy: 0, wz: 0, wt: 0, q: new Float32Array(HN * 6), hh: 0, ht: 0 }; for (var k = 0; k < HN; k++){ g.q[k * 6] = x; g.q[k * 6 + 1] = y; g.q[k * 6 + 2] = z; } return g; }
    function waypoint(g, kind){
      var f0 = H * o.floor, long = FORM.motion === 'sweep' && kind < 2, half = g.x > W / 2 ? 0 : 1; if (R() < 0.25) half = 1 - half;
      g.wz = (-130 + 270 * R()) * S;   /* mostly near: far off it is small and pale, and the show is a dense dark mass */ if (long) g.wz *= 0.45;
      g.wx = W * (half ? 0.56 + 0.32 * R() : 0.12 + 0.32 * R()); if (long) g.wx = half ? W * 0.92 : W * 0.08;
      var low = f0 - (kind > 1 ? 70 : 140) * S, sy = kind > 1 ? 0.05 * H + (low - 0.05 * H) * R() : 0.28 * H + (low - 0.28 * H) * Math.pow(R(), 0.75); g.wy = sy + ZK * g.wz; g.wt = long ? 9 : 4 + R() * 3.5; }
    function guideStep(g, dt, kind){
      var dx = g.wx - g.x, dy = g.wy - g.y, dz = g.wz - g.z, d = Math.hypot(dx, dz); g.wt -= dt;
      if (kind !== 1 || BDY.sp === 1){ if (g.wt < 0 || Math.hypot(dx, dy, dz) < 110 * S){ waypoint(g, kind); } }
      var lim = kind > 1 ? 1.15 : 0.95, w = Math.max(-lim, Math.min(lim, wrap(Math.atan2(dz, dx) - g.h) * 1.5)); g.om += (w - g.om) * Math.min(1, dt * 2); g.h = wrap(g.h + g.om * dt);
      var pm = W < 600 ? 0.8 : 0.5, ph = Math.max(-pm, Math.min(pm, dy / Math.max(d, 130 * S))), f0 = H * o.floor, scy = g.y - ZK * g.z; if (scy < 0.1 * H) ph = Math.max(ph, Math.min(0.5, (0.1 * H - scy) / (70 * S)));   /* over the top: it curves back down */
      var room = f0 - (kind > 1 ? 45 : 95) * S - (g.y - ZK * g.z);   /* height left over the hourly line */
      if (room < 90 * S) ph = Math.min(ph, -0.35 + room / (90 * S) * 0.5);
      /* a level course toward us climbs the panel and away from us sinks on it: near the line it bears up for that too */
      g.p += (ph - g.p) * Math.min(1, dt * 1.3); var v = 104 * S * (1 + 0.14 * Math.sin(g.p)) * (kind === 1 && BDY.sp === 2 ? 1.16 : 1); g.v += (v - g.v) * Math.min(1, dt);
      var cp = Math.cos(g.p), vx1 = Math.cos(g.h) * cp * g.v, vy1 = Math.sin(g.p) * g.v, vz1 = Math.sin(g.h) * cp * g.v; g.x += vx1 * dt; g.y += vy1 * dt; g.z += vz1 * dt;
      g.ht += dt; while (g.ht >= 1 / 30){ g.ht -= 1 / 30; g.hh = (g.hh + 1) % HN; var b = g.hh * 6; g.q[b] = g.x; g.q[b + 1] = g.y; g.q[b + 2] = g.z; g.q[b + 3] = vx1; g.q[b + 4] = vy1; g.q[b + 5] = vz1; } }
    function splitNow(){ if (BDY.sp || N < 60 || !GD.length) return; var a = GD[0], b = GD[1]; ['x', 'y', 'z', 'h', 'p', 'om', 'v', 'hh', 'ht'].forEach(function(k){ b[k] = a[k]; }); b.q.set(a.q); BDY.sp = 1; BDY.spT = 8 + R() * 5; BDY.c0 = (R() - 0.5) * 0.5;
      waypoint(a, 0); waypoint(b, 1); b.wx = W - a.wx; b.wz = -a.wz * 0.8; b.wy = Math.min(b.wy, H * o.floor - 140 * S + ZK * b.wz); }
    function bodyStep(dt){
      if (!GD.length){ var y0 = H * 0.42; GD = [newGuide(W * 0.4, y0, 0, 0.2), newGuide(W * 0.4, y0, 0, 0.2), newGuide(W * 0.75, H * 0.25, -60 * S, 2.5), newGuide(W * 0.2, H * 0.3, 60 * S, -0.4)]; BDY.al = 1.4; }
      for (var k = 0; k < 4; k++) if (k !== 1 || BDY.sp) guideStep(GD[k], dt, k);
      var B = BDY, g = GD[0], m = FORM.motion;
      /* the split and its mending: the second half turns back onto the first, catches up, and the two run together */
      if (B.sp === 1){ B.spT -= dt; B.spw += (1 - B.spw) * Math.min(1, dt * 2.5); if (B.spT < 0) B.sp = 2; }
      else if (B.sp === 2){ var h = GD[1]; h.wx = g.x + Math.cos(g.h) * 150 * S; h.wy = g.y; h.wz = g.z + Math.sin(g.h) * 150 * S; var gd = Math.hypot(h.x - g.x, h.y - g.y, h.z - g.z);
        if (gd < 210 * S && Math.abs(wrap(h.h - g.h)) < 0.9){ B.spw -= dt * 0.3; if (B.spw <= 0){ B.spw = 0; B.sp = 0; } } else if ((B.spT -= dt) < -14) B.spw = Math.max(0, B.spw - dt * 0.2) || (B.sp = 0); }
      if (m === 'cordon' && !B.sp && m !== B.did){ B.did = m; splitNow(); } if (m !== 'cordon') B.did = '';
      /* which way it lies: fixed in the sky through a turn, easing back to broadside afterwards */
      var want = g.h + Math.PI / 2, off = wrap(want - B.al); if (off > Math.PI / 2) off -= Math.PI; if (off < -Math.PI / 2) off += Math.PI; if (m === 'sweep'){ off = wrap(g.h - B.al); if (off > Math.PI / 2) off -= Math.PI; if (off < -Math.PI / 2) off += Math.PI; }
      B.al = wrap(B.al + Math.max(-0.17, Math.min(0.17, off * 0.5)) * dt);
      B.be += ((0.75 * g.om * (Math.cos(g.h - B.al) >= 0 ? 1 : -1) + 0.4 * Math.sin(t * 0.21 + 1) + 0.18 * Math.sin(t * 0.47)) - B.be) * Math.min(1, dt * 1.2);
      /* the motions are now how the body is built: column = stood on end; blob = round and restless; sweep = long, flying lengthwise; roam and cordon = the sheet */
      var A = m === 'clip' ? [24, 44, 178, 1.15, 1.05] : m === 'blob' ? [36, 70, 92, 1.5, 0.25] : m === 'sweep' ? [20, 46, 215, 1.0, 0.1] : [26, 66, 134, 1.0, 0.16], e1 = Math.min(1, dt * 0.35);
      B.ra += (A[0] - B.ra) * e1; B.rb += (A[1] - B.rb) * e1; B.rc += (A[2] - B.rc) * e1; B.mo += (A[3] - B.mo) * e1; B.ep += (A[4] * (0.75 + 0.25 * Math.sin(t * 0.3)) - B.ep) * e1;
      if (Math.abs(g.om) < 0.15 && (B.ot -= dt) < 0){ B.et = R() < 0.5 ? -1 : 1; B.ot = 3; } B.e += (B.et - B.e) * Math.min(1, dt * 1.2);   /* which tip leads the next turn */
      var kw = m === 'blob' ? 0.5 : m === 'cordon' ? 0.8 : 1.7; kw *= Math.sin(t * 0.17 + 0.6) * 0.75 + Math.sin(t * 0.39) * 0.4; B.k = (B.k || 0) + (kw - (B.k || 0)) * Math.min(1, dt * 0.8);
      var nm = Math.max(40, N * (1 - FORM.sat)), L = 0.74 * Math.cbrt(nm / 430) * (0.9 + 0.22 * (FORM.loose - 1)) * (1 - 0.14 * (hawk.al || 0)) * (1 + 0.3 * Math.min(1, rome.dil / 15)); B.L = L;
      var ca = Math.cos(B.al), sa = Math.sin(B.al), ce = Math.cos(B.ep), se = Math.sin(B.ep), cb = Math.cos(B.be), sb = Math.sin(B.be);
      var l = [ca * ce, -se, sa * ce], wd = [-sa, 0, ca], th = [l[1] * wd[2] - l[2] * wd[1], l[2] * wd[0] - l[0] * wd[2], l[0] * wd[1] - l[1] * wd[0]];
      B.l = l; B.w = [wd[0] * cb + th[0] * sb, wd[1] * cb + th[1] * sb, wd[2] * cb + th[2] * sb]; B.t = [th[0] * cb - wd[0] * sb, th[1] * cb - wd[1] * sb, th[2] * cb - wd[2] * sb]; }
    function at(g, d, w){ var f = Math.min(HN - 2, Math.max(0, d * 30)), k = f | 0, u = f - k, a = ((g.hh - k + HN) % HN) * 6, b = ((g.hh - k - 1 + HN) % HN) * 6, q = g.q, dd = d; for (var j = 0; j < 3; j++){ var v = q[a + 3 + j] + (q[b + 3 + j] - q[a + 3 + j]) * u; TG[j] += (q[a + j] + (q[b + j] - q[a + j]) * u + v * dd) * w; TG[3 + j] += v * w; } }
    /* bird i: TG = where its place is now, and how that place is moving */
    function bodyTarget(i, sat){
      TG[0] = TG[1] = TG[2] = TG[3] = TG[4] = TG[5] = 0; var B = BDY;
      if (sat){ var r = 50 * S * Math.cbrt(Math.max(0.3, N * FORM.sat / 60)) * kr[i], a0 = ka[i] + 0.3 * Math.sin(t * 0.4 + ph2[i]); at(GD[ph2[i] < 3.6 ? 2 : 3], uk[i] * 0.35, 1); TG[0] += Math.cos(a0) * r * 1.3; TG[1] += lt[i] * r * 0.45; TG[2] += Math.sin(a0) * r; return; }
      var c = kr[i] * Math.cos(ka[i]), b = kr[i] * Math.sin(ka[i]), a = lt[i] * Math.sqrt(Math.max(0.1, 1 - kr[i] * kr[i] * 0.75)), mo = B.mo;
      /* waves through the sheet: lobes, tongues, a roll along its length */
      var c2 = c + mo * (0.2 * Math.sin(2.4 * b + t * 0.37 + 1) + 0.1 * Math.sin(5 * b - t * 0.6)), b2 = b * (1 + mo * 0.35 * Math.sin(2.3 * c + t * 0.31)) + mo * (0.36 * Math.sin(2.2 * c - t * 0.46) + 0.14 * Math.sin(5.1 * c + t * 0.7)), a2 = a + mo * (0.8 * Math.sin(2.5 * c + t * 0.52 + 2) + 0.4 * Math.sin(3 * b - t * 0.6));
      /* the curl: the long body bends into a bow, a hook, a comma, and opens again */
      var kq = Math.abs(B.k) < 0.02 ? 0.02 : B.k, rk = B.rc * B.L * S, la = rk * Math.sin(kq * c2) / kq, bow = rk * (1 - Math.cos(kq * c2)) / kq - rk * kq * 0.17, lb = b2 * B.rb * B.L * S + bow * 0.5, lc = a2 * B.ra * B.L * S, d = Math.max(0, (1 - B.e * c) * B.rc * B.L / CW);
      if (B.spw > 0.001){ var gap = Math.hypot(GD[1].x - GD[0].x, GD[1].y - GD[0].y, GD[1].z - GD[0].z) / S, wid = gap > 330 ? 0.01 : 0.16, w = Math.max(0, Math.min(1, (c - B.c0) / wid + 0.5)); w = w * w * (3 - 2 * w) * B.spw; at(GD[0], d, 1 - w); at(GD[1], d, w); } else at(GD[0], d, 1);
      TG[0] += B.l[0] * la + B.w[0] * lb + B.t[0] * lc; TG[1] += B.l[1] * la + B.w[1] * lb + B.t[1] * lc + bow * 0.85; TG[2] += B.l[2] * la + B.w[2] * lb + B.t[2] * lc; }
    function inHome(i){ var m = home(), dx = px[i] - m.x, dy = py[i] - m.y, r = m.r * 0.92; return dx * dx + dy * dy < r * r; }   /* behind the disc = gone (0.7 let fast birds orbit it) */
    /* THE FORM (2026-10-04, from the user's own clip, youtube.com/shorts/2fu99oNUV9U: "i always liked the form they
       made here, can you copy this flow sequence and add it to their behavior? i want them to act more like
       murmurations"). What the clip shows, read off 2 s contact sheets and 0.5 s bursts:
         - a dense KNOT low over the rooftops, at the antenna mast (here: low over the planet bars);
         - a COLUMN that grows out of the knot in ~1.5 s, rooted at it, and sways like a rope into an S;
         - RIBBONS: thin curving bands in which every bird flies where the one ahead was a beat before, so the shape
           of a ribbon is the path its head has flown (crescents, S-curves, long diagonals);
         - TWO GROUPS at once, a loose one high up and the knot, trading birds along a connecting stream;
         - the stream POURS back down and condenses into the knot, then the next column or arc pulls out.
       Built as follow-the-leader on top of the boids: a LEADER flies waypoints and leaves a 10 s trail of where it was;
       a ribbon bird aims at the trail point its rank delays it to (rank x the ribbon length D), offset to its side;
       knot birds aim at the knot. The sequence moves D (how long the ribbon is) and kf (how many stay in the knot);
       birds whose side changes fly across -- the connecting streams. The boids rules still run under it (spacing,
       alignment, banking, startle), so it stays a flock, not a diagram. Phrase order and lengths follow the clip
       (a ~60 s loop): knot, high arc, pour, column, S-sway, pour, column, sway, split (mid ball + high diagonal),
       arc, pour. */
    var LD = { x: 0, y: 0, vx: 0, vy: 0, wp: [], hx: new Float32Array(300), hy: new Float32Array(300), hn: 0, hh: 0, ht: 0 };
    var KN = { x: 0, y: 0, tx: 0, ty: 0, dx: 0, dy: 0 }, SH = { cth: 1, sth: 0, ctl: 1, stl: 0, morph: 1 };
    /* TURNS TRAVEL AS A WAVE (LIVE 2026-11-23, user: "make the new birds live"; user: "see if you could improve the birds motion further, research more bird flight
       and murmurations"). Attanasi et al. 2014 (Nature Physics): a turn starts with a few birds and sweeps across the flock like
       sound, 20-40 m/s against the birds' 7-12 m/s, barely damped. Hemelrijk & Hildenbrandt (StarDisplay): starlings hold their
       speed, so they turn on banked arcs, and a flat wide flock comes out of a 90 degree turn long and narrow. So the knot now
       FLIES -- its long axis along where it is going -- and each bird takes the heading the front had a moment ago (delay =
       its distance back from the front / the wave speed): mid-turn the body bends into a comma, then stretches. The old knot
       spun as one rigid plate, which read as a swarm of gnats. */
    var KH = { a: new Float32Array(120), n: 0, hh: 0, ht: 0, h: 0, px: 0, py: 0, init: false };
    function headAt(delay){ var k = Math.min(KH.n - 1, Math.max(0, Math.round(delay * 30))); return KH.n ? KH.a[(KH.hh - k + 120) % 120] : KH.h; }
    var FORM = { swap: 0, i: 0, t: 0, D: 0.5, kf: 0.6, Dt: 0.5, kft: 0.6, name: 'ball', w: 1, wt: 1, mAmp: 0.35, mAmpT: 0.35, drift: 1, driftT: 1, sat: 0.15, motion: 'clip' };
    /* THE REPERTOIRE (user 2026-10-05: "my video should be just one of its motions"). Each motion is a phrase list; the
       flock plays them in a shuffled order, never the same twice running.
         clip   -- the user's roost clip, as read off it (knot, columns, S-sways, pours; ~60 s)
         blob   -- the Brighton clip (2026-07-13): one body morphing ball / pancake / edge-on sliver / comma / egg while it
                   travels -- the sheet turned up and the knot moving fast
         roam   -- no choreography: the boids round a wandering point, the first look the user liked
         sweep  -- Rome over the Tiber: long sheets sweeping the full width and folding back on themselves
         cordon -- Rome's escape pattern held as a shape: two groups apart on a thin string, then pouring together */
    var MOTIONS = {
      clip:   [['ball', 4], ['arc', 6], ['pour', 4], ['rise', 4], ['sway', 8], ['pour', 5], ['rise', 3], ['sway', 6], ['split', 8], ['arc', 6], ['pour', 5]],
      blob:   [['blob', 8], ['blob', 8], ['blob', 8]],
      roam:   [['free', 24]],
      sweep:  [['sweep', 7], ['fold', 5], ['sweep', 7], ['fold', 5], ['pour', 4]],
      cordon: [['split', 12], ['pour', 5], ['ball', 3]]
    }, MKEYS = ['clip', 'blob', 'roam', 'sweep', 'cordon'], SEQ = MOTIONS.clip;
    /* between motions a large share of the flock goes home into the moon and the next scene fills from it: the moon as
       the doorway between scenes (the arrivals come out of it because the count dropped below the target) */
    function nextMotion(){ var k; do { k = MKEYS[(R() * MKEYS.length) | 0]; } while (k === FORM.motion); FORM.motion = k; SEQ = MOTIONS[k]; FORM.i = 0; FORM.t = 0; startPhrase(SEQ[0][0]);
      if (o.moon && N > 30) FORM.swap = Math.round(N * (0.35 + R() * 0.15)); else if (N > 60 && R() < 0.6) FORM.swap = Math.round(N * (0.06 + R() * 0.1)); }   /* no moon: a party or two peels off as others come in */
    /* the sky the form plays in: clear of the moon -- left of it when it sits at the right (desktop), below it when it
       sits centred above the readout (phone; excluding by x there left a 100 px sliver) */
    function box(){ var m = o.moon, x0 = W * 0.1, x1 = W * 0.9, y0 = o.moon ? o.band[0] * H : 0.03 * H;
      if (m && m.x > W * 0.7) x1 = Math.min(x1, m.x - m.r * 1.4); else if (m) y0 = Math.max(y0, m.y + m.r * 1.25);
      return { x0: x0, x1: Math.max(x0 + 100, x1), y0: y0, y1: Math.max(y0 + 60, floorY() - 78 * S) }; }
    function P(fx, fy){ var b = box(); fx = Math.max(0, Math.min(1, fx)); fy = Math.max(o.moon ? 0 : -0.4, Math.min(1, fy)); return [b.x0 + (b.x1 - b.x0) * fx, b.y0 + (b.y1 - b.y0) * fy]; }
    /* the ball's ground: mid-low sky, and it drifts (user 2026-10-04, of a knot pinned over the bars: "there seems to be
       a chunk of birds that always stay at the bottom") */
    var roost = { x: 0, y: 0 };
    function roostAt(tt){
      var b = box();
      roost.x = b.x0 + (b.x1 - b.x0) * (0.5 + 0.40 * Math.sin(tt * 0.071 + 1.3) + 0.08 * Math.sin(tt * 0.23));
      roost.y = b.y0 + (b.y1 - b.y0) * (0.45 + 0.35 * Math.sin(tt * 0.113 + 0.4) + 0.1 * Math.sin(tt * 0.31 + 2)) + dodge;
    }
    function knotHome(){ return P(0.25 + 0.5 * R(), 0.45 + 0.3 * R()); }
    function startPhrase(name){
      var b = box(), sd = R() < 0.5 ? -1 : 1, kx = (KN.x - b.x0) / (b.x1 - b.x0), M = function(f){ return sd > 0 ? f : 1 - f; };
      FORM.name = name; LD.wp = []; FORM.wt = 1; FORM.mAmpT = 0.35; FORM.driftT = 1;
      if (name === 'ball'){ FORM.Dt = 0.5; FORM.kft = 1.0; var k = knotHome(); KN.tx = k[0]; KN.ty = k[1]; LD.wp = [P(kx + sd * 0.12, 0.8), P(kx - sd * 0.08, 0.88)]; }
      else if (name === 'arc'){ FORM.Dt = 2.6; FORM.kft = 0.0; LD.wp = o.moon ? [P(M(0.15), 0.35), P(M(0.38), 0.07), P(M(0.68), 0.03), P(M(0.9), 0.2)] : [P(M(0.12), 0.5), P(M(0.36), 0.02), P(M(0.56), -0.22 + 0.2 * R()), P(M(0.8), 0.12), P(M(0.93), 0.48)]; }
      else if (name === 'pour'){ FORM.Dt = 3.2; FORM.kft = 0.9; var kh = knotHome(); KN.tx = kh[0]; KN.ty = kh[1];   /* the stream pours into the ball, wherever it now is */
        LD.wp = [P(kx + sd * 0.2, 0.42), P(kx - sd * 0.12, 0.7), [KN.tx, KN.ty]]; }
      else if (name === 'rise'){ FORM.Dt = 4.2; FORM.kft = 0.35; LD.x = KN.x; LD.y = KN.y; LD.vx = sd * 20 * S; LD.vy = -130 * S; LD.wp = [P(kx + sd * 0.05, 0.4), P(kx + sd * 0.17, 0.06)]; }   /* the column out of the knot */
      else if (name === 'sway'){ FORM.Dt = 4.0; FORM.kft = 0.1; LD.wp = [P(kx - sd * 0.12, 0.12), P(kx + sd * 0.12, 0.22), P(kx - sd * 0.1, 0.05), P(kx + sd * 0.14, 0.18)]; }
      else if (name === 'blob'){ FORM.Dt = 0.4; FORM.kft = 1; FORM.mAmpT = 0.75; FORM.driftT = 2.2; var kb = P(0.15 + 0.7 * R(), 0.2 + 0.5 * R()); KN.tx = kb[0]; KN.ty = kb[1]; }   /* the Brighton body: big morphs, travelling */
      else if (name === 'free'){ FORM.wt = 0; FORM.kft = 1; }                                                                     /* no form: the boids round a wandering point */
      else if (name === 'sweep'){ FORM.Dt = 5.0; FORM.kft = 0.05; var yy = 0.15 + 0.4 * R(); LD.wp = o.moon ? [P(M(0.02), yy), P(M(0.5), yy - 0.08), P(M(0.98), yy + 0.05)] : [P(M(0.02), yy + 0.2), P(M(0.3), yy - 0.2), P(M(0.6), yy + 0.12), P(M(0.97), yy - 0.22)]; }   /* the full width, long */
      else if (name === 'fold'){ FORM.Dt = 4.0; FORM.kft = 0.05; LD.wp = [P(kx + sd * 0.12, 0.2), P(kx + sd * 0.02, 0.42), P(kx - sd * 0.12, 0.25)]; }   /* a tight U: the sheet folds over itself */
      else if (name === 'split'){ FORM.Dt = 2.2; FORM.kft = 0.5;   /* Rome's CORDON: two big parts on a thin string */ var k2 = P(0.3 + 0.4 * R(), 0.55); KN.tx = k2[0]; KN.ty = k2[1]; LD.wp = o.moon ? [P(M(0.15), 0.32), P(M(0.5), 0.12), P(M(0.85), 0.02)] : [P(M(0.1), 0.5), P(M(0.34), 0.02), P(M(0.58), 0.34), P(M(0.84), -0.16), P(M(0.7), 0.4)]; }
    }
    function histAt(delay){
      var k = Math.min(LD.hn - 1, Math.max(0, Math.round(delay * 30))), j = (LD.hh - k + 300) % 300, j2 = (j - 1 + 300) % 300;
      return [LD.hx[j], LD.hy[j], LD.hx[j] - LD.hx[k < LD.hn - 1 ? j2 : j], LD.hy[j] - LD.hy[k < LD.hn - 1 ? j2 : j]];
    }
    function formStep(dt){
      FORM.t += dt;
      if (FORM.t > SEQ[FORM.i][1]){ if (FORM.i + 1 >= SEQ.length) nextMotion(); else { FORM.i++; FORM.t = 0; startPhrase(SEQ[FORM.i][0]); } }
      FORM.D += (FORM.Dt - FORM.D) * Math.min(1, dt * 0.9); FORM.kf += (FORM.kft - FORM.kf) * Math.min(1, dt * 0.7);
      FORM.w += (FORM.wt - FORM.w) * Math.min(1, dt * 0.6); FORM.mAmp += (FORM.mAmpT - FORM.mAmp) * Math.min(1, dt * 0.5); FORM.drift += (FORM.driftT - FORM.drift) * Math.min(1, dt * 0.5);
      /* SATELLITES: a share of the flock (12-24 %, slowly rising and falling) is off the main shape -- two or three small
         loose groups wandering on their own, and a few lone birds; as the share moves, birds peel off and rejoin
         (user: "there can be more birds beyond the main sequence, they dont have to be so dense all the time") */
      FORM.sat = 0.12 + 0.12 * (0.5 + 0.5 * Math.sin(t * 0.045 + 0.9));
      /* and the whole shape breathes between tight and loose over about a minute */
      FORM.loose = 1 + 0.4 * (0.5 + 0.5 * Math.sin(t * 0.1 + 2.2));
      if (FORM.name === 'free'){ roostAt(t); }
      KN.x += (KN.tx - KN.x) * Math.min(1, dt * 0.35); KN.y += (KN.ty - KN.y) * Math.min(1, dt * 0.35);
      if (o.drift){ KN.x += o.drift[0] * 0.3 * dt; KN.y += o.drift[1] * 0.3 * dt; }   /* the gathering point leans downwind */
      /* the knot's heading: from its real motion (position + drift), turned at a bird-like rate, held when it hangs still */
      var kx2 = KN.x + KN.dx, ky2 = KN.y + KN.dy; if (!KH.init){ KH.px = kx2; KH.py = ky2; KH.init = true; }
      var mvx = kx2 - KH.px, mvy = ky2 - KH.py; KH.px = kx2; KH.py = ky2;
      if (mvx * mvx + mvy * mvy > 0.0004 * S * S){ var ta2 = Math.atan2(mvy, mvx), dh = wrap(ta2 - KH.h); KH.h += Math.max(-1.6 * dt, Math.min(1.6 * dt, dh)); }
      KH.ht += dt; while (KH.ht >= 1 / 30){ KH.ht -= 1 / 30; KH.hh = (KH.hh + 1) % 120; KH.a[KH.hh] = KH.h; if (KH.n < 120) KH.n++; }
      /* the sheet's turn, tilt and breathing, once a step (formTarget reads them per bird) */
      var th0 = 0.9 * Math.sin(t * 0.13) + 0.35 * Math.sin(t * 0.27 + 1.7), tl0 = 0.35 * Math.sin(t * 0.29 + 0.5);   /* lab: a slower roll toward edge-on */
      SH.cth = Math.cos(th0); SH.sth = Math.sin(th0); SH.ctl = Math.cos(tl0); SH.stl = Math.sin(tl0); SH.morph = 1 + FORM.mAmp * Math.sin(t * 0.15 * (FORM.mAmp > 0.5 ? 2.2 : 1) + 0.8);   /* blob: bigger, faster morphs */
      /* and the ball keeps travelling: a slow drift on top of where it is headed */
      var bb = box(), dr = Math.max(1.5, FORM.drift); KN.dx = (bb.x1 - bb.x0) * 0.2 * Math.sin(t * 0.17 * dr + 1.1); KN.dy = (bb.y1 - bb.y0) * 0.14 * Math.sin(t * 0.23 * dr + 0.3);   /* lab: it flies, it does not hover */
      /* the leader: to its waypoints with a limited turn, then a slow wander round the knot until the next phrase */
      var b = box();
      if (!LD.wp.length) LD.wp = FORM.name === 'pour' || FORM.name === 'ball' ? [[KN.x + (R() - 0.5) * 120 * S, KN.y - R() * 50 * S]] : [P(R(), o.moon ? R() * 0.5 : R() * 0.85 - 0.2)];
      var w = LD.wp[0], dx = w[0] - LD.x, dy = w[1] - LD.y, d = Math.hypot(dx, dy);
      if (d < 35 * S){ LD.wp.shift(); }
      var sp = (FORM.name === 'pour' ? 165 : FORM.name === 'rise' ? 150 : 135) * S, ca = Math.atan2(LD.vy, LD.vx), ta = Math.atan2(dy, dx);
      if (LD.y + LD.vy * 0.5 > b.y1) ta = Math.atan2(-0.8, LD.vx >= 0 ? 1 : -1);   /* low: it curves up and away */
      var na = ca + Math.max(-2.4 * dt, Math.min(2.4 * dt, wrap(ta - ca)));
      LD.vx = Math.cos(na) * sp; LD.vy = Math.sin(na) * sp; LD.x += LD.vx * dt; LD.y += LD.vy * dt;
      LD.y = Math.min(floorY() - 34 * S, LD.y);   /* the leader is not held in a box (it slid along the sides of it, and the ribbon behind it drew a ruler line) */
      LD.ht += dt; while (LD.ht >= 1 / 30){ LD.ht -= 1 / 30; LD.hh = (LD.hh + 1) % 300; LD.hx[LD.hh] = LD.x; LD.hy[LD.hh] = LD.y + dodge; if (LD.hn < 300) LD.hn++; }
    }
    /* where bird i is aiming: its point on the ribbon, or its place in the knot; each slot breathes a little so the
       inside of the shapes keeps churning */
    /* THE MOON IS A DOORWAY, NOT A HIDE (user 2026-10-05: "avoid having the birds hangout behind the moon, use the moon
       as a place for them to start and end in as scenes change"): any place in the form that falls on or near the disc is
       moved out to its rim + margin, so the shapes play beside the moon, never behind it */
    function formTarget(i){
      var p = formTarget0(i), m = o.moon; if (!m) return p;
      var dx = p[0] - m.x, dy = p[1] - m.y, d = Math.hypot(dx, dy), R0 = m.r * 1.6;
      if (d >= R0) return p;
      if (d < 1){ dx = -1; dy = 0.4; d = Math.hypot(dx, dy); }
      return [m.x + dx / d * R0, m.y + dy / d * R0, p[2]];
    }
    function formTarget0(i){
      var a = 1 - FORM.kf, u = uk[i], br = Math.max(0, 1 - FORM.D / 1.5), L = FORM.loose * (1 - 0.16 * (hawk.al || 0));   /* a falcon overhead: the flock draws in tight before the dive */
      var wob = 0.35 * Math.sin(t * 0.6 + ph2[i]);
      if (uh[i] < FORM.sat){
        /* a satellite: lone birds (the lowest few) each on their own slow path; the rest in one of three small loose
           groups, each wandering the sky on its own incommensurate sines */
        var bx = box(), g = uh[i] < 0.03 ? -1 : ((ph2[i] * 3 / 6.2832) | 0), fa, fb;
        if (g < 0){ fa = 0.5 + 0.45 * Math.sin(t * 0.07 + ph2[i] * 5); fb = o.moon ? 0.4 + 0.38 * Math.sin(t * 0.05 + ph2[i] * 3) : 0.33 + 0.4 * Math.sin(t * 0.083 + ph2[i] * 3) + 0.18 * Math.sin(t * 0.31 + ph2[i] * 7);
          return [bx.x0 + (bx.x1 - bx.x0) * fa, bx.y0 + (bx.y1 - bx.y0) * fb + dodge, 0]; }
        fa = 0.5 + 0.42 * Math.sin(t * (0.05 + g * 0.017) + g * 2.1); fb = o.moon ? 0.38 + 0.32 * Math.sin(t * (0.067 + g * 0.011) + g * 1.3 + 0.7) : 0.32 + 0.36 * Math.sin(t * (0.097 + g * 0.013) + g * 1.3 + 0.7) + 0.17 * Math.sin(t * (0.33 + g * 0.05) + g * 2.9);   /* the small parties rise and fall as they go, some over the top */
        var sr = 55 * S * L * Math.pow(kr[i], 1.6), sa = ka[i] + wob;
        return [bx.x0 + (bx.x1 - bx.x0) * fa + Math.cos(sa) * sr, bx.y0 + (bx.y1 - bx.y0) * fb + dodge + Math.sin(sa) * sr * 0.6, Math.sin(sa * 1.7) * sr * 0.5];
      }
      if (u < a){
        var q = u / a, h = histAt(q * FORM.D), hl = Math.hypot(h[2], h[3]) || 1, nx = -h[3] / hl, ny = h[2] / hl;
        var wd = ((6 + 15 * Math.sin(Math.PI * Math.min(1, q * 1.1))) * S + br * 34 * S) * L, lo = Math.sin(ph2[i] * 3) * 0.5 * br * 56 * S * L;
        return [h[0] + nx * (lt[i] + wob) * wd + h[2] / hl * lo, h[1] + ny * (lt[i] + wob) * wd + h[3] / hl * lo];
      }
      /* THE BALL IS A SHEET (STARFLAG, Rome: real flocks are thin sheets, densest at their edges). Each knot bird has a
         slot on an ellipse, crowded toward the rim (r = h^0.35), on a plane that slowly turns about the vertical and
         tilts; seen from the ground a sheet turning edge-on squeezes into a dense dark band -- BLACKENING, the commonest
         pattern in the Rome falcon films -- and opens back out as it turns away. The ellipse also breathes between
         pancake and egg. */
      /* the ball scales with how many birds are in it (sqrt of the share) and breathes with the looseness */
      var bs = Math.sqrt(Math.max(0.15, FORM.kf * (1 - FORM.sat)) * Math.max(1, N) / 350) * L * 1.18;   /* x1.18: sparse enough to see sky through it (Pearce et al. 2014: marginally opaque) */
      var an = ka[i] + wob * 0.6, pa = kr[i] * Math.cos(an) * 64 * S * SH.morph * bs, qb = kr[i] * Math.sin(an) * 30 * S / SH.morph * bs;
      /* the sheet still turns about the vertical (edge-on = the dark band), but more slowly; and in the plane of the sky its
         long axis follows the heading, each bird with the heading the front had (front - pa) / cs ago */
      var a3 = pa * SH.cth, z3 = pa * SH.sth, front = 64 * S * SH.morph * bs, cs = 330 * S, h = headAt(Math.max(0, (front - pa) / cs));
      var ch = Math.cos(h), shh = Math.sin(h), bx3 = a3 * ch - qb * shh, by3 = a3 * shh + qb * ch;
      return [KN.x + KN.dx + bx3, KN.y + KN.dy + dodge + by3 * SH.ctl, z3];
    }
    function init(i, x, y, z, ux, uy, r){
      NB[i * 11] = 0; NB[i * 11 + 10] = 0; px[i] = x; py[i] = y; pz[i] = z; vx[i] = ux; vy[i] = uy; vz[i] = (R() - 0.5) * 20 * S;
      ph[i] = R() * 6.283; fr[i] = 31 + R() * 8; ux3[i] = 0; uy3[i] = -1; uz3[i] = 0; dax[i] = day[i] = daz[i] = 0; ef[i] = 0.5; am[i] = 1; cr[i] = 0.94 + R() * 0.12; sxA[i] = x; syA[i] = y - (o.moon ? 0 : ZK * z); skA[i] = 1; far[i] = 0; ek[i] = 0; gt[i] = R() * 2; gl[i] = 0; hd[i] = Math.atan2(uy, ux); bk[i] = 0; sk[i] = 0; role[i] = r || 0; uk[i] = R(); lt[i] = R() * 2 - 1; kr[i] = Math.pow(R(), 0.35); ka[i] = R() * 6.2832; uh[i] = R(); ph2[i] = R() * 6.2832;   /* kr: crowded toward the rim -- Rome flocks are densest at their edges */
    }
    function spawnBall(i){
      var a = R() * Math.PI * 2, u = R() * 2 - 1, r = Math.cbrt(R()) * 60 * S, q = Math.sqrt(1 - u * u);
      init(i, KN.x + r * q * Math.cos(a) * 1.6, KN.y - Math.abs(r * u * 0.7), r * q * Math.sin(a), (KN.x > W / 2 ? -80 : 80) * S, (R() - 0.5) * 20 * S);
    }
    function setN(n){ n = Math.max(0, Math.min(MAX, n | 0)); for (var i = N; i < n; i++) spawnBall(i); N = n; }
    var NB = new Float32Array(MAX * 11), nbT = 0;
    function kill(i){ N--; if (i !== N) NB.copyWithin(i * 11, N * 11, N * 11 + 11); if (i !== N) for (var a = 0; a < ALL.length; a++) ALL[a][i] = ALL[a][N]; }
    function centroid(){ var cx0 = 0, cy0 = 0, m = 0; for (var a = 0; a < N; a += 7) if (!role[a]){ cx0 += sxA[a]; cy0 += syA[a]; m++; }
      return m ? [cx0 / m, cy0 / m] : [W / 2, H * 0.3]; }

    /* THE WAYS IN AND OUT (no moon doorway on the new skies). By day groups stream in from either side, low or high, and leave the same way. At
       dusk the flock goes to ROOST: it funnels to one far-off place just over the hourly line, shrinking into the distance, and is gone; at
       dawn it boils up out of the same place. far[i]: 0 here, 1 out at the roost. */
    var ROX = 0.3 + 0.4 * R(), act = 0, actT = 0;
    function roostPt(){ return [W * ROX, H * o.floor - 10 * S - 7]; }
    function sendOff(i, side){ role[i] = 2; if (side){ ek[i] = 1; exx[i] = side < 0 ? -90 * S - 30 : W + 90 * S + 30; exy[i] = Math.min(H * o.floor - 70 * S, py[i] - (20 + 200 * ph2[i] / 6.2832) * S);   /* climbing away, some over the top */ } else { ek[i] = 2; var q = roostPt(); exx[i] = q[0] + (R() - 0.5) * 26 * S; exy[i] = q[1] + (R() - 0.5) * 8 * S; } }
    function dayMode(){ return act === 1 ? 'roost' : act === 3 ? 'emerge' : plan.mode; }
    function actStep(dt){ if (!act) return; if (act === 1 && !N){ act = 2; actT = 2.5; } else if (act === 2 && (actT -= dt) <= 0){ act = 0; pop.launch = true; } else if (act === 3 && N >= target() * 0.97) act = 0; }
    /* POPULATION, all through the moon. Arrivals come out from behind it in groups (big bursts at dawn); departures
       peel a group off the side of the flock nearest the moon and fly it home; at sunset that runs all through the
       roost window, a group every fraction of a second, so the flock streams in rather than vanishing at once. */
    function populate(dt){
      actStep(dt); var tg = target(), m = dayMode(), hm = home(), c0 = 0;
      for (var i = 0; i < N; i++) if (role[i] === 0) c0++;
      var swapping = FORM.swap > 0 && (m === 'day' || m === 'murmur');
      if ((swapping || c0 > tg + (m === 'roost' ? 0 : 4)) && (pop.leave -= dt) <= 0){
        pop.leave = m === 'roost' || swapping ? 0.25 + R() * 0.3 : 0.8 + R() * 0.8;
        var lead = -1, best = 1e18, toRoost = !o.moon && (m === 'roost' || m === 'none'), side = o.moon || toRoost ? 0 : R() < 0.5 ? -1 : 1, rp = roostPt();
        for (var i2 = 0; i2 < N; i2++){ if (role[i2]) continue; var dx = px[i2] - (side < 0 ? 0 : side > 0 ? W : toRoost ? rp[0] : hm.x), dy = side ? 0 : py[i2] - (toRoost ? rp[1] : hm.y), d2 = dx * dx + dy * dy; if (d2 < best){ best = d2; lead = i2; } }
        var want = toRoost ? Math.min(c0 - tg, 12 + (R() * 16 | 0)) : swapping ? Math.min(FORM.swap, 30) : Math.min(c0 - tg, 30), got = 0;
        for (var j = 0; j < N && got < want && lead >= 0; j++){ if (role[j]) continue;
          var ex = px[j] - px[lead], ey = py[j] - py[lead]; if (ex * ex + ey * ey < 3600 * S * S){ if (o.moon) role[j] = 2; else sendOff(j, side); got++; } }
        if (swapping) FORM.swap = got ? Math.max(0, FORM.swap - got) : 0;
      }
      if (pop.launch && c0 >= tg) pop.launch = false;   /* whole: from here on the ordinary comings and goings */
      if (c0 < tg && (pop.arrive -= dt) <= 0){   /* (not else: during a swap they go in and come out at once) */
        var burst = m === 'emerge', lau = !!pop.launch;
        pop.arrive = lau ? 0.35 + R() * 0.4 : burst ? 0.9 + R() * 1.4 : 0.6 + R() * 1.0;
        var g = Math.min(tg - c0, (burst || lau) ? 30 + (R() * 35 | 0) : 8 + (R() * 22 | 0), MAX - N);
        /* out from behind the disc, heading into the open sky (down and left of it) */
        var ang = Math.PI * (0.62 + R() * 0.3), sp = 110 * S;
        if (!o.moon){
          var fromRoost = burst, sdA = R() < 0.5 ? -1 : 1, flA = H * o.floor, yA = 0.04 * H + R() * 0.7 * (flA - 0.04 * H), rA = roostPt(), len = (3.2 * g + 40) * S;
          var slope = yA < 0.3 * flA ? 0.1 + 0.35 * R() : yA > 0.6 * flA ? -0.15 - 0.35 * R() : (R() - 0.5) * 0.7;   /* in on a slant, not along a level line */
          if (!fromRoost) g = Math.max(3, Math.min(g, 6 + (R() * R() * 40 | 0)));   /* a few, or a big party */
          for (var k1 = 0; k1 < g; k1++){
            if (fromRoost){ init(N, rA[0] + (R() - 0.5) * 34 * S, rA[1] - R() * 10 * S, (R() - 0.5) * 30 * S, (R() - 0.5) * 60 * S, -95 * S, 0); far[N] = 0.97; }
            else { var bk1 = R() * len; init(N, sdA < 0 ? -10 - bk1 : W + 10 + bk1, Math.min(flA - 50 * S, yA - slope * bk1) + (R() - 0.5) * (14 + 22 * R()) * S + Math.sin(bk1 / (40 * S)) * 7 * S, (R() - 0.5) * 60 * S, -sdA * 112 * S, slope * 112 * S, 0); }
            N++; }
          g = 0; }
        for (var k = 0; k < g; k++){
          var a = R() * 6.283, rr = Math.sqrt(R()) * hm.r * 0.45;
          init(N, hm.x + Math.cos(a) * rr, hm.y + Math.sin(a) * rr, (R() - 0.5) * 30 * S, Math.cos(ang) * sp, Math.sin(ang) * sp + 30 * S, 0); N++; }
      }
      for (var r2 = N - 1; r2 >= 0; r2--) if (role[r2] === 2 && (o.moon ? inHome(r2) : ek[r2] === 2 ? far[r2] > 0.96 : (sxA[r2] > W + 12 || sxA[r2] < -12 || syA[r2] < -40))) kill(r2);
    }

    /* spatial grid: counting sort of birds into cells of the neighbour radius */
    var cellOf = new Int32Array(MAX), order = new Int32Array(MAX), start = null, fillA = null, GX, GY, GZ, X0, Y0, Z0;
    function grid(){
      X0 = -W * 0.5; Y0 = -H * 0.5; Z0 = -ZD * 2;
      GX = Math.ceil(W * 2 / RN) + 1; GY = Math.ceil(H * 2 / RN) + 1; GZ = Math.ceil(ZD * 4 / RN) + 1;
      var nc = GX * GY * GZ;
      if (!start || start.length < nc + 1){ start = new Int32Array(nc + 1); fillA = new Int32Array(nc + 1); } else start.fill(0, 0, nc + 1);
      for (var i = 0; i < N; i++){
        var cx = Math.max(0, Math.min(GX - 1, ((px[i] - X0) / RN) | 0)), cy = Math.max(0, Math.min(GY - 1, ((py[i] - Y0) / RN) | 0)),
            cz = Math.max(0, Math.min(GZ - 1, ((pz[i] - Z0) / RN) | 0)), c = cx + GX * (cy + GY * cz);
        cellOf[i] = c; start[c + 1]++;
      }
      for (var k = 0; k < nc; k++) start[k + 1] += start[k];
      fillA.set(start.subarray(0, nc));
      for (var j = 0; j < N; j++) order[fillA[cellOf[j]]++] = j;
    }

    /* the jet's path runs EXT past both edges: the trail then runs off both sides, and a wind that drifts it sideways
       brings in more trail, never a cut-off end */
    var EXT = 420;
    function launchJet(){
      var c = centroid(), dir = R() < 0.5 ? 1 : -1, sp = 120 * S + 20;
      var y0 = Math.max(0.12 * H, Math.min(0.42 * H, c[1] + (R() - 0.5) * 70 * S)), y1 = y0 - H * (0.04 + R() * 0.05);
      /* the climb is set across the panel (left y0 -> right y1 for a left-to-right flight), extended along the line */
      var k = (y1 - y0) / (W + 140) * dir, yl = (dir > 0 ? y0 : y1) - k * EXT, yr = (dir > 0 ? y1 : y0) + k * EXT;
      var xa = -70 - EXT, xb = W + 70 + EXT;
      jet.x0 = dir > 0 ? xa : xb; jet.x1 = dir > 0 ? xb : xa; jet.y0 = dir > 0 ? yl : yr; jet.y1 = dir > 0 ? yr : yl;
      var dx = jet.x1 - jet.x0, dy = jet.y1 - jet.y0, L = Math.hypot(dx, dy);
      jet.ux = dx / L; jet.uy = dy / L; jet.dur = L / sp; jet.t0 = t; jet.on = true; jet.lastS = -1;
      TR.x.length = TR.y.length = TR.t.length = 0; TR.ux = jet.ux; TR.uy = jet.uy;
    }
    /* the peregrine: from above the sky, beside the flock, diving at it */
    /* where the disc is for the FALCON alone: on the new skies the birds ignore the moon (o.moon null), but a dive must never be hidden by it */
    function disc(){ return o.moon || o.disc || null; }
    function moonGap(ax, ay, bx, by){ var m = disc(); if (!m) return 1e9; var vx0 = bx - ax, vy0 = by - ay, l2 = vx0 * vx0 + vy0 * vy0 || 1;
      var u = Math.max(0, Math.min(1, ((m.x - ax) * vx0 + (m.y - ay) * vy0) / l2)); return Math.hypot(ax + vx0 * u - m.x, ay + vy0 * u - m.y) - m.r; }
    /* THE PEREGRINE'S ATTACK, in true 3-D (X, Y down, Z toward the viewer; seen from 32 deg below, so hawk.y = Y - 0.53 Z):
         arriving (5)  over the top edge on open wings to a pitch above and to one side of the flock
         stoop    (0)  a few hard beats, rolls over, folds, and falls: speed BUILDS with the drop; it leads one bird on the near edge, not the middle
         pull-out (1)  wings half open, then full, as many g as it can pull; started when the height left says it must, not at a fixed line
         circling (2)  a level circle in the air -- an ellipse from here, the bird larger on the near side -- climbing as it goes
                       ... then about half the time back up to its pitch for a second stoop
         leaving  (3)  away from the moon's side, climbing
       Its size of everything is the flock's: G and S are shared. The stoop's pull is ~3.5 G on the panel: the sky here is a few hundred px deep */
    /* the open sky it works in: with the moon at the right, everything left of it */
    function xHi(){ var m = disc(); return m && m.x > W * 0.6 ? m.x - m.r - 34 * S - 8 : W - 40; }
    function pitchFor(c0, sd){ return [Math.max(40, Math.min(xHi(), c0[0] + sd * (190 + R() * 60) * S)), Math.max(10 + 10 * S, c0[1] - (175 + R() * 40) * S)]; }
    function clearDive(p, c0){ return moonGap(p[0], p[1], c0[0], c0[1]) > 26 * S + 8 && moonGap(c0[0], c0[1], c0[0] + (c0[0] - p[0]) * 0.8, c0[1] + 30 * S) > 20 * S + 6; }
    function setPitch(){ var c0 = centroid(), s0 = R() < 0.5 ? 1 : -1, p = null; for (var a = 0; a < 8 && !p; a++){ var q = pitchFor(c0, a & 1 ? -s0 : s0); if (clearDive(q, c0) && Math.abs(q[0] - c0[0]) > 110 * S) p = q; } hawk.pit = p; return !!p; }
    function launchHawk(){
      if (!setPitch()){ hawk.next = t + 4; return; }
      var c0 = centroid(), sd = hawk.pit[0] > c0[0] ? 1 : -1, x0 = Math.max(10, Math.min(xHi() + 20, hawk.pit[0] + sd * 300 * S)); if (Math.abs(x0 - hawk.pit[0]) < 150 * S) x0 = hawk.pit[0] - sd * 260 * S;
      hawk.X = x0; hawk.Y = -34 * S - 8; hawk.Z = 0; hawk.VX = Math.sign(hawk.pit[0] - x0) * 125 * S; hawk.VY = 45 * S; hawk.VZ = 0; hawk.ux = 0; hawk.uy = -1; hawk.uz = 0;
      hawk.on = true; hawk.phase = 5; hawk.pt = 0; hawk.w = 1; hawk.gliding = true; hawk.gt = 1; hawk.fa = 0; hawk.pass = 0; hawk.hit = false; hawk.x = hawk.X; hawk.y = hawk.Y; hawk.vx = hawk.VX; hawk.vy = hawk.VY; hawk.tg = -1;
    }
    /* the flash: birds round the strike burst outward, then 83 % of the time the flock splits, and it stays loose ~15 s (Storms et al. 2019) */
    function strike(){
      hawk.hit = true; var FR = 110 * S;
      for (var fe = 0; fe < N; fe++){ if (role[fe]) continue; var ex0 = sxA[fe] - hawk.x, ey0 = syA[fe] - hawk.y, ed = Math.hypot(ex0, ey0) || 1;
        if (ed < FR){ var kick = (1 - ed / FR) * 150 * S; vx[fe] += ex0 / ed * kick; vy[fe] += ey0 / ed * kick; vz[fe] += (fe & 1 ? 1 : -1) * kick * 0.4; sk[fe] = 1; } }
      rome.dil = 15; if (R() < 0.83){ FORM.motion = 'cordon'; SEQ = MOTIONS.cordon; FORM.i = 0; FORM.t = 0; startPhrase('split'); BDY.did = 'cordon'; splitNow(); }
    }
    function flyHawk(dt, fl){
      var h = hawk, G = 95 * S, v = Math.hypot(h.VX, h.VY, h.VZ) || 1, ax = 0, ay = 0, az = 0, nm = 3 * G, rr = 5, T = 0, wT = 1, beat = -1, c1 = centroid(), dc = disc();
      h.pt += dt;
      var go = function(tx, ty, tz, sp, g){ var d = Math.hypot(tx, ty, tz) || 1; ax = (tx / d * sp - h.VX) * g; ay = (ty / d * sp - h.VY) * g; az = (tz / d * sp - h.VZ) * g; };
      var level = function(sp){ T = Math.max(-0.5 * G, Math.min(1.0 * G, (sp - v) * 1.4)); };
      if (h.phase === 5){
        var dx = h.pit[0] - h.X, dy = h.pit[1] - h.Y, d5 = Math.hypot(dx, dy);
        go(dx, dy, -h.Z, 150 * S, 2.2); level(150 * S);
        if ((d5 < 45 * S && h.pt > 1.4) || h.pt > 7){
          var ok = h.Y < c1[1] - 70 * S && clearDive([h.x, h.y], c1);
          if (ok){ h.phase = 0; h.pt = 0; h.hit = false;
            /* its mark: a bird on the edge of the flock nearest to it */
            var b = 1e9; h.tg = -1; for (var i = 0; i < N; i++){ if (role[i] || Math.hypot(sxA[i] - c1[0], syA[i] - c1[1]) > 120 * S) continue; var dd = Math.hypot(sxA[i] - h.x, syA[i] - h.y); if (dd < b){ b = dd; h.tg = i; } } }
          else if (++h.pass > 3 || !setPitch()){ h.phase = 3; h.pt = 0; } else h.pt = 0;
        }
      } else if (h.phase === 0){
        var q = h.tg >= 0 && h.tg < N && !role[h.tg] ? [sxA[h.tg], syA[h.tg], pz[h.tg], vx[h.tg], vy[h.tg]] : [c1[0], c1[1], 0, 0, 0];
        var tx = q[0] - h.X, ty = q[1] - h.y, tz = q[2] * 0.5 - h.Z, d0 = Math.hypot(tx, ty, tz), lead = Math.min(0.7, d0 / Math.max(v, 200 * S));
        go(tx + q[3] * lead, ty + q[4] * lead, tz, v, 5); nm = 9 * G; rr = 8;
        wT = h.pt < 0.4 ? 0.8 : 0.04; if (h.pt < 0.4){ beat = 1; T = 1.6 * G; }
        T += 3.6 * G * Math.max(0.3, h.VY / v) - 3.6 * G * v * v / (490 * S * 490 * S);
        /* the height the pull-out will need from this speed and angle */
        var need = v * v / (13 * G) * (1 - Math.hypot(h.VX, h.VZ) / v) + v * 0.06;
        if (!h.hit && d0 < 34 * S) strike();
        if (h.pt > 0.5 && (tx * h.VX + ty * h.VY < 0 || h.VY < 15 * S || h.y + need > fl - 30 * S || h.pt > 2.4)){ if (!h.hit) strike(); h.phase = 1; h.pt = 0; h.sx = h.VX >= 0 ? 1 : -1; if (h.sx > 0 ? h.X > xHi() - 190 * S : h.X < 40 + 190 * S) h.sx = -h.sx; }
      } else if (h.phase === 1){
        go(h.sx * 0.8, -0.62, -h.Z / (200 * S), v, 8); nm = 13 * G; rr = 11; wT = h.pt < 0.28 ? 0.5 : 1; T = -1.3 * G - 1.6 * G * Math.max(0, -h.VY / v);
        if ((h.VY < 0 && (v < 200 * S || h.y < H * 0.28)) || h.pt > 2.2){
          h.phase = 2; h.pt = 0; h.loops = 1 + R() * 0.7; h.dir = R() < 0.5 ? 1 : -1; var CR = h.cr = 145 * S;
          h.cx = h.X; h.cz = h.Z - h.sx * h.dir * CR;                                            /* it turns where it is, away from or toward us */
          if (h.cz > 60 * S){ h.dir = -h.dir; h.cz = h.Z - h.sx * h.dir * CR; }
          h.cz = Math.max(-CR, Math.min(0.3 * CR, h.cz)); h.cx = Math.max(CR + 36, Math.min(xHi() - CR + 10, h.cx));
          h.cy = Math.min(fl - 40 - 0.53 * (CR - h.cz), Math.max(0.53 * (CR + h.cz) + 16, Math.min(h.Y - 20 * S, H * 0.4)));
        }
      } else if (h.phase === 2){
        /* the level circle: along the tangent, leaning in or out by how far off the radius it is, lift doing the turning */
        var ox = h.X - h.cx, oz = h.Z - h.cz, od = Math.hypot(ox, oz) || 1, off = Math.max(-0.9, Math.min(0.9, (od - h.cr) / h.cr * 1.6)), sp2 = 132 * S;
        go(-oz / od * h.dir - ox / od * off, Math.max(-0.28, Math.min(0.28, (h.cy - h.Y) / (150 * S))), ox / od * h.dir - oz / od * off, sp2, 2.6);
        ax -= ox / od * sp2 * sp2 / h.cr; az -= oz / od * sp2 * sp2 / h.cr; level(sp2);
        if (h.pt > h.loops * 6.2832 * h.cr / sp2){ if (h.pass < 1 && R() < 0.5 && N > 40 && setPitch()){ h.pass++; h.phase = 5; h.pt = 0; } else { h.phase = 3; h.pt = 0; } }
      } else {
        go(dc && dc.x > W * 0.6 ? -1 : dc && dc.x < W * 0.4 ? 1 : (h.ex || (h.ex = h.X < W / 2 ? -1 : 1)), -0.3, -h.Z / (300 * S), 190 * S, 2); level(190 * S);
      }
      /* never behind the moon, whatever it is doing (a dive was chosen clear of it) */
      if (dc){ var mx = h.x - dc.x, my = h.y - dc.y, md = Math.hypot(mx, my) || 1, rm = h.phase === 0 ? dc.r + 30 * S + 8 : dc.r * 1.25 + 34 * S; if (md < rm){ var pu = ((1 - md / rm) * 14 + 1.5) * G * (h.phase === 0 ? 2 : 1); ax += mx / md * pu; ay += my / md * pu; nm += 4 * G; } }
      if (h.phase < 3){ var xf = h.x + h.VX * 0.45; if (xf > xHi() + 16) ax -= 5 * G; else if (xf < 24) ax += 5 * G; if (h.phase && (xf > xHi() + 16 || xf < 24)) nm = Math.max(nm, 6 * G); }
      var vsy = h.VY - 0.53 * h.VZ; if (h.phase === 1 || h.phase === 2){ var pk = h.y - (vsy < 0 ? vsy * vsy / (7 * G) - vsy * 0.12 : 0) + 25 * S;   /* it too may sail a little over the top */
        if (pk < 0 && vsy < 20 * S){ ay = Math.max(ay, 0) + (3 + Math.min(6, -pk * 0.12)) * G; ax += (h.VX >= 0 ? 1 : -1) * 4 * G * Math.max(0, -h.VY / v); if (h.VZ > 0) az -= 2 * G; nm = Math.max(nm, 8 * G); rr = 10; } }
      if (h.y + Math.max(0, h.VY) * 0.25 > fl - 24 * S){ ay -= 8 * G; nm = Math.max(nm, 13 * G); rr = 12; }
      /* THE SAME FLIGHT AS THE FLOCK'S: lift out of its back, roll before turn, gravity, thrust along the heading */
      var hx = h.VX / v, hy = h.VY / v, hz = h.VZ / v, par = ax * hx + ay * hy + az * hz, gp = -G * hy;
      var lx = ax - par * hx - gp * hx, ly = ay - par * hy - G - gp * hy, lz = az - par * hz - gp * hz, lm = Math.hypot(lx, ly, lz) || 1; lx /= lm; ly /= lm; lz /= lm; if (lm > nm) lm = nm;
      var bx = h.ux, by = h.uy, bz = h.uz, hb = bx * hx + by * hy + bz * hz; bx -= hb * hx; by -= hb * hy; bz -= hb * hz; var bl = Math.hypot(bx, by, bz) || 1; bx /= bl; by /= bl; bz /= bl;
      var rx = hy * bz - hz * by, ry = hz * bx - hx * bz, rz = hx * by - hy * bx, an = Math.atan2(rx * lx + ry * ly + rz * lz, bx * lx + by * ly + bz * lz), ro = Math.max(-rr, Math.min(rr, an * 7)) * dt, co = Math.cos(ro), si = Math.sin(ro);
      h.ux = bx * co + rx * si; h.uy = by * co + ry * si; h.uz = bz * co + rz * si; h.rt = (h.rt || 0) + (ro / dt - (h.rt || 0)) * Math.min(1, dt * 8);
      var lift = lm * Math.max(0.1, h.ux * lx + h.uy * ly + h.uz * lz); T += (h.phase === 0 ? 0 : 0.5) * G * hy;
      h.VX += (h.ux * lift + gp * hx + hx * T) * dt; h.VY += (h.uy * lift + G + gp * hy + hy * T) * dt; h.VZ += (h.uz * lift + gp * hz + hz * T) * dt;
      var v2 = Math.hypot(h.VX, h.VY, h.VZ) || 1, cl = v2 < 95 * S ? 95 * S / v2 : v2 > 520 * S ? 520 * S / v2 : 1; h.VX *= cl; h.VY *= cl; h.VZ *= cl;
      h.X += h.VX * dt; h.Y += h.VY * dt; h.Z += h.VZ * dt; h.x = h.X; h.y = h.Y - 0.53 * h.Z; if (h.y > fl - 6){ h.Y -= h.y - fl + 6; h.y = fl - 6; if (h.VY > 0) h.VY = 0; } h.vx = h.VX; h.vy = h.VY - 0.53 * h.VZ;
      h.roll = Math.atan2(h.ux * h.uz >= 0 ? 1 - -h.uy : h.uy + 1, 1);
      /* wings: folded and opened at a bird's speed; bursts of beats and long glides, beating when it must climb or speed up */
      h.w += (wT - h.w) * Math.min(1, dt * (wT < h.w ? 6 : 9));
      if (beat > 0) h.gliding = false; else if (h.phase < 2) h.gliding = true;
      else { h.gt -= dt; var wrk = T / G + Math.max(0, -hy) * 1.2; if (h.gt <= 0){ h.gliding = !h.gliding && wrk < 0.55; h.gt = h.gliding ? 1.1 + R() * 1.6 : 0.6 + R() * 0.7; } }
      h.fa += ((h.gliding ? 0 : 1) - h.fa) * Math.min(1, dt * 7); if (h.fa > 0.01) h.fph += dt * 6.2832 * (beat > 0 ? 5.6 : 4.4);
      if (h.phase === 3 && (h.x < -50 || h.x > W + 50 || h.y < -50) || h.pt > 25){ h.on = false; h.ex = 0; h.next = t + 15 + R() * 10; }
    }

    var K = 9, RN2, RS2;
    function step(dt){
      t += dt; formStep(dt); var BODY = !o.moon; if (BODY) bodyStep(dt); var look = (nbT++ & 1) === 0; if (look) grid(); RN2 = RN * RN; var cF = centroid();
      /* DILUTION: after an attack the Rome flocks spread out (~15 s); birds keep wider spacing while it lasts */
      if (rome.dil > 0) rome.dil -= dt; var dilF = 1 + 0.7 * Math.max(0, Math.min(1, rome.dil / 5)); RS2 = RS * RS * dilF * dilF;
      /* WAVE EVENTS: dark pulses run through the flock without any attack too -- ~3 pulses 0.86 s apart, ~3.5 s in all
         (Storms et al. 2019). Kicked off at the flock's edge: a few birds there startle, the startle spreads. */
      if (N > 40 && (plan.mode === 'day' || plan.mode === 'murmur')){
        rome.wave -= dt;
        if (rome.wave <= 0 && !rome.pulses){ rome.pulses = 2 + (R() < 0.6 ? 1 : 0); rome.pt = 0; rome.side = R() < 0.5 ? -1 : 1; rome.wave = 7 + R() * 9; }
        if (rome.pulses && (rome.pt -= dt) <= 0){
          rome.pulses--; rome.pt = 0.86;
          var e = -1, ev = -1e9; for (var q0 = 0; q0 < N; q0 += 3){ if (role[q0]) continue; var sc = px[q0] * rome.side; if (sc > ev){ ev = sc; e = q0; } }
          if (e >= 0) for (var q1 = 0; q1 < N; q1++){ var ddx0 = px[q1] - px[e], ddy0 = py[q1] - py[e]; if (ddx0 * ddx0 + ddy0 * ddy0 < 900 * S * S) sk[q1] = 1; }
        }
      }
      var fl = floorY();
      /* the peregrine: every ~15-25 s while there is a flock to hunt */
      if (o.falcon && N > 20 && (plan.mode === 'day' || plan.mode === 'murmur') && !hawk.on && t > hawk.next) launchHawk();
      if (hawk.on) flyHawk(dt, fl);
      hawk.al = (hawk.al || 0) + ((hawk.on && (hawk.phase === 5 || hawk.phase === 0) ? 1 : 0) - (hawk.al || 0)) * Math.min(1, dt * 0.9);
      /* the jet: fly, lay contrail samples, and move the roost off its line while it is near */
      var dodgeTo = 0;
      if (o.jet && !isNight && !jet.on && t > jet.next) launchJet();
      if (jet.on){
        var f = (t - jet.t0) / jet.dur;
        if (f >= 1){ jet.on = false; jet.next = t + 30 + R() * 18; }
        else {
          jet.x = jet.x0 + (jet.x1 - jet.x0) * f; jet.y = jet.y0 + (jet.y1 - jet.y0) * f;
          if (o.contrail && t - jet.lastS >= 0.06){ jet.lastS = t; TR.x.push(jet.x - jet.ux * 4.4 * JS()); TR.y.push(jet.y - jet.uy * 4.4 * JS()); TR.t.push(t); }
          var lf = (cF[0] - jet.x0) / ((jet.x1 - jet.x0) || 1), ly = jet.y0 + (jet.y1 - jet.y0) * lf;
          var ahead = (cF[0] - jet.x) * Math.sign(jet.x1 - jet.x0);
          if (ahead > -160 * S && ahead < 420 * S) dodgeTo = (cF[1] - dodge >= ly ? 1 : -1) * H * 0.14;
        }
      }
      dodge += (dodgeTo - dodge) * Math.min(1, dt * 1.1);
      while (TR.t.length && t - TR.t[0] > o.trail) { TR.x.shift(); TR.y.shift(); TR.t.shift(); }

      var b0 = -150 * S, b1 = fl - 74 * S, HR = 70 * S, HR2 = HR * HR, JR = 150 * S;
      var dec = Math.exp(-dt / 1.3), cat = Math.min(1, dt * 7), hm = home(), mn = o.moon;
      /* THE WIND, as the birds feel it. They fly through air that is itself moving (DX along the panel, DZ toward us), so into the wind they hang
         and work and with it they race; gusts roll through as patches carried on the wind, and jostle whoever is in them. WS = its speed, m/s */
      var WS = o.gust || 0, gs = 1 + Math.min(0.45, WS * 0.035) * (Math.sin(t * 0.43) * 0.6 + Math.sin(t * 1.1 + 1.7) * 0.4), DX = ((o.drift && o.drift[0]) || 0) * gs, DY = (o.drift && o.drift[1]) || 0, DZ = ((o.drift && o.drift[2]) || 0) * gs;
      var gA = Math.min(1.5, Math.pow(WS / 10, 1.5)) * 95 * S * 0.75, gL = 1 / (70 * S), GTX = DX * t * 1.3 + 40 * S * t;
      for (var i = 0; i < N; i++){
        var x = px[i], y = py[i], z = pz[i], ro = role[i];
        var cx = Math.max(0, Math.min(GX - 1, ((x - X0) / RN) | 0)), cy = Math.max(0, Math.min(GY - 1, ((y - Y0) / RN) | 0)),
            cz = Math.max(0, Math.min(GZ - 1, ((z - Z0) / RN) | 0));
        var urg = 0, n = 0, ax = 0, ay = 0, az = 0, mx = 0, my = 0, mz = 0, sx = 0, sy = 0, sz = 0, sN = 0;
        var nb = i * 11;
        if (!look){ n = NB[nb]; ax = NB[nb + 1]; ay = NB[nb + 2]; az = NB[nb + 3]; mx = NB[nb + 4]; my = NB[nb + 5]; mz = NB[nb + 6]; sx = NB[nb + 7]; sy = NB[nb + 8]; sz = NB[nb + 9]; sN = NB[nb + 10]; }
        else { search:
        for (var zz = cz - 1; zz <= cz + 1; zz++){ if (zz < 0 || zz >= GZ) continue;
          for (var yy = cy - 1; yy <= cy + 1; yy++){ if (yy < 0 || yy >= GY) continue;
            for (var xx = cx - 1; xx <= cx + 1; xx++){ if (xx < 0 || xx >= GX) continue;
              var c = xx + GX * (yy + GY * zz);
              for (var q = start[c], qe = start[c + 1]; q < qe; q++){
                var j = order[q]; if (j === i) continue;
                var ddx = px[j] - x, ddy = py[j] - y, ddz = pz[j] - z, d2 = ddx * ddx + ddy * ddy + ddz * ddz;
                if (d2 > RN2) continue;
                if (d2 < RS2 && d2 > 1e-4){ var w = 1 / d2; sx -= ddx * w; sy -= ddy * w; sz -= ddz * w; }
                if (sk[j] > sN) sN = sk[j];
                /* a bird going home flocks only with others going home: lined up with the stayers it was carried away
                   from the moon (measured: 71 'going home' birds flying off at -88 px/s); spacing still holds for all */
                if (role[j] !== ro) continue;
                ax += vx[j]; ay += vy[j]; az += vz[j]; mx += ddx; my += ddy; mz += ddz;
                if (++n >= K) break search;
              } } } }
        if (look){ NB[nb] = n; NB[nb + 1] = ax; NB[nb + 2] = ay; NB[nb + 3] = az; NB[nb + 4] = mx; NB[nb + 5] = my; NB[nb + 6] = mz; NB[nb + 7] = sx; NB[nb + 8] = sy; NB[nb + 9] = sz; NB[nb + 10] = sN; } }
        /* startle: fades on its own, caught from the most startled neighbour a beat later -> a travelling wave */
        var s = sk[i] * dec; if (sN * 0.92 > s) s += (sN * 0.92 - s) * cat;
        var al = (ro ? 1.6 : 3.6) * (1 + 0.6 * s);                                     /* a startled flock aligns harder: the wave turns them together */
        var fx = 0, fy = 0, fz = 0;
        var coh = ro === 0 ? 0.3 + 0.4 * (1 - FORM.w) : 0.7;                              /* the form shapes the flock; cohesion only keeps it soft */
        if (n){ fx += (ax / n - vx[i]) * al + mx / n * coh; fy += (ay / n - vy[i]) * al + my / n * coh; fz += (az / n - vz[i]) * al + mz / n * coh;
          fx += sx * 900 * S; fy += sy * 900 * S; fz += sz * 900 * S; }
        if (ro === 0){
          /* the form: steer for this bird's place in it -- fast when far, easing in when close */
          var fw = FORM.w, sat = uh[i] < FORM.sat;
          if (BODY){
            bodyTarget(i, sat && uk[i] > 0.6); var ex2 = TG[0] - x, ey2 = TG[1] - y, ez2 = TG[2] - z, em = Math.hypot(ex2, ey2, ez2) || 1, cl2 = Math.min(1.25 * em, 78 * S) / em, g2 = sat ? 1.8 : 2.4;
            fx += (TG[3] - DX + ex2 * cl2 - vx[i]) * g2; fy += (TG[4] - DY + ey2 * cl2 - vy[i]) * g2; fz += (TG[5] - DZ + ez2 * cl2 - vz[i]) * g2;
          } else if (fw > 0.01 || sat){
            var ft = formTarget(i), rx = ft[0] - x, ry = ft[1] - y, rd = Math.hypot(rx, ry) || 1, want = Math.min(VMAX * (sat ? 0.95 : 1.15), rd * 1.8 + 30 * S), gk = sat ? 1.0 : 2.0 * fw;
            /* a bird cannot hover on its slot: far from it, it flies for it; close by, the pull fades and lining up with its neighbours takes over, so
               the body wheels TOGETHER round its place instead of every bird milling round its own point */
            var pf = Math.min(1, rd / (95 * S)), pf2 = pf * pf; want = Math.max(want, 100 * S);
            fx += (rx / rd * want - DX - vx[i]) * gk * pf2 + rx * 0.55; fy += (ry / rd * want - vy[i]) * gk * pf2 + ry * 0.55; fz += ((ft[2] || 0) - z) * 1.2 * (sat ? 0.5 : fw);   /* depth too: the sheet's tilt is real */
          }
          if (!BODY && fw < 0.99 && !sat){
            /* 'roam': the original pull to a wandering point, growing with distance -- the flock is one body that ranges */
            var qx2 = roost.x - x, qy2 = roost.y - y, qd2 = Math.hypot(qx2, qy2, z) || 1, pl = (0.10 + Math.min(1, qd2 / (220 * S)) * 0.9) * (1 - fw);
            fx += qx2 / qd2 * pl * 55 * S; fy += qy2 / qd2 * pl * 55 * S; fz -= z / qd2 * pl * 55 * S;
          }
          /* it looks ahead: momentum means the turn must start before the edge, not at it */
          var xa1 = x + vx[i] * 0.55, zs = BODY ? ZK * z : 0, vs1 = vy[i] - (BODY ? ZK * vz[i] : 0), ya1 = y - zs + vs1 * 0.45;
          if (ya1 < b0) fy += (b0 - ya1) * 1.2; else if (ya1 > b1) fy -= (ya1 - b1) * 2.2;
          var mg1 = 14 * S + 14; 
          var sm = 90 * S + 20; if (xa1 < -sm) fx += (-sm - xa1) * 1.2; else if (xa1 > W + sm) fx -= (xa1 - W - sm) * 1.2;
          /* keep off the moon unless going home (a bird just out of it is pushed clear) */
          if (mn){ var ox = x - mn.x, oy = y - mn.y, od = Math.hypot(ox, oy) || 1, orr = mn.r * 1.6;
            if (od < orr){ var ok = (1 - od / orr) * 750 * S; fx += ox / od * ok; fy += oy / od * ok; } }
        } else {
          /* going home: into the moon, the group funnelling as it nears the disc */
          var qx = (o.moon ? hm.x : exx[i]) - x, qy = (o.moon ? hm.y : exy[i]) - y, qd = Math.hypot(qx, qy) || 1, fun = 1 + 1.5 * (1 - Math.min(1, qd / (hm.r * 4)));
          fx += qx / qd * 140 * S * fun; fy += qy / qd * 140 * S * fun; fz -= z * 0.8;
          /* and kill the sideways swing near the disc, so they fly in rather than round it */
          if (qd < hm.r * 3 && ek[i] !== 1){ var vr = (vx[i] * qx + vy[i] * qy) / qd; fx -= (vx[i] - vr * qx / qd) * 3; fy -= (vy[i] - vr * qy / qd) * 3; }
        }
        if (ek[i] === 2 && ro){ var dR = Math.hypot(exx[i] - x, exy[i] - y), fw2 = 1 - Math.min(1, dR / (230 * S)); far[i] = Math.min(1, Math.max(far[i], far[i] + (fw2 - far[i]) * Math.min(1, dt * 4)) + (dR < 26 * S ? dt * 0.9 : 0)); }
        else if (far[i] > 0) far[i] = Math.max(0, far[i] - dt * 0.55);
        if (z > ZD) fz -= (z - ZD) * (BODY ? 1 : 3); else if (z < -ZD * 1.4) fz += (-ZD * 1.4 - z) * (BODY ? 1 : 3);
        if (hawk.on){ var hx = (BODY ? sxA[i] : x) - hawk.x, hy = (BODY ? syA[i] : y) - hawk.y, h2 = hx * hx + hy * hy;
          if (h2 < HR2 * 4){ var hdd = Math.sqrt(h2) || 1, k2 = (1 - Math.min(1, hdd / (HR * 2))) * 900 * S; fx += hx / hdd * k2; fy += hy / hdd * k2; fz += (i & 1 ? 1 : -1) * k2 * 0.4;
            if (hdd < HR * 1.2) s = 1; } }
        if (jet.on){
          /* ahead of the jet (or just under it) and near its line: scatter off the line, sideways in depth too */
          var jx = x - jet.x, jy = y - jet.y, along = jx * jet.ux + jy * jet.uy, cross = -jx * jet.uy + jy * jet.ux, ac = Math.abs(cross);
          if (along > -50 * S && along < JR * 2.2 && ac < JR){
            var kj = (1 - ac / JR) * (1 - Math.max(0, along) / (JR * 2.2)) * 1100 * S, sg = cross >= 0 ? 1 : -1;
            fx += -jet.uy * sg * kj; fy += jet.ux * sg * kj; fz += (i & 1 ? 1 : -1) * kj * 0.3;
            if (ac < JR * 0.7 && along < JR * 1.4) s = 1; } }
        /* the floor: nothing goes below the hero's sky, whatever chases it */
        var zt = BODY ? ZK * z : 0, vt = vy[i] - (BODY ? ZK * vz[i] : 0), yt = y - zt; if (yt > fl - 20 * S && far[i] < 0.15) fy -= (yt - fl + 20 * S) * 14;
        /* pulling out of a dive takes room: start as soon as the height left is what the pull needs */
        if (vt > 0 && far[i] < 0.15 && !(ek[i] === 2 && ro)){ var pu = yt + vt * vt / (110 * S) + vt * 0.22 - (fl - 26 * S - 14); if (pu > 0){ fy -= Math.min(5, 1 + pu * 0.15) * 95 * S; urg = 1; } }
        if (DZ && !BODY) fz += (-DZ - vz[i]) * 0.5;
        if (gA > 1){ var ga = (x - GTX) * gL, gb = y * gL; fx += gA * 0.5 * Math.sin(ga + 1.7 * Math.sin(gb * 0.8 + t * 0.4)); fy += gA * Math.sin(ga * 1.4 + gb * 1.1 + 2.1); fz += gA * 0.6 * Math.sin(ga * 0.8 - gb * 1.6 + 4); }
        sk2[i] = s;
        /* FLYING, not sliding. What the rules above ask for (fx, fy, fz) is only a wish; a bird gets it by flying:
             LIFT points out of its back and nothing else does. To turn it must first ROLL so that lift points into the turn, at a limited
               roll rate, and it can only pull so many g: so it turns on banked arcs and cannot reverse or slide sideways.
             GRAVITY is always there: part of the lift holds it up, diving gains speed, climbing costs it.
             THRUST along its heading is modest: speed changes slowly round its own cruising speed. */
        var G = 95 * S, lag = Math.min(1, dt * (7 + 9 * s + 14 * urg)), vs = Math.hypot(vx[i], vy[i], vz[i]) || 1, hx1 = vx[i] / vs, hy1 = vy[i] / vs, hz1 = vz[i] / vs;
        dax[i] += (fx - dax[i]) * lag; day[i] += (fy - 0.8 * vy[i] - day[i]) * lag; daz[i] += (fz - daz[i]) * lag;
        var wx1 = dax[i], wy1 = day[i], wz1 = daz[i];
        /* the startle is a ZIG: a hard roll one way and back, all the birds the same way round, a beat after their neighbours. The wings
           flash broadside as they roll: that is what the dark waves crossing a real flock are (Hemelrijk et al. 2015) */
        if (s > 0.25){ var zg = Math.sin(6.2832 * Math.min(1, (1 - s) / 0.7)) * 1.9 * G * rome.side; wx1 += -hz1 * zg; wz1 += hx1 * zg; }
        var par = wx1 * hx1 + wy1 * hy1 + wz1 * hz1, gp = -G * hy1;
        var l0x = wx1 - par * hx1 - gp * hx1, l0y = wy1 - par * hy1 - G - gp * hy1, l0z = wz1 - par * hz1 - gp * hz1, lm = Math.hypot(l0x, l0y, l0z) || 1;
        var tx1 = l0x / lm, ty1 = l0y / lm, tz1 = l0z / lm, nm = (2.4 + 2.2 * s + (ro ? 2.5 : 0) + 2.6 * urg) * G; if (lm > nm) lm = nm;
        /* its back, squared up to where it now points; then it ROLLS about its own body toward the lift it needs, the short way round */
        var bx1 = ux3[i], by1 = uy3[i], bz1 = uz3[i], hb = bx1 * hx1 + by1 * hy1 + bz1 * hz1; bx1 -= hb * hx1; by1 -= hb * hy1; bz1 -= hb * hz1;
        var bl = Math.hypot(bx1, by1, bz1) || 1; bx1 /= bl; by1 /= bl; bz1 /= bl;
        var rx1 = hy1 * bz1 - hz1 * by1, ry1 = hz1 * bx1 - hx1 * bz1, rz1 = hx1 * by1 - hy1 * bx1;
        var an1 = Math.atan2(rx1 * tx1 + ry1 * ty1 + rz1 * tz1, bx1 * tx1 + by1 * ty1 + bz1 * tz1), rr1 = 7.5 + 5 * s + 6 * urg, ro1 = Math.max(-rr1, Math.min(rr1, an1 * (9 + 7 * urg))) * dt, co1 = Math.cos(ro1), si1 = Math.sin(ro1);
        bx1 = bx1 * co1 + rx1 * si1; by1 = by1 * co1 + ry1 * si1; bz1 = bz1 * co1 + rz1 * si1; ux3[i] = bx1; uy3[i] = by1; uz3[i] = bz1;
        var dt1 = bx1 * tx1 + by1 * ty1 + bz1 * tz1;
        var lift = lm * Math.max(0.1, dt1), hw1 = Math.max(-1, Math.min(1, -(hx1 * DX + hz1 * DZ) / (45 * S))), c1x = 104 * S * cr[i] * (1 + 0.25 * s) * (ro ? 1.15 : 1) * (1 + 0.15 * hw1);   /* hw1: how squarely it heads into the wind -- birds fly faster through the air upwind and ease off downwind */
        var th1 = Math.max(-0.6 * G, Math.min(0.8 * G, par * 0.7)) + (c1x - vs) * 0.8 + 0.4 * G * hy1 - (gl[i] ? 0.1 * G : 0);
        /* lift out of its back, minus the weight's share across the heading, plus thrust along it */
        var nvx = vx[i] + (bx1 * lift + gp * hx1 + hx1 * th1) * dt, nvy = vy[i] + (by1 * lift + G + gp * hy1 + hy1 * th1) * dt, nvz = vz[i] + (bz1 * lift + gp * hz1 + hz1 * th1) * dt;
        var sp = Math.hypot(nvx, nvy, nvz) || 1, hi = c1x * 1.45, lo1 = c1x * 0.66, cl = sp > hi ? hi / sp : sp < lo1 ? lo1 / sp : 1;
        vx[i] = nvx * cl; vy[i] = nvy * cl; vz[i] = nvz * cl;
        if (yt > fl && vt > 0) vy[i] = Math.min(vy[i], BODY ? ZK * vz[i] : 0);
        /* THE WINGS ANSWER THE WORK: climbing, speeding up and pulling a tight turn beat harder and deeper; going down or easing along it
           stops and glides (starlings flap in bursts with short glides between) */
        var wk = Math.max(0, Math.min(1.3, 0.42 - hy1 * 1.1 + th1 / G * 0.5 + (lm / G - 1) * 0.22 + s * 0.6 + 0.34 * hw1)); ef[i] += (wk - ef[i]) * Math.min(1, dt * 5);
        gt[i] -= dt; if (gt[i] <= 0){ gl[i] = (!gl[i] && s < 0.3 && R() < 0.95 - ef[i] * 0.9) ? 1 : 0; gt[i] = gl[i] ? 0.25 + R() * 0.8 * (1.2 - Math.min(1, ef[i])) : 0.45 + R() * 1.1; }
        if (s > 0.3 || ef[i] > 0.95) gl[i] = 0;
        am[i] += ((gl[i] ? 0 : 0.6 + 0.4 * Math.min(1, ef[i])) - am[i]) * Math.min(1, dt * 11);
        if (am[i] > 0.03) ph[i] += fr[i] * (0.88 + 0.22 * ef[i]) * dt;
      }
      var tmp = sk; sk = sk2; sk2 = tmp; ALL[12] = sk;
      for (var p = 0; p < N; p++){ var sf = 1 - 0.55 * far[p]; px[p] += (vx[p] + DX) * sf * dt; py[p] += (vy[p] + DY) * sf * dt; pz[p] += (vz[p] + DZ) * dt;
        if (ek[p] === 2 && role[p] && far[p] > 0.15){ var kf2 = Math.min(1, dt * 2.2 * far[p]); px[p] += (exx[p] - px[p]) * kf2; py[p] += (exy[p] - py[p]) * kf2; }
        if (BODY){ if (py[p] - ZK * pz[p] > fl) py[p] = fl + ZK * pz[p]; PX(p); } else { if (py[p] > fl) py[p] = fl; sxA[p] = px[p]; syA[p] = py[p]; skA[p] = 1; } }
      populate(dt);
      st.steps++;
    }
    function JS(){ return 3.15 * Math.max(0.6, S); }             /* jet glyph scale: the old 3 x 1.05 on desktop */

    /* THE CONTRAIL. Each sample's age sets everything: a gap behind the engines (forms ~0.2 s back), crisp twin lines
       that part slightly and fade, and haze that widens (more in moist air: o.spread), drifts with the wind aloft and
       wobbles apart (frozen per-position noise, so it breaks up rather than writhing).
       The haze is one soft puff per sample, radius jittered by position (lumps), alpha set so the overlap of
       neighbouring puffs adds up to the intended density -- no strokes, so no seams between age bins. */
    function drawTrail(){
      var n = TR.t.length; if (n < 2) return;
      /* drift: slight. A trail drifting ALONG itself is invisible in the real sky (it runs past both horizons), but on the
       panel the full 0.28 px/s per mph slid tonight's (101 mph) trail 280 px off one side in 10 s */
      var life = o.trail, wpx = o.wind * 0.06 * S, pxp = -TR.uy, pyp = TR.ux, js = JS(), sprd = o.spread;
      var c1 = Math.max(11, life * 0.8), c0 = c1 * 0.55;                          /* the crisp lines last the whole crossing, then fade */
      var gap = (120 * S + 20) * 0.06;                                             /* px between samples */
      function at(k, a, off){
        var bx = TR.x[k], by = TR.y[k], wob = Math.min(a, 14) * (0.2 * Math.sin(bx * 0.013 + 0.7) + 0.12 * Math.sin(bx * 0.041 + 2.1) + 0.04 * Math.sin(bx * 0.097 + 4.4)) * S * Math.min(1, sprd * 0.6);   /* break-up grows with the spread: dry trails stay straight */
        return [bx + wpx * a + pxp * off, by + 0.25 * a + pyp * off + wob];
      }
      fx2.setTransform(FQ, 0, 0, FQ, 0, 0); fx2.clearRect(0, 0, W, H);
      var any = false;
      for (var k = 0; k < n; k++){
        var a = t - TR.t[k], A = 0.22 * Math.min(1, sprd) * ramp(a, 0.6, 4) * (1 - ramp(a, life * 0.5, life));
        if (A <= 0.004) continue;
        var p = at(k, a, 0); if (p[0] < -80 || p[0] > W + 80) continue;
        var lump = 0.75 + 0.5 * (0.5 + 0.5 * Math.sin(TR.x[k] * 0.031 + 1.9) * Math.sin(TR.x[k] * 0.011));
        var r = (0.9 + a * 0.15 * sprd) * Math.max(0.6, S) * 1.2 * lump + 0.8;     /* slim: the planes are small */
        var m = Math.max(1, 2 * r / gap), ap = 1 - Math.pow(1 - A, 1 / m);
        fx2.fillStyle = 'rgba(255,255,255,' + ap.toFixed(4) + ')'; fx2.beginPath(); fx2.arc(p[0], p[1], r, 0, 6.2832); fx2.fill(); any = true;
      }
      if (any){ ctx.imageSmoothingEnabled = true; ctx.imageSmoothingQuality = 'high'; ctx.drawImage(fc, 0, 0, W, H); }
      /* the twin lines, crisp: ONE stroke per line with an alpha gradient running along it, from the newest point
         (just behind the engines) back to where it has faded out. Alpha is a smooth function of age, and age runs
         evenly along the trail, so the trail dissolves continuously from its old end toward the plane -- no end ever
         shows (user: "i dont like seeing the end of the contrails, i want them to just fade naturally in the right
         direction"; the old per-age-bin strokes faded in ~65 px steps that read as cut ends) */
      var kA = 0; while (kA < n - 1 && t - TR.t[kA] > c1) kA++;
      if (n - 1 - kA >= 2){
        var aAt = function(kk){ var a = t - TR.t[kk]; return 0.88 * ramp(a, 0.12, 0.6) * (1 - ramp(a, c0, c1)); };
        ctx.lineCap = 'butt'; ctx.lineJoin = 'round'; ctx.lineWidth = Math.max(0.6, 0.75 * S + 0.15);
        [-1, 1].forEach(function(sd){
          var sepAt = function(kk){ return sd * (ENG * 0.55 + (t - TR.t[kk]) * 0.08) * js * 0.45; };
          var q0 = at(kA, t - TR.t[kA], sepAt(kA)), q1 = at(n - 1, t - TR.t[n - 1], sepAt(n - 1));
          if (Math.hypot(q1[0] - q0[0], q1[1] - q0[1]) < 1) return;
          var g = ctx.createLinearGradient(q0[0], q0[1], q1[0], q1[1]), M = 24;
          for (var j = 0; j <= M; j++){ var kk = Math.round(kA + (n - 1 - kA) * j / M); g.addColorStop(j / M, 'rgba(255,255,255,' + aAt(kk).toFixed(3) + ')'); }
          ctx.strokeStyle = g; ctx.beginPath();
          for (var k3 = kA; k3 < n; k3++){ var pq = at(k3, t - TR.t[k3], sepAt(k3)); if (k3 === kA) ctx.moveTo(pq[0], pq[1]); else ctx.lineTo(pq[0], pq[1]); }
          ctx.stroke();
        });
      }
    }
    function drawJet(){
      if (!jet.on || !JETP || jet.x < -80 || jet.x > W + 80) return;
      var js = JS(), g = ctx.createLinearGradient(0, -0.5, 0, 0.5);
      g.addColorStop(0, '#5d6d89'); g.addColorStop(0.45, '#39465f'); g.addColorStop(1, '#2c3750');
      ctx.save(); ctx.translate(jet.x, jet.y); ctx.rotate(Math.atan2(jet.uy, jet.ux)); ctx.scale(js, js); ctx.globalAlpha = 0.95;
      JETP.forEach(function(p){ ctx.fillStyle = p[1] === 'FUSE' ? g : p[1]; ctx.fill(p[0]); });
      ctx.strokeStyle = 'rgba(255,255,255,.5)'; ctx.lineWidth = 0.13; ctx.beginPath(); ctx.moveTo(3.9, -0.3); ctx.quadraticCurveTo(0.2, -0.52, -3.1, -0.34); ctx.stroke();
      ctx.restore();
    }
    /* THE PEREGRINE from below, pointing +x, about 21 px across with its wings out on desktop.
       Shape: w = spread (~0.1 in the stoop: wings swept tight, a teardrop; 1 after it). The beat changes the planform,
       not just the span: on the upstroke the wings bend at the wrist and sweep back, on the downstroke they reach out
       straight. Banking (roll, from its turn rate) tilts it: the wing on the side it leans toward foreshortens and turns
       toward the darker slate of the upperside. Tones, as seen from below against the sky: a dark hood and moustache,
       a paler barred body, underwings pale at the arm darkening to near-black primaries with a dark trailing edge,
       and a tail with a dark band near its tip. */
    function lerpC(a, b, f){ return 'rgb(' + Math.round(a[0] + (b[0] - a[0]) * f) + ',' + Math.round(a[1] + (b[1] - a[1]) * f) + ',' + Math.round(a[2] + (b[2] - a[2]) * f) + ')'; }
    /* dark, as a bird against the sky reads; the tones are the difference between them, not a grey bird (first pass was ~+40 lighter: a toy plane) */
    var HK = { arm: [60, 68, 86], hand: [16, 20, 30], slate: [30, 37, 52], belly: [64, 72, 90], flank: [22, 28, 40], hood: [12, 15, 23], tail: [44, 51, 67] };
    /* THE PEREGRINE IN 3-D, about 20 px across on desktop. A planform in its own frame (f forward, r right, b out of its back) is bent by the
       beat, folded by w (0 the stoop's teardrop, 0.5 the M of a fast glide, 1 the open anchor), then put in the air and seen from below. Which
       face shows decides its tones: the paler, barred underwing with a dark hand, or the slate of its back when it banks away. */
    var WF = { o: [2.2, 0.7, 3.0, 4.1, 2.0, 7.2, -1.4, 10.6, -0.6, 7.4, -1.1, 4.2, -1.9, 0.8], m: [2.2, 0.75, 3.4, 3.1, 1.4, 5.0, -3.6, 6.3, -1.6, 4.4, -0.6, 3.0, -1.9, 0.7], c: [2.2, 0.8, 2.7, 1.45, -0.4, 1.6, -5.0, 0.7, -2.6, 0.5, -1.5, 0.4, -1.9, 0.3] };
    function drawHawk(){
      var h = hawk; if (!h.on) return; var CT = 0.848, ST = 0.53, v = Math.hypot(h.VX, h.VY, h.VZ) || 1;
      var k = (0.71 * S + 0.22) * (o.zoom || 1) * Math.max(0.65, Math.min(1.5, 1 + h.Z / (480 * S)));
      var hx = h.VX / v, hy = h.VY / v, hz = h.VZ / v, bx = h.ux, by = h.uy, bz = h.uz, hb = bx * hx + by * hy + bz * hz; bx -= hb * hx; by -= hb * hy; bz -= hb * hz;
      var rx = hy * bz - hz * by, ry = hz * bx - hx * bz, rz = hx * by - hy * bx;
      var P = function(f, r, b){ return [h.x + k * (hx * f + rx * r + bx * b), h.y + k * ((hy * f + ry * r + by * b) * CT - (hz * f + rz * r + bz * b) * ST)]; };
      var q = h.fph + 0.4 * Math.sin(h.fph), a = h.fa * Math.min(1, h.w * 1.3), up = Math.max(0, -Math.sin(q)) * a, we = h.w * (1 - 0.3 * up);
      var rock = (1 - a) * h.w * (0.05 * Math.sin(t * 1.3) + 0.03 * Math.sin(t * 3.1 + 1)), th0 = a * (0.62 * Math.cos(q) + 0.06) + (1 - a) * 0.07 * h.w, t20 = th0 + 0.42 * a * Math.sin(q) + (h.phase === 1 ? 0.28 * h.w : 0);   /* under load the hands bend up */
      var A = we < 0.5 ? WF.c : WF.m, B = we < 0.5 ? WF.m : WF.o, u = we < 0.5 ? we * 2 : we * 2 - 1;
      /* the sun on it: as on the flock (draw() above) */
      var LT = o.light, lk = LT ? LT.k : 0, sun3 = function(c, nx, ny, nz){ if (lk < 0.02) return c; var d = LT.d, nl = nx * d[0] + ny * d[1] + nz * d[2], nv = ny * ST + nz * CT, m = Math.hypot(d[0], d[1] + ST, d[2] + CT) || 1, nh = Math.abs(nx * d[0] + ny * (d[1] + ST) + nz * (d[2] + CT)) / m;
        var I = Math.min(0.75, (nl * nv > 0 ? Math.abs(nl) * 0.42 + Math.pow(nh, 18) * 0.5 : Math.abs(nl) * 0.16) * lk); return [c[0] + (LT.c[0] - c[0]) * I, c[1] + (LT.c[1] - c[1]) * I, c[2] + (LT.c[2] - c[2]) * I]; };
      var mix3 = function(a, b, f){ return [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f]; };
      var wing = function(sd){
        var th = th0 + sd * rock, t2 = t20 + sd * rock, p = [], i, ow = A[3] + (B[3] - A[3]) * u, c1 = Math.cos(th), s1 = Math.sin(th), c2 = Math.cos(t2), s2 = Math.sin(t2);
        for (i = 0; i < 14; i += 2){ var f = A[i] + (B[i] - A[i]) * u, out = A[i + 1] + (B[i + 1] - A[i + 1]) * u, inn = Math.min(out, ow), ext = out - inn; p.push(P(f, sd * (inn * c1 + ext * c2), inn * s1 + ext * s2)); }
        var nx = bx * c1 - rx * sd * s1, ny = by * c1 - ry * sd * s1, nz = bz * c1 - rz * sd * s1, top = ramp(ny * ST + nz * CT, -0.15, 0.15);   /* 1 = we see its back */
        var g = ctx.createLinearGradient(p[0][0], p[0][1], p[3][0] + 0.01, p[3][1]); var C0 = sun3(mix3(HK.arm, [40, 49, 68], top), nx, ny, nz), C1 = sun3(mix3([44, 51, 67], HK.slate, top), nx, ny, nz), C2 = sun3(HK.hand, nx, ny, nz); g.addColorStop(0, lerpC(C0, C0, 0)); g.addColorStop(0.5, lerpC(C1, C1, 0)); g.addColorStop(1, lerpC(C2, C2, 0));
        ctx.fillStyle = g; ctx.beginPath(); ctx.moveTo(p[0][0], p[0][1]); ctx.quadraticCurveTo(p[1][0], p[1][1], p[2][0], p[2][1]);
        ctx.quadraticCurveTo(p[2][0] + (p[2][0] - p[1][0]) * 0.45, p[2][1] + (p[2][1] - p[1][1]) * 0.45, p[3][0], p[3][1]); ctx.quadraticCurveTo(p[4][0], p[4][1], p[5][0], p[5][1]); ctx.lineTo(p[6][0], p[6][1]); ctx.closePath(); ctx.fill();
        ctx.strokeStyle = 'rgba(16,20,30,.7)'; ctx.lineWidth = 0.45 * k; ctx.stroke();   /* keeps an edge-on wing a line, not nothing */
      };
      ctx.save(); ctx.lineJoin = ctx.lineCap = 'round';
      var far = rz > 0 ? -1 : 1; wing(far);
      /* the tail: shut in the dive, fanned to brake, twisted to steer */
      var fan = 0.75 + 0.35 * h.w + (h.phase === 1 ? 0.9 : h.phase === 2 ? 0.25 : 0), tw = Math.max(-0.5, Math.min(0.5, (h.rt || 0) * 0.14)), ct = Math.cos(tw), st0 = Math.sin(tw);
      var t1 = P(-2.6, 0.6 * ct, 0.6 * st0), t3 = P(-7.1, fan * ct, fan * st0), t4 = P(-7.4, 0, 0), t5 = P(-7.1, -fan * ct, -fan * st0), t6 = P(-2.6, -0.6 * ct, -0.6 * st0);
      ctx.fillStyle = lerpC(HK.tail, HK.slate, ramp(by * ST + bz * CT, -0.15, 0.15)); ctx.beginPath(); ctx.moveTo(t1[0], t1[1]); ctx.lineTo(t3[0], t3[1]); ctx.quadraticCurveTo(t4[0], t4[1], t5[0], t5[1]); ctx.lineTo(t6[0], t6[1]); ctx.closePath(); ctx.fill(); ctx.lineWidth = 0.4 * k; ctx.strokeStyle = 'rgba(16,20,30,.75)'; ctx.stroke();
      /* the body: a solid of discs, so it is a spindle from the side and a round dot head-on */
      var BD = [[-3.2, 0.5], [-2.2, 0.75], [-1, 1.0], [0.3, 1.17], [1.5, 1.2], [2.6, 1.02], [3.4, 0.92]];
      ctx.fillStyle = lerpC([54, 62, 79], [36, 44, 61], ramp(by * ST + bz * CT, -0.2, 0.2)); for (var j = 0; j < BD.length - 1; j++){ var n0 = BD[j], n1 = BD[j + 1]; for (var e = 0; e < 3; e++){ var l = e / 3, c = P(n0[0] + (n1[0] - n0[0]) * l, 0, 0); ctx.beginPath(); ctx.arc(c[0], c[1], k * (n0[1] + (n1[1] - n0[1]) * l), 0, 6.2832); ctx.fill(); } }
      ctx.fillStyle = lerpC(HK.hood, HK.hood, 0); [[3.4, 0.9], [4.0, 0.74], [4.6, 0.4]].forEach(function(d){ var c = P(d[0], 0, 0); ctx.beginPath(); ctx.arc(c[0], c[1], k * d[1], 0, 6.2832); ctx.fill(); });
      wing(-far); ctx.restore();
    }

    /* EACH BIRD IN 3-D, seen by someone on the ground looking up at it (CAMERA below): its heading and its back are known, so its wings are
       placed in space and projected. Crossing side-on it is a slim body with wings rising and falling; banked toward us it opens into a
       full silhouette; coming or going it is a thin line. The inner wing leads the beat, the hand follows, and on the upstroke the hand
       folds in and sweeps back. Darker and thicker = nearer, and showing more wing. */
    /* HAZE: six depths. The far birds are paler, bluer, thinner and smaller, the sky showing through them; the near ones dark and crisp. [r,g,b,alpha,width] */
    var INK = [[44, 64, 104, 0.2, 0.55], [38, 56, 94, 0.36, 0.66], [28, 42, 76, 0.52, 0.76], [18, 29, 56, 0.7, 0.88], [11, 18, 38, 0.86, 1.02], [6, 10, 24, 0.97, 1.18]], CT = Math.cos(0.56), ST = Math.sin(0.56);   /* 32 deg up */
    var GL = [new Float32Array(MAX * 12), new Float32Array(MAX * 12), new Float32Array(MAX * 12)], gn = [0, 0, 0];   /* sunlit wings, by how brightly */
    var bucket = new Uint8Array(MAX);
    function draw(){
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, W, H);
      drawTrail(); drawJet();
      ctx.lineCap = 'round'; ctx.lineJoin = 'round';
      var MD = disc(); var L0 = (2.1 * S * o.size + 0.8) * 1.3, LT = o.light || null, lk = LT ? LT.k : 0, lx = 0, ly = 0, lz = 0, qx = 0, qy = 0, qz = 0; gn[0] = gn[1] = gn[2] = 0;
      if (lk > 0.02){ lx = LT.d[0]; ly = LT.d[1]; lz = LT.d[2]; qx = lx; qy = ly + ST; qz = lz + CT; var ql = Math.hypot(qx, qy, qz) || 1; qx /= ql; qy /= ql; qz /= ql; }   /* q: halfway between the sun and us, for the glint */
      for (var i = 0; i < N; i++){ var z = pz[i]; var dp = (o.moon ? (z / ZD + 1) / 2 : 0.68 + 0.5 * z / ZD) - 1.1 * far[i];   /* deep in the sky it pales a little, it never fades out */ bucket[i] = far[i] > 0.75 ? 0 : 1 + Math.max(0, Math.min(4, (dp * 5) | 0)); if (MD && (sxA[i] - MD.x) * (sxA[i] - MD.x) + (syA[i] - MD.y) * (syA[i] - MD.y) < MD.r * MD.r) bucket[i] += 6; }
      for (var b2 = 0; b2 < (MD ? 12 : 6); b2++){
        var c = INK[b2 % 6], wid = c[4] * Math.max(0.8, S * o.size + 0.25); ctx.strokeStyle = b2 > 5 ? 'rgba(' + [74 + (11 - b2) * 5, 92 + (11 - b2) * 6, 128 + (11 - b2) * 7].join(',') + ',' + Math.min(1, c[3] + 0.12) + ')' : 'rgba(' + c[0] + ',' + c[1] + ',' + c[2] + ',' + c[3] + ')';
        ctx.lineWidth = wid;
        ctx.beginPath();
        for (var i2 = 0; i2 < N; i2++){
          if (bucket[i2] !== b2) continue;
          var L = L0 * (o.moon ? 1 + Math.max(-1.2, Math.min(1.2, pz[i2] / ZD)) * 0.38 : 0.3 + 0.7 * skA[i2] * skA[i2]) * (1 - 0.7 * far[i2]), x = sxA[i2], y = syA[i2], v = Math.hypot(vx[i2], vy[i2], vz[i2]) || 1;
          var hx = vx[i2] / v, hy = vy[i2] / v, hz = vz[i2] / v, bx = ux3[i2], by = uy3[i2], bz = uz3[i2];
          var rx = hy * bz - hz * by, ry = hz * bx - hx * bz, rz = hx * by - hy * bx;                       /* out along the right wing */
          var q = ph[i2] + 0.35 * Math.sin(ph[i2]), a = am[i2], sq = Math.sin(q), th = a * (0.82 * Math.cos(q) + 0.12) + (1 - a) * 0.13, fold = a * Math.max(0, -sq);
          var t2 = th + 0.4 * a * sq, ci = Math.cos(th) * 0.46 * L, si = Math.sin(th) * 0.46 * L, ol = 0.56 * L * (1 - 0.42 * fold), sw = ol * (0.62 + 0.45 * fold), co = Math.cos(t2) * ol, so = Math.sin(t2) * ol;
          var Hx = hx, Hy = hy * CT - hz * ST, Bx = bx, By = by * CT - bz * ST, Rx = rx, Ry = ry * CT - rz * ST;
          var fx0 = Hx * 0.17 * L, fy0 = Hy * 0.17 * L;                                                     /* the wrist reaches a little forward */
          var w1x = x + Rx * ci + Bx * si + fx0, w1y = y + Ry * ci + By * si + fy0, w2x = x - Rx * ci + Bx * si + fx0, w2y = y - Ry * ci + By * si + fy0;
          ctx.moveTo(w1x + Rx * co + Bx * so - Hx * sw, w1y + Ry * co + By * so - Hy * sw); ctx.lineTo(w1x, w1y); ctx.lineTo(x, y); ctx.lineTo(w2x, w2y);
          ctx.lineTo(w2x - Rx * co + Bx * so - Hx * sw, w2y - Ry * co + By * so - Hy * sw);
          /* each wing is a lit plane: the face we see takes the sun when the sun is on that side, with a glint near the mirror angle; from behind, a
             little light comes through the feathers. So a turn, and every beat, runs a shimmer of warm light over the flock */
          if (lk > 0.02 && b2 > 0){ var ct1 = Math.cos(th), st1 = Math.sin(th);
            for (var sd = 1; sd > -2; sd -= 2){ var nx = bx * ct1 - rx * sd * st1, ny = by * ct1 - ry * sd * st1, nz = bz * ct1 - rz * sd * st1, nl = nx * lx + ny * ly + nz * lz, nv = ny * ST + nz * CT, nh = Math.abs(nx * qx + ny * qy + nz * qz);
              var I = nl * nv > 0 ? Math.abs(nl) * 0.5 + Math.pow(nh, 12) * 0.9 : Math.abs(nl) * 0.2; I *= lk; if (I < 0.3) continue;   /* under 0.3 the warm colour over dark ink only went brown */
              var lv = I > 0.7 ? 2 : I > 0.45 ? 1 : 0, A = GL[lv], n3 = gn[lv]; if (n3 + 6 > A.length) continue;
              var ex1 = sd > 0 ? w1x : w2x, ey1 = sd > 0 ? w1y : w2y; A[n3] = x + (ex1 - x) * 0.25; A[n3 + 1] = y + (ey1 - y) * 0.25; A[n3 + 2] = ex1; A[n3 + 3] = ey1;
              A[n3 + 4] = ex1 + (sd * Rx * co + Bx * so - Hx * sw) * 0.75; A[n3 + 5] = ey1 + (sd * Ry * co + By * so - Hy * sw) * 0.75; gn[lv] = n3 + 6; } }
          ctx.moveTo(x + Hx * 0.36 * L, y + Hy * 0.36 * L); ctx.lineTo(x - Hx * 0.42 * L, y - Hy * 0.42 * L);
        }
        ctx.stroke();
      }
      for (var g3 = 0; g3 < 3; g3++){ if (!gn[g3]) continue; var A3 = GL[g3]; ctx.strokeStyle = 'rgba(' + LT.c.join(',') + ',' + [0.42, 0.7, 0.96][g3] + ')'; ctx.lineWidth = (0.5 + 0.12 * g3) * Math.max(0.8, S * o.size + 0.25); ctx.beginPath();
        for (var n4 = 0; n4 < gn[g3]; n4 += 6){ ctx.moveTo(A3[n4], A3[n4 + 1]); ctx.lineTo(A3[n4 + 2], A3[n4 + 3]); ctx.lineTo(A3[n4 + 4], A3[n4 + 5]); } ctx.stroke(); }
      if (o.falcon && o.showFalcon) drawHawk();
    }

    /* the clock: fixed 1/60 s steps from real elapsed time, capped so a stalled page SLOWS the scene rather than
       teleporting it; frames above the fps cap are skipped; paused off screen and in hidden tabs */
    var raf = 0, last = 0, acc = 0, lastDraw = 0, visible = true, alive = true, shown = false, fpsT = 0, fpsN = 0;
    function frame(now){
      raf = 0; if (!alive) return;
      if (!visible || document.hidden){ last = 0; return; }
      if (!last) last = now;
      var minGap = 1000 / o.fps - 1.5;
      if (now - lastDraw < minGap){ raf = requestAnimationFrame(frame); return; }
      var dt = Math.min(0.1, (now - last) / 1000); last = now; lastDraw = now; acc += dt;
      var t0 = performance.now(), ns = 0;
      while (acc >= 1 / 60 && ns < 6){ step(1 / 60); acc -= 1 / 60; ns++; }
      var t1 = performance.now(); draw(); var t2 = performance.now();
      st.sim = st.sim * 0.9 + (t1 - t0) * 0.1; st.draw = st.draw * 0.9 + (t2 - t1) * 0.1; st.frames++;
      fpsN++; if (now - fpsT > 1000){ st.fps = fpsN * 1000 / (now - fpsT || 1000); fpsN = 0; fpsT = now; }
      if (!shown){ shown = true; cv.style.opacity = '1'; }
      raf = requestAnimationFrame(frame);
    }
    function kick(){ if (!raf && alive) raf = requestAnimationFrame(frame); }
    var io = ('IntersectionObserver' in window) ? new IntersectionObserver(function(es){ visible = es[es.length - 1].isIntersecting; if (visible) kick(); }) : null;
    if (io) io.observe(cv);
    function onVis(){ if (!document.hidden) kick(); }
    document.addEventListener('visibilitychange', onVis);

    /* night = the clear-night hero (the galaxy view): none of this shows there -- the flock's plan already empties the
       sky by then, and the jet is grounded from the same line (-0.83, where the site's is_day flips) */
    var isNight = false;
    function applySun(sun){ if (!sun) return; plan = dayPlan(sun.alt, sun.eve, sun.month); isNight = sun.alt < -0.83; if (isNight && jet.on){ jet.on = false; TR.x.length = TR.y.length = TR.t.length = 0; } }
    dims(o.W, o.H); applySun(o.sun);
    (function(){ var k = knotHome(); KN.x = KN.tx = k[0]; KN.y = KN.ty = k[1]; LD.x = KN.x; LD.y = KN.y - 40 * S; LD.vx = 100 * S; for (var h = 0; h < 300; h++){ LD.hx[h] = LD.x; LD.hy[h] = LD.y; } LD.hn = 300; FORM.motion = ''; nextMotion(); })();   /* the first motion is a random one too */
    /* the sky opens already in its state: the flock that should be up is up and formed (a roosting or dawn sky starts
       with what is left or nothing, and plays out from there) */
    /* THE FLOCK COMES OUT OF THE MOON (user 2026-11-23: "can the birds launch by flying out from behind the moon?"): it starts empty and
       pours out from behind the disc in quick groups until it is whole (pop.launch); it used to open fully formed in the sky */
    setN(0); pop.launch = true; pop.arrive = 1e9;   /* held through the unseen warm-up below, so the first birds come out on screen */
    var jetWas = o.jet; o.jet = false;
    for (var w0 = 0; w0 < 150; w0++) step(1 / 60);
    pop.arrive = 0.2;
    o.jet = jetWas; jet.next = t + o.jetFirst;
    cv.style.opacity = '0'; cv.style.transition = 'opacity .8s ease';
    kick();

    return {
      set: function(p){
        if (p.W != null || p.H != null){ var ow = W, oh = H; dims(p.W || W, p.H || H);
          for (var i = 0; i < N; i++){ px[i] *= W / ow; py[i] *= H / oh; } }
        if (p.sun) applySun(p.sun);
        ['fps', 'falcon', 'showFalcon', 'size', 'band', 'floor', 'moon', 'disc', 'jet', 'wind', 'trail', 'spread', 'contrail', 'n', 'zoom', 'drift', 'gust', 'light'].forEach(function(k){ if (p[k] !== undefined) o[k] = p[k]; });
        if (!o.sun && p.n != null) setN(o.n);
        if (!o.jet && jet.on){ jet.on = false; jet.next = t + 5; }
        if (!o.contrail){ TR.x.length = TR.y.length = TR.t.length = 0; }
        kick();
      },
      /* "jet now" starts it just outside the panel, not EXT out */
      /* "jet now" flies the whole path, the off-screen run-in included, so the trail already reaches past the edge */
      jetNow: function(){ if (!jet.on && !isNight) launchJet(); kick(); },
      dump: function(){ var hm = home(), out = []; for (var i = 0; i < N; i++) out.push([role[i], Math.round(sxA[i] - hm.x), Math.round(syA[i] - hm.y), Math.round(vx[i]), Math.round(vy[i])]); return { r: hm.r, b: out }; },   /* lab debugging */
      falconNow: function(){ if (!hawk.on && N > 0) launchHawk(); kick(); },
      roostNow: function(){ act = 1; pop.leave = 0; kick(); },
      dawnNow: function(){ N = 0; act = 3; pop.arrive = 0.2; kick(); },
      arriveNow: function(){ N = 0; act = 0; pop.launch = true; pop.arrive = 0.2; kick(); },
      waveNow: function(){ rome.wave = 0; rome.pulses = 0; kick(); },
      /* the lab's motion buttons: play this motion now, from its first phrase */
      playMotion: function(k){ if (MOTIONS[k]){ FORM.motion = k; SEQ = MOTIONS[k]; FORM.i = 0; FORM.t = 0; startPhrase(SEQ[0][0]); } kick(); },
      form: function(){ return { motion: FORM.motion, sat: FORM.sat, loose: FORM.loose, phrase: FORM.name, i: FORM.i, D: FORM.D, kf: FORM.kf, knot: [KN.x, KN.y], leader: [LD.x, LD.y] }; },
      stats: function(){ var hot = 0, gh = 0, my = 0; for (var i = 0; i < N; i++){ if (sk[i] > 0.4) hot++; if (role[i]) gh++; if (syA[i] > my) my = syA[i]; }
        return { moon: o.moon, act: act, lit: [gn[0] / 6, gn[1] / 6, gn[2] / 6], n: N, target: target(), mode: plan.mode, home: gh, fps: st.fps, sim: st.sim, draw: st.draw, steps: st.steps,
                 falcon: hawk.on ? ['stoop', 'pull-out', 'circling', 'leaving', '', 'arriving'][hawk.phase] : '', hawkRoll: hawk.roll, hawkX: hawk.x, hawkY: hawk.y, jet: jet.on, trail: TR.t.length, startled: hot,
                 jetX: jet.x, jetY: jet.y, dodge: dodge, maxY: my, floor: floorY() }; },
      destroy: function(){ alive = false; if (raf) cancelAnimationFrame(raf); if (io) io.disconnect(); document.removeEventListener('visibilitychange', onVis); }
    };
  };
  window.bvFlock.dayPlan = dayPlan;
  window.bvFlock.contrail = contrail;
})();

/* THE CLEAR-DAY HERO'S FLOCK ON THE SITE (2026-10-05, user: "lets push the clear day flock live").
   _updateHeroWx calls window._bvFlockSync(state, #hero-wx) at its end, every time it runs. The flock does NOT live inside
   #hero-wx: that box's SVG is rebuilt in place, which is what restarted the old CSS flock (c3d8cea6 and the July saga).
   It gets its own canvas, #hero-flock, placed in the sky bar right after #hero-wx -- over the sky art, under the moon
   (.hero-moon z 3), the readout and the bars (positioned later in the page) -- created when the hero turns clear-day,
   destroyed for every other state (clear night shows none of this). In between, a sync only re-reads the geometry.
   Reads from the page: the panel box (sky-bar width x #hero-wx height), the floor (top of #today-tl-planet-tracks), the
   moon (the measured .hero-moon disc: the birds' roost; desktop it sits at the right, phone above the readout), and the
   sun (_sunAltNow at LOCATION, the same altitude the sky colour uses; other days a midday pose).
   Off: lite mode (BV_LITE), prefers-reduced-motion, and -- the watchdog -- a machine where the flock costs more than
   9 ms a frame for 8 s running (then off for the session). Waits for the loading curtain to lift. Phone: fewer birds and
   no jet (the old rule). The air at cruise height for the contrails: Open-Meteo ECMWF 250 hPa (CORS open), hourly. */
(function(){
  /* ================================================================================================================
     THE COAST (2026-10-10, user: "LA should have its own clear day birds / the pigeon flock and peregrine falcon feel off
     for LA, lets only use that version for NYC clear days"). The Los Angeles clear-sky birds: a squadron of BROWN
     PELICANS gliding low in a staggered line, the flap running down the line bird by bird the way it does over the
     surf; a RED-TAILED HAWK soaring in slow circles on a thermal, high and to the left of the moon; a few WESTERN GULLS
     loafing in the middle air. Same contract as bvFlock: set / stats / destroy / form; same clock, scale and moon rules;
     nothing at night. The controller below picks this for any location inside the LA basin. */
  window.bvCoast = function(cv, o){
    o = Object.assign({ W: 1180, H: 620, seed: 7, fps: 30, band: [0.10, 0.55], floor: 0.78, moon: null, sun: null, size: 1, pelicans: false }, o || {});
    var rng2 = function(seed){ var s = seed >>> 0 || 1; return function(){ s = (s * 1664525 + 1013904223) >>> 0; return s / 4294967296; }; };   /* own copy: the engine's rng lives in another closure */
    var ctx = cv.getContext('2d'), R = rng2(o.seed), dpr = Math.min(2, window.devicePixelRatio || 1);
    var W, H, S, t = 0, isNight = false, dusk = 1;
    var st = { sim: 0, draw: 0, fps: 0, frames: 0, steps: 0 };
    function dims(w, h){ W = w; H = h; S = Math.max(0.45, Math.min(1, W / 1180)); cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); cv.style.width = W + 'px'; cv.style.height = H + 'px'; }
    dims(o.W, o.H);
    function moon(){ return o.moon; }
    function moonPush(x, y, pad){ var m = moon(); if (!m) return [0, 0]; var dx = x - m.x, dy = y - m.y, d = Math.hypot(dx, dy) || 1, r = m.r + pad; return d < r ? [dx / d * (r - d), dy / d * (r - d)] : [0, 0]; }
    /* ---- the pelican line: a leader flying passes, followers riding its trail at fixed lags ---- */
    var NP = 9, PEL = [], LEAD = { on: false, x: 0, y: 0, vx: 0, vy: 0, dir: 1, t0: 0, next: 1.5 + R() * 3, y0: 0, amp: 0, per: 7, hx: new Float32Array(600), hy: new Float32Array(600), hn: 0, hh: 0, ht: 0, flapT: 0, flapping: true };
    for (var i = 0; i < NP; i++) PEL.push({ x: -200, y: 0, vx: 0, vy: 0, on: false, lag: 0.62 + i * 0.58 + R() * 0.08, up: (i % 2) * 0.55 + R() * 0.2, k: 0.92 + R() * 0.16, fl: 1, fph: R() * 6.28 });
    function leadStart(){
      var low = o.floor * H, top = o.band[0] * H; LEAD.on = true; LEAD.dir = R() < 0.5 ? -1 : 1;
      LEAD.y0 = low - (0.10 + 0.22 * R()) * (low - top); LEAD.amp = (0.025 + 0.03 * R()) * H; LEAD.per = 6 + 4 * R();
      LEAD.x = LEAD.dir > 0 ? -90 * S : W + 90 * S; LEAD.y = LEAD.y0; LEAD.t0 = t; LEAD.hn = 0; LEAD.hh = 0; LEAD.ht = t; LEAD.flapT = t; LEAD.flapping = true;
      PEL.forEach(function(p){ p.on = false; p.x = LEAD.x; p.y = LEAD.y; });
    }
    function leadStep(dt){
      if (!LEAD.on){ if (t > LEAD.next) leadStart(); return; }
      var sp = 62 * S * (0.95 + 0.1 * Math.sin(t * 0.37)), ph = (t - LEAD.t0) / LEAD.per * 6.2832;
      var ty = LEAD.y0 + LEAD.amp * Math.sin(ph) + 0.6 * LEAD.amp * Math.sin(ph * 0.37 + 1.3);
      var mp = moonPush(LEAD.x, ty, 60 * S); ty += mp[1] * 1.5;
      LEAD.vx = LEAD.dir * sp; LEAD.vy = (ty - LEAD.y) * 1.6; LEAD.x += LEAD.vx * dt; LEAD.y += LEAD.vy * dt;
      /* flap-and-glide: ~2.5 s of beats, ~4.5 s of glide */
      if (t - LEAD.flapT > (LEAD.flapping ? 2.4 + R() * 0.6 : 3.8 + R() * 2)){ LEAD.flapping = !LEAD.flapping; LEAD.flapT = t; }
      /* the trail: 30 Hz ring of where the leader was */
      if (t - LEAD.ht >= 1 / 30){ LEAD.hx[LEAD.hh] = LEAD.x; LEAD.hy[LEAD.hh] = LEAD.y; LEAD.hh = (LEAD.hh + 1) % 600; if (LEAD.hn < 600) LEAD.hn++; LEAD.ht = t; }
      var gone = LEAD.dir > 0 ? LEAD.x > W + 260 * S : LEAD.x < -260 * S;
      if (gone){ LEAD.on = false; LEAD.next = t + 14 + R() * 22; }
    }
    function trailAt(lag){ var k = Math.min(LEAD.hn - 1, Math.round(lag * 30)); if (k < 0) return null; var j = ((LEAD.hh - 1 - k) % 600 + 600) % 600; return [LEAD.hx[j], LEAD.hy[j]]; }
    function pelStep(dt){
      for (var i = 0; i < NP; i++){ var p = PEL[i], q = LEAD.on || LEAD.hn ? trailAt(p.lag) : null;
        if (!q){ p.on = false; continue; }
        var tx = q[0], ty = q[1] - p.up * 14 * S;   /* the echelon: every other bird rides a little higher */
        if (!p.on){ p.on = true; p.x = tx; p.y = ty; }
        var ax = (tx - p.x) * 6, ay = (ty - p.y) * 6; p.vx += (ax - p.vx) * Math.min(1, dt * 4); p.vy += (ay - p.vy) * Math.min(1, dt * 4);
        p.x += p.vx * dt; p.y += p.vy * dt;
        /* the flap wave: each bird takes up the leader's beat a little later than the one ahead */
        var since = t - LEAD.flapT - i * 0.32, flapping = since < 0 ? !LEAD.flapping : LEAD.flapping;
        p.fl += ((flapping ? 0 : 1) - p.fl) * Math.min(1, dt * 3);
        if (flapping) p.fph += dt * 5.2 * (0.95 + 0.1 * Math.sin(i)); }
    }
    /* ---- SOARING, in true 3-D (X north, Y down, Z toward us; seen from 32 deg below). A bird has a heading, a turn rate and an airspeed. It banks by
       exactly what the turn needs (tan bank = v x turn rate / g), so a circle is a level circle in the air -- an ellipse from here, wings broadside on the
       near and far sides and thin as it comes and goes -- and the wind carries the whole thing along. ---- */
    var CT = Math.cos(0.56), ST = Math.sin(0.56), GS = 30 * S;
    function wrapA(a){ while (a > Math.PI) a -= 6.283185; while (a < -Math.PI) a += 6.283185; return a; }
    function soar(b, dt, om, v, vy, rock){
      om = Math.max(-1.1, Math.min(1.1, om)); b.om += (om - b.om) * Math.min(1, dt * 1.6); b.v += (v - b.v) * Math.min(1, dt * 1.2); b.vy += (vy - b.vy) * Math.min(1, dt * 1.5);
      b.psi = wrapA(b.psi + b.om * dt); var D = o.drift || [0, 0, 0], k = b.hold ? 1 : 0.35;
      b.X += (b.v * Math.cos(b.psi) + D[0] * k) * dt; b.Z += (b.v * Math.sin(b.psi) + (D[2] || 0) * k) * dt; b.Y += b.vy * dt; b.x = b.X; b.y = b.Y - 0.53 * b.Z;
      var gust = rock * (1 + 0.08 * (o.gust || 3)) * (Math.sin(t * 0.83 + b.gp) * 0.6 + Math.sin(t * 2.1 + b.gp * 1.7) * 0.3 + Math.sin(t * 4.7 + b.gp * 3) * 0.1);
      var bank = Math.atan(b.v * b.om / GS) + gust, n = Math.hypot(b.v, b.vy) || 1, hx = Math.cos(b.psi) * b.v / n, hy = b.vy / n, hz = Math.sin(b.psi) * b.v / n;
      /* its back: straight up, squared to the heading, then rolled toward the inside of the turn */
      var ux = hy * hx, uy = -1 + hy * hy, uz = hy * hz, ul = Math.hypot(ux, uy, uz) || 1, ix = -Math.sin(b.psi), iz = Math.cos(b.psi), cb = Math.cos(bank), sb = Math.sin(bank);
      b.H = [hx, hy, hz]; b.U = [ux / ul * cb + ix * sb, uy / ul * cb, uz / ul * cb + iz * sb]; var U = b.U, H1 = b.H; b.Rr = [H1[1] * U[2] - H1[2] * U[1], H1[2] * U[0] - H1[0] * U[2], H1[0] * U[1] - H1[1] * U[0]]; }
    /* the wingbeat: fa eases to 1 while beating, to 0 gliding; returns [elevation (rad, + = raised), fold 0..1] */
    function beat(b, dt, on, hz, amp){
      b.fa = (b.fa || 0) + ((on ? 1 : 0) - (b.fa || 0)) * Math.min(1, dt * 4);
      if (b.fa > 0.01) b.fph = (b.fph || 0) + dt * 6.2832 * hz; else b.fph = 0;
      var p = b.fph + 0.38 * Math.sin(b.fph);
      return [b.fa * amp * Math.sin(p), b.fa * Math.max(0, Math.cos(p)) * 0.75];
    }
    /* ---- RED-TAILS: two, high (user 2026-10-10: "more coasting high"). Each climbs round and round a thermal, then sets off on a long straight
       glide, losing height, to the next one; now and then it goes off the panel and comes back later. ---- */
    var HAWKS = [0, 1].map(function(i){ return { side: i, psi: R() * 6.28, om: 0, v: 42 * S, vy: 0, dir: i ? -1 : 1, gp: R() * 6.28, wob: R() * 6.28, flap: 0, away: false, st: 'circle', laps: 3 + R() * 3 }; });
    function topY(h){ return 0.03 * H + 0.53 * (h.cz + h.r) + 12 * S; }
    function hawkHome(h, cx){ var m = moon(); h.r = (80 + 34 * R()) * S; h.cz = (-50 + 40 * R()) * S; h.cx = cx != null ? cx : W * (h.side ? 0.6 + 0.26 * R() : 0.14 + 0.26 * R()); h.cx = Math.max(h.r + 24, Math.min(W - h.r - 24, h.cx));
      if (m && Math.hypot(h.cx - m.x, 0) < m.r + h.r + 20 * S) h.cx = Math.max(h.r + 24, m.x - m.r - h.r - 30 * S); h.low = o.floor * H; }
    HAWKS.forEach(function(h){ hawkHome(h); var a = R() * 6.28; h.X = h.cx + h.r * Math.cos(a); h.Z = h.cz + h.r * Math.sin(a); h.Y = topY(h) + (20 + 40 * R()) * S; h.psi = a + h.dir * 1.57; h.om = h.dir * h.v / h.r; });
    function hawkStep(dt){ HAWKS.forEach(function(h){
      var dx = h.X - h.cx, dz = h.Z - h.cz, d = Math.hypot(dx, dz) || 1, om, v, vy, ty = topY(h);
      if (h.st === 'circle'){
        var tan = Math.atan2(dz, dx) + h.dir * (1.5708 + Math.max(-0.8, Math.min(0.8, (d - h.r) / h.r)));   /* along the circle, leaning in when outside it */
        om = h.dir * 42 * S / h.r + wrapA(tan - h.psi) * 1.1; v = 42 * S; vy = h.Y > ty ? -2.6 * S : 0; h.laps -= Math.abs(h.om) * dt / 6.2832;
        if (h.laps < 0){ h.st = 'glide'; h.away = R() < 0.25; if (h.away){ h.cx = h.X < W / 2 ? -200 * S : W + 200 * S; h.cz = 0; } else hawkHome(h, h.X < W / 2 ? W * (0.55 + 0.33 * R()) : W * (0.12 + 0.33 * R())); }
      } else if (h.st === 'glide'){
        om = wrapA(Math.atan2(-dz, -dx) - h.psi) * 1.0; v = 62 * S; vy = h.y < h.low * 0.55 ? 4.5 * S : 0;
        if (h.away && (h.x < -60 || h.x > W + 60)){ h.st = 'gone'; h.back = t + 12 + R() * 18; }
        else if (!h.away && d < h.r * 1.15){ h.st = 'circle'; h.laps = 3 + R() * 4; h.dir = (Math.cos(h.psi) * -dz + Math.sin(h.psi) * dx) >= 0 ? -1 : 1; }
      } else {   /* out of sight; it returns from where it left, high */
        if (t > h.back){ h.away = false; h.st = 'glide'; hawkHome(h); h.X = h.x < 0 ? -50 : W + 50; h.Z = 0; h.Y = topY(h) + 10 * S; h.psi = h.x < 0 ? 0 : Math.PI; h.om = 0; } else { h.H = null; return; }
      }
      soar(h, dt, om, v, vy, 0.07);
      if (h.flap > 0) h.flap -= dt; else if (R() < dt * (h.st === 'glide' ? 0.1 : 0.03)) h.flap = 0.9 + R() * 0.9;
      h.wing = beat(h, dt, h.flap > 0, 2.6, 0.75); }); }
    /* ---- GULLS: scattered, never a flock (user 2026-10-10: "just let them scatter and float in the wind"). With a wind they face into it and hang,
       sliding sideways and back on the gusts; in light air they wheel in wide lazy circles. ---- */
    var GULL = []; for (var g = 0; g < 4; g++) GULL.push({ ax: 0.12 + (g + 0.2 + 0.6 * R()) * 0.19, ay: 0.06 + 0.4 * R(), hz0: (R() - 0.5) * 60, r: (46 + 40 * R()) * S, dir: R() < 0.5 ? -1 : 1, dx: (R() - 0.5) * 6, sw: 2.6 + R() * 2, p1: R() * 6.28, p2: R() * 6.28, gp: R() * 6.28, flap: 0, psi: R() * 6.28, om: 0, v: 28 * S, vy: 0, hold: true, on: false });
    function gullStep(dt){ var top = 0.02 * H, low = o.floor * H, D = o.drift || [0, 0, 0], wv = Math.hypot(D[0], D[2] || 0);
      GULL.forEach(function(q){
        q.ax += q.dx * S * dt / W; if (q.ax < 0.08) q.dx = Math.abs(q.dx); if (q.ax > 0.92) q.dx = -Math.abs(q.dx);
        var cx = W * q.ax, cz = q.hz0 * S, cy = (top + (low - top) * q.ay + 0.53 * cz);
        if (!q.on){ q.on = true; q.X = cx + q.r * Math.cos(q.p1); q.Z = cz + q.r * Math.sin(q.p1); q.Y = cy; q.psi = q.p1 + q.dir * 1.57; }
        var dx = q.X - cx, dz = q.Z - cz, d = Math.hypot(dx, dz) || 1, om, v;
        if (wv > 16 * S){   /* into the wind: its own speed cancels the air's, and leaning a little off the wind slides it sideways, back toward its place */
          var ex = -D[0] - dx * 0.16 + 9 * S * Math.sin(t / q.sw + q.p1), ez = -(D[2] || 0) - dz * 0.16 + 9 * S * Math.sin(t / q.sw * 0.7 + q.p2); om = wrapA(Math.atan2(ez, ex) - q.psi) * 1.4; v = Math.max(16 * S, Math.min(70 * S, Math.hypot(ex, ez))); }
        else { var tan = Math.atan2(dz, dx) + q.dir * (1.5708 + Math.max(-0.9, Math.min(0.9, (d - q.r) / q.r))); om = q.dir * 28 * S / q.r + wrapA(tan - q.psi) * 1.1; v = 28 * S * (1 + 0.12 * Math.sin(t * 0.21 + q.p2)); }
        soar(q, dt, om, v, (cy - q.Y) * 0.35 + 5 * S * Math.sin(t * 0.7 + q.p2), 0.12);
        if (q.flap > 0) q.flap -= dt; else if (R() < dt * (wv > 16 * S ? 0.09 : 0.05)) q.flap = 0.7 + R() * 0.9;
        q.wing = beat(q, dt, q.flap > 0, 2.9, 0.8); }); }
    /* ---- drawing ---- */
    function wing(sd, span, sweep, lean, tipL, hand, col){ var fs = 1 - 0.5 * lean, tipx = -2.6 - 1.8 * (1 - span) - sweep, tipy = sd * (1.2 + tipL * span) * fs;
      ctx.fillStyle = col; ctx.beginPath(); ctx.moveTo(1.6, sd * 0.8);
      ctx.quadraticCurveTo(1.3 - sweep * 0.4, sd * (1.1 + tipL * 0.75 * span) * fs, tipx, tipy);
      ctx.bezierCurveTo(-2.4 - sweep * 0.5, sd * (1.1 + tipL * 0.66 * span) * fs, -2.2, sd * (0.9 + 2.0 * span) * fs, -1.3, sd * 0.6); ctx.closePath(); ctx.fill();
      if (hand && span > 0.5){ ctx.strokeStyle = 'rgba(20,20,26,.55)'; ctx.lineWidth = 0.5; for (var f = 0; f < 4; f++){ var u = 0.55 + f * 0.12, fx = tipx * u + 0.8, fy = tipy * (0.62 + f * 0.1); ctx.beginPath(); ctx.moveTo(fx, fy); ctx.lineTo(fx - 1.4 - f * 0.3, fy + sd * 0.35 * fs); ctx.stroke(); } } }
    function drawPelican(p){ var k = (1.55 * S + 0.45) * p.k, dirx = p.vx >= 0 ? 1 : -1, span = 0.8 + 0.2 * p.fl - 0.25 * (1 - p.fl) * Math.max(0, Math.sin(p.fph)), sweep = (1 - p.fl) * 0.9 * Math.max(0, Math.sin(p.fph + 1));
      ctx.save(); ctx.translate(p.x, p.y); ctx.rotate(Math.atan2(p.vy, Math.abs(p.vx) < 1 ? 1 : p.vx)); if (dirx < 0) ctx.scale(1, 1); ctx.scale(k, k);
      var dip = (1 - p.fl) * Math.sin(p.fph) * 0.25;                     /* the downstroke darkens the near wing */
      [-1, 1].forEach(function(sd){ wing(sd, span, sweep, Math.max(0, sd * dip), 9.5, true, sd * dip > 0 ? 'rgb(58,52,46)' : 'rgb(74,66,58)'); });
      /* the body, long and dark; a pale head carried back on the shoulders; the bill laid along the breast */
      ctx.fillStyle = 'rgb(70,62,54)'; ctx.beginPath(); ctx.moveTo(4.2, 0); ctx.quadraticCurveTo(3.8, -0.9, 2.2, -0.95); ctx.quadraticCurveTo(-1, -1.0, -3.6, -0.45); ctx.lineTo(-4.4, 0); ctx.lineTo(-3.6, 0.45); ctx.quadraticCurveTo(-1, 1.0, 2.2, 0.95); ctx.quadraticCurveTo(3.8, 0.9, 4.2, 0); ctx.fill();
      ctx.fillStyle = 'rgb(214,206,186)'; ctx.beginPath(); ctx.ellipse(3.1, 0, 1.15, 0.8, 0, 0, 6.2832); ctx.fill();
      ctx.strokeStyle = 'rgb(120,98,70)'; ctx.lineWidth = 0.55; ctx.lineCap = 'round'; ctx.beginPath(); ctx.moveTo(3.9, 0.15); ctx.lineTo(7.6, 0.35); ctx.stroke();
      ctx.restore(); }
    function mixC(a, b, f){ f = Math.max(0, Math.min(1, f)); return 'rgb(' + Math.round(a[0] + (b[0] - a[0]) * f) + ',' + Math.round(a[1] + (b[1] - a[1]) * f) + ',' + Math.round(a[2] + (b[2] - a[2]) * f) + ')'; }
    /* one wing seen from below, pointing +x, side sd: L = how far it reaches across (its foreshortening), c = the crook
       at the wrist (gull: arm forward, hand swept back), f = the upstroke fold. G = the planform: shoulder, wrist, tip
       and the trailing edge's inner bulge, in body units; returns the key points for the markings */
    function wingPath(sd, L, c, f, G){
      var wx = G.wx + G.wc * c - 1.6 * f, wy = sd * (G.wy - 1.4 * f) * L;
      var tx = G.tx - G.tc * c - 2.2 * f, ty = sd * (G.ty - 3.4 * f - 0.6 * c) * L;
      var bx = G.bx - 0.4 * c - 0.9 * f, by = sd * (G.by - 1.1 * f) * L;
      ctx.beginPath(); ctx.moveTo(G.sx, sd * G.sy);
      ctx.quadraticCurveTo((G.sx + wx) / 2 + 0.35, (sd * G.sy + wy) / 2 + sd * 0.2 * L, wx, wy);   /* the arm's leading edge */
      ctx.quadraticCurveTo((wx + tx) / 2 + 0.5 + 0.3 * c, (wy + ty) / 2 + sd * 0.3 * L, tx, ty);       /* the hand */
      ctx.quadraticCurveTo((tx + bx) / 2 - G.tb, (ty + by) / 2 + sd * 0.4 * L, bx, by);               /* the trailing edge, bulging */
      ctx.quadraticCurveTo((bx + G.rx) / 2 - 0.4, (by + sd * G.ry) / 2, G.rx, sd * G.ry);
      ctx.closePath();
      return { wx: wx, wy: wy, tx: tx, ty: ty, bx: bx, by: by };
    }
    /* A WING IN SPACE. The planform is drawn flat, then laid on its own plane: one axis along the body, the other out along the wing raised by e.
       Returns which face shows (0 its underside, 1 its back) and the sun on it */
    var proj = function(v){ return [v[0], v[1] * CT - v[2] * ST]; };
    function plane(b, sd, e, k){ var c = Math.cos(e), s = Math.sin(e), H1 = proj(b.H), C = proj([b.Rr[0] * c + sd * b.U[0] * s, b.Rr[1] * c + sd * b.U[1] * s, b.Rr[2] * c + sd * b.U[2] * s]);
      ctx.transform(k * H1[0], k * H1[1], k * C[0], k * C[1], b.x, b.y); var n = [b.U[0] * c - sd * b.Rr[0] * s, b.U[1] * c - sd * b.Rr[1] * s, b.U[2] * c - sd * b.Rr[2] * s], nv = n[1] * ST + n[2] * CT;
      return { up: Math.max(0, Math.min(1, (nv + 0.12) / 0.24)), n: n, nv: nv }; }
    function sunOn(c, n, nv){ var L = o.light; if (!L || L.k < 0.02) return c; var d = L.d, nl = n[0] * d[0] + n[1] * d[1] + n[2] * d[2], lum = 0.84 + 0.16 * (nl * nv > 0 ? Math.abs(nl) : 0.15), I = (nl * nv > 0 ? Math.abs(nl) * 0.4 : Math.abs(nl) * 0.14) * L.k;
      return c.map(function(v, j){ return v * lum + (L.c[j] - v * lum) * I; }); }
    function mixA(a, b, f){ return a.map(function(v, j){ return v + (b[j] - v) * f; }); }
    function css(c){ return 'rgb(' + c.map(Math.round).join(',') + ')'; }
    /* the body is round, so it is never edge-on: its length follows the heading, its width stays */
    function bodyOn(b, k){ var H1 = proj(b.H), l = Math.hypot(H1[0], H1[1]) || 1; ctx.transform(k * H1[0], k * H1[1], -k * H1[1] / l, k * H1[0] / l, b.x, b.y); }
    function near(b){ return Math.max(0.7, Math.min(1.35, 1 + b.Z / (520 * S))); }
    var RT = { sx: 1.5, sy: 0.75, wx: 1.25, wc: 0, wy: 4.4, tx: -0.9, tc: 0.4, ty: 8.7, bx: -2.5, by: 5.0, tb: 0.9, rx: -1.7, ry: 0.7 };
    function drawHawk2(h){ if (isNight || !h.H) return; var k = (1.15 * S + 0.35) * (o.zoom || 1) * near(h), flex = Math.sin(t * 1.3 + h.wob) * 0.04, far1 = h.Rr[2] > 0 ? -1 : 1;
      var one = function(sd){ ctx.save(); var lk = plane(h, sd, 0.17 + flex * sd + h.wing[0], k), f = h.wing[1], P = wingPath(sd, 1, 0, f, RT);
        ctx.fillStyle = css(sunOn(mixA([226, 214, 196], [112, 88, 66], lk.up), lk.n, lk.nv)); ctx.fill(); ctx.strokeStyle = 'rgba(62,48,38,.7)'; ctx.lineWidth = 0.28; ctx.stroke();
        ctx.strokeStyle = 'rgb(56,44,36)'; ctx.lineWidth = 0.42; ctx.lineCap = 'round'; var spread = 1 - f;   /* the fingers */
        for (var j = 0; j < 5; j++){ var u = (j - 2) / 2, ax = P.tx + 0.45 + u * 0.55, ay = P.ty - sd * (0.9 - Math.abs(u) * 0.2); ctx.beginPath(); ctx.moveTo(ax, ay); ctx.lineTo(ax - (0.8 + 0.5 * spread) + u * 0.5 * spread, ay + sd * (1.0 + 0.25 * spread)); ctx.stroke(); }
        if (lk.up < 0.6){ ctx.globalAlpha *= 1 - lk.up; ctx.strokeStyle = 'rgba(58,42,32,.85)'; ctx.lineWidth = 0.75;   /* the patagial bar, the wrist comma, the dark trailing edge */
          ctx.beginPath(); ctx.moveTo(1.2, sd); ctx.quadraticCurveTo(1.55, sd * 2.6, P.wx + 0.1, P.wy * 0.92); ctx.stroke(); ctx.fillStyle = 'rgba(52,38,30,.85)'; ctx.beginPath(); ctx.ellipse(P.wx - 0.45, P.wy * 1.02, 0.42, 0.62, 0, 0, 6.2832); ctx.fill();
          ctx.strokeStyle = 'rgba(60,46,36,.6)'; ctx.lineWidth = 0.4; ctx.beginPath(); ctx.moveTo(P.tx - 0.6, P.ty * 0.93); ctx.quadraticCurveTo((P.tx + P.bx) / 2 - RT.tb, (P.ty + P.by) / 2 + sd * 0.4, P.bx, P.by); ctx.stroke(); }
        ctx.restore(); };
      ctx.save(); one(far1);
      /* the rufous tail, fanned in the turn and twisted toward it */
      ctx.save(); var fan = 1.9 + Math.min(0.9, Math.abs(h.om) * 1.2) + 0.15 * Math.sin(t * 1.7 + h.wob), tl = plane(h, 1, h.om * 0.3, k); ctx.translate(-2.1, 0); ctx.fillStyle = css(sunOn(mixA([196, 118, 82], [186, 88, 48], tl.up), tl.n, tl.nv)); ctx.beginPath();
      ctx.moveTo(0, -0.5); ctx.lineTo(-3.0, -fan); ctx.quadraticCurveTo(-3.75, 0, -3.0, fan); ctx.lineTo(0, 0.5); ctx.closePath(); ctx.fill(); ctx.strokeStyle = 'rgba(70,40,26,.55)'; ctx.lineWidth = 0.3; ctx.stroke(); ctx.restore();
      var back = Math.max(0, Math.min(1, (h.U[1] * ST + h.U[2] * CT + 0.12) / 0.24));
      ctx.save(); bodyOn(h, k); ctx.fillStyle = css(mixA([222, 210, 190], [104, 82, 62], back)); ctx.beginPath(); ctx.moveTo(3.3, 0); ctx.quadraticCurveTo(3.0, -0.9, 1.8, -0.95); ctx.quadraticCurveTo(-1, -1.0, -2.3, -0.5); ctx.lineTo(-2.3, 0.5); ctx.quadraticCurveTo(-1, 1.0, 1.8, 0.95); ctx.quadraticCurveTo(3.0, 0.9, 3.3, 0); ctx.fill();
      if (back < 0.5){ ctx.fillStyle = 'rgba(96,70,50,.75)'; ctx.beginPath(); ctx.ellipse(-0.2, 0, 0.55, 0.9, 0, 0, 6.2832); ctx.fill(); }
      ctx.fillStyle = 'rgb(98,72,52)'; ctx.beginPath(); ctx.ellipse(2.8, 0, 0.95, 0.74, 0, 0, 6.2832); ctx.fill(); ctx.restore();
      one(-far1); ctx.restore(); }
    var GU = { sx: 1.1, sy: 0.55, wx: 1.0, wc: 0.7, wy: 4.6, tx: -2.3, tc: 1.5, ty: 9.8, bx: -1.2, by: 4.1, tb: 0.4, rx: -0.9, ry: 0.5 };
    function drawGull(q){ if (!q.H) return; var k = (0.9 * S + 0.3) * (o.zoom || 1) * near(q), crook = 0.55 + 0.2 * Math.sin(t * 0.9 + q.p1) + 0.12 * Math.sin(t * 2.3 + q.p2) - 0.35 * (q.fa || 0), far1 = q.Rr[2] > 0 ? -1 : 1;
      var one = function(sd){ ctx.save(); var lk = plane(q, sd, 0.1 + 0.05 * Math.sin(t * 1.1 + q.p2 + sd) + q.wing[0], k), P = wingPath(sd, 1, crook, q.wing[1], GU);
        ctx.fillStyle = css(sunOn(mixA([234, 236, 238], [96, 102, 112], lk.up), lk.n, lk.nv)); ctx.fill(); ctx.strokeStyle = 'rgba(96,104,116,.6)'; ctx.lineWidth = 0.28; ctx.stroke();
        ctx.fillStyle = 'rgb(30,30,36)'; ctx.beginPath(); ctx.moveTo(P.tx, P.ty); ctx.lineTo(P.tx + 1.15 + 0.3 * crook, P.ty - sd * 1.5); ctx.lineTo(P.tx + 0.55, P.ty - sd * 2.2); ctx.lineTo(P.tx - 0.55, P.ty - sd * 0.9); ctx.closePath(); ctx.fill();
        if (lk.up < 0.5){ ctx.strokeStyle = 'rgba(120,124,132,' + (0.5 * (1 - lk.up * 2)).toFixed(2) + ')'; ctx.lineWidth = 0.45; ctx.beginPath(); ctx.moveTo(P.bx, P.by); ctx.quadraticCurveTo((P.tx + P.bx) / 2 - GU.tb, (P.ty + P.by) / 2 + sd * 0.4, P.tx - 0.4, P.ty * 0.9); ctx.stroke(); }
        ctx.restore(); };
      ctx.save(); one(far1);
      ctx.save(); plane(q, 1, q.om * 0.3, k); ctx.translate(-1.9, 0); ctx.fillStyle = 'rgb(244,245,246)'; ctx.beginPath(); ctx.moveTo(0, -0.45); ctx.lineTo(-1.6, -0.9); ctx.lineTo(-1.75, 0.9); ctx.lineTo(0, 0.45); ctx.closePath(); ctx.fill(); ctx.restore();
      ctx.save(); bodyOn(q, k); ctx.fillStyle = css(sunOn([246, 247, 248], [0, 1, 0], 1)); ctx.beginPath(); ctx.ellipse(0.2, 0, 2.5, 0.72, 0, 0, 6.2832); ctx.fill(); ctx.beginPath(); ctx.ellipse(2.6, 0, 0.75, 0.6, 0, 0, 6.2832); ctx.fill();
      ctx.strokeStyle = 'rgb(236,196,70)'; ctx.lineWidth = 0.42; ctx.lineCap = 'round'; ctx.beginPath(); ctx.moveTo(3.25, 0); ctx.lineTo(4.1, 0.05); ctx.stroke(); ctx.restore();
      one(-far1); ctx.restore(); }
    function draw(){ ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, W, H); if (isNight) return;
      ctx.globalAlpha = Math.max(0.9, dusk); GULL.forEach(function(q){ if (q.on && q.wing) drawGull(q); }); HAWKS.forEach(function(h){ if (h.wing) drawHawk2(h); });
      for (var i = NP - 1; i >= 0; i--) if (PEL[i].on) drawPelican(PEL[i]); ctx.globalAlpha = 1; }
    /* the pelican line is OFF (user 2026-10-10: "remove these bird trains from LAs clear day"): leadStep/pelStep stay for the lab, the live scene is the hawk and the scattered gulls */
    function step(dt){ t += dt; if (o.pelicans) { leadStep(dt); pelStep(dt); } hawkStep(dt); gullStep(dt); }
    /* the clock, as bvFlock's */
    var raf = 0, last = 0, acc = 0, lastDraw = 0, visible = true, alive = true, fpsT = 0, fpsN = 0;
    function frame(now){ raf = 0; if (!alive) return; if (!visible || document.hidden){ last = 0; return; }
      if (!last) last = now; var minGap = 1000 / o.fps - 1.5; if (now - lastDraw < minGap){ raf = requestAnimationFrame(frame); return; }
      var dt = Math.min(0.1, (now - last) / 1000); last = now; lastDraw = now; acc += dt;
      var a = performance.now(); while (acc >= 1 / 60){ step(1 / 60); acc -= 1 / 60; st.steps++; } var b = performance.now(); draw(); var c = performance.now();
      st.sim = st.sim * 0.9 + (b - a) * 0.1; st.draw = st.draw * 0.9 + (c - b) * 0.1; st.frames++; fpsN++; if (now - fpsT > 1000){ st.fps = fpsN * 1000 / (now - fpsT); fpsN = 0; fpsT = now; }
      raf = requestAnimationFrame(frame); }
    function kick(){ if (!raf && alive) raf = requestAnimationFrame(frame); }
    var io = null; try { io = new IntersectionObserver(function(es){ visible = es[0].isIntersecting; if (visible) kick(); }, { threshold: 0.02 }); io.observe(cv); } catch(e){}
    function onVis(){ if (!document.hidden) kick(); } document.addEventListener('visibilitychange', onVis);
    function applySun(sun){ if (!sun) return; isNight = sun.alt < -0.83; dusk = Math.max(0.35, Math.min(1, (sun.alt + 2) / 8)); }
    applySun(o.sun); for (var w0 = 0; w0 < 90; w0++) step(1 / 60);   /* a short warm-up so the hawk is already turning */
    kick();
    return {
      set: function(p){ if (!p) return; var rs = false; if (p.W && p.H && (p.W !== W || p.H !== H)){ rs = true; } ['floor', 'moon', 'band', 'size', 'wind', 'zoom', 'drift', 'gust', 'light'].forEach(function(k){ if (p[k] !== undefined) o[k] = p[k]; }); if (rs){ var ow = W; dims(p.W, p.H); GS = 30 * S; HAWKS.forEach(function(h){ h.X *= W / ow; if (h.st !== 'gone') hawkHome(h); }); GULL.forEach(function(q){ q.on = false; }); } if (p.sun) applySun(p.sun); kick(); },
      stats: function(){ return { fps: st.fps, sim: st.sim, draw: st.draw, frames: st.frames, steps: st.steps, kind: 'coast' }; },
      birds: function(){ return { hawks: HAWKS, gulls: GULL }; },
      form: function(){ return { kind: 'coast', pass: LEAD.on, pelicans: PEL.filter(function(p){ return p.on; }).length, hawks: HAWKS.filter(function(h){ return !h.away; }).length, next: Math.max(0, LEAD.next - t) }; },
      destroy: function(){ alive = false; if (raf) cancelAnimationFrame(raf); if (io) io.disconnect(); document.removeEventListener('visibilitychange', onVis); try { ctx.clearRect(0, 0, cv.width, cv.height); } catch(e){} }
    };
  };

  /* THE NIGHT MIGRATION (2026-12-02, user: "we should be showing bird migration at night" ... "can we extend our bird system to cover
     night like this"; lab: _cloudlab/night_migration_lab.html, the master copy). Most night migrants are small songbirds flying ALONE,
     nearly invisible; geese fly in lines. Three things, all at the edge of noticing:
       1 MOON CROSSINGS: a single small bird crosses the LIT part of the moon, dark against it (how night migrants are actually seen);
       2 DRIFT: a few very faint pale birds, each alone, all on the night's heading; lower ones a little larger, brighter, faster;
       3 A GOOSE LINE every few minutes in the waterfowl months; its birds turn to silhouettes on the moon.
     The view faces WEST (user: "the birds should be flying right to left in the fall and winter since were looking west"): south is to
     the left. Two canvases: `cv` over the sky (under the hero's words and the page's moon), `mcv` a small one over the moon (above it)
     for the silhouettes. COST (the page redraws its whole hero stack for any change, CPU 12-02): the sky canvas redraws 6 times a
     second (12 with geese up), the moon canvas 24 times a second only while a bird is near the disc; nothing when off screen.
     o = { W, H, top, floor (px), moon: { x, y, r, half } | null, lit(u, v) -> bool, litPick() -> [u, v] | null, traffic 0..1,
           heading (deg, toward), geese: bool }; mcv is placed by the caller over (moon.x +- PAD*half, moon.y +- PAD*half). */
  var NM_PAD = 1.7;
  window.bvNightMig = function(cv, mcv, o){
    var ctx = cv.getContext('2d'), mctx = mcv.getContext('2d'), DPR = Math.min(2, window.devicePixelRatio || 1), alive = true, raf = 0, last = 0, aMain = 0, aMoon = 0, vis = true, moonDirty = false;
    var drift = [], cross = [], skeins = [], T = 0, nextCross = 3 + Math.random() * 6, nextSkein = 25 + Math.random() * 50, st = { main: 0, moon: 0, cross: 0, skein: 0 };
    function rnd(a, b){ return a + Math.random() * (b - a); }
    function S(){ return Math.max(0.6, Math.min(1.15, o.W / 1100)); }
    function size(){ cv.width = Math.round(o.W * DPR); cv.height = Math.round(o.H * DPR); cv.style.width = o.W + 'px'; cv.style.height = o.H + 'px';
      if (o.moon){ var d = Math.round(o.moon.half * 2 * NM_PAD); mcv.width = Math.round(d * DPR); mcv.height = Math.round(d * DPR); mcv.style.width = d + 'px'; mcv.style.height = d + 'px'; } moonDirty = true; }
    /* the night's heading as a screen direction, facing west: 180 = right to left; a bird flying straight away would hang still, so
       every path keeps some sideways travel; y is foreshortened toward the horizon */
    function dir(h){ var a = h * Math.PI / 180, west = -Math.sin(a), south = -Math.cos(a), x = -south; if (Math.abs(x) < 0.5) x = x < 0 ? -0.5 : 0.5; return { x: x, y: west * 0.34 }; }
    function onDisc(x, y, pad){ var m = o.moon; if (!m) return false; var dx = x - m.x, dy = y - m.y, r = m.r - (pad || 0); return dx * dx + dy * dy < r * r; }
    function lit(x, y, pad){ var m = o.moon; if (!onDisc(x, y, pad)) return false; return o.lit ? !!o.lit((x - m.x) / (2 * m.half) + 0.5, (y - m.y) / (2 * m.half) + 0.5) : true; }
    function nearMoon(x, y){ var m = o.moon; return !!m && Math.abs(x - m.x) < m.half * NM_PAD && Math.abs(y - m.y) < m.half * NM_PAD; }
    /* a small bird's bounding flight: a burst of beats, then folded wings (-0.6) */
    function flapOf(b){ var t = (b.ph % b.per) / b.per; return t < b.burst ? 0.5 + 0.5 * Math.sin(b.ph * b.fl * 6.283) : -0.6; }
    function bird(c, x, y, span, flap, ang, col, a){ if (a <= 0.004) return;
      c.save(); c.translate(x, y); c.rotate(ang); c.globalAlpha = Math.min(1, a); c.strokeStyle = col; c.fillStyle = col; c.lineCap = 'round';
      var half = span / 2, lift = flap < 0 ? 0 : (flap - 0.45) * half * 0.9, reach = flap < 0 ? half * 0.28 : half * (0.78 + 0.22 * (1 - Math.abs(flap - 0.5) * 2));
      c.lineWidth = Math.max(0.7, span * 0.16);
      c.beginPath(); c.moveTo(-reach, -lift); c.quadraticCurveTo(-reach * 0.45, -lift * 0.2 - span * 0.05, 0, 0); c.quadraticCurveTo(reach * 0.45, -lift * 0.2 - span * 0.05, reach, -lift); c.stroke();
      c.beginPath(); c.ellipse(0, span * 0.03, Math.max(0.5, span * 0.09), Math.max(0.7, span * 0.2), 0, 0, 6.283); c.fill(); c.restore(); }
    /* 2: the drift */
    function newDrift(any){ var z = Math.pow(Math.random(), 1.7), b = { z: z, x: rnd(-0.05, 1.05) * o.W, y: rnd(o.top, o.floor - 20), jit: rnd(-12, 12), ph: rnd(0, 6.28), fl: rnd(9, 14), burst: rnd(0.35, 0.6), per: rnd(0.9, 1.6), life: any ? 9 : 0 };
      if (!any){ var d = dir(o.heading + b.jit); if (Math.random() < 0.8) b.x = d.x > 0 ? -8 : o.W + 8; else b.y = d.y > 0 ? o.top + rnd(0, 20) : o.floor - 24; } return b; }
    function wantDrift(){ return o.traffic <= 0 ? 0 : Math.round((2.5 + o.traffic * 18) * (o.W < 700 ? 0.6 : 1)); }
    function stepDrift(dt){ var want = wantDrift(); while (drift.length < want) drift.push(newDrift(T < 1 || drift.length < want - 1)); if (drift.length > want) drift.length = want;
      for (var i = 0; i < drift.length; i++){ var b = drift[i], d = dir(o.heading + b.jit), v = (5 + 26 * b.z) * S(); b.x += d.x * v * dt; b.y += d.y * v * dt; b.life += dt; b.ph += dt;
        if (b.x < -14 || b.x > o.W + 14 || b.y < o.top - 30 || b.y > o.floor) drift[i] = newDrift(false); } }
    /* 1: moon crossings, aimed through a lit point of the disc */
    function newCross(){ var m = o.moon, pk = o.litPick ? o.litPick() : [0.5, 0.5]; if (!m || !pk) return null;
      var d = dir(o.heading + rnd(-18, 18)), n = Math.hypot(d.x, d.y), ux = d.x / n, uy = d.y / n, run = m.half * NM_PAD, lx = m.x + (pk[0] - 0.5) * 2 * m.half, ly = m.y + (pk[1] - 0.5) * 2 * m.half;
      return { x: lx - ux * run, y: ly - uy * run, ux: ux, uy: uy, v: (2 * m.r) / rnd(2.4, 3.6), span: rnd(6.5, 10) * (m.r / 70) * (m.r > 80 ? 0.85 : 1), ph: rnd(0, 6), fl: rnd(8, 11), burst: rnd(0.6, 0.75), per: rnd(0.6, 0.9), left: run * 2 }; }
    function stepCross(dt){ if (o.moon && o.traffic > 0){ nextCross -= dt; if (nextCross <= 0){ var c = newCross(); if (c){ cross.push(c); st.cross++; } nextCross = rnd(0.6, 1.4) * (13 - 9.5 * o.traffic) * (o.traffic <= 0.1 ? 2 : 1); } }
      for (var i = cross.length - 1; i >= 0; i--){ var k = cross[i], s = k.v * dt; k.x += k.ux * s; k.y += k.uy * s; k.left -= s; k.ph += dt; if (k.left < 0){ cross.splice(i, 1); moonDirty = true; } } }
    /* 3: the goose line: an uneven V, slow beats, the line flexing along its length */
    function newSkein(){ var d = dir(o.heading + rnd(-10, 10)), n = Math.hypot(d.x, d.y), ux = d.x / n, uy = d.y / n, count = Math.round(rnd(9, 23)), lead = Math.round(count * rnd(0.25, 0.5)), sp = rnd(7, 9.5) * S(), birds = [];
      for (var i = 0; i < count; i++){ var arm = i < lead ? -1 : 1, k = Math.abs(i - lead); birds.push({ back: k * sp * rnd(0.85, 1.15), side: arm * k * sp * rnd(0.5, 0.72), ph: rnd(0, 6.28), fl: rnd(3.0, 3.8), wob: rnd(0, 6.28) }); }
      var span = o.floor - o.top; return { x: ux >= 0 ? -40 : o.W + 40, y: o.top + (uy > 0 ? rnd(0.04, 0.3) : rnd(0.3, 0.6)) * span, ux: ux, uy: uy, v: rnd(26, 34) * S(), birds: birds, span: rnd(5.2, 6.6) * S(), t: 0 }; }
    function stepSkein(dt){ if (o.geese){ nextSkein -= dt; if (nextSkein <= 0){ skeins.push(newSkein()); st.skein++; nextSkein = rnd(120, 240); } }
      for (var i = skeins.length - 1; i >= 0; i--){ var s = skeins[i]; s.x += s.ux * s.v * dt; s.y += s.uy * s.v * dt; s.t += dt; if ((s.ux > 0 ? s.x > o.W + 400 : s.x < -400) || s.y > o.floor + 200 || s.y < o.top - 260 || s.t > 240) skeins.splice(i, 1); } }
    function skeinBird(s, b){ var wave = Math.sin(s.t * 0.55 + b.back * 0.035 + b.wob * 0.15) * (2 + b.back * 0.05);
      return { x: s.x - s.ux * b.back + (-s.uy) * (b.side + wave), y: s.y - s.uy * b.back + s.ux * (b.side + wave), f: 0.5 + 0.5 * Math.sin(s.t * b.fl * 6.283 + b.ph) }; }
    function edgeFade(x, y){ return Math.min(1, Math.max(0, Math.min(x + 20, o.W + 20 - x) / 60)) * Math.min(1, Math.max(0, (o.floor - y) / 46)) * Math.min(1, Math.max(0, (y - o.top + 30) / 40)); }
    /* everything that is over the moon's box, for the moon canvas; `near` = anything there at all */
    function drawMain(){ ctx.setTransform(DPR, 0, 0, DPR, 0, 0); ctx.clearRect(0, 0, o.W, o.H); var i, j;
      for (i = 0; i < drift.length; i++){ var b = drift[i]; if (lit(b.x, b.y, 1)) continue; var d = dir(o.heading + b.jit), f = flapOf(b);
        bird(ctx, b.x, b.y, (1.6 + 3.4 * b.z) * S(), f, Math.atan2(d.y, d.x) + Math.PI / 2, '#c9d3e6', (0.05 + 0.10 * b.z) * (f < 0 ? 0.55 : 0.8 + 0.2 * f) * Math.min(1, b.life / 2.5) * edgeFade(b.x, b.y)); }
      for (i = 0; i < skeins.length; i++){ var s = skeins[i], ang = Math.atan2(s.uy, s.ux) + Math.PI / 2; for (j = 0; j < s.birds.length; j++){ var q = skeinBird(s, s.birds[j]); if (lit(q.x, q.y, 1)) continue; bird(ctx, q.x, q.y, s.span, q.f, ang, '#c9d3e6', 0.13 * edgeFade(q.x, q.y)); } }
      st.main++; }
    function drawMoon(){ var m = o.moon; if (!m) return false; var ox = m.x - m.half * NM_PAD, oy = m.y - m.half * NM_PAD, any = false, i, j;
      mctx.setTransform(DPR, 0, 0, DPR, 0, 0); mctx.clearRect(0, 0, m.half * 2 * NM_PAD, m.half * 2 * NM_PAD);
      for (i = 0; i < cross.length; i++){ var k = cross[i], on = lit(k.x, k.y, k.span * 0.4), e = Math.min(1, Math.max(0, (m.half * NM_PAD - Math.max(Math.abs(k.x - m.x), Math.abs(k.y - m.y))) / (m.half * 0.5))); any = true;
        if (on) bird(mctx, k.x - ox, k.y - oy, k.span, flapOf(k), Math.atan2(k.uy, k.ux) + Math.PI / 2, '#04060a', 0.92); else if (!onDisc(k.x, k.y, 0)) bird(mctx, k.x - ox, k.y - oy, k.span, flapOf(k), Math.atan2(k.uy, k.ux) + Math.PI / 2, '#c9d3e6', 0.07 * e); }
      for (i = 0; i < drift.length; i++){ var b = drift[i]; if (!lit(b.x, b.y, 1)) continue; var d = dir(o.heading + b.jit); any = true; bird(mctx, b.x - ox, b.y - oy, (1.6 + 3.4 * b.z) * S(), flapOf(b), Math.atan2(d.y, d.x) + Math.PI / 2, '#05070c', 0.85); }
      for (i = 0; i < skeins.length; i++){ var s = skeins[i]; if (!nearMoon(s.x - s.ux * 80, s.y - s.uy * 80) && !nearMoon(s.x, s.y) && !nearMoon(s.x - s.ux * 190, s.y - s.uy * 190)) continue; var ang = Math.atan2(s.uy, s.ux) + Math.PI / 2;
        for (j = 0; j < s.birds.length; j++){ var q = skeinBird(s, s.birds[j]); if (!lit(q.x, q.y, 1)) continue; any = true; bird(mctx, q.x - ox, q.y - oy, s.span, q.f, ang, '#04060a', 0.9); } }
      st.moon++; return any; }
    function frame(now){ raf = 0; if (!alive || document.hidden || !vis) return; raf = requestAnimationFrame(frame);
      var dt = Math.min(0.12, (now - (last || now)) / 1000); last = now; T += dt; aMain += dt; aMoon += dt; stepDrift(dt); stepCross(dt); stepSkein(dt);
      if (aMain >= 1 / (skeins.length ? 12 : 6)){ aMain = 0; if (drift.length || skeins.length || st.mainHas){ drawMain(); st.mainHas = drift.length + skeins.length > 0; } }
      if (aMoon >= 1 / 24){ aMoon = 0; var busy = cross.length > 0, i; if (!busy) for (i = 0; i < drift.length && !busy; i++) busy = onDisc(drift[i].x, drift[i].y, -6); if (!busy) for (i = 0; i < skeins.length && !busy; i++) busy = nearMoon(skeins[i].x - skeins[i].ux * 90, skeins[i].y - skeins[i].uy * 90);
        if (busy || moonDirty){ drawMoon(); moonDirty = busy; } } }
    function kick(){ if (alive && !raf && !document.hidden && vis){ last = 0; raf = requestAnimationFrame(frame); } }
    var io = null; try { io = new IntersectionObserver(function(es){ vis = es[es.length - 1].isIntersecting; if (vis) kick(); }); io.observe(cv); } catch(e){}
    function onVis(){ if (!document.hidden) kick(); } document.addEventListener('visibilitychange', onVis);
    size(); kick();
    return {
      set: function(p){ if (!p) return; var rs = (p.W && p.W !== o.W) || (p.H && p.H !== o.H) || (p.moon && (!o.moon || Math.abs(p.moon.half - o.moon.half) > 0.5)) || (!!p.moon !== !!o.moon && p.moon !== undefined);
        ['W', 'H', 'top', 'floor', 'moon', 'lit', 'litPick', 'traffic', 'heading', 'geese'].forEach(function(k){ if (p[k] !== undefined) o[k] = p[k]; }); if (rs) size(); if (!o.moon){ cross.length = 0; } kick(); },
      crossNow: function(){ var c = newCross(); if (c) cross.push(c); kick(); return !!c; }, skeinNow: function(){ skeins.push(newSkein()); kick(); },
      stats: function(){ return { drift: drift.length, cross: cross.length, skeins: skeins.length, crossed: st.cross, lines: st.skein, mainDraws: st.main, moonDraws: st.moon, traffic: o.traffic, heading: o.heading, geese: !!o.geese, moon: !!o.moon, nextCross: Math.round(nextCross), nextSkein: Math.round(nextSkein) }; },
      destroy: function(){ alive = false; if (raf) cancelAnimationFrame(raf); if (io) io.disconnect(); document.removeEventListener('visibilitychange', onVis); try { ctx.clearRect(0, 0, cv.width, cv.height); mctx.clearRect(0, 0, mcv.width, mcv.height); } catch(e){} }
    };
  };

  var C = { f: null, cv: null, wait: 0, bad: 0, slow: false, airKey: '', airT: 0, tick: 0, last: null };
  function off(){ if (C.f){ try { C.f.destroy(); } catch(e){} C.f = null; } if (C.cv && C.cv.parentNode) C.cv.parentNode.removeChild(C.cv); C.cv = null; if (C.g){ try { C.g.destroy(); } catch(e){} C.g = null; } if (C.gc && C.gc.parentNode) C.gc.parentNode.removeChild(C.gc); C.gc = null;
    if (C.tick){ clearInterval(C.tick); C.tick = 0; } }
  /* the sun's altitude at lat/lon now -- OWN COPY: the site's _sunAltNow lives inside the wx-icons script's IIFE and is
     not reachable from here (found live 10-05: every call threw, the flock sat at its midday fallback). Same low-
     precision formula, plus the equation of time (_sunAltNow leaves it out: sunset ~11 min late in October). */
  function sunAltAt(lat, lon, at){
    var d = at || new Date(), rad = Math.PI / 180, n = Math.floor((d - new Date(Date.UTC(d.getUTCFullYear(), 0, 0))) / 864e5), B = rad * 360 / 365 * (n - 81);
    var eot = 9.87 * Math.sin(2 * B) - 7.53 * Math.cos(B) - 1.5 * Math.sin(B);
    var decl = -23.44 * Math.cos(rad * (360 / 365) * (n + 10)), solT = d.getUTCHours() + d.getUTCMinutes() / 60 + d.getUTCSeconds() / 3600 + lon / 15 + eot / 60, ha = (solT - 12) * 15;
    var s = Math.sin(rad * lat) * Math.sin(rad * decl) + Math.cos(rad * lat) * Math.cos(rad * decl) * Math.cos(rad * ha);
    return Math.asin(Math.max(-1, Math.min(1, s))) / rad;
  }
  function reduced(){ try { return window.matchMedia('(prefers-reduced-motion: reduce)').matches; } catch(e){ return false; } }
  function phone(){ try { return window.matchMedia('(max-width: 768px)').matches; } catch(e){ return false; } }
  function geom(sb, hw){
    var sr = sb.getBoundingClientRect(), W = Math.round(sb.clientWidth || sr.width), H = Math.round(hw.offsetHeight || parseInt(hw.style.height, 10) || 0);
    var fl = 0.78, pt = document.getElementById('today-tl-planet-tracks');
    if (pt){ var pr = pt.getBoundingClientRect(); if (pr.height > 0 && H > 0){ var f = (pr.top - sr.top - 10) / H; if (f > 0.3 && f < 0.98) fl = f; } }
    /* THE FLOOR IS THE HOURLY LINE (user 2026-12-20: "i dont mind them going behind the location and feels line as long as they dont go below the
       hourly line"): the top of the hours row, measured; it used to rest at a fixed 78 % of the hero, ~90 px above it */
    var hr = document.getElementById('today-tl-weather-row'), hq = hr && hr.getBoundingClientRect(); if (hq && hq.height > 0 && H > 0){ var hf = Math.min(H - 4, hq.top - sr.top - 6) / H; if (hf > 0.5) fl = hf; }
    var moon = null, me = document.querySelector('#panel-hero-row .hero-moon canvas, #panel-hero-row .hero-moon .moon-img') || document.querySelector('#panel-hero-row .hero-moon');
    if (me){ var mr = me.getBoundingClientRect(); if (mr.width > 10 && mr.height > 10) moon = { x: (mr.left + mr.right) / 2 - sr.left, y: (mr.top + mr.bottom) / 2 - sr.top, r: Math.min(mr.width, mr.height) / 2 }; }
    /* NO MOON ROOST ON THE NEW SKIES (user 2026-11-24: "i just want to make sure we no longer have the rule about birds appearing and exiting
       from the moon since they fly in front now"): the moon is drawn IN the v8 sky, under this canvas, so a bird 'going home' into it
       vanished on its face. Without a moon the flock's own default holds -- birds arrive and leave just past the top-right corner -- and
       every keep-clear-of-the-disc rule (forms, falcon, coast birds) switches off with it */
    var disc = moon;   /* the falcon still keeps its dives clear of it. The FIRST match can be the hidden #moon-canvas (0 x 0): take the one that shows */
    if (!disc) Array.prototype.some.call(document.querySelectorAll('#panel-hero-row .hero-moon canvas, #panel-hero-row .hero-moon .moon-img'), function(e){ var q = e.getBoundingClientRect(); if (q.width < 10 || q.height < 10) return false;
      disc = { x: (q.left + q.right) / 2 - sr.left, y: (q.top + q.bottom) / 2 - sr.top, r: Math.min(q.width, q.height) / 2 }; return true; });
    if (window.bvSky3D7 && window.bvSky3D8) moon = null;
    /* the top: below the summary (#conditions-briefing) -- the panel reaches the card top, under the date bar and the
       briefing text, and the flock flew through the words */
    var top = 0.08, bf = sb.querySelector('#conditions-briefing');
    if (bf){ var br = bf.getBoundingClientRect(); if (br.height > 0 && H > 0){ var tf = (br.bottom - sr.top + 16) / H; if (tf > 0 && tf < fl - 0.25) top = tf; } }
    return { W: W, H: H, floor: fl, moon: moon, disc: disc, band: [top, Math.max(top + 0.2, fl - 0.12)] };
  }
  /* THE NEW SKIES' BIRDS (2026-11-24, from the cloud lab; only while the volumetric sky v8 is on -- window.bvSky3D7 is set by its
     switch): they come out after FIRST SONG and are home by LAST SONG (the BIRDS widget's own detections, window._bvSongCues, as
     sun angles; fallback the dawn chorus at -9 deg and the last song at -4 deg), the flock's own day plan stretched to that window;
     fewer in strong wind or hard cold, lower under a heavy deck; carried by the surface wind; and geese skeins (geese in sky3d8.js) */
  function v8(){ return !!(window.bvSky3D7 && window.bvSky3D8); }
  function inLA(){ var L = window.LOCATION; return !!(L && L.lat > 33.60 && L.lat < 34.50 && L.lon > -119.00 && L.lon < -117.60); }
  function lightNow(){ var s = sun(), L = window.LOCATION || {}; return window.bvBirdLight(s.alt, s.eve, s.month, +L.lat || 40.7, C.last); }
  function locMin(){ var d = new Date(); try { if (window.locNowNaive) d = window.locNowNaive(); } catch(e){} return d.getHours() * 60 + d.getMinutes() + d.getSeconds() / 60; }
  function atMin(m){ return new Date(Date.now() + (m - locMin()) * 60e3); }
  function songTH(){ var L = window.LOCATION, th = { first: -9, last: -4, fm: null, lm: null }; if (!L) return th;
    try { var d = window.locNowNaive ? window.locNowNaive() : new Date(), k = d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2), c = (window._bvSongCues || {})[k] || {};
      if (c.first && isFinite(c.first.m)){ th.fm = c.first.m; th.first = Math.max(-14, Math.min(-2, sunAltAt(L.lat, L.lon, atMin(c.first.m)))); }
      if (c.last && isFinite(c.last.m)){ th.lm = c.last.m; th.last = Math.max(-12, Math.min(1, sunAltAt(L.lat, L.lon, atMin(c.last.m)))); } } catch(e){}
    return th; }
  function songOpen(){ var s = sun(), th = songTH(); return s.eve ? s.alt > th.last : s.alt > th.first; }
  function stretched(s){ if (!v8()) return s; var th = songTH(), a = s.alt;
    if (s.eve){ if (a < 2) a = -0.3 + Math.max(a - th.last, 0) * (2.3 / (2 - th.last)); } else if (a < 1.5) a = -0.8 + Math.max(a - th.first, 0) * (2.3 / (1.5 - th.first));
    return { alt: a, eve: s.eve, month: s.month }; }
  function mood(g, st){ var W = window._bvSkyWind, v = W ? W.surface() : [0, 0], spd = Math.hypot(v[0], v[1]), tc = W ? W.tempC() : null, S = Math.max(0.45, Math.min(1, g.W / 1180));
    var fW = spd < 8 ? 1 : spd > 16 ? 0.3 : 1 - 0.7 * (spd - 8) / 8, fT = tc == null || tc > 0 ? 1 : tc < -12 ? 0.45 : 1 + 0.55 * tc / 12;
    var band = st === 'overcast' ? [Math.max(g.band[0], 0.32), Math.max(g.band[1], 0.86)] : spd > 12 ? [Math.max(g.band[0], 0.16), g.band[1]] : g.band;
    return { n: Math.round((phone() ? 380 : 650) * fW * fT), band: band, drift: [v[0] * 4 * S * 0.7, 0, -v[1] * 4 * S * 0.3], gust: spd, wind: v }; }
  function geese(sb, hw, g){ if (!v8() || typeof window.bvGeese !== 'function'){ if (C.g){ C.g.destroy(); C.g = null; } if (C.gc && C.gc.parentNode) C.gc.parentNode.removeChild(C.gc); C.gc = null; return; }
    if (!C.gc){ C.gc = document.createElement('canvas'); C.gc.id = 'hero-geese'; C.gc.style.cssText = 'position:absolute;left:0;top:0;z-index:0;pointer-events:none;'; }
    if (C.gc.parentNode !== sb || C.gc.nextSibling !== C.cv) sb.insertBefore(C.gc, C.cv);
    var L = window.LOCATION || {}, d = new Date(); try { if (window.locNowNaive) d = window.locNowNaive(); } catch(e){}
    var th = songTH(), rise = null, set = null, prev = null; for (var m = 0; m < 1440; m += 4){ var a = sunAltAt(L.lat, L.lon, atMin(m)); if (prev != null){ if (prev <= -0.83 && a > -0.83) rise = m; if (prev > -0.83 && a <= -0.83) set = m; } prev = a; }
    var sn = { el: sun().alt, min: locMin(), month: d.getMonth() + 1, first: th.fm != null ? th.fm : (rise != null ? rise - 45 : null), last: th.lm != null ? th.lm : (set != null ? set + 20 : null), rise: rise, set: set }, md = mood(g, C.last);
    if (!C.g) C.g = window.bvGeese(C.gc, { W: g.W, H: g.H, tH: 0.7, tilt: 0.03, lat: +L.lat || 40, sun: sn, wind: md.wind, light: lightNow(), few: inLA(), disc: g.disc, seed: (Date.now() / 864e5) | 0 });
    else C.g.set({ W: g.W, H: g.H, sun: sn, wind: md.wind, light: lightNow(), few: inLA(), disc: g.disc, lat: +(window.LOCATION || {}).lat || 40, on: songOpen() }); }
  /* what to hand set(): the size only when it changed (setting it resizes the canvas), the rest always */
  function box(g){ var p = { floor: g.floor, moon: g.moon, disc: g.disc, band: g.band, sun: stretched(sun()) }; if (v8()){ var md = mood(g, C.last); p.n = md.n; p.band = md.band; p.drift = md.drift; p.gust = md.gust; p.jet = false; } p.light = lightNow(); if (g.W !== C.gw || g.H !== C.gh){ p.W = g.W; p.H = g.H; C.gw = g.W; C.gh = g.H; } return p; }
  function sun(){
    var today = (window._tlDayOffset || 0) === 0, alt = 45, d = new Date();
    try { if (today && window.LOCATION) alt = sunAltAt(LOCATION.lat, LOCATION.lon); } catch(e){}
    try { if (window.locNowNaive) d = window.locNowNaive(); } catch(e){}
    return { alt: alt, eve: today ? d.getHours() >= 12 : false, month: d.getMonth() + 1 };
  }
  function air(){
    var L = window.LOCATION; if (!L || !C.f) return;
    var key = L.lat.toFixed(2) + ',' + L.lon.toFixed(2), now = Date.now();
    if (key === C.airKey && now - C.airT < 3600e3) return;
    C.airKey = key; C.airT = now;
    fetch('https://api.open-meteo.com/v1/forecast?latitude=' + L.lat + '&longitude=' + L.lon + '&models=ecmwf_ifs025&wind_speed_unit=mph&timezone=auto&forecast_days=1'
        + '&hourly=temperature_250hPa,relative_humidity_250hPa,wind_speed_250hPa,wind_direction_250hPa')
      .then(function(r){ return r.json(); }).then(function(j){
        if (!C.f || !j || !j.hourly) return;
        var h = j.hourly, hr = 12; try { hr = (window.locNowNaive ? window.locNowNaive() : new Date()).getHours(); } catch(e){}
        var i = Math.min(h.time.length - 1, hr), tC = h.temperature_250hPa[i], rh = h.relative_humidity_250hPa[i], sp = h.wind_speed_250hPa[i], dir = h.wind_direction_250hPa[i];
        if (tC == null || rh == null) return;
        var c = bvFlock.contrail(tC, rh);    /* ECMWF's RH is over ICE at these temperatures -- what persistence needs */
        C.f.set({ contrail: c.forms, trail: c.life || 1, spread: c.spread, wind: sp != null && dir != null ? -sp * Math.sin(dir * Math.PI / 180) : 0 });
      }).catch(function(){ C.airT = 0; });
  }
  /* THE NIGHT CONTROLLER: clear and partly cloudy nights, today only, once the sky is properly dark (the sun 6 deg down, full by 12).
     TRAFFIC is the BIRDS widget's own call for the night (window._bwFlight: the wind against the flyway, rain; OFF SEASON outside
     passage) -- a model estimate, hence the soft, faint drawing; without it a low seasonal level. HEADING: its flyway heading, or
     south from July to January and north from February to June. GEESE: October to March. The moon's lit part is read from the
     moon photo itself (a 48 px copy), so any phase and orientation works; where the photo cannot be read, the whole disc counts. */
  var N = { f: null, cv: null, mcv: null, tick: 0, wait: 0, since: 0, mask: null, maskSrc: '', lits: null, st: '' };
  function nOff(){ if (N.f){ try { N.f.destroy(); } catch(e){} N.f = null; } [N.cv, N.mcv].forEach(function(c){ if (c && c.parentNode) c.parentNode.removeChild(c); }); N.cv = N.mcv = null; if (N.tick){ clearInterval(N.tick); N.tick = 0; } N.since = 0; }
  function nMask(img){ var src = img ? (img.currentSrc || img.src || '') : ''; if (!src || src === N.maskSrc) return; N.maskSrc = src; N.mask = null; N.lits = null;
    var im = new Image(); im.crossOrigin = 'anonymous'; im.onload = function(){ if (N.maskSrc !== src) return; try { var c = document.createElement('canvas'); c.width = c.height = 48; var x = c.getContext('2d', { willReadFrequently: true }); x.drawImage(im, 0, 0, 48, 48);
      var d = x.getImageData(0, 0, 48, 48).data, m = new Uint8Array(2304), L = []; for (var i = 0; i < 2304; i++){ var v = (d[i * 4] * 0.3 + d[i * 4 + 1] * 0.59 + d[i * 4 + 2] * 0.11) > 46 ? 1 : 0; m[i] = v; if (v){ var u = (i % 48 + 0.5) / 48 - 0.5, w = ((i / 48) | 0) / 48 + 0.5 / 48 - 0.5; if (u * u + w * w < 0.34 * 0.34) L.push(i); } } N.mask = m; N.lits = L; } catch(e){ N.mask = null; N.lits = null; } }; im.onerror = function(){}; im.src = src; }
  function nLit(u, v){ if (!N.mask) return true; var x = Math.floor(u * 48), y = Math.floor(v * 48); return x >= 0 && y >= 0 && x < 48 && y < 48 && N.mask[y * 48 + x] === 1; }
  function nPick(){ if (!N.mask) return [0.5 + (Math.random() - 0.5) * 0.4, 0.5 + (Math.random() - 0.5) * 0.4]; if (!N.lits || N.lits.length < 60) return null;   /* a sliver or a new moon: nothing to cross */ var i = N.lits[(Math.random() * N.lits.length) | 0]; return [(i % 48 + 0.5) / 48, (((i / 48) | 0) + 0.5) / 48]; }
  function nParams(sb, hw, st){ var g = geom(sb, hw), sr = sb.getBoundingClientRect(), s = sun(), mo = (function(){ try { return (window.locNowNaive ? window.locNowNaive() : new Date()).getMonth() + 1; } catch(e){ return 10; } })();
    var img = document.getElementById('moon-mini-img'), moon = null; if (img){ var r = img.getBoundingClientRect(), cs = getComputedStyle(img); if (r.width > 20 && cs.display !== 'none' && cs.visibility !== 'hidden'){ var cp = /circle\(([\d.]+)%/.exec(cs.clipPath || ''), half = r.width / 2; moon = { x: r.left + half - sr.left, y: r.top + r.height / 2 - sr.top, half: half, r: half * (cp ? 2 * parseFloat(cp[1]) / 100 : 0.93) }; nMask(img); } }
    var fl = null; try { fl = window._bwFlightInfo ? window._bwFlightInfo().night : (window._bwFlight || null); } catch(e){}
    var passage = (mo >= 3 && mo <= 5) || (mo >= 8 && mo <= 11), tr = fl ? ({ 'BIG FLIGHT NIGHT': 0.9, 'GOOD MOVEMENT': 0.65, 'MODERATE': 0.5, 'SLOW': 0.3, 'POOR': 0.16, 'GROUNDED': 0, 'OFF SEASON': 0.1 })[fl.rate] : null; if (tr == null) tr = passage ? 0.35 : 0.1;
    var dark = Math.max(0, Math.min(1, (-s.alt - 6) / 6)); if (st === 'partly') tr *= 0.6;
    return { W: g.W, H: g.H, top: Math.round(g.band[0] * g.H), floor: Math.round(g.floor * g.H), moon: moon, lit: nLit, litPick: nPick, traffic: tr * dark, heading: fl && fl.heading != null && isFinite(fl.heading) ? +fl.heading : ((mo >= 7 || mo === 1) ? 200 : 20), geese: dark > 0.5 && (mo >= 10 || mo <= 3) && !(fl && fl.rate === 'GROUNDED') }; }
  function nPlace(sb, hw, p){ if (N.cv.parentNode !== sb || N.cv.previousSibling !== hw) sb.insertBefore(N.cv, hw.nextSibling); if (N.mcv.parentNode !== sb) sb.appendChild(N.mcv);
    var m = p.moon, d = m ? m.half * 2 * NM_PAD : 0, css = 'position:absolute;pointer-events:none;z-index:6;left:' + (m ? Math.round(m.x - d / 2) : 0) + 'px;top:' + (m ? Math.round(m.y - d / 2) : 0) + 'px;display:' + (m ? 'block' : 'none') + ';'; if (N.mcss !== css){ N.mcss = css; N.mcv.style.cssText = css + 'width:' + Math.round(d) + 'px;height:' + Math.round(d) + 'px;'; }
    if (m){ m.x = Math.round(m.x - d / 2) + d / 2; m.y = Math.round(m.y - d / 2) + d / 2; } }   /* the canvas sits on whole pixels: keep the disc's centre in step with it */
  function night(st, hw, sb){
    var ok = !!sb && !window.BV_LITE && !reduced() && typeof window.bvNightMig === 'function' && (window._tlDayOffset || 0) === 0 && (st === 'clear-night' || st === 'partly') && sun().alt < -6;
    if (!ok){ nOff(); N.st = st; return; }
    if (document.getElementById('site-loading-screen') || !N.since || performance.now() - N.since < 2500 || N.st !== st){   /* as by day: the sky must hold 2.5 s (the observed clouds re-read it at launch) */
      if (N.st !== st || !N.since){ N.since = performance.now(); N.st = st; } if (!N.f){ if (!N.wait) N.wait = setTimeout(function(){ N.wait = 0; var h = document.getElementById('hero-wx'); try { if (h) night(N.st, h, h.parentNode && h.parentNode.classList && h.parentNode.classList.contains('today-tl-sky-bar') ? h.parentNode : null); } catch(e){} }, 700); return; } }
    var p = nParams(sb, hw, st); if (p.W < 40 || p.H < 60) return;
    if (!N.cv){ N.cv = document.createElement('canvas'); N.cv.id = 'hero-nightbirds'; N.cv.style.cssText = 'position:absolute;left:0;top:0;z-index:0;pointer-events:none;'; N.mcv = document.createElement('canvas'); N.mcv.id = 'hero-nightbirds-moon'; N.mcss = ''; }
    nPlace(sb, hw, p);
    if (!N.f){ N.f = window.bvNightMig(N.cv, N.mcv, p);
      N.tick = setInterval(function(){ if (document.hidden) return; var h = document.getElementById('hero-wx'); if (h) window._bvFlockSync(C.last != null ? C.last : N.st, h); }, 20000); }
    else N.f.set(p);
  }
  window._bvNightBirds = function(){ return N.f; };
  /* THE ORDER IN THE HERO: sky, moon, birds, name. The moon and the name share #panel-hero-row (z 5), so no layer could sit between them; with the
     row itself at z auto its children stack with the birds' canvases directly: moon 5, birds 6, name 7 (still under the summary, later in the page) */
  var ZCSS = document.createElement('style'); ZCSS.id = 'bv-birds-over-moon'; ZCSS.textContent = 'html #panel-hero-row{z-index:auto;} html #panel-hero-row > .hero-icon, html #panel-hero-row > .hero-moon{z-index:5;} html #panel-hero-row > #hero-mid{z-index:7;} #hero-geese, #hero-flock{z-index:6 !important;}'; document.head.appendChild(ZCSS);
  window._bvFlockSync = function(st, hw){
    try {
      var sb = hw && hw.parentNode && hw.parentNode.classList && hw.parentNode.classList.contains('today-tl-sky-bar') ? hw.parentNode : null;
      try { night(st, hw, sb); } catch(e){}
      /* THE BIRDS FLY UNDER CLOUD TOO (user 2026-11-23: "yeah add them to partly cloudy and overcast"): starlings murmurate under grey
         skies (the big winter displays often are); they fly far below the deck, so they are drawn over it. Daytime only -- partly and
         overcast are the same hero states by night -- and never in rain, snow, storms or fog (they shelter) */
      var flyOK = v8() ? (/^(clear-day|partly|overcast)$/.test(st) && songOpen()) : (st === 'clear-day' || ((st === 'partly' || st === 'overcast') && (function(){ try { return sun().alt > -2; } catch(e){ return false; } })()));
      if (!flyOK || !sb || window.BV_LITE || C.slow || reduced() || typeof window.bvFlock !== 'function'){ C.clearSince = 0; C.last = st; off(); return; }
      if (document.getElementById('site-loading-screen')){
        if (!C.wait) C.wait = setTimeout(function(){ C.wait = 0; var h = document.getElementById('hero-wx'); window._bvFlockSync(C.last, h); }, 400);
        C.last = st; return;
      }
      /* WAIT FOR THE OBSERVED SKY (user 2026-11-23: "whats going on with the birds", a recording of them flashing in at load and
         vanishing): the hero is first drawn from the model's hour (clear), then ~1.5 s later the airport reports land and the
         observed cover can turn it overcast (_heroSkyCode, only upward). Launching on the model's clear sky put the flock up for a
         moment and took it down again. So the flock waits until the observed clouds are in -- or 6 s, if they never come */
      if (!C.f){
        if (!C.clearSince) C.clearSince = performance.now();
        if (performance.now() - C.clearSince < 2500){   /* the sky must STAY clear 2.5 s: the observed/radar re-reads turn it within ~2 s */
          if (!C.wait) C.wait = setTimeout(function(){ C.wait = 0; var h = document.getElementById('hero-wx'); window._bvFlockSync(C.last, h); }, 600);
          C.last = st; return;
        }
      }
      C.last = st;
      if (!C.cv){ C.cv = document.createElement('canvas'); C.cv.id = 'hero-flock'; C.cv.style.cssText = 'position:absolute;left:0;top:0;z-index:0;pointer-events:none;'; }
      if (C.cv.parentNode !== sb || C.cv.previousSibling !== hw) sb.insertBefore(C.cv, hw.nextSibling);
      var g = geom(sb, hw); if (g.W < 40 || g.H < 60) return;
      /* which birds: the LA basin gets the coast (pelicans, a red-tail, gulls); everywhere else the murmuration and the peregrine */
      var la = (function(){ var L = window.LOCATION; return !!(L && L.lat > 33.60 && L.lat < 34.50 && L.lon > -119.00 && L.lon < -117.60); })();
      /* the peregrine's attacks are NYC's alone (user 2026-10-13: "no other place but NYC should have the peregrine attacks") */
      var nyc = (function(){ var L = window.LOCATION; return !!(L && L.lat > 40.40 && L.lat < 41.10 && L.lon > -74.35 && L.lon < -73.60); })();
      var kind = la ? 'coast' : nyc ? 'flock-nyc' : 'flock';
      if (C.f && C.kind !== kind){ off(); if (!C.cv){ C.cv = document.createElement('canvas'); C.cv.id = 'hero-flock'; C.cv.style.cssText = 'position:absolute;left:0;top:0;z-index:0;pointer-events:none;'; } sb.insertBefore(C.cv, hw.nextSibling); }
      if (!C.f){
        var ph = phone();
        C.gw = g.W; C.gh = g.H; C.kind = kind;
        C.f = la ? bvCoast(C.cv, { W: g.W, H: g.H, floor: g.floor, moon: g.moon, band: g.band, light: lightNow(), sun: sun(), seed: (Date.now() / 864e5) | 0 })
                 : bvFlock(C.cv, { W: g.W, H: g.H, floor: g.floor, moon: g.moon, disc: g.disc, band: g.band, light: lightNow(), sun: stretched(sun()), n: ph ? 380 : 650, jet: !ph && !v8(), falcon: nyc, seed: (Date.now() / 864e5) | 0 });   /* v8 draws the 3-D jet */
        air();
        /* the sun moves, the moon and the panel settle: re-read every 20 s; the watchdog every 2 s */
        var n = 0;
        C.tick = setInterval(function(){
          if (!C.f) return;
          if (!document.hidden){
            var s = C.f.stats();
            if (s.fps > 5){ if (s.sim + s.draw > 9) C.bad++; else C.bad = Math.max(0, C.bad - 1); }
            if (C.bad >= 4){ C.slow = true; off(); return; }
          }
          if (++n % 10 === 0 || v8()){ var h2 = document.getElementById('hero-wx'); if (h2 && h2.parentNode){ var g2 = geom(h2.parentNode, h2); C.f.set(box(g2)); geese(h2.parentNode, h2, g2); if (v8() && !songOpen()){ C.f.set({ n: 0 }); } } if (n % 10 === 0) air(); }
        }, 2000);
      } else {
        C.f.set(box(g));
      }
      geese(sb, hw, g);
    } catch(e){}
  };
  window.addEventListener('resize', function(){ var h = document.getElementById('hero-wx'); if ((C.f || N.f) && h) window._bvFlockSync(C.last != null ? C.last : N.st, h); });
  /* for checking from the console: the running flock (stats(), form()) or null */
  window._bvFlock = function(){ return C.f; };
})();
