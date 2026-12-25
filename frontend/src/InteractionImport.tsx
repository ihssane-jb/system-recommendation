import { useState } from 'react'
import { api } from './api'

type Report = { dry_run: boolean; accepted: number; duplicate: number; rejected: number; feedback: number; created_users: number; participants: number; errors: { index: number; reason: string }[]; errors_truncated: boolean }

export function InteractionImport({ onImported }: { onImported: () => void }) {
  const [file, setFile] = useState<File | null>(null), [createUsers, setCreateUsers] = useState(true)
  const [report, setReport] = useState<Report | null>(null), [busy, setBusy] = useState(false), [error, setError] = useState('')
  async function send(selected: File, create: boolean, dryRun: boolean) {
    setBusy(true); setError(''); setReport(null)
    try {
      let data: unknown
      try { data = JSON.parse((await selected.text()).replace(/^\uFEFF/, '')) } catch { throw new Error('Ce fichier n’est pas un JSON valide') }
      setReport(await api<Report>(`/admin/imports/interactions?dry_run=${dryRun}&create_users=${create}`, { method: 'POST', body: JSON.stringify(data) }))
      if (!dryRun) onImported()
    } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }
  const useful = report ? report.accepted + report.feedback : 0
  return <section className="detail"><h2>Importer des interactions</h2><p className="muted small">Fichier JSON : interactions fournies, ou export de cette plateforme. Il est d’abord vérifié, sans rien enregistrer. Les interactions importées apparaissent ci-dessous et alimentent les recommandations.</p>
    {error && <p className="alert" role="alert">{error}</p>}
    <div className="import-form"><label>Fichier JSON<input type="file" accept=".json,application/json" disabled={busy} onChange={e => { const next = e.target.files?.[0] || null; setFile(next); setReport(null); setError(''); if (next) void send(next, createUsers, true) }}/></label><label className="delete-confirm"><input type="checkbox" disabled={busy} checked={createUsers} onChange={e => { setCreateUsers(e.target.checked); if (file) void send(file, e.target.checked, true) }}/> Créer les apprenants inconnus (comptes sans connexion possible)</label></div>
    {busy && <p role="status">Traitement du fichier…</p>}
    {report && <div className="analytics-notice" role="status"><strong>{report.dry_run ? 'Vérification terminée' : 'Import terminé'}</strong><ul><li>{report.accepted} événements {report.dry_run ? 'à ajouter' : 'ajoutés'}, {report.feedback} avis ou favoris</li><li>{report.participants} participants, dont {report.created_users} {report.dry_run ? 'à créer' : 'créés'}</li><li>{report.duplicate} doublons ignorés, {report.rejected} éléments rejetés</li></ul>
      {report.errors.length > 0 && <details open><summary>Éléments rejetés{report.errors_truncated ? ' · 50 premiers' : ''}</summary><ul>{report.errors.map(e => <li key={e.index}>N° {e.index + 1} : {e.reason}</li>)}</ul></details>}
      {report.dry_run && file && <button className="primary" disabled={busy || !useful} onClick={() => void send(file, createUsers, false)}>Importer ces interactions</button>}</div>}
  </section>
}
