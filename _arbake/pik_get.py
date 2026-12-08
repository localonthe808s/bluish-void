"""PIKART v1.1 lagrangian (Braun/Vallejo-Bernal, CC BY-NC 4.0): per year, the AR centroids (6-hourly, every track) and the daily footprints
at 2 degrees, read by OPeNDAP binary (.dods) subsetting -- not the 170 MB files."""
import sys, os, time, struct, urllib.request, urllib.parse, numpy as np
UA = {'User-Agent': 'bluishvoid.com sky rivers (research, non-commercial)'}
B = 'https://ar.pik-potsdam.de/thredds/dodsC/lagrangian_era5_v1.1/PIKART_V1.1_lagrangian_ERA5_0p5deg_6hr_%d.nc'
def dods(u):
    for k in range(4):
        try: b = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=600).read(); break
        except Exception as e:
            if k == 3: raise
            time.sleep(30 * (k + 1))
    i = b.find(b'\nData:\n') + 7; return b[:i].decode('latin1'), b[i:]
def arr(body, dt, n):
    cnt = struct.unpack('>I', body[:4])[0]; assert cnt == n, (cnt, n)
    if dt == 'f4': return np.frombuffer(body[8:8 + 4 * n], '>f4'), 8 + 4 * n
    return np.frombuffer(body[8:8 + 4 * n], '>u4'), 8 + 4 * n
def year(y):
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'pik', '%d.npz' % y)
    if os.path.exists(out): return
    hd, body = dods((B % y) + '.dods?centroid')
    import re; sh = [int(x) for x in re.findall(r'centroid\[time = (\d+)\]\[trackid = (\d+)\]\[coordinate = (\d+)\]', hd)[0]]
    c, _ = arr(body, 'f4', sh[0] * sh[1] * sh[2]); c = c.reshape(sh)
    hd2, body2 = dods((B % y) + '.dods?' + urllib.parse.quote('footprints[0:4:%d][0:4:360][0:4:719]' % (sh[0] - 1), safe=':'))
    sh2 = [int(x) for x in re.findall(r'footprints\[time = (\d+)\]\[latitude = (\d+)\]\[longitude = (\d+)\]', hd2)[0]]
    f, _ = arr(body2, 'u4', sh2[0] * sh2[1] * sh2[2]); f = f.reshape(sh2)
    np.savez_compressed(out, centroid=c.astype(np.float32), freq=(f > 0).sum(0).astype(np.uint16), ndays=np.int32(sh2[0]))
    print(y, 'tracks', sh[1], 'steps', sh[0], 'footprint days', sh2[0], flush=True)
if __name__ == '__main__':
    for y in [int(a) for a in sys.argv[1:]]: year(y)
