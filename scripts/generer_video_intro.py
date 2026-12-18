"""Génère la vidéo d'introduction du dashboard (animation originale, libre de droits).

Contours réels des 8 départements (IGN) qui se dessinent, puis lumières DÉCORATIVES :
elles ne représentent pas des bornes réelles. Nécessite ffmpeg.

    python scripts/generer_video_intro.py data/geo/idf_departements.geojson observatoire/static/observatoire/video/intro-recharge-idf.mp4
"""
import json, math, random, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
W, H, FPS, DUREE = 1280, 720, 30, 10
geo = json.load(open(sys.argv[1]))
out = sys.argv[2]
random.seed(7); np.random.seed(7)
rings = []
for f in geo["features"]:
    g = f["geometry"]
    polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
    for p in polys: rings.append((f["properties"]["code"], p[0]))
allpts = np.array([pt[:2] for _, r in rings for pt in r])
lon0, lat0 = allpts.mean(0)
k = math.cos(math.radians(lat0))
xs = (allpts[:, 0] - lon0) * k; ys = allpts[:, 1] - lat0
scale = min(W * 0.62 / (xs.max() - xs.min()), H * 0.8 / (ys.max() - ys.min()))
cx, cy = W * 0.62, H * 0.5   # carte à droite, texte à gauche (gabarit)
def proj(lon, lat, z=1.0):
    x = (lon - lon0) * k * scale * z; y = -(lat - lat0) * scale * z
    return cx + x, cy + y
# points décoratifs à l'intérieur des contours (rejection sampling)
from matplotlib.path import Path as MPath
paths = [MPath(np.array(r)[:, :2]) for _, r in rings]
paris = [p for (c, _), p in zip(rings, paths) if c in ("75", "92", "93", "94")]
pts = []
while len(pts) < 520:
    if random.random() < 0.55:
        lon = lon0 + np.random.normal(-0.05, 0.13); lat = lat0 + np.random.normal(0.06, 0.08)
    else:
        lon = random.uniform(allpts[:, 0].min(), allpts[:, 0].max()); lat = random.uniform(allpts[:, 1].min(), allpts[:, 1].max())
    if any(p.contains_point((lon, lat)) for p in paths):
        pts.append((lon, lat, random.uniform(1.2, 6.5), random.uniform(0, 2 * math.pi)))
centre = (2.3488, 48.8534)
arcs = [(random.choice(pts)[:2], random.uniform(1.0, 9.0)) for _ in range(60)]
N = FPS * DUREE
bg = Image.new("RGB", (W, H))
g = np.zeros((H, W, 3), np.float32)
yy, xx = np.mgrid[0:H, 0:W]
d = np.sqrt(((xx - W * 0.65) / W) ** 2 + ((yy - H * 0.45) / H) ** 2)
base = np.stack([8 + 18 * np.exp(-d * 3), 14 + 34 * np.exp(-d * 3), 28 + 40 * np.exp(-d * 3)], -1)
bg = Image.fromarray(base.clip(0, 255).astype(np.uint8))
gd = ImageDraw.Draw(bg)
for x in range(0, W, 40): gd.line([(x, 0), (x, H)], fill=(20, 34, 52))
for y in range(0, H, 40): gd.line([(0, y), (W, y)], fill=(20, 34, 52))
proc = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                         "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", "27", "-pix_fmt", "yuv420p",
                         "-movflags", "+faststart", out], stdin=subprocess.PIPE)
def ease(t): return 0.5 - 0.5 * math.cos(math.pi * min(max(t, 0), 1))
for n in range(N):
    t = n / FPS
    z = 1.0 + 0.06 * ease(t / DUREE)
    glow = Image.new("RGB", (W, H)); gdraw = ImageDraw.Draw(glow)
    sharp = Image.new("RGBA", (W, H), (0, 0, 0, 0)); sdraw = ImageDraw.Draw(sharp)
    # 1. contours qui se dessinent (0 → 3,5 s)
    rev = ease(t / 3.5)
    for code, r in rings:
        coords = [proj(p[0], p[1], z) for p in r]
        m = max(2, int(len(coords) * rev))
        col = (110, 231, 249) if code == "75" else (56, 189, 248)
        gdraw.line(coords[:m], fill=col, width=5); sdraw.line(coords[:m], fill=col + (235,), width=2)
    # 2. arcs d'énergie depuis Paris (après 2 s)
    px, py = proj(*centre, z)
    for (lon, lat), start in arcs:
        u = (t - start) / 1.4
        if 0 < u < 1:
            qx, qy = proj(lon, lat, z)
            mx, my = (px + qx) / 2, (py + qy) / 2 - 60
            for s in np.linspace(max(0, u - 0.25), u, 8):
                bx = (1 - s) ** 2 * px + 2 * (1 - s) * s * mx + s ** 2 * qx
                by = (1 - s) ** 2 * py + 2 * (1 - s) * s * my + s ** 2 * qy
                gdraw.ellipse([bx - 3, by - 3, bx + 3, by + 3], fill=(190, 242, 100))
    # 3. lumières qui s'allument (1,5 → 8 s) et scintillent
    for lon, lat, t0, ph in pts:
        if t > t0:
            a = min(1, (t - t0) / 0.6) * (0.65 + 0.35 * math.sin(t * 3 + ph))
            x, y = proj(lon, lat, z)
            c = (int(190 * a), int(242 * a), int(100 * a))
            gdraw.ellipse([x - 4, y - 4, x + 4, y + 4], fill=c)
            sdraw.ellipse([x - 1.3, y - 1.3, x + 1.3, y + 1.3], fill=(235, 255, 200, int(255 * a)))
    gl = glow.filter(ImageFilter.GaussianBlur(7))
    frame = Image.fromarray(np.minimum(np.asarray(bg, np.int16) + np.asarray(gl, np.int16) * 1.4, 255).astype(np.uint8))
    frame.paste(sharp, (0, 0), sharp)
    # fondu d'entrée / sortie pour une boucle douce
    f = min(1, t / 0.8, (DUREE - t) / 0.8)
    arr = (np.asarray(frame, np.float32) * f + np.asarray(bg, np.float32) * (1 - f)) if f < 1 else np.asarray(frame)
    proc.stdin.write(np.asarray(arr, np.uint8).tobytes())
    if n == int(FPS * 8.5): Image.fromarray(np.asarray(arr, np.uint8)).save(out.replace(".mp4", "-poster.jpg"), quality=86)
proc.stdin.close(); proc.wait()
