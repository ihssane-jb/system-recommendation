import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { api, ApiError, hasToken, setToken, type Progress, type Resource } from './api'
import { VideoPlayer } from './VideoPlayer'
import { YouTubePlayer } from './YouTubePlayer'
import './style.css'
import { Admin } from './Admin'

type Method = { id: string; name: string; family: string; available: boolean }
type User = { email: string; interests: string[]; level: string; role: string }
type Selection = { resource: Resource; sessionId: string; progress: Progress; feedback: { favorite: boolean; useful: boolean | null } }

function App() {
  const [user, setUser] = useState<User | null>(null)
  const [error, setError] = useState('')
  const [restoring, setRestoring] = useState(hasToken)
  const [busy, setBusy] = useState(false)
  const [items, setItems] = useState<Resource[]>([])
  const [recommendations, setRecommendations] = useState<Resource[]>([])
  const [methods, setMethods] = useState<Method[]>([]), [families, setFamilies] = useState<{ id: string; name: string }[]>([])
  const [recommendationInfo, setRecommendationInfo] = useState('')
  const [algorithm, setAlgorithm] = useState('tfidf')
  const [q, setQ] = useState(''), [kind, setKind] = useState('')
  const [courses, setCourses] = useState<{ id: string; title: string }[]>([])
  const [courseId, setCourseId] = useState('')
  const [selection, setSelection] = useState<Selection | null>(null)
  const [interests, setInterests] = useState(''), [level, setLevel] = useState('')
  const [hasMore, setHasMore] = useState(false)
  const [adminView, setAdminView] = useState(false)
  const [revision, setRevision] = useState(0)
  const [notice, setNotice] = useState('')

  function signIn(me: User) { setUser(me); setInterests(me.interests.join(', ')); setLevel(me.level) }
  // Après un rechargement, reprendre la session de l’onglet.
  useEffect(() => {
    if (!hasToken()) return
    api<User>('/me').then(signIn).catch(e => {
      if (e instanceof ApiError && e.status === 401) { setToken(''); setError('Session expirée : reconnectez-vous.') }
      else setError('Serveur injoignable : rechargez la page dans un instant.')
    }).finally(() => setRestoring(false))
  }, [])
  useEffect(() => {
    if (!user) return
    let active = true
    api<{ id: string; title: string }[]>('/courses').then(data => { if (active) setCourses(data) }).catch(e => { if (active) setError(e.message) })
    api<Resource[]>(`/resources?q=${encodeURIComponent(q)}&kind=${kind}&course_id=${encodeURIComponent(courseId)}`).then(data => { if (active) { setItems(data); setHasMore(data.length === 20) } }).catch(e => { if (active) setError(e.message) })
    return () => { active = false }
  }, [user, q, kind, courseId, revision])
  useEffect(() => {
    if (!user) return
    let active = true
    setRecommendations([]); setRecommendationInfo('Calcul des recommandations…')
    api<{ algorithms: Method[]; families: { id: string; name: string }[] }>('/algorithms').then(data => { if (active) { setMethods(data.algorithms); setFamilies(data.families) } }).catch(e => { if (active) setError(e.message) })
    api(`/recommendations?algorithm=${algorithm}`).then(data => { if (active) { setRecommendations(data.items); setRecommendationInfo(data.fallback ? 'Profil sans signal exploitable pour cette méthode : classement par popularité.' : data.reason) } }).catch(e => { if (active) { setError(e.message); setRecommendationInfo('Calcul indisponible pour cette méthode.') } })
    return () => { active = false }
  }, [user, algorithm, revision])
  // Après le rendu, amener la ressource ouverte à l’écran.
  useEffect(() => { if (selection) document.getElementById('lecture')?.scrollIntoView({ behavior: 'smooth' }) }, [selection?.sessionId])

  async function loadMore() {
    setBusy(true)
    try {
      const data = await api<Resource[]>(`/resources?q=${encodeURIComponent(q)}&kind=${kind}&course_id=${encodeURIComponent(courseId)}&offset=${items.length}`)
      setItems([...items, ...data]); setHasMore(data.length === 20)
    } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }
  async function login(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError('')
    const data = new FormData(event.currentTarget)
    try {
      const auth = await api('/auth/login', { method: 'POST', body: JSON.stringify(Object.fromEntries(data)) })
      setToken(auth.access_token)
      signIn(await api<User>('/me'))
    } catch (e) { setToken(''); setError((e as Error).message) }
    finally { setBusy(false) }
  }
  async function open(resource: Resource) {
    setError(''); setBusy(true)
    try {
      const [session, progress, feedback] = await Promise.all([api(`/resources/${resource.id}/sessions`, { method: 'POST' }), api<Progress>(`/resources/${resource.id}/progress`), api(`/resources/${resource.id}/feedback`)])
      const access = await api(`/resources/${resource.id}/access-url`)
      setSelection({ resource: { ...resource, url: access.url }, sessionId: session.session_id, progress, feedback })
    } catch (e) { setError((e as Error).message) }
    finally { setBusy(false) }
  }
  async function feedback(value: Selection['feedback']) {
    if (!selection) return
    try {
      await api(`/resources/${selection.resource.id}/feedback`, { method: 'PUT', body: JSON.stringify(value) })
      setSelection(previous => previous ? { ...previous, feedback: value } : previous)
    } catch (e) { setError((e as Error).message) }
  }
  async function logout() {
    try { await api('/auth/logout', { method: 'POST' }); setSelection(null); setToken(''); setUser(null); setAdminView(false); setItems([]); setRecommendations([]); setError('') }
    catch (e) { setError((e as Error).message) }
  }
  const card = (r: Resource) => <button className="resource-card" key={r.id} onClick={() => void open(r)} disabled={busy}>
    <div className={`cover ${r.kind}`}>{r.youtube_id && <img src={`https://i.ytimg.com/vi/${r.youtube_id}/mqdefault.jpg`} alt="" loading="lazy"/>}<span>{r.kind === 'video' ? '▶' : '↗'}</span><small>{r.kind === 'video' ? `${Math.max(1, Math.round(r.duration / 60))} min` : 'PDF'}</small></div>
    <div className="card-body"><span className="eyebrow">{r.topic}</span><h3>{r.title}</h3><p>{r.description}</p><footer>{r.level}<span>{r.kind === 'video' ? 'Vidéo' : 'Document'}</span></footer></div>
  </button>

  return <div className="app"><aside><a href="/" className="brand"><span>l.</span>learning lab</a><p className="nav-label">VOTRE ESPACE</p>{user?.role === 'admin' && <button className="secondary" onClick={() => { setAdminView(!adminView); setSelection(null); setRevision(r => r + 1) }}>{adminView ? 'Retour apprenant' : 'Administration'}</button>}<a href="#catalogue" className="nav-item">▦ &nbsp; Explorer</a><div className="aside-note"><span>LE LABORATOIRE</span><p>Apprendre.<br/>Observer.<br/>Expérimenter.</p><small>Un terrain d’exploration des systèmes de recommandation.</small></div><small className="version">PILOTE · VERSION 0.5</small></aside>
    <main><header><span>Espace d’apprentissage <span className="muted">/ Explorer</span></span>{user && <button className="text-button" onClick={() => void logout()}>Déconnexion</button>}</header>
      {error && <div role="alert" className="alert">{error} <button onClick={() => setError('')} aria-label="Fermer l’erreur">×</button></div>}
      {restoring ? <p role="status">Reprise de votre session…</p> : !user ? <section className="login"><span className="eyebrow">BIENVENUE AU LAB</span><h1>Votre prochaine<br/>découverte commence ici.</h1><p>Connectez-vous pour explorer les ressources et retrouver votre progression.</p><form onSubmit={login}><label>Adresse e-mail<input name="email" type="email" autoComplete="username" required /></label><label>Mot de passe<input name="password" type="password" autoComplete="current-password" required /></label><button className="primary" disabled={busy}>{busy ? 'Connexion…' : 'Entrer dans le laboratoire →'}</button></form><p className="privacy">Pilote pédagogique : les actions de lecture, pauses, déplacements et portions visionnées sont enregistrés pour expérimenter les recommandations. Ils ne mesurent pas votre compréhension. Les identifiants du pilote sont fournis par votre enseignant.</p></section> : <>
      <div hidden={adminView}>{/* Keep learner view mounted; refresh after admin changes. */}<section className="hero"><span className="eyebrow">LA CURIOSITÉ COMME POINT DE DÉPART</span><h1>Un peu plus loin,<br/><em>à chaque découverte.</em></h1><p>Explorez les ressources, avancez à votre rythme et construisez votre parcours.</p><div className="hero-badge">↗<span>VOTRE PARCOURS<br/><strong>À vous de l’explorer</strong></span></div></section>
      <section className="profile"><div><h2>Vos centres d’intérêt</h2><p>Quelques mots pour orienter vos recommandations.</p></div><form onSubmit={async e => { e.preventDefault(); setError(''); setNotice(''); try { const result = await api('/me/profile', { method: 'PATCH', body: JSON.stringify({ interests: interests.split(',').map(s => s.trim()).filter(Boolean), level }) }); setUser({ ...user, interests: result.interests, level: result.level }); setNotice('Profil enregistré') } catch (e) { setError((e as Error).message) } }}><input aria-label="Centres d’intérêt séparés par des virgules" placeholder="vidéo, recommandation, évaluation…" value={interests} onChange={e => setInterests(e.target.value)}/><select aria-label="Votre niveau" value={level} onChange={e => setLevel(e.target.value)}><option value="">Niveau non précisé</option><option>Débutant</option><option>Intermédiaire</option><option>Avancé</option></select><button className="secondary">Enregistrer</button></form>{notice && <small role="status">{notice}</small>}</section>
      {selection && <section className="detail" id="lecture"><button className="text-button" onClick={() => { setSelection(null); window.setTimeout(() => setRevision(r => r + 1), 600) /* laisser partir les dernières interactions */ }}>← Fermer la ressource</button><h2>{selection.resource.title}</h2><p className="resource-description">{selection.resource.description}</p>{selection.resource.youtube_id ? <YouTubePlayer key={selection.sessionId} resource={selection.resource} sessionId={selection.sessionId} initial={selection.progress} onProgress={progress => setSelection(previous => previous?.sessionId === selection.sessionId ? { ...previous, progress } : previous)} /> : selection.resource.kind === 'video' ? <VideoPlayer key={selection.sessionId} resource={selection.resource} sessionId={selection.sessionId} initial={selection.progress} onProgress={progress => setSelection(previous => previous?.sessionId === selection.sessionId ? { ...previous, progress } : previous)} /> : <a className="primary file-link" href={selection.resource.url} target="_blank" rel="noreferrer" onClick={() => { void api('/events/batch', { method: 'POST', body: JSON.stringify({ events: [{ schema_version: 1, event_id: crypto.randomUUID(), session_id: selection.sessionId, sequence: 1, resource_id: selection.resource.id, event_type: 'resource_download', occurred_at: new Date().toISOString(), position_seconds: 0, payload: {} }] }) }).catch(e => setError(e.message)) }}>Ouvrir le document ↗</a>}
      {selection.resource.kind === 'video' && <div className="progress"><progress max="1" value={selection.progress.coverage}/><span>{Math.round(selection.progress.coverage * 100)} % visionné · {selection.progress.event_count} interactions enregistrées</span></div>}
      <div className="feedback"><button aria-pressed={selection.feedback.favorite} onClick={() => void feedback({ ...selection.feedback, favorite: !selection.feedback.favorite })}>{selection.feedback.favorite ? '★ Dans mes favoris' : '☆ Ajouter aux favoris'}</button><span>Cette ressource vous aide ?</span><button aria-pressed={selection.feedback.useful === true} onClick={() => void feedback({ ...selection.feedback, useful: true })}>Oui</button><button aria-pressed={selection.feedback.useful === false} onClick={() => void feedback({ ...selection.feedback, useful: false })}>Pas encore</button></div></section>}
      <section><div className="section-heading"><div><span className="eyebrow">UNE PISTE POUR CONTINUER</span><h2>Pour vous</h2></div><label className="algorithm">Méthode <select value={algorithm} onChange={e => setAlgorithm(e.target.value)}>{methods.length ? families.map(f => <optgroup key={f.id} label={f.name}>{methods.filter(m => m.family === f.id).map(m => <option key={m.id} value={m.id} disabled={!m.available}>{m.name}{!m.available ? ' · modèle à préparer' : ''}</option>)}</optgroup>) : <option value="tfidf">TF-IDF</option>}</select></label></div><p className="muted small" role="status">{recommendationInfo}</p><div className="cards">{recommendations.map(card)}</div></section>
      <section id="catalogue"><div className="section-heading"><div><span className="eyebrow">À EXPLORER</span><h2>Le catalogue</h2></div><span className="muted">{items.length}{hasMore ? '+' : ''} ressources</span></div><div className="filters"><input aria-label="Rechercher une ressource" placeholder="Rechercher une ressource…" value={q} onChange={e => setQ(e.target.value)}/><select aria-label="Cours" value={courseId} onChange={e => setCourseId(e.target.value)}><option value="">Tous les cours</option>{courses.map(c => <option key={c.id} value={c.id}>{c.title}</option>)}</select><select aria-label="Type de ressource" value={kind} onChange={e => setKind(e.target.value)}><option value="">Tous les formats</option><option value="video">Vidéos</option><option value="file">Documents</option></select></div><div className="cards">{items.map(card)}</div>{hasMore && <button className="secondary more" disabled={busy} onClick={() => void loadMore()}>Afficher plus</button>}{items.length === 0 && <p>Aucune ressource ne correspond à votre recherche.</p>}</section>
      <p className="privacy">Vos interactions servent aux expérimentations du cours. Une pause ou un retour arrière ne permet pas de conclure à une difficulté. Contactez votre enseignant pour toute demande sur vos données.</p>
      </div>{adminView && <Admin onChange={() => setRevision(r => r + 1)} />}
      </>}
    </main></div>
}
createRoot(document.getElementById('root')!).render(<App />)
