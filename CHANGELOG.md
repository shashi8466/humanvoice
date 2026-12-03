# Changelog

All notable changes to VoiceVerse AI. Dates are when the change was made.

## 2026-12-04 - Free public studio via tunnel
- `start_public.bat` / `backend/scripts/publish_tunnel.py` start a free Cloudflare quick tunnel to the local backend and
  publish its address to a public Supabase Storage file. The Vercel site reads it (`frontend/src/services/apiBase.ts`),
  and while the studio computer is online sends all API calls (video upload, voice cloning, TTS, media) there; otherwise
  it falls back to the Vercel backend (sign-in, settings). `start_all.bat` starts the tunnel too.

## 2026-12-03 - Supabase for data and files
- Audio, video and voice-sample files are mirrored to a private Supabase Storage bucket (`SUPABASE_STORAGE_BUCKET`),
  by a background sync on the server that runs the app and immediately on Vercel. Missing local files are restored
  from the bucket on demand (playback, downloads, re-rendering); deleting a file removes the bucket copy.
- `backend/scripts/migrate_sqlite_to_postgres.py` copies existing local data into Supabase Postgres once
  `DATABASE_URL` is set. Admin > Settings reports the file-storage status. Supabase's free plan limits a single
  object to 50 MB: larger videos stay on local disk only (logged).

## 2026-12-02 - Admin role, real accounts only
- Added an administrator role. Application settings, AI engine / provider, API keys, database and Supabase
  configuration are visible and usable only by the admin (backend returns 403 to everyone else; the UI hides them
  and wording shown to other users no longer names the underlying services). `/api/health` is now minimal.
- First admin is created from `ADMIN_EMAIL` / `ADMIN_PASSWORD` in `backend/.env` only while no admin exists; the admin
  then changes email/password under Settings > My account (`PUT /api/auth/me`). Any user can edit their own account.
- Removed the seeded demo account and pre-filled demo credentials. Vercel refuses to run without `DATABASE_URL`.

## 2026-12-02 — Vercel multi-service configuration

### Added
- `vercel.json`: `frontend` (Vite, public at `/`) and `backend` (FastAPI, public at `/api/*`, entrypoint
  `backend/index.py`) as one project. `.vercelignore` keeps the voice engine, models, recordings and test files out of the upload.
- `backend/index.py`: makes the `backend.app…` imports work when Vercel runs the service from `backend/` and the
  repository root is not importable (verified by importing it with only `backend/` on the path).

