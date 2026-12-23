# Credits and licenses — Dazai Agent

Dazai Agent is a private fork of **Hermes Agent** by Nous Research (MIT). The
original project, license and notices stay as they are.

## Iki — animated 2D companion (0.3.0+)

The «رفيق دزاي» companion and its floating window render a real animated 2D
character with [Iki](https://github.com/zeikar/iki), the open Live2D
alternative by Zeikar.

- **@ikijs/engine 0.16.0** — MIT, © 2026 Zeikar — WebGL2 runtime that plays
  `.iki` puppet models (blink, breath, gaze, mouth, head turn, hair physics).
- **@ikijs/format 0.15.0** — MIT, © 2026 Zeikar — `.iki` model schema, types,
  loader and validator.
- **Model (`apps/desktop/src/assets/dazai/dazai.iki`)** — the owner's own
  Dazai character, built from the Dazai mascot artwork (the calm `mascot_sad`
  face as the base, with eyes, mouths and expression eye sets cut from the
  `mascot_laugh`, `mascot_surprised` and `mascot_angry` faces), and rigged by
  `.github/scripts/dazai_model.py` at prepare time. Until 0.3.0 the file held
  the MIT `stella.iki` sample from the Iki playground; 0.3.1 replaces it with
  Dazai's own character (blink, gaze, lip-sync, brows, hair sway, expressions
  smile / sad / angry / nervous / surprised / laugh, motions Droop / Bounce,
  loops Idle / Thinking / Listening).

The full MIT license text for Iki is kept beside the model at
`apps/desktop/src/assets/dazai/IKI-LICENSE.txt`.

## Companion behaviours

The 0.2.0 companion behaviours (tray menu, global hotkeys, permission gates,
guardbox, approval window, diagnostics) follow the open-source
[openclaw](https://github.com/openclaw/openclaw-windows-node) desktop companion
ideas (MIT).

## Mascot artwork

The static fallback faces (`mascot_*.jpg`), the Dazai character model built
from them, and the Dazai app icon are the owner's Dazai artwork, fetched from
the owner's public `haiderbyte/desktop-agent` repository.
