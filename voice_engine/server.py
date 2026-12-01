"""
VoiceVerse local voice engine - genuine zero-shot voice cloning with OmniVoice (k2-fsa).

Runs as a separate process (own venv with PyTorch) so the 0.6B model loads once and stays warm.
The FastAPI backend calls it over HTTP on 127.0.0.1 only.

  POST   /voices                 clone: build a reusable voice prompt from the user's recording
  GET    /voices/{voice_id}      check a cloned voice exists
  DELETE /voices/{voice_id}      delete it
  POST   /synthesize             speak text in a cloned voice (returns audio/wav)
  GET    /health

How cloning works: a clean 6-15 s window of the user's speech is selected from the recording,
transcribed with Whisper, and encoded into audio tokens (OmniVoice VoiceClonePrompt). Every
generation conditions on that prompt, so Preview, TTS and Video all use the same voice.

Model licence: OmniVoice code is Apache-2.0; the pretrained weights are CC-BY-NC (non-commercial).
"""
import io
import json
import logging
import os
import re
import threading
import time
from contextlib import asynccontextmanager
from typing import Dict, List, Optional

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

import numpy as np
import soundfile as sf
import torch
from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s voice_engine: %(message)s")
log = logging.getLogger("voice_engine")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STORAGE_DIR = os.path.abspath(os.environ.get("VOICE_ENGINE_STORAGE", os.path.join(ROOT, "storage")))
PROMPT_DIR = os.path.join(STORAGE_DIR, "voice_profiles")
os.makedirs(PROMPT_DIR, exist_ok=True)

_HERE = os.path.dirname(os.path.abspath(__file__))
_LOCAL_MODEL = os.path.join(_HERE, "models", "OmniVoice")
_LOCAL_ASR = os.path.join(_HERE, "models", "whisper-large-v3-turbo")
# Prefer the verified local copies (voice_engine/download_model.sh); fall back to the Hub.
MODEL_ID = os.environ.get("OMNIVOICE_MODEL") or (
    _LOCAL_MODEL if os.path.exists(os.path.join(_LOCAL_MODEL, "model.safetensors")) else "k2-fsa/OmniVoice")
ASR_MODEL = os.environ.get("OMNIVOICE_ASR_MODEL") or (
    _LOCAL_ASR if os.path.exists(os.path.join(_LOCAL_ASR, "model.safetensors")) else "openai/whisper-large-v3-turbo")
DEFAULT_STEPS = int(os.environ.get("OMNIVOICE_NUM_STEP", "16"))
# denoise=False keeps the speaker's own microphone/room character instead of "studio-cleaning" it.
# Measured on this project's recording: speaker similarity 0.9746 vs 0.9718 with denoise on.
DEFAULT_DENOISE = os.environ.get("OMNIVOICE_DENOISE", "false").lower() == "true"
CHUNK_CHARS = int(os.environ.get("OMNIVOICE_CHUNK_CHARS", "220"))
GAP_SECONDS = 0.18  # pause inserted between sentence chunks

# Measured on this project's CPU (i5-12400F): every decoding step re-reads the reference, so its
# length drives speed. 13 s ref -> SIM 0.979 at 10x real-time; 6.4 s ref -> SIM 0.963 at 6.1x.
# ~10 s is the compromise. (int8 dynamic quantization was tested and rejected: SIM fell to ~0.6.)
REF_MIN_S, REF_TARGET_S, REF_MAX_S = 6.0, 10.0, 12.0
VOICE_ID_RE = re.compile(r"^omni_[0-9a-f]{12,32}$")

_model = None
_lock = threading.Lock()          # CPU inference: one generation at a time
_prompt_cache: Dict[str, object] = {}


# --------------------------------------------------------------------------- model
def get_model():
    global _model
    if _model is None:
        from omnivoice import OmniVoice
        # All logical cores: measured 19% faster than physical-cores-only, identical output quality.
        torch.set_num_threads(int(os.environ.get("OMNIVOICE_THREADS", os.cpu_count() or 4)))
        device = "cuda:0" if torch.cuda.is_available() else "cpu"
        dtype = torch.float16 if device.startswith("cuda") else torch.float32
        t = time.time()
        _model = OmniVoice.from_pretrained(MODEL_ID, device_map=device, dtype=dtype)
        log.info("OmniVoice loaded on %s in %.1fs", device, time.time() - t)
    return _model


