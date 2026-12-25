import { api, type Progress } from './api'

export type Emit = (event_type: string, payload?: object, position?: number) => void

/** File bornée, envoi par lots et réessais, communs aux lecteurs HTML5 et YouTube. */
export function createCollector({ resourceId, sessionId, position, onStatus, onProgress }: { resourceId: string; sessionId: string; position: () => number; onStatus: (status: string) => void; onProgress: (p: Progress) => void }) {
  let sequence = 0, disposed = false, busy = false, failures = 0, retryAt = 0
  let queue: any[] = []
  const emit: Emit = (event_type, payload = {}, at = position()) => {
    if (queue.length >= 500) { queue.shift(); if (!disposed) onStatus('File pleine : certaines interactions ont été perdues') }
    queue.push({ schema_version: 1, event_id: crypto.randomUUID(), session_id: sessionId, resource_id: resourceId, sequence: ++sequence, event_type, occurred_at: new Date().toISOString(), position_seconds: at, payload })
  }
  const flush = async (keepalive = false) => {
    if (busy || !queue.length) return
    busy = true
    const batch = queue.slice(0, keepalive ? 20 : 100)
    try {
      const response = await api<{ results: { event_id: string; status: string }[] }>('/events/batch', { method: 'POST', body: JSON.stringify({ events: batch }), keepalive })
      const handled = new Set(response.results.map(r => r.event_id))
      queue = queue.filter(e => !handled.has(e.event_id))
      failures = 0
      if (!disposed) {
        onStatus(response.results.some(r => r.status === 'rejected') ? 'Certaines interactions ont été rejetées' : 'Interactions enregistrées')
        const progress = await api<Progress>(`/resources/${resourceId}/progress`)
        if (!disposed) onProgress(progress)
      }
    } catch { failures++; if (!disposed) onStatus('Collecte en attente de connexion') }
    finally { busy = false }
  }
  // Envoi séparé de l’échantillonnage, avec délai de réessai croissant et borné.
  const sender = window.setInterval(() => {
    if (Date.now() >= retryAt) { void flush(); retryAt = Date.now() + Math.min(60000, 10000 * 2 ** Math.min(failures, 3)) }
  }, 1000)
  const dispose = () => { disposed = true; void flush(true); clearInterval(sender) }
  return { emit, flush, dispose }
}
