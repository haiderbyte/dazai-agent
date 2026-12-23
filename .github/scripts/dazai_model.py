from __future__ import annotations
import base64
import io
import json
import math
import sys
from pathlib import Path
from PIL import Image, ImageDraw
from dazai_art import W, H, CX, CY, _c, NECK_PIVOT_ART, EYE_SET_PARAMS, HIDE_BY_MOUTH, VOWEL_PARAMS, build_layers

PARAMETERS = [
    ("ParamAngleX", "Head Angle X", -30, 30, 0),
    ("ParamAngleY", "Head Angle Y", -30, 30, 0),
    ("ParamAngleZ", "Head Angle Z", -30, 30, 0),
    ("ParamBreath", "Breath", 0, 1, 0),
    ("ParamEyeLOpen", "Eye L Open", 0, 1.25, 1),
    ("ParamEyeROpen", "Eye R Open", 0, 1.25, 1),
    ("ParamEyeLSmile", "Eye L Smile", 0, 1, 0),
    ("ParamEyeRSmile", "Eye R Smile", 0, 1, 0),
    ("ParamEyeBallX", "Gaze X", -1, 1, 0),
    ("ParamEyeBallY", "Gaze Y", -1, 1, 0),
    ("ParamEyeSparkle", "Eye Sparkle", 0, 1, 0),
    ("ParamMouthOpenY", "Mouth Open", 0, 1, 0),
    ("ParamMouthForm", "Mouth Form", -1, 1, 0),
    ("ParamMouthNeutral", "Mouth Neutral", 0, 1, 1),
    ("ParamMouthSmile", "Mouth Smile", 0, 1, 0),
    ("ParamMouthFrown", "Mouth Frown", 0, 1, 0),
    ("ParamMouthLaugh", "Mouth Laugh", 0, 1, 0),
    ("ParamMouthA", "Mouth A", 0, 1, 0),
    ("ParamMouthI", "Mouth I", 0, 1, 0),
    ("ParamMouthU", "Mouth U", 0, 1, 0),
    ("ParamMouthE", "Mouth E", 0, 1, 0),
    ("ParamMouthO", "Mouth O", 0, 1, 0),
    ("ParamBrowLY", "Brow L Y", -1, 1, 0),
    ("ParamBrowLAngle", "Brow L Angle", -1, 1, 0),
    ("ParamBrowRY", "Brow R Y", -1, 1, 0),
    ("ParamBrowRAngle", "Brow R Angle", -1, 1, 0),
    ("ParamBrowTalk", "Brow Talk", 0, 1, 0),
    ("ParamHairSwayX", "Hair Sway X", -20, 20, 0),
    ("ParamHairSwayZ", "Hair Sway Z", -20, 20, 0),
    ("ParamHairBackSway", "Hair Back Sway", -20, 20, 0),
    ("ParamAmbientSway", "Ambient Sway", -1, 1, 0),
    ("ParamEyeSetSqueeze", "Eye Set Squeeze", 0, 1, 0),
    ("ParamEyeSetLaugh", "Eye Set Laugh", 0, 1, 0),
    ("ParamEyeSetSurprised", "Eye Set Surprised", 0, 1, 0),
]

LAYER_ORDER = {
    "hair_back": 0, "neck": 2, "face": 5,
    "eye_L_white": 6, "eye_L_iris": 7, "eye_L_highlight": 8, "eye_L_glint": 9,
    "eye_R_white": 10, "eye_R_iris": 11, "eye_R_highlight": 12, "eye_R_glint": 13,
    "lid_L": 14, "lid_R": 15, "brow_L": 16, "brow_R": 17,
    "mouth_neutral": 20, "mouth_smile": 21, "mouth_frown": 22, "mouth_open": 23,
    "mouth_open_A": 24, "mouth_open_I": 25, "mouth_open_U": 26, "mouth_open_E": 27,
    "mouth_open_O": 28, "mouth_laugh": 29, "hair_front": 32,
}

def _binding(param, channel, frm, to):
    return {"parameter": param, "channel": channel, "from": frm, "to": to}

