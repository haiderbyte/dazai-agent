---
sidebar_position: 5
title: "TUI & Desktop from Worktrees"
description: "Run the Ink TUI and Electron desktop app from a git worktree without a full pnpm install per checkout"
---

# TUI & Desktop from Worktrees

The Python core runs fine from any [git worktree](../user-guide/git-worktrees.md) — `cd` in and `dazai` just works. The two TypeScript surfaces do not: `ui-tui/` and `apps/desktop/` each need a populated `node_modules`, and a fresh `pnpm install` per worktree is slow and repeats for every branch you have checked out.

`htui` and `hgui` are two shell helpers that close that gap. Each launches its surface **from the current worktree** while borrowing `node_modules` from one canonical checkout — so a throwaway branch costs a symlink, not an install.

They're developer conveniences, not shipped commands. Drop them in `~/.zshrc`; adapt paths to taste.

## The deps-sharing model

One checkout is the **deps checkout** — the one place you actually run `pnpm install`. Every other worktree links against it, and only re-installs locally when its lockfile diverges (a branch that bumps a dependency must not silently run against stale packages).

```mermaid
flowchart TD
    A[htui / hgui in a worktree] --> B{pnpm-lock.yaml<br/>matches deps checkout?}
    B -- yes --> C[symlink node_modules<br/>from deps checkout]
    B -- no --> D[local pnpm install<br/>in this worktree]
    C --> E[launch surface]
    D --> E
```

Two env vars name the canonical checkout:

| Variable | Meaning |
|----------|---------|
| `DAZAI_MAIN_CHECKOUT` | The deps checkout — where `node_modules` really lives, and whose `.venv/bin/python` runs the backend. |
| `DAZAI_GUI_DEPS_CHECKOUT` | Where the desktop deps (`apps/desktop/node_modules`) live. Defaults to `DAZAI_MAIN_CHECKOUT`; override only if you keep desktop deps elsewhere. |

Neither is read by Dazai itself — they're private to these helpers. The variables Dazai *does* read are covered in [Environment Variables](../reference/environment-variables.md).

## `htui` — TUI from the worktree

The Ink TUI has a dev path already: `dazai --tui --dev` runs the TypeScript sources via `tsx` instead of the prebuilt bundle. `htui` is a one-liner over it that also points the run at the current worktree's `ui-tui/`:

```bash
htui() {
  local root
  root="$(_dazai_root)" || { echo "htui: not in a Dazai checkout" >&2; return 1; }
  ( cd "$root" && PYTHONPATH="$root" \
      "$DAZAI_MAIN_CHECKOUT/.venv/bin/python" -m dazai_cli.main --tui --dev "$@" )
}
```

