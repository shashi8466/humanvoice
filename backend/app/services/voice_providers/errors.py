"""
Typed voice-provider errors so API routes can return accurate HTTP status codes
and user-facing messages instead of a generic 500/502.
"""


class VoiceProviderError(RuntimeError):
    """Generic provider failure (network, 5xx, unexpected response)."""
    http_status = 502


class ProviderAuthError(VoiceProviderError):
    """Provider API key invalid or lacking a required permission.
    424 (not 401) so clients never confuse it with the user's own session expiring."""
    http_status = 424


class ProviderPlanError(ProviderAuthError):
    """The provider account's subscription does not include the feature (e.g. Instant Voice Cloning)."""
    http_status = 402


class ProviderQuotaError(VoiceProviderError):
    """Character quota or voice-slot limit exhausted on the provider account."""
    http_status = 402


class ProviderVoiceNotFoundError(VoiceProviderError):
    """The saved provider voice ID no longer exists on the provider (deleted / wrong account)."""
    http_status = 410


class UnsupportedLanguageError(VoiceProviderError):
    """Requested language is not supported by any available model for this provider."""
    http_status = 422


class InvalidAudioError(VoiceProviderError):
    """Provider rejected the enrollment audio (format, length, no speech)."""
    http_status = 422


class VoiceNotCloneableError(VoiceProviderError):
    """The voice profile does not reference a genuine cloned voice and must not be used for synthesis."""
    http_status = 409
