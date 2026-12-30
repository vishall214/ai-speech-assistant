import {Workspace,Actions} from './Workspace'
import { ProviderPanel } from './ProviderPanel'
import { useEffect, useRef, useState } from 'react'
import {
  AudioLines,
  ArrowUp,
  Mic,
  MicOff,
  RotateCw,
  Square,
  Trash2,
  Activity,
  Headphones,
} from 'lucide-react'
import { Session } from './socket'

const levels = [
  10, 15, 9, 26, 19, 35, 13, 24, 44, 29, 20, 53, 35, 66, 31, 18, 36, 54, 27, 78,
  46, 28, 62, 28, 45, 20, 11, 37, 17, 28, 9, 18, 8,
]
export default function App() {
  const [snapshot, set] = useState(null)
  const [bot] = useState(() => new Session(set))
  const s = snapshot || bot.state
  const [input, edit] = useState('')
  const log = useRef(null)
  useEffect(() => {
    bot.connect()
    return () => bot.disconnect()
  }, [bot])
  useEffect(() => {
    const panel = log.current
    const bottom = () => {
      panel.scrollTop = panel.scrollHeight
    }
    const observer = new ResizeObserver(bottom)
    observer.observe(panel)
    bottom()
    return () => observer.disconnect()
  }, [s.rows, s.phase, s.partial])
  const waiting = s.phase === 'Thinking',
    talking = s.phase === 'Speaking',
    hearing = s.phase === 'Hearing'
  const ready = s.connection === 'Connected' && (!s.workspace || (s.current && !s.indexing))
  const label = s.calibrating
    ? 'Calibrating microphone…'
    : hearing
      ? 'Listening…'
      : waiting
        ? 'Preparing reply…'
        : talking
          ? 'Speaking'
          : s.mic
            ? 'Listening'
            : ready
              ? 'Ready to talk'
              : 'Text chat'
  const stats = [
    ['Transcription', 'stt_ms'],
    ['First token', 'first_token_ms'],
    ['TTS startup', 'tts_first_ms'],
    ['Server audio', 'first_audio_ms'],
    ['Playback', 'playback_ms'],
  ]
  function submit(e) {
    e.preventDefault()
    if (input.trim() && !hearing) {
      bot.type(input)
      edit('')
    }
  }
  return (
    <main>
      <header>
        <div className="brand">
          <i>
            <AudioLines size={23} />
          </i>
          Relay
        </div>
        <div className="network">
          <b className={ready ? 'green' : ''} />
          {ready
            ? s.mode === 'team'
              ? 'Live session'
              : 'Demo session'
            : s.connection}
          {s.connection === 'Offline' && (
            <button aria-label="Reconnect" onClick={() => bot.connect()}>
              <RotateCw size={17} />
            </button>
          )}
        </div>
      </header>
      {s.workspace && <Workspace bot={bot} s={s} reset={edit}/>}<section className="workspace">
        <aside>
          <div className="eyebrow">
            <Headphones size={16} /> VOICE STUDIO
          </div>
          <div className={'visual ' + (s.mic || talking ? 'moving' : '')}>
            <div className="orb">
              <div className="wave">
                {levels.map((h, i) => (
                  <span
                    key={i}
                    style={{
                      height: h + '%',
                      animationDelay: -i * 0.122 + 's',
                    }}
                  />
                ))}
              </div>
            </div>
          </div>
          <h1 role="status">{label}</h1>
          <p className="hint">
            {s.mic
              ? 'Speak English. Pause for a reply or speak again to interrupt.'
              : 'Turn on the mic for hands-free conversation.'}
          </p>
          <div className="controls">
            <button
              className="talk"
              disabled={!ready || s.opening}
              onClick={() => bot.toggle()}
            >
              {s.mic ? <MicOff size={18} /> : <Mic size={18} />}
              {s.mic ? 'Pause mic' : s.opening ? 'Opening…' : 'Start voice'}
            </button>
            {(waiting || talking) && (
              <button
                className="stop"
                aria-label="Stop response"
                onClick={() => bot.cancel()}
              >
                <Square size={16} fill="currentColor" />
              </button>
            )}
          </div>
          <details className="mic-settings">
            <summary>Microphone settings</summary>
            <label>
              Sensitivity
              <select
                value={s.micPreset}
                onChange={(e) => bot.setMicPreset(e.target.value)}
                aria-label="Microphone sensitivity"
              >
                <option value="low">Low sensitivity</option>
                <option value="balanced">Balanced</option>
                <option value="high">High sensitivity</option>
              </select>
            </label>
            <label>
              Pause before reply
              <select aria-label="Pause before reply" value={s.longPauses ? 'long' : 'normal'}
                onChange={e => {
                  localStorage.setItem('relay-pauses', e.target.value)
                  bot.set({longPauses: e.target.value === 'long'})
                }}>
                <option value="normal">Normal</option>
                <option value="long">Longer pauses</option>
              </select>
            </label>
            <button
              type="button"
              className="recalibrate"
              disabled={s.opening}
              onClick={() => {
                if (s.mic) bot.stopMic()
                void bot.toggle()
              }}
            >
              Recalibrate microphone
            </button>
            <div className="mic-status">
              <span>Speech {s.speechProbability ? Math.round(s.speechProbability * 100) : 0}%</span>
              <span>Noise {s.noiseFloor == null ? '—' : s.noiseFloor.toFixed(3)}</span>
              <span>{s.vadReady ? 'Silero V5' : 'VAD inactive'}</span>
            </div>
          </details>
          <details>
            <summary>
              <Activity size={16} /> Response time{' '}
              <strong>
                {s.metrics.playback_ms != null
                  ? s.metrics.playback_ms + ' ms'
                  : '—'}
              </strong>
            </summary>
            {stats.map(([name, key]) => (
              <div key={key} className="measure">
                {name}
                <progress
                  max={Math.max(1500, ...Object.values(s.metrics))}
                  value={s.metrics[key] || 0}
                />
                {s.metrics[key] != null ? s.metrics[key] + ' ms' : '—'}
              </div>
            ))}
            <small>
              Estimated from the last voiced frame or Send to scheduled
              playback.
            </small>
          </details>
          <ProviderPanel s={s} />
        </aside>
        <article>
          <div className="title">
            <h2>{s.current?.title || "Conversation"}</h2>
            {!s.workspace && <>
            <button
              aria-label="Clear conversation"
              disabled={hearing || !s.rows.length}
              onClick={() => {
                bot.cancel()
                bot.set({ rows: [], metrics: {}, notice: '' })
              }}
            >
              <Trash2 size={17} />
            </button></>}
          </div>
          <div className="messages" ref={log} role="log">
            {!s.rows.length && !waiting && !hearing && (
              <div className="empty">
                <i>
                  <AudioLines size={26} />
                </i>
                <h3>What’s on your mind?</h3>
                <p>Ask a question by voice or text.</p>
                {[
                  'Explain cloud computing simply',
                  'Help me practise an interview',
                ].map((t) => (
                  <button key={t} onClick={() => bot.type(t)}>
                    {t} ↗
                  </button>
                ))}
              </div>
            )}
            {s.rows.map((row, i) => (
              <div key={i} className={row.role}>
                <small>{row.role === 'user' ? 'You' : 'Relay'}</small>
                <p>{row.content}</p><Actions row={row} bot={bot} s={s} i={i}/>
              </div>
            ))}
            {hearing && (
              <div className="user">
                <small>You</small>
                <p>{s.partial || 'Listening…'}</p>
              </div>
            )}
            {waiting && (
              <div className="loading-reply" aria-label="Preparing reply">
                <small>Relay</small>
                <div className="skeleton" />
                <div className="skeleton" />
              </div>
            )}
          </div>
          {s.notice && (
            <p className="notice" role="alert">
              {s.notice}
            </p>
          )}
          <form onSubmit={submit}>
            <input
              aria-label="Message"
              value={input}
              maxLength={4000}
              onChange={(e) => edit(e.target.value)}
              placeholder="Type a message…"
            />
            <button aria-label="Send" disabled={!input.trim() || hearing || s.indexing}>
              <ArrowUp size={19} />
            </button>
          </form>
          <footer>
            {s.mode === 'demo'
              ? 'Demo uses sample text and a tone.'
              : s.mic
                  ? 'Microphone on · pauses end each turn'
                  : 'Microphone off'}
          </footer>
        </article>
      </section>
    </main>
  )
}