`--dev` compiles from source, so it links `ui-tui/node_modules` from `DAZAI_MAIN_CHECKOUT` when the root lockfile matches and installs locally otherwise (see [`_dazai_root` / linking helpers](#shared-helpers)).

:::warning[`--dev` and `DAZAI_TUI_DIR` are mutually exclusive]
`DAZAI_TUI_DIR` points Dazai at a *prebuilt* bundle (Nix, system packages), which has no source to hot-reload. If it's set in your shell, `dazai --tui --dev` exits with an error. Run `unset DAZAI_TUI_DIR` before `htui`.
:::

## `hgui` — desktop app from the worktree

The desktop app needs dependencies at both the repo root and `apps/desktop/`, a Vite server, and a Python backend. The stock `pnpm run dev` pins Vite to `5174`; Electron also defaults to CDP port `9222` and takes a single-instance lock on its user-data directory. Changing only the Vite port is not enough to run two desktops.

This **zsh** example gives each launch an explicit slot (`HGUI_SLOT`, default `0`). Use a different slot in each terminal. It uses the [shared helpers](#shared-helpers) below and requires `lsof`:

```bash
hgui() (
  local root deps desktop slot="${HGUI_SLOT:-0}" vite_port cdp_port port
  [[ "$slot" == [0-9] ]] || { print -u2 'hgui: HGUI_SLOT must be 0-9'; return 1; }
  vite_port=$((5174 + slot))
  cdp_port=$((9222 + slot))
  for port in "$vite_port" "$cdp_port"; do
    if lsof -nP -t -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1; then
      print -u2 "hgui: port $port is busy; choose another HGUI_SLOT"
      return 1
    fi
  done

  root="$(_dazai_root)" || { print -u2 'hgui: not in a Dazai checkout'; return 1; }
  deps="${DAZAI_GUI_DEPS_CHECKOUT:-$DAZAI_MAIN_CHECKOUT}"
  desktop="$root/apps/desktop"

  if cmp -s "$root/pnpm-lock.yaml" "$deps/pnpm-lock.yaml"; then
    _dazai_link_deps "$desktop" "$deps/apps/desktop" || return 1
    _dazai_link_deps "$root" "$deps" || return 1
  else
    ( cd "$root" && pnpm install --frozen-lockfile ) || return 1
  fi

  cd "$desktop" || return 1
  export PATH="$desktop/node_modules/.bin:$root/node_modules/.bin:$PATH"
  export DAZAI_DESKTOP_DAZAI_ROOT="$root"
  export DAZAI_DESKTOP_PYTHON="$DAZAI_MAIN_CHECKOUT/.venv/bin/python"
  export DAZAI_DESKTOP_CWD="$root"
  export DAZAI_DESKTOP_DEV_SERVER="http://127.0.0.1:$vite_port"
  export DAZAI_DESKTOP_CDP_PORT="$cdp_port"
  export DAZAI_DESKTOP_USER_DATA_DIR="${XDG_CACHE_HOME:-$HOME/.cache}/dazai-hgui/slot-$slot"
  # A userData override would otherwise also relocate the agent's home.
  export DAZAI_HOME="${DAZAI_HOME:-$HOME/.dazai}"
  export XCURSOR_SIZE=24

  # Mirror the dev scripts, replacing their fixed ports. No repo edits needed.
  concurrently -k -n "vite,electron" \
    "node scripts/assert-root-install.mjs && pnpm run clean:renderer && vite --host 127.0.0.1 --port $vite_port --strictPort" \
    "tsc --build tsconfig.electron.json && wait-on http://127.0.0.1:$vite_port && node scripts/bundle-electron-main.mjs --dev && electron ."
)
```

For example, after setting `DAZAI_MAIN_CHECKOUT` and sourcing the helpers:

```bash
# Terminal 1: main checkout
cd "$DAZAI_MAIN_CHECKOUT"
HGUI_SLOT=0 hgui

# Terminal 2: an existing worktree
cd /path/to/dazai-worktree
HGUI_SLOT=1 hgui
```

Slot `0` uses ports `5174`/`9222`; slot `1` uses `5175`/`9223`. Slots are caller-assigned, not atomically reserved: always use distinct slots for simultaneous starts. Busy ports are rejected, never evicted. Use separate checkouts for separate builds because launches in the same checkout still share build outputs.

| Variable | Role in `hgui` |
|----------|----------------|
| `HGUI_SLOT` | Helper-only slot number, `0`–`9`; not a Dazai setting. |
| `DAZAI_DESKTOP_DAZAI_ROOT` | Runs the backend from this worktree, not the packaged/PATH runtime. |
| `DAZAI_DESKTOP_PYTHON` | Reuses the main checkout's Python environment. Adjust for an installation that uses `venv` rather than `.venv`. |
| `DAZAI_DESKTOP_CWD` | Roots new desktop work in the worktree. |
| `DAZAI_DESKTOP_DEV_SERVER` | Points Electron at this instance's Vite server. |
| `DAZAI_DESKTOP_CDP_PORT` | Gives each instance its own renderer debugging port. |
| `DAZAI_DESKTOP_USER_DATA_DIR` | Separates Electron's single-instance lock, browser storage, and desktop preferences. |
| `DAZAI_HOME` | Explicitly preserves the agent home despite the Electron user-data override. |

Each slot starts with fresh desktop preferences and remembers them on later launches. This example does not copy browser storage, saved navigation, or backend ownership from a running app.

:::warning[Separate desktops are not separate agent data]
The default `DAZAI_HOME` is shared: sessions, configuration, credentials, and agents remain the same. Avoid editing the same conversation from both instances. For destructive tests or incompatible database migrations, pass a separate temporary `DAZAI_HOME` and configure that sandbox independently.
:::

Quit the app normally or press Ctrl-C in its launching terminal. `concurrently -k` manages its own child commands, and Electron owns its backend shutdown. Do not add a global `killport`, `pkill electron`, or a sweep of all `serve`/`dashboard --port 0` processes: those can terminate another instance. Remove the old `_dazai_gui_cleanup` trap if replacing an earlier version of this helper.

## Shared helpers

Both functions resolve the enclosing checkout and link deps the same way:

```bash
# The enclosing worktree, verified as a real Dazai checkout.
_dazai_root() {
  local root
  root="$(git rev-parse --show-toplevel 2>/dev/null)" || return 1
  [[ -f "$root/dazai_cli/main.py" && -d "$root/ui-tui" ]] && print -r "$root"
}

# Symlink node_modules from the deps checkout — never over an existing tree.
_dazai_link_deps() {
  local target="${1%/}" source="${2%/}"
  [[ -d "$source/node_modules" ]] || return 1
  [[ -e "$target/node_modules" ]] || ln -s "$source/node_modules" "$target/node_modules"
}
```

:::info[Why link only when locks match]
A symlink to a divergent `node_modules` is worse than no install — the worktree would build against packages its own lockfile never declared. Byte-comparing `pnpm-lock.yaml` is the cheap, exact guard: same lock ⇒ safe to borrow; different lock ⇒ `pnpm install --frozen-lockfile` locally. Vite realpaths symlinks before enforcing `server.fs.allow`, which is why `apps/desktop/vite.config.ts` whitelists the real `node_modules` location.
:::

## See also

- [Git Worktrees](../user-guide/git-worktrees.md) — the isolation model these helpers build on
- [TUI](../user-guide/tui.mdx) — `dazai --tui --dev` and the `DAZAI_TUI_DIR` prebuild path
- [Desktop App](../user-guide/desktop.md) — building from source and the backend resolution ladder
- [`apps/desktop/README.md`](https://github.com/NousResearch/dazai-agent/blob/main/apps/desktop/README.md) — dev server, sandbox script, and packaging
- [Environment Variables](../reference/environment-variables.md) — every `DAZAI_*` variable Dazai reads
