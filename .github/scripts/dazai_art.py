import math
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter


import base64
import io
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

W, H = 760, 520
CX, CY = W / 2.0, H / 2.0
INK = (14, 22, 18)
SKIN = (247, 246, 242)
WHITE = (255, 255, 255)
ART_W, ART_H = 896.0, 1200.0
ART_SCALE = 1000.0 / ART_H
ART_OX = (W / 2.0) - (ART_W / 2.0) * ART_SCALE
ART_OY = 12.0

def _c(x: float, y: float) -> tuple[float, float]:
    return ART_OX + x * ART_SCALE, ART_OY + y * ART_SCALE

EYE_L = _c(502, 327)
EYE_R = _c(385, 323)
EYE_HW = 27.0 * ART_SCALE
EYE_HH = 13.0 * ART_SCALE
BROW_L = _c(521, 296)
BROW_R = _c(386, 295)
BROW_LEN = 58.0 * ART_SCALE
MOUTH = _c(448, 422)
CHIN_Y = _c(448, 490)[1]
FACE_C = _c(452, 378)
FACE_RX = 98.0 * ART_SCALE
FACE_RY = 110.0 * ART_SCALE
NECK_POLY = [_c(421, 450), _c(486, 450), _c(488, 498), _c(468, 512), _c(441, 512), _c(421, 498)]
HEAD_CUT = CHIN_Y + 12.0
NECK_PIVOT_ART = (450, 520)
EYE_SET_PARAMS = ("ParamEyeSetLaugh", "ParamEyeSetSurprised", "ParamEyeSetSqueeze")
HIDE_BY_MOUTH = ("ParamMouthOpenY", "ParamMouthSmile", "ParamMouthFrown", "ParamMouthLaugh")
VOWEL_PARAMS = ("ParamMouthA", "ParamMouthI", "ParamMouthU", "ParamMouthE", "ParamMouthO")

def _lum(im):
    a = np.asarray(im.convert("RGB")).astype(np.float32)
    return 0.3 * a[..., 0] + 0.59 * a[..., 1] + 0.11 * a[..., 2]

def _blur(arr, sigma):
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

def _morph(arr, mode, size):
    im = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "L")
    flt = ImageFilter.MaxFilter(size) if mode == "dilate" else ImageFilter.MinFilter(size)
    return np.asarray(im.filter(flt), dtype=np.float32)

def _fill_holes(binary):
    inv = Image.fromarray(np.where(binary > 0, 0, 255).astype(np.uint8), "L").copy()
    ImageDraw.floodfill(inv, (0, 0), 128)
    arr = np.asarray(inv)
    return np.where(arr == 128, 0, 255).astype(np.float32)

def _keep_component(mask, seed):
    pil = Image.fromarray(np.where(mask > 0, 255, 0).astype(np.uint8), "L").copy()
    sx, sy = seed
    if pil.getpixel((sx, sy)) == 0:
        done = False
        for r in range(1, 24):
            for dy in range(-r, r + 1):
                for dx in range(-r, r + 1):
                    x, y = sx + dx, sy + dy
                    if 0 <= x < W and 0 <= y < H and pil.getpixel((x, y)) > 0:
                        sx, sy, done = x, y, True
                        break
                if done:
                    break
            if done:
                break
    ImageDraw.floodfill(pil, (sx, sy), 128)
    return (np.asarray(pil) == 128).astype(np.float32)

def _ellipse_mask(cx, cy, rx, ry, soft=1.2):
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    d = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2
    m = ((1.0 - d) * 6.0).clip(0, 1)
    if soft > 0:
        m = _blur(m * 255.0, soft) / 255.0
    return m

def _poly_mask(points):
    m = Image.new("L", (W, H), 0)
    ImageDraw.Draw(m).polygon([(float(x), float(y)) for x, y in points], fill=255)
    return np.asarray(m.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0

def _rgba(rgb, alpha):
    out = np.zeros((H, W, 4), np.uint8)
    if isinstance(rgb, tuple):
        out[..., 0], out[..., 1], out[..., 2] = rgb
    else:
        out[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    out[..., 3] = (np.clip(alpha, 0, 1) * 255).astype(np.uint8)
    return Image.fromarray(out, "RGBA")

def _load_base(src_dir):
    for name in ("dazai_base.png", "mascot_sad.jpg"):
        p = Path(src_dir) / name
        if p.exists():
            im = Image.open(p).convert("RGB")
            break
    else:
        raise FileNotFoundError(f"no base art in {src_dir} (expected dazai_base.png)")
    scale = 1000.0 / im.height
    w = max(1, int(round(im.width * scale)))
    resized = im.resize((w, 1000), Image.LANCZOS)
    canvas = Image.new("RGB", (W, H), WHITE)
    canvas.paste(resized, ((W - w) // 2, int(ART_OY)))
    return canvas

def _silhouette(lum):
    white = lum > 232.0
    pil = Image.fromarray(np.where(white, 255, 0).astype(np.uint8), "L").copy()
    ImageDraw.floodfill(pil, (0, 0), 128)
    filled = np.asarray(pil) == 128
    sil = np.where(filled, 0.0, 1.0).astype(np.float32)
    sil = _morph(sil * 255.0, "erode", 3) / 255.0
    sil = _morph(sil * 255.0, "dilate", 3) / 255.0
    sil = _keep_component(sil, (int(_c(448, 300)[0]), int(_c(448, 300)[1])))
    return _blur(sil * 255.0, 0.7) / 255.0

SS = 3

def _new_canvas():
    return Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0))

def _finish(im):
    return im.resize((W, H), Image.LANCZOS)

def _bezier(p0, p1, p2, n=36):
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        pts.append((
            u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0],
            u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1],
        ))
    return pts

