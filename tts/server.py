"""Qwen3-TTS server: an OpenAI-compatible /v1/audio/speech front for the voice page.

Runs on 127.0.0.1:9395 with CUDA_VISIBLE_DEVICES=1 (the RTX 2070 SUPER), so it never touches the
3090 where the Strata models live. Speaches (9393) has no Qwen3-TTS executor, hence this small
wrapper. The voice page points at it with VOICE_TTS_URL.

Request/response mirrors speaches closely enough for voice/server.py:
  POST /v1/audio/speech {"model": ..., "voice": <speaker>, "input": text, "speed": 1.0,
                         "response_format": "pcm"} -> WAV or raw PCM
  GET  /health
"""

from __future__ import annotations

import io
import os
import threading
import time

import numpy as np
import soundfile as sf
from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

MODEL_ID = os.environ.get("QWEN_TTS_MODEL", "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice")
DEVICE = os.environ.get("QWEN_TTS_DEVICE", "cuda:0")  # unit pins CUDA_VISIBLE_DEVICES=1
DTYPE = os.environ.get("QWEN_TTS_DTYPE", "bfloat16")  # Turing (2070) has no native bf16: use float16
DEFAULT_VOICE = os.environ.get("QWEN_TTS_VOICE", "Aiden")
# Free-form style description passed to the model (tone, emotion, pacing). Empty = no instruction.
INSTRUCT = os.environ.get(
    "QWEN_TTS_INSTRUCT",
    "Warm, friendly and upbeat: a helpful, confident assistant who genuinely enjoys helping. "
    "Natural, relaxed American accent, clear and conversational, with a light cheerful tone "
    "and a smile in the voice. Brisk but easy pacing, never rushed.",
)

app = FastAPI(title="qwen3-tts")
_state: dict = {}
_lock = threading.Lock()


def _load() -> None:
    if "model" in _state:
        return
    import torch
    from qwen_tts import Qwen3TTSModel

    dtype = {"float16": torch.float16, "bfloat16": torch.bfloat16}.get(DTYPE, torch.bfloat16)
    started = time.monotonic()
    model = Qwen3TTSModel.from_pretrained(
        MODEL_ID,
        device_map=DEVICE,
        dtype=dtype,
        attn_implementation="sdpa",  # flash-attn needs a compile step; sdpa is close enough here
    )
    _state["model"] = model
    _state["speakers"] = model.get_supported_speakers()
    print(f"loaded {MODEL_ID} on {DEVICE} in {time.monotonic() - started:.1f}s; speakers: {_state['speakers']}", flush=True)


class SpeechRequest(BaseModel):
    model: str = "qwen3-tts"
    voice: str = DEFAULT_VOICE
    input: str
    speed: float = 1.0
    response_format: str = "pcm"
    language: str = "English"


@app.on_event("startup")
def _startup() -> None:
    _load()


@app.get("/health")
def health() -> dict:
    return {"ok": True, "model": MODEL_ID, "device": DEVICE, "loaded": "model" in _state,
            "speakers": _state.get("speakers", [])}


@app.post("/v1/audio/speech")
def speech(req: SpeechRequest) -> Response:
    text = req.input.strip()
    if not text:
        raise HTTPException(status_code=400, detail="empty input")
    with _lock:
        _load()
        model = _state["model"]
        voice = (req.voice or DEFAULT_VOICE).lower()
        speakers = [s.lower() for s in _state.get("speakers", [])]
        if voice not in speakers:
            raise HTTPException(status_code=400, detail=f"unknown voice {req.voice!r}; have {_state['speakers']}")
        # Qwen3-TTS has no speed knob; approximate by asking for a pace in the instruction text.
        instruct = INSTRUCT
        if req.speed > 1.15:
            instruct = "Speak a little briskly, with energy."
        elif req.speed < 0.9:
            instruct = "Speak slowly and calmly."
        wavs, sr = model.generate_custom_voice(
            text=text,
            language=req.language,
            speaker=voice,
            instruct=instruct,
        )
        audio = np.asarray(wavs[0], dtype=np.float32)
    if req.response_format == "pcm":
        pcm = (np.clip(audio, -1.0, 1.0) * 32767).astype(np.int16).tobytes()
        return Response(content=pcm, media_type="audio/pcm",
                        headers={"X-Audio-Sample-Rate": str(sr)})
    buf = io.BytesIO()
    sf.write(buf, audio, sr, format="WAV")
    return Response(content=buf.getvalue(), media_type="audio/wav")