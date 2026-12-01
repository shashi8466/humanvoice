from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional


class VoiceProvider(ABC):
    @property
    @abstractmethod
    def name(self) -> str:
        """Name of the provider (e.g. elevenlabs, resemble, sandbox)"""
        pass

    @abstractmethod
    async def create_voice(
        self,
        name: str,
        audio_file_path: str,
        description: Optional[str] = None,
        labels: Optional[Dict[str, str]] = None
    ) -> str:
        """
        Creates a new cloned voice from audio recording.
        Returns the provider's voice identifier.
        """
        pass

    @abstractmethod
    async def get_voice(self, voice_id: str) -> Dict[str, Any]:
        """Returns details about a voice."""
        pass

    @abstractmethod
    async def delete_voice(self, voice_id: str) -> bool:
        """Deletes a voice from the provider."""
        pass

    @abstractmethod
    async def generate_speech(
        self,
        voice_id: str,
        text: str,
        language: str,
        settings: Optional[Dict[str, Any]] = None
    ) -> bytes:
        """
        Generates speech audio bytes using the cloned voice.
        Supports multilingual output (Telugu, English, Hindi, etc.).
        """
        pass

    @abstractmethod
    def get_supported_languages(self) -> List[Dict[str, str]]:
        """Returns list of supported languages with code and label."""
        pass

    @abstractmethod
    def validate_audio_sample(self, duration_seconds: float, speech_detected: bool, snr_rating: str) -> Dict[str, Any]:
        """Validates whether audio sample meets cloning requirements."""
        pass