def _stroke(d, pts, width, color=INK, cap=True):
    p = [(x * SS, y * SS) for x, y in pts]
    w = max(1, int(round(width * SS)))
    d.line(p, fill=color + (255,), width=w, joint="curve")
    if cap:
        r = w / 2.0
        for x, y in (p[0], p[-1]):
            d.ellipse([x - r, y - r, x + r, y + r], fill=color + (255,))

def _fill(d, pts, color=INK):
    d.polygon([(x * SS, y * SS) for x, y in pts], fill=color + (255,))

def _draw_brow(cx, cy, half_len, tilt_deg=0.0, arch=5.0, thickness=4.4):
    im = _new_canvas()
    d = ImageDraw.Draw(im)
    t = math.radians(tilt_deg)
    dx, dy = math.cos(t) * half_len, math.sin(t) * half_len
    outer_sign = 1.0 if cx > CX else -1.0
    inner = (cx - outer_sign * dx, cy - outer_sign * dy)
    outer = (cx + outer_sign * dx, cy + outer_sign * dy)
    mid = (cx, cy - arch)
    top = _bezier(inner, (mid[0], mid[1] - thickness * 0.55), outer)
    bot = _bezier(outer, (mid[0], mid[1] + thickness * 0.55), inner)
    _fill(d, top + bot, INK)
    for off in (-0.25, 0.1):
        bx = cx + outer_sign * half_len * off
        by = cy - arch * 0.7 + math.sin(t) * half_len * off * outer_sign
        _stroke(d, [(bx, by - 1.5), (bx + outer_sign * 6, by - 3.2)], 1.3)
    return _finish(im)

def _eye_curves(cx, cy, hw, hh, side):
    inner = (cx - side * hw * 0.96, cy + hh * 0.12)
    outer = (cx + side * hw * 1.0, cy - hh * 0.10)
    top_ctrl = (cx - side * hw * 0.05, cy - hh * 1.18)
    bot_ctrl = (cx + side * hw * 0.18, cy + hh * 0.95)
    return inner, outer, _bezier(inner, top_ctrl, outer), _bezier(outer, bot_ctrl, inner)

