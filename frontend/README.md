# Relay frontend

See ../README.md for PowerShell setup and ../HANDOFF.md for the WebSocket protocol. Run npm ci, npm run build, npm run lint and npm run dev. Use http://localhost:5173. The microphone requires localhost or HTTPS. VITE_WS_URL and VITE_CHAT_URL can override the default local endpoints. No provider secrets belong here. The static AudioWorklet in public/pcm.js must be served from the application origin. Deploy this frontend with the matching backend.
