import { contextBridge, ipcRenderer, webFrame, webUtils } from 'electron'

import { unwrapCloudSignInIpc } from '../../shared/src/cloud-signin-ipc'

import type { DesktopDefaultProfileChange, DesktopProfileRoute } from './desktop-profile'
import type { GatewayServiceBridge, GatewayServiceStatus } from './gateway-service-types'
import type { HudModifierApi, HudModifierStatus } from './hud-modifier-types'
import { customWindowControlsEnabled } from './window-controls'

// Which translucency the OS can back. Asked synchronously because the renderer
// needs it before its first paint, and answered by main because deciding it
// needs `os.release()` — a sandboxed preload may only require electron, events,
// timers and url, so importing node:os here throws before contextBridge runs
// and takes the ENTIRE bridge down with it (window.dazaiDesktop undefined =>
// "Desktop IPC bridge is unavailable"). No reply means no glass, which degrades
// to an ordinary opaque window rather than a page thinned over nothing.
const translucencySupport = ipcRenderer.sendSync('dazai:translucency:support')
const hudWindowing = ipcRenderer.sendSync('dazai:hud:windowing')
const hudNativeDrag = hudWindowing?.nativeDrag === true

const launchFlags: { localModels?: boolean; assumeFreshInstall?: boolean; launchId?: string } | undefined =
  ipcRenderer.sendSync('dazai:feature-flags')

// Local, sanitized skin payload for the first renderer theme paint. This does
// not wait on `gateway.ready`, so an unreachable remote primary cannot force
// the built-in palette over the skin configured on this machine.
const localSkin = ipcRenderer.sendSync('dazai:skin:local')

// This machine's UI preferences store (#145213), read before the first paint so
// a preference set in another window or in this machine's Webapp paints at once.
const uiPreferencesSnapshot = ipcRenderer.sendSync('dazai:ui-preferences:snapshot')

// Remember notifications even while the renderer is still booting with an old descriptor.
const endedLogins = new Set<string>()
const logoutListeners = new Set<(id: string) => void>()
ipcRenderer.on('dazai:remote-logout', (_event, id) => {
  endedLogins.add(id)
  logoutListeners.forEach(listener => listener(id))
})

