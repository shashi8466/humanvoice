"""
Single source of truth for turning text into audio with a saved voice profile.

Preview, Text-to-Speech, Video narration replacement and Video dubbing ALL go through
`synthesize_with_profile`, so they use exactly the same provider voice ID, the same model
selection, the same validity checks and the same logging. There is no default voice and
no silent provider substitution anywhere in this path.
"""
import logging
from typing import Any, Dict, Optional, Tuple
from fastapi import HTTPException, status
from backend.app.models.voice import VoiceProfile
from backend.app.services.voice_providers.factory import (
    get_voice_provider, GENUINE_CLONE_PROVIDERS, TEST_PROVIDERS, sandbox_allowed,
)
from backend.app.services.voice_providers.errors import (
    VoiceProviderError, VoiceNotCloneableError, ProviderVoiceNotFoundError,
)

logger = logging.getLogger("voiceverse.synthesis")

STATUS_READY = "ready"
STATUS_NOT_CLONED = "not_cloned"          # legacy fake engine / sandbox test voice
STATUS_PROVIDER_MISSING = "provider_missing"  # voice deleted on provider side
STATUS_FAILED_SELF_TEST = "failed_self_test"  # engine proved the clone produces unintelligible speech


# Unicode blocks that unambiguously identify the language of a script.
_SCRIPT_LANG = [
    ((0x0C00, 0x0C7F), "te"), ((0x0B80, 0x0BFF), "ta"), ((0x0C80, 0x0CFF), "kn"), ((0x0D00, 0x0D7F), "ml"),
    ((0x0980, 0x09FF), "bn"), ((0x0900, 0x097F), "hi"), ((0x0600, 0x06FF), "ar"), ((0xAC00, 0xD7AF), "ko"),
    ((0x3040, 0x30FF), "ja"), ((0x4E00, 0x9FFF), "zh"),
]


def resolve_language(text: str, requested: str) -> str:
    """
    If the text is written in a script that clearly belongs to another language (e.g. Telugu letters
    with "English" selected), use the script's language. Generating Telugu text as English - and then
    checking it as English - can only produce a failure. Devanagari keeps hi/mr as selected.
    """
    counts: Dict[str, int] = {}
    letters = 0
    for ch in text or "":
        if ch.isalpha():
            letters += 1
            cp = ord(ch)
            for (lo, hi), lang in _SCRIPT_LANG:
                if lo <= cp <= hi:
                    counts[lang] = counts.get(lang, 0) + 1
                    break
    if not counts or letters == 0:
        return requested
    lang, n = max(counts.items(), key=lambda kv: kv[1])
    if n / letters < 0.5:
        return requested  # mostly Latin text: keep the user's choice
    if lang == "hi" and requested in ("hi", "mr"):
        return requested
    if lang != requested:
        logger.info("Language auto-corrected from %s to %s based on the script's writing system", requested, lang)
    return lang


def is_genuine_clone(voice: VoiceProfile) -> bool:
    return (voice.provider or "").lower() in GENUINE_CLONE_PROVIDERS and bool(voice.provider_voice_id)


def provider_error_to_http(e: Exception, action: str) -> HTTPException:
    if isinstance(e, HTTPException):
        return e
    if isinstance(e, VoiceProviderError):
        return HTTPException(status_code=e.http_status, detail=f"{action}: {e}")
    if isinstance(e, ValueError):
        return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"{action}: {e}")
    logger.exception("%s failed unexpectedly", action)
    return HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"{action}: {e}")


def _assert_usable(voice: VoiceProfile) -> None:
    provider = (voice.provider or "").lower()
    if provider in TEST_PROVIDERS and sandbox_allowed():
        return
    if not is_genuine_clone(voice) or voice.status == STATUS_NOT_CLONED:
        # get_voice_provider raises the precise, user-facing explanation for legacy/sandbox voices.
        get_voice_provider(provider)
        raise VoiceNotCloneableError(
            f"Voice profile '{voice.voice_name}' is not a genuine cloned voice. Re-clone it before use."
        )
    if voice.status == STATUS_FAILED_SELF_TEST:
        raise VoiceNotCloneableError(
            f"Actor voice '{voice.voice_name}' failed the automatic quality self-test, so it would produce "
            f"unintelligible speech. Its recording is probably not clear single-speaker speech (e.g. a clip with "
            f"music). Record or upload 30 s - 2 min of clear speech and create the voice again."
        )
    if voice.status == STATUS_PROVIDER_MISSING:
        raise ProviderVoiceNotFoundError(
            f"The cloned voice for '{voice.voice_name}' is no longer available on {voice.provider}. Re-clone it."
        )
    if voice.status != STATUS_READY:
        raise VoiceNotCloneableError(f"Voice profile '{voice.voice_name}' is not ready (status: {voice.status}).")


async def synthesize_with_profile(
    voice: VoiceProfile,
    text: str,
    language: str,
    settings: Optional[Dict[str, Any]] = None,
    purpose: str = "tts",
    db=None,
) -> Tuple[bytes, str]:
    """
    Generates speech using the profile's saved provider voice ID.
    Returns (mp3_bytes, model_id_used). Raises HTTPException with an accurate status on failure.
    """
    action = {"preview": "Preview generation failed", "video": "Video narration failed"}.get(
        purpose, "Speech generation failed")
    language = resolve_language(text, language)
    try:
        _assert_usable(voice)
        provider = get_voice_provider(voice.provider)
        model_id = provider.select_model(language) if hasattr(provider, "select_model") else provider.name
        logger.info(
            "SYNTH purpose=%s voice_profile_id=%s provider=%s provider_voice_id=%s model=%s language=%s chars=%d",
            purpose, voice.id, voice.provider, voice.provider_voice_id, model_id, language, len(text or ""),
        )
        audio = await provider.generate_speech(
            voice_id=voice.provider_voice_id, text=text, language=language, settings=settings or {},
        )
        if not audio:
            raise VoiceProviderError("Provider returned no audio.")
        return audio, model_id
    except ProviderVoiceNotFoundError as e:
        # Persist the fact so the library shows an accurate status instead of 'ready'.
        if db is not None and is_genuine_clone(voice):
            voice.status = STATUS_PROVIDER_MISSING
            db.commit()
        logger.warning("SYNTH voice missing on provider: profile=%s provider_voice_id=%s",
                       voice.id, voice.provider_voice_id)
        raise provider_error_to_http(e, action)
    except VoiceNotCloneableError as e:
        # The engine proved this clone unreliable: persist it so the UI stops offering it.
        # Only the overall quality self-test disables the voice; a failed per-language test only
        # means "not in this language" (the voice may be fine in others).
        if db is not None and is_genuine_clone(voice) and "quality self-test" in str(e):
            voice.status = STATUS_FAILED_SELF_TEST
            db.commit()
        logger.warning("SYNTH refused: profile=%s provider_voice_id=%s: %s", voice.id, voice.provider_voice_id, e)
        raise provider_error_to_http(e, action)
    except Exception as e:
        logger.warning("SYNTH failed: profile=%s provider_voice_id=%s error=%s",
                       voice.id, voice.provider_voice_id, e)
        raise provider_error_to_http(e, action)
