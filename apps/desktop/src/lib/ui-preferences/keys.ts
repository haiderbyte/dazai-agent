/**
 * Which persisted keys are machine-level UI preferences (#145213).
 *
 * Only these leave localStorage for the machine's shared store, so native
 * Desktop and every browser that opens this machine's Webapp show the same
 * choices. Scoped families keep their scope inside the key name (a
 * `….profile.<name>` or per-connection suffix): only the location changes.
 *
 * Deliberately NOT here (they stay in this browser/window):
 * - credentials, grants and connection config: gateway registry, custom model
 *   endpoints, plugin decisions and preview-script grants, embed permissions;
 * - per-window or per-device runtime state: layout tree, open tiles and tabs,
 *   last route/session, scroll, zoom, pet and popout geometry, keep-awake;
 * - drafts, queues, journals and caches: composer queue, in-flight turns,
 *   pending/prepared submissions, previews, pricing, backend skin cache, the
 *   "provider configured" onboarding cache (each backend answers that itself);
 * - one-off notices: butterbar, update and real-profile prompts.
 */

const SHARED_KEYS: ReadonlySet<string> = new Set([
  // Appearance.
  'dazai-desktop-theme-v2',
  'dazai-desktop-mode-v1',
  'dazai-desktop-profile-themes-v1',
  'dazai-desktop-profile-modes-v1',
  'dazai-desktop-user-themes-v1',
  'dazai.desktop.backdrop.v1',
  'dazai.desktop.chat-text-scale.v1',
  'dazai.desktop.edgeHoverReveal.v1',
  'dazai.desktop.interfaceMode.v1',
  'dazai.desktop.portalAccent.v1',
  'dazai.desktop.portalArtwork.v1',
  'dazai.desktop.portalDensity.v1',
  'dazai.desktop.portalReadingWidth.v1',
  'dazai.desktop.portalSidebarStyle.v1',
  'dazai.desktop.textDirection',
  'dazai.desktop.translucency.v2',
  'dazai.desktop.user-bubble-transparency.v1',
  // Sessions sidebar and profile rail.
  'dazai.desktop.agentShell.v1',
  'dazai.desktop.agentsGroupedByWorkspace',
  'dazai.desktop.profileColors',
  'dazai.desktop.profileOrder',
  'dazai.desktop.profileRailVisible',
  'dazai.desktop.sessionListDensity',
  'dazai.desktop.sessionOrder',
  'dazai.desktop.sessionOrder.manual',
  'dazai.desktop.showAllProfiles',
  'dazai.desktop.sidebarAgentsGrouped.allProfiles',
  'dazai.desktop.sidebarCardRows',
  'dazai.desktop.sidebarGrouping',
  'dazai.desktop.sidebarGrouping.allProfiles',
  'dazai.desktop.sidebarHideMessaging',
  'dazai.desktop.sidebarRowMeta',
  'dazai.desktop.sidebarShowAllSessions',
  'dazai.desktop.sidebarShowArchived',
  'dazai.desktop.sidebarSortKey',
  // Status bar.
  'dazai.desktop.statusbarHidden.v2',
  'dazai.desktop.statusbarOrder.v1',
  'dazai.desktop.statusbarVisible.v2',
  // Transcript and tools.
  'dazai.desktop.hideThreadTimeline',
  'dazai.desktop.reasoning.collapsedByDefault',
  'dazai.desktop.toolView.hideCodeDiffs',
  'dazai.desktop.toolView.technical',
  // Shell, panes and behaviour.
  'dazai.desktop.alwaysExternalLinks.v1',
  'dazai.desktop.capabilities.catalogCardView',
  'dazai.desktop.composerAutopredict.v1',
  'dazai.desktop.composerPopout.enabled',
  'dazai.desktop.composerPopout.gesturesEnabled',
  'dazai.desktop.files.showIgnored',
  'dazai.desktop.keybinds',
  'dazai.desktop.layoutPresets.v2',
  'dazai.desktop.panesFlipped',
  'dazai.desktop.tabStripDefault',
  'dazai.desktop.titlebarAppActions',
  // Guidance: what the user already skipped, saw or dismissed does not come
  // back in every new browser or origin (#145600).
  'dazai-onboarding-skipped-v1',
  'dazai.desktop.guidance.v1',
  'dazai.desktop.tips.last.v1',
  'dazai.desktop.tips.next.v1',
  'dazai.desktop.tips.retired.v1',
  'dazai.desktop.tips.rotation.v1',
  'dazai.desktop.tips.shownAt.v1',
  'dazai.desktop.tours.v1',
  // Sound and media.
  'dazai.desktop.autoSpeakReplies',
  'dazai.desktop.completionSoundVariantId',
  'dazai.desktop.completionSoundVolume',
  'dazai.desktop.hapticsMuted',
  'dazai.desktop.videoPlaybackSpeed',
  // Model picker.
  'dazai.desktop.collapsed-providers',
  'dazai.desktop.favorite-models',
  // visible-models is a diff against known-models: they only make sense together.
  'dazai.desktop.known-models',
  'dazai.desktop.model-presets',
  'dazai.desktop.visible-models'
])

/** Families whose scope rides in the key suffix (gateway aliases/order/collapsed). */
const SHARED_PREFIXES: readonly string[] = ['dazai.desktop.sidebar.gatewayGroups.v1.']

export function isSharedPreferenceKey(key: string): boolean {
  return SHARED_KEYS.has(key) || SHARED_PREFIXES.some(prefix => key.startsWith(prefix))
}
