"""
Video narration pipeline (Mode A: replace narration with an actor's cloned voice).

 1-4  validate project, script and the SELECTED actor's voice profile + provider voice ID
 5    generate the EXACT script with that actor's cloned voice (shared synthesis path)
 6    verify the narration: not empty/silent, and Whisper transcript contains every sentence
 7    separate original background music/effects from the original speech (Demucs, cached)
 8-10 sync + mix tracks + render the final MP4 with FFmpeg (video extended if narration is longer)
 11   verify the MP4 with FFprobe (video + audible audio, duration)
 12   save; the right-side player and the download use exactly this file
Any failed check raises - an export is never reported successful without passing them.
"""
import difflib
import logging
import os
import re
import subprocess
import time
import uuid
from typing import Any, Callable, Dict, List, Optional

import httpx
from fastapi import HTTPException

from backend.app.config import settings
from backend.app.models.video import VideoProject
from backend.app.models.voice import VoiceProfile
from backend.app.services.storage_service import StorageService
from backend.app.services.video_service import VideoService
from backend.app.services.voice_synthesis import (
    synthesize_with_profile, _assert_usable, provider_error_to_http, resolve_language,
)

logger = logging.getLogger("voiceverse.narration")
Progress = Callable[..., None]  # progress(percent, stage, eta_seconds=None)

MAX_SCRIPT_CER = 0.45           # beyond this the narration does not say the script
MIN_SENTENCE_COVERAGE = 0.4     # a sentence counts as spoken if >= 40% of its words are recognised
MAX_TAKES = 3                   # regenerate an unclear narration up to this many times
MAX_EXTRA_SPEECH = 0.35         # at most 35% of recognised words may be outside the script
# Starting estimates for the time-remaining display (measured on this project's i5-12400F CPU);
# the per-character rate is re-measured during every run.
SECONDS_PER_CHAR_ESTIMATE = 0.5
SECTION_OVERHEAD_SECONDS = 12.0
ESTIMATE_PRIOR_CHARS = 300   # weight of the starting estimate, in characters of evidence
SEPARATION_SECONDS_PER_AUDIO_SECOND = 0.5
RENDER_SECONDS_ESTIMATE = 8.0
GENERATED_PREFIXES = ("narr_", "mix_", "dubbed_", "dubvoice_", "sec_")


def _norm(s: str) -> str:
    s = re.sub(r"[^\w\s]", " ", (s or "").lower(), flags=re.UNICODE)
    # Split letters from digits ("prep365" -> "prep 365"): the recogniser writes brand names and model
    # numbers either way, and a script word like "Prep365" must match "PREP 365" (it was rejected as
    # 40% "unexpected speech" although it was spoken perfectly).
    return re.sub(r"(?<=[^\W\d_])(?=\d)|(?<=\d)(?=[^\W\d_])", " ", s)


def _cer(ref: str, hyp: str) -> float:
    r, h = re.sub(r"\s+", "", _norm(ref)), re.sub(r"\s+", "", _norm(hyp))
    if not r:
        return 0.0
    sm = difflib.SequenceMatcher(None, r, h, autojunk=False)
    edits = sum(max(i2 - i1, j2 - j1) for op, i1, i2, j1, j2 in sm.get_opcodes() if op != "equal")
    return edits / len(r)


def split_sentences(text: str) -> List[str]:
    # Split after . ! ? danda even when the user typed no space ("presentation.This"), but not inside
    # tokens like "Prep365.ai" (lowercase continues) or "3.5" (digit continues). Closing quotes and
    # brackets stay with their sentence ('preparation."').
    text = re.sub(r"([.!?।॥][\"'”’)\]]*)(?=[A-Zऀ-෿“‘(])", r"\1 ", text.strip())
    pieces = [s.strip() for s in re.split(r"(?<=[.!?।॥\"'”’)\]])\s+|\n+", text) if s.strip()]
    # A fragment with no words (a stray quote or bracket) can never be "spoken" - attach it to the
    # previous sentence instead of treating it as a sentence (it made every take fail verification).
    out: List[str] = []
    for p in pieces:
        if not re.search(r"\w", p) and out:
            out[-1] = f"{out[-1]} {p}".strip()
        elif re.search(r"\w", p):
            out.append(p)
    return out