def _part_specs():
    specs = {}

    def add(pid, deformer, bindings):
        specs[pid] = {"order": LAYER_ORDER[pid], "deformer": deformer, "bindings": bindings}

    add("hair_back", "headDeformer", [
        _binding("ParamHairBackSway", "translateX", -9, 9),
        _binding("ParamHairSwayZ", "rotate", -4, 4),
    ])
    add("neck", None, [])
    add("face", "headDeformer", [])
    for tag, open_param in (("L", "ParamEyeLOpen"), ("R", "ParamEyeROpen")):
        add(f"eye_{tag}_white", "headDeformer", [
            _binding(open_param, "scaleY", 0.06, 1),
            _binding(open_param, "translateY", -1.5, 0),
            *[_binding(p, "opacity", 1, 0) for p in EYE_SET_PARAMS[1:]],
        ])
        add(f"eye_{tag}_iris", "headDeformer", [
            _binding("ParamEyeBallX", "translateX", -6, 6),
            _binding("ParamEyeBallY", "translateY", -4, 4),
            _binding(open_param, "scaleY", 0.06, 1),
            _binding(open_param, "translateY", -1.5, 0),
            *[_binding(p, "opacity", 1, 0) for p in EYE_SET_PARAMS[1:]],
        ])
        add(f"eye_{tag}_highlight", "headDeformer", [
            _binding("ParamEyeBallX", "translateX", -6, 6),
            _binding("ParamEyeBallY", "translateY", -4, 4),
            _binding(open_param, "scaleY", 0.06, 1),
            *[_binding(p, "opacity", 1, 0) for p in EYE_SET_PARAMS[1:]],
        ])
        add(f"eye_{tag}_glint", "headDeformer", [
            _binding("ParamEyeSparkle", "opacity", 0, 1),
            _binding(open_param, "opacity", 0, 1),
            _binding("ParamEyeSparkle", "scaleX", 0.6, 1.15),
            _binding("ParamEyeSparkle", "scaleY", 0.6, 1.15),
            _binding("ParamEyeBallX", "translateX", -6, 6),
            _binding("ParamEyeBallY", "translateY", -4, 4),
        ])
        add(f"lid_{tag}", "headDeformer", [
            _binding(open_param, "opacity", 1, 0),
            _binding("ParamEyeSetLaugh", "opacity", 0, 1),
            _binding("ParamEyeSetSurprised", "opacity", 1, 0),
        ])
    add("brow_L", "headDeformer", [
        _binding("ParamBrowLY", "translateY", -10, 10),
        _binding("ParamBrowTalk", "translateY", 0, 7),
        _binding("ParamBrowLAngle", "rotate", -12, 12),
    ])
    add("brow_R", "headDeformer", [
        _binding("ParamBrowRY", "translateY", -10, 10),
        _binding("ParamBrowTalk", "translateY", 0, 7),
        _binding("ParamBrowRAngle", "rotate", -12, 12),
    ])
    hide_others = [_binding(p, "opacity", 1, 0) for p in HIDE_BY_MOUTH if p != "ParamMouthOpenY"]
    hide_vowels = [_binding(p, "opacity", 1, 0) for p in VOWEL_PARAMS]
    add("mouth_neutral", "headDeformer", [
        _binding("ParamMouthNeutral", "opacity", 0, 1),
        _binding("ParamMouthOpenY", "opacity", 1, 0),
        *hide_others, *hide_vowels,
    ])
    add("mouth_smile", "headDeformer", [
        _binding("ParamMouthSmile", "opacity", 0, 1),
        _binding("ParamMouthOpenY", "opacity", 1, 0),
        _binding("ParamMouthFrown", "opacity", 1, 0),
        _binding("ParamMouthLaugh", "opacity", 1, 0),
        *hide_vowels,
    ])
    add("mouth_frown", "headDeformer", [
        _binding("ParamMouthFrown", "opacity", 0, 1),
        _binding("ParamMouthOpenY", "opacity", 1, 0),
        _binding("ParamMouthSmile", "opacity", 1, 0),
        _binding("ParamMouthLaugh", "opacity", 1, 0),
        *hide_vowels,
    ])
    add("mouth_laugh", "headDeformer", [
        _binding("ParamMouthLaugh", "opacity", 0, 1),
        _binding("ParamMouthOpenY", "opacity", 1, 0),
    ])
    add("mouth_open", "headDeformer", [
        _binding("ParamMouthOpenY", "opacity", 0, 1),
        _binding("ParamMouthLaugh", "opacity", 1, 0),
        _binding("ParamMouthOpenY", "scaleY", 0.35, 1),
        _binding("ParamMouthOpenY", "translateY", 2, 0),
        *hide_vowels,
    ])
    for vowel, param in zip(("A", "I", "U", "E", "O"), VOWEL_PARAMS):
        add(f"mouth_open_{vowel}", "headDeformer", [
            _binding(param, "opacity", 0, 1),
            _binding(param, "scaleY", 0.55, 1),
            _binding("ParamMouthOpenY", "opacity", 1, 0),
            _binding("ParamMouthLaugh", "opacity", 1, 0),
        ])
    add("hair_front", "headDeformer", [
        _binding("ParamHairSwayX", "translateX", -6, 6),
        _binding("ParamHairSwayZ", "rotate", -6, 6),
        _binding("ParamAmbientSway", "translateX", -2.5, 2.5),
    ])
    return specs

