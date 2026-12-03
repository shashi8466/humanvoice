import os
import time
import tempfile
import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, status
from sqlalchemy.orm import Session
from backend.app.database import get_db, SessionLocal
from backend.app.models.user import User, UsageCredits
from backend.app.models.voice import VoiceProfile
from backend.app.models.video import VideoProject
from backend.app.schemas.video import (
    VideoUploadResponse, TranscribeResponse, TranslateRequest, TranslateResponse,
    DubRequest, ReplaceVoiceRequest, VideoProjectResponse, TranscriptSegment, RemixRequest,
    SectionRegenerateRequest, TimingRequest
)
from backend.app.config import settings
from backend.app.utils.security import get_current_user
from backend.app.services.storage_service import StorageService
from backend.app.services.video_service import VideoService, MediaToolsMissing
from backend.app.services.stt_service import STTService
from backend.app.services.translation_service import TranslationService
from backend.app.services.voice_synthesis import (
    synthesize_with_profile, provider_error_to_http, _assert_usable,
)
from backend.app.services.narration_pipeline import (
    run_replace_narration, render_and_verify, ensure_background_track, media_url, remove_replaced,
    rebuild_and_render, generate_section, public_meta,
)
from backend.app.services.job_worker import JobWorker

router = APIRouter(prefix="/video", tags=["Video Voiceover"])


import asyncio
import logging
logger = logging.getLogger("voiceverse.video")

_project_locks: dict = {}


def _project_lock(project_id: str) -> asyncio.Lock:
    """One asyncio lock per project (created on first use) to serialise its re-renders."""
    lock = _project_locks.get(project_id)
    if lock is None:
        lock = _project_locks[project_id] = asyncio.Lock()
    return lock
_media_url = media_url
_remove_replaced = remove_replaced


def _project_response(p: VideoProject) -> VideoProjectResponse:
    return VideoProjectResponse(
        id=p.id,
        user_id=p.user_id,
        title=p.title,
        mode=p.mode,
        voice_profile_id=p.voice_profile_id,
        voice_name=p.voice_profile.voice_name if p.voice_profile else None,
        source_language=p.source_language,
        target_language=p.target_language,
        original_video_url=_media_url(p.original_video_path) or f"/api/media/video/{os.path.basename(p.original_video_path)}",
        final_video_url=_media_url(p.final_video_path),
        original_audio_url=_media_url(p.original_audio_path),
        narration_audio_url=_media_url(p.narration_audio_path),
        music_audio_url=_media_url(p.music_audio_path),
        narration_meta=public_meta(p.narration_meta),
        media_info=p.media_info,
        narration_draft=p.narration_draft,
        transcript=[TranscriptSegment(**s) for s in (p.transcript or [])],
        translated_transcript=[TranscriptSegment(**s) for s in (p.translated_transcript or [])],
        processing_status=p.processing_status,
        progress_percent=p.progress_percent,
        duration=p.duration,
        created_at=p.created_at,
        updated_at=p.updated_at
    )


