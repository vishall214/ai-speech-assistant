export function ProviderPanel({ s, bot }) {
  const p = s.providers,
    u = s.cost
  return (
    <details className="providers">
      <summary>Voice settings & usage</summary>
      <div className="measure">
        Silero VAD
        <select
          aria-label="Microphone sensitivity"
          value={s.sensitivity}
          onChange={(e) => {
            localStorage.setItem('relay-sensitivity', e.target.value)
            bot.set({ sensitivity: e.target.value })
          }}
        >
          {['Low', 'Balanced', 'High'].map((x) => (
            <option key={x}>{x}</option>
          ))}
        </select>
        <button
          disabled={!s.mic || s.calibrating}
          onClick={() => bot.mic?.calibrate()}
        >
          Recalibrate
        </button>
      </div>
      {s.mode === 'team' && p && (
        <>
          <p>
            STT · {s.lastStt || p.stt}{' '}
            {p.stt === 'faster_whisper' &&
              (p.whisper_ready ? p.model : '(not loaded)')}
          </p>
          <p>
            TTS · {s.lastTts || p.tts}{' '}
            {p.tts === 'piper' && !p.piper_ready && '(not loaded)'}
          </p>
          <p>Gemini fallback · {p.gemini_fallback ? 'On' : 'Off'}</p>
          {u && (
            <>
              <p>
                Last Claude turn · {u.input} in / {u.output} out
              </p>
              <p>
                Estimated USD · {u.usd.toFixed(6)} last ·{' '}
                {s.sessionUsd.toFixed(6)} session · {u.day_usd.toFixed(6)}{' '}
                server today
              </p>
            </>
          )}
        </>
      )}
    </details>
  )
}
