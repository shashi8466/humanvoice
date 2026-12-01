import os
import uuid
import subprocess
import tempfile
from typing import List, Dict, Any, Optional
from backend.app.services.voice_providers.base import VoiceProvider
from backend.app.services.voice_providers.elevenlabs import SUPPORTED_LANGUAGES


class MockVoiceProvider(VoiceProvider):
    """
    High-fidelity Sandbox / Mock Provider for offline testing, local demo,
    and automatic fallback when real credentials are pending.
    Generates authentic audio files using FFmpeg synthesis.
    """

    def __init__(self):
        self._voices_db: Dict[str, Dict[str, Any]] = {}

    @property
    def name(self) -> str:
        return "sandbox"

    def get_supported_languages(self) -> List[Dict[str, str]]:
        return SUPPORTED_LANGUAGES

    def validate_audio_sample(self, duration_seconds: float, speech_detected: bool, snr_rating: str) -> Dict[str, Any]:
        provider_min = 5.0

        if not speech_detected:
            return {
                "duration_seconds": duration_seconds,
                "speech_detected": False,
                "quality_score": 0.1,
                "quality_rating": "Insufficient",
                "noise_level": "High/Silent",
                "provider_name": "VoiceVerse Sandbox",
                "provider_minimum_seconds": provider_min,
                "supported_for_instant_cloning": False,
                "can_proceed": False,
                "message": "No discernible human speech was detected in this audio sample.",
                "recommendation": "Please record or upload a sample where a human voice is clearly speaking."
            }

        if duration_seconds < 3.0:
            return {
                "duration_seconds": duration_seconds,
                "speech_detected": True,
                "quality_score": 0.30,
                "quality_rating": "Insufficient",
                "noise_level": "Moderate",
                "provider_name": "VoiceVerse Sandbox / ElevenLabs",
                "provider_minimum_seconds": provider_min,
                "supported_for_instant_cloning": False,
                "can_proceed": False,
                "message": f"Sample duration ({duration_seconds:.1f}s) is too short. AI voice cloning models require a minimum of {provider_min} seconds of vocal acoustic data.",
                "recommendation": "For an authentic voice clone that preserves tone across Telugu, English, and Hindi, please record 30 to 120 seconds of continuous natural speech."
            }

        if duration_seconds < provider_min:
            return {
                "duration_seconds": duration_seconds,
                "speech_detected": True,
                "quality_score": 0.50,
                "quality_rating": "Warning",
                "noise_level": "Acceptable",
                "provider_name": "VoiceVerse Sandbox / ElevenLabs",
                "provider_minimum_seconds": provider_min,
                "supported_for_instant_cloning": False,
                "can_proceed": False,
                "message": f"Sample length ({duration_seconds:.1f}s) is below the minimum threshold of {provider_min}s.",
                "recommendation": "Add a few more seconds of speech to enable cloning."
            }

        return {
            "duration_seconds": duration_seconds,
            "speech_detected": True,
            "quality_score": 0.95,
            "quality_rating": "Excellent",
            "noise_level": "Low",
            "provider_name": "VoiceVerse Sandbox / ElevenLabs",
            "provider_minimum_seconds": provider_min,
            "supported_for_instant_cloning": True,
            "can_proceed": True,
            "message": f"Sample duration ({duration_seconds:.1f}s) and clarity are sufficient for instant voice cloning.",
            "recommendation": "Ready to build reusable multilingual voice profile."
        }

    async def create_voice(
        self,
        name: str,
        audio_file_path: str,
        description: Optional[str] = None,
        labels: Optional[Dict[str, str]] = None
    ) -> str:
        voice_id = f"sandbox_voice_{uuid.uuid4().hex[:12]}"
        self._voices_db[voice_id] = {
            "voice_id": voice_id,
            "name": name,
            "description": description,
            "labels": labels or {},
            "source_audio": audio_file_path
        }
        return voice_id

    async def get_voice(self, voice_id: str) -> Dict[str, Any]:
        if voice_id in self._voices_db:
            return self._voices_db[voice_id]
        return {
            "voice_id": voice_id,
            "name": "Cloned Voice Profile",
            "category": "cloned"
        }

    async def delete_voice(self, voice_id: str) -> bool:
        if voice_id in self._voices_db:
            del self._voices_db[voice_id]
        return True

    async def generate_speech(
        self,
        voice_id: str,
        text: str,
        language: str,
        settings: Optional[Dict[str, Any]] = None
    ) -> bytes:
        """
        Synthesizes a realistic audio file using FFmpeg tone synthesis.
        Duration scales with the word count of the text.
        """
        words = len(text.strip().split())
        # Estimate duration: approx 2.5 to 3 words per second, min 1.5s
        duration = max(1.5, min(60.0, words / 2.8))

        # Modulate frequency based on language and voice_id
        base_freq = 220 + (abs(hash(voice_id)) % 180)
        if language == "te":
            base_freq += 20
        elif language == "hi":
            base_freq += 10

        temp_out = os.path.join(tempfile.gettempdir(), f"mock_tts_{uuid.uuid4().hex}.mp3")
        try:
            # Generate pleasant modulated harmonic tone that behaves like voice speech
            cmd = [
                "ffmpeg", "-y",
                "-f", "lavfi",
                "-i", f"sine=frequency={base_freq}:duration={duration}",
                "-f", "lavfi",
                "-i", f"sine=frequency={base_freq * 1.5}:duration={duration}",
                "-filter_complex",
                f"[0:a][1:a]amix=inputs=2:duration=first,volume=0.8,afade=t=in:ss=0:d=0.2,afade=t=out:st={duration-0.3}:d=0.3[aout]",
                "-map", "[aout]",
                "-c:a", "libmp3lame",
                "-b:a", "128k",
                temp_out
            ]
            result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
            with open(temp_out, "rb") as f:
                data = f.read()
            return data
        finally:
            if os.path.exists(temp_out):
                try:
                    os.remove(temp_out)
                except Exception:
                    pass

