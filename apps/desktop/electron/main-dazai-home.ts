// The Dazai home the desktop main process runs against, resolved once at boot.
// Resolving it here also registers it with the file-preview read guard, so the
// home's (and every profile's) credential stores are refused before any IPC
// read can be served.

import { resolveDesktopDazaiHome } from './data-paths'
import { directoryExists } from './fs-probes'
import { setSensitiveDazaiHome } from './hardening'
import { readWindowsUserEnvVar } from './windows-user-env'

export function resolveMainDazaiHome(home: string): string {
  const dazaiHome = resolveDesktopDazaiHome({
    home,
    directoryExists,
    readWindowsHome: (): string | null => readWindowsUserEnvVar('DAZAI_HOME')
  })

  setSensitiveDazaiHome(dazaiHome)

  return dazaiHome
}
