"""Расстановка предметов на сцене hidden-object.
Использование: python place_items.py scene.jpg sprites_dir out_dir [--per-cat 25] [--seed 7]
Выход: scene_with_items.jpg (как видит игрок), debug_overlay.jpg (с отметками), items.json (координаты 0..1)
"""
import sys, json, argparse, numpy as np, cv2
from PIL import Image

ap = argparse.ArgumentParser()
ap.add_argument("scene"); ap.add_argument("sprites"); ap.add_argument("out")
ap.add_argument("--per-cat", type=int, default=25)
ap.add_argument("--total", type=int, default=0, help="общее число предметов (делится между видами поровну)")
ap.add_argument("--seed", type=int, default=7)
ap.add_argument("--size", type=float, default=0.016, help="длинная сторона спрайта, доля ширины сцены")
ap.add_argument("--tint", type=float, default=0.22, help="сила подмешивания цвета окружения 0..1")
a = ap.parse_args()

CATS = ["coin", "lantern", "scales", "key", "scroll", "parrot", "watch", "chest"]
rng = np.random.default_rng(a.seed)
scene = np.asarray(Image.open(a.scene).convert("RGB")).copy()
H, W = scene.shape[:2]
lab = cv2.cvtColor(scene, cv2.COLOR_RGB2LAB).astype(np.float32)

# --- карта «шума»: плотность линий и цветовой дисперсии ---
g = cv2.cvtColor(scene, cv2.COLOR_RGB2GRAY).astype(np.float32)
edge = np.hypot(cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1))
edge = cv2.GaussianBlur(edge, (0, 0), 22)
mean = cv2.GaussianBlur(lab, (0, 0), 22)
var = cv2.GaussianBlur((lab - mean) ** 2, (0, 0), 22).sum(axis=2)
clutter = edge / (edge.max() + 1e-6) * 0.6 + var / (var.max() + 1e-6) * 0.4
lo, hi = np.percentile(clutter, [20, 95])
clutter = np.clip((clutter - lo) / (hi - lo), 0, 1)

# цвет «окружения» в радиусе ~35px
ring = cv2.GaussianBlur(scene.astype(np.float32), (0, 0), 35)
ring_lab = cv2.GaussianBlur(lab, (0, 0), 35)

# вода/небо исключаем: бирюзовый оттенок и мало деталей
hsv = cv2.cvtColor(scene, cv2.COLOR_RGB2HSV).astype(np.float32)
hue, sat = hsv[..., 0] * 2, hsv[..., 1] / 255
water = ((hue > 160) & (hue < 215) & (sat > 0.35))
water = cv2.GaussianBlur(water.astype(np.float32), (0, 0), 6) > 0.55
base_w = clutter ** 1.6
base_w[water] *= 0.03
m = 60
base_w[:m] = 0; base_w[-m:] = 0; base_w[:, :m] = 0; base_w[:, -m:] = 0

# --- спрайты ---
sprites = {}
for c in CATS:
    im = Image.open(f"{a.sprites}/{c}.png").convert("RGBA")
    s = a.size * W / max(im.size)
    im = im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), Image.LANCZOS)
    arr = np.asarray(im).astype(np.float32)
    al = arr[..., 3] > 128
    mean_rgb = arr[..., :3][al].mean(axis=0)
    mean_lab = cv2.cvtColor(mean_rgb.reshape(1, 1, 3).astype(np.uint8), cv2.COLOR_RGB2LAB).reshape(3).astype(np.float32)
    sprites[c] = (im, mean_lab)

MIN_D = 0.03 * W      # минимальная дистанция между любыми предметами
placed, items = [], []
taken = np.zeros((H, W), np.uint8)
yy, xx = np.mgrid[0:H, 0:W]

def sample(cat):
    sprite, mlab = sprites[cat]
    # похожесть цвета: чем ближе окружение к цвету предмета, тем лучше он прячется
    d = np.linalg.norm(ring_lab[..., 1:] - mlab[1:], axis=2)  # только a,b (оттенок)
    sim = np.exp(-(d / 28) ** 2)
    p = base_w * (0.25 + sim)
    p[taken > 0] = 0
    p = p.ravel()
    if p.sum() <= 0: return None
    idx = rng.choice(p.size, p=p / p.sum())
    return divmod(idx, W)

def paste(cat, cy, cx):
    sprite, _ = sprites[cat]
    ang = float(rng.uniform(-28, 28)); sc = float(rng.uniform(0.85, 1.15)); flip = bool(rng.random() < 0.5)
    im = sprite.rotate(ang, expand=True, resample=Image.BICUBIC)
    if flip: im = im.transpose(Image.FLIP_LEFT_RIGHT)
    im = im.resize((max(1, round(im.width * sc)), max(1, round(im.height * sc))), Image.LANCZOS)
    arr = np.asarray(im).astype(np.float32)
    h, w = arr.shape[:2]
    y0, x0 = cy - h // 2, cx - w // 2
    if y0 < 0 or x0 < 0 or y0 + h > H or x0 + w > W: return None
    al = arr[..., 3:4] / 255
    local = ring[cy, cx]
    rgb = arr[..., :3] * (1 - a.tint) + local * a.tint           # подмешиваем цвет окружения
    lum_local = local.mean(); lum_s = arr[..., :3][arr[..., 3] > 128].mean()
    rgb = rgb + (lum_local - lum_s) * 0.15                        # чуть подгоняем яркость
    roi = scene[y0:y0 + h, x0:x0 + w].astype(np.float32)
    scene[y0:y0 + h, x0:x0 + w] = np.clip(roi * (1 - al) + np.clip(rgb, 0, 255) * al, 0, 255).astype(np.uint8)
    return (x0, y0, w, h)

order = sorted(CATS, key=lambda c: c in ("coin", "lantern", "parrot"))  # сначала «капризные» по цвету не нужны — просто порядок
n_id = 0
for ci, cat in enumerate(CATS):
    target = (a.total // len(CATS) + (1 if ci < a.total % len(CATS) else 0)) if a.total else a.per_cat
    cnt = 0; tries = 0
    while cnt < target and tries < target * 40 + 40:
        tries += 1
        pos = sample(cat)
        if pos is None: break
        cy, cx = pos
        box = paste(cat, cy, cx)
        if box is None:
            continue
        x0, y0, w, h = box
        cv2.circle(taken, (cx, cy), int(MIN_D), 1, -1)
        n_id += 1; cnt += 1
        items.append({"id": n_id, "category": cat, "x": round((x0 + w / 2) / W, 5), "y": round((y0 + h / 2) / H, 5),
                      "w": round(w / W, 5), "h": round(h / H, 5)})
    print(f"{cat}: {cnt}")

import os; os.makedirs(a.out, exist_ok=True)
Image.fromarray(scene).save(f"{a.out}/scene_with_items.jpg", quality=92)
json.dump({"scene_size": [W, H], "items": items}, open(f"{a.out}/items.json", "w"), ensure_ascii=False, indent=1)
dbg = scene.copy()
col = {"coin": (255, 220, 0), "lantern": (255, 0, 0), "scales": (0, 120, 255), "key": (255, 255, 255),
       "scroll": (255, 0, 255), "parrot": (0, 255, 0), "watch": (0, 255, 255), "chest": (255, 128, 0)}
for it in items:
    cx, cy = int(it["x"] * W), int(it["y"] * H); r = int(max(it["w"] * W, it["h"] * H) / 2) + 10
    cv2.circle(dbg, (cx, cy), r, col[it["category"]], 3)
Image.fromarray(dbg).save(f"{a.out}/debug_overlay.jpg", quality=88)
print("всего:", len(items))
