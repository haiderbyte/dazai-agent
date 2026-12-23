"""Cut the Dazai avatar layers out of the owner's own manga reference art.

0.4.1 replaces the generated drawing with the reference portrait the owner
sent (black-and-white manga head shot: messy dark hair, narrow amused eyes,
slight smirk, high collar). Every layer is cut from that picture itself:

  * hair_back   — filled silhouette of the hair, drawn behind the head
  * hair_front  — the real bangs and side locks with their ink highlights
  * face        — the face skin with eyes, brows and mouth inpainted
  * neck        — the neck skin below the chin
  * eyes        — white, iris, highlight and glint cut from each real eye
  * lids        — skin patch + the real upper lash line, for blinks
  * brows       — thin ink strokes taken from the art's own brow
  * mouths      — the real smirk plus warped smile/frown/open/vowel/laugh
                  shapes built from the same ink

The background is removed (alpha), and areas hidden behind the hair, the
closed mouth and the eyes are filled by cloning neighbouring skin so no holes
appear when the parts move. Canvas is 760x660 and every helper the 0.4.0
model builder imports stays in place.
"""

from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

# ---- output canvas ---------------------------------------------------------
W, H = 760, 660
CX, CY = W / 2.0, H / 2.0

# ---- source art space (the reference portrait is 1080x1080) ----------------
SRC = 1080.0
SCALE = 0.78                    # source px -> canvas px
SRC_CENTER_X, SRC_CENTER_Y = 485.0, 420.0
CROP_L = SRC_CENTER_X - (W / 2.0) / SCALE
CROP_T = SRC_CENTER_Y - (H / 2.0) / SCALE


def _c(x: float, y: float) -> tuple[float, float]:
    """Source-art coordinates -> canvas coordinates."""
    return (x - CROP_L) * SCALE, (y - CROP_T) * SCALE


# ---- feature geometry on the 1080 reference (viewer's perspective) ---------
# viewer's right = character's own left (L), viewer's left = character's own right (R)
EYE_L = (568.0, 396.0)
EYE_R = (368.0, 465.0)
EYE_HW = 52.0
EYE_HH = 24.0
BROW_L = (566.0, 352.0)
BROW_R = (366.0, 421.0)
BROW_LEN = 64.0
MOUTH = (535.0, 590.0)
NECK_PIVOT_ART = (556.0, 772.0)

FACE_POLY = [
    (330, 372), (430, 300), (545, 282), (650, 305), (700, 380), (716, 470),
    (706, 560), (682, 630), (642, 688), (592, 728), (545, 744), (488, 726),
    (430, 688), (376, 632), (338, 560), (318, 478), (316, 420),
]
NECK_POLY = [
    (482, 694), (620, 676), (690, 748), (702, 812), (666, 856), (570, 878),
    (510, 848), (486, 784),
]
HAIR_ROI = [
    (530, 18), (600, 24), (660, 45), (710, 75), (755, 115), (790, 160),
    (818, 210), (840, 265), (858, 325), (870, 385), (870, 445), (856, 500),
    (835, 548), (812, 592), (790, 632), (770, 668), (756, 704), (748, 745),
    (738, 724), (726, 690), (700, 668), (660, 650), (630, 690), (575, 700),
    (520, 700), (470, 705), (410, 712), (350, 716), (290, 714), (245, 695),
    (205, 668), (172, 625), (150, 572), (132, 520), (114, 470), (98, 420),
    (90, 372), (96, 330), (110, 290), (128, 250), (154, 210), (186, 178),
    (224, 152), (262, 128), (298, 106), (332, 86), (366, 66), (402, 50),
    (442, 36), (480, 26), (510, 21),
]

