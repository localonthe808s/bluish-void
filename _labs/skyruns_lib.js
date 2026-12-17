/* extracted from index.html by the lab builder (2026-12-17) -- the strip icons' own drawing functions, unchanged */
var _seed=1;
function _srand(s){ _seed=(s>>>0)||1; }
function _rand(){ _seed=(_seed+0x6D2B79F5)|0; var t=Math.imul(_seed^_seed>>>15,1|_seed); t=(t+Math.imul(t^t>>>7,61|t))^t; return ((t^t>>>14)>>>0)/4294967296; }
var _rnd=function(a,b){ return a+_rand()*(b-a); };
function _hash(str){ str=''+str; var h=2166136261>>>0; for(var i=0;i<str.length;i++){ h^=str.charCodeAt(i); h=Math.imul(h,16777619); } return h>>>0; }
let UID=0; const uid=()=> 'g'+(UID++);
function _icEl(){
  if(!window._icT0) window._icT0 = Date.now();
  return (Date.now() - window._icT0) / 1000;
}
function starCluster(cx,cy,spread,n){
  const gauss=()=>(_rand()+_rand()+_rand()-1.5)/1.5;
  let s='';
  for(let i=0;i<n;i++){
    const px=cx+gauss()*spread, py=cy+gauss()*spread, r=_rnd(0.35,1.1);
    const c=_rand()<0.14?'#bcd0ff':(_rand()>0.86?'#fff1da':'#eef4ff');
    s+=`<circle class="twinkle" cx="${px.toFixed(1)}" cy="${py.toFixed(1)}" r="${r.toFixed(2)}" fill="${c}" style="animation-duration:${_rnd(1.8,3.6).toFixed(2)}s;animation-delay:-${(_rnd(0,3.2)+_icEl()+_icEl()).toFixed(2)}s"/>`;
  }
  for(let i=0;i<3;i++){
    const px=cx+gauss()*spread*0.6, py=cy+gauss()*spread*0.6;
    s+=_brightStar(px,py);
  }
  return s;
}
function _brightStar(x,y){ const sp=3.5;
  return `<g class="twinkle" style="animation-duration:${_rnd(2,3).toFixed(2)}s;animation-delay:-${(_rnd(0,2)+_icEl()+_icEl()).toFixed(2)}s"><circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="1.5" fill="#f5f9ff"/><line x1="${x.toFixed(1)}" y1="${(y-sp).toFixed(1)}" x2="${x.toFixed(1)}" y2="${(y+sp).toFixed(1)}" stroke="#f5f9ff" stroke-width="0.5" opacity=".55"/><line x1="${(x-sp).toFixed(1)}" y1="${y.toFixed(1)}" x2="${(x+sp).toFixed(1)}" y2="${y.toFixed(1)}" stroke="#f5f9ff" stroke-width="0.5" opacity=".55"/></g>`; }
function nebula(cx,cy,r,tint){ const g=uid(), f=uid();
  const T = tint==='rose' ? ['rgba(214,150,186,.24)','rgba(210,160,190,.10)','rgba(210,160,190,0)']
          : tint==='teal' ? ['rgba(140,198,200,.22)','rgba(150,190,205,.09)','rgba(150,190,205,0)']
          :                  ['rgba(158,140,206,.26)','rgba(150,164,214,.11)','rgba(150,164,214,0)'];
  return `<defs><radialGradient id="${g}" cx="50%" cy="45%" r="55%"><stop offset="0%" stop-color="${T[0]}"/><stop offset="42%" stop-color="${T[1]}"/><stop offset="100%" stop-color="${T[2]}"/></radialGradient><filter id="${f}" x="-40%" y="-40%" width="180%" height="180%"><feGaussianBlur stdDeviation="3.2"/></filter></defs><ellipse cx="${cx}" cy="${cy}" rx="${r}" ry="${(r*0.6).toFixed(1)}" fill="url(#${g})" filter="url(#${f})" transform="rotate(-24 ${cx} ${cy})"/>`; }
