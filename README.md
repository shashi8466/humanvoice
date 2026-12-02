# VoiceVerse AI — Multilingual Voice Cloning & Video Voiceover Studio

A complete, production-ready AI Voice Cloning and Multilingual Video Dubbing application built with **React, TypeScript, Vite, Tailwind CSS, Python FastAPI, PostgreSQL (Supabase compatible), FFmpeg, and ElevenLabs**.

---

## 🌟 Core Architecture & Paradigm

> **ONE SAVED VOICE PROFILE → MULTIPLE LANGUAGES → UNLIMITED TEXT GENERATION SUBJECT TO PLAN CREDITS**

Users do **not** need to re-enroll or clone their voice repeatedly for different scripts or languages. A single authorized voice profile can generate speech and dub videos across **Telugu, English, Hindi, Tamil, Kannada, Malayalam, Spanish, French, German, Japanese**, and 14+ supported languages while preserving the speaker's vocal identity and acoustic timbre.

```mermaid
graph TD
    A[Voice Enrollment Studio] -->|Method A: Upload Recording| D[Acoustic Analysis & FFprobe]
    A -->|Method B: Live Browser Mic| D
    A -->|Method C: 1-2s Sample Diagnostic| D
    D --> E[Mandatory Consent & Ownership Verification]
    E --> F[AI Voice Cloning Provider: ElevenLabs / Sandbox]
    F --> G[(Saved Voice Profile DB)]
    
    G --> H[Multilingual TTS Studio]
    G --> I[AI Video Voiceover Studio]
    
    H -->|Telugu / English / Hindi| J[Downloadable MP3 Audio]
    I -->|Mode A: Replace Narration| K[Synchronized MP4 Video]
    I -->|Mode B: Auto Multilingual Dubbing| K
```

---

## 🚀 Key Features

### 1. Three Voice Enrollment Methods
- **Method A (Upload Recording)**: Drag-and-drop or select MP3, WAV, M4A, OGG, or FLAC files with instant waveform preview and quality metrics.
- **Method B (Live Browser Studio)**: In-browser recording studio utilizing `MediaRecorder` and the Web Audio API with real-time dynamic frequency waveform canvas visualization, timer, pause, resume, re-record, and playback.
- **Method C (Short Sample Diagnostic)**: Upload ultra-short audio samples (1–2 seconds) to evaluate provider capability, speech energy presence, signal-to-noise ratio, and receive transparent recommendations before committing credits.

### 2. Mandatory Voice Ownership & Consent Workflow
- Explicit declaration checkbox and legal verification statement to prevent unauthorized voice impersonation.
- Verification phrase generation and database persistence with timestamps.
- Private by default, with complete deletion rights.

### 3. AI Text-to-Speech Studio
- Multilingual speech synthesis preserving the saved voice's identity.
- Language support including **Telugu (తెలుగు), English, Hindi (हिन्दी)**, and other international languages.
- Fine-grained acoustic sliders: **Stability, Similarity Boost, Style / Emotion Exaggeration, and Speed**.
- Live character counter and credit usage estimator.
- Interactive audio player with scrubber, volume controls, and instant MP3 download.

### 4. AI Video Voiceover & Dubbing Studio
- **Upload**: MP4, MOV, M4V, MKV, WEBM, AVI, MPEG, 3GP, WMV, FLV, TS (camera and screen recordings). Size limit enforced while streaming
  (`MAX_VIDEO_UPLOAD_SIZE_MB`); files without a real video stream are rejected; interrupted uploads leave no partial files.
  Resolution, frame rate, codecs and audio details are shown under the player.
- **Mode A (Replace Narration)** - *upload video → pick a saved actor voice → write the script → Synchronize & Export*:
  - The script is split into **sections** (paragraphs, then sentence groups ≤ 220 chars; punctuation preserved).
  - Each section is generated with the selected actor's cloned voice and **verified** by speech recognition
    (in order, no missing or invented speech); an unclear take is regenerated automatically (up to 3 takes).
  - Sections are placed on the timeline with a **start delay**, **pause between sections**, or an **exact start time**
    per section (never overlapping). Speed 0.7×–1.3×.
  - Original speech can be **removed from the background** (Demucs) while music/effects stay, **ducked** under the narration.
  - Narration longer than the video **extends** the video (last frame held) instead of being cut.
  - The right-hand player plays the **actual rendered MP4**; track changes re-render it; **Download Cloned Voiceover MP4** serves that file.
  - **Edit and regenerate one section**, or **re-time** the narration, without regenerating the rest.
  - Progress with stage labels; jobs interrupted by a server restart are marked failed on startup.
