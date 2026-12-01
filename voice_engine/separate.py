"""
Speech / background separation with Demucs (htdemucs, MIT licence).

Used so a video's background music and effects can be kept under the cloned narration WITHOUT the
original dialogue: background = drums + bass + other stems (everything except vocals).
"""
import os
import subprocess
import time
from typing import Tuple

import numpy as np
import torch

_model = None
MODEL_NAME = os.environ.get("DEMUCS_MODEL", "htdemucs")


def _get():
    global _model
    if _model is None:
        from demucs.pretrained import get_model
        _model = get_model(MODEL_NAME).eval()
    return _model


def _load(path: str, sr: int) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "quiet", "-i", path, "-ac", "2", "-ar", str(sr), "-f", "f32le", "-"],
                         capture_output=True).stdout
    if not raw:
        raise ValueError("Could not decode audio for separation.")
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).T.copy()


@torch.no_grad()
def separate(audio_path: str, background_out: str, vocals_out: str) -> Tuple[float, float]:
    """Writes background (no speech) and vocals WAVs. Returns (seconds_of_audio, compute_seconds)."""
    from demucs.apply import apply_model
    import soundfile as sf
    model = _get()
    sr = model.samplerate
    wav = torch.from_numpy(_load(audio_path, sr))
    ref = wav.mean(0)
    mean, std = ref.mean(), ref.std() + 1e-8
    t = time.time()
    sources = apply_model(model, ((wav - mean) / std)[None], device="cpu", shifts=0, split=True,
                          overlap=0.1, progress=False)[0]
    sources = sources * std + mean
    names = model.sources  # e.g. ['drums', 'bass', 'other', 'vocals']
    vocals = sources[names.index("vocals")]
    background = sum(sources[i] for i, n in enumerate(names) if n != "vocals")
    sf.write(background_out, background.T.numpy(), sr)
    sf.write(vocals_out, vocals.T.numpy(), sr)
    return wav.shape[-1] / sr, time.time() - t
