import { useEffect, useRef, useState } from 'react'
import { Mic, MicOff, Send, Square, Volume2 } from 'lucide-react'

const WS_URL = 'ws://127.0.0.1:8000/ws/voice'
const API_URL = 'http://127.0.0.1:8000'

function Message({ role, text }) {
  return (
    <article className={`message ${role}`}>
      <span className="message-role">{role === 'user' ? 'You' : 'Assistant'}</span>
      <p>{text}</p>
    </article>
  )
}

export default function App() {
  const socketRef = useRef(null)
  const recorderRef = useRef(null)
  const streamRef = useRef(null)
  const chunksRef = useRef([])
  const audioRef = useRef(null)
  const queueRef = useRef([])
  const playingRef = useRef(false)
  const [connected, setConnected] = useState(false)
  const [mode, setMode] = useState('Connecting')
  const [status, setStatus] = useState('Ready')
  const [recording, setRecording] = useState(false)
  const [text, setText] = useState('')
  const [partial, setPartial] = useState('')
  const [messages, setMessages] = useState([])

  const playNext = () => {
    if (playingRef.current || queueRef.current.length === 0) return
    const clip = queueRef.current.shift()
    const audio = new Audio(`data:audio/wav;base64,${clip}`)
    audioRef.current = audio
    playingRef.current = true
    setStatus('Speaking')
    audio.onended = () => {
      playingRef.current = false
      playNext()
    }
    audio.play().catch(() => {
      playingRef.current = false
      setStatus('Ready')
    })
  }

  const stopPlayback = () => {
    queueRef.current = []
    if (audioRef.current) {
      audioRef.current.pause()
      audioRef.current.currentTime = 0
    }
    playingRef.current = false
  }

  useEffect(() => {
    const socket = new WebSocket(WS_URL)
    socketRef.current = socket
    socket.onopen = () => setConnected(true)
    socket.onclose = () => {
      setConnected(false)
      setMode('Offline')
    }
    socket.onmessage = (event) => {
      const packet = JSON.parse(event.data)
      if (packet.type === 'session_ready') {
        setMode(packet.mode === 'team' ? 'Team' : 'Demo')
        setStatus('Ready')
      } else if (packet.type === 'transcript_partial') {
        setPartial(packet.text)
      } else if (packet.type === 'transcript_final') {
        setPartial('')
        setMessages((items) => [...items, { role: 'user', text: packet.text }])
        setStatus('Thinking')
      } else if (packet.type === 'assistant_text') {
        setMessages((items) => [...items, { role: 'assistant', text: packet.text }])
      } else if (packet.type === 'assistant_audio') {
        queueRef.current.push(packet.audio)
        playNext()
      } else if (packet.type === 'assistant_done') {
        setTimeout(() => {
          if (!playingRef.current) setStatus('Ready')
        }, 100)
      } else if (packet.type === 'interrupted') {
        stopPlayback()
        setStatus('Ready')
      } else if (packet.type === 'error') {
        setStatus(packet.message)
      }
    }
    return () => socket.close()
  }, [])

  useEffect(() => {
    if (connected && socketRef.current?.readyState === WebSocket.OPEN) {
      socketRef.current.send(JSON.stringify({ type: 'start_session', mime_type: 'audio/webm' }))
    }
  }, [connected])

  const startRecording = async () => {
    if (!socketRef.current || socketRef.current.readyState !== WebSocket.OPEN) return
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      streamRef.current = stream
      chunksRef.current = []
      const recorder = new MediaRecorder(stream, { mimeType: 'audio/webm' })
      recorderRef.current = recorder
      recorder.ondataavailable = (event) => {
        if (event.data.size) chunksRef.current.push(event.data)
      }
      recorder.onstop = () => {
        const blob = new Blob(chunksRef.current, { type: 'audio/webm' })
        streamRef.current?.getTracks().forEach((track) => track.stop())
        if (blob.size) socketRef.current.send(blob)
      }
      recorder.start()
      setPartial('')
      setStatus('Listening')
      setRecording(true)
    } catch {
      setStatus('Microphone permission denied')
    }
  }

  const stopRecording = () => {
    if (recorderRef.current?.state === 'recording') recorderRef.current.stop()
    setRecording(false)
  }

  const interrupt = () => {
    stopPlayback()
    if (socketRef.current?.readyState === WebSocket.OPEN) {
      socketRef.current.send(JSON.stringify({ type: 'interrupt' }))
    }
  }

  const sendText = async (event) => {
    event.preventDefault()
    const value = text.trim()
    if (!value) return
    setText('')
    setMessages((items) => [...items, { role: 'user', text: value }])
    setStatus('Thinking')
    if (socketRef.current?.readyState === WebSocket.OPEN) {
      socketRef.current.send(JSON.stringify({ type: 'text_message', text: value }))
    } else {
      try {
        const response = await fetch(`${API_URL}/api/chat`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ message: value }),
        })
        const reply = await response.text()
        setMessages((items) => [...items, { role: 'assistant', text: reply }])
      } catch {
        setStatus('Backend unavailable')
      } finally {
        setStatus('Ready')
      }
    }
  }

  return (
    <main className="shell">
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true"><span /></span>
          <h1>Speech Conversation</h1>
        </div>
        <div className="connection">
          <span className={connected ? 'status-dot live' : 'status-dot'} />
          <span>{connected ? `${mode} connected` : 'Offline'}</span>
        </div>
      </header>

      <section className="workspace">
        <aside className="conversation-list">
          <div className="panel-heading">
            <span>Conversation</span>
            <span className="turn-count">{messages.length ? `${messages.length} turns` : 'No turns'}</span>
          </div>
          <div className="conversation">
            {messages.length === 0 ? (
              <div className="empty-state">
                <div className="empty-wave" aria-hidden="true">
                  {[10, 18, 26, 38, 24, 44, 30, 16, 24, 12].map((height, index) => (
                    <span key={index} style={{ height }} />
                  ))}
                </div>
                <p>Start with a question</p>
                <span>Use the microphone or type below</span>
              </div>
            ) : messages.map((message, index) => (
              <Message key={`${message.role}-${index}`} {...message} />
            ))}
          </div>
        </aside>

        <section className="control-panel">
          <div className="voice-stage">
            <div className={`mic-ring ${recording ? 'recording' : ''}`}>
              <button
                className="mic-button"
                type="button"
                aria-label={recording ? 'Stop listening' : 'Start listening'}
                onClick={recording ? stopRecording : startRecording}
              >
                {recording ? <Square size={22} fill="currentColor" /> : <Mic size={26} />}
              </button>
            </div>
            <div className="voice-status">
              <span className={recording ? 'status-label active' : 'status-label'}>{status}</span>
              {partial && <p className="partial-text">{partial}</p>}
            </div>
            {status === 'Speaking' && (
              <button className="interrupt-button" type="button" onClick={interrupt}>
                <Square size={14} fill="currentColor" />
                Interrupt
              </button>
            )}
          </div>

          <form className="composer" onSubmit={sendText}>
            <label htmlFor="message">Message</label>
            <div className="input-row">
              <input
                id="message"
                value={text}
                onChange={(event) => setText(event.target.value)}
                placeholder="Type a message"
                disabled={!connected}
              />
              <button type="submit" aria-label="Send message" disabled={!text.trim() || !connected}>
                <Send size={18} />
              </button>
            </div>
          </form>
        </section>
      </section>
    </main>
  )
}