### Changed
- On Vercel (`VERCEL=1`) the app uses the temp directory for storage instead of the read-only `./storage`, falls back to
  temporary SQLite with a warning, and **refuses to start without `SECRET_KEY`** (each serverless instance would
  otherwise generate its own key and reject the others' logins). Local and Docker runs behave exactly as before.
- Saving settings in the UI no longer crashes on a read-only filesystem (the value applies to the running instance only).
- The "backend unreachable" message no longer hard-codes `localhost:8000`.

### Known limits (see README, "Option D")
Request bodies are capped at 4.5 MB, there is no FFmpeg in the Python runtime, only per-instance temp storage is writable and
background jobs are not guaranteed after a response, so uploads, rendering and long narration jobs do not work on Vercel as
the app is built today. The local OmniVoice engine cannot run there.

## 2026-12-01 — Long videos: faster, clearer progress, fewer false rejections

### Fixed
- **Jobs wrongly marked "Interrupted by a server restart".** Startup recovery ran whenever the app was
  imported, so a second backend process (e.g. `start_all.bat` clicked twice) failed the live server's running
  jobs. Recovery now runs only in the first live backend (OS file lock `storage/.backend.lock`, released
  automatically if that process dies).
- A project deleted while its job runs now fails the job with a clear message instead of a confusing
  `PendingRollbackError`.
- **False script rejections for brand names and numbers.** `Prep365` spoken perfectly was heard as `PREP 365`
  and rejected as 40% "unexpected speech", costing a full retake (~1 min). Letters and digits are now split
  in both texts before comparison.
- **404 "Failed to load resource" for `narr_*.mp4` in the exported-video player.** A re-render deleted the
  previous export immediately, while the browser was still playing it; two quick track toggles could also race
  and delete each other's output. Now: superseded exports are kept for a 10-minute grace period and cleaned up
  at startup once unreferenced and older than 1 hour (uploads and current exports are never touched);
  re-renders run one at a time per project; the player reloads the project's current video by itself if its file
  is ever missing.
- A closing quote after the last sentence (`…preparation."`) was treated as a separate sentence and made
  every take of that section fail. Wordless fragments are now attached to the previous sentence.

### Added
- **Editor directions are not spoken**: lines such as `Visual: …`, `[B-roll …]`, `SFX: …` are skipped and listed
  under the script ("Not spoken").
- **Background speech removal starts at upload** (while you choose a voice and write the script) instead of
  after generation; one separation per project even if export starts while it is still running.
- **Time remaining + elapsed time** while generating (estimate adapts to the PC and is not thrown off by a
  short first section); real **upload progress** (MB sent) instead of a frozen label.
- `start_voice_engine.bat` restarts the engine automatically if it ever crashes.

### Measured (i5-12400F, CPU only, 2:18 screen recording, 3-section script)
- Upload 2–3 s · background speech removal 49 s · each section 25–50 s · render ~10 s ·
  total Generate→finished MP4: **3.7 minutes**.

## 2026-11-30 — Video Voiceover Studio: sections, timing, projects, reliability

### Added
- **Sectioned narration.** Scripts are split into sections (paragraphs, then sentence groups ≤ 220 chars,
  punctuation preserved). Each section is generated and verified on its own, with up to 3 automatic retakes.
- **Edit & regenerate one section** (`POST /api/video/projects/{id}/sections/{n}/regenerate`) — other sections
  are reused; the final MP4 is re-rendered.
- **Narration timing** (`POST /api/video/projects/{id}/timing`): start delay, pause between sections, and an exact
  start time per section. Sections are never overlapped or clipped (a start that would overlap is moved later and flagged).
- **Speed control** (0.7×–1.3×) for video narration.
- **Reopen projects**: script, actor voice, language, speed, timing and mix are saved as a draft when generation
  starts; *Open in Studio* in the Video Library restores everything for editing and re-export.
- **Media info** for uploaded videos (resolution, fps, codecs, audio sample rate/channels, container, size).
- More upload formats: video M4V/MPEG/3GP/WMV/FLV/TS; audio OPUS/AIFF/WMA.
- Larger script editor with character count.
- `CHANGELOG.md`.

### Reliability
- Upload size limits enforced **while streaming** (`MAX_VIDEO_UPLOAD_SIZE_MB`, `MAX_AUDIO_UPLOAD_SIZE_MB`) → HTTP 413.
- Interrupted/failed/empty uploads delete their partial file; non-video files are rejected with a clear message.
- On startup, jobs left `queued`/`processing` by a restart are marked failed ("Interrupted by a server restart")
  and stale temporary files are removed from known temporary locations only.
- ElevenLabs: retries with exponential backoff on 429/5xx/network errors (honours `Retry-After`).
- Engine `/transcribe`: falls back to a plain recognition pass if anti-loop decoding returns nothing (an empty
  transcript was being misread as "100% errors").

## 2026-11-23 — Narration correctness

### Fixed
- Endless re-render loop in the exported-video player (React StrictMode + remount on every export).
  `POST /api/video/remix` is now idempotent for an unchanged mix.
- Script verification aligns the transcript with the script **in order**, splits sentences without a following
  space ("presentation.This"), and fails takes with invented/leaked speech (> 35% of words not in the script).
- Telugu/Hindi/… scripts with the language set to English are generated and verified in the script's real language.
- Per-language capability test (cached per voice): a voice that cannot speak a language intelligibly is refused
  immediately with a clear message instead of after several takes.

## 2026-11-20 — Voice cloning engine & video export

### Added
- Free local voice cloning with **OmniVoice** (`voice_engine/`), alongside ElevenLabs.
- Voice build pipeline: Demucs voice isolation for music-heavy recordings, Whisper language detection, robust
  transcription (anti-loop), and a **self-test** that every new voice must pass before it is saved.
- **Voice Match Check**: speaker similarity, pitch, intonation, timbre, pace and pronunciation measured against a
  held-out part of the original recording, with A/B listening and a "sounds like me" verdict.
- Video narration pipeline: exact-script verification, Demucs speech removal from the background, ducking,
  video extension for long narration, FFprobe-verified MP4, job progress with stage labels.
- Exported-video player plays the real rendered MP4; single *Download Cloned Voiceover MP4* action.

### Fixed
- Video export cut the video to the narration length (`-shortest`) and halved volumes (`amix` normalisation).
- Multilingual dubbing never ran (called a non-existent method; job scheduled without an event loop).
- A voice whose reference transcript looped ("He is the same thing." ×70) produced gibberish; such voices are now
  rebuilt automatically or refused.

## 2026-11-19 — Genuine voice cloning

### Fixed
- The default "Free Neural" engine did not clone voices (stock Microsoft voice + pitch/EQ); removed. Sandbox test
  voices played synthetic tones; now only available in automated tests. Existing fake profiles are marked
  *Not cloned* and can be re-cloned from their stored recording.
- Preview, TTS and Video all use one shared synthesis path with the profile's saved provider voice ID.
- Hard-coded API keys removed from `config.py`; `backend/.env` is loaded regardless of the working directory.
- Clone requests restricted to the server's voice storage (no arbitrary file paths).