@asynccontextmanager
async def lifespan(app: FastAPI):
    get_model()  # warm up at startup, not on the first user request
    yield


app = FastAPI(title="VoiceVerse Voice Engine", lifespan=lifespan)


# --------------------------------------------------------------------------- helpers
def _paths(voice_id: str):
    if not VOICE_ID_RE.match(voice_id or ""):
        raise HTTPException(400, "Invalid voice id.")
    base = os.path.join(PROMPT_DIR, voice_id)
    return base + ".pt", base + "_ref.wav", base + ".json"


def _inside_storage(path: str) -> str:
    real = os.path.realpath(path or "")
    if os.path.commonpath([os.path.realpath(STORAGE_DIR), real]) != os.path.realpath(STORAGE_DIR):
        raise HTTPException(400, "Audio path must be inside the application storage directory.")
    if not os.path.isfile(real):
        raise HTTPException(404, "Source recording not found.")
    return real


def _load_mono(path: str, sr: int) -> np.ndarray:
    import subprocess
    raw = subprocess.run(
        ["ffmpeg", "-v", "quiet", "-i", path, "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
        capture_output=True,
    ).stdout
    if not raw:
        raise HTTPException(422, "Could not decode the recording.")
    return np.frombuffer(raw, dtype=np.float32).copy()


def select_reference(wav: np.ndarray, sr: int, min_s: Optional[float] = None,
                     target_s: Optional[float] = None, max_s: Optional[float] = None) -> np.ndarray:
    seg, _ = select_reference_span(wav, sr, min_s, target_s, max_s)
    return seg


def select_reference_span(wav: np.ndarray, sr: int, min_s: Optional[float] = None,
                          target_s: Optional[float] = None, max_s: Optional[float] = None):
    """Like select_reference, but also returns the (start_s, end_s) of the chosen window."""
    """
    Picks the best 6-15 s window of continuous speech, cut at natural pauses.
    OmniVoice clones best from 3-15 s of clean speech; long references slow generation and
    degrade similarity, so a 2-minute enrollment is reduced to its most speech-dense window.
    """
    min_s = REF_MIN_S if min_s is None else min_s
    target_s = REF_TARGET_S if target_s is None else target_s
    max_s = REF_MAX_S if max_s is None else max_s
    total = len(wav) / sr
    if total <= max_s:
        return wav, (0.0, total)
    hop = int(0.02 * sr)
    frames = len(wav) // hop
    energy = np.array([np.sqrt(np.mean(wav[i * hop:(i + 1) * hop] ** 2) + 1e-12) for i in range(frames)])
    db = 20 * np.log10(energy)
    speech_thr = max(np.percentile(db, 15) + 12.0, np.percentile(db, 95) - 30.0)
    is_speech = db > speech_thr

    # pause boundaries: runs of >= 250 ms non-speech, remembering each pause's length
    pauses: Dict[int, float] = {0: 1.0}
    run = 0
    for i, s in enumerate(is_speech):
        if s:
            if run >= int(0.25 / 0.02):
                pauses[i - run // 2] = run * 0.02
            run = 0
        else:
            run += 1
    pauses[frames] = 1.0
    bounds = sorted(pauses)

    best, best_score = None, -1.0
    for a in range(len(bounds)):
        for b in range(a + 1, len(bounds)):
            dur = (bounds[b] - bounds[a]) * 0.02
            if dur < min_s:
                continue
            if dur > max_s:
                break
            seg = is_speech[bounds[a]:bounds[b]]
            clip = np.mean(np.abs(wav[bounds[a] * hop:bounds[b] * hop]) > 0.98)
            # Prefer windows that start and end at sentence-like pauses (>= 0.4 s): Whisper transcribes
            # them accurately, and an accurate transcript is what keeps the generated pace natural.
            sentence_bounds = (pauses[bounds[a]] >= 0.4) + (pauses[bounds[b]] >= 0.4)
            score = (float(np.mean(seg)) - abs(dur - target_s) * 0.01 - clip * 10
                     + 0.08 * sentence_bounds)
            if score > best_score:
                best, best_score = (bounds[a], bounds[b]), score
    if best is None:  # no pause structure found: take the most speech-dense window
        win = int(target_s / 0.02)
        sums = np.convolve(is_speech.astype(float), np.ones(win), "valid")
        start = int(np.argmax(sums))
        best = (start, start + win)
    return wav[best[0] * hop:best[1] * hop], (best[0] * 0.02, best[1] * 0.02)


def split_text(text: str, max_chars: int = CHUNK_CHARS) -> List[str]:
    """Sentence-aware chunking (., !, ?, danda, newlines); never splits inside a word."""
    text = re.sub(r"[ \t]+", " ", text.strip())
    pieces = [p.strip() for p in re.split(r"(?<=[.!?।॥\n])\s+", text) if p.strip()]
    chunks, cur = [], ""
    for p in pieces:
        if len(p) > max_chars:  # very long sentence: split on commas, then words
            sub = [s.strip() for s in re.split(r"(?<=[,;:،])\s+", p) if s.strip()]
            expanded = []
            for s in sub:
                while len(s) > max_chars:
                    cut = s.rfind(" ", 0, max_chars)
                    cut = cut if cut > 0 else max_chars
                    expanded.append(s[:cut].strip())
                    s = s[cut:].strip()
                if s:
                    expanded.append(s)
        else:
            expanded = [p]
        for s in expanded:
            if cur and len(cur) + 1 + len(s) > max_chars:
                chunks.append(cur)
                cur = s
            else:
                cur = f"{cur} {s}".strip()
    if cur:
        chunks.append(cur)
    return chunks


# Pace calibration. OmniVoice infers speaking rate from (reference text length / reference duration).
# If Whisper's transcript of the reference is inflated or garbled, every output is rushed and the
# first words get swallowed. Measured on this project: a 21 chars/s implied rate produced 19.7 chars/s
# speech (natural: ~15) and Telugu CER 0.17-0.36; speed 0.8 restored 15.3 chars/s and CER 0.06.
NATURAL_CHARS_PER_S = 15.5
OUTPUT_RATE_FACTOR = 0.94  # measured output rate / implied reference rate at speed 1.0


def default_speed(meta: dict) -> float:
    text, secs = meta.get("reference_text") or "", float(meta.get("reference_seconds") or 0)
    if not text or secs <= 0:
        return 1.0
    implied = len(text) / secs
    expected_output = implied * OUTPUT_RATE_FACTOR
    if expected_output <= NATURAL_CHARS_PER_S * 1.1:
        return 1.0
    return round(max(0.75, min(1.0, NATURAL_CHARS_PER_S / expected_output)), 3)


def load_meta(voice_id: str) -> dict:
    _, _, meta_path = _paths(voice_id)
    if os.path.exists(meta_path):
        with open(meta_path, encoding="utf-8") as f:
            return json.load(f)
    return {}


def load_prompt(voice_id: str):
    from omnivoice.models.omnivoice import VoiceClonePrompt
    if voice_id in _prompt_cache:
        return _prompt_cache[voice_id]
    pt, ref_wav_path, _ = _paths(voice_id)
    if not os.path.exists(pt):
        raise HTTPException(404, f"Cloned voice '{voice_id}' not found on the voice engine.")
    repair_voice_if_needed(voice_id)
    prompt = VoiceClonePrompt.load(pt)
    _prompt_cache[voice_id] = prompt
    return prompt


def _ensure_asr(model):
    if model._asr_pipe is None:
        model.load_asr_model(model_name=ASR_MODEL, device="cpu" if str(model.device) == "cpu" else None)
    return model._asr_pipe


def _to16k(wav: np.ndarray, sr: int) -> np.ndarray:
    if sr == 16000:
        return wav
    import torchaudio
    return torchaudio.functional.resample(torch.from_numpy(wav), sr, 16000).numpy()


def reliable_ref_text(model, ref: np.ndarray, sr: int):
    """Robust Whisper transcription of a reference clip -> (text, valid, reason)."""
    import robust_asr
    return robust_asr.transcribe(_ensure_asr(model), _to16k(ref, sr), 16000)


# Self-test sentences: every new/rebuilt voice must speak one of these intelligibly before it is accepted.
SELF_TEST = {
    "en": "This is a short test of my cloned voice.",
    "te": "ఇది నా క్లోన్ చేయబడిన స్వరం యొక్క చిన్న పరీక్ష.",
    "hi": "यह मेरी क्लोन की गई आवाज़ का एक छोटा परीक्षण है।",
    "ta": "இது என் குளோன் செய்யப்பட்ட குரலின் ஒரு சிறிய சோதனை.",
}
SELF_TEST_MAX_CER = {"en": 0.25}
SELF_TEST_MAX_CER_DEFAULT = 0.4  # Whisper is less accurate on Indic scripts
LANGUAGE_TEST_MAX_CER = 0.4      # per-language usability test (all languages)


def _cer(ref: str, hyp: str) -> float:
    import difflib
    norm = lambda s: re.sub(r"[\W_]+", "", (s or "").lower())
    r, h = norm(ref), norm(hyp)
    if not r:
        return 0.0
    sm = difflib.SequenceMatcher(None, r, h, autojunk=False)
    return sum(max(i2 - i1, j2 - j1) for op, i1, i2, j1, j2 in sm.get_opcodes() if op != "equal") / len(r)


def isolate_voice(src: str, sr: int, tag: str):
    """
    If the recording has music/effects under the speech (e.g. a movie clip), clone from the isolated
    vocals (Demucs) instead. Returns (waveform, isolated: bool, background_minus_vocals_db).
    """
    import separate as sep
    tmp_bg = os.path.join(PROMPT_DIR, f"tmp_{tag}_bg.wav")
    tmp_vo = os.path.join(PROMPT_DIR, f"tmp_{tag}_vo.wav")
    try:
        sep.separate(src, tmp_bg, tmp_vo)
        vo, bg = _load_mono(tmp_vo, sr), _load_mono(tmp_bg, sr)
        rms = lambda w: float(np.sqrt(np.mean(w ** 2)) + 1e-9)
        ratio_db = 20 * np.log10(rms(bg) / rms(vo))
        if ratio_db > -20.0:  # background within 20 dB of the voice -> it audibly colours the reference
            return vo, True, round(ratio_db, 1)
        return _load_mono(src, sr), False, round(ratio_db, 1)
    except Exception as e:
        log.warning("voice isolation skipped: %s", e)
        return _load_mono(src, sr), False, None
    finally:
        for p in (tmp_bg, tmp_vo):
            if os.path.exists(p):
                os.remove(p)


def build_voice(voice_id: str, src: str, name: Optional[str] = None, reference_seconds: Optional[float] = None,
                reference_text: Optional[str] = None) -> dict:
    """
    Builds a voice that is PROVEN to work:
      1. isolate the voice from music/effects when present (Demucs)
      2. pick a clean reference window, detect its language (Whisper LID)
      3. transcribe it robustly in that language (or use the user's transcript) and validate
      4. build the OmniVoice prompt and SELF-TEST it: generate a sentence and check it is intelligible
      5. if any step fails, try the next-best window; never save a voice that fails the self-test
    Caller must hold _lock.
    """
    import robust_asr
    model = get_model()
    sr = model.sampling_rate
    pt, ref_wav_path, meta_path = _paths(voice_id)
    full = _load_mono(src, sr)
    wav, isolated, bg_db = isolate_voice(src, sr, voice_id[-12:])
    asr = _ensure_asr(model)
    bounds = (dict(min_s=max(4.0, reference_seconds - 4.0), target_s=reference_seconds,
                   max_s=min(20.0, reference_seconds + 2.0)) if reference_seconds else {})

    search, tried = wav.copy(), []
    for attempt in range(3):
        ref, span = select_reference_span(search, sr, **bounds)
        ref = ref.copy()  # select_reference returns a VIEW of `search`; masking below must not silence it
        if len(ref) / sr < 2.5:
            break
        a, b = int(span[0] * sr), int(span[1] * sr)
        search[a:b] = 0.0  # next attempt looks elsewhere
        r16 = _to16k(ref, sr)
        lang, prob, _ = robust_asr.detect_language(asr, r16)
        if reference_text:
            text, ok, why = reference_text.strip(), True, "user supplied transcript"
        else:
            text, ok, why = robust_asr.transcribe(asr, r16, 16000, language=lang)
        if not ok:
            tried.append(f"{span[0]:.0f}-{span[1]:.0f}s [{lang} {prob:.0%}]: {why}")
            log.warning("voice %s window %s rejected: %s", voice_id, span, tried[-1])
            continue
        prompt = model.create_voice_clone_prompt((torch.from_numpy(ref), sr), ref_text=text)

        # Self-test in the recording's language (falls back to English)
        test_lang = lang if lang in SELF_TEST else "en"
        test_text = SELF_TEST[test_lang]
        audio = np.asarray(model.generate(text=test_text, language=test_lang, voice_clone_prompt=prompt,
                                          num_step=12, denoise=DEFAULT_DENOISE)[0], dtype=np.float32)
        heard = asr({"raw": _to16k(audio, sr), "sampling_rate": 16000},
                    generate_kwargs={"language": test_lang, "task": "transcribe"})["text"].strip()
        cer = _cer(test_text, heard)
        limit = SELF_TEST_MAX_CER.get(test_lang, SELF_TEST_MAX_CER_DEFAULT)
        if cer > limit:
            tried.append(f"{span[0]:.0f}-{span[1]:.0f}s [{lang} {prob:.0%}]: self-test unintelligible "
                         f"({cer:.0%} errors, heard \"{heard[:60]}\")")
            log.warning("voice %s window %s rejected: %s", voice_id, span, tried[-1])
            if reference_text:
                break
            continue

        sf.write(ref_wav_path, ref, sr)
        prompt.save(pt)
        _prompt_cache[voice_id] = prompt
        meta = {
            "voice_id": voice_id, "name": name, "source_audio_path": src,
            "source_seconds": round(len(full) / sr, 2), "reference_seconds": round(len(ref) / sr, 2),
            "reference_text": prompt.ref_text, "model": MODEL_ID, "created": time.time(),
            "reference_start": round(span[0], 2), "reference_end": round(span[1], 2),
            "language": lang, "language_confidence": round(prob, 2),
            "voice_isolated": isolated, "background_vs_voice_db": bg_db,
            "self_test": {"passed": True, "language": test_lang, "text": test_text, "heard": heard,
                          "character_error_rate": round(cer, 3)},
            "attempts": tried,
        }
        meta["default_speed"] = default_speed(meta)
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
        log.info("built voice %s: lang=%s(%.0f%%) isolated=%s ref=%.1fs self-test CER=%.2f", voice_id, lang,
                 prob * 100, isolated, len(ref) / sr, cer)
        return meta

    raise HTTPException(422, "This recording could not produce a reliable voice clone - " + "; ".join(tried or ["no usable speech found"]) +
                        ". Use 30 s - 2 min of one person speaking clearly, without background music; "
                        "or provide the exact transcript of what is said.")


def repair_voice_if_needed(voice_id: str) -> None:
    """
    Voices built before the self-test existed (or with an invalid transcript) are rebuilt from their
    original recording with build_voice(). A voice that still cannot pass is refused with a clear 409,
    never used to produce gibberish.
    """
    meta = load_meta(voice_id)
    st = (meta or {}).get("self_test") or {}
    if not meta or st.get("passed"):
        return
    if st.get("passed") is False:
        # Already proven unreliable: fail fast instead of re-running a long rebuild on every request.
        raise HTTPException(409, f"This actor voice failed the automatic quality self-test: {st.get('reason')}")
    src = meta.get("source_audio_path")
    _, ref_wav_path, _ = _paths(voice_id)
    if not src or not os.path.exists(src):
        src = ref_wav_path if os.path.exists(ref_wav_path) else None
    if not src:
        raise HTTPException(409, "This voice must be re-cloned: its original recording is missing.")
    log.warning("rebuilding voice %s with isolation + language detection + self-test", voice_id)
    with _lock:
        try:
            build_voice(voice_id, src, meta.get("name"))
        except HTTPException as e:
            _record_self_test_failure(voice_id, str(e.detail))
            raise HTTPException(409, f"This actor voice failed the automatic quality self-test: {e.detail}")


LANG_NAMES = {"en": "English", "te": "Telugu", "hi": "Hindi", "ta": "Tamil", "kn": "Kannada", "ml": "Malayalam",
              "mr": "Marathi", "bn": "Bengali"}


def ensure_language_ok(voice_id: str, language: Optional[str]) -> None:
    """
    Per-language capability test, run once per (voice, language) and cached in the voice's meta.
    A voice can be fine in one language and unintelligible in another (measured: MEGA passes English
    but produces nonsense in Telugu). Fail fast with a clear message instead of after several takes.
    """
    lang = (language or "").lower()
    if lang not in SELF_TEST:
        return
    meta = load_meta(voice_id)
    if not meta:
        return
    tests = meta.get("language_tests") or {}
    if lang not in tests:
        model = get_model()
        prompt = load_prompt(voice_id)
        text = SELF_TEST[lang]
        # Must not be stricter than the export check (45% CER) - otherwise a voice whose narrations pass
        # verification would be blocked here (measured: MEGA English 29% here, 30% on a passing export).
        limit = LANGUAGE_TEST_MAX_CER
        best = None
        with _lock:
            asr = _ensure_asr(model)
            # Best of 2 samples at the normal generation quality: generation is random, so a single
            # unlucky sample must not condemn a voice. Anti-loop decoding so a Whisper repetition loop
            # isn't mistaken for the voice's fault.
            for _ in range(2):
                audio = np.asarray(model.generate(text=text, language=lang, voice_clone_prompt=prompt,
                                                  num_step=DEFAULT_STEPS, denoise=DEFAULT_DENOISE)[0], dtype=np.float32)
                heard = asr({"raw": _to16k(audio, model.sampling_rate), "sampling_rate": 16000},
                            generate_kwargs={"language": lang, "task": "transcribe",
                                             "temperature": (0.0, 0.2, 0.4), "compression_ratio_threshold": 1.35,
                                             "condition_on_prev_tokens": False})["text"].strip()
                cer = _cer(text, heard)
                if best is None or cer < best[0]:
                    best = (cer, heard)
                if cer <= limit:
                    break
        cer, heard = best
        tests[lang] = {"passed": cer <= limit, "character_error_rate": round(cer, 3), "heard": heard[:120],
                       "samples": 2 if cer > limit else None, "at": time.time()}
        meta = load_meta(voice_id)
        meta["language_tests"] = tests
        _, _, meta_path = _paths(voice_id)
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
        log.info("language test voice=%s lang=%s CER=%.2f passed=%s", voice_id, lang, cer, tests[lang]["passed"])
    t = tests[lang]
    if not t["passed"]:
        name = meta.get("name") or "This voice"
        raise HTTPException(409, f"{name} cannot speak {LANG_NAMES.get(lang, lang)} intelligibly (language test: "
                                 f"{round(t['character_error_rate'] * 100)}% errors). Choose an actor voice that works in "
                                 f"{LANG_NAMES.get(lang, lang)}, or re-create this voice from a clean recording - ideally of "
                                 f"the person speaking {LANG_NAMES.get(lang, lang)}.")


def _record_self_test_failure(voice_id: str, reason: str) -> None:
    meta = load_meta(voice_id)
    if not meta:
        return
    meta["self_test"] = {"passed": False, "reason": reason, "at": time.time()}
    _, _, meta_path = _paths(voice_id)
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    log.error("voice %s FAILED self-test: %s", voice_id, reason)


# --------------------------------------------------------------------------- API
class CloneRequest(BaseModel):
    voice_id: str
    audio_path: str
    name: Optional[str] = None
    # Target reference length. Longer = closer match to the speaker but slower generation.
    reference_seconds: Optional[float] = Field(None, ge=4.0, le=20.0)
    # Optional: exactly what the speaker says in the recording (skips speech recognition).
    reference_text: Optional[str] = Field(None, max_length=2000)


class SynthesizeRequest(BaseModel):
    voice_id: str
    text: str = Field(..., min_length=1, max_length=50000)
    language: Optional[str] = None
    speed: Optional[float] = Field(None, ge=0.5, le=2.0)
    num_step: Optional[int] = Field(None, ge=4, le=64)
    denoise: Optional[bool] = None            # None = engine default
    guidance_scale: Optional[float] = Field(None, ge=0.0, le=6.0)


class EvaluateRequest(BaseModel):
    source_audio_path: str          # the user's original enrollment recording
    generated_audio_path: str       # cloned-voice speech of `text`
    text: str
    language: Optional[str] = None
    voice_id: Optional[str] = None  # OmniVoice voice: lets us exclude its reference window
    report_id: str = Field(..., pattern=r"^[0-9a-f]{8,32}$")


@app.post("/evaluate")
def evaluate_voice(req: EvaluateRequest):
    """Measures how closely generated speech matches the original speaker (see voice_eval.py)."""
    import voice_eval as ev
    src = _inside_storage(req.source_audio_path)
    gen = _inside_storage(req.generated_audio_path)
    meta = load_meta(req.voice_id) if req.voice_id and VOICE_ID_RE.match(req.voice_id) else {}
    span = ((meta["reference_start"], meta["reference_end"])
            if "reference_start" in meta and "reference_end" in meta else None)

    t = time.time()
    with _lock:
        source = ev.load16k(src)
        generated = ev.load16k(gen)
        pick = lambda w: select_reference(w, ev.SR, min_s=5.0, target_s=10.0, max_s=14.0)
        heldout, independent = ev.held_out_segment(source, span, pick)
        if req.voice_id and span is None:
            # Voice cloned before reference positions were recorded: the held-out window may overlap
            # the reference, so the comparison could be optimistic. Say so instead of hiding it.
            independent = False
        reference = source[int(span[0] * ev.SR):int(span[1] * ev.SR)] if span else None

        model = get_model()
        if model._asr_pipe is None:
            model.load_asr_model(model_name=ASR_MODEL, device="cpu" if str(model.device) == "cpu" else None)
        kw = {"generate_kwargs": {"language": req.language, "task": "transcribe"}} if req.language else {}
        transcript = model._asr_pipe({"raw": generated, "sampling_rate": ev.SR}, **kw)["text"].strip()
        report = ev.evaluate(generated, heldout, reference, req.text, transcript, independent)

    original_clip = os.path.join(PROMPT_DIR, f"eval_{req.report_id}_original.wav")
    sf.write(original_clip, heldout, ev.SR)
    report.update({
        "original_clip_path": original_clip, "generated_audio_path": gen, "text": req.text,
        "language": req.language, "reference_span": span, "seconds": round(time.time() - t, 1),
        "method": "WavLM speaker verification + pYIN pitch + LTAS timbre + syllable rate + Whisper CER",
    })
    log.info("evaluate report=%s overall=%s sim=%s in %.1fs", req.report_id, report["overall"],
             report["checks"]["speaker_similarity"]["value"], report["seconds"])
    return report


class TranscribeRequest(BaseModel):
    audio_path: str
    language: Optional[str] = None


@app.post("/transcribe")
def transcribe_audio(req: TranscribeRequest):
    """Robust Whisper transcription (used to verify generated narration contains the script)."""
    import robust_asr
    src = _inside_storage(req.audio_path)
    model = get_model()
    wav = _load_mono(src, 16000)
    with _lock:
        asr = _ensure_asr(model)
        kw = {"task": "transcribe", "temperature": (0.0, 0.2, 0.4), "compression_ratio_threshold": 1.35,
              "condition_on_prev_tokens": False}
        if req.language:
            kw["language"] = req.language
        try:
            text = asr({"raw": wav, "sampling_rate": 16000}, generate_kwargs=kw,
                       return_timestamps=len(wav) / 16000 > 28)["text"].strip()
        except Exception:
            text = ""
        if not text:
            # With strict anti-loop thresholds Whisper can give up and return nothing, which would be
            # misread as "the narration says nothing" (100% errors). Fall back to the other strategies.
            text = robust_asr.transcribe(asr, wav, 16000, req.language)[0]
    return {"text": text, "seconds": round(len(wav) / 16000, 2)}


class SeparateRequest(BaseModel):
    audio_path: str
    out_prefix: str = Field(..., pattern=r"^[0-9a-zA-Z_]{4,64}$")


@app.post("/separate")
def separate_audio(req: SeparateRequest):
    """Splits audio into background (music/effects, no speech) and vocals with Demucs."""
    import separate as sep
    src = _inside_storage(req.audio_path)
    out_dir = os.path.dirname(src)
    bg = os.path.join(out_dir, f"{req.out_prefix}_background.wav")
    vo = os.path.join(out_dir, f"{req.out_prefix}_vocals.wav")
    with _lock:
        secs, comp = sep.separate(src, bg, vo)
    log.info("separated %s: %.1fs audio in %.1fs", os.path.basename(src), secs, comp)
    return {"background_path": bg, "vocals_path": vo, "seconds": round(secs, 2), "compute_seconds": round(comp, 1)}


@app.get("/health")
def health():
    m = _model
    return {
        "status": "ok" if m is not None else "loading",
        "engine": "omnivoice",
        "model": MODEL_ID,
        "device": str(m.device) if m is not None else None,
        "num_step": DEFAULT_STEPS,
        "voices": len([f for f in os.listdir(PROMPT_DIR) if f.endswith(".pt")]),
    }


@app.post("/voices")
def clone_voice(req: CloneRequest):
    _paths(req.voice_id)  # validates the id
    src = _inside_storage(req.audio_path)
    t = time.time()
    with _lock:
        meta = build_voice(req.voice_id, src, req.name, req.reference_seconds, req.reference_text)
    log.info("cloned %s in %.1fs", req.voice_id, time.time() - t)
    return meta


@app.get("/voices/{voice_id}")
def get_voice(voice_id: str):
    pt, _, meta_path = _paths(voice_id)
    if not os.path.exists(pt):
        raise HTTPException(404, f"Cloned voice '{voice_id}' not found on the voice engine.")
    meta = {}
    if os.path.exists(meta_path):
        with open(meta_path, encoding="utf-8") as f:
            meta = json.load(f)
    return {"voice_id": voice_id, "category": "cloned", **meta, "default_speed": default_speed(meta)}


@app.delete("/voices/{voice_id}")
def delete_voice(voice_id: str):
    for p in _paths(voice_id):
        if os.path.exists(p):
            os.remove(p)
    _prompt_cache.pop(voice_id, None)
    return {"deleted": voice_id}


@app.post("/synthesize")
def synthesize(req: SynthesizeRequest):
    model = get_model()
    prompt = load_prompt(req.voice_id)
    ensure_language_ok(req.voice_id, req.language)
    # Per-voice pace calibration x the user's own speed choice (computed on the fly, so voices
    # cloned before calibration existed benefit too).
    speed = round(default_speed(load_meta(req.voice_id)) * (req.speed or 1.0), 3)
    steps = req.num_step or DEFAULT_STEPS
    chunks = split_text(req.text)
    sr = model.sampling_rate
    gap = np.zeros(int(GAP_SECONDS * sr), dtype=np.float32)
    t = time.time()
    parts: List[np.ndarray] = []
    with _lock:
        for i, chunk in enumerate(chunks):
            extra = {"denoise": DEFAULT_DENOISE if req.denoise is None else req.denoise}
            if req.guidance_scale is not None:
                extra["guidance_scale"] = req.guidance_scale
            audio = model.generate(
                text=chunk, language=req.language, voice_clone_prompt=prompt,
                speed=None if speed == 1.0 else speed, num_step=steps, **extra,
            )[0]
            parts.append(np.asarray(audio, dtype=np.float32))
            if i + 1 < len(chunks):
                parts.append(gap)
    out = np.concatenate(parts) if parts else np.zeros(1, dtype=np.float32)
    dur = len(out) / sr
    # Guard: real speech never exceeds ~30 chars/s. Shorter output means the text was crushed or dropped.
    min_plausible = len(req.text.strip()) / 30.0 * speed
    if dur < min_plausible:
        log.error("synth voice=%s produced %.1fs for %d chars (min plausible %.1fs) - rejecting",
                  req.voice_id, dur, len(req.text), min_plausible)
        raise HTTPException(500, f"Speech generation was incomplete ({dur:.1f}s of audio for {len(req.text)} characters). "
                                 f"The voice may need re-cloning from a clearer recording.")
    log.info("synth voice=%s lang=%s chars=%d chunks=%d steps=%d speed=%.2f audio=%.1fs compute=%.1fs",
             req.voice_id, req.language, len(req.text), len(chunks), steps, speed, dur, time.time() - t)
    buf = io.BytesIO()
    sf.write(buf, out, sr, format="WAV", subtype="PCM_16")
    return Response(content=buf.getvalue(), media_type="audio/wav", headers={
        "X-Chunks": str(len(chunks)), "X-Num-Step": str(steps), "X-Audio-Seconds": f"{dur:.2f}",
        "X-Speed": f"{speed:.3f}",
    })


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("VOICE_ENGINE_PORT", "8100")))