def _deformers():
    px, py = _c(*NECK_PIVOT_ART)
    return [{
        "kind": "matrix",
        "id": "headDeformer",
        "pivot": {"x": round(px - CX, 1), "y": round(CY - py, 1)},
        "bindings": [
            _binding("ParamAngleZ", "rotate", 8, -8),
            _binding("ParamAngleX", "translateX", -22, 22),
            _binding("ParamAngleY", "translateY", -14, 14),
            _binding("ParamBreath", "translateY", 0, 3),
        ],
    }]

def _physics():
    return [
        {
            "id": "hairSway",
            "inputs": [
                {"parameter": "ParamAngleX", "weight": 1, "mode": "lag"},
                {"parameter": "ParamAmbientSway", "weight": 0.25},
            ],
            "output": {"parameter": "ParamHairSwayX", "scale": 14},
            "mass": 1, "stiffness": 77, "damping": 7,
        },
        {
            "id": "hairTilt",
            "input": {"parameter": "ParamAngleZ", "weight": 1, "mode": "lag"},
            "output": {"parameter": "ParamHairSwayZ", "scale": 9},
            "mass": 1, "stiffness": 77, "damping": 7,
        },
        {
            "id": "hairBack",
            "inputs": [
                {"parameter": "ParamAngleX", "weight": 1, "mode": "lag"},
                {"parameter": "ParamAngleZ", "weight": 0.4, "mode": "lag"},
                {"parameter": "ParamAmbientSway", "weight": 1.73, "mode": "lag"},
            ],
            "output": {"parameter": "ParamHairBackSway", "scale": 7},
            "mass": 1, "stiffness": 32, "damping": 4.5,
        },
    ]

def _p(param, value, blend="add"):
    return {"parameter": param, "value": value, "blend": blend}

