"""Build a Dazai `.iki` puppet model from the owner's mascot artwork.

The Iki format (https://github.com/zeikar/iki, MIT) is plain JSON with textures
embedded as data: URIs. This module cuts the mascot art (the calm sad/neutral
bust) into layered parts — body, face, hair, eyes, lids, brows, mouths — rigs
them with simple bindings (blink, gaze, lip-sync, brows, expression eye sets,
hair sway), adds the standard idle physics, and writes expressions / motions /
loops keyed to the ids the Dazai desktop companion plays.

Run as a script:  python dazai_model.py <mascot_dir> <out.iki>
"""

from __future__ import annotations

import base64
import io
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

CANVAS = 1024
SRC_SCALE = 240.0 / CANVAS  # textures stay at the mascot art's native resolution
INK = (14, 27, 20)

# Regions traced on the 1024-space mascot art (the calm sad/neutral face).
HAIR_POLY = [
    (135, 120), (180, 70), (270, 40), (380, 25), (500, 28), (620, 40),
    (740, 70), (830, 110), (890, 190), (915, 290), (925, 380), (895, 470),
    (860, 520), (845, 580), (830, 650), (805, 710), (760, 760), (620, 745),
    (480, 745), (350, 725), (250, 700), (200, 650), (160, 570), (120, 480),
    (100, 380), (105, 280),
]
HEAD_CUT = [
    (40, 760), (180, 720), (260, 720), (360, 752), (470, 775), (505, 840),
    (560, 850), (660, 850), (715, 800), (755, 735), (800, 680), (960, 660),
]

# Feature ellipses on the base art: (cx, cy, rx, ry)
EYE_L = (588, 372, 90, 60)   # viewer right = character's own left
EYE_R = (302, 452, 88, 56)   # viewer left = character's own right
MOUTH = (512, 622, 118, 48)
BROW_L = (592, 306, 74, 12)
BROW_R = (306, 398, 66, 12)


def _load(path: Path) -> Image.Image:
    return Image.open(path).convert('RGB').resize((CANVAS, CANVAS), Image.LANCZOS)


def _lum(im: Image.Image) -> np.ndarray:
    a = np.asarray(im).astype(np.float32)
    return 0.3 * a[..., 0] + 0.59 * a[..., 1] + 0.11 * a[..., 2]


def _ellipse(cx, cy, rx, ry):
    yy, xx = np.mgrid[0:CANVAS, 0:CANVAS].astype(np.float32)
    d = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2
    return np.clip((1.0 - d) * 6.0, 0.0, 1.0)


def _poly(points):
    im = Image.new('L', (CANVAS, CANVAS), 0)
    ImageDraw.Draw(im).polygon([tuple(p) for p in points], fill=255)
    return np.asarray(im, dtype=np.float32) / 255.0


def _above_cut(points):
    xs = np.arange(CANVAS)
    pts = sorted(points)
    line_y = np.interp(xs, [p[0] for p in pts], [p[1] for p in pts])
    return (np.arange(CANVAS)[:, None] < line_y[None, :]).astype(np.float32)


def _blur(arr, sigma):
    """Gaussian blur a float 0..255 array (2D gray or HxWx3 RGB) via PIL."""
    if arr.ndim == 2:
        im = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), 'L')
        return np.asarray(im.filter(ImageFilter.GaussianBlur(sigma)), dtype=np.float32)
    chans = [np.asarray(Image.fromarray(np.clip(arr[..., i], 0, 255).astype(np.uint8), 'L')
                        .filter(ImageFilter.GaussianBlur(sigma)), dtype=np.float32) for i in range(3)]
    return np.stack(chans, axis=-1)


def _morph(arr, mode, size):
    im = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), 'L')
    flt = ImageFilter.MaxFilter(size) if mode == 'dilate' else ImageFilter.MinFilter(size)
    return np.asarray(im.filter(flt), dtype=np.float32)


def _fill_holes(binary):
    """Fill enclosed holes of a 0/255 mask."""
    inv = Image.fromarray(np.where(binary > 0, 0, 255).astype(np.uint8), 'L').copy()
    ImageDraw.floodfill(inv, (0, 0), 128)
    arr = np.asarray(inv)
    return np.where(arr == 128, 0, 255).astype(np.float32)


def _keep_component(mask, seed):
    pil = Image.fromarray(np.where(mask > 0, 255, 0).astype(np.uint8), 'L').copy()
    ImageDraw.floodfill(pil, seed, 128)
    arr = np.asarray(pil)
    return (arr == 128).astype(np.float32)


