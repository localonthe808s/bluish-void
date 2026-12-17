#!/usr/bin/env python3
"""THE MILKY WAY BAND, BAKED LIGHT (2026-12-17; user: "use the hd one for the hero too but they should both be properly baked and handled so its light").

Source: ESO/S. Brunier, the Milky Way panorama eso0932a (CC BY 4.0), the 6000 x 3000 "large" release:
    https://cdn.eso.org/images/large/eso0932a.jpg
The band the hero and golden hour draw is rows 1035..1965 of it, the full 360 degrees (the old 1800 x 279 milkyway.webp was exactly this crop).

ONE TRICK: the band is baked onto black, with no alpha channel. The page draws it with mix-blend-mode:screen, so black is see-through and the light adds to
the sky behind it, which is what starlight does. The old RGBA file paid for a noisy alpha plane on top of noisy color (1.5 MB at 3600 px); premultiplied onto
black the faint sky is near zero and compresses to almost nothing (~350 KB at 3600 px).

Brightness to opacity is the old file's measured rule (alpha = 1.75 x (luma - 11), color = photo + 18), so the look is unchanged. The one bright star that sat
clipped on the hero's bottom edge under the Sun dial (user 2026-12-16) is painted out with the sky beside it.

    python3 _cloudlab/milkyway_bake.py <path to eso0932a.jpg>
writes, at the repo root:
    milkyway_hd.webp     3600 x 558   desktop
    milkyway_hd_m.webp   2400 x 372   phones (screens 768 px wide or less)
"""
import os, sys
import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
src = Image.open(sys.argv[1]).convert('RGB')
assert src.size == (6000, 3000), src.size
band = src.crop((0, 1035, 6000, 1965))

for W, name, q in ((3600, 'milkyway_hd.webp', 80), (2400, 'milkyway_hd_m.webp', 80)):
    H = round(930 * W / 6000)
    E = np.asarray(band.resize((W, H), Image.LANCZOS)).astype(float)
    L = E.mean(-1)
    A = np.clip(1.75 * (L - 11), 0, 255)[..., None] / 255
    P = np.clip(E + 18, 0, 255) * A                       # premultiplied onto black
    # the clipped star: at 1800 px it was pixel (833, 222), radius ~7; find its peak nearby and paint the disc over with sky from just down-left
    k = W / 1800; cx, cy = round(833 * k), round(222 * k)
    sub = L[cy - 30:cy + 31, cx - 30:cx + 31]; yy, xx = np.unravel_index(sub.argmax(), sub.shape); cx, cy = cx - 30 + xx, cy - 30 + yy
    R = round(7 * k); dx, dy = round(-14 * k), round(10 * k); n = 2 * R + 7; y0, x0 = cy - R - 3, cx - R - 3
    yy, xx = np.mgrid[-R - 3:R + 4, -R - 3:R + 4]; w = np.clip((R + 3 - np.hypot(xx, yy)) / 3, 0, 1)[..., None]
    P[y0:y0 + n, x0:x0 + n] = P[y0 + dy:y0 + dy + n, x0 + dx:x0 + dx + n] * w + P[y0:y0 + n, x0:x0 + n] * (1 - w)
    out = os.path.join(ROOT, name)
    Image.fromarray(np.clip(P, 0, 255).astype(np.uint8)).save(out, quality=q, method=6)
    print(name, W, H, os.path.getsize(out) // 1024, 'KB')
