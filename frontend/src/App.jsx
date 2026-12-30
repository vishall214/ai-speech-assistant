import { Workspace, Actions } from './Workspace'
import { ProviderPanel } from './ProviderPanel'
import { useEffect, useRef, useState } from 'react'
import { Session } from './socket'

export default function App() {
  const [snapshot, set] = useState(null)
  const [bot] = useState(() => new Session(set))
  const s = snapshot || bot.state
  const [input, edit] = useState('')
  const [drawer, show] = useState(false)
  const [tools, install] = useState(null)
  const info = useRef(null)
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
  const ready =
    s.connection === 'Connected' && (!s.workspace || (s.current && !s.indexing))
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
  const locked = hearing || s.indexing || !!(s.workspace && !s.current)
  const ms = s.metrics.playback_ms
  const hints = s.current?.grounded
    ? [
        'Summarize this document',
        'List the key figures',
        'What are the main findings?',
      ]
    : ['Explain a concept', 'Practice an interview']
  return (
    <main
      data-theme="light"
      onKeyDown={(e) => {
        if (e.key === 'Escape') show(false)
      }}
    >
      {drawer && (
        <button
          aria-label="Close sidebar"
          className="scrim"
          onClick={() => show(false)}
        />
      )}
      <aside className={drawer ? 'visibleSide' : ''}>
        <div className="brand">
          <b>R</b> Relay
          <button className="btn btn-ghost mobile" onClick={() => show(false)}>
            Close
          </button>
        </div>
        {s.workspace ? (
          <Workspace
            bot={bot}
            s={s}
            reset={edit}
            close={() => show(false)}
            tools={tools}
          />
        ) : (
          <div className="library">
            <p>
              {s.connection === 'Connecting'
                ? 'Connecting…'
                : 'Session history is unavailable.'}
            </p>
          </div>
        )}
        <button
          className="btn btn-ghost prefs"
          onClick={() => info.current.showModal()}
        >
          Voice settings <span>↗</span>
        </button>
      </aside>
      <article>
        <header>
          <button
            className="btn btn-soft btn-sm mobile"
            onClick={() => show(true)}
          >
            Chats
          </button>
          <strong>{s.current?.title || 'New chat'}</strong>
          <span className="badge badge-soft">
            <i
              className={
                'status ' + (ready ? 'status-success' : 'status-warning')
              }
            />
            {s.connection === 'Connected'
              ? s.mode === 'team'
                ? 'Live session'
                : 'Demo session'
              : s.connection}
          </span>
          {s.connection === 'Offline' && (
            <button
              className="btn btn-sm"
              aria-label="Reconnect"
              onClick={() => bot.connect()}
            >
              Reconnect
            </button>
          )}
          <button
            className="btn btn-sm btn-ghost perf"
            onClick={() => info.current.showModal()}
          >
            Performance {ms != null ? '· ' + ms + ' ms' : ''}
          </button>
        </header>
        <div className="messages" role="log" ref={log}>
          {!s.rows.length && !waiting && !hearing && (
            <section className="welcome">
              <h3>
                {s.current?.grounded
                  ? 'Document conversation'
                  : 'Relay assistant'}
              </h3>
              <h1>
                {s.current?.grounded ? (
                  'Ask about your files.'
                ) : (
                  <>
                    What’s on <em>your mind?</em>
                  </>
                )}
              </h1>
              <p>
                {s.current?.grounded
                  ? 'Ask a question and check the sources below the reply.'
                  : 'Start with your voice, type a question or attach a document.'}
              </p>
              <div className="examples">
                {hints.map((t, i) => (
                  <button
                    key={t}
                    className="btn btn-outline"
                    disabled={locked}
                    onClick={() => {
                      edit(
                        s.current?.grounded
                          ? t
                          : [
                              'Explain how ',
                              'Help me prepare for an interview for ',
                            ][i],
                      )
                      document.querySelector('#message').focus()
                    }}
                  >
                    {t} ↗
                  </button>
                ))}
              </div>
            </section>
          )}
          {s.rows.map((row, i) => (
            <div key={i} className={row.role}>
              <small>{row.role === 'user' ? 'You' : 'Relay'}</small>
              <p>{row.content}</p>
              <Actions row={row} bot={bot} s={s} i={i} />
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
              <small>
                Relay <span className="loading loading-dots loading-xs" />
              </small>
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

        <section className="dockarea">
          <div className="composer">
            <form onSubmit={submit}>
              <input
                id="message"
                aria-label="Message"
                className="input"
                value={input}
                maxLength={4000}
                onChange={(e) => edit(e.target.value)}
                placeholder={
                  s.current?.grounded
                    ? 'Ask about your documents…'
                    : 'Message Relay…'
                }
              />
              <button
                className="btn btn-primary btn-sm"
                aria-label="Send"
                disabled={!input.trim() || locked}
              >
                Send ↑
              </button>
            </form>
            <div className="toolbar">
              <div ref={install} className="attachments" />
              {(waiting || talking) && (
                <button
                  className="btn btn-error btn-soft btn-sm"
                  aria-label="Stop response"
                  onClick={() => bot.cancel()}
                >
                  Stop
                </button>
              )}
              <button
                className={
                  'btn btn-sm ' + (s.mic ? 'btn-error btn-soft' : 'btn-neutral')
                }
                disabled={!ready || s.opening}
                onClick={() => bot.toggle()}
              >
                {s.opening ? 'Opening…' : s.mic ? 'Pause mic' : 'Start voice'}
              </button>
            </div>
          </div>
          <footer>
            <span role="status">
              {(s.mic || waiting) && (
                <i className="loading loading-bars loading-xs" />
              )}
              {label}
            </span>
            <button onClick={() => info.current.showModal()}>
              Voice &amp; usage ↗
            </button>
          </footer>
        </section>
      </article>
      <dialog className="modal" ref={info}>
        <div className="modal-box">
          <div className="flex justify-between items-center">
            <h2>Session details</h2>
            <button className="btn btn-sm" onClick={() => info.current.close()}>
              Close
            </button>
          </div>
          <div className="stats bg-base-200 w-full my-4">
            <div className="stat">
              <div className="stat-title">Estimated playback delay</div>
              <div className="stat-value text-primary">
                {ms == null ? '—' : ms + ' ms'}
              </div>
              <div className="stat-desc">
                {ms == null
                  ? 'Updates after a spoken reply'
                  : 'From last speech or Send to playback'}
              </div>
            </div>
          </div>
          {stats.map(([name, key]) => (
            <div key={key} className="timing">
              {name}
              <progress
                className="progress progress-primary"
                max={Math.max(1500, ...Object.values(s.metrics))}
                value={s.metrics[key] || 0}
              />
              <span>
                {s.metrics[key] != null ? s.metrics[key] + ' ms' : '—'}
              </span>
            </div>
          ))}
          <section className="mic-settings">
            <h3>Microphone settings</h3>
            <label>
              Sensitivity
              <select
                className="select select-sm"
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
              <select
                className="select select-sm"
                aria-label="Pause before reply"
                value={s.longPauses ? 'long' : 'normal'}
                onChange={(e) => {
                  localStorage.setItem('relay-pauses', e.target.value)
                  bot.set({ longPauses: e.target.value === 'long' })
                }}
              >
                <option value="normal">Normal</option>
                <option value="long">Longer pauses</option>
              </select>
            </label>
            <button
              type="button"
              className="btn btn-soft btn-sm"
              disabled={s.opening}
              onClick={() => {
                if (s.mic) bot.stopMic()
                void bot.toggle()
              }}
            >
              Recalibrate microphone
            </button>
            <div className="mic-status">
              <span>
                Speech{' '}
                {s.speechProbability
                  ? Math.round(s.speechProbability * 100)
                  : 0}
                %
              </span>
              <span>
                Noise {s.noiseFloor == null ? '—' : s.noiseFloor.toFixed(3)}
              </span>
              <span>{s.vadReady ? 'Silero V5' : 'VAD inactive'}</span>
            </div>
          </section>
          <ProviderPanel s={s} />
        </div>
        <form method="dialog" className="modal-backdrop">
          <button>close</button>
        </form>
      </dialog>
    </main>
  )
}