function planet(x,y,r,col){ const h=uid();
  return `<defs><radialGradient id="${h}" cx="50%" cy="50%" r="50%"><stop offset="0%" stop-color="#ffffff"/><stop offset="20%" stop-color="${col}"/><stop offset="52%" stop-color="${col}" stop-opacity="0.38"/><stop offset="100%" stop-color="${col}" stop-opacity="0"/></radialGradient></defs><circle cx="${x}" cy="${y}" r="${(r*2.3).toFixed(1)}" fill="url(#${h})"/><circle cx="${x}" cy="${y}" r="${(r*0.62).toFixed(2)}" fill="#ffffff"/>`; }
function meteor(x,y,len,dur,dl){ const g=uid();
  x=x==null?26:x; y=y==null?20:y; len=len==null?13:len; dur=dur==null?5.5:dur; dl=dl==null?0:dl;
  return `<defs><linearGradient id="${g}" x1="0" y1="0" x2="1" y2="0"><stop offset="0%" stop-color="rgba(255,255,255,0)"/><stop offset="100%" stop-color="rgba(255,255,255,.95)"/></linearGradient></defs>
    <g class="an-meteor" style="animation-duration:${dur}s;animation-delay:-${(+dl+_icEl()).toFixed(2)}s"><g transform="translate(${x},${y}) rotate(46)"><rect x="${-len}" y="-0.5" width="${len}" height="1" rx="0.5" fill="url(#${g})"/><circle cx="0" cy="0" r="1.1" fill="#fff"/></g></g>`; }