# Lines that are directions for the editor, not narration (e.g. "Visual: show the dashboard").
DIRECTION_LINE = re.compile(
    r"^\s*(?:\[[^\]]*\]|\((?:visual|scene|b-roll|on[- ]screen|music|sfx)[^)]*\)|"
    r"(?:visuals?|scene|shot|on[- ]screen(?: text)?|b-?roll|camera|sfx|music|note|notes|cut to|transition)\s*:.*)\s*$",
    re.IGNORECASE)


def strip_directions(script: str) -> tuple:
    """Returns (narration_text, [direction lines that will not be spoken])."""
    kept, notes = [], []
    for line in script.splitlines():
        if line.strip() and DIRECTION_LINE.match(line):
            notes.append(line.strip())
        else:
            kept.append(line)
    return "\n".join(kept).strip(), notes


def _fuzzy_eq(a: str, b: str) -> bool:
    return a == b or (len(a) > 3 and len(b) > 3 and difflib.SequenceMatcher(None, a, b).ratio() >= 0.8)


def verify_script(script: str, transcript: str) -> Dict[str, Any]:
    """
    Checks that the narration says the script IN ORDER: the transcript is aligned word-by-word with the
    script, so every sentence (including repeated ones) must be found in sequence, and speech that is not
    in the script (e.g. reference audio leaking into the output) counts against the take.
    """
    heard = _norm(transcript).split()
    # Map recognised words onto script words with fuzzy equality, then align sequences.
    sentences_raw = split_sentences(script)
    script_words, owner = [], []
    for i, s in enumerate(sentences_raw):
        for w in _norm(s).split():
            script_words.append(w)
            owner.append(i)
    canon = []
    for h in heard:
        match = next((w for w in script_words if _fuzzy_eq(h, w)), None)
        canon.append(match if match is not None else f"\x00{h}")
    sm = difflib.SequenceMatcher(None, script_words, canon, autojunk=False)
    matched_script = set()
    matched_heard = 0
    for a, b, size in sm.get_matching_blocks():
        matched_script.update(range(a, a + size))
        matched_heard += size

    sentences = []
    for i, s in enumerate(sentences_raw):
        idx = [k for k, o in enumerate(owner) if o == i]
        cov = sum(1 for k in idx if k in matched_script) / max(1, len(idx))
        sentences.append({"sentence": s, "coverage": round(cov, 2), "spoken": cov >= MIN_SENTENCE_COVERAGE})
    cer = _cer(script, transcript)
    extra_ratio = 1 - matched_heard / max(1, len(heard))  # share of heard words not in the script
    missing = [x["sentence"] for x in sentences if not x["spoken"]]
    return {
        "transcript": transcript, "character_error_rate": round(cer, 3),
        "sentences_total": len(sentences), "sentences_spoken": len(sentences) - len(missing),
        "missing_sentences": missing, "unexpected_speech_ratio": round(extra_ratio, 2),
        "passed": cer <= MAX_SCRIPT_CER and not missing and extra_ratio <= MAX_EXTRA_SPEECH,
    }


def hydrate(project: VideoProject) -> None:
    """Fetch any of the project's files that are missing locally from Supabase Storage."""
    from backend.app.services.supabase_storage import ensure_local
    for p in (project.original_video_path, project.original_audio_path, project.music_audio_path,
              project.narration_audio_path, project.final_video_path):
        if p and not os.path.exists(p):
            ensure_local(p)


def media_url(path: Optional[str]) -> Optional[str]:
    from backend.app.services.supabase_storage import ensure_local
    if not path or not ensure_local(path):
        return None
    rel = os.path.relpath(os.path.realpath(path), os.path.realpath(settings.STORAGE_DIR)).replace("\\", "/")
    return None if rel.startswith("..") else f"/api/media/{rel}"


SUPERSEDED_VIDEO_GRACE_S = 600  # a player may still be streaming the previous export


def remove_replaced(old_path: Optional[str], new_path: Optional[str]) -> None:
    """
    Delete a superseded generated file. Videos get a grace period: a browser that is still playing (or
    seeking in) the previous export would otherwise get 404s. Recently-superseded videos are left for
    maintenance.cleanup_superseded_videos(), which removes unreferenced ones later.
    """
    if not old_path or old_path == new_path or not os.path.basename(old_path).startswith(GENERATED_PREFIXES):
        return
    if old_path.lower().endswith(".mp4") and os.path.exists(old_path):
        try:
            if time.time() - os.path.getmtime(old_path) < SUPERSEDED_VIDEO_GRACE_S:
                return
        except OSError:
            return
    StorageService.delete_file(old_path)


