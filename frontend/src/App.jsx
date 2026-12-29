
import { useEffect, useRef, useState } from "react";
import { connectVoiceSocket } from "./socket";
import "./App.css";

function App() {
  const [messages, setMessages] = useState([]);
  const [message, setMessage] = useState("");
  const [status, setStatus] = useState("Connecting...");
  const [isRecording, setIsRecording] = useState(false);

  const socketRef = useRef(null);
  const recorderRef = useRef(null);
  const chunksRef = useRef([]);
  const audioQueueRef = useRef([]);
  const audioRef = useRef(null);
  const playingRef = useRef(false);

  useEffect(() => {
    socketRef.current = connectVoiceSocket(
      handleBackendMessage,
      setStatus
    );

    return () => {
      socketRef.current?.close();
      stopAudio();
    };
  }, []);

  function addMessage(role, text) {
    setMessages((previous) => [
      ...previous,
      { role, text },
    ]);
  }

  function handleBackendMessage(data) {
    if (data.type === "transcript_final") {
      addMessage("user", data.text || "");
      setStatus("Processing...");
    }

    if (data.type === "assistant_text") {
      const text = data.text || "";

      setMessages((previous) => {
        const updated = [...previous];
        const last = updated[updated.length - 1];

        if (last?.role === "assistant") {
          updated[updated.length - 1] = {
            ...last,
            text: last.text + text,
          };
        } else {
          updated.push({ role: "assistant", text });
        }

        return updated;
      });

      setStatus("Speaking...");
    }

    if (data.type === "assistant_audio") {
      if (data.audio) {
        audioQueueRef.current.push(data.audio);
        playNextAudio();
      }
    }

    if (data.type === "assistant_done") {
      setStatus("Connected");
    }

    if (data.type === "interrupted") {
      stopAudio();
      setStatus("Connected");
    }

    if (data.type === "error") {
      setStatus("Backend error");
    }
  }

  function playNextAudio() {
    if (playingRef.current || audioQueueRef.current.length === 0) {
      return;
    }

    const base64 = audioQueueRef.current.shift();

    try {
      const binary = atob(base64);
      const bytes = new Uint8Array(binary.length);

      for (let i = 0; i < binary.length; i++) {
        bytes[i] = binary.charCodeAt(i);
      }

      const blob = new Blob([bytes], { type: "audio/wav" });
      const url = URL.createObjectURL(blob);
      const audio = new Audio(url);

      audioRef.current = audio;
      playingRef.current = true;

      audio.onended = () => {
        URL.revokeObjectURL(url);
        playingRef.current = false;
        audioRef.current = null;
        playNextAudio();
      };

      audio.onerror = () => {
        URL.revokeObjectURL(url);
        playingRef.current = false;
        audioRef.current = null;
        playNextAudio();
      };

      audio.play().catch((error) => {
        console.error("Audio playback error:", error);
        URL.revokeObjectURL(url);
        playingRef.current = false;
        audioRef.current = null;
        playNextAudio();
      });
    } catch (error) {
      console.error("Could not process assistant audio:", error);
      playingRef.current = false;
      playNextAudio();
    }
  }

  function stopAudio() {
    audioQueueRef.current = [];

    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current.currentTime = 0;
      audioRef.current = null;
    }

    playingRef.current = false;
  }

  function sendMessage(event) {
    event.preventDefault();

    const text = message.trim();

    if (!text) return;

    if (!socketRef.current?.sendText(text)) {
      setStatus("Backend not ready");
      return;
    }

    addMessage("user", text);
    setMessage("");
    setStatus("Processing...");
  }

  async function startRecording() {
    if (!socketRef.current?.isReady()) {
      setStatus("Backend not ready");
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: true,
      });

      const options = MediaRecorder.isTypeSupported(
        "audio/webm;codecs=opus"
      )
        ? { mimeType: "audio/webm;codecs=opus" }
        : {};

      const recorder = new MediaRecorder(stream, options);

      recorderRef.current = recorder;
      chunksRef.current = [];

      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          chunksRef.current.push(event.data);
        }
      };

      recorder.onstop = () => {
        const audioBlob = new Blob(chunksRef.current, {
          type: "audio/webm",
        });

        stream.getTracks().forEach((track) => track.stop());

        if (audioBlob.size > 0) {
          const sent = socketRef.current?.sendAudio(audioBlob);

          if (sent) {
            setStatus("Processing your voice...");
          } else {
            setStatus("Could not send audio");
          }
        }
      };

      recorder.start();
      setIsRecording(true);
      setStatus("Listening...");
    } catch (error) {
      console.error("Microphone error:", error);
      setStatus("Microphone permission denied");
    }
  }

  function stopRecording() {
    if (recorderRef.current?.state === "recording") {
      recorderRef.current.stop();
    }

    setIsRecording(false);
  }

  function handleInterrupt() {
  const sent = socketRef.current?.interrupt();

  stopAudio();

  if (sent) {
    setStatus("Interrupting...");
  } else {
    setStatus("Backend not connected");
  }
}

  return (
    <div className="app-container">
      <header className="app-header">
        <h1>AI Voice Assistant</h1>
        <p>Status: {status}</p>
      </header>

      <main className="chat-container">
        <div className="messages">
          {messages.map((item, index) => (
            <div
              key={index}
              className={`message ${item.role}`}
            >
              <strong>
                {item.role === "user" ? "You" : "Assistant"}
              </strong>
              <p>{item.text}</p>
            </div>
          ))}
        </div>

        <form className="input-area" onSubmit={sendMessage}>
          <input
            type="text"
            value={message}
            onChange={(event) => setMessage(event.target.value)}
            placeholder="Type your message..."
          />

          <button type="submit">Send</button>
        </form>

        <div className="controls">
          <button
            className={`mic-button ${isRecording ? "recording" : ""}`}
            onClick={isRecording ? stopRecording : startRecording}
          >
            {isRecording ? "Stop Recording" : "Start Recording"}
          </button>

          <button onClick={handleInterrupt}>
            Interrupt
          </button>
        </div>
      </main>
    </div>
  );
}

export default App;
