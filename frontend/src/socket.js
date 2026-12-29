
const WS_URL = "ws://localhost:8000/ws/voice";

export function connectVoiceSocket(onMessage, onStatus) {
  const socket = new WebSocket(WS_URL);
  let sessionReady = false;

  onStatus("Connecting...");

  socket.onopen = () => {
    console.log("WebSocket connected");

    socket.send(JSON.stringify({
      type: "start_session",
      mime_type: "audio/webm",
    }));
  };

  socket.onmessage = (event) => {
    const data = JSON.parse(event.data);

    if (data.type === "session_ready") {
      sessionReady = true;
      onStatus("Connected");
    }

    if (data.type === "error") {
      onStatus("Backend error");
      console.error(data.message || data);
    }

    onMessage(data);
  };

  socket.onerror = (error) => {
    console.error("WebSocket error:", error);
    onStatus("Connection error");
  };

  socket.onclose = () => {
    sessionReady = false;
    onStatus("Disconnected");
  };

  return {
    isReady() {
      return socket.readyState === WebSocket.OPEN && sessionReady;
    },

    sendText(message) {
      if (!this.isReady()) return false;

      socket.send(JSON.stringify({
        type: "text_message",
        text: message,
      }));

      return true;
    },

    sendAudio(blob) {
      if (!this.isReady()) return false;

      socket.send(blob);
      return true;
    },

    interrupt() {
      if (!this.isReady()) return false;

      socket.send(JSON.stringify({ type: "interrupt" }));
      return true;
    },

    close() {
      if (socket.readyState === WebSocket.OPEN) {
        socket.send(JSON.stringify({ type: "stop_session" }));
      }

      socket.close();
    },
  };
}
