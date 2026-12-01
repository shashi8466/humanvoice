"""
Local OmniVoice provider - genuine zero-shot voice cloning without any subscription.

Talks to the local voice engine (voice_engine/server.py, separate venv with PyTorch) over
127.0.0.1. Cloning builds a reusable voice prompt from the user's own recording; every
generation is conditioned on that prompt, so the same speaker identity is used for every
language and every module.
"""
import logging
import os
import subprocess
import tempfile
import uuid
from typing import Any, Dict, List, Optional

import httpx

from backend.app.services.voice_providers.base import VoiceProvider
from backend.app.services.voice_providers.elevenlabs import SUPPORTED_LANGUAGES, ALL_CODES
from backend.app.services.voice_providers.errors import (
    VoiceProviderError, ProviderVoiceNotFoundError, UnsupportedLanguageError, InvalidAudioError,
    VoiceNotCloneableError,
)

logger = logging.getLogger("voiceverse.omnivoice")

MIN_SECONDS = 5.0
RECOMMENDED_SECONDS = 30.0


class OmniVoiceLocalProvider(VoiceProvider):
    def __init__(self, engine_url: str, num_step: Optional[int] = None):
        self.engine_url = engine_url.rstrip("/")
        self.num_step = num_step

    @property
    def name(self) -> str:
        return "omnivoice"

    def get_supported_languages(self) -> List[Dict[str, str]]:
        return SUPPORTED_LANGUAGES

    def select_model(self, language: str) -> str:
        if (language or "").lower() not in ALL_CODES:
            raise UnsupportedLanguageError(f"Language '{language}' is not supported by this application.")
        return "omnivoice"

    # ------------------------------------------------------------------ engine I/O
    def _engine_down(self, e: Exception) -> VoiceProviderError:
        return VoiceProviderError(
            f"The local voice engine is not running at {self.engine_url}. Start it with "
            f"start_voice_engine.bat (first start downloads the model and can take a few minutes). [{e}]"
        )

    @staticmethod
    def _detail(r: httpx.Response) -> str:
        try:
            return str(r.json().get("detail", r.text))
        except Exception:
            return r.text[:300]

    # ------------------------------------------------------------------ enrollment
    def validate_audio_sample(self, duration_seconds: float, speech_detected: bool, snr_rating: str) -> Dict[str, Any]:
        base = {"duration_seconds": duration_seconds, "provider_name": "OmniVoice (local, free)",
                "provider_minimum_seconds": MIN_SECONDS}
        if not speech_detected:
            return {**base, "speech_detected": False, "quality_score": 0.1, "quality_rating": "Insufficient",
                    "noise_level": "High/Silent", "supported_for_instant_cloning": False, "can_proceed": False,
                    "message": "No human speech was detected in this recording, so it cannot be cloned.",
                    "recommendation": "Record or upload clear spoken speech with minimal background noise."}
        if duration_seconds < MIN_SECONDS:
            return {**base, "speech_detected": True, "quality_score": 0.25, "quality_rating": "Insufficient",
                    "noise_level": "Acceptable", "supported_for_instant_cloning": False, "can_proceed": False,
                    "message": (f"{duration_seconds:.1f}s is too short. A 1-2 second clip doesn't contain enough "
                                f"of your voice to capture your timbre and accent; at least {MIN_SECONDS:.0f}s "
                                f"of speech is required."),
                    "recommendation": "Record 30 seconds to 2 minutes of natural speech for the best clone."}
        if duration_seconds < RECOMMENDED_SECONDS:
            return {**base, "speech_detected": True, "quality_score": 0.7, "quality_rating": "Good",
                    "noise_level": "Acceptable", "supported_for_instant_cloning": True, "can_proceed": True,
                    "message": f"{duration_seconds:.1f}s of speech is enough to clone your voice.",
                    "recommendation": ("A longer recording (30s-2min) lets the engine pick the cleanest "
                                       "stretch of your voice as the reference.")}
        return {**base, "speech_detected": True, "quality_score": 0.95, "quality_rating": "Excellent",
                "noise_level": "Low", "supported_for_instant_cloning": True, "can_proceed": True,
                "message": f"{duration_seconds:.1f}s of speech - ideal for cloning.",
                "recommendation": "Ready to clone."}

    # ------------------------------------------------------------------ lifecycle
    async def create_voice(self, name: str, audio_file_path: str, description: Optional[str] = None,
                           labels: Optional[Dict[str, str]] = None) -> str:
        if not os.path.exists(audio_file_path):
            raise InvalidAudioError("Source audio recording not found on server.")
        voice_id = f"omni_{uuid.uuid4().hex[:16]}"
        try:
            async with httpx.AsyncClient(timeout=900.0) as client:
                r = await client.post(f"{self.engine_url}/voices", json={
                    "voice_id": voice_id, "audio_path": os.path.abspath(audio_file_path), "name": name})
                if r.status_code != 200:
                    msg = f"Voice cloning failed on the local engine [{r.status_code}]: {self._detail(r)}"
                    raise InvalidAudioError(msg) if r.status_code in (400, 422) else VoiceProviderError(msg)
                # Verify before reporting success
                v = await client.get(f"{self.engine_url}/voices/{voice_id}")
                if v.status_code != 200:
                    raise VoiceProviderError(f"Cloned voice '{voice_id}' could not be verified on the engine.")
        except httpx.TransportError as e:
            raise self._engine_down(e)
        meta = r.json()
        logger.info("Cloned %s: reference %.1fs of %.1fs, transcript=%r", voice_id,
                    meta.get("reference_seconds", 0), meta.get("source_seconds", 0),
                    (meta.get("reference_text") or "")[:80])
        return voice_id

    async def get_voice(self, voice_id: str) -> Dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                r = await client.get(f"{self.engine_url}/voices/{voice_id}")
        except httpx.TransportError as e:
            raise self._engine_down(e)
        if r.status_code == 404:
            raise ProviderVoiceNotFoundError(f"Cloned voice '{voice_id}' no longer exists on the voice engine. Re-clone it.")
        if r.status_code != 200:
            raise VoiceProviderError(self._detail(r))
        return r.json()

    async def delete_voice(self, voice_id: str) -> bool:
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                r = await client.delete(f"{self.engine_url}/voices/{voice_id}")
            return r.status_code == 200
        except httpx.TransportError:
            return False

    # ------------------------------------------------------------------ synthesis
    async def generate_speech(self, voice_id: str, text: str, language: str,
                              settings: Optional[Dict[str, Any]] = None) -> bytes:
        if not voice_id:
            raise ProviderVoiceNotFoundError("Voice profile has no provider voice ID.")
        text = (text or "").strip()
        if not text:
            raise VoiceProviderError("Text to synthesize is empty.")
        self.select_model(language)
        settings = settings or {}
        payload: Dict[str, Any] = {"voice_id": voice_id, "text": text, "language": language}
        speed = settings.get("speed")
        if speed is not None and abs(float(speed) - 1.0) > 1e-3:
            payload["speed"] = max(0.5, min(2.0, float(speed)))
        if self.num_step:
            payload["num_step"] = self.num_step
        try:
            # CPU generation of long scripts can take many minutes.
            async with httpx.AsyncClient(timeout=httpx.Timeout(3600.0, connect=10.0)) as client:
                r = await client.post(f"{self.engine_url}/synthesize", json=payload)
        except httpx.TransportError as e:
            raise self._engine_down(e)
        if r.status_code == 404:
            raise ProviderVoiceNotFoundError(f"Cloned voice '{voice_id}' no longer exists on the voice engine. Re-clone it.")
        if r.status_code == 409:
            raise VoiceNotCloneableError(self._detail(r))
        if r.status_code != 200 or not r.content:
            raise VoiceProviderError(f"Local speech generation failed [{r.status_code}]: {self._detail(r)}")
        logger.info("OmniVoice synth voice=%s lang=%s chunks=%s steps=%s audio=%ss", voice_id, language,
                    r.headers.get("X-Chunks"), r.headers.get("X-Num-Step"), r.headers.get("X-Audio-Seconds"))
        return _wav_to_mp3(r.content)


def _wav_to_mp3(wav: bytes) -> bytes:
    tmp = tempfile.mkdtemp(prefix="omni_")
    src, dst = os.path.join(tmp, "in.wav"), os.path.join(tmp, "out.mp3")
    try:
        with open(src, "wb") as f:
            f.write(wav)
        res = subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", src, "-c:a", "libmp3lame", "-b:a", "128k",
                              "-ar", "44100", dst], capture_output=True, text=True)
        if res.returncode != 0:
            raise VoiceProviderError(f"Audio encoding failed: {res.stderr[-300:]}")
        with open(dst, "rb") as f:
            return f.read()
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)
