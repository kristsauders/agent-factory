# Voice page

A small web page for talking to the host OpenCode service. Hold the button (or the space bar), talk, let go:

1. The browser records the clip and sends it over a WebSocket.
2. `server.py` evens out the volume with ffmpeg and sends it to Whisper (speaches, `127.0.0.1:9393`).
3. The text goes into an OpenCode session on the shared service (`127.0.0.1:4098`), using the `quick` agent.
4. The reply streams back. Each finished sentence is spoken with Kokoro (`af_heart`, 1.1x) through speaches and played
   in the browser while the rest is still being written.

Each voice chat starts with a hidden note telling the model its replies are read aloud (short plain sentences, links at
the end on their own lines). Voice chats are normal OpenCode sessions, so they also show up in the desktop app.
Permission requests show up as buttons on the page.

## Where it runs

| What | Where |
|---|---|
| Server | `factory-voice.service`, `127.0.0.1:8097` (`state/voice-venv`: fastapi, uvicorn, httpx) |
| On this machine | http://127.0.0.1:8097 |
| On the LAN | https://192.168.202.132:9444 via Caddy (sign in at `/login` once; a 30-day cookie remembers it) |

Browsers only allow the microphone on HTTPS pages or localhost. Caddy's certificate is self-signed, so each device has
to accept the warning once, and microphone permission must be allowed once per device (the page keeps the
microphone stream open between holds, so it should not re-ask). After accepting the certificate, add the page
to the home screen so it opens as a standalone app without Safari chrome.

Secrets are read at runtime from `~/.config/opencode/service.json` and `~/.config/speaches/env`; nothing secret lives
here. Settings can be changed with `VOICE_*` environment variables in the unit (see the top of `server.py`).
