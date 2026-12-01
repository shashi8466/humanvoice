"""
Voice accuracy evaluation: does the generated speech sound like the original speaker?

Compares a generated sentence against a HELD-OUT stretch of the user's original recording
(real speech that was NOT used as the cloning reference), so the comparison is fair. Every
metric is reported next to a calibration value measured on the user's own voice (reference
window vs held-out window), i.e. how much the real person varies from themselves.

Metrics (all measured, nothing invented):
  speaker_similarity  WavLM-base-plus-sv x-vector cosine similarity (model card: >= 0.86 same speaker)
  pitch               median F0 (pYIN) difference in semitones; pitch-variation (intonation) ratio
  timbre              long-term average spectrum (64 log-mel bands, level-normalised) RMS difference, dB
  pace                syllable-rate ratio (envelope peaks, language-independent approximation)
  pronunciation       Whisper character error rate of the generated speech vs the input text
"""
import os
import re
import subprocess
from typing import Dict, List, Optional, Tuple

import numpy as np
import torch

SR = 16000
SV_MODEL = "microsoft/wavlm-base-plus-sv"
SAME_SPEAKER_THRESHOLD = 0.86   # from the model card

_sv = None


def load16k(path: str) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "quiet", "-i", path, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True).stdout
    if not raw:
        raise ValueError(f"Could not decode audio: {os.path.basename(path)}")
    return np.frombuffer(raw, dtype=np.float32).copy()


def _speaker_model():
    global _sv
    if _sv is None:
        from transformers import AutoFeatureExtractor, WavLMForXVector
        _sv = (AutoFeatureExtractor.from_pretrained(SV_MODEL), WavLMForXVector.from_pretrained(SV_MODEL).eval())
    return _sv


@torch.no_grad()
def speaker_embedding(wav: np.ndarray) -> torch.Tensor:
    fe, model = _speaker_model()
    e = model(**fe(wav[: SR * 30], sampling_rate=SR, return_tensors="pt")).embeddings
    return torch.nn.functional.normalize(e, dim=-1)[0]


def similarity(a: np.ndarray, b: np.ndarray) -> float:
    return float(speaker_embedding(a) @ speaker_embedding(b))


def pitch_stats(wav: np.ndarray) -> Dict[str, float]:
    import librosa
    f0, voiced, _ = librosa.pyin(wav, fmin=60, fmax=400, sr=SR, frame_length=1024, hop_length=320)
    f0 = f0[voiced & np.isfinite(f0)]
    if len(f0) < 10:
        return {"median_hz": float("nan"), "variation_semitones": float("nan")}
    semis = 12 * np.log2(f0 / np.median(f0))
    return {"median_hz": float(np.median(f0)), "variation_semitones": float(np.std(semis))}


def ltas(wav: np.ndarray) -> np.ndarray:
    import librosa
    mel = librosa.feature.melspectrogram(y=wav, sr=SR, n_fft=1024, hop_length=256, n_mels=64, fmax=8000)
    db = librosa.power_to_db(mel + 1e-10)
    energy = db.mean(axis=0)
    speech = db[:, energy > np.percentile(energy, 40)]  # speech frames only
    profile = speech.mean(axis=1)
    return profile - profile.mean()


def syllable_rate(wav: np.ndarray) -> float:
    from scipy.signal import find_peaks
    hop = int(0.01 * SR)
    env = np.array([np.sqrt(np.mean(wav[i:i + hop] ** 2)) for i in range(0, len(wav) - hop, hop)])
    env = np.convolve(env, np.ones(5) / 5, mode="same")
    db = 20 * np.log10(env + 1e-8)
    active = db > np.percentile(db, 30)
    peaks, _ = find_peaks(db, prominence=4, distance=8)  # >= 80 ms apart
    peaks = [p for p in peaks if active[p]]
    active_s = max(0.5, active.sum() * 0.01)
    return len(peaks) / active_s


def cer(ref: str, hyp: str) -> float:
    norm = lambda s: re.sub(r"[\s\.,!?।॥'\"\-:;()]", "", (s or "").lower())
    r, h = norm(ref), norm(hyp)
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            prev, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, prev + (r[i - 1] != h[j - 1]))
    return d[len(h)] / max(1, len(r))