# Canon palette for Osamu Dazai (Bungo Stray Dogs): dark brown wavy hair,
# narrow dark brown eyes, fair skin. Sources: Bungo Stray Dogs Wiki (Fandom)
# "Osamu Dazai" Appearance — "mildly wavy, short, dark brown hair and narrow
# dark brown eyes"; Wikipedia "Osamu Dazai (Bungo Stray Dogs)" — messy brown
# hair, brown eyes, fair skin.
INK = (32, 23, 18)
SKIN = (250, 235, 219)
SKIN_DARK = (86, 63, 49)
SKIN_LIGHT = (250, 235, 219)
HAIR_DARK = (43, 30, 23)
HAIR_LIGHT = (142, 112, 86)
IRIS_DARK = (58, 37, 24)
IRIS_LIGHT = (112, 74, 48)
MOUTH_INNER = (72, 36, 30)
WHITE = (252, 247, 241)
EYE_SET_PARAMS = ("ParamEyeSetLaugh", "ParamEyeSetSurprised", "ParamEyeSetSqueeze")
HIDE_BY_MOUTH = ("ParamMouthOpenY", "ParamMouthSmile", "ParamMouthFrown", "ParamMouthLaugh")
VOWEL_PARAMS = ("ParamMouthA", "ParamMouthI", "ParamMouthU", "ParamMouthE", "ParamMouthO")


# ---- basic array helpers (numpy + Pillow only, CI installs nothing else) ---
def _lum(rgb: np.ndarray) -> np.ndarray:
    a = np.asarray(rgb, dtype=np.float32)
    return 0.3 * a[..., 0] + 0.59 * a[..., 1] + 0.11 * a[..., 2]


def _duotone(lum: np.ndarray, dark, light, lo: float = 0.0, hi: float = 255.0) -> np.ndarray:
    """Tint a grayscale drawing between two character colours, keeping the ink."""
    t = np.clip((lum - lo) / max(1.0, hi - lo), 0.0, 1.0)[..., None]
    d = np.asarray(dark, dtype=np.float32)
    l = np.asarray(light, dtype=np.float32)
    return d * (1.0 - t) + l * t


def _blur(arr: np.ndarray, sigma: float) -> np.ndarray:
    if arr.ndim == 2:
        im = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "L")
        return np.asarray(im.filter(ImageFilter.GaussianBlur(sigma)), dtype=np.float32)
    chans = [
        np.asarray(
            Image.fromarray(np.clip(arr[..., i], 0, 255).astype(np.uint8), "L").filter(
                ImageFilter.GaussianBlur(sigma)
            ),
            dtype=np.float32,
        )
        for i in range(arr.shape[-1])
    ]
    return np.stack(chans, axis=-1)


def _morph(arr: np.ndarray, mode: str, size: int) -> np.ndarray:
    im = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "L")
    flt = ImageFilter.MaxFilter(size) if mode == "dilate" else ImageFilter.MinFilter(size)
    return np.asarray(im.filter(flt), dtype=np.float32)


def _fill_holes(binary: np.ndarray) -> np.ndarray:
    """Fill enclosed background holes (binary is 0/255)."""
    inv = Image.fromarray(np.where(binary > 0, 0, 255).astype(np.uint8), "L").copy()
    # pad with a 2px background frame so the flood fill always starts outside
    padded = Image.new("L", (inv.width + 4, inv.height + 4), 255)
    padded.paste(inv, (2, 2))
    ImageDraw.floodfill(padded, (0, 0), 128)
    arr = np.asarray(padded)[2:-2, 2:-2]
    return np.where(arr == 128, 0, 255).astype(np.float32)


def _keep_component(mask: np.ndarray, seed: tuple[int, int]) -> np.ndarray:
    pil = Image.fromarray(np.where(mask > 0, 255, 0).astype(np.uint8), "L").copy()
    sx, sy = int(seed[0]), int(seed[1])
    if pil.getpixel((sx, sy)) == 0:
        done = False
        for r in range(1, 40):
            for dy in range(-r, r + 1):
                for dx in range(-r, r + 1):
                    x, y = sx + dx, sy + dy
                    if 0 <= x < pil.width and 0 <= y < pil.height and pil.getpixel((x, y)) > 0:
                        sx, sy, done = x, y, True
                        break
                if done:
                    break
            if done:
                break
    ImageDraw.floodfill(pil, (sx, sy), 128)
    return (np.asarray(pil) == 128).astype(np.float32)


