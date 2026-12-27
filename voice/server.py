"""Voice page for the host OpenCode service.

Hold a button and talk: the browser records, Whisper (Speaches) turns it into text, the text goes to an OpenCode
session, and the reply is spoken sentence by sentence with Kokoro (Speaches) while it is still being written.

Runs on 127.0.0.1 only; configs/Caddyfile puts it on the LAN over HTTPS, because browsers
only allow the microphone on HTTPS pages (or localhost). Sign-in is a password form that sets a signed
30-day cookie, so a saved home-screen web app does not re-prompt. Secrets are read at runtime from the
user's own config files and are never stored in this repository.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import hmac
import json
import os
import re
import struct
from urllib.parse import parse_qs
import time
from pathlib import Path

import httpx
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse

HOME = Path.home()
HERE = Path(__file__).resolve().parent
OPENCODE = os.environ.get("VOICE_OPENCODE_URL", "http://127.0.0.1:4098")
SPEACHES = os.environ.get("VOICE_SPEACHES_URL", "http://127.0.0.1:9393")
TTS_URL = os.environ.get("VOICE_TTS_URL", SPEACHES)  # e.g. the Qwen3-TTS wrapper on 9395
STT_MODEL = os.environ.get("VOICE_STT_MODEL", "deepdml/faster-whisper-large-v3-turbo-ct2")
TTS_MODEL = os.environ.get("VOICE_TTS_MODEL", "speaches-ai/Kokoro-82M-v1.0-ONNX")
TTS_VOICE = os.environ.get("VOICE_TTS_VOICE", "af_heart")
TTS_SPEED = float(os.environ.get("VOICE_TTS_SPEED", "1.1"))
TTS_RATE = 24000  # Kokoro's native rate; Speaches returns 16-bit mono PCM at this rate
AGENT = os.environ.get("VOICE_AGENT", "quick")
WORKDIR = os.environ.get("VOICE_WORKDIR", str(HOME))

# Sent once at the start of each voice chat as a hidden note (the transcript shows only the short label).
VOICE_NOTE = """Voice mode. The user is talking to you through a voice page: their messages come from speech recognition, \
and your replies are read aloud by text-to-speech. They may be away from the screen.

- Talk the way you would out loud: short plain sentences, warm and a little casual.
- No markdown, headings, bullet lists, tables or emoji. Say numbers, symbols and file names the way a person would \
say them.
- Links are fine and welcome when useful or asked for: put each URL at the very end of your reply on its own line. \
Those lines are shown on screen as clickable links but not read aloud. Only say a link is on screen if you wrote it.
- Keep it brief. Lead with the answer, then offer to go into detail rather than reading out everything.
- If you need code or long output, keep it out of the spoken part and say in one sentence that it's on screen.
- Before slow work (searching, reading files, running commands), say in one short sentence what you're about to do.
- Their words went through speech recognition, so read past obvious mistranscriptions. If something important is \
unclear, ask.
- When the user asks you to remember something, follow your usual notes rules."""


def _opencode_auth() -> tuple[str, str]:
    data = json.loads((HOME / ".config/opencode/service.json").read_text())
    return ("opencode", data["password"])


COOKIE = "voice_auth"
COOKIE_MAX_AGE = 30 * 24 * 3600  # 30 days: sign in once on the LAN, then just talk


def _expected_password() -> str:
    return _opencode_auth()[1]


def _make_token(now: int | None = None) -> str:
    """Signed, expiring token derived from the OpenCode password (never stored anywhere)."""
    exp = (now if now is not None else int(time.time())) + COOKIE_MAX_AGE
    sig = hmac.new(_expected_password().encode(), str(exp).encode(), hashlib.sha256).hexdigest()
    return f"{exp}.{sig}"


def _token_ok(token: str | None, now: int | None = None) -> bool:
    if not token or "." not in token:
        return False
    try:
        exp_s, sig = token.split(".", 1)
        exp = int(exp_s)
    except ValueError:
        return False
    if exp < (now if now is not None else int(time.time())):
        return False
    expected = hmac.new(_expected_password().encode(), exp_s.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(sig, expected)


def _password_ok(password: str) -> bool:
    """Accept the OpenCode service password, or the web-UI password (bcrypt hash, via the unit's
    EnvironmentFile). The service password is an auto-generated token most people don't type by
    heart; the UI password is the one they already use for the other LAN pages."""
    if password and hmac.compare_digest(password, _expected_password()):
        return True
    hashed = os.environ.get("LLAMASWAP_UI_HASH", "")
    if password and hashed.startswith("$2"):
        try:
            import bcrypt

            return bcrypt.checkpw(password.encode(), hashed.encode())
        except Exception:  # noqa: BLE001 - a bad hash just means this path doesn't match
            return False
    return False


def _authed(request: Request) -> bool:
    return _token_ok(request.cookies.get(COOKIE))


def _is_https(request: Request) -> bool:
    return request.url.scheme == "https" or request.headers.get("x-forwarded-proto", "").lower() == "https"


_LOGIN_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Voice sign-in</title>
<style>body{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;display:flex;align-items:center;justify-content:center;min-height:100vh;margin:0;background:#f6f5f2;color:#1d1d1f}form{background:#fff;border:1px solid #e3e1dc;border-radius:14px;padding:24px;display:flex;flex-direction:column;gap:12px;width:min(320px,90vw)}input{font:inherit;padding:10px;border:1px solid #ccc;border-radius:10px}button{font:inherit;padding:10px;border:0;border-radius:10px;background:#2f6f5e;color:#fff}.err{color:#a14a1a;font-size:14px}</style></head>
<body><form method="post" action="/login"><h1>Voice sign-in</h1>
<p>Enter the OpenCode password. It is remembered on this device for 30 days.</p>
__ERROR__<label>Password <input type="password" name="password" autocomplete="current-password" required autofocus></label>
<button type="submit">Continue</button></form></body></html>"""


