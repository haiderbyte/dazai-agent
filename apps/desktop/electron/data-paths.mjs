// data-paths.mjs — the pure path-resolution core, shared by the desktop app
// (via data-paths.ts, a typed re-export) and the CI smoke driver (which runs
// under Node's type-stripping and therefore cannot import the app's
// extensionless TypeScript directly). No Electron imports here; only node:path.
//
// Dazai Agent fork: the Windows home is %APPDATA%\DazaiAgent and the POSIX
// home is ~/.dazai-agent (upstream used LOCALAPPDATA\dazai and ~/.dazai).
//
// data-paths.ts re-exports these names and adds the TypeScript-facing
// `DazaiHomeOptions` interface. Keep the two in lockstep: every behavior in
// this file is exercised by data-paths.test.ts through the re-export.

import path from 'node:path'

/** A DAZAI_HOME rooted inside a `profiles/` directory names the profile's
 * parent (the home), not the profile directory itself. */
function normalizeDazaiHomeRoot(dazaiHome, pathModule) {
  if (!dazaiHome) {
    return dazaiHome
  }
  const resolved = pathModule.resolve(String(dazaiHome))
  const parent = pathModule.dirname(resolved)
  if (pathModule.basename(parent).toLowerCase() === 'profiles') {
    return pathModule.dirname(parent)
  }
  return resolved
}

export function platformDefaultDazaiHome(home, env = process.env, platform = process.platform) {
  const suffix = env.DAZAI_DATA_DIR_SUFFIX || ''
  if (platform === 'win32') {
    const base = (env.APPDATA || '').trim() || path.win32.join(home, 'AppData', 'Roaming')
    return path.win32.join(base, 'DazaiAgent') + suffix
  }
  return path.posix.join(home, '.dazai-agent') + suffix
}

export function resolveDesktopUserData(defaultPath, env = process.env) {
  return env.DAZAI_DESKTOP_USER_DATA_DIR
    ? path.resolve(env.DAZAI_DESKTOP_USER_DATA_DIR)
    : defaultPath + (env.DAZAI_DATA_DIR_SUFFIX || '')
}

export function resolveDesktopDazaiHome({ home, env = process.env, platform = process.platform, directoryExists = () => false, readWindowsHome = () => null }) {
  const paths = platform === 'win32' ? path.win32 : path.posix
  if (env.DAZAI_HOME) {
    return normalizeDazaiHomeRoot(env.DAZAI_HOME, paths)
  }
  // Fresh-install rehearsals must not touch the real Dazai home.
  if (env.DAZAI_DESKTOP_USER_DATA_DIR) {
    return paths.join(paths.resolve(env.DAZAI_DESKTOP_USER_DATA_DIR), 'dazai-home')
  }
  if (platform === 'win32' && env.DAZAI_HOME === undefined) {
    // Explorer can miss setx changes. An explicit empty value opts out of that fallback.
    const registryHome = readWindowsHome()
    if (registryHome) {
      return normalizeDazaiHomeRoot(registryHome, paths)
    }
  }
  const defaultHome = platformDefaultDazaiHome(home, env, platform)
  // Keep the legacy migration for ordinary installs, not isolated suffix runs.
  if (platform === 'win32' && !env.DAZAI_DATA_DIR_SUFFIX) {
    const legacy = paths.join(home, '.dazai')
    if (!directoryExists(defaultHome) && directoryExists(legacy)) {
      return legacy
    }
  }
  return defaultHome
}
