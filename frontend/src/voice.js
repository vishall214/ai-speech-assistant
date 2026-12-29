// Local energy gate with pre-roll, start confirmation and a trailing silence timer.
export function detector(events) {
  let noise = 0.003,
    hits = 0,
    silent = 0,
    active = false,
    frames = 0
  const lead = []
  function finish() {
    if (active) events.end(silent * 20)
    active = false
    silent = hits = frames = 0
    lead.length = 0
  }
  function feed(pcm) {
    let sum = 0
    for (const s of pcm) sum += (s / 32768) ** 2
    const rms = Math.sqrt(sum / pcm.length)
    const sensitivity = Math.max(0.5, Math.min(2, events.sensitivity || 1))
    const startFloor = events.playing() ? 0.035 : 0.012
    const threshold =
      Math.max(startFloor, noise * 3.2) / sensitivity
    const voiced = rms > threshold
    if (!active) {
      lead.push(pcm)
      if (lead.length > 12) lead.shift()
      if (!voiced) noise = Math.min(0.02, noise * 0.96 + rms * 0.04)
      hits = voiced ? hits + 1 : 0
      if (hits < (events.playing() ? 6 : 4)) return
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
  let stream, node
  const gate = detector(events)
  function stop(flush = true) {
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
        autoGainControl: true,
        channelCount: 1,
      },
    })
    stream.getAudioTracks()[0].onended = events.lost
    node = new AudioWorkletNode(context, 'relay-capture')
    node.port.onmessage = (e) => gate.feed(e.data)
    context
      .createMediaStreamSource(stream)
      .connect(node)
      .connect(context.destination)
    return { stop }
  } catch (e) {
    stop(false)
    throw e
  }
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