- **Projects**: script, actor voice, language, speed and timing are saved when generation starts; **Open in Studio**
  (Video Library) reopens a project to edit, regenerate or re-export without uploading again.
- **Mode B (Automatic Multilingual Dubbing)**: Automatically transcribe speech pauses into timestamped segments, translate text into the selected target language (e.g., English to Telugu or Hindi), edit individual dialogue segments, generate speech with the saved cloned voice, align audio with original video timing, and render dubbed MP4 with optional embedded subtitles (.SRT).

### 5. Audio & Video Libraries
- Audio Library with playback, search, metadata inspection, MP3 download, and delete.
- Video Library with processing status tracking, video player preview, and high-definition MP4 download.

### 6. Usage & Credits Engine
- Tier allocation and credit tracking (100 credits for voice cloning, 1 credit per 10 characters for TTS, 50 credits for video voiceover).
- Row Level Security (RLS) policies guaranteeing multi-tenant isolation.

### 7. Voice Cloning Providers
Two providers genuinely clone the speaker from the user's own recording. Pick one in **Settings**:

| Provider | Cost | Runs | Telugu / Hindi / English | Notes |
|---|---|---|---|---|
| **OmniVoice** (default) | Free | Locally (`voice_engine/`) | ✅ / ✅ / ✅ | Open-source model by k2-fsa. **Model weights are CC-BY-NC: non-commercial use only.** CPU works but is slow. |
| **ElevenLabs** | Paid (Starter plan+) | Cloud | ✅ / ✅ / ✅ (`eleven_v4`) | API key needs *Voices: Write* + *Text to Speech*. |

- Preview, Text-to-Speech, Video narration and Video dubbing all go through one shared synthesis path
  (`backend/app/services/voice_synthesis.py`) using the profile's saved provider voice ID. No default or stock voice is ever substituted.
- **Clone My Voice** in **My Voice Library** re-clones an old/test profile from its stored original recording.
- Profiles created by the removed "Free Neural" engine (a stock Microsoft voice with a pitch filter, not a clone) are marked **Not cloned** and cannot be used until re-cloned.


---

## 🛠️ Technology Stack

| Layer | Technologies |
|---|---|
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS, Lucide Icons, Web Audio API |
| **Backend** | Python 3.12, FastAPI, SQLAlchemy, Pydantic v2, Uvicorn, Jose JWT, Bcrypt |
| **Media Processing** | FFmpeg, FFprobe (Audio extraction, volumedetect, tone synthesis, ducking, video rendering) |
| **AI Providers** | OmniVoice (local, free, zero-shot cloning) or ElevenLabs (`eleven_v4`); sandbox tones only in automated tests |
| **Database** | PostgreSQL / Supabase, SQLite for instant zero-dependency local setup |
| **Storage** | Private object storage / Supabase Storage adapter with safe streaming endpoints |

---

## 🏁 Quickstart Guide

### Prerequisites
1. **Node.js** (v18+) and **npm**
2. **Python** (3.11 or 3.12)
3. **FFmpeg** & **FFprobe** installed and available in system PATH