def _silhouette(lum):
    bright = np.where(lum > 95, 255.0, 0.0)
    bright[:30, :] = 0
    bright[:, :30] = 0
    bright[:, -30:] = 0
    bright[-6:, :] = 0
    b = _morph(_morph(bright, 'dilate', 9), 'erode', 9)
    filled = _fill_holes(b)
    sil = np.maximum(filled, _poly(HAIR_POLY) * 255.0)
    frame = Image.new('L', (CANVAS, CANVAS), 0)
    ImageDraw.Draw(frame).rectangle([26, 26, 998, 1024], fill=255)
    sil = np.minimum(sil, np.asarray(frame, dtype=np.float32))
    sil = _keep_component(sil, (520, 400))
    return _blur(sil * 255.0, 1.0) / 255.0


def _ink_alpha(lum, lo=70.0, hi=150.0):
    return np.clip((hi - lum) / (hi - lo), 0.0, 1.0)


def _rgba(rgb, alpha):
    out = np.zeros((CANVAS, CANVAS, 4), np.uint8)
    if isinstance(rgb, tuple):
        out[..., 0], out[..., 1], out[..., 2] = rgb
    else:
        out[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    out[..., 3] = (np.clip(alpha, 0, 1) * 255).astype(np.uint8)
    return Image.fromarray(out, 'RGBA')


def _ink_layer(im, mask, lo=55.0, hi=135.0):
    lum = _lum(im)
    return _rgba(INK, np.clip(_ink_alpha(lum, lo, hi) * 1.15, 0, 1) * mask)


def _stroke_layer(draw_fn):
    """Draw ink line art on a transparent layer at 2x then downsample."""
    ss = 2
    im = Image.new('RGBA', (CANVAS * ss, CANVAS * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    draw_fn(d, ss)
    return im.resize((CANVAS, CANVAS), Image.LANCZOS)


def _bezier(p0, p1, p2, n=28):
    out = []
    for i in range(n + 1):
        t = i / n
        x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t ** 2 * p2[0]
        y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t ** 2 * p2[1]
        out.append((x, y))
    return out


def _draw_stroke(d, pts, width, color=INK, ss=2):
    w = int(round(width * ss))
    p = [(x * ss, y * ss) for x, y in pts]
    d.line(p, fill=color + (255,), width=w, joint='curve')
    r = w / 2
    for (x, y) in (p[0], p[-1]):
        d.ellipse([x - r, y - r, x + r, y + r], fill=color + (255,))


def build_layers(src_dir: Path):
    sad = _load(src_dir / 'mascot_sad.jpg')
    laugh = _load(src_dir / 'mascot_laugh.jpg')
    surprised = _load(src_dir / 'mascot_surprised.jpg')
    angry = _load(src_dir / 'mascot_angry.jpg')

    lum = _lum(sad)
    sil = _silhouette(lum)
    rgb = np.asarray(sad).astype(np.float32)
    head = sil * _above_cut(HEAD_CUT)
    body_m = sil * (1.0 - _above_cut(HEAD_CUT))

    # face: the head cutout with the eyes, brows and mouth painted out
    erase = np.zeros((CANVAS, CANVAS), np.uint8)
    dark = (np.clip((165 - lum) / 55.0, 0.0, 1.0) > 0.4).astype(np.uint8)
    for (cx, cy, rx, ry) in (EYE_L, EYE_R, MOUTH, BROW_L, BROW_R):
        erase = np.maximum(erase, (dark * (_ellipse(cx, cy, rx, ry) > 0.5)).astype(np.uint8))
    erase = _morph(erase * 255.0, 'dilate', 7)
    erase = np.clip(_blur(erase, 1.5), 0, 1)
    # normalized-convolution fill: smooth local skin (bright) color, no smudge
    valid = 1.0 - erase
    num = _blur(rgb * valid[..., None], 14)
    den = _blur(valid * 255.0, 14)[..., None] / 255.0 + 1e-3
    fill = np.clip(num / den, 0, 255)
    face_rgb = rgb * valid[..., None] + fill * erase[..., None]

    layers: dict[str, Image.Image] = {}

    layers['body'] = _rgba(rgb, _blur(body_m * 255.0, 0.8) / 255.0)
    layers['face'] = _rgba(face_rgb, _blur(head * 255.0, 0.8) / 255.0)

    # hair_front: the dark hair mass of the head, for the sway overlay
    hair_dark = np.clip((120.0 - lum) / 55.0, 0.0, 1.0)
    feature_guard = np.ones((CANVAS, CANVAS), np.float32)
    for (cx, cy, rx, ry) in (EYE_L, EYE_R, MOUTH, BROW_L, BROW_R):
        feature_guard *= 1.0 - np.clip(_ellipse(cx, cy, rx * 1.12, ry * 1.25) * 1.6, 0, 1)
    hair_alpha = hair_dark * head * feature_guard
    layers['hair_front'] = _rgba(rgb, hair_alpha)

    # open eyes from the base art
    layers['eye_L'] = _ink_layer(sad, _ellipse(*EYE_L) * 1.0)
    layers['eye_R'] = _ink_layer(sad, _ellipse(*EYE_R) * 1.0)

    # closed lids (drawn) — eye ellipse outlines guide placement
    def lid(cx, cy, rx, ry):
        def draw(d, ss):
            pts = _bezier((cx - rx * 0.86, cy + ry * 0.10), (cx, cy + ry * 0.62), (cx + rx * 0.86, cy - ry * 0.06))
            _draw_stroke(d, pts, 9.0, ss=ss)
            # short lash tick at the outer corner
            _draw_stroke(d, [(cx + rx * 0.86, cy - ry * 0.06), (cx + rx * 1.02, cy - ry * 0.22)], 7.0, ss=ss)
        return _stroke_layer(draw)

    layers['lid_L'] = lid(*EYE_L[:2], EYE_L[2] * 0.9, EYE_L[3])
    layers['lid_R'] = lid(*EYE_R[:2], EYE_R[2] * 0.9, EYE_R[3])

    # expression eye sets pulled from the other mascot faces
    layers['eyes_laugh_L'] = _ink_layer(laugh, _ellipse(588, 360, 100, 68))
    layers['eyes_laugh_R'] = _ink_layer(laugh, _ellipse(302, 440, 94, 62))
    layers['eyes_surprised_L'] = _ink_layer(surprised, _ellipse(590, 358, 100, 76))
    layers['eyes_surprised_R'] = _ink_layer(surprised, _ellipse(302, 444, 96, 70))
    layers['eyes_squeeze_L'] = _ink_layer(angry, _ellipse(585, 368, 94, 62))
    layers['eyes_squeeze_R'] = _ink_layer(angry, _ellipse(300, 450, 92, 58))

    # brows (drawn ink strokes following the art's head tilt)
    def brow(cx, cy, half, tilt_deg, curve):
        t = math.radians(tilt_deg)
        dx, dy = math.cos(t) * half, math.sin(t) * half
        p0 = (cx - dx, cy - dy)
        p2 = (cx + dx, cy + dy)
        p1 = (cx, cy - curve * half)
        def draw(d, ss):
            _draw_stroke(d, _bezier(p0, p1, p2), 8.5, ss=ss)
        return _stroke_layer(draw)

    layers['brow_L'] = brow(592, 285, 52, 6, 0.14)
    layers['brow_R'] = brow(306, 382, 46, 12, 0.14)

    # mouths
    layers['mouth_neutral'] = _ink_layer(sad, _ellipse(*MOUTH))
    layers['mouth_open'] = _ink_layer(surprised, _ellipse(515, 622, 78, 44))
    layers['mouth_laugh'] = _ink_layer(laugh, _ellipse(505, 588, 124, 70))
    layers['mouth_frown'] = _ink_layer(angry, _ellipse(505, 628, 118, 46))

    def smile(d, ss):
        pts = _bezier((446, 610), (512, 660), (588, 600))
        _draw_stroke(d, pts, 8.0, ss=ss)
        _draw_stroke(d, [(446, 610), (440, 603)], 6.0, ss=ss)
        _draw_stroke(d, [(588, 600), (594, 593)], 6.0, ss=ss)

    layers['mouth_smile'] = _stroke_layer(smile)

    return layers


# ---------------------------------------------------------------------------
# Model assembly
# ---------------------------------------------------------------------------

PARAMETERS = [
    ('ParamAngleX', 'Head Angle', -30, 30, 0),
    ('ParamAngleY', 'Head Angle Y', -30, 30, 0),
    ('ParamAngleZ', 'Head Angle Z', -30, 30, 0),
    ('ParamBodyAngleX', 'Body Angle X', -10, 10, 0),
    ('ParamBodyAngleY', 'Body Angle Y', -10, 10, 0),
    ('ParamBodyAngleZ', 'Body Angle Z', -10, 10, 0),
    ('ParamEyeLOpen', 'Eye L', 0, 1, 1),
    ('ParamEyeROpen', 'Eye R', 0, 1, 1),
    ('ParamEyeLSmile', 'Eye L Smile', 0, 1, 0),
    ('ParamEyeRSmile', 'Eye R Smile', 0, 1, 0),
    ('ParamEyeBallX', 'Gaze X', -1, 1, 0),
    ('ParamEyeBallY', 'Gaze Y', -1, 1, 0),
    ('ParamMouthOpenY', 'Mouth Open', 0, 1, 0),
    ('ParamMouthForm', 'Mouth Form', -1, 1, 0),
    ('ParamBrowLY', 'Brow L Y', -1, 1, 0),
    ('ParamBrowLAngle', 'Brow L Angle', -1, 1, 0),
    ('ParamBrowRY', 'Brow R Y', -1, 1, 0),
    ('ParamBrowRAngle', 'Brow R Angle', -1, 1, 0),
    ('ParamBreath', 'Breath', 0, 1, 0),
    ('ParamHairSwayX', 'Hair Sway X', -20, 20, 0),
    ('ParamHairSwayZ', 'Hair Sway Z', -20, 20, 0),
    ('ParamHairBackSway', 'Hair Back Sway', -20, 20, 0),
    ('ParamAmbientSway', 'Ambient Sway', -1, 1, 0),
    ('ParamEyeSetSqueeze', 'Eye Set Squeeze', 0, 1, 0),
    ('ParamEyeSetLaugh', 'Eye Set Laugh', 0, 1, 0),
    ('ParamEyeSetSurprised', 'Eye Set Surprised', 0, 1, 0),
    ('ParamMouthSmile', 'Mouth Smile', 0, 1, 0),
    ('ParamMouthFrown', 'Mouth Frown', 0, 1, 0),
]

EYE_SET_PARAMS = ('ParamEyeSetLaugh', 'ParamEyeSetSurprised', 'ParamEyeSetSqueeze')


def _binding(param, channel, frm, to):
    return {'parameter': param, 'channel': channel, 'from': frm, 'to': to}


def _part_specs():
    """id -> (order, deformer, [bindings], opacity base)."""
    specs = {}

    def add(pid, order, deformer, bindings):
        specs[pid] = {'order': order, 'deformer': deformer, 'bindings': bindings}

    add('body', 0, 'bodyDeformer', [])

    def eye_part(base, param_open, gx=True):
        b = [
            _binding(param_open, 'opacity', 0, 1),
            *[_binding(p, 'opacity', 1, 0) for p in EYE_SET_PARAMS],
        ]
        if gx:
            b += [
                _binding('ParamEyeBallX', 'translateX', -4, 4),
                _binding('ParamEyeBallY', 'translateY', -3, 3),
            ]
        return b

    add('face', 1, 'headDeformer', [])
    add('eye_L', 10, 'headDeformer', eye_part('eye_L', 'ParamEyeLOpen'))
    add('eye_R', 11, 'headDeformer', eye_part('eye_R', 'ParamEyeROpen'))

    for pid, param_open in (('lid_L', 'ParamEyeLOpen'), ('lid_R', 'ParamEyeROpen')):
        add(pid, 12 if pid == 'lid_L' else 13, 'headDeformer', [
            _binding(param_open, 'opacity', 1, 0),
            *[_binding(p, 'opacity', 1, 0) for p in EYE_SET_PARAMS],
        ])

    add('eyes_laugh_L', 14, 'headDeformer', [_binding('ParamEyeSetLaugh', 'opacity', 0, 1)])
    add('eyes_laugh_R', 15, 'headDeformer', [_binding('ParamEyeSetLaugh', 'opacity', 0, 1)])
    add('eyes_surprised_L', 16, 'headDeformer', [_binding('ParamEyeSetSurprised', 'opacity', 0, 1)])
    add('eyes_surprised_R', 17, 'headDeformer', [_binding('ParamEyeSetSurprised', 'opacity', 0, 1)])
    add('eyes_squeeze_L', 18, 'headDeformer', [_binding('ParamEyeSetSqueeze', 'opacity', 0, 1)])
    add('eyes_squeeze_R', 19, 'headDeformer', [_binding('ParamEyeSetSqueeze', 'opacity', 0, 1)])

    add('brow_L', 20, 'headDeformer', [
        _binding('ParamBrowLY', 'translateY', -12, 12),
        _binding('ParamBrowLAngle', 'rotate', -12, 12),
    ])
    add('brow_R', 21, 'headDeformer', [
        _binding('ParamBrowRY', 'translateY', -12, 12),
        _binding('ParamBrowRAngle', 'rotate', -12, 12),
    ])

    hidden_by_laugh = [_binding('ParamEyeSetLaugh', 'opacity', 1, 0)]
    add('mouth_neutral', 30, 'headDeformer', [
        _binding('ParamMouthOpenY', 'opacity', 1, 0),
        _binding('ParamMouthSmile', 'opacity', 1, 0),
        _binding('ParamMouthFrown', 'opacity', 1, 0),
        *hidden_by_laugh,
    ])
    add('mouth_smile', 31, 'headDeformer', [
        _binding('ParamMouthSmile', 'opacity', 0, 1),
        _binding('ParamMouthOpenY', 'opacity', 1, 0),
        *hidden_by_laugh,
    ])
    add('mouth_frown', 32, 'headDeformer', [
        _binding('ParamMouthFrown', 'opacity', 0, 1),
        _binding('ParamMouthOpenY', 'opacity', 1, 0),
        *hidden_by_laugh,
    ])
    add('mouth_open', 33, 'headDeformer', [
        _binding('ParamMouthOpenY', 'opacity', 0, 1),
        _binding('ParamMouthOpenY', 'scaleY', -0.65, 0),
        _binding('ParamMouthOpenY', 'translateY', 2, -2),
        *hidden_by_laugh,
    ])
    add('mouth_laugh', 34, 'headDeformer', [_binding('ParamEyeSetLaugh', 'opacity', 0, 1)])

    add('hair_front', 40, 'headDeformer', [
        _binding('ParamHairSwayX', 'translateX', -6, 6),
        _binding('ParamHairSwayZ', 'rotate', -5, 5),
        _binding('ParamAmbientSway', 'translateX', -2.5, 2.5),
    ])
    return specs


def build_model(layers: dict[str, Image.Image]):
    # ---- pack the layers into one atlas at the art's native resolution
    items = []
    for pid, im in layers.items():
        bbox = im.split()[3].getbbox()
        if bbox is None:
            raise ValueError(f'layer {pid} is empty')
        crop = im.crop(bbox)
        w0, h0 = crop.size
        tw = max(1, int(round(w0 * SRC_SCALE)))
        th = max(1, int(round(h0 * SRC_SCALE)))
        tex = crop.resize((tw, th), Image.LANCZOS)
        items.append((pid, bbox, tex))

    ATLAS_W = 512
    pad = 2
    x = pad
    y = pad
    row_h = 0
    placements = {}
    for pid, bbox, tex in sorted(items, key=lambda t: -t[2].size[1]):
        tw, th = tex.size
        if x + tw + pad > ATLAS_W:
            x = pad
            y += row_h + pad
            row_h = 0
        placements[pid] = (x, y, tw, th)
        x += tw + pad
        row_h = max(row_h, th)
    ATLAS_H = y + row_h + pad

    atlas = Image.new('RGBA', (ATLAS_W, ATLAS_H), (0, 0, 0, 0))
    for pid, bbox, tex in items:
        px, py, tw, th = placements[pid]
        atlas.paste(tex, (px, py))

    buf = io.BytesIO()
    atlas.save(buf, format='PNG', optimize=True)
    data_uri = 'data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode('ascii')

    specs = _part_specs()
    parts = []
    for pid, bbox, tex in items:
        left, top, right, bottom = bbox
        px, py, tw, th = placements[pid]
        cx = (left + right) / 2.0
        cy = (top + bottom) / 2.0
        parts.append({
            'id': pid,
            'color': [1, 1, 1, 1],
            'width': right - left,
            'height': bottom - top,
            'transform': {'x': round(cx - CANVAS / 2, 3), 'y': round(CANVAS / 2 - cy, 3)},
            'order': specs[pid]['order'],
            'bindings': specs[pid]['bindings'],
            'texture': {
                'index': 0,
                'uv': {
                    'x': px / ATLAS_W,
                    'y': py / ATLAS_H,
                    'width': tw / ATLAS_W,
                    'height': th / ATLAS_H,
                },
            },
            'deformer': specs[pid]['deformer'],
        })

    neck_x = 560 - CANVAS / 2
    neck_y = CANVAS / 2 - 840

    deformers = [
        {
            'id': 'bodyDeformer',
            'pivot': {'x': 0, 'y': -330},
            'bindings': [
                _binding('ParamBodyAngleZ', 'rotate', 5, -5),
                _binding('ParamBodyAngleY', 'translateY', -10, 10),
                _binding('ParamBodyAngleX', 'translateX', -10, 10),
                _binding('ParamBreath', 'translateY', 0, 5),
            ],
        },
        {
            'id': 'headDeformer',
            'parent': 'bodyDeformer',
            'pivot': {'x': round(neck_x, 3), 'y': round(neck_y, 3)},
            'bindings': [
                _binding('ParamAngleZ', 'rotate', 8, -8),
                _binding('ParamAngleX', 'translateX', -18, 18),
                _binding('ParamAngleY', 'translateY', -12, 12),
                _binding('ParamBreath', 'translateY', 0, 3),
            ],
        },
    ]

    physics = [
        {
            'id': 'hairSway',
            'inputs': [
                {'parameter': 'ParamAngleX', 'weight': 1, 'mode': 'lag'},
                {'parameter': 'ParamAmbientSway', 'weight': 0.25},
            ],
            'output': {'parameter': 'ParamHairSwayX', 'scale': 14},
            'mass': 1, 'stiffness': 77, 'damping': 7,
        },
        {
            'id': 'hairTilt',
            'input': {'parameter': 'ParamAngleZ', 'weight': 1, 'mode': 'lag'},
            'output': {'parameter': 'ParamHairSwayZ', 'scale': 9},
            'mass': 1, 'stiffness': 77, 'damping': 7,
        },
        {
            'id': 'hairBack',
            'inputs': [
                {'parameter': 'ParamAngleX', 'weight': 1, 'mode': 'lag'},
                {'parameter': 'ParamAngleZ', 'weight': 0.4, 'mode': 'lag'},
                {'parameter': 'ParamAmbientSway', 'weight': 1.73, 'mode': 'lag'},
            ],
            'output': {'parameter': 'ParamHairBackSway', 'scale': 7},
            'mass': 1, 'stiffness': 32, 'damping': 4.5,
        },
    ]

    expressions = [
        {
            'id': 'smile',
            'description': 'Smiling and pleased: warm, friendly, content. For greetings, thanks, agreement and gentle happiness.',
            'fadeIn': 0.12,
            'parameters': [
                {'parameter': 'ParamMouthSmile', 'value': 1, 'blend': 'overwrite'},
                {'parameter': 'ParamMouthForm', 'value': 0.4, 'blend': 'add'},
                {'parameter': 'ParamBrowLY', 'value': 0.25, 'blend': 'add'},
                {'parameter': 'ParamBrowRY', 'value': 0.25, 'blend': 'add'},
            ],
        },
        {
            'id': 'laugh',
            'description': 'Laughing, eyes shut and mouth open: delighted, amused. For jokes, playfulness and big joy.',
            'fadeIn': 0.12, 'fadeOut': 0.2,
            'parameters': [
                {'parameter': 'ParamEyeLOpen', 'value': 0, 'blend': 'multiply'},
                {'parameter': 'ParamEyeROpen', 'value': 0, 'blend': 'multiply'},
                {'parameter': 'ParamEyeLSmile', 'value': 1, 'blend': 'add'},
                {'parameter': 'ParamEyeRSmile', 'value': 1, 'blend': 'add'},
                {'parameter': 'ParamMouthSmile', 'value': 1, 'blend': 'overwrite'},
                {'parameter': 'ParamMouthOpenY', 'value': 0, 'blend': 'overwrite'},
                {'parameter': 'ParamMouthForm', 'value': 1, 'blend': 'add'},
                {'parameter': 'ParamBrowLY', 'value': 0.4, 'blend': 'add'},
                {'parameter': 'ParamBrowRY', 'value': 0.4, 'blend': 'add'},
                {'parameter': 'ParamEyeSetLaugh', 'value': 1, 'blend': 'overwrite'},
            ],
        },
        {
            'id': 'angry',
            'description': 'Angry or annoyed, frowning. For irritation, frustration, indignation or scolding.',
            'fadeIn': 0.12,
            'parameters': [
                {'parameter': 'ParamBrowLY', 'value': -0.5, 'blend': 'add'},
                {'parameter': 'ParamBrowRY', 'value': -0.5, 'blend': 'add'},
                {'parameter': 'ParamBrowLAngle', 'value': 0.8, 'blend': 'add'},
                {'parameter': 'ParamBrowRAngle', 'value': -0.8, 'blend': 'add'},
                {'parameter': 'ParamMouthForm', 'value': -0.9, 'blend': 'add'},
                {'parameter': 'ParamMouthFrown', 'value': 1, 'blend': 'overwrite'},
                {'parameter': 'ParamEyeSetSqueeze', 'value': 1, 'blend': 'overwrite'},
            ],
        },
        {
            'id': 'sad',
            'description': 'Sad or disappointed, downcast. For sorrow, regret, apology or sympathy.',
            'fadeIn': 0.12,
            'parameters': [
                {'parameter': 'ParamBrowLY', 'value': 0.35, 'blend': 'add'},
                {'parameter': 'ParamBrowRY', 'value': 0.35, 'blend': 'add'},
                {'parameter': 'ParamBrowLAngle', 'value': -0.8, 'blend': 'add'},
                {'parameter': 'ParamBrowRAngle', 'value': 0.8, 'blend': 'add'},
                {'parameter': 'ParamMouthForm', 'value': -0.8, 'blend': 'add'},
                {'parameter': 'ParamMouthFrown', 'value': 1, 'blend': 'overwrite'},
            ],
        },
        {
            'id': 'surprised',
            'description': 'Surprised, mouth dropped open: startled, amazed. For shock, sudden news or disbelief.',
            'fadeIn': 0.12, 'fadeOut': 0.2,
            'parameters': [
                {'parameter': 'ParamBrowLY', 'value': 0.8, 'blend': 'add'},
                {'parameter': 'ParamBrowRY', 'value': 0.8, 'blend': 'add'},
                {'parameter': 'ParamMouthOpenY', 'value': 0.9, 'blend': 'overwrite'},
                {'parameter': 'ParamEyeSetSurprised', 'value': 1, 'blend': 'overwrite'},
            ],
        },
        {
            'id': 'nervous',
            'description': 'Nervous or worried: uneasy, tense, unsure. For a risky choice, waiting on an outcome or a close call ahead.',
            'fadeIn': 0.12,
            'parameters': [
                {'parameter': 'ParamBrowLY', 'value': 0.3, 'blend': 'add'},
                {'parameter': 'ParamBrowRY', 'value': 0.3, 'blend': 'add'},
                {'parameter': 'ParamBrowLAngle', 'value': -0.6, 'blend': 'add'},
                {'parameter': 'ParamBrowRAngle', 'value': 0.6, 'blend': 'add'},
                {'parameter': 'ParamMouthForm', 'value': -0.6, 'blend': 'add'},
                {'parameter': 'ParamMouthFrown', 'value': 0.6, 'blend': 'overwrite'},
                {'parameter': 'ParamEyeBallX', 'value': 0.45, 'blend': 'add'},
                {'parameter': 'ParamEyeBallY', 'value': -0.2, 'blend': 'add'},
            ],
        },
    ]

    motions = {
        'Nod': [{
            'description': 'Nods yes: agreement, acknowledgement, understanding.',
            'duration': 1,
            'curves': [{'parameter': 'ParamAngleY', 'keys': [[0, 0], [0.3, -18], [0.6, 4], [0.8, -1], [1, 0]]}],
        }],
        'Shake': [{
            'description': 'Shakes the head no: disagreement, refusal, disbelief.',
            'duration': 1.2,
            'curves': [{'parameter': 'ParamAngleX', 'keys': [[0, 0], [0.2, -18], [0.45, 18], [0.7, -16], [0.95, 10], [1.2, 0]]}],
        }],
        'Tilt': [{
            'description': 'Tilts the head to one side and back: curiosity, puzzlement, a question.',
            'duration': 1.4,
            'curves': [{'parameter': 'ParamAngleZ', 'keys': [[0, 0], [0.35, 12], [1, 12], [1.4, 0]]}],
        }],
        'Flinch': [{
            'description': 'Flinches back in a short start: a sudden scare, a jolt, something going wrong at once.',
            'duration': 0.7,
            'curves': [
                {'parameter': 'ParamAngleY', 'keys': [[0, 0], [0.08, 8], [0.3, 5], [0.7, 0]]},
                {'parameter': 'ParamBodyAngleY', 'keys': [[0, 0], [0.08, 4], [0.3, 2], [0.7, 0]]},
            ],
        }],
        'Bounce': [{
            'description': 'Bounces twice with excitement: cheering, celebrating, a win or big joy.',
            'duration': 1,
            'curves': [
                {'parameter': 'ParamBodyAngleY', 'keys': [[0, 0], [0.15, 6], [0.3, 0], [0.45, 6], [0.6, 0], [1, 0]]},
                {'parameter': 'ParamAngleY', 'keys': [[0, 0], [0.18, 6], [0.33, -2], [0.48, 6], [0.63, -2], [1, 0]]},
            ],
        }],
        'Droop': [{
            'description': 'Droops the head and slumps, then slowly recovers: defeat, disappointment, a deflated sigh.',
            'duration': 2.4,
            'curves': [
                {'parameter': 'ParamAngleY', 'keys': [[0, 0], [0.5, -20], [1.6, -18], [2.4, 0]]},
                {'parameter': 'ParamAngleZ', 'keys': [[0, 0], [0.5, 4], [1.6, 4], [2.4, 0]]},
                {'parameter': 'ParamBodyAngleY', 'keys': [[0, 0], [0.6, -4], [1.6, -4], [2.4, 0]]},
            ],
        }],
    }

    loops = {
        'Idle': [{
            'description': 'Resting: a slow gentle sway of the shoulders while the idle breath, blink and gaze run.',
            'duration': 9,
            'curves': [
                {'parameter': 'ParamBodyAngleY', 'keys': [[0, 0], [2.2, 1.6], [4.5, 0], [6.8, -1.2], [9, 0]]},
                {'parameter': 'ParamBodyAngleZ', 'keys': [[0, 0], [2.6, 1.2], [5.4, -0.6], [9, 0]]},
            ],
        }],
        'Thinking': [{
            'description': 'Thinking it over, looking up and aside with the head tilted: pondering, recalling, working something out.',
            'duration': 9,
            'curves': [
                {'parameter': 'ParamAngleX', 'keys': [[0, 9], [3.5, 11], [9, 9]]},
                {'parameter': 'ParamAngleY', 'keys': [[0, 5], [5, 7], [9, 5]]},
                {'parameter': 'ParamAngleZ', 'keys': [[0, -6], [4.5, -8], [9, -6]]},
                {'parameter': 'ParamEyeBallX', 'keys': [[0, 0.55], [4, 0.65], [9, 0.55]]},
                {'parameter': 'ParamEyeBallY', 'keys': [[0, 0.45], [5.5, 0.55], [9, 0.45]]},
            ],
        }],
        'Listening': [{
            'description': 'Listening with the head tilted a little, nodding along now and then: attentive, taking it in.',
            'duration': 18,
            'curves': [
                {'parameter': 'ParamAngleY', 'keys': [[0, 0], [2.2, 1], [3.6, 0.6], [3.9, -5], [4.2, 1.2], [4.5, 0], [5.8, 0.8], [8, 0.2], [10, 1.2], [13.2, 0.5], [13.5, -5], [13.8, 0.8], [14.1, -3], [14.4, 1], [14.8, 0.2], [16.5, 0.8], [18, 0]]},
                {'parameter': 'ParamAngleZ', 'keys': [[0, 7.8], [2.4, 10.4], [4.8, 8.5], [7.5, 10.8], [10, 8.2], [13, 11.1], [15.6, 8.8], [18, 7.8]]},
            ],
        }],
    }

    return {
        'version': 1,
        'name': 'dazai',
        'generator': {'tool': 'dazai_model.py@0.3.1'},
        'canvas': {'width': CANVAS, 'height': CANVAS},
        'parameters': [
            {'id': pid, 'name': name, 'min': lo, 'max': hi, 'default': d}
            for pid, name, lo, hi, d in PARAMETERS
        ],
        'textures': [{'source': data_uri}],
        'parts': parts,
        'deformers': deformers,
        'physics': physics,
        'expressions': expressions,
        'motions': motions,
        'loops': loops,
    }


def main():
    if len(sys.argv) < 3:
        print('usage: dazai_model.py <mascot_dir> <out.iki>')
        return 2
    src = Path(sys.argv[1])
    out = Path(sys.argv[2])
    layers = build_layers(src)
    model = build_model(layers)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(model, separators=(',', ':')), encoding='utf-8')
    print(f'wrote {out} ({out.stat().st_size} bytes): {len(model["parts"])} parts, '
          f'{len(model["textures"])} texture, {len(model["expressions"])} expressions, '
          f'{len(model["motions"])} motions, {len(model["loops"])} loops')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
