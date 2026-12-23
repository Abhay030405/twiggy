"""Optional speech gateway. Audio and transcripts stay out of storage and logs."""

import base64
import os
from pathlib import Path
from typing import Literal

import httpx
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/voice")
FORMATS = {
    "audio/webm": "webm",
    "audio/ogg": "ogg",
    "audio/mp4": "mp4",
    "audio/wav": "wav",
}


def credential():
    path = os.getenv("SARVAM_KEY_FILE")
    return (Path(path).read_text() if path else os.getenv("SARVAM_API_KEY", "")).strip()


@router.get("")
def capabilities():
    return {"enabled": bool(credential())}


async def gateway(endpoint, **kwargs):
    key = credential()
    if not key:
        raise HTTPException(503, "Use browser speech")
    try:
        async with httpx.AsyncClient(timeout=15, trust_env=False) as client:
            response = await client.post(
                "https://api.sarvam.ai/" + endpoint,
                headers={"api-subscription-key": key},
                **kwargs,
            )
            result = response.raise_for_status().json()
            if isinstance(result, dict):
                return result
    except (httpx.HTTPError, ValueError):
        pass
    raise HTTPException(502, "Speech service unavailable")


@router.post("/transcribe")
async def transcribe(request: Request):
    mime = request.headers.get("content-type", "").split(";")[0].lower()
    if mime not in FORMATS:
        raise HTTPException(415, "Unsupported recording")
    body = await request.body()
    if not body:
        raise HTTPException(422, "Empty recording")
    data = await gateway(
        "speech-to-text",
        files={"file": ("speech." + FORMATS[mime], body, mime)},
        data={"model": "saaras:v3", "mode": "codemix", "language_code": "unknown"},
    )
    text = data.get("transcript")
    if not isinstance(text, str) or not text.strip() or len(text) > 500:
        raise HTTPException(422, "Try a shorter recording")
    return {"text": text.strip()}


class Speech(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    language: Literal["hi-IN", "en-IN"] = "hi-IN"


@router.post("/speak")
async def speak(body: Speech):
    data = await gateway(
        "text-to-speech",
        json={
            "text": body.text,
            "target_language_code": body.language,
            "model": "bulbul:v3",
            "speaker": "shubh",
            "output_audio_codec": "wav",
        },
    )
    try:
        audio = base64.b64decode(data["audios"][0], validate=True)
        if audio[:4] == b"RIFF" and audio[8:12] == b"WAVE":
            return Response(audio, media_type="audio/wav")
    except (IndexError, KeyError, ValueError, TypeError):
        pass
    raise HTTPException(502, "Speech service returned invalid audio")
