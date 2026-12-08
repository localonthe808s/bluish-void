"""MONTHLY NIGHT SKIES (2026-11-24, user: "we dont need a truly accurate real star sky, lets update weekly or monthly"; "bake or cache
these new animations so they trigger fastly on launch"). The sky repeats every year, so 12 images baked ONCE: the 15th of each month,
9 PM New York time, facing west through the lab's own camera (uPit 0.7, tilt 0.03, aspect 684:270) with the shader's exact tone mapping
(stars: soft limiting magnitude; Milky Way in gamma space; airmass extinction). Source: NASA/Goddard SVS 4851 Deep Star Maps 2020 (public
domain; Gaia DR2 + Hipparcos/Tycho-2). Out: _cloudlab/sky/m01..m12.webp, 1368 x 540 (rendered 2x and downsampled: smooth stars)."""
import numpy as np, os
from PIL import Image
D='/private/tmp/claude-501/-Users-vvvaa/2df7211b-9d60-4c0b-ab35-6afac985114b/scratchpad/svs_dl/'; O='/Users/vvvaa/bluish-void/_cloudlab/sky/'
S=np.load(D+'starmap_2020_8k.npy'); M=np.load(D+'milkyway_2020_8k.npy'); H,W=S.shape[:2]
SL=S.mean(-1); r,b=S[...,0],S[...,2]; SC=np.clip(0.5+1.6*(b-r)/(r+b+1e-6),0,1); MG=np.clip(M,0,1)**(1/2.2)
def ss(e0,e1,x): t=np.clip((x-e0)/(e1-e0),0,1); return t*t*(3-2*t)
OW,OH,K=1368,540,2; w,h=OW*K,OH*K
uv_x=(np.arange(w)+0.5)/w; uv_y=1-(np.arange(h)+0.5)/h; X,Y=np.meshgrid(uv_x,uv_y)
asp=684/270; tH=0.7; tV=tH/asp; e0=0.03+np.arctan(tV)
dc=np.dstack([(X-0.5)*2*tH,(Y-0.5)*2*tV,np.ones_like(X)]); dc/=np.linalg.norm(dc,axis=-1,keepdims=True)
ce,se=np.cos(e0),np.sin(e0); rd=np.dstack([dc[...,0], dc[...,1]*ce+dc[...,2]*se, -dc[...,1]*se+dc[...,2]*ce])
ML=[31,28,31,30,31,30,31,31,30,31,30,31]
for m in range(12):
    doy=sum(ML[:m])+15; tz=-4 if 70<=doy<=308 else -5; jd=2461041.5+(doy-1)+(21-tz)/24
    th=np.radians((280.46061837+360.98564736629*(jd-2451545)-74.0)%360); ph=np.radians(40.7); sp,cp,st,ct=np.sin(ph),np.cos(ph),np.sin(th),np.cos(th)
    N=np.array([-sp*ct,-sp*st,cp]); Z=np.array([cp*ct,cp*st,sp]); Wv=np.array([st,-ct,0.0])
    e=rd[...,0:1]*N+rd[...,1:2]*Z+rd[...,2:3]*Wv
    u=np.mod(0.5-np.arctan2(e[...,1],e[...,0])/(2*np.pi),1.0); v=0.5-np.arcsin(np.clip(e[...,2],-1,1))/np.pi
    xi=np.clip((u*W).astype(int),0,W-1); yi=np.clip((v*H).astype(int),0,H-1)
    sl=SL[yi,xi]; vis=ss(0.03,0.09,sl)*sl*3; sc=SC[yi,xi][...,None]
    star=((1-sc)*np.array([1,.72,.5])+sc*np.array([.68,.8,1]))*(vis**0.55)[...,None]*1.25
    mw=MG[yi,xi]; ml=mw.mean(-1,keepdims=True); mwc=ss(0.07,0.42,ml)*(0.5*ml+0.5*mw)/np.maximum(ml,0.01)*np.array([.86,.93,1.06])*0.3
    y=np.maximum(rd[...,1],0); Xa=1/(y+0.025*np.exp(-11*y)); ext=np.exp(-0.28*(np.minimum(Xa,12)-1))[...,None]
    out=np.clip((star+mwc)*ext,0,1)*(rd[...,1:2]>0)
    im=Image.fromarray((out*255+0.5).astype(np.uint8)).resize((OW,OH),Image.LANCZOS)
    im.save(O+'m%02d.webp'%(m+1),lossless=True,quality=100,method=6)   # lossless since 2026-12-07: lossy blocked in the dark; print(m+1, os.path.getsize(O+'m%02d.webp'%(m+1))//1024,'KB')