def _speaches_key() -> str:
    for line in (HOME / ".config/speaches/env").read_text().splitlines():
        if line.startswith("API_KEY="):
            return line.split("=", 1)[1].strip().strip("'\"")
    raise RuntimeError("API_KEY not found in ~/.config/speaches/env")


def _wav(pcm: bytes, rate: int = TTS_RATE) -> bytes:
    """Wrap 16-bit mono PCM in a WAV header the browser can decode."""
    header = b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt "
    header += struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16)
    return header + b"data" + struct.pack("<I", len(pcm)) + pcm


# ---------- turning streamed markdown into speakable sentences ----------

_EMOJI = re.compile(
    "[\U0001f000-\U0001faff\U00002600-\U000027bf\U0001f900-\U0001f9ff\U00002b00-\U00002bff️‍]+"
)
_LINK = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_URL = re.compile(r"https?://\S+")
_SENTENCE_END = re.compile(r"(?<=[.!?…])[\"')\]]*\s+|\n+")


_LINK_ONLY_LINE = re.compile(r"[-*+\d.)\s]*(\[[^\]]*\]\()?<?https?://\S+?>?\)?[.,]?")


def speakable(text: str) -> str:
    lines = []
    for line in text.splitlines():
        s = line.strip()
        if not s or re.fullmatch(r"[|:\-\s]+", s):  # blank lines and table separators
            continue
        if _LINK_ONLY_LINE.fullmatch(s):  # a line that is only a link: shown on screen, not read out
            continue
        s = _LINK.sub(r"\1", s)
        s = _URL.sub("a link", s)
        s = _EMOJI.sub("", s)
        s = re.sub(r"^#{1,6}\s*", "", s)  # headings
        s = re.sub(r"^([-*+]|\d+[.)])\s+", "", s)  # list markers
        s = s.strip("|").replace("|", ", ")
        lines.append(s)
    text = " ".join(lines)
    text = re.sub(r"[*_`~]+", "", text)  # bold, italics, inline code
    text = text.replace("→", " to ").replace("&", " and ")
    return re.sub(r"\s+", " ", text).strip()


