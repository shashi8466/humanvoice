"""
Reliable reference transcription for voice cloning.

OmniVoice infers speaking rate from (reference transcript length / reference duration), and aligns the
reference audio with that transcript. Plain greedy Whisper decoding can fall into a repetition loop
(seen in this project: 8.8 s of audio transcribed as "He is the same thing." x70 = 1,633 chars), which
made OmniVoice think the speaker talks at 185 chars/s and crushed a 25 s script into 6.6 s of gibberish.

This module uses Whisper's own safeguards (temperature fallback, compression-ratio and log-prob
thresholds) and validates the result before it is ever used for cloning.
"""
import re
import zlib
from typing import Optional, Tuple

import numpy as np

# Plausible speaking rates (characters incl. spaces per second). Normal speech is ~10-18.
MIN_CHARS_PER_S, MAX_CHARS_PER_S = 4.0, 26.0
MAX_TEXT_COMPRESSION = 2.4  # Whisper's own hallucination threshold (text gzip ratio)


def text_compression_ratio(text: str) -> float:
    b = text.encode("utf-8")
    return len(b) / max(1, len(zlib.compress(b)))


def repeated_phrase(text: str) -> bool:
    """True if any 3+ word phrase repeats 3+ times back-to-back (classic Whisper loop)."""
    words = re.findall(r"\w+", text.lower())
    for n in (3, 4, 5, 6):
        for i in range(0, max(0, len(words) - 3 * n + 1)):
            seg = words[i:i + n]
            if seg == words[i + n:i + 2 * n] == words[i + 2 * n:i + 3 * n]:
                return True
    return False


def validate_transcript(text: str, seconds: float) -> Tuple[bool, str]:
    t = (text or "").strip()
    if len(t) < 3:
        return False, "no speech recognised"
    rate = len(t) / max(0.1, seconds)
    if rate > MAX_CHARS_PER_S:
        return False, f"transcript implies {rate:.0f} chars/s (impossible for real speech)"
    if rate < MIN_CHARS_PER_S:
        return False, f"transcript implies only {rate:.1f} chars/s (most of the speech was not recognised)"
    if len(t) > 40 and text_compression_ratio(t) > MAX_TEXT_COMPRESSION:
        return False, "transcript is repetitive (recognition loop)"
    if repeated_phrase(t):
        return False, "transcript repeats the same phrase (recognition loop)"
    return True, f"{rate:.1f} chars/s"


APP_LANGS = ["en", "te", "hi", "ta", "kn", "ml", "mr", "bn", "es", "fr", "de", "ja", "ko", "zh", "ar", "pt"]


def detect_language(asr_pipe, wav16k: np.ndarray, candidates=APP_LANGS) -> Tuple[str, float, dict]:
    """Whisper language identification restricted to the app's languages -> (code, probability, all)."""
    import torch
    model, proc = asr_pipe.model, asr_pipe.feature_extractor
    tok = asr_pipe.tokenizer
    vocab = tok.get_vocab()
    codes = [c for c in candidates if f"<|{c}|>" in vocab]
    ids = [vocab[f"<|{c}|>"] for c in codes]
    feats = proc(wav16k[: 16000 * 30], sampling_rate=16000, return_tensors="pt").input_features.to(model.dtype)
    with torch.no_grad():
        logits = model(input_features=feats,
                       decoder_input_ids=torch.tensor([[model.config.decoder_start_token_id]])).logits[0, -1]
    p = torch.softmax(logits[ids].float(), 0).tolist()
    ranked = dict(sorted(zip(codes, p), key=lambda x: -x[1]))
    best = next(iter(ranked))
    return best, ranked[best], ranked


def transcribe(asr_pipe, wav: np.ndarray, sr: int, language: Optional[str] = None) -> Tuple[str, bool, str]:
    """
    Returns (text, valid, reason). Tries Whisper with hallucination safeguards first, then a plain
    pass as a last resort; only a transcript that passes validation is reported valid.
    """
    seconds = len(wav) / sr
    audio = {"raw": np.asarray(wav, dtype=np.float32), "sampling_rate": sr}
    base = {"task": "transcribe"}
    if language:
        base["language"] = language
    attempts = [
        dict(base, temperature=(0.0, 0.2, 0.4, 0.6, 0.8), compression_ratio_threshold=1.35,
             logprob_threshold=-1.0, no_speech_threshold=0.6, condition_on_prev_tokens=False),
        dict(base, num_beams=4, repetition_penalty=1.3, no_repeat_ngram_size=4),
        dict(base),
    ]
    last = ("", False, "not attempted")
    for kw in attempts:
        try:
            text = asr_pipe(dict(audio), generate_kwargs=kw)["text"].strip()
        except Exception as e:  # some kwargs unsupported on some versions -> try next strategy
            last = ("", False, f"recogniser error: {e}")
            continue
        ok, reason = validate_transcript(text, seconds)
        if ok:
            return text, True, reason
        last = (text, False, reason)
    return last