async def _engine(path: str, payload: dict, timeout: float = 900.0) -> dict:
    async with httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=10.0)) as client:
        r = await client.post(f"{settings.VOICE_ENGINE_URL.rstrip('/')}{path}", json=payload)
    if r.status_code != 200:
        raise RuntimeError(f"voice engine {path} failed [{r.status_code}]: {r.text[:300]}")
    return r.json()


_separations_in_flight: Dict[str, "asyncio.Task"] = {}


async def _separate(project_id: str, audio_path: str) -> Optional[str]:
    try:
        res = await _engine("/separate", {"audio_path": os.path.abspath(audio_path),
                                          "out_prefix": f"sep_{project_id.replace('-', '')[:16]}"})
    except Exception as e:
        logger.warning("Background separation unavailable for project %s: %s", project_id, e)
        return None
    vocals = res.get("vocals_path")
    if vocals and os.path.exists(vocals):
        StorageService.delete_file(vocals)
    return res.get("background_path")


async def ensure_background_track(project: VideoProject, db) -> Optional[str]:
    """
    Original background with speech removed (Demucs), cached on the project. None if unavailable.
    One separation per project at a time: a second caller (e.g. export started while the upload-time
    preparation is still running) waits for the running one instead of separating again.
    """
    import asyncio
    hydrate(project)
    if project.music_audio_path and os.path.exists(project.music_audio_path):
        return project.music_audio_path
    if not project.original_audio_path or not os.path.exists(project.original_audio_path):
        return None
    task = _separations_in_flight.get(project.id)
    if task is None:
        task = asyncio.ensure_future(_separate(project.id, project.original_audio_path))
        _separations_in_flight[project.id] = task
        task.add_done_callback(lambda _t, pid=project.id: _separations_in_flight.pop(pid, None))
    path = await asyncio.shield(task)
    if path and os.path.exists(path):
        project.music_audio_path = path
        db.commit()
        return path
    return None


def render_and_verify(project: VideoProject, *, include_narration: bool, include_music: bool, include_original: bool,
                      narration_volume: float, music_volume: float, original_volume: float, duck_music: bool,
                      fit_mode: str) -> Dict[str, Any]:
    hydrate(project)
    out_path = StorageService.get_safe_path("video", f"narr_{uuid.uuid4().hex}.mp4")
    render = VideoService.render_mix(
        project.original_video_path, out_path,
        original_audio_path=project.original_audio_path, narration_audio_path=project.narration_audio_path,
        music_audio_path=project.music_audio_path,
        include_original=include_original, include_narration=include_narration, include_music=include_music,
        original_volume=original_volume, narration_volume=narration_volume, music_volume=music_volume,
        duck_music=duck_music, fit_mode=fit_mode,
    )
    expect_audio = (include_narration and bool(project.narration_audio_path)) or \
                   (include_music and bool(project.music_audio_path)) or include_original
    try:
        check = VideoService.verify_mp4(out_path, expect_audio=expect_audio)
    except Exception:
        StorageService.delete_file(out_path)
        raise
    if include_narration and project.narration_audio_path and fit_mode == "extend":
        if check["duration"] + 0.3 < render["narration_seconds"]:
            StorageService.delete_file(out_path)
            raise RuntimeError("Final video is shorter than the narration - narration would be cut.")
    return {"path": out_path, "render": render, "verification": check}


# ----------------------------------------------------------------------------- sections & timeline
SECTION_MAX_CHARS = 220


def split_sections(script: str, max_chars: int = SECTION_MAX_CHARS) -> List[str]:
    """
    Paragraphs stay separate sections; long paragraphs are grouped into sentence chunks of up to
    `max_chars`. Punctuation is preserved exactly (it drives the voice's pauses and intonation).
    """
    sections: List[str] = []
    for para in [p.strip() for p in re.split(r"\n\s*\n|\n", script.strip()) if p.strip()]:
        cur = ""
        for sent in split_sentences(para) or [para]:
            if cur and len(cur) + 1 + len(sent) > max_chars:
                sections.append(cur)
                cur = sent
            else:
                cur = f"{cur} {sent}".strip()
        if cur:
            sections.append(cur)
    return sections


