import test from 'node:test'
import assert from 'node:assert/strict'
import { createTracker } from '../src/youtubeTracker.mjs'

function setup(options = {}) {
  const events = []
  let clock = 0
  const tracker = createTracker({ duration: 200, now: () => clock, emit: (type, payload, position) => events.push({ type, position, ...payload }), ...options })
  const play = (from, to, rate = 1) => { for (let p = from; p <= to; p++) { tracker.tick(p); clock += 1000 / rate } }
  return { events, tracker, play, wait: s => { clock += s * 1000 }, of: type => events.filter(e => e.type === type) }
}
const covered = rows => rows.reduce((n, e) => n + e.to_seconds - e.from_seconds, 0)

test('lecture continue : intervalles contigus, sans saut', () => {
  const { tracker, play, of } = setup()
  tracker.playing(0); play(0, 25); tracker.paused(25)
  assert.equal(covered(of('heartbeat')), 25)
  assert.equal(of('seek').length, 0)
  assert.deepEqual(of('heartbeat').map(e => e.from_seconds), [0, 10, 20])
})
test('saut et retour : la portion sautée n’est jamais comptée', () => {
  const { tracker, play, of } = setup()
  tracker.playing(0); play(0, 30); tracker.buffering(90); tracker.playing(90); play(90, 120); tracker.tick(100); play(100, 120); tracker.paused(120)
  assert.deepEqual(of('seek').map(e => [e.from_seconds, e.to_seconds]), [[30, 90], [120, 100]])
  assert.equal(covered(of('heartbeat')), 80)
  assert.ok(of('heartbeat').every(e => e.to_seconds <= 30 || e.from_seconds >= 90))
})
test('déplacement pendant la pause', () => {
  const { tracker, play, wait, of } = setup()
  tracker.playing(0); play(0, 5); tracker.paused(5); wait(60); tracker.tick(5); assert.equal(of('seek').length, 0)
  tracker.tick(80); tracker.playing(80)
  assert.deepEqual(of('seek').map(e => e.to_seconds), [80])
})
test('reprise automatique distinguée des déplacements volontaires', () => {
  const { tracker, play, of } = setup({ resumeAt: 50 })
  assert.equal(tracker.position(), 50)
  tracker.buffering(50); tracker.playing(50); play(50, 55); tracker.tick(10)
  assert.deepEqual(of('seek').map(e => e.reason), ['resume', 'user'])
})
test('vitesse double et onglet ralenti : pas de faux saut, intervalles bornés', () => {
  const { tracker, play, wait, of } = setup()
  tracker.playing(0); tracker.rateChanged(2, 0); play(0, 20, 2)
  wait(60); tracker.tick(140); tracker.paused(140)
  assert.equal(of('seek').length, 0)
  assert.equal(covered(of('heartbeat')), 140)
  assert.ok(of('heartbeat').every(e => e.to_seconds - e.from_seconds <= 60))
})
test('fin de vidéo et position hors durée', () => {
  const { tracker, play, of } = setup({ duration: 12 })
  tracker.playing(0); play(0, 12); tracker.ended(); tracker.ended()
  assert.equal(of('ended').length, 1)
  assert.equal(covered(of('heartbeat')), 12)
})
