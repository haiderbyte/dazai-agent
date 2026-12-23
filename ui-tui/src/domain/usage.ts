import type { Usage } from '@dazai/shared/gateway-events'

export {
  mergeUsage,
  promptCacheLive,
  promptCacheTimeLeft,
  promptCacheWidestTimeLeft,
  usageFromTick
} from '@dazai/shared/usage-tick'

export const ZERO: Usage = { calls: 0, input: 0, output: 0, total: 0 }
