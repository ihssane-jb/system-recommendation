// Conservé dans l’onglet : survit au rechargement, effacé à sa fermeture. Le serveur l’expire après 8 h.
const KEY = 'learning-lab-token'
let token = ''
try { token = sessionStorage.getItem(KEY) || '' } catch { /* stockage bloqué : session en mémoire */ }
export function hasToken() { return token !== '' }
export function setToken(value: string) {
  token = value
  try { if (value) sessionStorage.setItem(KEY, value); else sessionStorage.removeItem(KEY) } catch { /* idem */ }
}
export class ApiError extends Error { constructor(message: string, public status: number) { super(message) } }
export async function api<T = any>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch('/api' + path, { ...options, headers: { ...(options.body instanceof Blob ? {} : { 'Content-Type': 'application/json' }), ...(token ? { Authorization: `Bearer ${token}` } : {}), ...options.headers } })
  if (!response.ok) {
    const data = await response.json().catch(() => ({}))
    throw new ApiError(typeof data.detail === 'string' ? data.detail : `Erreur ${response.status}`, response.status)
  }
  return response.status === 204 ? undefined as T : response.json()
}
export type Resource = { id: string; title: string; description: string; topic: string; level: string; kind: 'video' | 'file'; duration: number; url: string; tags: string[]; youtube_id?: string | null; reason?: string }
export type Progress = { position_seconds: number; coverage: number; covered_seconds: number; event_count: number }
