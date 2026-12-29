// Calibrated local fallback gate.
export function detector(events) {
  let noise = events.noise || 0.003,
    hits = 0,
    silent = 0,
    active = false,
    frames = 0,
    calibrated = false,
    calibration = [],
    calibrationFrames = 0,
    calibrationStarted = false
  const lead = []
  const frameMs = 20
  const calibrationLimit = Math.max(
    45,
    Math.round((events.calibrationMs || 1800) / frameMs),
  )
  function finish() {
    if (active) events.end(silent)
    silent = hits = frames = 0
    lead.length = 0
    active = false
  }
  function feed(pcm) {
    if (!calibrationStarted) {
      calibrationStarted = true
      events.calibrating?.()
    }
    let sum = 0
    for (const s of pcm) sum += (s / 32768) ** 2
    const rms = Math.sqrt(sum / pcm.length)
    if (!calibrated) {
      if (rms < 0.12) calibration.push(rms)
      if (++calibrationFrames >= calibrationLimit) {
        calibration.sort((a, b) => a - b)
        const midpoint = Math.floor(calibration.length / 2)
        noise =
          calibration.length
            ? calibration[midpoint] || calibration[0]
            : rms
        events.calibrated(noise)
      }
      return
    }
    const sensitivity = Math.max(0.5, Math.min(2, events.sensitivity || 1))
    const startFloor = events.playing() ? 0.035 : 0.012
    const threshold = Math.max(startFloor, noise * 3.2) / sensitivity
    const voiced = rms > threshold
    if (!active) {
      lead.push(pcm)
      const preRoll = Math.max(10, Math.round((events.preRollMs || 300) / frameMs))
      if (lead.length > preRoll) lead.shift()
      if (!voiced && !events.playing()) {
        noise = Math.min(0.02, noise * 0.99 + rms * 0.01)
      }
      hits = voiced ? hits + 1 : 0
      if (hits < (events.playing() ? 9 : 8)) return
      active = true
      events.start()
      lead.forEach(events.chunk)
      lead.length = 0
      return
    }
    events.chunk(pcm)
    const endThreshold = Math.max(0.007, noise * 2) / sensitivity
    silent = rms > endThreshold ? 0 : silent + 1
    if (++frames >= 2950 || (frames >= 10 && silent >= 15)) finish()
  }
  return { feed, finish }
}

