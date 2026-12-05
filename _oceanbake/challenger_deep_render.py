#!/usr/bin/env python3
"""CHALLENGER DEEP UP CLOSE (2026-12-04): the picture in the Mariana Trench card -> cdn ocean/challenger_deep_v1.webp.
NOAA NCEI's multibeam bathymetry mosaic (ships' sonar, 3 arc-seconds ~ 300 ft, public domain) over 141.95-142.95 E, 11.12-11.58 N
(68 x 32 miles). A 5 x 5 median takes out single bad pings; drawn twice the grid's size: a depth tint (pale 20,700 ft -> near black
35,900 ft) under a three-light hillshade (heights x 2.2), a faint contour every 500 m and a white line at 10,800 m (35,400 ft), which
closes round the three pools. In this grid the pools bottom out at 10,927 m (west), 10,918 m (middle) and 10,921 m (east).
Run: python3 _oceanbake/challenger_deep_render.py OUT.webp ; rclone copyto OUT.webp r2:bluishvoid-bg/ocean/challenger_deep_v1.webp --s3-no-check-bucket
"""
import io, math, sys, urllib.request
import numpy as np, cv2
from PIL import Image
from scipy import ndimage as ndi
W, S, E, N = 141.95, 11.12, 142.95, 11.58; res = 1 / 1200; w = round((E - W) / res); h = round((N - S) / res)
u = 'https://gis.ngdc.noaa.gov/arcgis/rest/services/multibeam_mosaic/ImageServer/exportImage?bbox=%f,%f,%f,%f&bboxSR=4326&imageSR=4326&size=%d,%d&format=tiff&pixelType=F32&interpolation=RSP_BilinearInterpolation&f=image' % (W, S, E, N, w, h)
a = np.array(Image.open(io.BytesIO(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'bluishvoid-bake/1.0 (ocean)'}), timeout=180).read()))).astype(np.float32)
a[(a >= 0) | (a < -11500)] = np.nan; fin = np.isfinite(a); m = ndi.median_filter(np.where(fin, a, np.nanmedian(a)), size=5)
z = ndi.gaussian_filter(cv2.resize(m, (w * 2, h * 2), interpolation=cv2.INTER_CUBIC), 1.2)
gy, gx = np.gradient(z, 110574 / 2400, 111320 * math.cos(math.radians(11.35)) / 2400); ex = 2.2
def hs(az, alt):
    az = math.radians(az); alt = math.radians(alt); sl = np.arctan(ex * np.hypot(gx, gy)); asp = np.arctan2(gy, -gx)
    return np.clip(math.sin(alt) * np.cos(sl) + math.cos(alt) * np.sin(sl) * np.cos(az - math.pi / 2 - asp), 0, 1)
H = 0.6 * hs(315, 45) + 0.2 * hs(15, 45) + 0.2 * hs(255, 45)
t = np.clip((-z - 6300) / (10950 - 6300), 0, 1); stops = [(0, (120, 164, 196)), (0.3, (62, 112, 160)), (0.6, (28, 66, 118)), (0.85, (12, 32, 74)), (1, (4, 10, 30))]
im = np.clip(np.stack([np.interp(t, [s[0] for s in stops], [s[1][c] for s in stops]) for c in range(3)], -1) * (0.35 + 0.95 * H)[..., None], 0, 255)
for lev, col, al in [(L, (235, 245, 255), .22) for L in range(-10500, -6000, 500)] + [(-10800, (255, 255, 255), .85)]:
    cs, _ = cv2.findContours((z < lev).astype(np.uint8), cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE); ov = np.zeros(z.shape, np.uint8); cv2.drawContours(ov, cs, -1, 255, 1, cv2.LINE_AA)
    k = (ov / 255.0 * al)[..., None]; im = im * (1 - k) + np.array(col) * k
Image.fromarray(im.astype(np.uint8)).save(sys.argv[1], 'WEBP', quality=86, method=6)