def _expressions():
    mouth_n = [("ParamMouthNeutral", 0, "overwrite"), ("ParamMouthOpenY", 0, "overwrite")]
    return [
        {
            "id": "smile",
            "description": "Smiling and pleased: warm, friendly, content. For greetings, thanks, agreement and gentle happiness.",
            "fadeIn": 0.12,
            "parameters": [
                _p("ParamMouthSmile", 1, "overwrite"), _p("ParamMouthNeutral", 0, "overwrite"),
                _p("ParamMouthFrown", 0, "overwrite"), _p("ParamMouthLaugh", 0, "overwrite"),
                _p("ParamMouthOpenY", 0, "overwrite"), _p("ParamBrowLY", 0.25), _p("ParamBrowRY", 0.25),
                _p("ParamEyeLSmile", 0.5, "overwrite"), _p("ParamEyeRSmile", 0.5, "overwrite"),
                _p("ParamEyeSparkle", 0.35, "add"),
            ],
        },
        {
            "id": "laugh",
            "description": "Laughing, eyes shut and mouth open: delighted, amused. For jokes, playfulness and big joy.",
            "fadeIn": 0.12, "fadeOut": 0.2,
            "parameters": [
                _p("ParamMouthLaugh", 1, "overwrite"), _p("ParamMouthNeutral", 0, "overwrite"),
                _p("ParamMouthSmile", 0, "overwrite"), _p("ParamMouthFrown", 0, "overwrite"),
                _p("ParamMouthOpenY", 0, "overwrite"),
                _p("ParamEyeLOpen", 0.06, "overwrite"), _p("ParamEyeROpen", 0.06, "overwrite"),
                _p("ParamEyeLSmile", 1, "overwrite"), _p("ParamEyeRSmile", 1, "overwrite"),
                _p("ParamEyeSetLaugh", 1, "overwrite"), _p("ParamBrowLY", 0.4), _p("ParamBrowRY", 0.4),
                _p("ParamEyeSparkle", 0.5, "add"),
            ],
        },
        {
            "id": "angry",
            "description": "Angry or annoyed, frowning. For irritation, frustration, indignation or scolding.",
            "fadeIn": 0.12,
            "parameters": [
                _p("ParamMouthFrown", 1, "overwrite"), _p("ParamMouthNeutral", 0, "overwrite"),
                _p("ParamMouthSmile", 0, "overwrite"), _p("ParamMouthLaugh", 0, "overwrite"),
                _p("ParamMouthOpenY", 0, "overwrite"),
                _p("ParamBrowLY", -0.5), _p("ParamBrowRY", -0.5),
                _p("ParamBrowLAngle", 0.8), _p("ParamBrowRAngle", -0.8),
                _p("ParamEyeLOpen", 0.72, "overwrite"), _p("ParamEyeROpen", 0.72, "overwrite"),
                _p("ParamEyeSetSqueeze", 1, "overwrite"),
            ],
        },
        {
            "id": "sad",
            "description": "Sad or disappointed, downcast. For sorrow, regret, apology or sympathy.",
            "fadeIn": 0.12,
            "parameters": [
                _p("ParamMouthFrown", 1, "overwrite"), _p("ParamMouthNeutral", 0, "overwrite"),
                _p("ParamMouthSmile", 0, "overwrite"), _p("ParamMouthLaugh", 0, "overwrite"),
                _p("ParamMouthOpenY", 0, "overwrite"),
                _p("ParamBrowLY", 0.35), _p("ParamBrowRY", 0.35),
                _p("ParamBrowLAngle", -0.7), _p("ParamBrowRAngle", 0.7),
                _p("ParamEyeLOpen", 0.75, "multiply"), _p("ParamEyeROpen", 0.75, "multiply"),
            ],
        },
        {
            "id": "surprised",
            "description": "Surprised, mouth dropped open: startled, amazed. For shock, sudden news or disbelief.",
            "fadeIn": 0.12, "fadeOut": 0.2,
            "parameters": [
                _p("ParamMouthOpenY", 0.75, "overwrite"), _p("ParamMouthNeutral", 0, "overwrite"),
                _p("ParamMouthSmile", 0, "overwrite"), _p("ParamMouthFrown", 0, "overwrite"),
                _p("ParamMouthLaugh", 0, "overwrite"),
                _p("ParamBrowLY", 0.8), _p("ParamBrowRY", 0.8),
                _p("ParamEyeLOpen", 1.15, "overwrite"), _p("ParamEyeROpen", 1.15, "overwrite"),
                _p("ParamEyeSetSurprised", 1, "overwrite"), _p("ParamEyeSparkle", 0.6, "add"),
            ],
        },
        {
            "id": "nervous",
            "description": "Nervous or worried: uneasy, tense, unsure. For a risky choice, waiting on an outcome or a close call ahead.",
            "fadeIn": 0.12,
            "parameters": [
                _p("ParamMouthSmile", 0.35, "overwrite"), _p("ParamMouthNeutral", 0, "overwrite"),
                _p("ParamMouthFrown", 0, "overwrite"), _p("ParamMouthLaugh", 0, "overwrite"),
                _p("ParamMouthOpenY", 0, "overwrite"),
                _p("ParamBrowLY", 0.3), _p("ParamBrowRY", 0.3),
                _p("ParamBrowLAngle", -0.6), _p("ParamBrowRAngle", 0.6),
                _p("ParamEyeBallX", 0.45, "overwrite"), _p("ParamEyeBallY", -0.15, "overwrite"),
            ],
        },
        {
            "id": "think",
            "description": "Thinking it over: brows drawn together, gaze up and aside, lips closed. For weighing a question or recalling something.",
            "fadeIn": 0.12,
            "parameters": [
                _p("ParamMouthNeutral", 1, "overwrite"), _p("ParamMouthSmile", 0, "overwrite"),
                _p("ParamMouthFrown", 0, "overwrite"), _p("ParamMouthLaugh", 0, "overwrite"),
                _p("ParamMouthOpenY", 0, "overwrite"),
                _p("ParamBrowLY", 0.35), _p("ParamBrowRY", 0.15),
                _p("ParamBrowLAngle", 0.4), _p("ParamBrowRAngle", -0.2),
                _p("ParamEyeBallX", 0.55, "overwrite"), _p("ParamEyeBallY", 0.5, "overwrite"),
                _p("ParamEyeLOpen", 0.9, "multiply"), _p("ParamEyeROpen", 0.9, "multiply"),
            ],
        },
    ]

