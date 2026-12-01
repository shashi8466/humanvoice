import os
import re
import json
import logging
import tempfile
import zlib
import mimetypes
import subprocess
from typing import List, Dict, Any, Optional, Tuple
import httpx
from backend.app.services.voice_providers.base import VoiceProvider
from backend.app.services.voice_providers.errors import (
    VoiceProviderError,
    ProviderAuthError,
    ProviderPlanError,
    ProviderQuotaError,
    ProviderVoiceNotFoundError,
    UnsupportedLanguageError,
    InvalidAudioError,
)

logger = logging.getLogger("voiceverse.elevenlabs")


SUPPORTED_LANGUAGES = [
    {"code": "te", "name": "Telugu", "native": "తెలుగు", "flag": "🇮🇳"},
    {"code": "en", "name": "English", "native": "English", "flag": "🇺🇸"},
    {"code": "hi", "name": "Hindi", "native": "हिन्दी", "flag": "🇮🇳"},
    {"code": "ta", "name": "Tamil", "native": "தமிழ்", "flag": "🇮🇳"},
    {"code": "kn", "name": "Kannada", "native": "ಕನ್ನಡ", "flag": "🇮🇳"},
    {"code": "ml", "name": "Malayalam", "native": "മലയാളം", "flag": "🇮🇳"},
    {"code": "mr", "name": "Marathi", "native": "मराठी", "flag": "🇮🇳"},
    {"code": "bn", "name": "Bengali", "native": "বাংলা", "flag": "🇮🇳"},
    {"code": "es", "name": "Spanish", "native": "Español", "flag": "🇪🇸"},
    {"code": "fr", "name": "French", "native": "Français", "flag": "🇫🇷"},
    {"code": "de", "name": "German", "native": "Deutsch", "flag": "🇩🇪"},
    {"code": "ja", "name": "Japanese", "native": "日本語", "flag": "🇯🇵"},
    {"code": "ko", "name": "Korean", "native": "한국어", "flag": "🇰🇷"},
    {"code": "zh", "name": "Chinese", "native": "中文", "flag": "🇨🇳"},
    {"code": "ar", "name": "Arabic", "native": "العربية", "flag": "🇦🇪"},
    {"code": "pt", "name": "Portuguese", "native": "Português", "flag": "🇧🇷"},
]
ALL_CODES = {l["code"] for l in SUPPORTED_LANGUAGES}

# Per-model language support and per-request character limits, from
# https://elevenlabs.io/docs/overview/models . Only the languages this app exposes are tracked.
_V2_LANGS = {"en", "ja", "zh", "de", "hi", "fr", "ko", "pt", "es", "ar", "ta"}
MODEL_CAPABILITIES: Dict[str, Dict[str, Any]] = {
    # 90+ languages incl. Telugu/Hindi/English, high-fidelity clone speaker preservation.
    "eleven_v4": {"languages": ALL_CODES, "max_chars": 10000, "stitching": False},
    # 70+ languages incl. Telugu.
    "eleven_v3": {"languages": ALL_CODES, "max_chars": 5000, "stitching": False},
    # 29 languages - NO Telugu, Kannada, Malayalam, Marathi, Bengali.
    "eleven_multilingual_v2": {"languages": _V2_LANGS, "max_chars": 10000, "stitching": True},
    "eleven_flash_v2_5": {"languages": _V2_LANGS, "max_chars": 40000, "stitching": True},
    "eleven_turbo_v2_5": {"languages": _V2_LANGS, "max_chars": 40000, "stitching": True},
}
# Order in which models are tried when the configured model cannot speak the requested language.
MODEL_PREFERENCE = ["eleven_v4", "eleven_v3", "eleven_multilingual_v2", "eleven_flash_v2_5"]

# Chunk size we actually send. Well below the hard limits: shorter requests keep prosody
# stable and let a single failed chunk be retried cheaply.
TARGET_CHUNK_CHARS = 2500

# ElevenLabs IVC: works from short clips but quality rises sharply with 1-2 minutes of clean speech.
IVC_MIN_SECONDS = 4.0
IVC_RECOMMENDED_SECONDS = 60.0