contextBridge.exposeInMainWorld('dazaiDesktop', {
  onRemoteLogout: callback => {
    endedLogins.forEach(id => callback(id))
    logoutListeners.add(callback)

    return () => logoutListeners.delete(callback)
  },
  glassSupported: translucencySupport?.glass === true,
  translucencySupported: translucencySupport?.translucency === true,
  // Launch-flag fact: the app was started with --local, so the renderer may
  // show the local-models surfaces. Static for the window's lifetime.
  localModelsEnabled: launchFlags?.localModels === true,
  // Dev-only launch fact: an unpackaged app started with --fresh-install, so
  // onboarding treats this launch as a fresh install. Always false when packaged.
  assumeFreshInstall: launchFlags?.assumeFreshInstall === true,
  // This app launch's id: the same in every window until the app quits.
  launchId: typeof launchFlags?.launchId === 'string' ? launchFlags.launchId : undefined,
  localSkin: localSkin && typeof localSkin === 'object' ? localSkin : null,
  uiPreferences: {
    snapshot: uiPreferencesSnapshot && typeof uiPreferencesSnapshot === 'object' ? uiPreferencesSnapshot : null,
    read: () => ipcRenderer.invoke('dazai:ui-preferences:read'),
    write: payload => ipcRenderer.invoke('dazai:ui-preferences:write', payload),
    onChanged: callback => {
      const listener = (_event, snapshot) => callback(snapshot)
      ipcRenderer.on('dazai:ui-preferences:changed', listener)

      return () => ipcRenderer.removeListener('dazai:ui-preferences:changed', listener)
    }
  },
  getConnection: (profile, opts) => ipcRenderer.invoke('dazai:connection', profile, opts).then(unwrapCloudSignInIpc),
  // Loopback origin that hosts YouTube's player for the file:// renderer.
  getEmbedHostOrigin: () => ipcRenderer.invoke('dazai:embed-host:origin'),
  // Registry-scoped backend resolution: { connectionId, profile } → descriptor.
  getConnectionFor: payload => ipcRenderer.invoke('dazai:connection:for', payload).then(unwrapCloudSignInIpc),
  getProfileRoutes: (profiles, connectionId) =>
    ipcRenderer.invoke('dazai:plugin-profile-routes', profiles, connectionId),
  relayOwnerId: () => ipcRenderer.invoke('dazai:relay-owner-id'),
  revalidateConnection: (opts?: { connectionId?: null | string; force?: boolean; primary?: boolean }) =>
    ipcRenderer.invoke('dazai:connection:revalidate', opts),
  getGatewayWsUrl: (profile, options) =>
    ipcRenderer
      .invoke('dazai:gateway:ws-url', profile, options?.wake ? { wake: true } : undefined)
      .then(unwrapCloudSignInIpc),
  // Registry-scoped fresh WS URL: { connectionId, profile } → result shape of
  // getGatewayWsUrl, minted against that connection's backend.
  getGatewayWsUrlFor: payload => ipcRenderer.invoke('dazai:gateway:ws-url-for', payload).then(unwrapCloudSignInIpc),
  // { connectionId, profile, pluginId, path } → one-use local plugin socket URL, null, or { refused: 'permission' }.
  getPluginWsUrl: payload => ipcRenderer.invoke('dazai:plugin:ws-url', payload),
  // Union agent roster across every registered connection.
  getAgentRoster: () => ipcRenderer.invoke('dazai:agents:roster'),
  // Main → renderer: a source the last enumeration deferred can now be enumerated (a cold-start
  // Dazai Cloud listing resolved and named the machine awake), so a mounted roster re-pulls now
  // instead of waiting for a window focus. Carries no payload: nothing in the registry changed.
  onAgentRosterChanged: callback => {
    const listener = () => callback()
    ipcRenderer.on('dazai:agents:roster-changed', listener)

    return () => ipcRenderer.removeListener('dazai:agents:roster-changed', listener)
  },
  openSessionWindow: (sessionId, opts) => ipcRenderer.invoke('dazai:window:openSession', sessionId, opts),
  openSessionInTerminal: (sessionId, opts) => ipcRenderer.invoke('dazai:window:openInTerminal', sessionId, opts),
  openWindow: (options?: DesktopProfileRoute) => ipcRenderer.invoke('dazai:window:openInstance', options),
  openBrowserWindow: tabId => ipcRenderer.invoke('dazai:window:openBrowser', tabId),
  windowRelay: {
    send: payload => ipcRenderer.send('dazai:window:relay', payload),
    onMessage: callback => {
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on('dazai:window:relay', listener)

      return () => ipcRenderer.removeListener('dazai:window:relay', listener)
    }
  },
  onBrowserPopoutClosed: callback => {
    const listener = (_event, tabId) => callback(tabId)
    ipcRenderer.on('dazai:browser-popout:closed', listener)

    return () => ipcRenderer.removeListener('dazai:browser-popout:closed', listener)
  },
  claimAmbientCue: key => ipcRenderer.invoke('dazai:ambient:claim', key),
  windowControls: {
    custom: customWindowControlsEnabled(),
    minimize: () => ipcRenderer.send('dazai:window-control', 'minimize'),
    toggleMaximize: () => ipcRenderer.send('dazai:window-control', 'toggle-maximize'),
    close: () => ipcRenderer.send('dazai:window-control', 'close')
  },
  wakeIndicator: {
    getState: () => ipcRenderer.invoke('dazai:wake-indicator:get'),
    setState: state => ipcRenderer.send('dazai:wake-indicator:set', state),
    onState: callback => {
      const listener = (_event, state) => callback(state)
      ipcRenderer.on('dazai:wake-indicator:state', listener)

      return () => ipcRenderer.removeListener('dazai:wake-indicator:state', listener)
    }
  },
  chatOnboarding: {
    size: mode => ipcRenderer.send('dazai:window:size', mode)
  },
  petOverlay: {
    // Main renderer → main process: window lifecycle + drag. `request` is
    // `{ bounds, screen }`; resolves with the screen bounds it actually used.
    open: request => ipcRenderer.invoke('dazai:pet-overlay:open', request),
    close: () => ipcRenderer.invoke('dazai:pet-overlay:close'),
    setBounds: bounds => ipcRenderer.send('dazai:pet-overlay:set-bounds', bounds),
    setIgnoreMouse: ignore => ipcRenderer.send('dazai:pet-overlay:ignore-mouse', ignore),
    // Flip the overlay focusable (and focus it) while the composer needs keys.
    setFocusable: focusable => ipcRenderer.send('dazai:pet-overlay:set-focusable', focusable),
    // Main renderer → overlay (forwarded by main): push the latest pet state.
    pushState: payload => ipcRenderer.send('dazai:pet-overlay:state', payload),
    // Overlay → main renderer (forwarded by main): pop back in / composer submit.
    control: payload => ipcRenderer.send('dazai:pet-overlay:control', payload),
    // Overlay subscribes to state pushes.
    onState: callback => {
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on('dazai:pet-overlay:state', listener)

      return () => ipcRenderer.removeListener('dazai:pet-overlay:state', listener)
    },
    // Main renderer subscribes to overlay control messages.
    onControl: callback => {
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on('dazai:pet-overlay:control', listener)

      return () => ipcRenderer.removeListener('dazai:pet-overlay:control', listener)
    }
  },
  // HUD mode: the chrome-free floating chat. A full app renderer (own gateway)
  // sized as a floating bar, so it mounts the real composer. Main owns the
  // window; `onChanged` keeps every window's toggle truthful.
  hud: {
    nativeDrag: hudNativeDrag,
    windowing: {
      clientPlacement: hudWindowing?.clientPlacement !== false,
      controlDrag: hudWindowing?.controlDrag === true,
      nativeDrag: hudNativeDrag,
      solid: hudWindowing?.solid === true,
      workspaceTransfer: hudWindowing?.workspaceTransfer === true
    },
    open: request => ipcRenderer.invoke('dazai:hud:open', request),
    close: () => ipcRenderer.invoke('dazai:hud:close'),
    setIgnoreMouse: ignore => ipcRenderer.send('dazai:hud:ignore-mouse', ignore),
    beginMove: () => ipcRenderer.send('dazai:hud:begin-move'),
    endMove: () => ipcRenderer.send('dazai:hud:end-move'),
    moveBy: delta => ipcRenderer.send('dazai:hud:move-by', delta),
    setWorkspaceTransfer: transferring => ipcRenderer.send('dazai:hud:workspace-transfer', transferring),
    setBounds: bounds => ipcRenderer.send('dazai:hud:set-bounds', bounds),
    resetLayout: () => ipcRenderer.invoke('dazai:hud:reset-layout'),
    // Whether the band covers the window below the bar. Main pairs it with the
    // user's translucency setting to decide the native frost (macOS vibrancy /
    // Windows 11 DWM backdrop) — see hudFrostFor.
    setFrost: showing => ipcRenderer.invoke('dazai:hud:frost', showing),
    // The HUD tells main which session it is on; main hands that back to the
    // app window when the HUD closes, so the app can re-home onto it.
    setSession: sessionId => ipcRenderer.send('dazai:hud:session', sessionId),
    onGoto: callback => {
      const listener = (_event, sessionId) => callback(sessionId)
      ipcRenderer.on('dazai:hud:goto', listener)

      return () => ipcRenderer.removeListener('dazai:hud:goto', listener)
    },
    onChanged: callback => {
      const listener = (_event, state) => callback(state)
      ipcRenderer.on('dazai:hud:changed', listener)

      return () => ipcRenderer.removeListener('dazai:hud:changed', listener)
    },
    // Linux only, and silent elsewhere: where the cursor is, in page
    // coordinates, or null when it has left the window. Stands in for the
    // mousemove that `setIgnoreMouseEvents(true, { forward: true })` delivers on
    // macOS and Windows but not here.
    onCursor: callback => {
      const listener = (_event, point) => callback(point)
      ipcRenderer.on('dazai:hud:cursor', listener)

      return () => ipcRenderer.removeListener('dazai:hud:cursor', listener)
    },
    // Main's game-overlay watch: whether a fullscreen app (a game) is under
    // the HUD, so the renderer can step back to the low-opacity overlay
    // treatment while one owns the screen.
    onGameOverlay: callback => {
      const listener = (_event, state) => callback(state)
      ipcRenderer.on('dazai:hud:game-overlay', listener)

      return () => ipcRenderer.removeListener('dazai:hud:game-overlay', listener)
    }
  },
  hudModifier: {
    getSettings: () => ipcRenderer.invoke('dazai:hud-modifier:settings:get'),
    setEnabled: enabled => ipcRenderer.invoke('dazai:hud-modifier:settings:set', enabled),
    openPermissionSettings: () => ipcRenderer.invoke('dazai:hud-modifier:permission'),
    onStatus: callback => {
      const listener = (_event: Electron.IpcRendererEvent, status: HudModifierStatus) => callback(status)
      ipcRenderer.on('dazai:hud-modifier:status', listener)

      return () => ipcRenderer.removeListener('dazai:hud-modifier:status', listener)
    }
  } satisfies HudModifierApi,
  // macOS native screenshot gesture; captures require a main-issued request.
  screenshot:
    process.platform === 'darwin'
      ? {
          getSettings: () => ipcRenderer.invoke('dazai:screenshot:settings:get'),
          setEnabled: enabled => ipcRenderer.invoke('dazai:screenshot:settings:set', enabled),
          openPermissionSettings: kind => ipcRenderer.invoke('dazai:screenshot:permission', kind),
          capture: requestId => ipcRenderer.invoke('dazai:screenshot:capture', requestId),
          onStatus: callback => {
            const listener = (_event, status) => callback(status)
            ipcRenderer.on('dazai:screenshot:status', listener)

            return () => ipcRenderer.removeListener('dazai:screenshot:status', listener)
          },
          onRequest: callback => {
            const channel = 'dazai:screenshot:request'
            const listener = (_event, requestId) => callback(requestId)

            if (ipcRenderer.listenerCount(channel) === 0) {
              ipcRenderer.send('dazai:screenshot:subscribe', true)
            }

            ipcRenderer.on(channel, listener)

            return () => {
              ipcRenderer.removeListener(channel, listener)

              if (ipcRenderer.listenerCount(channel) === 0) {
                ipcRenderer.send('dazai:screenshot:subscribe', false)
              }
            }
          }
        }
      : undefined,
  // Quick Entry: the global-hotkey mini composer window. Main owns the OS
  // shortcut + the persisted preference; the quick window only captures text
  // and hands it back, and the primary renderer submits it through the normal
  // prompt path.
  quickEntry: {
    getSettings: () => ipcRenderer.invoke('dazai:quick-entry:settings:get'),
    setSettings: patch => ipcRenderer.invoke('dazai:quick-entry:settings:set', patch),
    // Invoke returns the delivery result so the draft is not lost (#85590).
    submit: payload => ipcRenderer.invoke('dazai:quick-entry:submit', payload),
    // Main cannot invoke the primary renderer, so it receives this ack (#85590).
    ackSubmit: (correlationId, result) => ipcRenderer.send('dazai:quick-entry:ack', { correlationId, result }),
    dismiss: () => ipcRenderer.send('dazai:quick-entry:dismiss'),
    // Quick window only: other apps' windows by name, capture of the one picked,
    // and dropping a captured image the user removed before sending.
    listWindows: () => ipcRenderer.invoke('dazai:quick-entry:windows'),
    captureWindow: choiceId => ipcRenderer.invoke('dazai:quick-entry:capture-window', choiceId),
    releaseWindow: attachmentId => ipcRenderer.invoke('dazai:quick-entry:release-window', attachmentId),
    // Primary renderer → main → quick window: gateway connection state + the
    // recent-session options the target picker offers. Main caches the latest
    // payload so a freshly spawned quick window starts from truth.
    pushState: payload => ipcRenderer.send('dazai:quick-entry:state', payload),
    // Quick window subscribes to those pushes.
    onState: callback => {
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on('dazai:quick-entry:state', listener)

      return () => ipcRenderer.removeListener('dazai:quick-entry:state', listener)
    },
    // Main → primary renderer: a submit captured by the quick window.
    onSubmit: callback => {
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on('dazai:quick-entry:submit', listener)

      return () => ipcRenderer.removeListener('dazai:quick-entry:submit', listener)
    },
    // Main → quick window: you were just summoned (reset draft + refocus).
    onShown: callback => {
      const listener = () => callback()
      ipcRenderer.on('dazai:quick-entry:shown', listener)

      return () => ipcRenderer.removeListener('dazai:quick-entry:shown', listener)
    },
    // Main → quick window: the outcome of a submit whose relay already timed
    // out. Delivery is now KNOWN — reconcile the unknown state instead of
    // leaving the user to resend a prompt that may already be delivered.
    onLateResult: callback => {
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on('dazai:quick-entry:late-result', listener)

      return () => ipcRenderer.removeListener('dazai:quick-entry:late-result', listener)
    }
  },
  dazai: {
    getConfig: () => ipcRenderer.invoke('dazai:dazai:config:get'),
    setConfig: patch => ipcRenderer.invoke('dazai:dazai:config:set', patch),
    onConfigChanged: callback => {
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on('dazai:dazai:config-changed', listener)

      return () => ipcRenderer.removeListener('dazai:dazai:config-changed', listener)
    },
    onAction: callback => {
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on('dazai:dazai:action', listener)

      return () => ipcRenderer.removeListener('dazai:dazai:action', listener)
    },
    evaluateCommand: request => ipcRenderer.invoke('dazai:dazai:guardbox:evaluate', request),
    approvalCurrent: () => ipcRenderer.invoke('dazai:dazai:approval:current'),
    approvalDecide: (id, choice) => ipcRenderer.invoke('dazai:dazai:approval:decide', { id, choice }),
    onApprovalRequest: callback => {
      const listener = (_event, request) => callback(request)
      ipcRenderer.on('dazai:dazai:approval-request', listener)

      return () => ipcRenderer.removeListener('dazai:dazai:approval-request', listener)
    },
    diagnostics: () => ipcRenderer.invoke('dazai:dazai:diagnostics'),
    v050State: () => ipcRenderer.invoke('dazai:dazai:v050-state:get'),
    onV050State: callback => {
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on('dazai:dazai:v050-state', listener)

      return () => ipcRenderer.removeListener('dazai:dazai:v050-state', listener)
    },
    openSettings: () => ipcRenderer.invoke('dazai:dazai:open-settings'),
    openCompanion: () => ipcRenderer.invoke('dazai:dazai:companion:open'),
    companionIgnoreMouse: ignore => ipcRenderer.send('dazai:dazai:companion:ignore-mouse', Boolean(ignore)),
    companionMoveBy: delta => ipcRenderer.send('dazai:dazai:companion:move-by', delta),
    companionSay: text => ipcRenderer.send('dazai:dazai:companion:say', text),
    onBubbleText: callback => {
      const listener = (_event, text) => callback(text)
      ipcRenderer.on('dazai:dazai:bubble:text', listener)

      return () => ipcRenderer.removeListener('dazai:dazai:bubble:text', listener)
    },
    bubbleHidden: () => ipcRenderer.send('dazai:dazai:bubble:hidden'),
    newChat: () => ipcRenderer.invoke('dazai:dazai:new-chat'),
    removeApproval: (list, pattern) => ipcRenderer.invoke('dazai:dazai:approvals:remove', { list, pattern }),
    addApproval: (list, pattern) => ipcRenderer.invoke('dazai:dazai:approvals:add', { list, pattern })
  },
  getBootProgress: () => ipcRenderer.invoke('dazai:boot-progress:get'),
  getConnectionConfig: profile => ipcRenderer.invoke('dazai:connection-config:get', profile),
  transferSource: profile => ipcRenderer.invoke('dazai:transfer-source', profile),
  saveConnectionConfig: payload => ipcRenderer.invoke('dazai:connection-config:save', payload),
  applyConnectionConfig: payload => ipcRenderer.invoke('dazai:connection-config:apply', payload),
  testConnectionConfig: payload => ipcRenderer.invoke('dazai:connection-config:test', payload),
  // Plugin SDK host.setProfileBackend / clearProfileBackend: main confirms
  // natively before a plugin's backend serves, or stops serving, a profile.
  setProfileBackend: payload => ipcRenderer.invoke('dazai:profile-backend:set', payload),
  confirmSetProfileBackend: payload => ipcRenderer.invoke('dazai:profile-backend:confirm-set', payload),
  clearProfileBackend: payload => ipcRenderer.invoke('dazai:profile-backend:clear', payload),
  confirmClearProfileBackend: payload => ipcRenderer.invoke('dazai:profile-backend:confirm-clear', payload),
  // Opt-in OS-keychain encryption for stored gateway secrets (default off —
  // see secret-storage-policy.ts). get never touches the OS keychain.
  getSecretStorageEncryption: () => ipcRenderer.invoke('dazai:secret-storage:get'),
  setSecretStorageEncryption: (on: boolean) => ipcRenderer.invoke('dazai:secret-storage:set', on),
  // v2 multi-connection registry: named agent sources (local / remote / cloud / ssh).
  connections: {
    list: () => ipcRenderer.invoke('dazai:connections:list'),
    save: payload => ipcRenderer.invoke('dazai:connections:save', payload),
    remove: id => ipcRenderer.invoke('dazai:connections:remove', id),
    setPrimary: id => ipcRenderer.invoke('dazai:connections:set-primary', id),
    setLaunchMode: mode => ipcRenderer.invoke('dazai:connections:set-launch-mode', mode),
    setLastUsed: id => ipcRenderer.invoke('dazai:connections:set-last-used', id),
    test: id => ipcRenderer.invoke('dazai:connections:test', id),
    updateManaged: id => ipcRenderer.invoke('dazai:connections:update-managed', id),
    // Fan out `dazai update` to every eligible registered connection.
    // Optional excludeIds skips rows the caller updates through another path.
    updateAll: options => ipcRenderer.invoke('dazai:connections:update-all', options),
    // Registry lifecycle push (main → renderer): a connection was removed or
    // materially edited, so secondaries scoped to it must be disposed (and,
    // for edits, re-dialed at the new target).
    onChanged: callback => {
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on('dazai:connections:changed', listener)

      return () => ipcRenderer.removeListener('dazai:connections:changed', listener)
    }
  },
  sshConfigHosts: () => ipcRenderer.invoke('dazai:ssh-config:hosts'),
  sshResolveHost: host => ipcRenderer.invoke('dazai:ssh-config:resolve', host),
  probeConnectionConfig: remoteUrl => ipcRenderer.invoke('dazai:connection-config:probe', remoteUrl),
  // `options` lets a registry-editor draft sign in BEFORE it is saved: the
  // main process settles the draft's connection id up front so the login
  // window writes into the per-connection cookie jar the saved entry will
  // read (not the legacy shared jar an unsaved URL would fall back to).
  oauthLoginConnectionConfig: (remoteUrl, options) =>
    ipcRenderer.invoke('dazai:connection-config:oauth-login', remoteUrl, options),
  oauthLogoutConnectionConfig: remoteUrl => ipcRenderer.invoke('dazai:connection-config:oauth-logout', remoteUrl),
  // Dazai Cloud: one system-browser sign-in powers discovery + silent
  // per-agent sign-in (portal token exchange).
  cloud: {
    status: () => ipcRenderer.invoke('dazai:cloud:status'),
    login: () => ipcRenderer.invoke('dazai:cloud:login'),
    cancelLogin: () => ipcRenderer.invoke('dazai:cloud:login-cancel'),
    loginUrl: () => ipcRenderer.invoke('dazai:cloud:login-url'),
    logout: () => ipcRenderer.invoke('dazai:cloud:logout'),
    discover: () => ipcRenderer.invoke('dazai:cloud:discover'),
    agentSignIn: (dashboardUrl, agentId) => ipcRenderer.invoke('dazai:cloud:agent-sign-in', dashboardUrl, agentId)
  },
  profile: {
    getDefault: () => ipcRenderer.invoke('dazai:profile:default:get'),
    setDefault: (route: DesktopProfileRoute) => ipcRenderer.invoke('dazai:profile:default:set', route),
    onDefaultChanged: (callback: (route: DesktopProfileRoute | null, change?: DesktopDefaultProfileChange) => void) => {
      const listener = (
        _event: Electron.IpcRendererEvent,
        route: DesktopProfileRoute | null,
        change?: DesktopDefaultProfileChange
      ) => callback(route, change)
      ipcRenderer.on('dazai:profile:default:changed', listener)

      return () => ipcRenderer.removeListener('dazai:profile:default:changed', listener)
    },
    get: () => ipcRenderer.invoke('dazai:profile:get'),
    remember: name => ipcRenderer.invoke('dazai:profile:remember', name),
    importConnections: (record: Record<string, string>) =>
      ipcRenderer.invoke('dazai:profile:connections:import', record),
    rememberConnection: (connectionId: string, profile: string) =>
      ipcRenderer.invoke('dazai:profile:connections:remember', connectionId, profile),
    set: name => ipcRenderer.invoke('dazai:profile:set', name)
  },
  // Main answers with its envelope (apps/shared/src/cloud-signin-ipc.ts): the
  // remote body, a refused Cloud sign-in, or an expected 404 (which Electron
  // would otherwise log with a stack), each its own variant, never by shape.
  api: request => ipcRenderer.invoke('dazai:api', request).then(unwrapCloudSignInIpc),
  notify: payload => ipcRenderer.invoke('dazai:notify', payload),
  notifySupported: () => ipcRenderer.invoke('dazai:notify:supported'),
  claimStartupLatency: () => ipcRenderer.invoke('dazai:startup-latency:claim'),
  requestMicrophoneAccess: () => ipcRenderer.invoke('dazai:requestMicrophoneAccess'),
  readWindowBelow: () => ipcRenderer.invoke('dazai:window:readBelow'),
  readFileDataUrl: (filePath, mode) => ipcRenderer.invoke('dazai:readFileDataUrl', filePath, mode),
  readFileDataUrlForAttach: filePath => ipcRenderer.invoke('dazai:readFileDataUrlForAttach', filePath),
  dataUrlReadMax: {
    get: () => ipcRenderer.invoke('dazai:data-url-read-max:get'),
    set: maxMb => ipcRenderer.invoke('dazai:data-url-read-max:set', maxMb)
  },
  readFileText: (filePath, options) => ipcRenderer.invoke('dazai:readFileText', filePath, options),
  readPluginSource: (filePath: string) => ipcRenderer.invoke('dazai:readPluginSource', filePath),
  selectPaths: options => ipcRenderer.invoke('dazai:selectPaths', options),
  selectSavePath: options => ipcRenderer.invoke('dazai:selectSavePath', options),
  saveTextFileAs: request => ipcRenderer.invoke('dazai:saveTextFileAs', request),
  writeClipboard: text => ipcRenderer.invoke('dazai:writeClipboard', text),
  readClipboard: () => ipcRenderer.invoke('dazai:readClipboard'),
  saveGatewayFile: payload => ipcRenderer.invoke('dazai:saveGatewayFile', payload),
  saveImageFromUrl: url => ipcRenderer.invoke('dazai:saveImageFromUrl', url),
  contextMenuEdit: command => ipcRenderer.invoke('dazai:context-menu:edit', command),
  contextMenuCopyImage: () => ipcRenderer.invoke('dazai:context-menu:copy-image'),
  contextMenuSpellcheck: action => ipcRenderer.invoke('dazai:context-menu:spellcheck', action),
  contextMenuGuestAddWord: payload => ipcRenderer.invoke('dazai:context-menu:guest-add-word', payload),
  spellcheckDictionary: (op, word) => ipcRenderer.invoke('dazai:spellcheck:dictionary', { op, word }),
  onContextMenuSpellcheck: callback => {
    const listener = (_event, payload) => callback(payload)
    ipcRenderer.on('dazai:context-menu-spellcheck', listener)

    return () => ipcRenderer.removeListener('dazai:context-menu-spellcheck', listener)
  },
  saveImageBuffer: (data, ext, name) => ipcRenderer.invoke('dazai:saveImageBuffer', { data, ext, name }),
  capturePreview: payload => ipcRenderer.invoke('dazai:capturePreview', payload),
  savePastedText: text => ipcRenderer.invoke('dazai:savePastedText', { text }),
  saveClipboardImage: () => ipcRenderer.invoke('dazai:saveClipboardImage'),
  getPathForFile: file => {
    try {
      return webUtils.getPathForFile(file) || ''
    } catch {
      return ''
    }
  },
  normalizePreviewTarget: (target, baseDir, mode) =>
    ipcRenderer.invoke('dazai:normalizePreviewTarget', target, baseDir, mode),
  watchPreviewFile: url => ipcRenderer.invoke('dazai:watchPreviewFile', url),
  watchDirectory: dir => ipcRenderer.invoke('dazai:watchDirectory', dir),
  stopPreviewFileWatch: id => ipcRenderer.invoke('dazai:stopPreviewFileWatch', id),
  setActiveWork: payload => ipcRenderer.send('dazai:active-work', payload),
  scheduleStreamWorkWake: (token, delayMs) => ipcRenderer.send('dazai:stream-work-wake', { token, delayMs }),
  onStreamWorkWake: callback => {
    const listener = (_event, token) => callback(token)
    ipcRenderer.on('dazai:stream-work-ready', listener)

    return () => ipcRenderer.removeListener('dazai:stream-work-ready', listener)
  },
  setTitleBarTheme: payload => ipcRenderer.send('dazai:titlebar-theme', payload),
  setNativeTheme: mode => ipcRenderer.send('dazai:native-theme', mode),
  setTranslucency: payload => ipcRenderer.send('dazai:translucency', payload),
  setKeepAwake: mode => ipcRenderer.send('dazai:keep-awake', mode),
  // Once per computer, after a timed sleep interrupted a turn with keep-awake off.
  onKeepAwakeOffer: callback => {
    const listener = () => callback()
    ipcRenderer.on('dazai:keep-awake-offer', listener)

    return () => ipcRenderer.removeListener('dazai:keep-awake-offer', listener)
  },
  minimizeToTray: {
    get: () => ipcRenderer.invoke('dazai:minimize-to-tray:get'),
    set: on => ipcRenderer.invoke('dazai:minimize-to-tray:set', on),
    onChanged: callback => {
      const listener = (_event, status) => callback(status)
      ipcRenderer.on('dazai:minimize-to-tray:changed', listener)

      return () => ipcRenderer.removeListener('dazai:minimize-to-tray:changed', listener)
    }
  },
  gatewayService: {
    get: () => ipcRenderer.invoke('dazai:gateway-service:get'),
    set: enabled => ipcRenderer.invoke('dazai:gateway-service:set', enabled),
    onChanged: callback => {
      const listener = (_event: unknown, status: GatewayServiceStatus) => callback(status)
      ipcRenderer.on('dazai:gateway-service:changed', listener)

      return () => ipcRenderer.removeListener('dazai:gateway-service:changed', listener)
    }
  } satisfies GatewayServiceBridge,
  setDisableF12: blocked => ipcRenderer.send('dazai:devtools:disable-f12', blocked),
  setF12ShortcutActive: active => ipcRenderer.send('dazai:f12ShortcutActive', Boolean(active)),
  onF12Shortcut: callback => {
    const listener = (_event, input) => callback(input)
    ipcRenderer.on('dazai:f12-shortcut', listener)

    return () => ipcRenderer.removeListener('dazai:f12-shortcut', listener)
  },
  setArchiveUndoShortcutActive: active => ipcRenderer.send('dazai:archiveUndoShortcutActive', Boolean(active)),
  onUndoShortcut: callback => {
    const listener = (_event: Electron.IpcRendererEvent, source?: 'menu') => callback(source)
    ipcRenderer.on('dazai:undo-shortcut', listener)

    return () => ipcRenderer.removeListener('dazai:undo-shortcut', listener)
  },
  setPreviewShortcutActive: active => ipcRenderer.send('dazai:previewShortcutActive', Boolean(active)),
  setPreviewGuestHidden: (webContentsId, hidden) =>
    ipcRenderer.send('dazai:preview-guest-hidden', { webContentsId, hidden: Boolean(hidden) }),
  beginPreviewGuestActivity: webContentsId => ipcRenderer.invoke('dazai:preview-guest-activity:begin', webContentsId),
  endPreviewGuestActivity: token => ipcRenderer.invoke('dazai:preview-guest-activity:end', token),
  executePreviewGuestScript: (token, code) => ipcRenderer.invoke('dazai:preview-guest-activity:script', token, code),
  syncPreviewSignins: request => ipcRenderer.invoke('dazai:preview-signins:sync', request),
  migratePreviewSigninsForProfile: (request: { oldProfile: string; newProfile: string }) =>
    ipcRenderer.invoke('dazai:preview-signins:profile-renamed', request),
  dropPreviewSigninsForProfile: (request: { profile: string }) =>
    ipcRenderer.invoke('dazai:preview-signins:profile-deleted', request),
  openExternal: url => ipcRenderer.invoke('dazai:openExternal', url),
  freeTierChallenge: {
    // Load the account service's challenge page in a hidden window (revealed
    // only if the page asks for the human). Resolves with how it ended.
    run: request => ipcRenderer.invoke('dazai:freeTierChallenge:run', request)
  },
  mcpOauth: {
    // One-shot loopback listener for MCP OAuth against remote backends: bind
    // on this machine, hand redirectUri to mcp.servers.oauth.start, then wait
    // for the provider redirect and relay code/state via oauth.callback.
    listen: () => ipcRenderer.invoke('dazai:mcp-oauth:listen'),
    wait: (id, timeoutMs) => ipcRenderer.invoke('dazai:mcp-oauth:wait', id, timeoutMs),
    cancel: id => ipcRenderer.invoke('dazai:mcp-oauth:cancel', id)
  },
  openPreviewInBrowser: url => ipcRenderer.invoke('dazai:openPreviewInBrowser', url),
  reachPreviewUrl: url => ipcRenderer.invoke('dazai:preview:reach', url),
  setActiveConnectionRoute: route => ipcRenderer.send('dazai:connection:active-route', route),
  fetchLinkTitle: url => ipcRenderer.invoke('dazai:fetchLinkTitle', url),
  resolveFavicon: url => ipcRenderer.invoke('dazai:resolveFavicon', url),
  sanitizeWorkspaceCwd: cwd => ipcRenderer.invoke('dazai:workspace:sanitize', cwd),
  settings: {
    getDefaultProjectDir: () => ipcRenderer.invoke('dazai:setting:defaultProjectDir:get'),
    setDefaultProjectDir: dir => ipcRenderer.invoke('dazai:setting:defaultProjectDir:set', dir),
    pickDefaultProjectDir: () => ipcRenderer.invoke('dazai:setting:defaultProjectDir:pick')
  },
  preparedSubmissions: {
    read: () => ipcRenderer.invoke('dazai:prepared-submissions:read'),
    update: (key, entry) => ipcRenderer.invoke('dazai:prepared-submissions:update', key, entry),
    compareAndSet: (key, expected, entry) =>
      ipcRenderer.invoke('dazai:prepared-submissions:compare-and-set', key, expected, entry)
  },
  zoom: {
    // Current zoom of this window, as { level, percent }.
    get: () => ipcRenderer.invoke('dazai:zoom:get'),
    // Synchronous zoom factor (1 = 100%). Coordinate math needs it in the
    // same tick as the event it converts, so no IPC round-trip here.
    factor: () => webFrame.getZoomFactor(),
    setPercent: percent => ipcRenderer.send('dazai:zoom:set-percent', percent),
    // Fires on every zoom change, including the Ctrl/Cmd +/-/0 shortcuts,
    // so the settings UI can stay in sync with the keyboard.
    onChanged: callback => {
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on('dazai:zoom:changed', listener)

      return () => ipcRenderer.removeListener('dazai:zoom:changed', listener)
    }
  },
  revealLogs: () => ipcRenderer.invoke('dazai:logs:reveal'),
  takeCrashRecoveryNotices: () => ipcRenderer.invoke('dazai:crash-notice:take'),
  getRecentLogs: () => ipcRenderer.invoke('dazai:logs:recent'),
  // Fire-and-forget: persists a renderer error-boundary catch (with component
  // stack) to desktop.log so crashes survive the window (#79428).
  reportRendererError: report => ipcRenderer.send('dazai:logs:renderer-error', report),
  logLine: (line: string): void => ipcRenderer.send('dazai:logs:renderer-line', line),
  readDir: dirPath => ipcRenderer.invoke('dazai:fs:readDir', dirPath),
  gitRoot: startPath => ipcRenderer.invoke('dazai:fs:gitRoot', startPath),
  revealPath: targetPath => ipcRenderer.invoke('dazai:fs:reveal', targetPath),
  openDir: dirPath => ipcRenderer.invoke('dazai:fs:openDir', dirPath),
  desktopPluginsRoot: () => ipcRenderer.invoke('dazai:fs:desktopPluginsRoot'),
  reconcileDesktopPlugins: async () => (await ipcRenderer.invoke('dazai:fs:reconcileDesktopPlugins')).published,
  reconcileDesktopPluginsReport: () => ipcRenderer.invoke('dazai:fs:reconcileDesktopPlugins'),
  adoptDesktopHalf: payload => ipcRenderer.invoke('dazai:fs:adoptDesktopHalf', payload),
  logsRoot: (profile?: string) => ipcRenderer.invoke('dazai:fs:logsRoot', profile),
  renamePath: (targetPath, newName) => ipcRenderer.invoke('dazai:fs:rename', targetPath, newName),
  writeTextFile: (filePath, content) => ipcRenderer.invoke('dazai:fs:writeText', filePath, content),
  trashPath: targetPath => ipcRenderer.invoke('dazai:fs:trash', targetPath),
  pluginFiles: {
    request: (pluginId, labels) => ipcRenderer.invoke('dazai:pluginFiles:request', pluginId, labels),
    grants: pluginId => ipcRenderer.invoke('dazai:pluginFiles:grants', pluginId),
    revoke: (pluginId, folderId) => ipcRenderer.invoke('dazai:pluginFiles:revoke', pluginId, folderId),
    op: (pluginId, request) => ipcRenderer.invoke('dazai:pluginFiles:op', pluginId, request),
    onChanged: callback => {
      const listener = (_event, change) => callback(change)
      ipcRenderer.on('dazai:pluginFiles:changed', listener)

      return () => ipcRenderer.removeListener('dazai:pluginFiles:changed', listener)
    }
  },
  git: {
    worktreeList: repoPath => ipcRenderer.invoke('dazai:git:worktreeList', repoPath),
    worktreeAdd: (repoPath, options) => ipcRenderer.invoke('dazai:git:worktreeAdd', repoPath, options),
    worktreeRemove: (repoPath, worktreePath, options) =>
      ipcRenderer.invoke('dazai:git:worktreeRemove', repoPath, worktreePath, options),
    branchSwitch: (repoPath, branch) => ipcRenderer.invoke('dazai:git:branchSwitch', repoPath, branch),
    branchList: repoPath => ipcRenderer.invoke('dazai:git:branchList', repoPath),
    baseBranchList: repoPath => ipcRenderer.invoke('dazai:git:baseBranchList', repoPath),
    repoStatus: repoPath => ipcRenderer.invoke('dazai:git:repoStatus', repoPath),
    fileDiff: (repoPath, filePath) => ipcRenderer.invoke('dazai:git:fileDiff', repoPath, filePath),
    scanRepos: (roots, options) => ipcRenderer.invoke('dazai:git:scanRepos', roots, options),
    review: {
      list: (repoPath, scope, baseRef) => ipcRenderer.invoke('dazai:git:review:list', repoPath, scope, baseRef),
      diff: (repoPath, filePath, scope, baseRef, staged) =>
        ipcRenderer.invoke('dazai:git:review:diff', repoPath, filePath, scope, baseRef, staged),
      stage: (repoPath, filePath) => ipcRenderer.invoke('dazai:git:review:stage', repoPath, filePath),
      unstage: (repoPath, filePath) => ipcRenderer.invoke('dazai:git:review:unstage', repoPath, filePath),
      revert: (repoPath, filePath) => ipcRenderer.invoke('dazai:git:review:revert', repoPath, filePath),
      revParse: (repoPath, ref) => ipcRenderer.invoke('dazai:git:review:revParse', repoPath, ref),
      commit: (repoPath, message, push) => ipcRenderer.invoke('dazai:git:review:commit', repoPath, message, push),
      commitContext: repoPath => ipcRenderer.invoke('dazai:git:review:commitContext', repoPath),
      push: repoPath => ipcRenderer.invoke('dazai:git:review:push', repoPath),
      shipInfo: repoPath => ipcRenderer.invoke('dazai:git:review:shipInfo', repoPath),
      prList: (repoPath, branches, numbers) =>
        ipcRenderer.invoke('dazai:git:review:prList', repoPath, branches, numbers),
      createPr: repoPath => ipcRenderer.invoke('dazai:git:review:createPr', repoPath)
    }
  },
  terminal: {
    attach: id => ipcRenderer.invoke('dazai:terminal:attach', id),
    cwd: id => ipcRenderer.invoke('dazai:terminal:cwd', id),
    dispose: id => ipcRenderer.invoke('dazai:terminal:dispose', id),
    resize: (id, size) => ipcRenderer.invoke('dazai:terminal:resize', id, size),
    start: options => ipcRenderer.invoke('dazai:terminal:start', options),
    write: (id, data) => ipcRenderer.invoke('dazai:terminal:write', id, data),
    onData: (id, callback) => {
      const channel = `dazai:terminal:${id}:data`
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on(channel, listener)

      return () => ipcRenderer.removeListener(channel, listener)
    },
    onExit: (id, callback) => {
      const channel = `dazai:terminal:${id}:exit`
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on(channel, listener)

      return () => ipcRenderer.removeListener(channel, listener)
    }
  },
  userDevice: {
    state: () => ipcRenderer.invoke('dazai:user-device:state'),
    setMode: (agent, mode) => ipcRenderer.invoke('dazai:user-device:set-mode', agent, mode),
    forgetAgent: (agent, renamedTo) => ipcRenderer.invoke('dazai:user-device:forget-agent', agent, renamedTo),
    authorize: (params, agent, consented) =>
      ipcRenderer.invoke('dazai:user-device:authorize', params, agent, consented === true),
    exec: (params, agent) => ipcRenderer.invoke('dazai:user-device:exec', params, agent),
    cancel: (params, agent) => ipcRenderer.invoke('dazai:user-device:cancel', params, agent),
    release: (params, agent) => ipcRenderer.invoke('dazai:user-device:release', params, agent),
    onChanged: callback => {
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on('dazai:user-device:changed', listener)

      return () => ipcRenderer.removeListener('dazai:user-device:changed', listener)
    }
  },
  onClosePreviewRequested: callback => {
    const listener = () => callback()
    ipcRenderer.on('dazai:close-preview-requested', listener)

    return () => ipcRenderer.removeListener('dazai:close-preview-requested', listener)
  },
  onPreviewNav: callback => {
    const listener = (_event, command, requestId?: unknown) => {
      const claimed = callback(command) === true

      if (typeof requestId === 'number') {
        ipcRenderer.send('dazai:preview-nav-result', requestId, claimed)
      }
    }

    ipcRenderer.on('dazai:preview-nav', listener)

    return () => ipcRenderer.removeListener('dazai:preview-nav', listener)
  },
  onOpenFolderRequested: callback => {
    const listener = () => callback()
    ipcRenderer.on('dazai:open-folder-requested', listener)

    return () => ipcRenderer.removeListener('dazai:open-folder-requested', listener)
  },
  onOpenUpdatesRequested: callback => {
    const listener = () => callback()
    ipcRenderer.on('dazai:open-updates', listener)

    return () => ipcRenderer.removeListener('dazai:open-updates', listener)
  },
  onDeepLink: callback => {
    const listener = (_event, payload) => callback(payload)
    ipcRenderer.on('dazai:deep-link', listener)

    return () => ipcRenderer.removeListener('dazai:deep-link', listener)
  },
  signalDeepLinkReady: () => ipcRenderer.invoke('dazai:deep-link-ready'),
  // A pop-out's Sign in to Nous: the main window runs it (electron/cloud-signin-window.ts).
  requestCloudSignIn: () => ipcRenderer.send('dazai:cloud-signin:request'),
  takeCloudSignInRequest: () => ipcRenderer.invoke('dazai:cloud-signin:take'),
  onCloudSignInRequested: callback => {
    const listener = () => callback()
    ipcRenderer.on('dazai:cloud-signin:start', listener)

    return () => ipcRenderer.removeListener('dazai:cloud-signin:start', listener)
  },
  // The main window's sign-in succeeded: every window hears it (a parked Cloud machine redials).
  cloudSignInDone: () => ipcRenderer.send('dazai:cloud-signin:done'),
  onCloudSignedIn: callback => {
    const listener = () => callback()
    ipcRenderer.on('dazai:cloud-signin:signed-in', listener)

    return () => ipcRenderer.removeListener('dazai:cloud-signin:signed-in', listener)
  },
  probePluginRepo: payload => ipcRenderer.invoke('dazai:plugin:probe', payload),
  installDesktopPlugin: payload => ipcRenderer.invoke('dazai:plugin:installDesktop', payload),
  removeDesktopPlugin: payload => ipcRenderer.invoke('dazai:plugin:removeDesktop', payload),
  onWindowStateChanged: callback => {
    const listener = (_event, payload) => callback(payload)
    ipcRenderer.on('dazai:window-state-changed', listener)

    return () => ipcRenderer.removeListener('dazai:window-state-changed', listener)
  },
  onFocusSession: callback => {
    const listener = (_event, sessionId) => callback(sessionId)
    ipcRenderer.on('dazai:focus-session', listener)

    return () => ipcRenderer.removeListener('dazai:focus-session', listener)
  },
  onNotificationAction: callback => {
    const listener = (_event, payload) => callback(payload)
    ipcRenderer.on('dazai:notification-action', listener)

    return () => ipcRenderer.removeListener('dazai:notification-action', listener)
  },
  onNotificationActivate: callback => {
    const listener = (_event, payload) => callback(payload)
    ipcRenderer.on('dazai:notification-activate', listener)

    return () => ipcRenderer.removeListener('dazai:notification-activate', listener)
  },
  onExternalOpenFailed: callback => {
    const listener = (_event, payload) => callback(payload)
    ipcRenderer.on('dazai:external-open-failed', listener)

    return () => ipcRenderer.removeListener('dazai:external-open-failed', listener)
  },
  onPreviewFileChanged: callback => {
    const listener = (_event, payload) => callback(payload)
    ipcRenderer.on('dazai:preview-file-changed', listener)

    return () => ipcRenderer.removeListener('dazai:preview-file-changed', listener)
  },
  onBackendExit: callback => {
    const listener = (_event, payload) => callback(payload)
    ipcRenderer.on('dazai:backend-exit', listener)

    return () => ipcRenderer.removeListener('dazai:backend-exit', listener)
  },
  // Soft gateway-mode apply finished tearing down the primary backend. Renderer
  // should wipe session lists + re-dial without a window reload. `detail.profile`
  // names the one profile whose route moved (a plugin's setProfileBackend).
  onConnectionApplied: callback => {
    const listener = (_event, detail) => callback(detail && typeof detail === 'object' ? detail : {})
    ipcRenderer.on('dazai:connection:applied', listener)

    return () => ipcRenderer.removeListener('dazai:connection:applied', listener)
  },
  onPowerResume: callback => {
    const listener = () => callback()
    ipcRenderer.on('dazai:power-resume', listener)

    return () => ipcRenderer.removeListener('dazai:power-resume', listener)
  },
  // AC ↔ battery transitions; renderers slow their backstop polls on battery.
  getOnBattery: () => ipcRenderer.invoke('dazai:power-battery:get'),
  onBatteryChanged: callback => {
    const listener = (_event, onBattery) => callback(Boolean(onBattery))
    ipcRenderer.on('dazai:power-battery', listener)

    return () => ipcRenderer.removeListener('dazai:power-battery', listener)
  },
  // Whether the user is at this computer, by the OS idle clock where one is trustworthy.
  presence: {
    get: () => ipcRenderer.invoke('dazai:presence:get'),
    onChange: callback => {
      const listener = (_event, snapshot) => callback(snapshot)
      ipcRenderer.on('dazai:presence', listener)

      return () => ipcRenderer.removeListener('dazai:presence', listener)
    }
  },
  onBootProgress: callback => {
    const listener = (_event, payload) => callback(payload)
    ipcRenderer.on('dazai:boot-progress', listener)

    return () => ipcRenderer.removeListener('dazai:boot-progress', listener)
  },
  // First-launch bootstrap progress -- emitted by the install.ps1 stage
  // runner in main.ts (apps/desktop/electron/bootstrap-runner.ts).
  // Renderer's install overlay subscribes to live events and queries the
  // current snapshot via getBootstrapState() to recover after a devtools
  // reload mid-bootstrap.
  getBootstrapState: () => ipcRenderer.invoke('dazai:bootstrap:get'),
  probeLocalBackend: () => ipcRenderer.invoke('dazai:local-backend:probe'),
  continueBootstrapLocal: () => ipcRenderer.invoke('dazai:bootstrap:continue-local'),
  recycleBackend: profile => ipcRenderer.invoke('dazai:backend:recycle', profile),
  resetBootstrap: () => ipcRenderer.invoke('dazai:bootstrap:reset'),
  updateHold: {
    recheck: () => ipcRenderer.invoke('dazai:update-hold:recheck'),
    quit: () => ipcRenderer.invoke('dazai:update-hold:quit'),
    startAnyway: (request: { holdId: string; confirmed: true }) =>
      ipcRenderer.invoke('dazai:update-hold:start-anyway', request)
  },
  repairBootstrap: () => ipcRenderer.invoke('dazai:bootstrap:repair'),
  cancelBootstrap: () => ipcRenderer.invoke('dazai:bootstrap:cancel'),
  onBootstrapEvent: callback => {
    const listener = (_event, payload) => callback(payload)
    ipcRenderer.on('dazai:bootstrap:event', listener)

    return () => ipcRenderer.removeListener('dazai:bootstrap:event', listener)
  },
  getVersion: (scope?: { connectionId?: string; profile?: string }) => ipcRenderer.invoke('dazai:version', scope),
  relaunchApp: () => ipcRenderer.invoke('dazai:app:relaunch'),
  getMachineProfile: () => ipcRenderer.invoke('dazai:machine:profile'),
  getRemoteDisplayReason: () => ipcRenderer.invoke('dazai:get-remote-display-reason'),
  uninstall: {
    summary: () => ipcRenderer.invoke('dazai:uninstall:summary'),
    run: mode => ipcRenderer.invoke('dazai:uninstall:run', { mode }),
    openAppsSettings: () => ipcRenderer.invoke('dazai:uninstall:openAppsSettings')
  },
  updates: {
    check: opts => ipcRenderer.invoke('dazai:updates:check', opts),
    apply: opts => ipcRenderer.invoke('dazai:updates:apply', opts),
    setChannel: name => ipcRenderer.invoke('dazai:updates:channel:set', name),
    getPrestage: () => ipcRenderer.invoke('dazai:updates:prestage:get'),
    setPrestage: enabled => ipcRenderer.invoke('dazai:updates:prestage:set', enabled),
    onStatus: callback => {
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on('dazai:updates:status', listener)

      return () => ipcRenderer.removeListener('dazai:updates:status', listener)
    },
    onProgress: callback => {
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on('dazai:updates:progress', listener)

      return () => ipcRenderer.removeListener('dazai:updates:progress', listener)
    },
    takePendingRun: () => ipcRenderer.invoke('dazai:updates:metric:take'),
    ackPendingRun: sent => ipcRenderer.invoke('dazai:updates:metric:ack', sent),
    onPendingRun: callback => {
      const listener = () => callback()
      ipcRenderer.on('dazai:updates:metric:pending', listener)

      return () => ipcRenderer.removeListener('dazai:updates:metric:pending', listener)
    }
  },
  desktopMetrics: {
    setEnabled: (on, profile) => ipcRenderer.invoke('dazai:desktop-metrics:set-enabled', on, profile),
    takeRendererCrashes: () => ipcRenderer.invoke('dazai:desktop-metrics:crash:take'),
    ackRendererCrashes: sent => ipcRenderer.invoke('dazai:desktop-metrics:crash:ack', sent)
  },
  themes: {
    fetchMarketplace: id => ipcRenderer.invoke('dazai:vscode-theme:fetch', id),
    searchMarketplace: query => ipcRenderer.invoke('dazai:vscode-theme:search', query)
  },
  // Find-in-page (Ctrl/Cmd+F): delegates to Electron's
  // webContents.findInPage on the IPC sender's window so a Cmd+F pressed
  // in a secondary session window searches THAT window, not the primary.
  // `onFoundInPage` returns the unsubscribe fn; the renderer wires it via
  // `initFindInPageListener` in store/find-in-page.ts and tears it down
  // when the FindBar unmounts.
  findInPage: (query, options) => ipcRenderer.invoke('dazai:find-in-page', query, options),
  stopFindInPage: () => ipcRenderer.invoke('dazai:stop-find-in-page'),
  onFoundInPage: callback => {
    const listener = (_event, result) => callback(result)
    ipcRenderer.on('dazai:found-in-page', listener)

    return () => ipcRenderer.removeListener('dazai:found-in-page', listener)
  },
  // Main-process `before-input-event` forwards Ctrl/Cmd+F here so renderer
  // can open the FindBar even when the GTK compositor has already grabbed
  // the chord at the windowing layer (#81727).
  onOpenFindBarRequested: callback => {
    const listener = () => callback()
    ipcRenderer.on('dazai:open-find-bar', listener)

    return () => ipcRenderer.removeListener('dazai:open-find-bar', listener)
  }
})