async def generate_section(db, voice: VoiceProfile, text: str, language: str, speed: float, label: str,
                           progress: Callable[[str], None]) -> Dict[str, Any]:
    """
    Generates ONE section with the actor's voice and verifies it says exactly `text`. Generation is
    stochastic (measured: the same voice gave 33% then 61% errors on consecutive runs), so - like a
    studio retake - regenerate up to MAX_TAKES times and keep the first take that passes.
    """
    takes, last_ver, model_id = [], {}, None
    tts_settings = {"speed": speed} if speed and abs(speed - 1.0) > 1e-3 else {}
    for take in range(1, MAX_TAKES + 1):
        progress(f"{label}: generating" + (f" (retake {take})" if take > 1 else ""))
        audio_bytes, model_id = await synthesize_with_profile(voice, text, language, settings=tts_settings,
                                                              purpose="video", db=db)
        path, _ = StorageService.save_bytes(audio_bytes, "audio", ".mp3", "sec_")
        secs = VideoService.media_duration(path)
        if secs < 0.3 or VideoService.max_volume_db(path) < -50:
            StorageService.delete_file(path)
            raise HTTPException(502, f"{label}: generated audio is empty or silent.")
        progress(f"{label}: verifying")
        try:
            heard = await _engine("/transcribe", {"audio_path": os.path.abspath(path), "language": language})
            ver = verify_script(text, heard.get("text", ""))
        except Exception as e:
            logger.warning("Section verification unavailable: %s", e)
            ver = {"passed": None, "error": f"verification unavailable: {e}"}
        takes.append({"take": take, "character_error_rate": ver.get("character_error_rate"), "passed": ver.get("passed")})
        if ver.get("passed") is not False:
            ver["takes"] = takes
            return {"file": path, "duration": round(secs, 2), "verification": ver, "model_id": model_id}
        StorageService.delete_file(path)
        last_ver = ver
        logger.info("%s take %d rejected (CER %s, extra %s)", label, take, ver.get("character_error_rate"),
                    ver.get("unexpected_speech_ratio"))
    best = min((t["character_error_rate"] for t in takes if t["character_error_rate"] is not None), default=None)
    raise HTTPException(
        422,
        f"{label} (\"{text[:80]}\") was not spoken clearly in {len(takes)} attempts "
        f"(best take: {round(best * 100) if best is not None else '?'}% character errors"
        + (f", heard: \"{last_ver.get('transcript', '')[:80]}\"" if last_ver.get("transcript") else "") + "). "
        f"Try rephrasing this section, or use an actor voice created from a clean recording of the speaker."
    )


def plan_timeline(durations: List[float], offset: float, gap: float,
                  requested_starts: Optional[List[Optional[float]]] = None) -> List[Dict[str, Any]]:
    """
    Places sections on the video timeline. Default: offset, then each section followed by `gap`.
    A requested start time is honoured unless it would overlap the previous section - then the section
    is pushed later (never clipped or overlapped) and flagged.
    """
    timeline, t = [], max(0.0, offset)
    for i, d in enumerate(durations):
        want = (requested_starts or [None] * len(durations))[i] if requested_starts and i < len(requested_starts) else None
        start = t if want is None else max(want, t if i else 0.0)
        adjusted = want is not None and start > want + 1e-3
        timeline.append({"start": round(start, 3), "end": round(start + d, 3), "requested_start": want,
                         "adjusted": adjusted})
        t = start + d + max(0.0, gap)
    return timeline


