# Credits and licenses — Dazai Agent

Dazai Agent is a private fork of **Hermes Agent** by Nous Research (MIT). The
original project, license and notices stay as they are.

## Iki — animated 2D companion (0.3.0)

The «رفيق دزاي» companion and its floating window render a real animated 2D
character with [Iki](https://github.com/zeikar/iki), the open Live2D
alternative by Zeikar.

- **@ikijs/engine 0.16.0** — MIT, © 2026 Zeikar — WebGL2 runtime that plays
  `.iki` puppet models (blink, breath, gaze, mouth, head turn, hair physics).
- **@ikijs/format 0.15.0** — MIT, © 2026 Zeikar — `.iki` model schema, types,
  loader and validator.
- **Model (`apps/desktop/src/assets/dazai/dazai.iki`)** — the `stella.iki`
  sample from the Iki repository's playground
  (`examples/playground/public/stella.iki`), MIT, © 2026 Zeikar, pinned to
  commit `1868b86e7937707c4daf24e3e67ca1295ef4e730` and downloaded by
  `.github/scripts/dazai_prepare.py`. It is used unmodified as the animated
  companion character ("Stella, made from one picture").

The full MIT license text for Iki is kept beside the model at
`apps/desktop/src/assets/dazai/IKI-LICENSE.txt`.

## Companion behaviours

The 0.2.0 companion behaviours (tray menu, global hotkeys, permission gates,
guardbox, approval window, diagnostics) follow the open-source
[openclaw](https://github.com/openclaw/openclaw-windows-node) desktop companion
ideas (MIT).

## Mascot artwork

The static fallback faces (`mascot_*.jpg`) and Dazai app icon are the owner's
Dazai artwork, fetched from the owner's public `haiderbyte/desktop-agent`
repository.
