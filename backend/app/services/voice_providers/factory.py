import logging
from typing import Optional
from backend.app.config import settings
from backend.app.services.voice_providers.base import VoiceProvider
from backend.app.services.voice_providers.elevenlabs import ElevenLabsProvider
from backend.app.services.voice_providers.mock_provider import MockVoiceProvider
from backend.app.services.voice_providers.omnivoice_local import OmniVoiceLocalProvider
from backend.app.services.voice_providers.errors import ProviderAuthError, VoiceNotCloneableError

logger = logging.getLogger(__name__)

_mock_instance = MockVoiceProvider()

# Providers that create a genuine speaker clone from the submitted recording.
GENUINE_CLONE_PROVIDERS = {"omnivoice", "elevenlabs"}
# Legacy provider names that never cloned anything (stock TTS voice + pitch/EQ). Kept only so
# existing rows can be recognised and blocked from synthesis.
LEGACY_FAKE_PROVIDERS = {"free_neural", "free", "local", "edge"}
TEST_PROVIDERS = {"sandbox", "mock"}


def sandbox_allowed() -> bool:
    return bool(settings.ALLOW_SANDBOX_PROVIDER)


def get_voice_provider(provider_override: Optional[str] = None, allow_fallback: bool = False) -> VoiceProvider:
    """
    Returns the provider for a given name. Never silently substitutes another provider:
    - 'elevenlabs' (default): genuine Instant Voice Cloning + multilingual TTS.
    - 'sandbox' / 'mock': synthetic test tones; only when ALLOW_SANDBOX_PROVIDER=true (automated tests).
    - legacy 'free_neural': refused - it never cloned the speaker.
    `allow_fallback` is accepted for backwards compatibility and ignored.
    """
    choice = (provider_override or settings.DEFAULT_VOICE_PROVIDER or "omnivoice").lower()
    if choice == "auto":
        choice = "omnivoice"

    if choice in TEST_PROVIDERS:
        if not sandbox_allowed():
            raise VoiceNotCloneableError(
                "This is a SANDBOX test voice. It was never cloned from a real recording and plays synthetic "
                "test tones, so it cannot be used. Re-clone it from its stored recording."
            )
        return _mock_instance

    if choice in LEGACY_FAKE_PROVIDERS:
        raise VoiceNotCloneableError(
            "This voice profile was created by the old 'Free Neural' engine, which did not clone your voice - "
            "it played a stock Microsoft Edge voice with a pitch/EQ filter. Re-clone it from its stored "
            "recording to get your real voice."
        )

    if choice == "omnivoice":
        return OmniVoiceLocalProvider(settings.VOICE_ENGINE_URL, num_step=settings.OMNIVOICE_NUM_STEP or None)

    if choice == "elevenlabs":
        api_key = (settings.ELEVENLABS_API_KEY or "").strip()
        if not api_key:
            raise ValueError(
                "ElevenLabs API Key is not configured. Add a key with 'Voices: Write' and 'Text to Speech' "
                "permissions in Settings to enable genuine voice cloning."
            )
        return ElevenLabsProvider(api_key=api_key, model_id=settings.ELEVENLABS_MODEL_ID)

    raise ValueError(f"Unknown voice provider '{choice}'.")
