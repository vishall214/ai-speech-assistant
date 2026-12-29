import { useCallback, useEffect, useRef, useState } from 'react'
import { Mic, Send, Square, AudioLines, RotateCw, Wifi, WifiOff } from 'lucide-react'

const WS_URL = import.meta.env.VITE_WS_URL || `ws://${window.location.hostname}:8000/ws/voice`
const CHAT_URL = import.meta.env.VITE_CHAT_URL || `http://${window.location.hostname}:8000/api/chat`
const MAX_AUDIO_BYTES = 8 * 1024 * 1024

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
  const audioQueueRef = useRef([])
  const playbackIdRef = useRef(0)
  const activeTurnRef = useRef(0)
  const ignoreResponsesRef = useRef(false)
  const responseDoneRef = useRef(false)
  const conversationRef = useRef(null)
  const [connection, setConnection] = useState('connecting')
  const [mode, setMode] = useState('')
  const [status, setStatus] = useState('Connecting to assistant')
  const [recording, setRecording] = useState(false)
  const [text, setText] = useState('')
  const [partial, setPartial] = useState('')
  const [messages, setMessages] = useState([])
  const [connectionAttempt, setConnectionAttempt] = useState(0)

  const clearPlayback = useCallback(() => {
    playbackIdRef.current += 1
    audioQueueRef.current = []
    if (audioRef.current) {
      audioRef.current.pause()
      audioRef.current.src = ''
      audioRef.current = null
    }
  }, [])

  const playNext = useCallback(() => {
    if (audioRef.current || audioQueueRef.current.length === 0) {
      if (!audioRef.current && responseDoneRef.current) setStatus('Ready')
      return
    }

    const { audio, turnId } = audioQueueRef.current.shift()
    const playbackId = playbackIdRef.current
    const player = new Audio(`data:audio/wav;base64,${audio}`)
    audioRef.current = player
    setStatus('Speaking')
    player.onended = () => {
      if (playbackId !== playbackIdRef.current) return
      audioRef.current = null
      if (turnId === activeTurnRef.current) playNext()
    }
    player.onerror = () => {
      if (playbackId !== playbackIdRef.current) return
      audioRef.current = null
      setStatus('Audio playback failed')
    }
    player.play().catch(() => {
      if (playbackId !== playbackIdRef.current) return
      audioRef.current = null
      setStatus('Audio playback failed')
    })
  }, [])

  useEffect(() => {
    let disposed = false
    const socket = new WebSocket(WS_URL)
    socketRef.current = socket

    socket.onopen = () => {
      if (disposed) return
      setConnection('starting')
      setStatus('Starting voice session')
      socket.send(JSON.stringify({ type: 'start_session', mime_type: 'audio/webm' }))
    }
    socket.onmessage = (event) => {
      if (disposed) return
      let packet
      try {
        packet = JSON.parse(event.data)
      } catch {
        setStatus('Received an invalid message from the backend')
        return
      }

      if (
        ignoreResponsesRef.current &&
        ['transcript_partial', 'transcript_final', 'assistant_text', 'assistant_audio', 'assistant_done', 'error'].includes(packet.type)
      ) return

      if (packet.type === 'session_ready') {
        setMode(packet.mode)
        setConnection('ready')
        setStatus('Ready')
      } else if (packet.type === 'transcript_partial') {
        setPartial(packet.text)
        setStatus('Listening')
      } else if (packet.type === 'transcript_final') {
        setPartial('')
        setMessages((items) => [...items, { role: 'user', text: packet.text }])
        setStatus('Thinking')
        if (packet.turn_id) activeTurnRef.current = Math.max(activeTurnRef.current, packet.turn_id)
      } else if (packet.type === 'assistant_text') {
        if (packet.turn_id && packet.turn_id < activeTurnRef.current) return
        if (packet.turn_id) activeTurnRef.current = packet.turn_id
        responseDoneRef.current = false
        setMessages((items) => {
          const last = items[items.length - 1]
          if (last?.role === 'assistant') {
            return [...items.slice(0, -1), { ...last, text: last.text + packet.text }]
          }
          return [...items, { role: 'assistant', text: packet.text }]
        })
      } else if (packet.type === 'assistant_audio') {
        if (packet.turn_id && packet.turn_id < activeTurnRef.current) return
        if (packet.turn_id) activeTurnRef.current = packet.turn_id
        responseDoneRef.current = false
        audioQueueRef.current.push({ audio: packet.audio, turnId: packet.turn_id || activeTurnRef.current })
        playNext()
      } else if (packet.type === 'assistant_done') {
        if (packet.turn_id && packet.turn_id < activeTurnRef.current) return
        responseDoneRef.current = true
        if (!audioRef.current && audioQueueRef.current.length === 0) setStatus('Ready')
      } else if (packet.type === 'interrupted') {
        activeTurnRef.current = Math.max(activeTurnRef.current, packet.turn_id || 0)
        responseDoneRef.current = true
        clearPlayback()
        setStatus('Ready')
      } else if (packet.type === 'error') {
        setPartial('')
        setStatus(packet.message || 'The assistant could not complete that request')
      }
    }
    socket.onerror = () => {
      if (!disposed) setStatus('Voice connection failed')
    }
    socket.onclose = () => {
      if (disposed) return
      setConnection('offline')
      setMode('')
      setStatus('Voice is unavailable; text chat remains available')
    }

    return () => {
      disposed = true
      socket.onopen = null
      socket.onmessage = null
      socket.onclose = null
      socket.onerror = null
      if (socket.readyState === WebSocket.OPEN) {
        socket.send(JSON.stringify({ type: 'stop_session' }))
      }
      socket.close()
      if (socketRef.current === socket) socketRef.current = null
      if (recorderRef.current?.state === 'recording') recorderRef.current.stop()
      streamRef.current?.getTracks().forEach((track) => track.stop())
      clearPlayback()
    }
  }, [clearPlayback, connectionAttempt, playNext])

  useEffect(() => {
    const conversation = conversationRef.current
    if (conversation) conversation.scrollTop = conversation.scrollHeight
  }, [messages, partial])

  const startRecording = async () => {
    const socket = socketRef.current
    if (connection !== 'ready' || socket?.readyState !== WebSocket.OPEN) {
      setStatus('Connect to the backend before starting voice')
      return
    }
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
      setStatus('Voice recording is not supported in this browser')
      return
    }
    const mimeType = ['audio/webm;codecs=opus', 'audio/webm'].find((type) =>
      MediaRecorder.isTypeSupported(type),
    )
    if (!mimeType) {
      setStatus('This browser cannot record audio/webm')
      return
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      if (socketRef.current !== socket || socket.readyState !== WebSocket.OPEN) {
        stream.getTracks().forEach((track) => track.stop())
        setStatus('Voice connection closed before recording started')
        return
      }
      clearPlayback()
      ignoreResponsesRef.current = false
      responseDoneRef.current = false
      chunksRef.current = []
      streamRef.current = stream
      const recorder = new MediaRecorder(stream, { mimeType })
      recorderRef.current = recorder
      recorder.ondataavailable = (event) => {
        if (event.data.size) chunksRef.current.push(event.data)
      }
      recorder.onerror = () => {
        setStatus('Microphone recording failed')
        setRecording(false)
        stream.getTracks().forEach((track) => track.stop())
      }
      recorder.onstop = async () => {
        stream.getTracks().forEach((track) => track.stop())
        streamRef.current = null
        if (socket.readyState !== WebSocket.OPEN) {
          setStatus('Voice connection closed before audio was sent')
          return
        }
        const audio = new Blob(chunksRef.current, { type: mimeType })
        if (!audio.size) {
          setStatus('No audio was recorded')
        } else if (audio.size > MAX_AUDIO_BYTES) {
          setStatus('Recording is too large; please use a shorter turn')
        } else {
          setStatus('Transcribing')
          socket.send(audio)
        }
      }
      recorder.start()
      setPartial('')
      setStatus('Listening')
      setRecording(true)
    } catch (error) {
      setStatus(
        error?.name === 'NotAllowedError' || error?.name === 'PermissionDeniedError'
          ? 'Microphone permission denied'
          : error?.message || 'Could not start the microphone',
      )
    }
  }

  const stopRecording = () => {
    if (recorderRef.current?.state === 'recording') recorderRef.current.stop()
    setRecording(false)
  }

  const interrupt = () => {
    clearPlayback()
    ignoreResponsesRef.current = true
    responseDoneRef.current = true
    const socket = socketRef.current
    if (socket?.readyState === WebSocket.OPEN && connection === 'ready') {
      socket.send(JSON.stringify({ type: 'interrupt' }))
      setStatus('Interrupted')
    } else {
      setStatus('Ready')
    }
  }

  const sendText = async (event) => {
    event.preventDefault()
    const value = text.trim()
    if (!value) return
    setText('')
    clearPlayback()
    ignoreResponsesRef.current = false
    responseDoneRef.current = false
    setMessages((items) => [...items, { role: 'user', text: value }])
    setStatus('Thinking')

    const socket = socketRef.current
    if (connection === 'ready' && socket?.readyState === WebSocket.OPEN) {
      socket.send(JSON.stringify({ type: 'text_message', text: value }))
      return
    }

    try {
      const response = await fetch(CHAT_URL, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: value }),
      })
      const reply = await response.text()
      if (!response.ok) throw new Error(reply || `Chat request failed (${response.status})`)
      setMessages((items) => [...items, { role: 'assistant', text: reply }])
      setStatus('Ready')
    } catch (error) {
      setStatus(error?.message || 'Text chat is unavailable')
    }
  }

  const reconnect = () => {
    setConnection('connecting')
    setStatus('Connecting to assistant')
    setConnectionAttempt((attempt) => attempt + 1)
  }

  return (
    <main className="shell">
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true"><AudioLines size={17} /></span>
          <div>
            <h1>Speech Conversation</h1>
            <p>Talk or type to start a turn</p>
          </div>
        </div>
        <div className={`connection ${connection}`}>
          {connection === 'ready' ? <Wifi size={15} /> : <WifiOff size={15} />}
          <span>{connection === 'ready' ? `${mode || 'Voice'} mode` : connection === 'offline' ? 'Offline' : 'Connecting'}</span>
          {connection === 'offline' && (
            <button className="reconnect-button" type="button" onClick={reconnect} aria-label="Reconnect">
              <RotateCw size={14} />
            </button>
          )}
        </div>
      </header>

      <section className="workspace">
        <aside className="conversation-list">
          <div className="panel-heading">
            <span>Conversation</span>
            <span className="turn-count">{messages.length ? `${messages.length} messages` : 'New conversation'}</span>
          </div>
          <div className="conversation" ref={conversationRef} aria-live="polite">
            {messages.length === 0 && !partial ? (
              <div className="empty-state">
                <div className="empty-wave" aria-hidden="true">
                  {[10, 18, 26, 38, 24, 44, 30, 16, 24, 12].map((height, index) => (
                    <span key={index} style={{ height }} />
                  ))}
                </div>
                <p>Start with a question</p>
                <span>Your conversation will appear here</span>
              </div>
            ) : (
              <>
                {messages.map((message, index) => (
                  <Message key={`${message.role}-${index}`} {...message} />
                ))}
                {partial && (
                  <article className="message user pending">
                    <span className="message-role">Listening</span>
                    <p>{partial}</p>
                  </article>
                )}
              </>
            )}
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
                disabled={connection !== 'ready' || status === 'Transcribing'}
              >
                {recording ? <Square size={20} fill="currentColor" /> : <Mic size={25} />}
              </button>
            </div>
            <div className="voice-status" role="status" aria-live="polite">
              <span className={recording ? 'status-label active' : 'status-label'}>{status}</span>
            </div>
            {(status === 'Speaking' || recording) && (
              <button
                className="interrupt-button"
                type="button"
                onClick={recording ? stopRecording : interrupt}
              >
                <Square size={13} fill="currentColor" />
                {recording ? 'Finish recording' : 'Interrupt'}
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
                maxLength={4000}
                aria-label="Type a message"
              />
              <button type="submit" aria-label="Send message" disabled={!text.trim()}>
                <Send size={17} />
              </button>
            </div>
            {connection !== 'ready' && <p className="fallback-note">Text chat uses the backend HTTP endpoint while voice reconnects</p>}
          </form>
        </section>
      </section>
    </main>
  )
}
