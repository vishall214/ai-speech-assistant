# Relay backend

Follow ../README.md for environment setup. From this folder with Python 3.11+ and both sets of requirements installed, run python -m uvicorn main:app --port 8000. Set AI_MODE to demo for the offline tone or team for live adapters. Restart after .env changes. Run python test_team.py offline, python smoke.py against the demo server or python measure.py against a live team server. The latter requests confirmation before sending a sample to paid providers. See ../HANDOFF.md for payloads and latency definitions.