RETRY_STATUSES = {429, 500, 502, 503, 504}
MAX_ATTEMPTS = 4


async def request_with_retry(client: httpx.AsyncClient, method: str, url: str, **kwargs) -> httpx.Response:
    """
    Retries rate limits (429), server errors (5xx) and network failures with exponential backoff
    (1s, 2s, 4s; honours Retry-After up to 30s). Non-retryable errors (auth, plan, bad input) return
    immediately so the caller can report them.
    """
    import asyncio
    delay = 1.0
    last_exc: Optional[Exception] = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = await client.request(method, url, **kwargs)
        except httpx.TransportError as e:
            last_exc = e
            response = None
        if response is not None and response.status_code not in RETRY_STATUSES:
            return response
        if attempt == MAX_ATTEMPTS:
            if response is not None:
                return response
            raise VoiceProviderError(f"Could not reach ElevenLabs after {MAX_ATTEMPTS} attempts: {last_exc}")
        wait = delay
        if response is not None:
            try:
                wait = min(30.0, float(response.headers.get("retry-after", delay)))
            except ValueError:
                pass
        logger.warning("ElevenLabs %s %s -> %s; retry %d/%d in %.1fs", method, url.split("?")[0],
                       response.status_code if response is not None else type(last_exc).__name__,
                       attempt, MAX_ATTEMPTS - 1, wait)
        await asyncio.sleep(wait)
        delay *= 2
    raise VoiceProviderError("unreachable")


def _extract_error(response: httpx.Response) -> Tuple[str, str]:
    """Returns (status_code_string, human message) from an ElevenLabs error body."""
    status = ""
    message = response.text[:500]
    try:
        body = response.json()
        detail = body.get("detail", body)
        if isinstance(detail, dict):
            status = str(detail.get("status") or detail.get("code") or "")
            message = detail.get("message") or message
        elif isinstance(detail, list) and detail:
            message = "; ".join(str(d.get("msg", d)) for d in detail)
        elif isinstance(detail, str):
            message = detail
    except Exception:
        pass
    return status, message


def _raise_for_response(response: httpx.Response, action: str, voice_id: Optional[str] = None) -> None:
    if response.status_code == 200:
        return
    code, msg = _extract_error(response)
    text = f"ElevenLabs {action} failed [{response.status_code}{' ' + code if code else ''}]: {msg}"
    low = (code + " " + msg).lower()

    if response.status_code == 401 or "invalid_api_key" in low or "missing_permissions" in low:
        if "voices_write" in low:
            text += (" -> Your ElevenLabs API key lacks the 'Voices: Write' permission. Edit the key in the "
                     "ElevenLabs dashboard and enable it (or use a Full Access key).")
        elif "text_to_speech" in low:
            text += " -> Your ElevenLabs API key lacks the 'Text to Speech' permission."
        raise ProviderAuthError(text)
    if "can_not_use_instant_voice_cloning" in low or ("instant voice cloning" in low and "subscription" in low):
        raise ProviderPlanError(
            "Your ElevenLabs subscription does not include Instant Voice Cloning, so your voice could not be "
            "cloned. Upgrade the ElevenLabs account to the Starter plan or higher (or use an API key from an "
            "account that has it), then click 'Clone with ElevenLabs' again."
        )
    if response.status_code == 402 or "payment_required" in low:
        raise ProviderPlanError(text + " -> This requires a paid ElevenLabs plan (Starter or higher).")
    if "quota_exceeded" in low or "voice_limit_reached" in low or "voice limit" in low:
        raise ProviderQuotaError(text)
    if response.status_code == 404 or "voice_not_found" in low:
        raise ProviderVoiceNotFoundError(
            f"The cloned voice '{voice_id}' no longer exists on your ElevenLabs account "
            f"(it may have been deleted, or the API key belongs to a different account). Re-clone this voice."
        )
    if action == "voice cloning" and response.status_code in (400, 422):
        raise InvalidAudioError(text)
    raise VoiceProviderError(text)