def _motions():
    return {
        "Nod": [{
            "description": "Nods yes: agreement, acknowledgement, understanding.",
            "duration": 1,
            "curves": [{"parameter": "ParamAngleY", "keys": [[0, 0], [0.3, -18], [0.6, 4], [0.8, -1], [1, 0]]}],
        }],
        "Shake": [{
            "description": "Shakes the head no: disagreement, refusal, disbelief.",
            "duration": 1.2,
            "curves": [{"parameter": "ParamAngleX", "keys": [[0, 0], [0.2, -18], [0.45, 18], [0.7, -16], [0.95, 10], [1.2, 0]]}],
        }],
        "Tilt": [{
            "description": "Tilts the head to one side and back: curiosity, puzzlement, a question.",
            "duration": 1.4,
            "curves": [
                {"parameter": "ParamAngleZ", "keys": [[0, 0], [0.35, 12], [1, 12], [1.4, 0]]},
                {"parameter": "ParamAngleX", "keys": [[0, 0], [0.35, 4], [1.4, 0]]},
            ],
        }],
        "Flinch": [{
            "description": "Flinches back in a short start: a sudden scare, a jolt, something going wrong at once.",
            "duration": 0.7,
            "curves": [
                {"parameter": "ParamAngleY", "keys": [[0, 0], [0.08, 8], [0.3, 5], [0.7, 0]]},
                {"parameter": "ParamBrowLY", "keys": [[0, 0], [0.08, 0.7], [0.5, 0.4], [0.7, 0]]},
                {"parameter": "ParamBrowRY", "keys": [[0, 0], [0.08, 0.7], [0.5, 0.4], [0.7, 0]]},
                {"parameter": "ParamEyeSparkle", "keys": [[0, 0], [0.08, 0.8], [0.5, 0.2], [0.7, 0]]},
            ],
        }],
        "Bounce": [{
            "description": "Bounces twice with excitement: cheering, celebrating, a win or big joy.",
            "duration": 1,
            "curves": [
                {"parameter": "ParamAngleY", "keys": [[0, 0], [0.18, 8], [0.33, -2], [0.48, 8], [0.63, -2], [1, 0]]},
                {"parameter": "ParamAngleZ", "keys": [[0, 0], [0.18, 4], [0.33, 0], [0.48, 4], [0.63, 0], [1, 0]]},
                {"parameter": "ParamEyeSparkle", "keys": [[0, 0], [0.18, 0.8], [0.5, 0.4], [1, 0]]},
            ],
        }],
        "Droop": [{
            "description": "Droops the head, then slowly recovers: defeat, disappointment, a deflated sigh.",
            "duration": 2.4,
            "curves": [
                {"parameter": "ParamAngleY", "keys": [[0, 0], [0.5, -20], [1.6, -18], [2.4, 0]]},
                {"parameter": "ParamAngleZ", "keys": [[0, 0], [0.5, 4], [1.6, 4], [2.4, 0]]},
                {"parameter": "ParamEyeLOpen", "keys": [[0, 1], [0.5, 0.72], [1.6, 0.75], [2.4, 1]]},
                {"parameter": "ParamEyeROpen", "keys": [[0, 1], [0.5, 0.72], [1.6, 0.75], [2.4, 1]]},
            ],
        }],
        "Perk": [{
            "description": "Perks up: a quick brow raise, a small head lift and an eye glint: attention caught, a hello, curiosity.",
            "duration": 1.2,
            "curves": [
                {"parameter": "ParamBrowTalk", "keys": [[0, 0], [0.16, 1], [0.62, 0.6], [1.2, 0]]},
                {"parameter": "ParamAngleY", "keys": [[0, 0], [0.2, 5], [0.7, 3], [1.2, 0]]},
                {"parameter": "ParamAngleZ", "keys": [[0, 0], [0.2, 4], [0.7, 2], [1.2, 0]]},
                {"parameter": "ParamEyeSparkle", "keys": [[0, 0], [0.16, 0.9], [0.7, 0.3], [1.2, 0]]},
                {"parameter": "ParamEyeLOpen", "keys": [[0, 1], [0.16, 1.1], [1.2, 1]]},
                {"parameter": "ParamEyeROpen", "keys": [[0, 1], [0.16, 1.1], [1.2, 1]]},
            ],
        }],
    }

