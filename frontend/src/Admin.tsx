import { useEffect, useState } from 'react'
import { api } from './api'
import './admin.css'
import { Analytics } from './Analytics'
import { Algorithms } from './Algorithms'
import { YouTubeImport } from './YouTubeImport'

type Course = { id: string; title: string; description: string; archived: boolean }
type Resource = { id: string; title: string; description: string; topic: string; level: string; kind: string; duration: number; tags: string[]; course_id: string; archived: boolean; ready: boolean; position: number }
const emptyResource = { title: '', description: '', topic: '', level: 'Débutant', kind: 'video', duration: 0, tags: [], course_id: '', archived: false, position: 0 } as Omit<Resource, 'id' | 'ready'>

export function Admin({ onChange }: { onChange: () => void }) {
  const [view, setView] = useState('content')
  const [courses, setCourses] = useState<Course[]>([]), [resources, setResources] = useState<Resource[]>([])
  const [course, setCourse] = useState({ id: '', title: '', description: '', archived: false })
  const [resource, setResource] = useState({ ...emptyResource, id: '', ready: false })
  const [tags, setTags] = useState(''), [filter, setFilter] = useState('')
  const [busy, setBusy] = useState(false), [message, setMessage] = useState(''), [error, setError] = useState('')
  async function reload() { const [c, r] = await Promise.all([api<Course[]>('/admin/courses'), api<Resource[]>('/admin/resources')]); setCourses(c); setResources(r); onChange() }
  useEffect(() => { void reload().catch(e => setError(e.message)) }, [])
  async function run(action: () => Promise<void>) { setBusy(true); setError(''); setMessage(''); try { await action(); await reload() } catch (e) { setError((e as Error).message) } finally { setBusy(false) } }
  const menu = <nav className="admin-tabs" aria-label="Administration">{[['content', 'Contenus et comptes'], ['analytics', 'Interactions'], ['algorithms', 'Algorithmes']].map(([id, label]) => <button key={id} aria-pressed={view === id} onClick={() => setView(id)}>{label}</button>)}</nav>
  if (view === 'analytics') return <>{menu}<Analytics /></>
  if (view === 'algorithms') return <>{menu}<Algorithms /></>
  return <section className="admin">{menu}<span className="eyebrow">GESTION DES CONTENUS</span><h1>Administration</h1>{error && <p role="alert" className="alert">{error}</p>}{message && <p role="status">{message}</p>}
    <YouTubeImport courses={courses} onImported={async (courseId, text) => { setMessage(text); setError(''); setFilter(courseId); await reload() }}/>
    <div className="admin-grid"><section className="detail"><h2>{course.id ? 'Modifier le cours' : 'Créer un cours'}</h2><form onSubmit={e => { e.preventDefault(); void run(async () => { await api('/admin/courses' + (course.id ? '/' + course.id : ''), { method: course.id ? 'PUT' : 'POST', body: JSON.stringify(course) }); setCourse({ id: '', title: '', description: '', archived: false }); setMessage('Cours enregistré') }) }}>
      <label>Titre<input required maxLength={200} value={course.title} onChange={e => setCourse({ ...course, title: e.target.value })}/></label><label>Description<textarea value={course.description} onChange={e => setCourse({ ...course, description: e.target.value })}/></label>
      <label><input type="checkbox" checked={course.archived} onChange={e => setCourse({ ...course, archived: e.target.checked })}/> Archiver le cours et masquer ses ressources</label><button className="primary" disabled={busy}>Enregistrer le cours</button><button type="button" className="text-button" onClick={() => setCourse({ id: '', title: '', description: '', archived: false })}>Nouveau cours</button>
    </form><h3>Cours existants</h3>{courses.map(c => <button className="admin-row" key={c.id} onClick={() => setCourse(c)}>{c.title} {c.archived ? '· Archivé' : ''} <span>Modifier →</span></button>)}</section>
    <section className="detail" id="resource-form"><h2>Modifier une ressource</h2>{!resource.id ? <p className="muted">Choisissez une ressource dans la liste ci-dessous. Pour en ajouter, utilisez « Ajouter des vidéos YouTube ».</p> : <form onSubmit={e => { e.preventDefault(); void run(async () => {
      const saved = await api<Resource>('/admin/resources/' + resource.id, { method: 'PUT', body: JSON.stringify({ ...resource, tags: tags.split(',').map(t => t.trim()).filter(Boolean) }) })
      setResource(saved); setMessage('Ressource enregistrée')
    }) }}>
      <label>Cours<select required value={resource.course_id || ''} onChange={e => setResource({ ...resource, course_id: e.target.value })}><option value="">Choisir un cours</option>{courses.map(c => <option key={c.id} value={c.id}>{c.title}{c.archived ? ' (archivé)' : ''}</option>)}</select></label>
      <label>Titre<input required maxLength={200} value={resource.title} onChange={e => setResource({ ...resource, title: e.target.value })}/></label><label>Description<textarea value={resource.description} onChange={e => setResource({ ...resource, description: e.target.value })}/></label>
      <label>Thème<input required value={resource.topic} onChange={e => setResource({ ...resource, topic: e.target.value })}/></label><label>Niveau<select value={resource.level} onChange={e => setResource({ ...resource, level: e.target.value })}><option>Débutant</option><option>Intermédiaire</option><option>Avancé</option></select></label>
      <label>Ordre dans le cours<input type="number" min="0" step="1" required value={resource.position} onChange={e => setResource({ ...resource, position: Number(e.target.value) })}/></label>
      <label>Mots-clés séparés par des virgules<input value={tags} onChange={e => setTags(e.target.value)}/></label>
      <label><input type="checkbox" checked={resource.archived} onChange={e => setResource({ ...resource, archived: e.target.checked })}/> Archiver cette ressource</label><button className="primary" disabled={busy}>{busy ? 'Enregistrement…' : 'Enregistrer la ressource'}</button><button type="button" className="text-button" onClick={() => setResource({ ...emptyResource, id: '', ready: false })}>Fermer</button>
    </form>}</section></div>
    <section className="detail"><h2>Ressources</h2><label>Cours<select value={filter} onChange={e => setFilter(e.target.value)}><option value="">Tous les cours</option>{courses.map(c => <option key={c.id} value={c.id}>{c.title}</option>)}</select></label>{resources.filter(r => !filter || r.course_id === filter).map(r => <button key={r.id} className="admin-row" onClick={() => { setResource(r); setTags(r.tags.join(', ')); document.getElementById('resource-form')?.scrollIntoView({ behavior: 'smooth' }) }}>{r.title} · {r.archived ? 'Archivée' : r.ready ? 'Disponible' : 'Brouillon'}<span>Modifier →</span></button>)}</section>
    <section className="detail"><h2>Créer un compte apprenant</h2><form onSubmit={e => { e.preventDefault(); const form = e.currentTarget, data = new FormData(form); void run(async () => { await api('/admin/learners', { method: 'POST', body: JSON.stringify(Object.fromEntries(data)) }); form.reset(); setMessage('Compte apprenant créé. Transmettez les identifiants au participant.') }) }}><label>E-mail<input name="email" type="email" required autoComplete="off"/></label><label>Mot de passe initial (12 caractères minimum)<input name="password" type="password" required minLength={12} autoComplete="new-password"/></label><button className="primary" disabled={busy}>Créer le compte</button></form></section>
  </section>
}