def held_out_segment(source: np.ndarray, ref_span: Optional[Tuple[float, float]],
                     select_fn) -> Tuple[np.ndarray, bool]:
    """Real speech from the source recording outside the cloning reference window.
    Returns (segment, independent) - independent=False means the recording was too short."""
    if ref_span:
        a, b = int(ref_span[0] * SR), int(ref_span[1] * SR)
        before, after = source[: max(0, a - SR // 4)], source[b + SR // 4:]
        side = before if len(before) >= len(after) else after
        if len(side) >= 4 * SR:
            return select_fn(side), True
        return source, False
    return select_fn(source), True


def _band(value, good, warn, higher_is_better=True):
    if value is None or not np.isfinite(value):
        return "unknown"
    if higher_is_better:
        return "good" if value >= good else "warning" if value >= warn else "mismatch"
    return "good" if value <= good else "warning" if value <= warn else "mismatch"


def evaluate(generated: np.ndarray, original_heldout: np.ndarray, reference: Optional[np.ndarray],
             text: str, transcript: str, independent: bool) -> Dict:
    sim = similarity(generated, original_heldout)
    ceiling = similarity(reference, original_heldout) if reference is not None and independent else None

    p_gen, p_org = pitch_stats(generated), pitch_stats(original_heldout)
    pitch_diff = (abs(12 * np.log2(p_gen["median_hz"] / p_org["median_hz"]))
                  if np.isfinite(p_gen["median_hz"]) and np.isfinite(p_org["median_hz"]) else float("nan"))
    intonation_ratio = (p_gen["variation_semitones"] / p_org["variation_semitones"]
                        if p_org["variation_semitones"] and np.isfinite(p_org["variation_semitones"]) else float("nan"))

    l_gen, l_org = ltas(generated), ltas(original_heldout)
    timbre_diff = float(np.sqrt(np.mean((l_gen - l_org) ** 2)))
    timbre_ceiling = float(np.sqrt(np.mean((ltas(reference) - l_org) ** 2))) if reference is not None and independent else None

    pace_ratio = syllable_rate(generated) / max(0.1, syllable_rate(original_heldout))
    pron = cer(text, transcript)

    timbre_allow = (timbre_ceiling or 2.5) + 1.5
    checks = {
        "speaker_similarity": {
            "value": round(sim, 3), "your_voice_vs_itself": round(ceiling, 3) if ceiling is not None else None,
            "threshold": SAME_SPEAKER_THRESHOLD,
            "status": _band(sim, max(SAME_SPEAKER_THRESHOLD, (ceiling or 0.95) - 0.03), SAME_SPEAKER_THRESHOLD),
            "explain": "Speaker-verification embedding similarity (0-1). 0.86+ = same person per the model's calibration.",
        },
        "pitch": {
            "generated_hz": round(p_gen["median_hz"], 1) if np.isfinite(p_gen["median_hz"]) else None,
            "original_hz": round(p_org["median_hz"], 1) if np.isfinite(p_org["median_hz"]) else None,
            "difference_semitones": round(pitch_diff, 2) if np.isfinite(pitch_diff) else None,
            "status": _band(pitch_diff, 1.5, 3.0, higher_is_better=False),
            "explain": "Typical voice pitch. Under 1.5 semitones difference is hard to hear.",
        },
        "intonation": {
            "variation_ratio": round(intonation_ratio, 2) if np.isfinite(intonation_ratio) else None,
            "status": _band(abs(1 - intonation_ratio) if np.isfinite(intonation_ratio) else float("nan"),
                            0.25, 0.5, higher_is_better=False),
            "explain": "How much the pitch moves (melody of speech) compared with the original. 1.0 = same.",
        },
        "timbre": {
            "difference_db": round(timbre_diff, 2), "your_voice_vs_itself_db": round(timbre_ceiling, 2) if timbre_ceiling is not None else None,
            "status": _band(timbre_diff, timbre_allow, timbre_allow + 2.0, higher_is_better=False),
            "explain": "Tone colour: average spectral shape difference (dB). Compared with how much your own recording varies.",
        },
        "pace": {
            "ratio": round(pace_ratio, 2),
            "status": _band(abs(1 - pace_ratio), 0.15, 0.3, higher_is_better=False),
            "explain": "Speaking-rate ratio vs the original (syllables per second, approximate). 1.0 = same pace.",
        },
        "pronunciation": {
            "character_error_rate": round(pron, 3), "transcript": transcript,
            "status": _band(pron, 0.10, 0.25, higher_is_better=False),
            "explain": "Speech recognition of the generated audio vs the text you asked for (lower is better).",
        },
    }
    statuses = [c["status"] for c in checks.values()]
    identity_ok = checks["speaker_similarity"]["status"] == "good"
    overall = ("match" if identity_ok and "mismatch" not in statuses
               else "partial" if checks["speaker_similarity"]["status"] != "mismatch"
               else "mismatch")
    issues = [f"{k}: {c['explain']}" for k, c in checks.items() if c["status"] in ("mismatch", "warning")]
    return {"overall": overall, "independent_comparison": independent, "checks": checks, "issues": issues}