def _loops():
    return {
        "Idle": [{
            "description": "Resting: a slow gentle sway of the head and hair while the idle breath, blink and gaze run.",
            "duration": 9,
            "curves": [
                {"parameter": "ParamAngleZ", "keys": [[0, 0], [3, 1.4], [6.4, -1.1], [9, 0]]},
                {"parameter": "ParamAngleY", "keys": [[0, 0], [2.2, 1.2], [4.5, 0], [6.8, -1], [9, 0]]},
                {"parameter": "ParamAngleX", "keys": [[0, 0], [2.6, 1.5], [5.4, -1], [9, 0]]},
                {"parameter": "ParamBreath", "keys": [[0, 0], [2.25, 1], [4.5, 0], [6.75, 1], [9, 0]]},
                {"parameter": "ParamAmbientSway", "keys": [[0, 0], [2.4, 0.7], [4.8, 0.1], [7.2, -0.6], [9, 0]]},
            ],
        }],
        "Thinking": [{
            "description": "Thinking it over, looking up and aside with the head tilted: pondering, recalling, working something out.",
            "duration": 9,
            "curves": [
                {"parameter": "ParamAngleX", "keys": [[0, 10], [3.5, 12], [9, 10]]},
                {"parameter": "ParamAngleY", "keys": [[0, 5], [5, 7], [9, 5]]},
                {"parameter": "ParamAngleZ", "keys": [[0, -6], [4.5, -8], [9, -6]]},
                {"parameter": "ParamEyeBallX", "keys": [[0, 0.55], [4, 0.65], [9, 0.55]]},
                {"parameter": "ParamEyeBallY", "keys": [[0, 0.45], [5.5, 0.55], [9, 0.45]]},
                {"parameter": "ParamAmbientSway", "keys": [[0, 0], [4, 0.6], [9, 0]]},
            ],
        }],
        "Listening": [{
            "description": "Listening with the head tilted a little, nodding along now and then: attentive, taking it in.",
            "duration": 18,
            "curves": [
                {"parameter": "ParamAngleY", "keys": [[0, 0], [2.2, 1], [3.6, 0.6], [3.9, -5], [4.2, 1.2], [4.5, 0], [5.8, 0.8], [8, 0.2], [10, 1.2], [13.2, 0.5], [13.5, -5], [13.8, 0.8], [14.1, -3], [14.4, 1], [14.8, 0.2], [16.5, 0.8], [18, 0]]},
                {"parameter": "ParamAngleZ", "keys": [[0, 7.8], [2.4, 10.4], [4.8, 8.5], [7.5, 10.8], [10, 8.2], [13, 11.1], [15.6, 8.8], [18, 7.8]]},
                {"parameter": "ParamAmbientSway", "keys": [[0, 0], [4.5, 0.5], [9, -0.2], [13.5, 0.4], [18, 0]]},
            ],
        }],
        "Talking": [{
            "description": "Talking: small nods, a light head sway, a brow lifting with the voice while speaking.",
            "duration": 12,
            "curves": [
                {"parameter": "ParamAngleY", "keys": [[0, 0], [1.4, 2.2], [2.6, -1.2], [4, 1.8], [5.4, -0.6], [7, 2], [8.6, -1], [10, 1.6], [12, 0]]},
                {"parameter": "ParamAngleZ", "keys": [[0, 1.5], [3, -1.2], [6, 1.8], [9, -1], [12, 1.5]]},
                {"parameter": "ParamAngleX", "keys": [[0, 0], [3, 3], [6, -2], [9, 2], [12, 0]]},
                {"parameter": "ParamBrowTalk", "keys": [[0, 0], [1.2, 0.7], [2, 0.2], [3.4, 0.8], [4.2, 0.1], [5.6, 0.7], [6.4, 0.2], [8, 0.8], [9, 0.1], [10.4, 0.6], [12, 0]]},
                {"parameter": "ParamAmbientSway", "keys": [[0, 0], [3, 0.5], [6, -0.3], [9, 0.4], [12, 0]]},
            ],
        }],
    }

def build_model(layers, atlas_width=448, atlas_scale=0.44):
    specs = _part_specs()
    missing = [pid for pid in specs if pid not in layers]
    if missing:
        raise ValueError(f"missing layers: {missing}")
    items = []
    for pid in specs:
        im = layers[pid]
        bbox = im.split()[3].getbbox()
        if bbox is None:
            raise ValueError(f"layer {pid} is empty")
        left, top, right, bottom = bbox
        tw = max(1, int(round((right - left) * atlas_scale)))
        th = max(1, int(round((bottom - top) * atlas_scale)))
        items.append((pid, bbox, im.crop(bbox).resize((tw, th), Image.LANCZOS)))

    pad = 2
    x, y, row_h = pad, pad, 0
    placements = {}
    for pid, bbox, tex in sorted(items, key=lambda t: -t[2].size[1]):
        tw, th = tex.size
        if x + tw + pad > atlas_width:
            x = pad
            y += row_h + pad
            row_h = 0
        placements[pid] = (x, y, tw, th)
        x += tw + pad
        row_h = max(row_h, th)
    atlas_h = y + row_h + pad
    atlas = Image.new("RGBA", (atlas_width, atlas_h), (0, 0, 0, 0))
    for pid, bbox, tex in items:
        px, py, _, _ = placements[pid]
        atlas.paste(tex, (px, py))
    buf = io.BytesIO()
    atlas.save(buf, format="PNG", optimize=True)
    data_uri = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")

    parts = []
    for pid, bbox, tex in items:
        left, top, right, bottom = bbox
        px, py, tw, th = placements[pid]
        cx, cy = (left + right) / 2.0, (top + bottom) / 2.0
        spec = specs[pid]
        part = {
            "id": pid,
            "color": [1, 1, 1, 1],
            "width": right - left,
            "height": bottom - top,
            "transform": {"x": round(cx - CX, 2), "y": round(CY - cy, 2)},
            "order": spec["order"],
            "bindings": spec["bindings"],
            "texture": {
                "index": 0,
                "uv": {"x": px / atlas_width, "y": py / atlas_h, "width": tw / atlas_width, "height": th / atlas_h},
            },
        }
        if spec["deformer"]:
            part["deformer"] = spec["deformer"]
        parts.append(part)

    return {
        "version": 1,
        "name": "dazai",
        "generator": {"tool": "dazai_model.py@0.4.1"},
        "canvas": {"width": W, "height": H},
        "parameters": [
            {"id": pid, "name": name, "min": lo, "max": hi, "default": d}
            for pid, name, lo, hi, d in PARAMETERS
        ],
        "textures": [{"source": data_uri}],
        "parts": parts,
        "deformers": _deformers(),
        "physics": _physics(),
        "expressions": _expressions(),
        "motions": _motions(),
        "loops": _loops(),
    }

