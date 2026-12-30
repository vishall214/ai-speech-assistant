import { useEffect, useRef } from 'react'

const colors = {
  idle: '#CBD5E1',
  listening: '#10B981',
  thinking: '#7C3AED',
  speaking: '#4F46E5',
}

export function VoiceWaveform({ bot, mode }) {
  const ref = useRef(null)
  useEffect(() => {
    const el = ref.current
    const pen = el.getContext('2d')
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)')
    let frame, input, analyser
    if (mode === 'speaking') analyser = bot.player.meter
    if (mode === 'listening' && bot.mic?.stream) {
      const context = bot.player.ctx
      input = context.createMediaStreamSource(bot.mic.stream)
      analyser = context.createAnalyser()
      input.connect(analyser) // Analysis only. Never route the mic to speakers.
    }
    if (analyser) {
      analyser.fftSize = 1024
      analyser.smoothingTimeConstant = 0.78
    }
    const bins = new Uint8Array(512)
    function draw(time = 0) {
      const w = el.width,
        h = el.height,
        step = w / 64
      pen.clearRect(0, 0, w, h)
      pen.fillStyle = colors[mode]
      analyser?.getByteFrequencyData(bins)
      for (let i = 0; i < 64; i++) {
        const x = (i + 0.5) / 64
        const envelope = Math.sin(Math.PI * x)
        const rest =
          0.045 +
          envelope *
            (0.04 +
              0.12 * Math.sin(i * 1.89) ** 2 +
              0.06 * Math.cos(i * 0.39) ** 2)
        const bin = 1 + Math.floor(Math.abs(x - 0.5) * 190)
        const signal = Math.max(bins[bin], bins[bin + 1], bins[bin + 2]) / 255
        let level = rest
        if (!reduced.matches) {
          if (mode === 'thinking')
            level =
              0.06 +
              envelope * (0.18 + 0.13 * Math.cos(i * 0.33 - time * 0.005))
          if (analyser)
            level =
              0.05 +
              envelope *
                (0.04 +
                  0.025 * Math.sin(time * 0.003 + i * 0.32) +
                  0.88 * signal)
        }
        const height = Math.max(step * 0.56, h * level)
        pen.beginPath()
        pen.roundRect(
          (i + 0.22) * step,
          (h - height) / 2,
          step * 0.56,
          height,
          step * 0.28,
        )
        pen.fill()
      }
      if (mode !== 'idle' && !reduced.matches)
        frame = requestAnimationFrame(draw)
    }
    function resize() {
      cancelAnimationFrame(frame)
      el.width = Math.max(64, el.clientWidth * devicePixelRatio)
      el.height = Math.max(1, el.clientHeight * devicePixelRatio)
      draw()
    }
    const observer = new ResizeObserver(resize)
    observer.observe(el)
    reduced.addEventListener('change', resize)
    resize()
    return () => {
      cancelAnimationFrame(frame)
      observer.disconnect()
      input?.disconnect()
      reduced.removeEventListener('change', resize)
    }
  }, [bot, mode])
  return <canvas ref={ref} data-mode={mode} aria-hidden="true" />
}