class Speaker:
    """Collects streamed reply text, cuts it into sentences and speaks them in order."""

    def __init__(self, send_audio, http: httpx.AsyncClient) -> None:
        self._send_audio = send_audio
        self._http = http
        self._buf = ""
        self._in_code = False
        self._said_code = False
        self._queue: asyncio.Queue[str | None] = asyncio.Queue()
        self._worker = asyncio.create_task(self._run())

    def feed(self, delta: str) -> None:
        self._buf += delta
        self._drain(final=False)

    def flush(self) -> None:
        self._drain(final=True)

    def say(self, text: str) -> None:
        self._queue.put_nowait(text)

    def _drain(self, final: bool) -> None:
        # Drop fenced code blocks; mention them once.
        while True:
            fence = self._buf.find("```")
            if fence < 0:
                break
            if self._in_code:
                self._buf = self._buf[fence + 3 :]
                self._in_code = False
            else:
                self._emit(self._buf[:fence], final=True)
                self._buf = self._buf[fence + 3 :]
                self._in_code = True
                if not self._said_code:
                    self._said_code = True
                    self._queue.put_nowait("I've put the code on screen.")
        if self._in_code:
            # keep only a possible partial fence marker at the end
            self._buf = self._buf[-2:] if not final else ""
            return
        self._emit_partial(final)

    def _emit_partial(self, final: bool) -> None:
        parts = _SENTENCE_END.split(self._buf)
        complete, rest = parts[:-1], parts[-1]
        if final:
            complete, rest = parts, ""
        elif len(rest) > 240:  # very long sentence: cut at a comma or space so speech doesn't lag behind
            cut = max(rest.rfind(", ", 0, 200), rest.rfind(" ", 0, 200))
            if cut > 40:
                complete.append(rest[: cut + 1])
                rest = rest[cut + 1 :]
        self._buf = rest
        for c in complete:
            self._emit(c, final=True)

    def _emit(self, chunk: str, final: bool) -> None:
        text = speakable(chunk)
        if re.search(r"[A-Za-z0-9]", text):
            self._queue.put_nowait(text)

    async def finish(self) -> None:
        self.flush()
        self._queue.put_nowait(None)
        with contextlib.suppress(asyncio.CancelledError):
            await self._worker

    def cancel(self) -> None:
        self._worker.cancel()

    async def _run(self) -> None:
        while (text := await self._queue.get()) is not None:
            try:
                r = await self._http.post(
                    f"{TTS_URL}/v1/audio/speech",
                    headers={"Authorization": f"Bearer {_speaches_key()}"},
                    json={
                        "model": TTS_MODEL,
                        "voice": TTS_VOICE,
                        "input": text,
                        "speed": TTS_SPEED,
                        "response_format": "pcm",
                    },
                    timeout=120,
                )
                r.raise_for_status()
                rate = int(r.headers.get("x-audio-sample-rate", TTS_RATE))
                await self._send_audio(_wav(r.content, rate))
            except (httpx.HTTPError, RuntimeError):
                continue  # a sentence that fails to synthesise is still on screen


# ---------- OpenCode ----------


class OpenCode:
    def __init__(self) -> None:
        self.http = httpx.AsyncClient(base_url=OPENCODE, auth=_opencode_auth(), timeout=30)

    async def create_session(self) -> dict:
        r = await self.http.post(
            "/api/session",
            json={"agent": AGENT, "location": {"directory": WORKDIR}},
        )
        r.raise_for_status()
        session = r.json()["data"]
        await self.http.post(
            f"/api/session/{session['id']}/synthetic",
            json={"text": VOICE_NOTE, "description": "Voice mode instructions", "resume": False},
        )
        return session

    async def get_session(self, sid: str) -> dict | None:
        r = await self.http.get(f"/api/session/{sid}")
        return r.json()["data"] if r.status_code == 200 else None

    async def history(self, sid: str, limit: int = 60) -> list[dict]:
        """The visible back-and-forth of a session, oldest first (typed/spoken messages and reply text only)."""
        r = await self.http.get(f"/api/session/{sid}/message", params={"order": "desc", "limit": str(limit)})
        if r.status_code != 200:
            return []
        items = []
        for m in reversed(r.json().get("data", [])):
            if m.get("type") == "user" and m.get("text"):
                items.append({"role": "you", "text": m["text"]})
            elif m.get("type") == "assistant":
                text = "".join(p.get("text", "") for p in m.get("content", []) if p.get("type") == "text").strip()
                if text:
                    items.append({"role": "bot", "text": text})
        return items

    async def prompt(self, sid: str, text: str) -> None:
        r = await self.http.post(f"/api/session/{sid}/prompt", json={"text": text})
        r.raise_for_status()

    async def interrupt(self, sid: str) -> None:
        with contextlib.suppress(httpx.HTTPError):
            await self.http.post(f"/api/session/{sid}/interrupt")

    async def reply_permission(self, sid: str, rid: str, decision: str) -> None:
        await self.http.post(f"/api/session/{sid}/permission/{rid}/reply", json={"decision": decision})