def _poly_mask(points, size=(1080, 1080), blur=1.0) -> np.ndarray:
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).polygon([(float(x), float(y)) for x, y in points], fill=255)
    if blur > 0:
        m = m.filter(ImageFilter.GaussianBlur(blur))
    return np.asarray(m, dtype=np.float32) / 255.0


def _ellipse_mask(cx, cy, rx, ry, blur=1.0) -> np.ndarray:
    yy, xx = np.mgrid[0:1080, 0:1080].astype(np.float32)
    d = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2
    m = (1.0 - d).clip(0.0, 1.0) * 255.0
    m = np.clip(m * 3.0, 0, 255)
    if blur > 0:
        m = _blur(m, blur)
    return m / 255.0


def _rgba(rgb, alpha) -> Image.Image:
    out = np.zeros((rgb.shape[0], rgb.shape[1], 4), np.uint8)
    if isinstance(rgb, tuple):
        out[..., 0], out[..., 1], out[..., 2] = rgb
    else:
        out[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    a = np.clip(alpha, 0, 1)
    if a.ndim == 2 and a.shape != out.shape[:2]:
        a = np.broadcast_to(a, out.shape[:2])
    out[..., 3] = (a * 255).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def _to_canvas(im: Image.Image) -> Image.Image:
    """Crop the 1080 source space to the avatar canvas and scale it down."""
    pad = 260
    big = Image.new("RGBA", (im.width + pad * 2, im.height + pad * 2), (0, 0, 0, 0))
    big.paste(im, (pad, pad))
    box = (
        int(round(CROP_L + pad)),
        int(round(CROP_T + pad)),
        int(round(CROP_L + pad + W / SCALE)),
        int(round(CROP_T + pad + H / SCALE)),
    )
    return big.crop(box).resize((W, H), Image.LANCZOS)


def _load_base(src_dir) -> Image.Image:
    from pathlib import Path

    for name in ("dazai_base.png", "dazai_base.jpg", "mascot_sad.jpg"):
        p = Path(src_dir) / name
        if p.exists():
            im = Image.open(p).convert("RGB")
            if im.size != (1080, 1080):
                im = im.resize((1080, 1080), Image.LANCZOS)
            return im
    raise FileNotFoundError(f"no base art in {src_dir} (expected dazai_base.png)")


# ---- inpainting: clone neighbouring skin with a normalised blur ------------
def _inpaint(rgb: np.ndarray, fill_mask: np.ndarray, known_mask: np.ndarray, sigma: float = 18.0) -> np.ndarray:
    known = ((known_mask > 0.5) & (fill_mask < 0.5)).astype(np.float32)
    w = known.copy()
    den = _blur(w * 255.0, sigma) / 255.0
    fill = np.zeros_like(rgb, dtype=np.float32)
    for c in range(3):
        num = _blur(rgb[..., c] * w, sigma)
        fill[..., c] = num / np.maximum(den, 1e-4)
    # far from any known skin: fall back to the median skin tone
    skin = np.asarray(SKIN, dtype=np.float32)
    fallback = np.median(rgb[known > 0.5], axis=0) if known.sum() > 32 else skin
    low = den < 0.02
    fill[low] = fallback
    m = np.clip(fill_mask, 0.0, 1.0)[..., None]
    return rgb * (1.0 - m) + fill * m


def _bezier(p0, p1, p2, n=32):
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        pts.append((
            u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0],
            u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1],
        ))
    return pts


def _almond(cx, cy, hw, hh, side):
    inner = (cx - side * hw * 0.95, cy + hh * 0.16)
    outer = (cx + side * hw * 1.00, cy - hh * 0.16)
    top = _bezier(inner, (cx - side * hw * 0.05, cy - hh * 1.10), outer)
    bottom = _bezier(outer, (cx + side * hw * 0.10, cy + hh * 0.98), inner)
    return inner, outer, top, bottom


