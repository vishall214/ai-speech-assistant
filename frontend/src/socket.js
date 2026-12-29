import { Player, capture } from './voice'
const base =
  (location.protocol === 'https:' ? 'https' : 'http') +
  '://' +
  location.hostname +
  ':8000'
const voice =
  import.meta.env.VITE_WS_URL || base.replace(/^http/, 'ws') + '/ws/voice'
const chat = import.meta.env.VITE_CHAT_URL || base + '/api/chat'

export class Session {
  player = new Player()
  number = 0
  micToken = 0
  reconnectTimer = null
  reconnectAttempt = 0
  intentionalClose = false
  state = {
    connection: 'Connecting',
    phase: 'Ready',
    mode: '',
    rows: [],
    mic: false,
    notice: '',
    metrics: {},
    partial: '',
    calibrating: false,
    speechProbability: 0,
    noiseFloor: null,
    vadReady: true,
    micPreset: 'balanced',
  }
  constructor(render) {
    this.render = render
    const saved = localStorage.getItem('relay-mic-preset')
    this.state.micPreset =
      saved === 'low' || saved === 'high' ? saved : 'balanced'
  }
  set(changes) {
    this.state = { ...this.state, ...changes }
    this.render(this.state)
  }
  setMicPreset(preset) {
    if (!['low', 'balanced', 'high'].includes(preset)) return
    localStorage.setItem('relay-mic-preset', preset)
    this.set({ micPreset: preset })
  }
  add(role, content) {
    this.set({
      rows: [...this.state.rows, { role, content, id: this.number }].slice(
        -100,
      ),
    })
  }
  history() {
    return this.state.rows
      .slice(-10)
      .map(({ role, content }) => ({ role, content: content.slice(0, 4000) }))
  }
  connect() {
    if (
      this.ws &&
      (this.ws.readyState === WebSocket.OPEN ||
        this.ws.readyState === WebSocket.CONNECTING)
    )
      return
    clearTimeout(this.reconnectTimer)
    this.reconnectTimer = null
    this.intentionalClose = false
    this.disconnect()
    this.number = 0
    this.set({ connection: 'Connecting', mode: '', live: false, notice: '' })
    const ws = new WebSocket(voice)
    this.ws = ws
    ws.onopen = () => {
      if (ws === this.ws) {
        this.reconnectAttempt = 0
        this.send('start_session', { mime_type: 'audio/wav' })
      }
    }
    ws.onmessage = (e) => {
      if (ws === this.ws) this.receive(JSON.parse(e.data))
    }
    ws.onclose = () => {
      if (ws !== this.ws) return
      this.stopMic(false)
      this.cancel(false)
      this.set({
        connection: 'Offline',
        mode: '',
        live: false,
        notice: 'Voice disconnected. You can still try text chat.',
      })
      if (!this.intentionalClose) {
        const delay = Math.min(10000, 750 * 2 ** this.reconnectAttempt++)
        this.reconnectTimer = setTimeout(() => this.connect(), delay)
      }
    }
  }
  disconnect() {
    this.intentionalClose = true
    clearTimeout(this.reconnectTimer)
    this.reconnectTimer = null
    this.stopMic(false)
    this.cancel(false)
    const ws = this.ws
    this.ws = null
    ws?.close()
    this.player.close()
  }
  send(type, fields = {}) {
    if (this.ws?.readyState === 1)
      this.ws.send(JSON.stringify({ type, request_id: this.number, ...fields }))
  }
  cancel(signal = true) {
    this.number++
    clearTimeout(this.timeout)
    this.http?.abort()
    this.player.clear()
    if (signal) this.send('interrupt')
    this.set({ phase: 'Ready', partial: '' })
  }
  begin() {
    this.cancel(this.state.phase !== 'Ready')
    this.draft = ''
    this.failed = false
    this.done = false
    this.set({ notice: '', metrics: {} })
    this.started = performance.now()
  }
  wait() {
    const id = this.number
    this.answered = false
    this.set({ phase: 'Thinking', partial: '' })
    this.timeout = setTimeout(() => {
      if (id === this.number) {
        this.cancel()
        this.set({ notice: 'Request timed out. Please try again.' })
      }
    }, 75000)
  }
  async type(text) {
    if (!text.trim() || this.state.phase === 'Hearing') return
    this.begin()
    const history = this.history(),
      id = this.number
    this.add('user', text.trim())
    this.wait()
    if (this.state.connection === 'Connected' && this.ws.readyState === 1) {
      try {
        this.player.unlock().catch(() => {})
      } catch {
        /* text fallback */
      }
      this.send('text_message', { text: text.trim(), history })
      return
    }
    this.http = new AbortController()
    try {
      const r = await fetch(chat, {
        method: 'POST',
        signal: this.http.signal,
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: text.trim(), history }),
      })
      if (!r.ok) throw Error()
      const answer = await r.text()
      if (id === this.number) this.add('assistant', answer)
    } catch {
      if (id === this.number)
        this.set({ notice: 'Text chat unavailable. Check your backend.' })
    } finally {
      if (id === this.number) {
        clearTimeout(this.timeout)
        this.set({ phase: 'Ready' })
      }
    }
  }
  show(text) {
    if (!text) return
    const rows = [...this.state.rows]
    const last = rows.at(-1)
    if (last?.role === 'assistant' && last.id === this.number) {
      rows[rows.length - 1] = { ...last, content: last.content + text }
      this.set({ rows })
    } else this.add('assistant', text)
    if (!this.answered && !this.failed) {
      this.set({
        metrics: {
          ...this.state.metrics,
          playback_ms: Math.round(performance.now() - this.started),
        },
      })
    }
    this.answered = true
    this.set({ phase: this.failed ? 'Text reply' : 'Speaking' })
  }
  fallback() {
    this.failed = true
    this.player.clear()
    const last = this.state.rows.at(-1)
    const seen =
      last?.role === 'assistant' && last.id === this.number
        ? last.content.length
        : 0
    this.show(this.draft.slice(seen))
    this.set({
      notice: 'Audio unavailable. Showing the written reply.',
      phase: 'Text reply',
    })
    if (this.done) {
      clearTimeout(this.timeout)
      this.set({ phase: 'Ready' })
    }
  }
  receive(p) {
    if (p.type === 'session_ready') {
      this.set({
        connection: 'Connected',
        mode: p.mode,
        live: p.live_stt,
        notice: '',
      })
      return
    }
    if (
      p.type === 'interrupted' ||
      (p.request_id != null && p.request_id !== this.number)
    )
      return
    if (p.metrics)
      this.set({ metrics: { ...this.state.metrics, ...p.metrics } })
    switch (p.type) {
      case 'transcript_partial':
        this.set({ partial: p.text })
        break
      case 'transcript_final':
        this.add('user', p.text)
        this.set({ partial: '' })
        break
      case 'assistant_text':
        this.draft += p.text
        if (this.failed) this.show(p.text)
        break
      case 'assistant_audio':
        if (!this.failed)
          this.player.enqueue(
            p,
            (text) => this.show(text),
            () => this.fallback(),
          )
        break
      case 'text_only':
        this.fallback()
        break
      case 'assistant_done':
        this.done = true
        if (!this.failed && !this.player.ctx) {
          this.fallback()
        }
        this.player.drained(() => {
          clearTimeout(this.timeout)
          this.set({ phase: 'Ready' })
        })
        break
      case 'error':
        this.cancel()
        this.set({
          notice:
            p.code === 'STT_RATE_LIMIT'
              ? 'Voice recognition is temporarily unavailable. Try text chat or wait and retry.'
              : p.code === 'STT_QUOTA_EXHAUSTED'
                ? 'Voice recognition quota is exhausted. Use text chat.'
                : p.code === 'STT_AUTH_FAILED'
                  ? 'Voice recognition is not configured. Use text chat.'
                  : p.message || 'Request failed. Please retry.',
        })
        break
    }
  }
  stopMic(flush = true) {
    this.micToken++
    this.mic?.stop(flush)
    this.mic = null
    this.set({ mic: false, opening: false })
  }
  async toggle() {
    if (this.mic) {
      this.stopMic()
      return
    }
    const token = ++this.micToken
    this.set({ opening: true, notice: '' })
    try {
      const unlocked = this.player.unlock()
      await unlocked
      const mic = await capture({
        playing: () => this.player.busy,
        sensitivity: Number(import.meta.env.VITE_MIC_SENSITIVITY || 1),
        preset: this.state.micPreset,
        calibrationMs: Number(import.meta.env.VITE_VAD_CALIBRATION_MS || 1800),
        minSpeechMs: Number(import.meta.env.VITE_VAD_MIN_SPEECH_MS || 250),
        preRollMs: Number(import.meta.env.VITE_VAD_PREROLL_MS || 300),
        silenceMs: Number(import.meta.env.VITE_VAD_SILENCE_MS || 450),
        autoGainControl:
          (import.meta.env.VITE_MIC_AUTO_GAIN || 'false').toLower === 'true',
        calibrated: (noise) => {
          this.set({ calibrating: false, noiseFloor: noise, phase: 'Listening' })
        },
        calibrating: () => this.set({ calibrating: true }),
        probability: (probability) =>
          this.set({ speechProbability: probability }),
        vadWarning: (_error) => {
          if (import.meta.env.DEV)
            this.set({
              notice: 'Neural VAD unavailable. Using calibrated energy fallback.',
              vadReady: false,
            })
        },
        vadReady: (ready) => this.set({ vadReady: ready }),
        lost: () => this.stopMic(),
        start: () => {
          if (token !== this.micToken) return
          this.begin()
          this.send('audio_start', { history: this.history() })
          this.set({ phase: 'Hearing' })
        },
        chunk: (pcm) => {
          if (
            token === this.micToken &&
            this.ws?.readyState === 1 &&
            this.ws.bufferedAmount < 1024 * 1024
          )
            this.ws.send(pcm)
        },
        end: (silence) => {
          if (this.state.phase !== 'Hearing') return
          this.started = performance.now() - silence
          this.wait()
          this.send('audio_end')
        },
      })
      if (token !== this.micToken) {
        mic.stop(false)
        return
      }
      this.mic = mic
      this.set({ mic: true, opening: false })
    } catch {
      if (token === this.micToken)
        this.set({
          opening: false,
          notice:
            'Microphone unavailable. Allow access on localhost or HTTPS, or type below.',
        })
    }
  }
}