### Option A: 1-Click Launch (Windows)
Double-click `start_all.bat` or run:
```powershell
.\start_all.bat
```
- Frontend: [http://localhost:3000](http://localhost:3000)
- Backend Docs: [http://localhost:8000/docs](http://localhost:8000/docs)
- **Accounts**: there is no demo login. Open the app and choose *Create an account* (email + password of 8+ characters).

---

### Option B: Manual Setup

#### 1. Backend Setup
```bash
cd backend
python -m venv .venv
# Windows:
.\.venv\Scripts\activate
# Linux/macOS:
source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
python -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --reload
```

#### 1b. Local Voice Engine (free OmniVoice cloning)
Separate environment because it needs PyTorch (~4 GB disk for the env + models).
```bash
py -3.12 -m venv voice_engine\.venv
voice_engine\.venv\Scripts\python -m pip install torch==2.8.0 torchaudio==2.8.0 --index-url https://download.pytorch.org/whl/cpu
voice_engine\.venv\Scripts\python -m pip install omnivoice
# Models (resumable, SHA-256 verified; run from Git Bash):
bash voice_engine/download_model.sh
HF_HUB_DISABLE_XET=1 voice_engine/.venv/Scripts/python -c "from huggingface_hub import snapshot_download; snapshot_download('openai/whisper-large-v3-turbo', local_dir='voice_engine/models/whisper-large-v3-turbo', allow_patterns=['*.json','*.txt','model.safetensors'])"
# Run (also launched by start_all.bat):
start_voice_engine.bat        # http://127.0.0.1:8100/health
```
How it clones: the engine picks the cleanest 6–15 s stretch of the enrollment recording, transcribes it with
Whisper, and saves a reusable voice prompt (`storage/voice_profiles/omni_*.pt`). Every generation conditions on it.
Speed/quality: `OMNIVOICE_NUM_STEP` (engine env, default 16; 32 = higher quality, ~2x slower).

#### 2. Frontend Setup
```bash
cd frontend
npm install
npm run dev
```

#### 3. Run Test Suite
```bash
# Run backend pytest suite:
set PYTHONPATH=.
backend\.venv\Scripts\pytest.exe -p no:asyncio backend\tests\test_api.py -v
```

---

### Option C: Docker Compose
```bash
docker-compose up --build
```

---

### Option D: Vercel (multi-service) — read the limits first
`vercel.json` deploys two services as one project on one domain:

| Service | Root | Public at | Notes |
|---|---|---|---|
| `frontend` | `frontend/` | `/` | Vite build (`tsc && vite build` → `dist`) |
| `backend` | `backend/` | `/api/*` | FastAPI, entrypoint `backend/index.py` (`index:app`); the service receives the full `/api/...` path, which is what the routes expect |

No bindings are declared: the browser calls the backend through the public `/api` rewrite, and the voice engine is not a Vercel service.
Set these under *Project Settings → Environment Variables*: `SECRET_KEY` (required — the app refuses to start without it),
`DATABASE_URL` (a hosted Postgres such as Supabase; without it data lives in temporary storage and is erased on every cold start),
`DEFAULT_VOICE_PROVIDER=elevenlabs` + `ELEVENLABS_API_KEY` (the free local engine cannot run on Vercel), and optionally `VOICE_ENGINE_URL`.

**Known limits on Vercel** (the app's media pipeline was built for a server with a disk, FFmpeg and a GPU/CPU voice engine):

| Limit | Effect on this app |
|---|---|
| Request bodies are capped at 4.5 MB (20 MiB in beta) | Video uploads (up to 200 MB) and voice uploads (up to 50 MB) cannot go through the backend function |
| No FFmpeg in the Python runtime | Probing, converting, mixing and rendering video all shell out to `ffmpeg`/`ffprobe` |
| Only temp storage is writable, per instance | Uploaded files are not shared between the requests of a multi-step flow, and are lost on cold start |
| Functions are time-limited; background work after the response is not guaranteed | Narration generation runs as a background job for minutes |
| Local OmniVoice needs PyTorch and ~8 GB of models and reads files by path | It cannot run on Vercel and cannot be reached as a remote service without changing how audio is passed |

**Recommended split:** run the backend (and the voice engine) on a server with `docker-compose up`, and deploy only the frontend on Vercel,
pointing `/api/*` at that server (an external rewrite destination in `vercel.json`).

## 🔑 Environment Variables (`backend/.env`)

| Variable | Description | Default |
|---|---|---|
| `DEFAULT_VOICE_PROVIDER` | `omnivoice` (free, local) or `elevenlabs` (paid) | `omnivoice` |
| `VOICE_ENGINE_URL` | Local OmniVoice engine address | `http://127.0.0.1:8100` |
| `ELEVENLABS_API_KEY` | ElevenLabs API key (only for the `elevenlabs` provider) | `""` |
| `ELEVENLABS_MODEL_ID` | ElevenLabs model (`eleven_v4` supports Telugu; `eleven_multilingual_v2` does not) | `eleven_v4` |
| `DATABASE_URL` | SQLite or Supabase PostgreSQL connection string | `sqlite:///./voice_studio.db` |
| `SUPABASE_URL` | Supabase project URL (optional) | `""` |
| `SUPABASE_ANON_KEY` | Supabase anon key (optional) | `""` |
| `SECRET_KEY` | JWT Secret Key for token signing | (Random string) |
| `STORAGE_DIR` | Directory for media storage | `./storage` |

---

## 🗄️ Supabase / PostgreSQL Schema & Migrations

The database migration script is located at:
`backend/migrations/001_initial_schema.sql`

Includes:
- Tables: `users`, `voice_profiles`, `voice_consents`, `audio_generations`, `video_projects`, `usage_credits`, `generation_jobs`
- Foreign keys with `ON DELETE CASCADE`
- Performance indexes on `user_id` and `status`
- Row Level Security (RLS) policies enforcing multi-tenant isolation.

---

## 📡 REST API Reference

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/auth/register` | Register new user account |
| `POST` | `/api/auth/login` | Authenticate and obtain JWT bearer token |
| `GET` | `/api/auth/me` | Fetch active user profile and credit balance |
| `POST` | `/api/voices/upload` | Method A: Upload and validate voice audio file |
| `POST` | `/api/voices/record` | Method B: Upload in-browser audio recording |
| `POST` | `/api/voices/check-short-sample` | Method C: Evaluate 1–2s audio against AI provider specs |
| `POST` | `/api/voices/clone` | Submit audio and consent to enroll persistent voice clone |
| `GET` | `/api/voices` | List all saved voice profiles for authenticated user |
| `PATCH` | `/api/voices/{id}` | Rename or update voice profile |
| `DELETE` | `/api/voices/{id}` | Permanently delete voice profile from DB and provider |
| `POST` | `/api/voices/{id}/preview` | Generate audio preview of cloned voice |
| `POST` | `/api/tts/generate` | Generate multilingual speech (Telugu, English, Hindi, etc.) |
| `GET` | `/api/tts/history` | Retrieve user's generated audio recordings |
| `POST` | `/api/video/upload` | Upload video file and extract audio track |
| `POST` | `/api/video/transcribe` | Extract timed dialogue segments |
| `POST` | `/api/video/translate` | Translate dialogue segments to target language |
| `POST` | `/api/video/replace-narration` | Mode A (synchronous): sectioned narration → verified → rendered MP4 |
| `POST` | `/api/video/replace-narration/start` | Mode A as a background job (UI); poll `/api/jobs/{id}` for progress + stage |
| `POST` | `/api/video/projects/{id}/sections/{n}/regenerate` | Regenerate one section (optionally edited text) → re-render (job) |
| `POST` | `/api/video/projects/{id}/timing` | Re-time narration (start delay, pause, per-section starts) → re-render |
| `POST` | `/api/video/remix` | Re-render the final MP4 with a chosen audio mix (narration / background / original) |
| `POST` | `/api/video/dub` | Mode B: Execute asynchronous multilingual video dubbing |
| `GET` | `/api/video/projects` | List video projects and rendered outputs |
| `GET` | `/api/video/projects/{id}` | Reopen a project: media info, saved draft, sections, final MP4 |
| `POST` | `/api/voices/{id}/evaluate` | Voice match check against the original recording |
| `GET` | `/api/credits` | Fetch available and used credit balances |
| `GET` | `/api/jobs/{id}` | Check background job progress and status |
| `POST` | `/api/voices/{id}/sync` | Re-clone a profile from its stored recording (OmniVoice or ElevenLabs) |
| `GET` | `/api/settings` | Retrieve active AI provider status and API key configuration |
| `POST` | `/api/settings` | Save and persist API key to environment and runtime |
| `POST` | `/api/settings/test-key` | Test ElevenLabs API key against live ElevenLabs API |

---

## 🔒 Security & Data Integrity
1. **Consent Verification**: Voice cloning requires explicit legal declaration confirmation.
2. **Server-Side Credentials**: Secret API keys are never exposed in frontend code.
3. **Path Traversal Protection**: Media file paths are sanitized before disk read/write.
4. **Input Sanitization & Codec Validation**: Audio and video uploads are verified via FFprobe volumedetect and container checks.
5. **Credit Deductions**: Atomic database transactions ensure credits are verified before initiating third-party AI generations.

