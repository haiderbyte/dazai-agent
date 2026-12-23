export function logError(error: unknown): void {
  if (!process.env.DAZAI_INK_DEBUG_ERRORS) {
    return
  }

  console.error(error)
}