function nightSky(){
  let s='';
  for(let i=0;i<58;i++){ const x=_rnd(11,89), y=_rnd(11,87), r=_rnd(0.3,1.0);
    const c=_rand()<0.14?'#bcd0ff':(_rand()>0.88?'#fff1da':'#eef4ff');
    s+=`<circle class="twinkle" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${r.toFixed(2)}" fill="${c}" style="animation-duration:${_rnd(1.8,3.8).toFixed(2)}s;animation-delay:-${(_rnd(0,3.5)+_icEl()+_icEl()).toFixed(2)}s"/>`; }
  s += starCluster(40,62,12,28);
  s += _brightStar(30,26)+_brightStar(72,40)+_brightStar(55,74);
  s += nebula(70,66,13);
  s += planet(78,22,1.8,'#ffd9a0',true) + planet(22,72,1.3,'#ff9e86');
  s += meteor(22,16,11,5.4,0) + meteor(52,12,14,6.6,2.2) + meteor(74,30,9,7.6,4.4);   // 3 different shooting stars, staggered
  return s;
}
function _miniFlockBirds(kBoost, roamK){
  // THREE identifiable birds — yellow, red, blue — replacing the dense
  // 38-speck flock (which read as a gnat swarm at strip size). Each bird:
  // colored body + beak + eye + forked tail + flapping filled wings, on
  // its own wander loop; the group still patrols via an-minifly.
  var kb = kBoost || 1, rk = roamK || 1;
  // species-flavored palettes: b body, bl belly/chest, w wing+tail, bk beak,
  // lg legs (goldfinch-ish / cardinal-ish / bluebird-ish w/ rusty chest)
  var COLS=[
    {b:'#f2c23a', bl:'#f9e08c', w:'#d3961d', bk:'#e8875a', lg:'#c9895a'},
    {b:'#d94f3d', bl:'#ea8371', w:'#a83422', bk:'#e89a3c', lg:'#9a6a58'},
    {b:'#4a90e2', bl:'#d98d4c', w:'#2c66ae', bk:'#3a3f4a', lg:'#5a5f6a'}
  ];
  var POS=[[-18,-7],[16,-13],[4,13]];
  // seeded shuffle of which color takes which formation slot
  var ord=[0,1,2];
  for(var sh=2;sh>0;sh--){ var sj=Math.min(sh,Math.floor(_rnd(0,sh+1))); var tt=ord[sh]; ord[sh]=ord[sj]; ord[sj]=tt; }
  var out='';
  for(var i=0;i<3;i++){
    var ci=ord[i];
    var bx=POS[i][0]+_rnd(-6,6), by=POS[i][1]+_rnd(-4.5,4.5);
    var rot=_rnd(-14,14).toFixed(0), sc=(_rnd(1.35,1.6)*kb/rk).toFixed(2);
    var C=COLS[ci];
    var beat=_rnd(0.48,0.68).toFixed(2), ph=_rnd(0,0.6).toFixed(2);
    // each bird flies its OWN patrol circuit (path/duration/phase/direction
    // all seeded) — adjacent clear hours stop moving as cloned formations
    var fly='animation-name:ic-minifly'+Math.min(2,Math.floor(_rnd(0,3)))
      +';animation-duration:'+_rnd(16,30).toFixed(1)+'s;animation-delay:-'+_rnd(0,24).toFixed(1)+'s'
      +(_rand()<0.5?';animation-direction:reverse':'');
    out+='<g transform="scale('+rk+')"><g class="an-minifly" style="'+fly+'">'
      +'<g class="an-miniw" style="animation-name:ic-miniw'+i+';animation-duration:'+_rnd(5.5,9).toFixed(2)+'s;animation-delay:-'+_rnd(0,6).toFixed(2)+'s'+(i===1?';animation-direction:reverse':'')+'">'
      +'<g transform="translate('+bx.toFixed(1)+','+by.toFixed(1)+') rotate('+rot+') scale('+sc+')">'
      // body bob counter-phase to the wingbeat (same duration, +half cycle)
      +'<g class="an-birdbob" style="animation-duration:'+beat+'s;animation-delay:-'+(parseFloat(ph)+parseFloat(beat)/2).toFixed(2)+'s">'
      // far wing: darker, behind the body, mid-downstroke pose (static)
      +'<path d="M-0.5 -0.6 Q-2.9 -2.8 -4.8 -2.3 Q-3 -0.9 -0.9 -0.25 Z" fill="'+C.w+'" opacity=".5"/>'
      // longer notched tail trailing back (wing tone)
      +'<path d="M-3 -0.2 L-5.9 -1.15 L-5.15 -0.05 L-5.8 1.1 L-2.8 0.55 Z" fill="'+C.w+'"/>'
      // body with blended head bump (one continuous silhouette, no seam)
      +'<path d="M-3.3 0.15 Q-3 -1.05 -1.5 -1.4 Q0.1 -1.75 1.5 -1.62 Q2 -2.3 2.9 -2.2 Q3.85 -2.05 3.95 -1.2 Q4 -0.7 3.5 -0.35 Q2.9 0.75 1 1.25 Q-1.3 1.7 -2.7 1.05 Q-3.3 0.7 -3.3 0.15 Z" fill="'+C.b+'" stroke="'+C.w+'" stroke-width="0.22"/>'
      // lighter belly/chest crescent
      +'<path d="M-2.6 0.75 Q-0.8 1.5 1 1.15 Q2.5 0.7 3.2 -0.1 Q2.6 1.05 0.7 1.5 Q-1.5 1.85 -2.6 0.75 Z" fill="'+C.bl+'"/>'
      // accurate beak (upper+lower mandible) + eye with glint
      +'<path d="M3.9 -1.55 L5.35 -1.15 L3.9 -0.95 Z" fill="'+C.bk+'"/>'
      +'<path d="M3.9 -0.95 L5.05 -1.05 L3.85 -0.62 Z" fill="'+C.bk+'" opacity=".8"/>'
      +'<circle cx="3.05" cy="-1.5" r="0.32" fill="rgba(20,25,40,.95)"/>'
      +'<circle cx="3.14" cy="-1.6" r="0.09" fill="#fff" opacity=".9"/>'
      // species head details: goldfinch black cap / cardinal crest+mask /
      // bluebird darker crown
      +(ci===0?'<path d="M3.35 -2.1 Q3.75 -2.25 4 -1.85 Q3.75 -1.6 3.35 -1.7 Z" fill="#33302c"/>':'')
      +(ci===1?'<path d="M2.15 -2.1 L2.55 -2.95 L2.95 -2.05 Z" fill="'+C.b+'" stroke="'+C.w+'" stroke-width="0.2"/><path d="M3.5 -1.72 L3.98 -1.5 L3.94 -1.02 L3.55 -1.12 Z" fill="#3a2321"/>':'')
      +(ci===2?'<path d="M1.95 -1.72 Q2.95 -2.42 3.92 -1.68 Q2.95 -2.02 1.95 -1.72 Z" fill="'+C.w+'"/>':'')
      // legs tucked under the rear belly in flight, tiny feet
      +'<path d="M-0.5 1.25 q0.1 0.6 0.5 0.85 m-0.02 0 l0.42 0.12 M0.6 1.2 q0.15 0.55 0.55 0.8 m-0.02 0 l0.42 0.1" fill="none" stroke="'+C.lg+'" stroke-width="0.3" stroke-linecap="round"/>'
      // near wing: root on the shoulder line, scalloped primaries at the tip
      +'<g class="an-wingbeat" style="animation-duration:'+beat+'s;animation-delay:-'+ph+'s">'
      +'<path d="M1.1 -0.85 Q0.3 -4.3 -2.7 -5.55 Q-1.7 -5.7 -0.75 -5.35 L-1 -4.6 Q-0.1 -5.05 0.75 -4.55 L0.45 -3.8 Q1.35 -3.95 1.85 -3 Q2.25 -1.9 1.95 -0.85 Z" fill="'+C.b+'" stroke="'+C.w+'" stroke-width="0.3" stroke-linejoin="round"/>'
      +'<path d="M1.1 -0.85 Q0.5 -3.4 -1.3 -4.7 Q0 -3.9 0.9 -2.4 Q1.3 -1.5 1.4 -0.85 Z" fill="'+C.w+'" opacity=".45"/>'
      +'</g></g></g></g></g></g>';
  }
  return out;
}
/* clouds (extracted from index.html for the clear-sky runs lab, 2026-12-17) */
let CLOUD_SHAPE = 'widelow';
const SHAPES = {
  wide:    [[50,55,33,11],[27,58,15,9],[73,58,15,9],[44,49,15,10],[61,50,14,10]],
  low:     [[50,58,30,9],[30,60,14,7],[70,60,14,7],[43,52,14,9],[60,53,13,9],[50,49,12,8]],
  // hybrids of the two favourites:
  widelow: [[50,57,33,10],[27,59,15,8],[73,59,15,8],[43,51,15,9],[61,52,14,9],[50,48,13,8]],
  // widelow base + heaped's rising top — TALLER raincloud for the precip icons
  // (a flat deck reads as fair-weather; rain comes from a built-up cloud)
  tallrain:[[50,57,33,10],[27,59,15,8],[73,59,15,8],[42,50,15,10],[61,51,14,10],[50,44,13,11],[44,38,10,9],[57,39,10,9],[50,33,8,7]],
  broad:   [[50,56,35,10],[25,59,16,8],[75,59,16,8],[41,50,16,9],[60,51,15,9]],
  softlow: [[50,58,31,9],[31,60,15,7],[69,60,15,7],[45,53,14,8],[58,53,14,8],[50,50,13,8],[38,55,10,7]],
  classic: [[50,51,27,14],[33,56,14,10],[67,55,15,11],[47,44,16,12],[62,47,12,9]],
  heaped:  [[50,55,22,12],[35,59,14,10],[65,58,15,11],[45,43,15,13],[58,41,13,12],[50,35,11,10]],
  // fuller mini-cumulus for scattered fair-weather clouds — flat-ish base, bumpy top,
  // same fractal filter as the main cloud so each reads as a real detailed cloud
  puff:    [[50,55,14,8],[37,58,9,7],[63,58,9,7],[46,48,10,8],[58,49,9,8],[50,44,7,6]],
  // wider + flatter wide-low, for the overcast deck (single continuous mass)
  deck:    [[50,56,48,8],[18,58,18,6],[82,58,18,6],[34,51,18,7],[66,52,17,7],[50,49,15,6],[8,57,11,5],[92,57,11,5]],
};
function cloud(ox,oy,s,variant,seed,shapeName){
  const fx=uid();
  const lc = /^#/.test(variant||'') ? variant : variant==='dark' ? '#c4cdda' : variant==='grey' ? '#e8eef5' : '#ffffff';   /* (lab: a hex lights the cloud that colour -- the overcast's shade from the data) */   // lighting-colour tints the mass
  const ell = (SHAPES[shapeName||CLOUD_SHAPE]||SHAPES.classic).map(([cx,cy,rx,ry])=>`<ellipse cx="${cx}" cy="${cy}" rx="${rx}" ry="${ry}"/>`).join('');
  // positioning lives on an OUTER wrapper (attribute transform); the bob animation
  // lives on an INNER group — a CSS `transform` replaces any inline transform
  // ATTRIBUTE on the same element, so mixing them there would strip the position.
  return `<g transform="translate(${ox},${oy}) scale(${s})">
    <defs>
      <filter id="${fx}" x="-45%" y="-55%" width="190%" height="215%" color-interpolation-filters="sRGB">
        <feGaussianBlur in="SourceAlpha" stdDeviation="3.4" result="blob"/>
        <feTurbulence type="fractalNoise" baseFrequency="0.03 0.043" numOctaves="4" seed="${seed||8}" result="nz"/>
        <feDisplacementMap in="blob" in2="nz" scale="19" xChannelSelector="R" yChannelSelector="G" result="shape"/>
        <feDiffuseLighting in="nz" surfaceScale="3.2" diffuseConstant="1.15" lighting-color="${lc}" result="lit">
          <feDistantLight azimuth="235" elevation="60"/>
        </feDiffuseLighting>
        <feComposite in="lit" in2="shape" operator="in" result="cloud"/>
        <feGaussianBlur in="cloud" stdDeviation="0.4"/>
      </filter>
    </defs>
    <g class="an-cloud"><g filter="url(#${fx})">${ell}</g></g>
  </g>`;
}
function _cloudAt(cx,cy,s,seed){ return cloud(cx-50*s, cy-54*s, s, 'white', seed, 'puff'); }
const _PARTLY = {
  few: [[30,44,0.34,5],[62,34,0.27,12],[50,62,0.30,7]],
  sct: [[22,42,0.32,5],[50,30,0.26,12],[74,46,0.31,7],[36,62,0.28,3],[66,62,0.25,9]],
  bkn: [[15,38,0.30,5],[31,25,0.25,12],[49,41,0.32,7],[65,27,0.27,3],[83,37,0.26,4],
        [23,54,0.27,9],[41,60,0.30,2],[58,50,0.28,6],[76,57,0.27,8],[90,48,0.23,13],
        [33,70,0.26,11],[62,67,0.29,1]],
};
function partly(level){
  const key = level==='few' ? 'few' : level==='bkn' ? 'bkn' : 'sct';
  return _PARTLY[key].map(([x,y,s,seed])=>_cloudAt(x,y,s,seed)).join('');
}
function overcastDeck(){ return cloud(0,-9,1.0,'grey',8,'deck'); }
function fogBars(){
  const f=uid();
  const rows=[[44,1.6,.3],[52,2.4,.48],[60,2.8,.58],[68,2.9,.58],[76,2.5,.5],[84,2.0,.4],[90,1.6,.28]];
  let bands='';
  rows.forEach(([cy,ry,op])=>{ bands+=`<ellipse cx="${(50+_rnd(-5,7)).toFixed(0)}" cy="${cy}" rx="${_rnd(41,47).toFixed(0)}" ry="${ry}" fill="rgba(236,242,250,${op})"/>`; });
  return `<defs>
      <filter id="${f}" x="-25%" y="-35%" width="150%" height="170%">
        <feTurbulence type="fractalNoise" baseFrequency="0.045 0.1" numOctaves="3" seed="21" result="t"/>
        <feDisplacementMap in="SourceGraphic" in2="t" scale="10" xChannelSelector="R" yChannelSelector="G" result="d"/>
        <feGaussianBlur in="d" stdDeviation="2.1"/>
      </filter>
    </defs>
    <g class="an-fog" filter="url(#${f})">${bands}</g>`;
}
