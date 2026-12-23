import { vi } from 'vitest'

import type { DazaiApiRequest } from '@/global'

/** Install a fake `window.dazaiDesktop.api`, the preload bridge every REST helper sends through. */
export function installRestBridge(answer: (request: DazaiApiRequest) => object) {
  const api = vi.fn(async (request: DazaiApiRequest) => answer(request))

  Object.defineProperty(window, 'dazaiDesktop', { configurable: true, value: { api }, writable: true })

  return api
}
