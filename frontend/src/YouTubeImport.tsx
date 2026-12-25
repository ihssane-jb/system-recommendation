import { useEffect, useState } from 'react'
import { api } from './api'

type Video = { youtube_id: string; title: string; channel: string; duration: number; thumbnail: string; problem: string | null }
type Found = { kind: string; title: string; description: string; total?: number; videos: Video[] }
type Course = { id: string; title: string; archived: boolean }
const clock = (s: number) => `${s >= 3600 ? Math.floor(s / 3600) + ' h ' : ''}${Math.floor(s % 3600 / 60)} min ${String(s % 60).padStart(2, '0')}`

export function YouTubeImport({ courses, onImported }: { courses: Course[]; onImported: (courseId: string, message: string) => Promise<void> }) {
  const [configured, setConfigured] = useState(true)
  const [input, setInput] = useState(''), [found, setFound] = useState<Found | null>(null), [selected, setSelected] = useState<string[]>([])
  const [courseId, setCourseId] = useState(''), [title, setTitle] = useState(''), [topic, setTopic] = useState(''), [level, setLevel] = useState('Débutant')
  const [busy, setBusy] = useState(false), [error, setError] = useState('')
  useEffect(() => { api<{ configured: boolean }>('/admin/youtube/status').then(s => setConfigured(s.configured)).catch(e => setError(e.message)) }, [])

  async function action(work: () => Promise<void>) {
    setBusy(true); setError('')
    try { await work() } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }
  // Un lien est analysé ; tout autre texte lance une recherche.
  const isLink = /youtu\.?be/i.test(input) || /^(PL|UU|FL|OL)[\w-]{10,}$/.test(input.trim())
  const lookup = () => action(async () => {
    setFound(null)
    const data = isLink ? await api<Found>('/admin/youtube/preview', { method: 'POST', body: JSON.stringify({ url: input }) }) : await api<Found>(`/admin/youtube/search?q=${encodeURIComponent(input.trim())}`)
    setFound(data)
    setSelected(data.kind === 'search' ? [] : data.videos.filter(v => !v.problem).map(v => v.youtube_id))
    setTitle(data.title.slice(0, 200))
  })
  const submit = () => action(async () => {
    const order = found!.videos.map(v => v.youtube_id).filter(id => selected.includes(id))
    const result = await api<{ course_id: string; course_title: string; created: number; skipped: { title: string; reason: string }[] }>('/admin/youtube/import', { method: 'POST', body: JSON.stringify({ course_id: courseId, course_title: title, course_description: found!.kind === 'playlist' ? found!.description.slice(0, 5000) : '', video_ids: order, topic, level }) })
    setFound(null); setInput(''); setSelected([])
    await onImported(result.course_id, `${result.created} vidéo(s) ajoutée(s) à « ${result.course_title} ».` + (result.skipped.length ? ` Ignorée(s) : ${result.skipped.map(s => `${s.title} (${s.reason})`).join(', ')}.` : ''))
  })
  const available = found?.videos.filter(v => !v.problem) || []
  return <section className="detail"><h2>Ajouter des vidéos YouTube</h2><p className="muted small">Collez le lien d’une vidéo ou d’une playlist, ou saisissez des mots à rechercher.</p>
    {!configured && <p className="alert" role="alert">Clé YouTube absente : définissez YOUTUBE_API_KEY dans le fichier .env, puis redémarrez l’API.</p>}{error && <p className="alert" role="alert">{error}</p>}
    <form className="youtube-lookup" onSubmit={e => { e.preventDefault(); void lookup() }}><input aria-label="Lien ou recherche YouTube" placeholder="https://www.youtube.com/playlist?list=… ou « bases de Python »" required minLength={2} maxLength={200} value={input} onChange={e => setInput(e.target.value)}/><button className="secondary" disabled={busy || !configured}>{busy && !found ? 'Chargement…' : isLink ? 'Analyser le lien' : 'Rechercher'}</button></form>
    {found && !found.videos.length && <p>Aucune vidéo trouvée.</p>}
    {found && found.videos.length > 0 && <form onSubmit={e => { e.preventDefault(); void submit() }}>
      <div className="section-heading"><h3>{found.title || 'Résultats'}</h3><button type="button" className="text-button" onClick={() => setSelected(selected.length === available.length ? [] : available.map(v => v.youtube_id))}>{selected.length === available.length ? 'Tout désélectionner' : 'Tout sélectionner'}</button></div>
      {found.total !== undefined && found.total > found.videos.length && <p className="muted small">{found.videos.length} vidéos affichées sur {found.total} : les vidéos supprimées et celles au-delà des 200 premières sont absentes.</p>}
      <ul className="youtube-results">{found.videos.map(v => <li key={v.youtube_id}><label><input type="checkbox" disabled={!!v.problem} checked={selected.includes(v.youtube_id)} onChange={e => setSelected(e.target.checked ? [...selected, v.youtube_id] : selected.filter(id => id !== v.youtube_id))}/><img src={v.thumbnail} alt="" loading="lazy"/><span><strong>{v.title}</strong><small>{v.channel} · {v.problem || clock(v.duration)}</small></span></label></li>)}</ul>
      <div className="youtube-options"><label>Cours<select value={courseId} onChange={e => setCourseId(e.target.value)}><option value="">+ Nouveau cours</option>{courses.filter(c => !c.archived).map(c => <option key={c.id} value={c.id}>{c.title}</option>)}</select></label>
      {!courseId && <label>Titre du nouveau cours<input required maxLength={200} value={title} onChange={e => setTitle(e.target.value)}/></label>}
      <label>Thème<input required maxLength={100} placeholder="Programmation" value={topic} onChange={e => setTopic(e.target.value)}/></label><label>Niveau<select value={level} onChange={e => setLevel(e.target.value)}><option>Débutant</option><option>Intermédiaire</option><option>Avancé</option></select></label></div>
      <button className="primary" disabled={busy || !selected.length}>{busy ? 'Import en cours…' : `Ajouter ${selected.length} vidéo(s)`}</button>
    </form>}
  </section>
}