class ElevenLabsProvider(VoiceProvider):
    def __init__(self, api_key: str, model_id: str = "eleven_v4"):
        if not api_key or not api_key.strip():
            raise ValueError("ElevenLabs API Key must not be empty.")
        self.api_key = api_key.strip()
        self.model_id = model_id or "eleven_v4"
        self.base_url = "https://api.elevenlabs.io/v1"

    @property
    def name(self) -> str:
        return "elevenlabs"

    @property
    def _headers(self) -> Dict[str, str]:
        return {"xi-api-key": self.api_key}

    def get_supported_languages(self) -> List[Dict[str, str]]:
        return SUPPORTED_LANGUAGES

    # ------------------------------------------------------------------ model selection
    def select_model(self, language: str) -> str:
        """
        Returns the model that will speak `language`. Uses the configured model when it supports
        the language; otherwise the best model that does. The voice ID is never changed - only
        the synthesis model - so speaker identity is preserved.
        """
        language = (language or "en").lower()
        if language not in ALL_CODES:
            raise UnsupportedLanguageError(f"Language '{language}' is not supported by this application.")
        caps = MODEL_CAPABILITIES.get(self.model_id)
        if caps is None or language in caps["languages"]:
            # Unknown (newer) model ids are trusted as configured.
            return self.model_id
        for candidate in MODEL_PREFERENCE:
            if language in MODEL_CAPABILITIES[candidate]["languages"]:
                logger.warning(
                    "Configured model %s does not support language '%s'; using %s for this request.",
                    self.model_id, language, candidate,
                )
                return candidate
        raise UnsupportedLanguageError(f"No ElevenLabs model available for language '{language}'.")

    # ------------------------------------------------------------------ enrollment validation
    def validate_audio_sample(self, duration_seconds: float, speech_detected: bool, snr_rating: str) -> Dict[str, Any]:
        base = {
            "duration_seconds": duration_seconds,
            "provider_name": "ElevenLabs Instant Voice Cloning",
            "provider_minimum_seconds": IVC_MIN_SECONDS,
        }
        if not speech_detected:
            return {**base,
                    "speech_detected": False, "quality_score": 0.1, "quality_rating": "Insufficient",
                    "noise_level": "High/Silent", "supported_for_instant_cloning": False, "can_proceed": False,
                    "message": "No human speech was detected in this recording, so it cannot be cloned.",
                    "recommendation": "Record or upload clear spoken speech with minimal background noise."}
        if duration_seconds < IVC_MIN_SECONDS:
            return {**base,
                    "speech_detected": True, "quality_score": 0.25, "quality_rating": "Insufficient",
                    "noise_level": "Acceptable", "supported_for_instant_cloning": False, "can_proceed": False,
                    "message": (f"{duration_seconds:.1f}s of audio is too short. A 1-2 second clip does not contain "
                                f"enough of your voice for the cloning model to capture your timbre, accent and "
                                f"speaking style; this app requires at least {IVC_MIN_SECONDS:.0f}s."),
                    "recommendation": "Record 1-2 minutes of natural, continuous speech for a clone that sounds like you."}
        if duration_seconds < 30.0:
            return {**base,
                    "speech_detected": True, "quality_score": 0.6, "quality_rating": "Warning",
                    "noise_level": "Acceptable", "supported_for_instant_cloning": True, "can_proceed": True,
                    "message": (f"{duration_seconds:.1f}s is enough to create a clone, but similarity to your real "
                                f"voice will be limited with this little audio."),
                    "recommendation": "For a clone that reliably sounds like you, use 1-2 minutes of clean speech."}
        if duration_seconds < IVC_RECOMMENDED_SECONDS:
            return {**base,
                    "speech_detected": True, "quality_score": 0.8, "quality_rating": "Good",
                    "noise_level": "Low", "supported_for_instant_cloning": True, "can_proceed": True,
                    "message": f"{duration_seconds:.1f}s of speech is suitable for instant voice cloning.",
                    "recommendation": "1-2 minutes gives the best speaker similarity."}
        return {**base,
                "speech_detected": True, "quality_score": 0.95, "quality_rating": "Excellent",
                "noise_level": "Low", "supported_for_instant_cloning": True, "can_proceed": True,
                "message": f"{duration_seconds:.1f}s of speech - optimal length for instant voice cloning.",
                "recommendation": "Ready to clone."}

    # ------------------------------------------------------------------ voice lifecycle
    async def create_voice(
        self,
        name: str,
        audio_file_path: str,
        description: Optional[str] = None,
        labels: Optional[Dict[str, str]] = None
    ) -> str:
        """
        Submits the user's actual recording to ElevenLabs Instant Voice Cloning (POST /v1/voices/add),
        then confirms the returned voice exists and is a cloned voice before reporting success.
        """
        if not os.path.exists(audio_file_path):
            raise InvalidAudioError(f"Source audio recording not found on server.")

        file_name = os.path.basename(audio_file_path)
        mime_type = mimetypes.guess_type(audio_file_path)[0] or "audio/mpeg"
        with open(audio_file_path, "rb") as f:
            file_bytes = f.read()
        if not file_bytes:
            raise InvalidAudioError("Audio recording file is empty.")

        data = {
            "name": name,
            "description": description or f"VoiceVerse cloned voice: {name}",
            "remove_background_noise": "false",
        }
        if labels:
            data["labels"] = json.dumps({k: str(v) for k, v in labels.items()})

        logger.info("IVC create: name=%r file=%s bytes=%d", name, file_name, len(file_bytes))
        async with httpx.AsyncClient(timeout=180.0) as client:
            try:
                response = await request_with_retry(
                    client, "POST", f"{self.base_url}/voices/add",
                    headers=self._headers,
                    data=data,
                    files=[("files", (file_name, file_bytes, mime_type))],
                )
            except httpx.HTTPError as e:
                raise VoiceProviderError(f"Could not reach ElevenLabs: {e}")
            _raise_for_response(response, "voice cloning")

            voice_id = (response.json() or {}).get("voice_id")
            if not voice_id:
                raise VoiceProviderError("ElevenLabs response did not contain a voice_id; the clone was not created.")

            verify = await client.get(f"{self.base_url}/voices/{voice_id}", headers=self._headers)
            _raise_for_response(verify, "clone verification", voice_id)
            category = (verify.json() or {}).get("category")
            if category not in ("cloned", "professional", "generated", None):
                raise VoiceProviderError(
                    f"ElevenLabs returned voice '{voice_id}' with category '{category}', not a cloned voice."
                )

        logger.info("IVC created: provider_voice_id=%s category=%s", voice_id, category)
        return voice_id

    async def get_voice(self, voice_id: str) -> Dict[str, Any]:
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                response = await client.get(f"{self.base_url}/voices/{voice_id}", headers=self._headers)
            except httpx.HTTPError as e:
                raise VoiceProviderError(f"Could not reach ElevenLabs: {e}")
            _raise_for_response(response, "voice lookup", voice_id)
            return response.json()

    async def delete_voice(self, voice_id: str) -> bool:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.delete(f"{self.base_url}/voices/{voice_id}", headers=self._headers)
            return response.status_code == 200

    # ------------------------------------------------------------------ synthesis
    @staticmethod
    def split_text_into_chunks(text: str, max_chars: int = TARGET_CHUNK_CHARS) -> List[str]:
        """
        Splits long text on paragraph / sentence boundaries (., !, ?, Devanagari danda, newlines),
        falling back to word boundaries for oversized sentences. Never splits inside a word.
        """
        text = text.strip()
        if len(text) <= max_chars:
            return [text]

        pieces = re.split(r'(?<=[.!?।॥\n])\s+', text)
        chunks: List[str] = []
        current = ""
        for piece in pieces:
            piece = piece.strip()
            if not piece:
                continue
            if len(piece) > max_chars:
                if current:
                    chunks.append(current)
                    current = ""
                words, buf = piece.split(" "), ""
                for w in words:
                    if buf and len(buf) + len(w) + 1 > max_chars:
                        chunks.append(buf)
                        buf = w
                    else:
                        buf = f"{buf} {w}".strip()
                current = buf
                continue
            if current and len(current) + len(piece) + 1 > max_chars:
                chunks.append(current)
                current = piece
            else:
                current = f"{current} {piece}".strip()
        if current:
            chunks.append(current)
        return chunks or [text]

    async def _generate_single_chunk(
        self,
        client: httpx.AsyncClient,
        voice_id: str,
        model_id: str,
        language: str,
        text: str,
        voice_settings: Dict[str, Any],
        seed: int,
        previous_text: Optional[str],
        next_text: Optional[str],
    ) -> bytes:
        payload: Dict[str, Any] = {
            "text": text,
            "model_id": model_id,
            "language_code": language,
            "voice_settings": voice_settings,
            "seed": seed,
        }
        if MODEL_CAPABILITIES.get(model_id, {}).get("stitching"):
            if previous_text:
                payload["previous_text"] = previous_text[-500:]
            if next_text:
                payload["next_text"] = next_text[:500]

        url = f"{self.base_url}/text-to-speech/{voice_id}?output_format=mp3_44100_128"
        response = await request_with_retry(client, "POST", url, headers=self._headers, json=payload)
        _raise_for_response(response, "speech generation", voice_id)
        if not response.content or not response.headers.get("content-type", "").startswith("audio"):
            raise VoiceProviderError("ElevenLabs returned an empty or non-audio response.")
        return response.content

    async def generate_speech(
        self,
        voice_id: str,
        text: str,
        language: str,
        settings: Optional[Dict[str, Any]] = None
    ) -> bytes:
        """
        Synthesizes `text` with the saved cloned voice ID. Long text is chunked; every chunk uses the
        same voice ID, model, settings and seed so the speaker stays consistent, and chunks are
        joined in order with FFmpeg.
        """
        if not voice_id:
            raise ProviderVoiceNotFoundError("Voice profile has no provider voice ID.")
        text = (text or "").strip()
        if not text:
            raise VoiceProviderError("Text to synthesize is empty.")

        model_id = self.select_model(language)
        settings = settings or {}
        voice_settings = {
            "stability": float(settings.get("stability", 0.5)),
            # High similarity keeps output close to the enrolled speaker.
            "similarity_boost": float(settings.get("similarity_boost", 0.85)),
            "style": float(settings.get("style", 0.0)),
            "use_speaker_boost": True,
        }
        speed = settings.get("speed")
        if speed is not None:
            voice_settings["speed"] = max(0.7, min(1.2, float(speed)))
        # Stable per-voice seed (crc32 is deterministic across processes, unlike hash()).
        seed = zlib.crc32(voice_id.encode("utf-8"))

        max_chars = min(TARGET_CHUNK_CHARS, MODEL_CAPABILITIES.get(model_id, {}).get("max_chars", TARGET_CHUNK_CHARS))
        chunks = self.split_text_into_chunks(text, max_chars=max_chars)
        logger.info(
            "TTS: provider_voice_id=%s model=%s language=%s chars=%d chunks=%d",
            voice_id, model_id, language, len(text), len(chunks),
        )

        async with httpx.AsyncClient(timeout=180.0) as client:
            audio_parts: List[bytes] = []
            for i, chunk in enumerate(chunks):
                audio_parts.append(await self._generate_single_chunk(
                    client, voice_id, model_id, language, chunk, voice_settings, seed,
                    previous_text=chunks[i - 1] if i > 0 else None,
                    next_text=chunks[i + 1] if i + 1 < len(chunks) else None,
                ))

        if len(audio_parts) == 1:
            return audio_parts[0]
        return _concat_mp3(audio_parts)


def _concat_mp3(parts: List[bytes]) -> bytes:
    """Concatenates MP3 segments in order, re-encoding so the result has one clean header/timeline."""
    tmp = tempfile.mkdtemp(prefix="el_concat_")
    try:
        list_file = os.path.join(tmp, "list.txt")
        with open(list_file, "w", encoding="utf-8") as lf:
            for i, data in enumerate(parts):
                p = os.path.join(tmp, f"part_{i:04d}.mp3")
                with open(p, "wb") as f:
                    f.write(data)
                lf.write(f"file '{p.replace(chr(92), '/')}'\n")
        out = os.path.join(tmp, "out.mp3")
        res = subprocess.run(
            ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", list_file,
             "-c:a", "libmp3lame", "-b:a", "128k", "-ar", "44100", out],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        if res.returncode != 0:
            raise VoiceProviderError(f"Failed to join audio chunks: {res.stderr[-400:]}")
        with open(out, "rb") as f:
            return f.read()
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)