def _draw_eye_white(cx, cy, hw, hh, side):
    im = _new_canvas()
    d = ImageDraw.Draw(im)
    inner, outer, top, bottom = _eye_curves(cx, cy, hw, hh, side)
    _fill(d, top + bottom[1:], WHITE)
    _stroke(d, top, 3.0)
    _stroke(d, top[len(top) // 2:], 3.8)
    _stroke(d, [outer, (outer[0] + side * 5.0, outer[1] - 3.2)], 2.4)
    _stroke(d, bottom[3:-3], 1.5)
    return _finish(im)

def _draw_eye_iris(cx, cy, hw, hh, side):
    im = _new_canvas()
    d = ImageDraw.Draw(im)
    ix = cx + side * hw * 0.06
    iy = cy + hh * 0.06
    rx, ry = hw * 0.42, hh * 0.82
    d.ellipse([(ix - rx) * SS, (iy - ry) * SS, (ix + rx) * SS, (iy + ry) * SS], fill=(22, 28, 26, 255))
    d.ellipse(
        [(ix - rx * 0.55) * SS, (iy - ry * 0.55) * SS, (ix + rx * 0.55) * SS, (iy + ry * 0.55) * SS],
        fill=(40, 48, 45, 255),
    )
    return _finish(im)

def _draw_eye_highlight(cx, cy, hw, hh, side):
    im = _new_canvas()
    d = ImageDraw.Draw(im)
    hx = cx - side * hw * 0.12
    hy = cy - hh * 0.22
    r = hw * 0.14
    d.ellipse([(hx - r) * SS, (hy - r) * SS, (hx + r) * SS, (hy + r) * SS], fill=WHITE + (255,))
    return _finish(im)

def _draw_eye_glint(cx, cy, hw, hh, side):
    im = _new_canvas()
    d = ImageDraw.Draw(im)
    gx = cx + side * hw * 0.16
    gy = cy - hh * 0.34
    pts = []
    for i in range(8):
        ang = math.pi / 4 * i - math.pi / 2
        r = 7.2 if i % 2 == 0 else 2.1
        pts.append((gx + math.cos(ang) * r, gy + math.sin(ang) * r))
    _fill(d, pts, WHITE)
    _fill(d, [(gx - 1.4, gy - 1.4), (gx + 1.4, gy - 1.4), (gx + 1.4, gy + 1.4), (gx - 1.4, gy + 1.4)], WHITE)
    return _finish(im)

def _draw_lid(cx, cy, hw, hh, side):
    im = _new_canvas()
    d = ImageDraw.Draw(im)
    patch = [
        (cx - side * hw * 1.12, cy + hh * 0.35), (cx - side * hw * 0.6, cy - hh * 0.95),
        (cx + side * hw * 0.55, cy - hh * 1.0), (cx + side * hw * 1.12, cy - hh * 0.2),
        (cx + side * hw * 0.7, cy + hh * 0.75), (cx - side * hw * 0.3, cy + hh * 0.95),
    ]
    _fill(d, patch, SKIN)
    p0 = (cx - side * hw * 0.9, cy + hh * 0.08)
    p1 = (cx, cy + hh * 0.55)
    p2 = (cx + side * hw * 0.98, cy - hh * 0.02)
    _stroke(d, _bezier(p0, p1, p2), 3.0)
    _stroke(d, [p2, (p2[0] + side * 4.5, p2[1] - 3.0)], 2.0)
    return _finish(im)

def _mouth_layer(kind):
    if kind.startswith("open_") and kind != "open":
        kind = kind[5:]
    im = _new_canvas()
    d = ImageDraw.Draw(im)
    mx, my = MOUTH
    if kind == "neutral":
        _stroke(d, _bezier((mx - 28, my + 2), (mx, my + 11), (mx + 31, my - 2)), 3.0)
        _stroke(d, [(mx + 31, my - 2), (mx + 35, my - 5)], 2.0)
        _stroke(d, [(mx - 28, my + 2), (mx - 32, my)], 1.8)
    elif kind == "smile":
        _stroke(d, _bezier((mx - 32, my - 2), (mx, my + 18), (mx + 35, my - 6)), 3.2)
        _stroke(d, [(mx + 35, my - 6), (mx + 40, my - 10)], 2.2)
        _stroke(d, [(mx - 32, my - 2), (mx - 37, my - 4)], 2.0)
    elif kind == "frown":
        _stroke(d, _bezier((mx - 28, my + 8), (mx, my - 6), (mx + 30, my + 9)), 3.0)
        _stroke(d, [(mx - 28, my + 8), (mx - 32, my + 11)], 1.9)
        _stroke(d, [(mx + 30, my + 9), (mx + 34, my + 12)], 1.9)
    elif kind in ("open", "A", "I", "U", "E", "O"):
        rx, ry = {"open": (24, 11), "A": (15, 16), "I": (24, 6), "U": (14, 13), "E": (23, 10), "O": (13, 15)}[kind]
        cy = my + (2 if kind in ("open", "E") else 0)
        top = _bezier((mx - rx, cy - ry * 0.25), (mx, cy - ry * 1.05), (mx + rx, cy - ry * 0.3))
        bot = _bezier((mx + rx, cy - ry * 0.2), (mx, cy + ry * 1.15), (mx - rx, cy - ry * 0.15))
        _fill(d, top + bot, (18, 24, 22))
        _fill(d, _bezier((mx - rx * 0.6, cy - ry * 0.42), (mx, cy - ry * 0.78), (mx + rx * 0.6, cy - ry * 0.45))
              + [(mx + rx * 0.55, cy - ry * 0.28), (mx, cy - ry * 0.60), (mx - rx * 0.55, cy - ry * 0.25)], WHITE)
    elif kind == "laugh":
        top = _bezier((mx - 38, my - 8), (mx, my + 4), (mx + 38, my - 12))
        bot = _bezier((mx + 38, my - 6), (mx, my + 36), (mx - 38, my - 2))
        _fill(d, top + bot, (18, 24, 22))
        teeth_top = _bezier((mx - 30, my - 2), (mx, my + 7), (mx + 30, my - 5))
        teeth_bot = _bezier((mx + 30, my + 0), (mx, my + 15), (mx - 30, my + 4))
        _fill(d, teeth_top + teeth_bot, WHITE)
        _stroke(d, _bezier((mx - 40, my - 10), (mx, my + 2), (mx + 40, my - 14)), 3.2)
    return _finish(im)

def build_layers(src_dir):
    base = _load_base(src_dir)
    rgb = np.asarray(base).astype(np.float32)
    lum = _lum(base)
    sil = _silhouette(lum)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)

    dark = (lum < 125.0).astype(np.float32)
    head_window = (yy < HEAD_CUT + 30).astype(np.float32)
    crown_seed = (int(_c(448, 140)[0]), int(_c(448, 140)[1]))
    hair_raw = _keep_component(dark * head_window, crown_seed)
    hair_closed = _morph(hair_raw * 255.0, "dilate", 9)
    hair_closed = _morph(hair_closed, "erode", 9)
    hair_filled = _fill_holes((hair_closed > 60).astype(np.float32) * 255.0) / 255.0
    hair_mask = np.clip(hair_filled + hair_raw, 0, 1)
    hair_mask = _keep_component((hair_mask > 0).astype(np.float32) * 255.0, crown_seed) / 255.0
    hair_mask = _blur(hair_mask * 255.0, 0.6) / 255.0

    eye_l_zone = _ellipse_mask(EYE_L[0], EYE_L[1], EYE_HW * 1.5, EYE_HH * 2.6, 0.0)
    eye_r_zone = _ellipse_mask(EYE_R[0], EYE_R[1], EYE_HW * 2.6, EYE_HH * 2.6, 0.0)
    brow_l_zone = _ellipse_mask(BROW_L[0], BROW_L[1] + 3, BROW_LEN * 0.75, 24.0, 0.0)
    brow_r_zone = _ellipse_mask(BROW_R[0], BROW_R[1] + 3, BROW_LEN * 0.75, 24.0, 0.0)
    mouth_zone = _ellipse_mask(MOUTH[0], MOUTH[1] + 4, 62.0, 30.0, 0.0)
    feature_zone = np.clip(eye_l_zone + eye_r_zone + brow_l_zone + brow_r_zone + mouth_zone, 0, 1)

    layers = {}
    hair_back_alpha = np.clip(_morph(hair_mask * 255.0, "dilate", 15), 0, 255) / 255.0
    layers["hair_back"] = _rgba((22, 27, 25), _blur(hair_back_alpha * 255.0, 0.9) / 255.0)

    neck_mask = _poly_mask(NECK_POLY) * sil
    neck_alpha = _blur((neck_mask > 0.2).astype(np.float32) * 255.0, 0.6) / 255.0
    layers["neck"] = _rgba(rgb, neck_alpha)

    jaw = (((xx - FACE_C[0]) / (FACE_RX * 1.14)) ** 2 + ((yy - FACE_C[1]) / (FACE_RY * 1.04)) ** 2 < 1.0).astype(np.float32)
    face_keep = np.where(yy <= FACE_C[1], 1.0, jaw).astype(np.float32)
    head_alpha = sil * (yy < HEAD_CUT).astype(np.float32) * face_keep
    face_rgb = rgb.copy()
    repaint = np.clip(hair_mask + feature_zone, 0, 1)
    repaint_soft = _blur(repaint * 255.0, 1.4) / 255.0
    for c in range(3):
        face_rgb[..., c] = face_rgb[..., c] * (1 - repaint_soft) + SKIN[c] * repaint_soft
    layers["face"] = _rgba(face_rgb, _blur(head_alpha * 255.0, 0.6) / 255.0)
    layers["hair_front"] = _rgba(rgb, _blur(hair_mask * 255.0, 0.5) / 255.0)

    for tag, (cx, cy), side in (("L", EYE_L, 1.0), ("R", EYE_R, -1.0)):
        layers[f"eye_{tag}_white"] = _draw_eye_white(cx, cy, EYE_HW, EYE_HH, side)
        layers[f"eye_{tag}_iris"] = _draw_eye_iris(cx, cy, EYE_HW, EYE_HH, side)
        layers[f"eye_{tag}_highlight"] = _draw_eye_highlight(cx, cy, EYE_HW, EYE_HH, side)
        layers[f"eye_{tag}_glint"] = _draw_eye_glint(cx, cy, EYE_HW, EYE_HH, side)
        layers[f"lid_{tag}"] = _draw_lid(cx, cy, EYE_HW, EYE_HH, side)

    layers["brow_L"] = _draw_brow(BROW_L[0], BROW_L[1], BROW_LEN / 2, tilt_deg=-4.0)
    layers["brow_R"] = _draw_brow(BROW_R[0], BROW_R[1], BROW_LEN / 2, tilt_deg=-4.0)
    for kind in ("neutral", "smile", "open", "open_A", "open_I", "open_U", "open_E", "open_O", "laugh", "frown"):
        layers[f"mouth_{kind}"] = _mouth_layer(kind)
    return layers