app = FastAPI()
oc: OpenCode | None = None
speech_http = httpx.AsyncClient()


@app.on_event("startup")
async def _startup() -> None:
    global oc
    oc = OpenCode()


@app.get("/", response_model=None)
async def index(request: Request) -> FileResponse | RedirectResponse:
    if not _authed(request):
        return RedirectResponse("/login", status_code=303)
    return FileResponse(HERE / "static/index.html", headers={"Cache-Control": "no-store"})


@app.get("/manifest.json")
async def manifest() -> JSONResponse:
    return JSONResponse(
        {
            "name": "Voice",
            "short_name": "Voice",
            "start_url": "/",
            "display": "standalone",
            "background_color": "#f6f5f2",
            "theme_color": "#2f6f5e",
        },
        headers={"Cache-Control": "no-store"},
    )


@app.get("/login")
async def login_get() -> HTMLResponse:
    return HTMLResponse(_LOGIN_HTML.replace("__ERROR__", ""))


@app.post("/login", response_model=None)
async def login_post(request: Request) -> HTMLResponse | RedirectResponse:
    # Parse the form body by hand: the voice venv has no python-multipart.
    fields = parse_qs((await request.body()).decode("utf-8", "replace"))
    password = fields.get("password", [""])[0]
    if _password_ok(password):
        resp = RedirectResponse("/", status_code=303)
        resp.set_cookie(COOKIE, _make_token(), max_age=COOKIE_MAX_AGE, httponly=True,
                        samesite="lax", secure=_is_https(request), path="/")
        return resp
    return HTMLResponse(_LOGIN_HTML.replace("__ERROR__", '<p class="err">Wrong password. Try again.</p>'), status_code=401)


@app.get("/health")
async def health() -> JSONResponse:
    return JSONResponse({"ok": True, "voice": TTS_VOICE, "speed": TTS_SPEED, "agent": AGENT})


async def transcribe(audio: bytes) -> str:
    """Boost quiet microphones (the Bathys peaks around -30 dBFS) and send the audio to Whisper."""
    proc = await asyncio.create_subprocess_exec(
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-i", "pipe:0",
        "-ac", "1", "-ar", "16000", "-af", "dynaudnorm=f=150:g=15", "-f", "wav", "pipe:1",
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )  # fmt: skip
    wav, _ = await proc.communicate(audio)
    if proc.returncode != 0 or len(wav) < 16000:  # under about half a second
        return ""
    r = await speech_http.post(
        f"{SPEACHES}/v1/audio/transcriptions",
        headers={"Authorization": f"Bearer {_speaches_key()}"},
        files={"file": ("speech.wav", wav, "audio/wav")},
        data={"model": STT_MODEL, "language": "en", "response_format": "json"},
        timeout=120,
    )
    r.raise_for_status()
    return r.json().get("text", "").strip()