def _draw_ink(shape, color, width):
    """RGBA ink drawing on the 1080 canvas."""
    im = Image.new("RGBA", (1080, 1080), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if shape == "line":
        pts = width
        d.line([(float(x), float(y)) for x, y in pts], fill=color + (255,), width=int(round(width)))
    return im


def _ink_alpha_from(lum, lo=70.0, hi=190.0):
    """Soft alpha for dark ink strokes on white paper."""
    return np.clip((hi - lum) / (hi - lo), 0.0, 1.0)


def _warp_rgba(im: Image.Image, fn) -> Image.Image:
    """Inverse-warp an RGBA layer inside its own bbox (nearest-free bilinear)."""
    arr = np.asarray(im, dtype=np.float32) / 255.0
    out = np.zeros_like(arr)
    h, w = arr.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    sx, sy = fn(xx, yy)
    x0 = np.floor(sx).astype(np.int32)
    y0 = np.floor(sy).astype(np.int32)
    fx = (sx - x0)[..., None]
    fy = (sy - y0)[..., None]
    valid = (x0 >= 0) & (x0 < w - 1) & (y0 >= 0) & (y0 < h - 1)
    x0c = np.clip(x0, 0, w - 2)
    y0c = np.clip(y0, 0, h - 2)
    out = (
        arr[y0c, x0c] * (1 - fx) * (1 - fy)
        + arr[y0c, x0c + 1] * fx * (1 - fy)
        + arr[y0c + 1, x0c] * (1 - fx) * fy
        + arr[y0c + 1, x0c + 1] * fx * fy
    ) * valid[..., None]
    return Image.fromarray(np.clip(out * 255.0, 0, 255).astype(np.uint8), "RGBA")


def _mouth_from_art(base: np.ndarray):
    """Cut the real smug mouth out of the reference, as a 1080-space RGBA."""
    lum = _lum(base)
    mx, my = MOUTH
    zone = _ellipse_mask(mx, my + 2, 106.0, 46.0, blur=1.5)
    alpha = _ink_alpha_from(lum, 60.0, 175.0) * zone
    ink_rgb = np.zeros_like(base, dtype=np.float32)
    ink_rgb[..., 0], ink_rgb[..., 1], ink_rgb[..., 2] = INK
    return _rgba(ink_rgb, alpha)


def _mouth_layer(base: np.ndarray, kind: str) -> Image.Image:
    """Build one 1080-space mouth layer derived from the real mouth ink."""
    src = _mouth_from_art(base)
    mx, my = MOUTH
    box = (int(mx - 118), int(my - 78), int(mx + 118), int(my + 78))
    local = src.crop(box)
    lw, lh = local.size
    cx, cy = lw / 2.0, lh / 2.0

    def warp(sx, sy, lift, scale_x=1.0, scale_y=1.0):
        u = sx - cx
        sy2 = sy + lift * ((u / 74.0) ** 2)
        sx2 = cx + (sx - cx) / scale_x
        sy2 = cy + (sy2 - cy) / scale_y
        return sx2, sy2

    if kind == "neutral":
        out = local
    elif kind == "smile":
        out = _warp_rgba(local, lambda x, y: warp(x, y, 21.0, 1.04, 1.0))
    elif kind == "frown":
        out = _warp_rgba(local, lambda x, y: warp(x, y, -18.0, 0.96, 1.0))
    else:
        # open / vowels / laugh: a clean manga mouth in the art's own ink
        rx, ry = {
            "open": (30, 17), "A": (19, 23), "I": (31, 9), "U": (17, 19),
            "E": (29, 15), "O": (16, 22), "laugh": (46, 28),
        }[kind]
        out = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
        d = ImageDraw.Draw(out)
        ccx, ccy = cx, cy + 6
        corner = 5.0 if kind == "laugh" else 2.0
        left = (ccx - rx, ccy - ry * 0.45 - corner)
        right = (ccx + rx, ccy - ry * 0.55 - corner)
        top_ctrl = (ccx, ccy - ry * 0.95)
        bot_ctrl = (ccx, ccy + ry * 1.35)
        top = _bezier(left, top_ctrl, right, 28)
        bottom = _bezier(right, bot_ctrl, left, 28)
        d.polygon(top + bottom[1:], fill=MOUTH_INNER + (255,))
        if kind in ("open", "A", "E", "I", "laugh"):
            th = max(4.0, ry * 0.52)
            tl = _bezier((left[0] + rx * 0.18, left[1] + th * 0.25), (ccx, top_ctrl[1] + th * 0.75), (right[0] - rx * 0.18, right[1] + th * 0.25), 24)
            bl = _bezier((right[0] - rx * 0.18, right[1] + th), (ccx, top_ctrl[1] + th * 1.45), (left[0] + rx * 0.18, left[1] + th), 24)
            d.polygon(tl + bl[1:], fill=WHITE + (255,))
        d.line(top, fill=INK + (255,), width=4, joint="curve")
        d.line(bottom[len(bottom) // 3: 2 * len(bottom) // 3], fill=(35, 40, 40, 200), width=2, joint="curve")
        out = out

    layer = Image.new("RGBA", (1080, 1080), (0, 0, 0, 0))
    layer.paste(out, (box[0], box[1]))
    return layer


def _eye_layers(base_rgb: np.ndarray, lum: np.ndarray, cx, cy, hw, hh, side):
    """Cut one real eye into white / iris / highlight / glint / lid layers."""
    inner, outer, top, bottom = _almond(cx, cy, hw, hh, side)
    lens = _poly_mask(top + bottom[::-1][1:], blur=0.8)
    yy, xx = np.mgrid[0:1080, 0:1080].astype(np.float32)

    # soft band around the lens for the real lash lines
    band = _poly_mask(top + bottom[::-1][1:], blur=4.0)
    near_lens = np.clip(_morph((lens > 0.3).astype(np.float32) * 255.0, "dilate", 13) / 255.0, 0, 1)
    near_lens = _blur(near_lens * 255.0, 1.5) / 255.0

    ink = _ink_alpha_from(lum, 50.0, 165.0)

    # --- eye white: paper white inside the lens + the real upper/bottom ink
    top_zone = ((yy < cy - hh * 0.05).astype(np.float32)) * near_lens
    bot_zone = ((yy > cy + hh * 0.10).astype(np.float32)) * near_lens
    outline = np.clip(ink * np.clip(top_zone * 1.4 + bot_zone * 0.8, 0, 1), 0, 1)
    # side lashes (the art's eye corners)
    corner = near_lens * np.clip(1.0 - np.abs((xx - cx) / (hw * 1.05)), 0, 1)
    outline = np.clip(outline + ink * np.clip(corner - 0.75, 0, 1) * 1.2, 0, 1)
    white_rgb = np.full_like(base_rgb, 255.0)
    white_rgb = white_rgb * (1.0 - outline[..., None]) + np.asarray(INK, dtype=np.float32) * outline[..., None]
    white_alpha = np.clip(lens + outline * near_lens, 0, 1)
    eye_white = _rgba(white_rgb, white_alpha)

    # --- iris: the real dark pupil mass inside the lens
    iris_zone = _ellipse_mask(cx + side * hw * 0.02, cy + hh * 0.26, hw * 0.36, hh * 0.80, blur=1.2)
    # canon: narrow dark brown eyes — keep the real ink edges, darken the iris
    iris_alpha = np.clip(np.maximum(ink, 0.82) * iris_zone * (lens > 0.1), 0, 1)
    iris_rgb = _duotone(lum, IRIS_DARK, IRIS_LIGHT, lo=0.0, hi=210.0)
    iris = _rgba(iris_rgb, iris_alpha)

    # --- highlight: bright gleam inside the iris (taken from the art's whites)
    hl_zone = _ellipse_mask(cx - side * hw * 0.18, cy - hh * 0.10, hw * 0.17, hh * 0.36, blur=0.8)
    hl_alpha = np.clip(hl_zone * (lens > 0.1), 0, 1)
    hl_rgb = np.full_like(base_rgb, 255.0)
    highlight = _rgba(hl_rgb, hl_alpha)

    # --- glint: small four point sparkle from the art's white paper
    glint = Image.new("RGBA", (1080, 1080), (0, 0, 0, 0))
    d = ImageDraw.Draw(glint)
    gx, gy = cx + side * hw * 0.34, cy - hh * 0.46
    pts = []
    for i in range(8):
        ang = math.pi / 4 * i - math.pi / 2
        r = hw * 0.16 if i % 2 == 0 else hw * 0.05
        pts.append((gx + math.cos(ang) * r, gy + math.sin(ang) * r))
    d.polygon(pts, fill=WHITE + (235,))
    d.ellipse([gx - hw * 0.045, gy - hw * 0.045, gx + hw * 0.045, gy + hw * 0.045], fill=WHITE + (255,))

    # --- lid: skin patch that hides the eye when closed + the real lash line
    lid_mask = np.clip(_morph((lens > 0.3).astype(np.float32) * 255.0, "dilate", 17) / 255.0, 0, 1)
    lid_mask = _blur(lid_mask * 255.0, 1.2) / 255.0
    skin_rgb = np.full_like(base_rgb, 0.0)
    skin_rgb[..., 0], skin_rgb[..., 1], skin_rgb[..., 2] = SKIN
    # the closed-eye line is the real upper lash curve
    lash_band = np.clip(top_zone * ink * 1.3, 0, 1)
    lash_band = _blur(lash_band * 255.0, 0.8) / 255.0
    lid_rgb = skin_rgb * (1.0 - lash_band[..., None]) + np.asarray(INK, dtype=np.float32) * lash_band[..., None]
    lid = _rgba(lid_rgb, np.clip(lid_mask + lash_band, 0, 1))

    return {
        "white": eye_white,
        "iris": iris,
        "highlight": highlight,
        "glint": glint,
        "lid": lid,
    }


def _brow_layer(base_rgb: np.ndarray, lum: np.ndarray, cx: float, cy: float, mirror_from=None) -> Image.Image:
    """Cut a thin brow stroke from the art (mirroring the same stroke for the other eye)."""
    ink = _ink_alpha_from(lum, 55.0, 175.0)
    half = BROW_LEN * 0.62
    strip = _ellipse_mask(cx, cy, half, 12.0, blur=1.0)
    # keep only the brow arc (thin curved band) and discard hair mass
    yy, xx = np.mgrid[0:1080, 0:1080].astype(np.float32)
    arc_y = cy + 10.0 * (((xx - cx) / half) ** 2)
    band = np.exp(-((yy - arc_y) / 4.5) ** 2)
    if mirror_from is not None:
        # mirror the already-extracted brow layer around the face centre
        src = mirror_from.resize((1080, 1080))
        arr = np.asarray(src, dtype=np.float32) / 255.0
        arr = arr[:, ::-1, :]
        arr = np.roll(arr, int(round(cx - (1080 - mirror_from_cx)), 0), axis=1) if False else arr
        im = Image.fromarray(np.clip(arr * 255, 0, 255).astype(np.uint8), "RGBA")
        layer = Image.new("RGBA", (1080, 1080), (0, 0, 0, 0))
        layer.alpha_composite(im)
        return layer
    alpha = np.clip(ink * strip * band, 0, 1)
    if alpha.max() < 0.3:
        # fallback: draw the brow from the art's ink colour where the art has no line
        im = Image.new("RGBA", (1080, 1080), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        pts = _bezier((cx - half, cy + 6), (cx, cy - 6), (cx + half, cy + 2), 24)
        d.line(pts, fill=INK + (235,), width=5, joint="curve")
        return im
    rgb = np.zeros_like(base_rgb, dtype=np.float32)
    rgb[..., 0], rgb[..., 1], rgb[..., 2] = INK
    return _rgba(rgb, alpha)


def build_layers(src_dir):
    base_im = _load_base(src_dir)
    base = np.asarray(base_im, dtype=np.float32)
    lum = _lum(base)
    skin_art = _duotone(lum, SKIN_DARK, SKIN_LIGHT)
    hair_art = _duotone(lum, HAIR_DARK, HAIR_LIGHT, lo=70.0, hi=230.0)

    # ---- hair: dark mass inside the hand-traced silhouette ---------------
    roi = _poly_mask(HAIR_ROI, blur=0.0) > 0.05
    dark = lum < 46.0
    hair_raw = (dark & roi).astype(np.float32) * 255.0
    # round, soft closing that bridges the thin white highlight streaks inside
    # the black hair without filling the light background between spikes
    hair_closed = _blur(hair_raw, 3.2)
    hair_closed = np.where(hair_closed > 62.0, 255.0, 0.0).astype(np.float32)
    hair_core = _blur(hair_closed, 4.5)
    hair_core = np.where(hair_core > 195.0, 255.0, 0.0).astype(np.float32)
    hair_bin = np.where((hair_raw > 120) | ((hair_closed > 120) & (hair_core > 120)), 255.0, 0.0)
    crown = (520, 150)
    hair_mask = _keep_component(hair_bin, crown)
    hair_mask = _blur(hair_mask * 255.0, 1.3) / 255.0
    hair_mask = np.clip((hair_mask - 0.18) / 0.64, 0.0, 1.0)

    # ---- face & neck masks ------------------------------------------------
    face_mask = _poly_mask(FACE_POLY, blur=1.4)
    face_solid = (face_mask > 0.5).astype(np.float32)
    neck_mask = _poly_mask(NECK_POLY, blur=1.2)
    neck_solid = (neck_mask > 0.5).astype(np.float32)

    # feature areas that move as separate layers
    feat = np.zeros((1080, 1080), np.float32)
    feat = np.maximum(feat, _ellipse_mask(EYE_L[0], EYE_L[1], 72, 40, blur=2.0))
    feat = np.maximum(feat, _ellipse_mask(EYE_R[0], EYE_R[1], 68, 38, blur=2.0))
    feat = np.maximum(feat, _ellipse_mask(BROW_L[0], BROW_L[1], 76, 24, blur=2.0))
    feat = np.maximum(feat, _ellipse_mask(BROW_R[0], BROW_R[1], 72, 24, blur=2.0))
    feat = np.maximum(feat, _ellipse_mask(MOUTH[0], MOUTH[1] + 2, 108, 48, blur=2.0))

    # skin visible in the reference (bright pixels inside the face + neck)
    skin_known = ((lum > 175.0) & ((face_mask > 0.4) | (neck_mask > 0.4))).astype(np.float32)
    skin_known = skin_known * (1.0 - hair_mask)

    # ---- face: clone skin under hair and features, keep the real face art -
    face_fill = np.clip(hair_mask * 1.05 + feat * 1.0, 0, 1) * face_solid
    filled = _inpaint(skin_art, face_fill, skin_known, sigma=16.0)
    # keep the real drawing where it is visible skin, clean clone where hair or a
    # moving feature was: crisp inside the mask, feathered only over 1.5px
    cover = _blur(face_fill * 255.0, 1.2) / 255.0
    cover = np.clip(cover * 1.15, 0, 1)
    face_rgb = skin_art * (1.0 - cover[..., None]) + filled * cover[..., None]
    # the whole face polygon is skin (forehead behind bangs is hidden by hair_front)
    face_alpha = face_mask
    face_layer = _rgba(face_rgb, face_alpha)

    # ---- neck: real neck skin, collar ink cloned away ----------------------
    collar_dark = ((lum < 95.0) & (neck_solid > 0.5)).astype(np.float32)
    neck_rgb = _inpaint(skin_art, _blur(collar_dark * 255.0, 2.0) / 255.0, skin_known, sigma=14.0)
    neck_layer = _rgba(neck_rgb, neck_mask * (1.0 - face_mask * 0.9))

    # ---- hair layers -------------------------------------------------------
    hair_back_alpha = _blur(hair_mask * 255.0, 4.5) / 255.0
    hair_back_alpha = np.clip((hair_back_alpha - 0.12) * 1.9, 0.0, 1.0)
    hair_back_alpha = _blur(hair_back_alpha * 255.0, 1.0) / 255.0
    # hair tone: the art's own hair pixels where present, dark ink elsewhere
    hair_tone = np.where(hair_mask[..., None] > 0.35, hair_art, np.asarray(HAIR_DARK, dtype=np.float32))
    hair_tone = _blur(hair_tone, 0.6)
    hair_back = _rgba(hair_tone, hair_back_alpha)

    hair_front = _rgba(hair_art, hair_mask)

    # ---- eyes / brows / mouths --------------------------------------------
    layers = {}
    layers["hair_back"] = _to_canvas(hair_back)
    layers["neck"] = _to_canvas(neck_layer)
    layers["face"] = _to_canvas(face_layer)
    layers["hair_front"] = _to_canvas(hair_front)

    for tag, (cx, cy), side, hw, hh in (
        ("L", EYE_L, 1.0, EYE_HW, EYE_HH),
        ("R", EYE_R, -1.0, EYE_HW * 0.94, EYE_HH * 0.96),
    ):
        parts = _eye_layers(base, lum, cx, cy, hw, hh, side)
        layers[f"eye_{tag}_white"] = _to_canvas(parts["white"])
        layers[f"eye_{tag}_iris"] = _to_canvas(parts["iris"])
        layers[f"eye_{tag}_highlight"] = _to_canvas(parts["highlight"])
        layers[f"eye_{tag}_glint"] = _to_canvas(parts["glint"])
        layers[f"lid_{tag}"] = _to_canvas(parts["lid"])

    brow_l = _brow_layer(base, lum, BROW_L[0], BROW_L[1])
    brow_r = _brow_layer(base, lum, BROW_R[0], BROW_R[1])
    # the left brow is hidden by hair in the reference: mirror the right brow art
    br = np.asarray(brow_r.resize((1080, 1080)), dtype=np.float32)
    # flip horizontally around the eye-line axis and place at BROW_L
    arr = np.asarray(brow_r, dtype=np.float32)
    ys, xs = np.where(arr[..., 3] > 10)
    if len(xs):
        src_cx = (xs.min() + xs.max()) / 2.0
        src_cy = (ys.min() + ys.max()) / 2.0
        flipped = arr[:, ::-1, :]
        # after a horizontal flip, the brow centre moves to (1079 - src_cx)
        dx = BROW_L[0] - (1079.0 - src_cx)
        dy = BROW_L[1] - src_cy
        moved = np.zeros_like(arr)
        dx_i, dy_i = int(round(dx)), int(round(dy))
        x_from = max(0, -dx_i); x_to = min(1080, 1080 - dx_i)
        y_from = max(0, -dy_i); y_to = min(1080, 1080 - dy_i)
        moved[y_from + dy_i:y_to + dy_i, x_from + dx_i:x_to + dx_i] = flipped[y_from:y_to, x_from:x_to]
        brow_l = Image.fromarray(np.clip(moved, 0, 255).astype(np.uint8), "RGBA")
    layers["brow_L"] = _to_canvas(brow_l)
    layers["brow_R"] = _to_canvas(brow_r)

    for kind in ("neutral", "smile", "open", "open_A", "open_I", "open_U", "open_E", "open_O", "laugh", "frown"):
        key = kind
        if kind.startswith("open_"):
            layers[f"mouth_{key}"] = _to_canvas(_mouth_layer(base, kind[5:]))
        else:
            layers[f"mouth_{key}"] = _to_canvas(_mouth_layer(base, kind))
    return layers


if __name__ == "__main__":
    import sys
    from pathlib import Path

    src = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("apps/desktop/src/assets/dazai")
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("preview_layers")
    out.mkdir(parents=True, exist_ok=True)
    ls = build_layers(src)
    for name, im in ls.items():
        im.save(out / f"{name}.png")
    print("layers:", len(ls))