@router.post("/upload", response_model=VideoUploadResponse)
async def upload_video(
    file: UploadFile = File(...),
    title: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    """
    Uploads video, extracts original audio track, and initializes VideoProject.
    """
    # Common camera and screen-recorder formats (OBS/Game Bar MP4+MKV, QuickTime MOV, browser WEBM, ...)
    allowed_exts = {".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm", ".mpg", ".mpeg", ".3gp", ".wmv", ".flv", ".ts"}
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in allowed_exts:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported video format '{ext}'. Allowed: MP4, MOV, M4V, MKV, WEBM, AVI, MPEG, 3GP, WMV, FLV, TS."
        )

    saved_video_path, rel_video_url = await StorageService.save_upload_file(
        file, "video", "vid_", max_bytes=settings.MAX_VIDEO_UPLOAD_SIZE_MB * 1024 * 1024)
    try:
        video_info = VideoService.get_video_info(saved_video_path)
    except MediaToolsMissing:
        StorageService.delete_file(saved_video_path)
        raise HTTPException(status_code=501, detail="Video processing is not available on this server because FFmpeg is not installed. Run the studio on the computer or server that has FFmpeg (start_all.bat) to upload and voice videos.")
    except Exception as exc:
        logging.getLogger("voiceverse.video").warning("Could not read uploaded video %s: %s", file.filename, exc)
        StorageService.delete_file(saved_video_path)
        raise HTTPException(status_code=400, detail="This file is not a readable video (it may be corrupted or incomplete).")
    if not video_info["has_video"] or video_info["duration"] <= 0:
        StorageService.delete_file(saved_video_path)
        raise HTTPException(status_code=400, detail="This file contains no video stream.")

    # Extract the original audio track (a silent track is created if the video has none)
    extracted_audio_path = os.path.splitext(saved_video_path)[0] + "_orig.mp3"
    VideoService.extract_audio(saved_video_path, extracted_audio_path)

    project_title = title or os.path.splitext(file.filename or "Untitled Video")[0]

    project = VideoProject(
        user_id=user.id,
        title=project_title,
        original_video_path=saved_video_path,
        original_audio_path=extracted_audio_path,
        duration=video_info["duration"],
        media_info=video_info,
        processing_status="pending",
        progress_percent=0
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    logger.info("Video uploaded project=%s %sx%s %.1fs %s/%s", project.id, video_info["width"],
                video_info["height"], video_info["duration"], video_info["video_codec"], video_info["audio_codec"])

    # Prepare the background track (original speech removed) now, while the user picks a voice and
    # writes the script - for a 2-3 min video this takes 1-1.5 min that would otherwise be spent after
    # narration generation. Best effort: failures are logged and retried at export time.
    if video_info["has_audio"]:
        import asyncio as _asyncio
        pid = project.id

        async def _prepare_background():
            bdb = SessionLocal()
            try:
                p = bdb.query(VideoProject).filter(VideoProject.id == pid).first()
                if p:
                    t = time.time()
                    path = await ensure_background_track(p, bdb)
                    logger.info("Background track for project %s prepared in %.0fs: %s", pid, time.time() - t, bool(path))
            except Exception as e:
                logger.warning("Background preparation failed for project %s: %s", pid, e)
            finally:
                bdb.close()

        _asyncio.create_task(_prepare_background())

    return VideoUploadResponse(
        project_id=project.id,
        title=project.title,
        original_video_url=rel_video_url,
        duration=project.duration,
        file_size_bytes=video_info["file_size"],
        media_info=video_info,
    )


@router.post("/transcribe", response_model=TranscribeResponse)
def transcribe_video(
    project_id: str = Form(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    project = db.query(VideoProject).filter(
        VideoProject.id == project_id,
        VideoProject.user_id == user.id
    ).first()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video project not found.")

    if not project.original_audio_path or not os.path.exists(project.original_audio_path):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Project has no extracted audio track.")

    result = STTService.transcribe_audio(project.original_audio_path)
    project.transcript = result["segments"]
    project.source_language = result["detected_language"]
    db.commit()

    return TranscribeResponse(
        project_id=project.id,
        detected_language=result["detected_language"],
        duration=result["duration"],
        segments=[TranscriptSegment(**s) for s in result["segments"]]
    )


@router.post("/translate", response_model=TranslateResponse)
def translate_video_segments(
    req: TranslateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    project = db.query(VideoProject).filter(
        VideoProject.id == req.project_id,
        VideoProject.user_id == user.id
    ).first()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video project not found.")

    raw_segments = [s.model_dump() for s in req.segments]
    translated = TranslationService.translate_segments(raw_segments, req.source_language, req.target_language)

    project.translated_transcript = translated
    project.target_language = req.target_language
    db.commit()

    return TranslateResponse(
        project_id=project.id,
        source_language=req.source_language,
        target_language=req.target_language,
        segments=[TranscriptSegment(**s) for s in translated]
    )


@router.post("/replace-narration")
async def replace_video_narration(
    req: ReplaceVoiceRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    """
    Mode A: the selected actor's cloned voice speaks the EXACT replacement script; the narration is
    verified, synchronised, mixed (original speech removed from the background) and rendered into a
    verified MP4. Synchronous variant - the UI uses /replace-narration/start for live progress.
    """
    project, voice, credits = _load_narration_inputs(req, db, user)
    result = await run_replace_narration(db, project, voice, req, lambda *a, **k: None)
    credits.available_credits -= 50
    credits.used_credits += 50
    db.commit()
    return result


def _load_narration_inputs(req: ReplaceVoiceRequest, db: Session, user: User):
    project = db.query(VideoProject).filter(
        VideoProject.id == req.project_id,
        VideoProject.user_id == user.id
    ).first()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video project not found.")
    # Exactly the actor the user selected - never a default or another profile.
    voice = db.query(VoiceProfile).filter(
        VoiceProfile.id == req.voice_profile_id,
        VoiceProfile.user_id == user.id
    ).first()
    if not voice:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Selected actor voice profile not found.")
    if not req.replacement_text or not req.replacement_text.strip():
        raise HTTPException(status_code=400, detail="The replacement script is empty.")
    credits = db.query(UsageCredits).filter(UsageCredits.user_id == user.id).first()
    if not credits or credits.available_credits < 50:
        raise HTTPException(status_code=status.HTTP_402_PAYMENT_REQUIRED, detail="Insufficient credits (50 required).")
    return project, voice, credits


@router.post("/replace-narration/start")
async def start_replace_narration(  # async: JobWorker schedules onto the running event loop
    req: ReplaceVoiceRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    """Starts the narration pipeline as a background job; poll /api/jobs/{job_id} for progress + stage."""
    project, voice, _ = _load_narration_inputs(req, db, user)
    try:
        _assert_usable(voice)
    except Exception as e:
        raise provider_error_to_http(e, "Selected actor voice cannot be used")
    job = JobWorker.create_job(db, user.id, "video_replace")
    project.processing_status = "processing"
    project.progress_percent = 5
    db.commit()
    project_id, voice_id, user_id = project.id, voice.id, user.id

    async def pipeline(job_id: str):
        jdb = SessionLocal()
        try:
            p = jdb.query(VideoProject).filter(VideoProject.id == project_id).first()
            v = jdb.query(VoiceProfile).filter(VoiceProfile.id == voice_id).first()
            report = lambda pct, stage, eta=None: JobWorker.update_progress(job_id, pct, "processing", stage, eta)
            try:
                result = await run_replace_narration(jdb, p, v, req, report)
            except Exception as exc:
                # The session may be in a failed state (e.g. the project row was deleted while the job
                # ran); roll back first so cleanup cannot raise and hide the real error.
                jdb.rollback()
                still_there = jdb.query(VideoProject).filter(VideoProject.id == project_id).first()
                if still_there is None:
                    raise RuntimeError("The video project was deleted while its narration was being generated.")
                still_there.processing_status = "failed"
                jdb.commit()
                raise RuntimeError(exc.detail if isinstance(exc, HTTPException) else str(exc))
            c = jdb.query(UsageCredits).filter(UsageCredits.user_id == user_id).first()
            if c:
                c.available_credits -= 50
                c.used_credits += 50
                jdb.commit()
            return result
        finally:
            jdb.close()

    JobWorker.run_async_task(job.id, pipeline)
    return {"job_id": job.id, "project_id": project.id, "status": "queued"}


@router.post("/remix")
async def remix_video_audio(
    req: RemixRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    """
    Re-renders the FINAL MP4 with the chosen tracks - cloned narration, background (original speech
    removed), original audio - each with its own volume. No speech is regenerated. The result is a
    real, verified MP4 that the player shows and the download serves.
    """
    project = db.query(VideoProject).filter(
        VideoProject.id == req.project_id,
        VideoProject.user_id == user.id
    ).first()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video project not found.")
    if req.include_narration and not (project.narration_audio_path and os.path.exists(project.narration_audio_path)):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This project has no generated narration track yet. Click Synchronize & Export first."
        )
    requested_mix = {"include_narration": req.include_narration, "include_music": req.include_music,
                     "include_original": req.include_original, "narration_volume": req.narration_volume,
                     "music_volume": req.music_volume, "original_volume": req.original_volume,
                     "duck_music": req.duck_music}
    # One re-render per project at a time. Two overlapping renders (quick successive toggles) each read the
    # same "previous" file; the second used to delete what the first had just produced while the browser
    # was already playing it (404 "Failed to load resource" for narr_*.mp4).
    async with _project_lock(project.id):
        db.refresh(project)  # state may have changed while we waited for the lock
        current = dict(project.narration_meta or {})
        if (current.get("mix") == requested_mix and project.final_video_path
                and os.path.exists(project.final_video_path)):
            # Idempotent: the current MP4 already has exactly this mix - don't re-render (and don't delete
            # the file a player may be streaming). Guards against any client-side re-render loop.
            return {"project_id": project.id, "final_video_url": _media_url(project.final_video_path),
                    "status": "completed", "narration_meta": public_meta(current), "unchanged": True}

        music = await ensure_background_track(project, db) if req.include_music else None
        try:
            out = render_and_verify(
                project, include_narration=req.include_narration,
                include_music=bool(music),
                include_original=req.include_original, narration_volume=req.narration_volume,
                music_volume=req.music_volume, original_volume=req.original_volume,
                duck_music=req.duck_music, fit_mode=req.fit_mode,
            )
        except Exception as e:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Export failed: {e}")

        old_final = project.final_video_path
        project.final_video_path = out["path"]
        meta = dict(project.narration_meta or {})
        meta["mix"] = requested_mix
        meta["file_verification"] = out["verification"]
        meta["extended_by"] = out["render"]["extended_by"]
        project.narration_meta = meta
        db.commit()
        _remove_replaced(old_final, out["path"])  # videos: kept for a grace period (see remove_replaced)
        return {"project_id": project.id, "final_video_url": _media_url(out["path"]), "status": "completed",
                "narration_meta": public_meta(meta)}


def _sectioned_project(project_id: str, db: Session, user: User) -> VideoProject:
    p = db.query(VideoProject).filter(VideoProject.id == project_id, VideoProject.user_id == user.id).first()
    if not p:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video project not found.")
    secs = (p.narration_meta or {}).get("sections") or []
    if not secs or not all(s.get("file") and os.path.exists(s["file"]) for s in secs):
        raise HTTPException(status_code=409, detail="This project's narration has no saved sections. "
                                                    "Click Synchronize & Export once to generate them.")
    return p


@router.post("/projects/{project_id}/timing")
async def retime_narration(project_id: str, req: TimingRequest, db: Session = Depends(get_db),
                           user: User = Depends(get_current_user)):
    """Re-time the narration (start delay, pauses, per-section start times) and re-render. No new speech."""
    project = _sectioned_project(project_id, db, user)
    meta = dict(project.narration_meta)
    meta["timing"] = {"offset": req.start_offset, "gap": req.section_gap}
    secs = [dict(s) for s in meta["sections"]]
    for i, s in enumerate(secs):
        s["requested_start"] = (req.section_starts[i] if req.section_starts and i < len(req.section_starts) else None)
    meta["sections"] = secs
    try:
        return await rebuild_and_render(db, project, meta, lambda *a, **k: None,
                                        bool(meta.get("mix", {}).get("include_music", True)))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Re-timing failed: {e}")


@router.post("/projects/{project_id}/sections/{index}/regenerate")
async def regenerate_section(project_id: str, index: int, req: SectionRegenerateRequest,
                             db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """
    Regenerates ONE section with the same actor voice (optionally with edited text), verifies it, and
    re-renders the final MP4. The other sections are reused unchanged. Runs as a job (poll /jobs/{id}).
    """
    project = _sectioned_project(project_id, db, user)
    meta = project.narration_meta
    if index < 0 or index >= len(meta["sections"]):
        raise HTTPException(status_code=404, detail="Section not found.")
    voice = db.query(VoiceProfile).filter(VoiceProfile.id == meta["voice_profile_id"],
                                          VoiceProfile.user_id == user.id).first()
    if not voice:
        raise HTTPException(status_code=404, detail="The actor voice used for this narration no longer exists.")
    job = JobWorker.create_job(db, user.id, "video_section")
    project.processing_status = "processing"
    db.commit()
    pid, vid, text = project.id, voice.id, (req.text or meta["sections"][index]["text"]).strip()

    async def run(job_id: str):
        jdb = SessionLocal()
        try:
            p = jdb.query(VideoProject).filter(VideoProject.id == pid).first()
            v = jdb.query(VoiceProfile).filter(VoiceProfile.id == vid).first()
            m = dict(p.narration_meta)
            secs = [dict(s) for s in m["sections"]]
            label = f"Section {index + 1}/{len(secs)}"
            report = lambda pct, stage, eta=None: JobWorker.update_progress(job_id, pct, "processing", stage, eta)
            try:
                res = await generate_section(jdb, v, text, m["language"], m.get("speed", 1.0), label,
                                             lambda stage: report(30, f"{stage} with {v.voice_name}'s voice"))
            except HTTPException as he:
                p.processing_status = "completed" if p.final_video_path else "failed"
                jdb.commit()
                raise RuntimeError(he.detail)
            old_file = secs[index]["file"]
            secs[index].update({"text": text, **res})
            m["sections"] = secs
            m["script_from_sections"] = True
            result = await rebuild_and_render(jdb, p, m, report, bool(m.get("mix", {}).get("include_music", True)))
            remove_replaced(old_file, res["file"])
            return result
        finally:
            jdb.close()

    JobWorker.run_async_task(job.id, run)
    return {"job_id": job.id, "project_id": project.id, "status": "queued"}


@router.post("/dub")
async def dub_video_segments_job(  # async: was `def`, so create_task had no event loop and dubbing always failed
    req: DubRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    """
    Mode B: Automatic Multilingual Video Dubbing.
    Runs asynchronously with background job progress tracking.
    """
    project = db.query(VideoProject).filter(
        VideoProject.id == req.project_id,
        VideoProject.user_id == user.id
    ).first()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video project not found.")

    voice = db.query(VoiceProfile).filter(
        VoiceProfile.id == req.voice_profile_id,
        VoiceProfile.user_id == user.id
    ).first()
    if not voice:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Voice profile not found.")

    credits = db.query(UsageCredits).filter(UsageCredits.user_id == user.id).first()
    cost = max(50, len(req.segments) * 10)
    if not credits or credits.available_credits < cost:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=f"Insufficient credits ({credits.available_credits if credits else 0} available, {cost} required)."
        )

    # Fail fast (before queuing) if this profile is not a usable genuine clone.
    try:
        _assert_usable(voice)
    except Exception as e:
        raise provider_error_to_http(e, "Video dubbing unavailable")

    # Create background job
    job = JobWorker.create_job(db, user.id, "video_dubbing")
    project.processing_status = "processing"
    project.progress_percent = 10
    project.voice_profile_id = voice.id
    project.target_language = req.target_language
    project.mode = "dubbing"
    db.commit()

    # Async task runner
    async def run_dubbing_pipeline(job_id: str):
        db_job = SessionLocal()
        temp_files_to_clean = []
        try:
            total_segs = len(req.segments)
            segment_audio_list = []

            # 1. Generate speech for each translated segment with the cloned voice
            for idx, seg in enumerate(req.segments):
                JobWorker.update_progress(job_id, int(15 + (idx / max(1, total_segs)) * 50))
                seg_bytes, _ = await synthesize_with_profile(
                    voice, seg.text, req.target_language, purpose="video"
                )
                seg_path, _ = StorageService.save_bytes(seg_bytes, "audio", ".mp3", f"dub_seg_{idx}_")
                temp_files_to_clean.append(seg_path)
                segment_audio_list.append({
                    "path": seg_path,
                    "start": seg.start,
                    "end": seg.end
                })

            JobWorker.update_progress(job_id, 70)

            # 2. Subtitles if requested
            srt_path = None
            if req.include_subtitles:
                srt_path = os.path.join(tempfile.gettempdir(), f"subs_{uuid.uuid4().hex}.srt")
                VideoService.generate_srt_subtitles([s.model_dump() for s in req.segments], srt_path)
                temp_files_to_clean.append(srt_path)

            # 3. Render video with FFmpeg
            JobWorker.update_progress(job_id, 80)
            final_video_name = f"dubbed_{uuid.uuid4().hex}.mp4"
            final_video_path = StorageService.get_safe_path("video", final_video_name)
            voice_track_path = StorageService.get_safe_path("audio", f"dubvoice_{uuid.uuid4().hex}.wav")

            # (was `dub_video_segments`, a method that doesn't exist - dubbing always crashed here)
            VideoService.dub_video_with_segments(
                video_path=project.original_video_path,
                segment_audio_files=segment_audio_list,
                original_audio_path=project.original_audio_path,
                output_video_path=final_video_path,
                preserve_background=req.preserve_background_audio,
                bg_volume=req.background_volume,
                voice_volume=req.voice_volume,
                subtitles_srt=srt_path,
                voice_track_out=voice_track_path,
            )

            # 4. Update DB
            proj_update = db_job.query(VideoProject).filter(VideoProject.id == project.id).first()
            if proj_update:
                old_final, old_narr = proj_update.final_video_path, proj_update.narration_audio_path
                proj_update.final_video_path = final_video_path
                proj_update.narration_audio_path = voice_track_path
                _remove_replaced(old_final, final_video_path)
                _remove_replaced(old_narr, voice_track_path)
                proj_update.processing_status = "completed"
                proj_update.progress_percent = 100
                db_job.commit()

            user_credits = db_job.query(UsageCredits).filter(UsageCredits.user_id == user.id).first()
            if user_credits:
                user_credits.available_credits -= cost
                user_credits.used_credits += cost
                db_job.commit()

            final_url = f"/api/media/video/{final_video_name}"
            return {"project_id": project.id, "final_video_url": final_url}
        finally:
            db_job.close()
            for tf in temp_files_to_clean:
                StorageService.delete_file(tf)

    JobWorker.run_async_task(job.id, run_dubbing_pipeline)

    return {
        "job_id": job.id,
        "project_id": project.id,
        "status": "queued",
        "message": "Video dubbing job has been scheduled."
    }


@router.get("/projects", response_model=List[VideoProjectResponse])
def list_video_projects(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    projects = db.query(VideoProject).filter(
        VideoProject.user_id == user.id
    ).order_by(VideoProject.created_at.desc()).all()

    return [_project_response(p) for p in projects]


@router.get("/projects/{project_id}", response_model=VideoProjectResponse)
def get_video_project(project_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    p = db.query(VideoProject).filter(
        VideoProject.id == project_id,
        VideoProject.user_id == user.id
    ).first()
    if not p:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video project not found.")
    return _project_response(p)


@router.delete("/projects/{project_id}")
def delete_video_project(project_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    p = db.query(VideoProject).filter(
        VideoProject.id == project_id,
        VideoProject.user_id == user.id
    ).first()
    if not p:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video project not found.")

    StorageService.delete_file(p.original_video_path)
    if p.original_audio_path:
        StorageService.delete_file(p.original_audio_path)
    if p.final_video_path:
        StorageService.delete_file(p.final_video_path)
    if p.narration_audio_path:
        StorageService.delete_file(p.narration_audio_path)

    db.delete(p)
    db.commit()
    return {"message": "Video project deleted successfully."}