export async function capture(events) {
  const context = new AudioContext({ sampleRate: 16000 })
  let stream, node, vad = null
  let vadStarted = false
  let gateStarted = false
  const gate = detector({
    ...events,
    start: () => {
      if (!vadStarted) {
        gateStarted = true
        vadStarted = true
        events.start()
      }
    },
    end: (silence) => {
      if (!vadStarted) return
      if (gateStarted) {
        gateStarted = false
        vadStarted = false
        events.end(silence)
      }
    },
    chunk: (pcm) => {
      if (gateStarted || !vad) events.chunk(pcm)
    },
    calibrated: (noise) => {
      calibrated = true
      events.calibrated(noise)
    },
  })
  let calibrated = false
  let vadBlock = new Float32Array(0)
  let vadHits = 0
  let vadSilent = 0
  let vadLead = []
  let vadStartAt = 0
  const preset = events.preset || 'balanced'
  const thresholds = {
    low: [0.82, 0.67, 200],
    balanced: [0.70, 0.55, 160],
    high: [0.58, 0.43, 120],
  }
  let [speechThreshold, negativeThreshold, startConfirmMs] =
    thresholds[preset] || thresholds.balanced
  const configuredSpeech = Number(import.meta.env.VITE_VAD_SPEECH_THRESHOLD)
  if (configuredSpeech >= 0.05 && configuredSpeech <= 0.95)
    speechThreshold = configuredSpeech
  if (configuredSpeech >= 0.05 && configuredSpeech <= 0.95)
    negativeThreshold = Math.max(0.05, configuredSpeech - 0.15)
  const configuredConfirm = Number(import.meta.env.VITE_VAD_START_CONFIRM_MS)
  if (configuredConfirm >= 80 && configuredConfirm <= 500)
    startConfirmMs = configuredConfirm
  function stop(flush = true) {
    vad?.destroy().catch(() => {})
    if (node) {
      node.port.onmessage = null
      node.disconnect()
    }
    stream?.getTracks().forEach((t) => t.stop())
    if (context.state !== 'closed') void context.close()
    if (flush) gate.finish()
  }
  try {
    await context.resume()
    await context.audioWorklet.addModule(import.meta.env.BASE_URL + 'pcm.js')
    stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: Boolean(events.autoGainControl),
        channelCount: 1,
      },
    })
    try {
      const { MicVAD } = await import('@ricky0123/vad-web')
      vad = await MicVAD.new({
        model: 'legacy',
        startOnLoad: false,
        baseAssetPath: import.meta.env.BASE_URL + 'vad/',
        onnxWASMBasePath: import.meta.env.BASE_URL + 'vad/wasm/',
        positiveSpeechThreshold: speechThreshold,
        negativeSpeechThreshold: negativeThreshold,
        redemptionMs: events.silenceMs || 450,
        preSpeechPadMs: events.preRollMs || 300,
        minSpeechMs: events.minSpeechMs || 250,
        submitUserSpeechOnPause: false,
        onFrameProcessed: (probabilities) => {
          if (!calibrated) return
          const probability = probabilities.isSpeech
          const interrupt = events.playing()
          const configuredInterrupt = Number(
            import.meta.env.VITE_VAD_INTERRUPT_THRESHOLD,
          )
          const threshold = interrupt
            ? configuredInterrupt >= 0.05 && configuredInterrupt <= 0.95
              ? configuredInterrupt
              : Math.min(0.95, speechThreshold + 0.10)
            : speechThreshold
          if (probability >= threshold) {
            vadHits++
            vadSilent = 0
          } else {
            vadHits = 0
            vadSilent++
          }
          events.probability(probability)
          if (!vadStarted && vadHits >= Math.max(2, startConfirmMs / 96)) {
            vadStarted = true
            vadStartAt = performance.now()
            events.start()
            vadLead.forEach(events.chunk)
            vadLead.length = 0
          }
          if (vadStarted) {
            const idleFrames = vadSilent
            if (idleFrames * 96 >= (events.silenceMs || 450)) {
              vadStarted = false
              vadHits = vadSilent = 0
              vadLead.length = 0
              events.end(performance.now() - vadStartAt)
            }
          }
        },
        onVADMisfire: () => {
          vadHits = vadSilent = 0
        },
        onSpeechEnd: () => {
          if (vadStarted) {
            vadStarted = false
            vadHits = vadSilent = 0
            vadLead.length = 0
            events.end(0)
          }
        },
      })
      events.vadReady?.(true)
    } catch (error) {
      vad = null
      if (import.meta.env.DEV) events.vadWarning(error)
    }
    stream.getAudioTracks()[0].onended = events.lost
    node = new AudioWorkletNode(context, 'relay-capture')
    node.port.onmessage = (e) => {
      const pcm = e.data
      gate.feed(pcm)
      if (!calibrated) return
      vadLead.push(pcm)
      const leadFrames = Math.max(
        10,
        Math.round((events.preRollMs || 300) / 20),
      )
      if (vadLead.length > leadFrames) vadLead.shift()
      if (!vadStarted) {
        vadLead = vadLead.slice(-leadFrames)
      }
      vadBlock = Float32Array.of(...vadBlock, ...Array.from(pcm, (n) => n / 32768))
      if (vadBlock.length >= 1536) {
        const block = vadBlock.slice(0, 1536)
        vadBlock = vadBlock.slice(1536)
        if (vad) void vad.processFrame(block)
      }
      if (vadStarted && !gateStarted) {
        events.chunk(pcm)
      }
    }
    calibrated = true
    context
      .createMediaStreamSource(stream)
      .connect(node)
      .connect(context.destination)
    return { stop }
  } catch (e) {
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