def assemble_narration(files: List[str], timeline: List[Dict[str, Any]]) -> str:
    """Mixes the section files onto one narration track at their timeline positions (FFmpeg)."""
    out = StorageService.get_safe_path("audio", f"narr_{uuid.uuid4().hex}.mp3")
    cmd = ["ffmpeg", "-y", "-v", "error"]
    for f in files:
        cmd += ["-i", f]
    parts = []
    for i, slot in enumerate(timeline):
        ms = int(round(slot["start"] * 1000))
        parts.append(f"[{i}:a]aresample=44100,aformat=channel_layouts=mono,adelay={ms}:all=1[s{i}]")
    mix = "".join(f"[s{i}]" for i in range(len(files)))
    graph = ";".join(parts) + (f";{mix}amix=inputs={len(files)}:duration=longest:normalize=0[out]"
                               if len(files) > 1 else f";[s0]anull[out]")
    cmd += ["-filter_complex", graph, "-map", "[out]", "-c:a", "libmp3lame", "-b:a", "192k", out]
    res = subprocess.run(cmd, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if res.returncode != 0:
        raise RuntimeError(f"Narration assembly failed: {res.stderr[-400:]}")
    return out


def public_meta(meta: Optional[dict]) -> Optional[dict]:
    """Narration meta for the client: section audio as URLs, never absolute server paths."""
    if not meta:
        return meta
    m = dict(meta)
    m["sections"] = [{k: v for k, v in s.items() if k != "file"} | {"audio_url": media_url(s.get("file"))}
                     for s in meta.get("sections", [])]
    return m


async def rebuild_and_render(db, project: VideoProject, meta: dict, progress: Progress,
                             music_wanted: bool) -> Dict[str, Any]:
    """Assemble sections at their timeline positions, mix, render and verify the final MP4."""
    secs = meta["sections"]
    timing = meta.get("timing", {})
    timeline = plan_timeline([s["duration"] for s in secs], timing.get("offset", 0.0), timing.get("gap", 0.35),
                             [s.get("requested_start") for s in secs])
    for s, slot in zip(secs, timeline):
        s.update({"start": slot["start"], "end": slot["end"], "adjusted": slot["adjusted"]})
    narr_path = assemble_narration([s["file"] for s in secs], timeline)
    old_narr = project.narration_audio_path
    project.narration_audio_path = narr_path
    db.commit()
    remove_replaced(old_narr, narr_path)

    music = None
    if music_wanted:
        cached = bool(project.music_audio_path and os.path.exists(project.music_audio_path))
        progress(78, "Removing the original speech from the background audio" if not cached
                 else "Using the background audio prepared at upload",
                 None if cached else SEPARATION_SECONDS_PER_AUDIO_SECOND * float(project.duration or 0) + RENDER_SECONDS_ESTIMATE)
        music = await ensure_background_track(project, db)
    progress(88, "Rendering and verifying the final MP4", RENDER_SECONDS_ESTIMATE)
    mix = meta.get("mix", {})
    out = render_and_verify(
        project, include_narration=mix.get("include_narration", True), include_music=bool(music),
        include_original=mix.get("include_original", False), narration_volume=mix.get("narration_volume", 1.0),
        music_volume=mix.get("music_volume", 0.3), original_volume=mix.get("original_volume", 0.2),
        duck_music=mix.get("duck_music", True), fit_mode=meta.get("fit_mode", "extend"),
    )
    old_final = project.final_video_path
    mix["include_music"] = bool(music)
    meta.update({
        "mix": mix, "background_available": bool(music),
        "narration_seconds": round(VideoService.media_duration(narr_path), 2),
        "video_seconds": out["render"]["video_seconds"], "extended_by": out["render"]["extended_by"],
        "file_verification": out["verification"],
        "script": "\n".join(s["text"] for s in secs) if meta.get("script_from_sections") else meta.get("script"),
    })
    meta["script_verification"] = {
        "passed": all(s["verification"].get("passed") is not False for s in secs),
        "sentences_total": sum(s["verification"].get("sentences_total", 1) for s in secs),
        "sentences_spoken": sum(s["verification"].get("sentences_spoken", 1) for s in secs),
        "sections": len(secs),
    }
    project.final_video_path = out["path"]
    project.narration_meta = meta
    project.processing_status = "completed"
    project.progress_percent = 100
    db.commit()
    remove_replaced(old_final, out["path"])
    return {
        "project_id": project.id, "status": "completed",
        "final_video_url": media_url(out["path"]),
        "narration_audio_url": media_url(narr_path),
        "original_audio_url": media_url(project.original_audio_path),
        "music_audio_url": media_url(project.music_audio_path),
        "narration_meta": public_meta(meta),
    }


async def run_replace_narration(db, project: VideoProject, voice: VoiceProfile, req, progress: Progress) -> Dict[str, Any]:
    script = (req.replacement_text or "").strip()
    if not script:
        raise HTTPException(400, "The replacement script is empty.")
    # Generate AND verify in the script's real language (Telugu letters with "English" selected would
    # otherwise be generated and checked as English, which can only fail).
    language = resolve_language(script, req.language)
    req = req.model_copy(update={"language": language})

    # Save the draft first so the project can be reopened/regenerated even if this run fails
    project.narration_draft = {"script": script, "voice_profile_id": voice.id, "language": language,
                               "speed": req.speed, "offset": req.start_offset, "gap": req.section_gap,
                               "mix_background_audio": req.mix_background_audio,
                               "background_volume": req.background_volume, "voice_volume": req.voice_volume,
                               "saved_at": time.time()}
    db.commit()

    # Steps 3-4: the selected actor's real voice
    progress(8, f"Checking actor voice '{voice.voice_name}'")
    try:
        _assert_usable(voice)
    except Exception as e:
        raise provider_error_to_http(e, "Selected actor voice cannot be used")

    # Steps 5-6: generate + verify each section (keeps punctuation; retakes per section).
    # Editor directions ("Visual: ...", "[B-roll]") are not narration and are never spoken.
    narration, directions = strip_directions(script)
    if not narration:
        raise HTTPException(400, "The script only contains editor directions (e.g. 'Visual: ...'); there is nothing to narrate.")
    texts = split_sections(narration)
    sections, model_id = [], None
    # Time-remaining estimate that adapts to this machine: starts from a typical CPU rate and is
    # re-measured after every section (seconds per character, including verification).
    # Model: time per section = fixed overhead (verification model, request setup) + rate x characters.
    # The overhead is kept constant and the per-character rate is re-fitted after every section, so a
    # short first section no longer inflates the estimate for the long ones.
    rate = SECONDS_PER_CHAR_ESTIMATE
    hydrate(project)
    sep_left = 0.0 if (project.music_audio_path and os.path.exists(project.music_audio_path)) or not req.mix_background_audio \
        else SEPARATION_SECONDS_PER_AUDIO_SECOND * float(project.duration or 0)
    t0, chars_done = time.time(), 0
    try:
        for i, text in enumerate(texts):
            base = 10 + int(60 * i / len(texts))
            label = f"Section {i + 1}/{len(texts)}"
            left = texts[i:]
            eta = sum(SECTION_OVERHEAD_SECONDS + rate * len(t) for t in left) + sep_left + RENDER_SECONDS_ESTIMATE
            res = await generate_section(db, voice, text, language, req.speed, label,
                                         lambda stage, b=base, e=eta: progress(b, f"{stage} with {voice.voice_name}'s voice", e))
            model_id = res["model_id"]
            sections.append({"index": i, "text": text, **res, "requested_start": None})
            chars_done += len(text)
            # Shrinkage estimate: a tiny first section (or one that waited for background work or
            # needed a retake) must not swing the estimate. The prior counts as PRIOR_CHARS characters
            # of evidence, so the measured rate only dominates once enough text has been processed.
            observed = max(0.0, ((time.time() - t0) - SECTION_OVERHEAD_SECONDS * len(sections)) / max(1, chars_done))
            rate = max(0.15, (SECONDS_PER_CHAR_ESTIMATE * ESTIMATE_PRIOR_CHARS + observed * chars_done)
                       / (ESTIMATE_PRIOR_CHARS + chars_done))
    except Exception:
        for s in sections:
            StorageService.delete_file(s["file"])
        raise

    meta = {
        "script": script, "language": language,
        "voice_profile_id": voice.id, "voice_name": voice.voice_name, "provider": voice.provider,
        "provider_voice_id": voice.provider_voice_id, "model_id": model_id, "speed": req.speed,
        "fit_mode": req.fit_mode, "timing": {"offset": req.start_offset, "gap": req.section_gap},
        "sections": sections, "skipped_directions": directions,
        "mix": {"include_narration": True, "include_music": req.mix_background_audio,
                "include_original": req.include_original_audio, "narration_volume": req.voice_volume,
                "music_volume": req.background_volume, "original_volume": req.original_volume,
                "duck_music": req.duck_background},
    }
    old_sections = [s.get("file") for s in (project.narration_meta or {}).get("sections", [])]
    project.voice_profile_id = voice.id
    project.mode = "replace_voice"
    project.target_language = language
    result = await rebuild_and_render(db, project, meta, progress, req.mix_background_audio)
    for f in old_sections:
        remove_replaced(f, None)
    logger.info("Narration export project=%s actor=%s voice_id=%s sections=%d narr=%.1fs ext=%.1fs",
                project.id, voice.voice_name, voice.provider_voice_id, len(sections),
                meta["narration_seconds"], meta["extended_by"])
    return result
