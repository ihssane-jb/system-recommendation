// Le lecteur YouTube ne signale pas les déplacements : ils sont déduits des positions observées.
const CHUNK = 10 // secondes par heartbeat
const MAX_INTERVAL = 50 // le serveur refuse plus de 60 s

export function createTracker({ emit, duration, resumeAt = 0, now = () => performance.now() }) {
  const clamp = value => Math.min(duration, Math.max(0, Number.isFinite(value) ? value : 0))
  let last = 0, start = null, time = now(), rate = 1, state = 'idle', resuming = resumeAt > 0

  function close() {
    if (start === null) return
    for (let from = start; last > from; from += MAX_INTERVAL) {
      const to = Math.min(last, from + MAX_INTERVAL)
      emit('heartbeat', { from_seconds: from, to_seconds: to }, to)
    }
    start = null
  }
  // Compare la position au temps écoulé ; un écart est un déplacement.
  function observe(value) {
    const position = clamp(value), at = now(), delta = position - last
    const expected = state === 'playing' ? (at - time) / 1000 * rate : 0
    time = at
    if (delta < -.75 || delta > expected + 1.5) {
      close()
      emit('seek', { from_seconds: last, to_seconds: position, reason: resuming ? 'resume' : 'user' }, position)
      resuming = false
      last = position
      if (state === 'playing') start = position
      return
    }
    // Le minuteur YouTube peut reculer de quelques millisecondes.
    if (delta > 0) last = position
  }
  return {
    tick(position) {
      if (state === 'idle') return
      observe(position)
      if (start !== null && last - start >= CHUNK) { close(); start = last }
    },
    playing(position) {
      if (state === 'playing') return
      observe(position)
      if (state !== 'buffering') emit('play', {}, last)
      emit('playing', {}, last)
      resuming = false
      state = 'playing'; start = last
    },
    paused(position) {
      if (state === 'idle' || state === 'paused') return
      observe(position); close(); state = 'paused'
      emit('pause', {}, last)
    },
    buffering(position) {
      // Le chargement initial ne suit aucune lecture.
      if (state !== 'playing') return
      observe(position); close(); state = 'buffering'
      emit('waiting', {}, last)
    },
    ended() {
      if (state === 'idle' || state === 'ended') return
      observe(duration); close(); state = 'ended'
      emit('ended', {}, last)
    },
    rateChanged(value, position) {
      if (value === rate) return
      if (state !== 'idle') observe(position)
      close()
      emit('rate_change', { from_rate: rate, to_rate: value }, last)
      rate = value
      if (state === 'playing') start = last
    },
    close(position) { if (state === 'playing') { observe(position); close(); start = last } },
    // Avant la première lecture, conserver le point de reprise.
    position: () => state === 'idle' ? resumeAt : last,
  }
}