def _lerp_param(v, pmin, pmax, frm, to):
    t = 0.0 if pmax == pmin else (v - pmin) / (pmax - pmin)
    return frm + (to - frm) * min(1.0, max(0.0, t))

def _apply_preset(params, preset):
    p = {q[0]: float(q[4]) for q in PARAMETERS}
    p.update(params)
    if preset == "smile":
        p.update(ParamMouthSmile=1, ParamMouthNeutral=0, ParamBrowLY=0.25, ParamBrowRY=0.25,
                 ParamEyeLSmile=0.5, ParamEyeRSmile=0.5, ParamEyeSparkle=0.35)
    elif preset == "laugh":
        p.update(ParamMouthLaugh=1, ParamMouthNeutral=0, ParamEyeLOpen=0.06, ParamEyeROpen=0.06,
                 ParamEyeSetLaugh=1, ParamBrowLY=0.4, ParamBrowRY=0.4, ParamEyeSparkle=0.5)
    elif preset == "angry":
        p.update(ParamMouthFrown=1, ParamMouthNeutral=0, ParamBrowLY=-0.5, ParamBrowRY=-0.5,
                 ParamBrowLAngle=0.8, ParamBrowRAngle=-0.8, ParamEyeLOpen=0.72, ParamEyeROpen=0.72)
    elif preset == "surprised":
        p.update(ParamMouthOpenY=0.75, ParamMouthNeutral=0, ParamBrowLY=0.8, ParamBrowRY=0.8,
                 ParamEyeLOpen=1.15, ParamEyeROpen=1.15, ParamEyeSparkle=0.6)
    elif preset == "sad":
        p.update(ParamMouthFrown=1, ParamMouthNeutral=0, ParamBrowLY=0.35, ParamBrowRY=0.35,
                 ParamBrowLAngle=-0.7, ParamBrowRAngle=0.7, ParamEyeLOpen=0.75, ParamEyeROpen=0.75)
    elif preset == "think":
        p.update(ParamAngleX=10, ParamAngleY=5, ParamAngleZ=-6, ParamEyeBallX=0.55, ParamEyeBallY=0.45,
                 ParamBrowLY=0.35, ParamBrowLAngle=0.4)
    elif preset == "perk":
        p.update(ParamBrowTalk=1, ParamAngleY=5, ParamAngleZ=4, ParamEyeSparkle=1,
                 ParamEyeLOpen=1.1, ParamEyeROpen=1.1)
    return p

