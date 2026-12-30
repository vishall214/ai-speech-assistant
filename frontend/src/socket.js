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
  state = {
    connection: 'Connecting',
    sessionUsd: 0,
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
    vadReady: false,
    longPauses: localStorage.getItem('relay-pauses') === 'long',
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
  bill(cost) {
    this.set({ cost, sessionUsd: this.state.sessionUsd + cost.usd })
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
    this.disconnect()
    clearTimeout(this.retry)
    this.set({ connection: 'Connecting', mode: '',  notice: '' })
    const ws = new WebSocket(voice)
    this.ws = ws
    ws.onopen = () => {
      if (ws === this.ws) this.send('start_session', { mime_type: 'audio/wav' })
    }
    ws.onmessage = (e) => {
      if (ws === this.ws) this.receive(JSON.parse(e.data))
    }
    ws.onclose = () => {
      if (ws !== this.ws) return
      const attempt = this.attempt || 0
      if (attempt < 3) {
        this.attempt = attempt + 1
        this.retry = setTimeout(
          () => {
            if (this.ws === ws && this.state.phase === 'Ready') this.connect()
          },
          2500 * 2 ** attempt,
        )
      }
      this.stopMic(false)
      this.cancel(false)
      this.set({
        connection: 'Offline',
        mode: '',

        notice: 'Voice disconnected. You can still try text chat.',
      })
    }
  }
  disconnect() {
    clearTimeout(this.retry)
    clearTimeout(this.stable)
    this.stopMic(false)
    this.cancel(false)
    const ws = this.ws
    this.ws = null
    ws?.close()
    this.player.close()
  }
  bindWorkspace(key,refresh){this.key=key;this.refresh=refresh}
  editTurn(id){this.editId=id}
  context(){
    return this.state.current ? {workspace:this.key,chat:this.state.current._id,edit:this.editId} : {}
  }
  send(type, fields = {}) {
    if(type==='audio_start'||type==='text_message'){
      fields.context=this.context()
      this.editId=null
    }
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
    if(this.state.workspace && (!this.state.current||this.state.indexing))return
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
        body: JSON.stringify({ message: text.trim(), context:this.context(), history }),
      })
      if (!r.ok) throw Error()
      const usage = r.headers.get('X-Relay-Usage')
      if (usage) this.bill(JSON.parse(usage))
      const answer = await r.text()
      if (id === this.number) {
        this.add('assistant',answer)
        this.editId=null
        this.refresh?.()
      }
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
    } else {
      this.add('assistant', text)
      if(this.meta?.id===this.number)this.set({rows:this.state.rows.map(r=>r.id===this.number && r.role==='assistant'?{...r,...this.meta}:r)})
    }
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
      this.stable = setTimeout(() => {
        if (this.ws?.readyState === 1) this.attempt = 0
      }, 15000)
      this.set({
        connection: 'Connected',
        mode: p.mode, workspace:p.workspace,
        providers: p.providers,

        notice: '',
      })
      return
    }
    if (
      p.type === 'interrupted' ||
      (p.request_id != null && p.request_id !== this.number)
    )
      return
    if (p.type === 'transcript_final') this.set({ lastStt: p.provider })
    if (p.type === 'assistant_audio') this.set({ lastTts: p.provider })
    if (p.usage?.input != null) this.bill(p.usage)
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
        if(p.saved){
          this.meta={id:this.number,turn:p.saved,refs:p.refs}
          this.editId=null
          this.set({saved:p.saved, rows:this.state.rows.map(r=>r.id===this.number?{...r,turn:p.saved,refs:r.role==='assistant'?p.refs:[]}:r)})
          this.refresh?.()
        }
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
  setMicPreset(micPreset) {
    localStorage.setItem('relay-mic-preset', micPreset)
    this.set({micPreset})
  }
  stopMic(flush = true) {
    this.micToken++
    this.mic?.stop(flush)
    this.mic = null
    this.set({ mic: false, opening: false, calibrating: false, vadReady:false, speechProbability:0 })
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
        calibrate: (value) => {
          if (token === this.micToken) this.set({ calibrating: value })
        },
        longPauses: () => this.state.longPauses,
        preset: () => this.state.micPreset,
        diagnostics: changes => { if (token === this.micToken) this.set(changes) },
        playing: () => this.player.busy,
        lost: () => { if (token === this.micToken) this.stopMic() },
        start: () => {
          if (token !== this.micToken) return
          this.begin()
          this.send('audio_start', { history: this.history() })
          this.set({ phase: 'Hearing' })
        },
        chunk: (pcm) => {
          if (token === this.micToken && this.ws?.readyState === 1)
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
    } catch (error) {
      console.error(error.name, error.message)
      if (token === this.micToken)
        this.set({
          opening: false,
          calibrating: false,
          notice:
            'Microphone unavailable. Allow access on localhost or HTTPS, or type below.',
        })
    }
  }
}
