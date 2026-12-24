#!/usr/bin/env python3
"""Apply the Dazai Desktop defaults, assets and 0.5.2 avatar model.

Idempotent: safe to run on every CI job and on a fresh clone. Downloads the
small JPG derivatives of the owner's mascot art from the public
haiderbyte/desktop-agent repo (same art as mula7azati/agent/*), builds the
Dazai `.iki` puppet model from the committed base art
(apps/desktop/src/assets/dazai/dazai_base.png) with
`.github/scripts/dazai_model.py`, then patches the desktop sources in place:

  * apps/desktop/src/assets/dazai/dazai.iki                 (0.5.2 model)
  * apps/desktop/src/i18n/languages.ts                       (Arabic default)
  * apps/desktop/package.json                                (Dazai Agent, 0.5.2)
  * apps/desktop/electron/secret-storage-policy.ts           (DPAPI default)
  * apps/desktop/src/entry.ts                                (mount companion)

Run from the repository root:  python .github/scripts/dazai_prepare.py
"""

from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = "https://raw.githubusercontent.com/haiderbyte/desktop-agent/main/assets/"

MODEL_PATH = "apps/desktop/src/assets/dazai/dazai.iki"
ASSET_DIR = "apps/desktop/src/assets/dazai"

# remote name -> local path
ASSETS = {
    "mascot_happy.jpg": "apps/desktop/src/assets/dazai/mascot_happy.jpg",
    "mascot_sad.jpg": "apps/desktop/src/assets/dazai/mascot_sad.jpg",
    "mascot_cry.jpg": "apps/desktop/src/assets/dazai/mascot_cry.jpg",
    "mascot_angry.jpg": "apps/desktop/src/assets/dazai/mascot_angry.jpg",
    "mascot_think.jpg": "apps/desktop/src/assets/dazai/mascot_think.jpg",
    "mascot_surprised.jpg": "apps/desktop/src/assets/dazai/mascot_surprised.jpg",
    "mascot_laugh.jpg": "apps/desktop/src/assets/dazai/mascot_laugh.jpg",
    "icon_dazai.jpg": "apps/desktop/src/assets/dazai/icon_dazai.jpg",
    "icon.ico": "apps/desktop/assets/icon.ico",
}

ENTRY_OLD = "void bootRenderer(() => import('./main')).catch(showBootFailure)"
ENTRY_NEW = (
    "void bootRenderer(() => import('./main'))\n"
    "  .then(() => import('./dazai-companion/install'))\n"
    "  .then(mod => mod.installDazaiCompanion())\n"
    "  .catch(showBootFailure)"
)

MANIFEST_STAMP = "apps/desktop/src/assets/dazai/dazai.manifest.json"


def fetch_assets() -> list[str]:
    changed: list[str] = []
    for remote, rel in ASSETS.items():
        target = ROOT / rel
        try:
            with urllib.request.urlopen(RAW + remote, timeout=60) as response:
                data = response.read()
        except Exception as exc:  # keep the build going; report clearly
            print(f"WARN: could not download {remote}: {exc}", file=sys.stderr)
            continue
        if not data:
            print(f"WARN: empty download for {remote}", file=sys.stderr)
            continue
        if target.exists() and target.read_bytes() == data:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        changed.append(rel)
    return changed


def build_model() -> list[str]:
    """Build dazai.iki from the committed base art; keep the existing copy on failure."""
    target = ROOT / MODEL_PATH
    src_dir = ROOT / ASSET_DIR
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import dazai_model  # noqa: PLC0415  (same directory as this script)

        layers = dazai_model.build_layers(src_dir)
        model = dazai_model.build_model(layers)
        data = json.dumps(model, separators=(",", ":")).encode("utf-8")
    except Exception as exc:
        print(f"ERROR: could not build dazai.iki: {exc}", file=sys.stderr)
        raise
    if not data or b'"version"' not in data[:128]:
        raise RuntimeError("built dazai.iki does not look like an Iki model")
    required = {
        "hair_back", "hair_front", "face", "neck", "eye_L_white", "eye_R_white",
        "lid_L", "lid_R", "brow_L", "brow_R", "mouth_neutral", "mouth_smile",
        "mouth_frown", "mouth_laugh", "mouth_open",
    }
    present = {part["id"] for part in model["parts"]}
    missing = sorted(required - present)
    if missing:
        raise RuntimeError(f"built dazai.iki is missing layers: {missing}")
    changed: list[str] = []
    if not target.exists() or target.read_bytes() != data:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        changed.append(MODEL_PATH)
    manifest = {
        "generator": "dazai_model.py@0.5.2",
        "parts": len(model["parts"]),
        "parameters": len(model["parameters"]),
        "expressions": [e["id"] for e in model["expressions"]],
        "motions": list(model["motions"]),
        "loops": list(model["loops"]),
    }
    mpath = ROOT / MANIFEST_STAMP
    mtext = json.dumps(manifest, indent=2) + "\n"
    if not mpath.exists() or mpath.read_text(encoding="utf-8") != mtext:
        mpath.parent.mkdir(parents=True, exist_ok=True)
        mpath.write_text(mtext, encoding="utf-8")
        changed.append(MANIFEST_STAMP)
    return changed


def patch_text(rel: str, replacements: list[tuple[str, str]]) -> bool:
    path = ROOT / rel
    if not path.exists():
        print(f"WARN: missing {rel}", file=sys.stderr)
        return False
    text = path.read_text(encoding="utf-8")
    new = text
    for old, repl in replacements:
        if repl in new:
            continue
        if old in new:
            new = new.replace(old, repl, 1)
    if new != text:
        path.write_text(new, encoding="utf-8")
        return True
    return False


def patch_package_json() -> bool:
    path = ROOT / "apps/desktop/package.json"
    if not path.exists():
        return False
    data = json.loads(path.read_text(encoding="utf-8"))
    changed = False
    for key, value in (
        ("name", "dazai-agent"),
        ("productName", "Dazai Agent"),
        ("version", "0.5.2"),
        ("description", "Native desktop shell for Dazai Agent."),
    ):
        if data.get(key) != value:
            data[key] = value
            changed = True
    if changed:
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return changed


def main() -> int:
    changed = fetch_assets()
    changed = changed + build_model()
    if patch_text(
        "apps/desktop/src/i18n/languages.ts",
        [("export const DEFAULT_LOCALE: BundledLocale = 'en'", "export const DEFAULT_LOCALE: BundledLocale = 'ar'")],
    ):
        changed.append("apps/desktop/src/i18n/languages.ts")
    if patch_package_json():
        changed.append("apps/desktop/package.json")
    if patch_text(
        "apps/desktop/electron/secret-storage-policy.ts",
        [
            (
                "return { on: parsed.on === true, migrated: parsed.migrated === true }",
                "return { on: parsed.on === undefined ? process.platform === 'win32' : parsed.on === true, migrated: parsed.migrated === true }",
            ),
            (
                "return { on: false, migrated: false }",
                "return { on: process.platform === 'win32', migrated: false }",
            ),
        ],
    ):
        changed.append("apps/desktop/electron/secret-storage-policy.ts")
    if patch_text("apps/desktop/src/entry.ts", [(ENTRY_OLD, ENTRY_NEW)]):
        changed.append("apps/desktop/src/entry.ts")
    print("changed:" if changed else "already up to date")
    for item in changed:
        print(f"  {item}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
