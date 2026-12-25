import { useEffect, useRef, useState } from 'react'
import type { Progress, Resource } from './api'
import { createCollector } from './collector'
import { createTracker } from './youtubeTracker.mjs'

declare global { interface Window { YT?: any; onYouTubeIframeAPIReady?: () => void } }
let loading: Promise<any> | null = null
function loadApi() {
  if (window.YT?.Player) return Promise.resolve(window.YT)
  return loading ??= new Promise((resolve, reject) => {
    const script = document.createElement('script')
    window.onYouTubeIframeAPIReady = () => resolve(window.YT)
    script.src = 'https://www.youtube.com/iframe_api'
    // Une prochaine ouverture pourra réessayer.
    script.onerror = () => { loading = null; script.remove(); reject(new Error('YouTube est inaccessible depuis ce navigateur.')) }
    document.head.appendChild(script)
  })
}
const ERRORS: Record<number, string> = { 2: 'Identifiant de vidéo invalide.', 5: 'Lecture impossible dans ce navigateur.', 100: 'Vidéo supprimée ou devenue privée.', 101: 'L’auteur n’autorise plus la lecture intégrée.', 150: 'L’auteur n’autorise plus la lecture intégrée.' }

export function YouTubePlayer({ resource, sessionId, initial, onProgress }: { resource: Resource; sessionId: string; initial: Progress; onProgress: (p: Progress) => void }) {
  const host = useRef<HTMLDivElement>(null)
  const [status, setStatus] = useState('Collecte active')
  const [error, setError] = useState('')
  useEffect(() => {
    let disposed = false, player: any = null, ready = false
    const resumeAt = initial.position_seconds > 1 && initial.position_seconds < resource.duration - 2 ? Math.floor(initial.position_seconds) : 0
    const position = (): number => ready ? player.getCurrentTime() ?? 0 : 0
    const collector = createCollector({ resourceId: resource.id, sessionId, position: () => tracker.position(), onStatus: setStatus, onProgress })
    const tracker = createTracker({ emit: collector.emit, duration: resource.duration, resumeAt })
    // YT.Player remplace cet élément par une iframe : il ne doit pas appartenir à React.
    const target = document.createElement('div')
    host.current!.appendChild(target)
    loadApi().then(YT => {
      if (disposed) return
      player = new YT.Player(target, {
        host: 'https://www.youtube-nocookie.com', videoId: resource.youtube_id, width: '100%', height: '100%',
        playerVars: { rel: 0, playsinline: 1, start: resumeAt || undefined, origin: window.location.origin },
        events: {
          onReady: () => { ready = true },
          onStateChange: ({ data }: { data: number }) => {
            const { PLAYING, PAUSED, BUFFERING, ENDED } = YT.PlayerState
            if (data === PLAYING) tracker.playing(position())
            if (data === BUFFERING) tracker.buffering(position())
            if (data === PAUSED) { tracker.paused(position()); void collector.flush() }
            if (data === ENDED) { tracker.ended(); void collector.flush() }
          },
          onPlaybackRateChange: ({ data }: { data: number }) => tracker.rateChanged(data, position()),
          onError: ({ data }: { data: number }) => setError(ERRORS[data] || `Lecture impossible (erreur YouTube ${data}).`),
        },
      })
    }).catch(e => { if (!disposed) setError(e.message) })
    const sampler = window.setInterval(() => { if (ready) tracker.tick(position()) }, 500)
    const visibility = () => { if (!ready) return; tracker.close(position()); collector.emit('visibility_change', { visible: document.visibilityState === 'visible' }); void collector.flush() }
    const pagehide = () => { if (ready) tracker.close(position()); void collector.flush(true) }
    document.addEventListener('visibilitychange', visibility)
    window.addEventListener('pagehide', pagehide)
    return () => {
      if (ready) tracker.close(position())
      disposed = true; ready = false
      collector.dispose(); clearInterval(sampler)
      document.removeEventListener('visibilitychange', visibility)
      window.removeEventListener('pagehide', pagehide)
      player?.destroy?.()
      host.current?.replaceChildren()
    }
  }, [resource.id, sessionId])
  return <>
    <div ref={host} className="youtube-frame" />
    {error && <p role="alert">{error} <a href={`https://www.youtube.com/watch?v=${resource.youtube_id}`} target="_blank" rel="noreferrer">Voir sur YouTube ↗</a> (lecture non enregistrée)</p>}
    <div className="player-tools"><span role="status">● {status}</span></div>
  </>
}