def _render_frame(layers, params):
    specs = _part_specs()
    defs = {d["id"]: d for d in _deformers()}
    ranges = {p[0]: (p[2], p[3]) for p in PARAMETERS}

    def binding_value(b):
        pmin, pmax = ranges[b["parameter"]]
        return _lerp_param(params.get(b["parameter"], 0), pmin, pmax, b["from"], b["to"])

    def deformer_ops(did):
        ops = []
        d = defs.get(did) if did else None
        while d:
            tx = ty = ang = 0.0
            for b in d["bindings"]:
                v = binding_value(b)
                if b["channel"] == "translateX":
                    tx += v
                elif b["channel"] == "translateY":
                    ty += v
                elif b["channel"] == "rotate":
                    ang += v
            ops.append((tx, ty, ang, d["pivot"]["x"], d["pivot"]["y"]))
            d = defs.get(d.get("parent"))
        ops.reverse()
        return ops

    def xf_point(x, y, ops):
        for tx, ty, ang, px, py in ops:
            t = math.radians(ang)
            dx, dy = x - px, y - py
            x = px + dx * math.cos(t) - dy * math.sin(t) + tx
            y = py + dx * math.sin(t) + dy * math.cos(t) + ty
        return x, y

    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    for pid in sorted(layers, key=lambda k: specs[k]["order"]):
        spec = specs[pid]
        alpha_mult, tx, ty, rot, sx, sy = 1.0, 0.0, 0.0, 0.0, 1.0, 1.0
        for b in spec["bindings"]:
            v = binding_value(b)
            ch = b["channel"]
            if ch == "opacity":
                alpha_mult *= min(1.0, max(0.0, v))
            elif ch == "translateX":
                tx += v
            elif ch == "translateY":
                ty += v
            elif ch == "rotate":
                rot += v
            elif ch == "scaleX":
                sx *= v
            elif ch == "scaleY":
                sy *= v
        if alpha_mult <= 0.01:
            continue
        bbox = layers[pid].split()[3].getbbox()
        if not bbox:
            continue
        left, top, right, bottom = bbox
        cx, cy = (left + right) / 2.0, (top + bottom) / 2.0
        img = layers[pid].crop(bbox)
        if alpha_mult < 0.999:
            img.putalpha(img.split()[3].point(lambda val: int(val * alpha_mult)))
        if abs(sx - 1) > 1e-3 or abs(sy - 1) > 1e-3:
            img = img.resize((max(1, int(round(img.width * sx))), max(1, int(round(img.height * sy)))), Image.LANCZOS)
        ops = deformer_ops(spec["deformer"])
        total_ang = rot + sum(op[2] for op in ops)
        mx1, my1 = xf_point(cx - CX, CY - cy, ops)
        px, py = mx1 + tx + CX, CY - (my1 + ty)
        if abs(total_ang) > 1e-3:
            img = img.rotate(total_ang, resample=Image.BICUBIC, expand=True)
        out.alpha_composite(img, (int(round(px - img.width / 2)), int(round(py - img.height / 2))))
    return out

def render_preview(layers, out_path, atlas_width, atlas_scale):
    model = build_model(layers, atlas_width=atlas_width, atlas_scale=atlas_scale)
    presets = ["neutral", "smile", "laugh", "angry", "surprised", "sad", "think", "perk"]
    cell_w, cell_h, cols = 512, 300, 4
    rows = (len(presets) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * cell_w, rows * cell_h), (236, 240, 242))
    draw = ImageDraw.Draw(sheet)
    for i, preset in enumerate(presets):
        frame = _render_frame(layers, _apply_preset({}, preset))
        fit = min(490.0 / W, 250.0 / H)
        sw, sh = int(round(W * fit)), int(round(H * fit))
        scaled = frame.resize((sw, sh), Image.LANCZOS)
        cell = Image.new("RGB", (cell_w, cell_h), (236, 240, 242))
        cell.paste(scaled, ((cell_w - sw) // 2, 38 + (250 - sh) // 2), scaled)
        gx, gy = (i % cols) * cell_w, (i // cols) * cell_h
        sheet.paste(cell, (gx, gy))
        draw.rectangle([gx, gy, gx + cell_w - 1, gy + cell_h - 1], outline=(205, 212, 216))
        draw.text((gx + 16, gy + 12), f"0.4.1 - {preset}", fill=(40, 48, 52))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, optimize=True)
    print(f"preview: {out_path} ({sheet.size[0]}x{sheet.size[1]})")
    return model

def main():
    if len(sys.argv) < 3:
        print("usage: dazai_model.py <asset_dir> <out.iki> [--preview out.png] [--atlas-width N] [--atlas-scale F]")
        return 2
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    preview, atlas_width, atlas_scale = None, 448, 0.44
    args = sys.argv[3:]
    i = 0
    while i < len(args):
        if args[i] == "--preview":
            preview = Path(args[i + 1]); i += 2
        elif args[i] == "--atlas-width":
            atlas_width = int(args[i + 1]); i += 2
        elif args[i] == "--atlas-scale":
            atlas_scale = float(args[i + 1]); i += 2
        else:
            i += 1
    layers = build_layers(src)
    model = render_preview(layers, preview, atlas_width, atlas_scale) if preview else build_model(layers, atlas_width, atlas_scale)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(model, separators=(",", ":")), encoding="utf-8")
    print(
        f"wrote {out} ({out.stat().st_size} bytes): {len(model['parts'])} parts, "
        f"{len(model['parameters'])} parameters, {len(model['expressions'])} expressions, "
        f"{len(model['motions'])} motions, {len(model['loops'])} loops"
    )
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
