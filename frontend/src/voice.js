import { MicVAD } from '@ricky0123/vad-web'
const num = (name, init, min, max) => {
  const x = Number(import.meta.env[name])
  return Number.isFinite(x) ? Math.min(max, Math.max(min, x)) : init
}
export async function capture(events) {
  const folder = new URL(import.meta.env.BASE_URL + 'relay-vad/', location.href)
    .href
  const lead = []
  let active = false,
    closed = false,
    silent = 0,
    hits = 0,
    noise = 0.002,
    frames = 0,
    trackStream
  const calibration = num('VITE_VAD_CALIBRATION_MS', 1800, 0, 4000)
  let remaining = calibration
  const preroll = num('VITE_VAD_PREROLL_MS', 300, 100, 700)
  const minSpeech = num('VITE_VAD_MIN_SPEECH_MS', 250, 64, 600)
  const silence = num('VITE_VAD_SILENCE_MS', 450, 200, 1200)
  const interrupt = num('VITE_VAD_INTERRUPT_THRESHOLD', 0.8, 0.4, 0.98)
  const speech = num('VITE_VAD_SPEECH_THRESHOLD', 0.7, 0.3, 0.95)
  const normalMs = num('VITE_VAD_START_CONFIRM_MS', 160, 64, 500)
  const bargeMs = num('VITE_VAD_INTERRUPT_CONFIRM_MS', 180, 64, 500)
  function finish() {
    if (active) events.end(silent)
    silent = hits = frames = 0
    lead.length = 0
    active = false
  }
  function calibrate() {
    if (active) finish()
    remaining = calibration
    noise = 0.002
    hits = 0
    lead.length = 0
    events.calibrate(remaining > 0)
  }
  function frame({ isSpeech: p }, raw) {
    if (closed) return
    const ms = raw.length / 16
    const rms = Math.sqrt(raw.reduce((n, x) => n + x * x, 0) / raw.length)
    const playing = events.playing()
    if (!playing && p < 0.15 && !active)
      noise = noise * 0.94 + 0.06 * Math.min(0.025, rms)
    if (remaining > 0) {
      remaining -= ms
      if (remaining <= 0) events.calibrate(false)
      return
    }
    const pcm = Int16Array.from(
      raw,
      (x) => Math.max(-1, Math.min(1, x)) * 32767,
    )
    if (!active) {
      lead.push(pcm)
      if (
        lead.length >
        Math.ceil(Math.max(preroll, minSpeech, bargeMs, normalMs) / ms) + 1
      )
        lead.shift()
      const bias =
        { Low: 0.09, Balanced: 0, High: -0.14 }[events.sensitivity()] || 0
      const threshold = Math.min(0.97, (playing ? interrupt : speech) + bias)
      const ok =
        p >= threshold && (rms > Math.min(0.012, noise * 1.3) || p > 0.95)
      hits = ok ? hits + ms : 0
      if (
        hits <
        (playing
          ? bargeMs
          : Math.max(normalMs, p > 0.94 ? normalMs : minSpeech))
      )
        return
      active = true
      events.start()
      lead.forEach(events.chunk)
      lead.length = 0
    } else {
      events.chunk(pcm)
      silent = p < 0.36 ? silent + ms : 0
      frames += ms
      if (silent >= silence || frames >= 59000) finish()
    }
  }
  const vad = await MicVAD.new({
    model: 'v5',
    baseAssetPath: folder,
    onnxWASMBasePath: folder,
    ortConfig: (ort) => {
      ort.env.wasm.numThreads = 1
    },
    startOnLoad: false,
    processorType: 'AudioWorklet',
    getStream: async () => {
      trackStream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: import.meta.env.VITE_MIC_AUTO_GAIN === 'true',
        },
      })
      trackStream.getAudioTracks()[0].onended = events.lost
      return trackStream
    },
    onFrameProcessed: frame,
  })
  function stop(flush = true) {
    closed = true
    if (flush) finish()
    trackStream?.getTracks().forEach((t) => t.stop())
    void vad.destroy()
  }
  try {
    calibrate()
    await vad.start()
    if (vad.errored) throw Error(vad.errored)
  } catch (err) {
    stop(false)
    throw err
  }
  return { stop, calibrate }
}
// Schedule each short WAV on one clock. Reveal its caption at the output boundary.
export class Player {
  sources = new Set()
  timers = new Set()
  epoch = 0
  chain = Promise.resolve()
  get busy() {
    return this.sources.size > 0
  }
  unlock() {
    if (!this.ctx || this.ctx.state === 'closed') this.ctx = new AudioContext()
    return this.ctx.resume()
  }
  clear() {
    this.epoch++
    for (const s of this.sources) {
      s.onended = null
      s.stop()
    }
    for (const id of this.timers) clearTimeout(id)
    this.timers.clear()
    this.sources.clear()
    this.next = 0
    this.chain = Promise.resolve()
  }
  close() {
    this.clear()
    if (this.ctx && this.ctx.state !== 'closed') void this.ctx.close()
  }
  enqueue(packet, show, fail) {
    const epoch = this.epoch
    this.chain = this.chain
      .then(async () => {
        if (epoch !== this.epoch) return
        const ctx = this.ctx
        if (!ctx || ctx.state !== 'running') throw Error('Playback unavailable')
        const data = Uint8Array.from(atob(packet.audio), (c) => c.charCodeAt(0))
        const buffer = await ctx.decodeAudioData(data.buffer)
        if (epoch !== this.epoch) return
        const source = ctx.createBufferSource()
        source.buffer = buffer
        source.connect(ctx.destination)
        const start = Math.max(ctx.currentTime + 0.012, this.next || 0)
        source.onended = () => this.sources.delete(source)
        source.start(start)
        this.sources.add(source)
        this.next = start + buffer.duration
        if (packet.caption) {
          const reveal = () => {
            this.timers.delete(timer)
            if (epoch !== this.epoch) return
            if (ctx.state !== 'running') {
              fail()
              return
            }
            const wait = start + (ctx.outputLatency || 0) - ctx.currentTime
            if (wait > 0) {
              timer = setTimeout(reveal, Math.max(4, wait * 1000))
              this.timers.add(timer)
            } else show(packet.caption)
          }
          let timer
          reveal()
        }
      })
      .catch(() => {
        if (epoch === this.epoch) fail()
      })
  }
  async drained(callback) {
    const epoch = this.epoch
    await this.chain
    const check = () => {
      this.timers.delete(id)
      if (epoch !== this.epoch) return
      if (!this.busy && !this.timers.size) callback()
      else {
        id = setTimeout(check, 35)
        this.timers.add(id)
      }
    }
    let id
    check()
  }
}
