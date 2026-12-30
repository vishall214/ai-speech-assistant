export function ProviderPanel({ s }) {
  const p = s.providers,
    u = s.cost
  return (
    <details className="providers">
      <summary>Voice settings & usage</summary>

      {s.mode === 'team' && p && (
        <>
          <p>
            English · STT · {s.lastStt || p.stt}{' '}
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