class Conversation:
    """One browser tab's connection: runs one turn at a time and keeps listening for stop and permission replies."""

    def __init__(self, ws: WebSocket) -> None:
        self.ws = ws
        self.sid: str | None = None
        self.turn: asyncio.Task | None = None
        self.speaker: Speaker | None = None
        self.send_lock = asyncio.Lock()

    async def send(self, **msg) -> None:
        async with self.send_lock:
            await self.ws.send_text(json.dumps(msg))

    async def send_audio(self, data: bytes) -> None:
        async with self.send_lock:
            await self.ws.send_bytes(data)

    async def ensure_session(self) -> str:
        assert oc is not None
        if self.sid is None:
            session = await oc.create_session()
            self.sid = session["id"]
            await self.send(type="session", id=self.sid, title=session.get("title", ""))
        return self.sid

    async def run_turn(self, audio: bytes | None, text: str | None) -> None:
        assert oc is not None
        try:
            if audio is not None:
                await self.send(type="status", text="Transcribing…")
                started = time.monotonic()
                text = await transcribe(audio)
                if not text:
                    await self.send(type="status", text="I didn't catch that. Try again?")
                    await self.send(type="done", outcome="empty")
                    return
                await self.send(type="you", text=text, ms=int((time.monotonic() - started) * 1000))
            assert text
            sid = await self.ensure_session()
            await self.send(type="status", text="Thinking…")
            self.speaker = Speaker(self.send_audio, speech_http)
            outcome = await self._stream_reply(sid, text)
            await self.send(type="status", text="")
            await self.speaker.finish()
            await self.send(type="done", outcome=outcome)
        except asyncio.CancelledError:
            if self.speaker:
                self.speaker.cancel()
            raise
        except Exception as e:  # noqa: BLE001 - report anything to the page instead of dropping the turn
            await self.send(type="error", text=f"{type(e).__name__}: {e}")
            await self.send(type="done", outcome="error")
        finally:
            self.speaker = None

    async def _stream_reply(self, sid: str, text: str) -> str:
        assert oc is not None and self.speaker is not None
        async with oc.http.stream("GET", "/api/event", timeout=httpx.Timeout(None, connect=10)) as events:
            await oc.prompt(sid, text)
            async for line in events.aiter_lines():
                if not line.startswith("data: "):
                    continue
                event = json.loads(line[6:])
                data = event.get("data") or {}
                if data.get("sessionID") != sid:
                    continue
                kind = event.get("type", "")
                if kind == "session.text.delta":
                    self.speaker.feed(data.get("delta", ""))
                    await self.send(type="delta", text=data.get("delta", ""), id=data.get("assistantMessageID"))
                elif kind == "session.text.ended":
                    self.speaker.flush()
                    await self.send(type="break")
                elif kind == "session.reasoning.started":
                    await self.send(type="status", text="Thinking…")
                elif kind == "session.tool.input.started":
                    name = data.get("name", "a tool")
                    await self.send(type="tool", name=name)
                    await self.send(type="status", text=f"Using {name}…")
                elif kind == "permission.asked":
                    what = ", ".join(data.get("resources") or []) or data.get("action", "")
                    await self.send(type="permission", id=data.get("id"), action=data.get("action"), what=what)
                    self.speaker.say(f"I need your okay to use {data.get('action', 'a tool')}. It's on screen.")
                elif kind == "permission.replied":
                    await self.send(type="permission_done", id=data.get("requestID"), reply=data.get("reply"))
                elif kind == "session.execution.succeeded":
                    return "succeeded"
                elif kind in ("session.execution.failed", "session.step.failed"):
                    msg = data.get("error") or data.get("message") or "The model run failed."
                    await self.send(type="error", text=str(msg)[:500])
                    if kind == "session.execution.failed":
                        return "failed"
                elif kind == "session.execution.interrupted":
                    return "interrupted"
        return "disconnected"

    async def stop(self) -> None:
        assert oc is not None
        if self.turn and not self.turn.done():
            self.turn.cancel()
            if self.sid:
                await oc.interrupt(self.sid)
            await self.send(type="status", text="")
            await self.send(type="done", outcome="stopped")


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket) -> None:
    assert oc is not None
    if not _token_ok(ws.cookies.get(COOKIE)):
        await ws.close(code=4401)
        return
    await ws.accept()
    conv = Conversation(ws)
    try:
        while True:
            msg = await ws.receive()
            if msg.get("type") == "websocket.disconnect":
                break
            if msg.get("bytes") is not None:
                if conv.turn and not conv.turn.done():
                    await conv.send(type="status", text="Still working on the last one. Press Stop first.")
                    continue
                conv.turn = asyncio.create_task(conv.run_turn(msg["bytes"], None))
                continue
            data = json.loads(msg.get("text") or "{}")
            kind = data.get("type")
            if kind == "hello":
                sid = data.get("session")
                if sid and await oc.get_session(sid):
                    conv.sid = sid
                await conv.send(type="ready", session=conv.sid, voice=TTS_VOICE, speed=TTS_SPEED, agent=AGENT)
                if conv.sid:
                    await conv.send(type="history", items=await oc.history(conv.sid))
            elif kind == "new":
                await conv.stop()
                conv.sid = None
                await conv.send(type="session", id=None, title="")
            elif kind == "text" and data.get("text", "").strip():
                if conv.turn and not conv.turn.done():
                    await conv.send(type="status", text="Still working on the last one. Press Stop first.")
                    continue
                await conv.send(type="you", text=data["text"].strip())
                conv.turn = asyncio.create_task(conv.run_turn(None, data["text"].strip()))
            elif kind == "stop":
                await conv.stop()
            elif kind == "permission" and conv.sid:
                await oc.reply_permission(conv.sid, data["id"], data.get("decision", "once"))
    except WebSocketDisconnect:
        pass
    finally:
        if conv.turn and not conv.turn.done():
            conv.turn.cancel()
