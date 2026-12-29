export const recoveryKey = 'xtb_alert_recovery'

export function onAlertRecovery(page: Document, storage: Storage, request: () => Promise<{ busy?: boolean, recovery_skipped?: boolean }>, refresh: () => void, clock = Date.now) {
  let active = true
  let busy = false
  let last = -Infinity
  async function check() {
    if (page.visibilityState !== 'visible' || busy || clock() - last < 5 * 60_000) return
    try {
      if (storage.getItem(recoveryKey) !== '1') return
      busy = true
      last = clock()
      const result = await request()
      if (active && !result.busy && !result.recovery_skipped) refresh()
    } catch {
      // Ne pas interrompre la navigation. L’état reste celui du dernier contrôle enregistré.
    } finally { busy = false }
  }
  page.addEventListener('visibilitychange', check)
  check()
  return () => {
    active = false
    page.removeEventListener('visibilitychange', check)
  }
}
