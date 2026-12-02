import os
import asyncio
import subprocess
import tempfile

# Isolate tests from the real database and media storage, and enable the synthetic sandbox
# provider ONLY for this test process. Must happen before any backend import.
_TEST_ROOT = tempfile.mkdtemp(prefix="voiceverse_tests_")
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(_TEST_ROOT, "test.db").replace("\\", "/")
os.environ["STORAGE_DIR"] = os.path.join(_TEST_ROOT, "storage")
os.environ["ALLOW_SANDBOX_PROVIDER"] = "true"
os.environ["SUPABASE_STORAGE_ENABLED"] = "false"   # never touch the real bucket from tests
os.environ["ADMIN_EMAIL"] = "admin-test@example.com"
os.environ["ADMIN_PASSWORD"] = "admin-test-pw"

import httpx
import pytest
_REAL_ASYNC_CLIENT = httpx.AsyncClient
from backend.app.config import settings
from backend.app.main import app
from backend.app.database import init_db

init_db()


def make_client():
    transport = httpx.ASGITransport(app=app)
    return httpx.AsyncClient(transport=transport, base_url="http://testserver")


def test_health_check():
    async def _test():
        async with make_client() as client:
            res = await client.get("/api/health")
            assert res.status_code == 200
            data = res.json()
            assert data["status"] == "healthy"
            assert "VoiceVerse AI" in data["service"]

    asyncio.run(_test())


def test_auth_register_and_login():
    async def _test():
        async with make_client() as client:
            email = f"test_{os.urandom(4).hex()}@example.com"
            reg_res = await client.post("/api/auth/register", json={
                "email": email,
                "password": "SecurePassword123!",
                "full_name": "Test User"
            })
            assert reg_res.status_code == 201
            reg_data = reg_res.json()
            assert "access_token" in reg_data
            assert reg_data["user"]["email"] == email
            assert reg_data["user"]["available_credits"] == 5000

            # Test login
            login_res = await client.post("/api/auth/login", json={
                "email": email,
                "password": "SecurePassword123!"
            })
            assert login_res.status_code == 200
            token = login_res.json()["access_token"]

            # Test protected /me endpoint
            me_res = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
            assert me_res.status_code == 200
            assert me_res.json()["email"] == email

    asyncio.run(_test())


def test_supported_languages():
    async def _test():
        async with make_client() as client:
            res = await client.get("/api/voices/meta/languages")
            assert res.status_code == 200
            languages = res.json()
            codes = [l["code"] for l in languages]
            assert "te" in codes  # Telugu
            assert "en" in codes  # English
            assert "hi" in codes  # Hindi

    asyncio.run(_test())


def test_short_audio_sample_validation(tmp_path):
    async def _test():
        async with make_client() as client:
            # Register user
            email = f"short_{os.urandom(4).hex()}@example.com"
            r = await client.post("/api/auth/register", json={"email": email, "password": "Pass123!456", "full_name": "Short Sample Tester"})
            token = r.json()["access_token"]

            # Create a 1.5 second test WAV file using ffmpeg
            sample_file = tmp_path / "short_1_5s.wav"
            subprocess.run([
                "ffmpeg", "-y", "-f", "lavfi",
                "-i", "sine=frequency=440:duration=1.5",
                str(sample_file)
            ], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

            with open(sample_file, "rb") as f:
                file_bytes = f.read()

            res = await client.post(
                "/api/voices/check-short-sample",
                files={"file": ("short_1_5s.wav", file_bytes, "audio/wav")},
                data={"provider": "elevenlabs"},
                headers={"Authorization": f"Bearer {token}"}
            )

            assert res.status_code == 200
            data = res.json()
            assert data["duration_seconds"] <= 2.0
            assert data["supported_for_instant_cloning"] is False
            assert data["can_proceed"] is False
            assert "too short" in data["message"].lower() or "insufficient" in data["quality_rating"].lower()
            assert "recommendation" in data

    asyncio.run(_test())


def test_voice_cloning_and_multilingual_tts(tmp_path):
    async def _test():
        async with make_client() as client:
            # Register user
            email = f"cloner_{os.urandom(4).hex()}@example.com"
            r = await client.post("/api/auth/register", json={"email": email, "password": "Pass123!456", "full_name": "Cloner Tester"})
            token = r.json()["access_token"]

            # Generate a realistic 6-second voice sample
            sample_wav = tmp_path / "voice_sample.wav"
            subprocess.run([
                "ffmpeg", "-y", "-f", "lavfi",
                "-i", "aevalsrc='0.6*sin(2*PI*320*t)*max(0,sin(2*PI*3*t))':s=44100:d=6.0",  # syllable-like (speech detector rejects flat tones)
                str(sample_wav)
            ], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

            # 1. Upload audio
            with open(sample_wav, "rb") as f:
                file_bytes = f.read()

            upload_res = await client.post(
                "/api/voices/upload",
                files={"file": ("voice_sample.wav", file_bytes, "audio/wav")},
                headers={"Authorization": f"Bearer {token}"}
            )
            assert upload_res.status_code == 200
            audio_path = upload_res.json()["file_path"]

            # 2. Clone voice with consent - first test strict validation when provider is elevenlabs without key
            from backend.app.config import settings
            orig_key = settings.ELEVENLABS_API_KEY
            settings.ELEVENLABS_API_KEY = ""
            try:
                fail_clone = await client.post(
                    "/api/voices/clone",
                    data={
                        "voice_name": "Ravi Test Voice",
                        "description": "Studio narrator voice",
                        "audio_file_path": audio_path,
                        "provider_name": "elevenlabs",
                        "consent_type": "owner_declaration",
                        "declaration_text": "I hereby declare that I am the sole owner of this voice and authorize cloning."
                    },
                    headers={"Authorization": f"Bearer {token}"}
                )
                assert fail_clone.status_code == 400
                assert "ElevenLabs API Key is not configured" in fail_clone.json()["detail"]
            finally:
                settings.ELEVENLABS_API_KEY = orig_key

            # Now clone with provider_name="sandbox" for automated offline test run
            clone_res = await client.post(
                "/api/voices/clone",
                data={
                    "voice_name": "Ravi Test Voice",
                    "description": "Studio narrator voice",
                    "audio_file_path": audio_path,
                    "provider_name": "sandbox",
                    "consent_type": "owner_declaration",
                    "declaration_text": "I hereby declare that I am the sole owner of this voice and authorize cloning."
                },
                headers={"Authorization": f"Bearer {token}"}
            )
            assert clone_res.status_code == 200
            voice = clone_res.json()
            voice_id = voice["id"]
            assert voice["voice_name"] == "Ravi Test Voice"
            assert "te" in voice["supported_languages"]
            assert "en" in voice["supported_languages"]
            assert "hi" in voice["supported_languages"]

            # 3. Generate Multilingual Speech (Telugu)
            tts_te = await client.post(
                "/api/tts/generate",
                json={
                    "voice_profile_id": voice_id,
                    "input_text": "నమస్కారం, ఇది క్లోన్ చేయబడిన స్వరం ద్వారా తెలుగులో రూపొందించబడిన ఆడియో.",
                    "language": "te",
                    "title": "Telugu Welcome Speech"
                },
                headers={"Authorization": f"Bearer {token}"}
            )
            assert tts_te.status_code == 200
            te_data = tts_te.json()
            assert te_data["language"] == "te"
            assert te_data["audio_url"].endswith(".mp3")
            assert te_data["duration"] > 0

            # 4. Generate Speech (Hindi) using the same voice profile!
            tts_hi = await client.post(
                "/api/tts/generate",
                json={
                    "voice_profile_id": voice_id,
                    "input_text": "नमस्ते, यह मेरी क्लोन की गई आवाज में हिंदी में तैयार किया गया भाषण है।",
                    "language": "hi",
                    "title": "Hindi Welcome Speech"
                },
                headers={"Authorization": f"Bearer {token}"}
            )
            assert tts_hi.status_code == 200
            hi_data = tts_hi.json()
            assert hi_data["language"] == "hi"

            # 5. Check TTS history
            hist_res = await client.get("/api/tts/history", headers={"Authorization": f"Bearer {token}"})
            assert hist_res.status_code == 200
            history = hist_res.json()
            assert len(history) >= 2

            # 6. Verify credits deducted
            cred_res = await client.get("/api/credits", headers={"Authorization": f"Bearer {token}"})
            assert cred_res.status_code == 200
            assert cred_res.json()["available_credits"] < 5000

    asyncio.run(_test())


def test_video_voiceover_and_replacement(tmp_path):
    async def _test():
        async with make_client() as client:
            email = f"video_{os.urandom(4).hex()}@example.com"
            r = await client.post("/api/auth/register", json={"email": email, "password": "Pass123!456", "full_name": "Video Tester"})
            token = r.json()["access_token"]

            # Create dummy 4-second video file with audio
            vid_file = tmp_path / "test_video.mp4"
            subprocess.run([
                "ffmpeg", "-y",
                "-f", "lavfi", "-i", "color=c=blue:s=640x360:d=4",
                "-f", "lavfi", "-i", "sine=frequency=400:duration=4",
                "-c:v", "libx264", "-pix_fmt", "yuv420p",
                "-c:a", "aac",
                str(vid_file)
            ], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

            # 1. Upload video
            with open(vid_file, "rb") as f:
                vid_bytes = f.read()

            vid_res = await client.post(
                "/api/video/upload",
                files={"file": ("test_video.mp4", vid_bytes, "video/mp4")},
                data={"title": "Demo Presentation Video"},
                headers={"Authorization": f"Bearer {token}"}
            )
            assert vid_res.status_code == 200
            project_id = vid_res.json()["project_id"]

            # 2. Transcribe
            trans_res = await client.post(
                "/api/video/transcribe",
                data={"project_id": project_id},
                headers={"Authorization": f"Bearer {token}"}
            )
            assert trans_res.status_code == 200
            trans_data = trans_res.json()
            assert len(trans_data["segments"]) > 0

            # 3. Translate segments to Telugu
            translate_res = await client.post(
                "/api/video/translate",
                json={
                    "project_id": project_id,
                    "source_language": "en",
                    "target_language": "te",
                    "segments": trans_data["segments"]
                },
                headers={"Authorization": f"Bearer {token}"}
            )
            assert translate_res.status_code == 200
            translated_segs = translate_res.json()["segments"]
            assert len(translated_segs) > 0

            # 4. Create Voice Profile to replace/dub with
            voice_wav = tmp_path / "actor_voice.wav"
            subprocess.run([
                "ffmpeg", "-y", "-f", "lavfi",
                "-i", "aevalsrc='0.6*sin(2*PI*350*t)*max(0,sin(2*PI*3*t))':s=44100:d=5.0",  # syllable-like (speech detector rejects flat tones)
                str(voice_wav)
            ], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

            with open(voice_wav, "rb") as f:
                v_bytes = f.read()

            u_res = await client.post(
                "/api/voices/upload",
                files={"file": ("actor.wav", v_bytes, "audio/wav")},
                headers={"Authorization": f"Bearer {token}"}
            )
            audio_path = u_res.json()["file_path"]

            clone_res = await client.post(
                "/api/voices/clone",
                data={
                    "voice_name": "Video Voiceover Voice",
                    "audio_file_path": audio_path,
                    "provider_name": "sandbox",
                    "consent_type": "owner_declaration",
                    "declaration_text": "I authorize this voice cloning for video narration replacement."
                },
                headers={"Authorization": f"Bearer {token}"}
            )
            voice_id = clone_res.json()["id"]

            # 5. Mode A: Replace Narration
            replace_res = await client.post(
                "/api/video/replace-narration",
                json={
                    "project_id": project_id,
                    "voice_profile_id": voice_id,
                    "replacement_text": "This is the replacement narration synchronized with the original video.",
                    "language": "en",
                    "mix_background_audio": True,
                    "background_volume": 0.2,
                    "voice_volume": 1.0
                },
                headers={"Authorization": f"Bearer {token}"}
            )
            assert replace_res.status_code == 200
            rep_data = replace_res.json()
            assert rep_data["status"] == "completed"
            assert rep_data["final_video_url"].endswith(".mp4")

    asyncio.run(_test())


def test_settings_and_sync_api(tmp_path):
    async def _test():
        async with make_client() as client:
            email = f"settings_{os.urandom(4).hex()}@example.com"
            r = await client.post("/api/auth/register", json={"email": email, "password": "Pass123!456", "full_name": "Settings Tester"})
            token = r.json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}

            # Application settings are admin-only
            a = await client.post("/api/auth/login", json={"email": "admin-test@example.com", "password": "admin-test-pw"})
            admin_headers = {"Authorization": "Bearer " + a.json()["access_token"]}

            # 1. Get settings
            s_res = await client.get("/api/settings", headers=admin_headers)
            assert s_res.status_code == 200
            s_data = s_res.json()
            assert "elevenlabs_api_key_configured" in s_data
            assert "provider" in s_data

            # 2. Test Key with empty/invalid key
            test_res = await client.post("/api/settings/test-key", json={"api_key": "invalid_test_key_12345"}, headers=admin_headers)
            assert test_res.status_code == 200
            t_data = test_res.json()
            assert t_data["valid"] is False

            # 3. Create a sandbox voice to test sync
            voice_wav = tmp_path / "sync_sample.wav"
            subprocess.run([
                "ffmpeg", "-y", "-f", "lavfi",
                "-i", "aevalsrc='0.6*sin(2*PI*300*t)*max(0,sin(2*PI*3*t))':s=44100:d=6.0",  # syllable-like (speech detector rejects flat tones)
                str(voice_wav)
            ], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

            with open(voice_wav, "rb") as f:
                v_bytes = f.read()

            u_res = await client.post(
                "/api/voices/upload",
                files={"file": ("sync_test.wav", v_bytes, "audio/wav")},
                headers=headers
            )
            audio_path = u_res.json()["file_path"]

            clone_res = await client.post(
                "/api/voices/clone",
                data={
                    "voice_name": "Sync Demo Voice",
                    "audio_file_path": audio_path,
                    "provider_name": "sandbox",
                    "consent_type": "owner_declaration",
                    "declaration_text": "I authorize this voice cloning for sync testing."
                },
                headers=headers
            )
            voice_id = clone_res.json()["id"]

            # 4. Attempt sync to ElevenLabs without valid key - should return 400 Bad Request
            orig_key = settings.ELEVENLABS_API_KEY
            settings.ELEVENLABS_API_KEY = ""
            try:
                sync_res = await client.post(f"/api/voices/{voice_id}/sync?target_provider=elevenlabs", headers=headers)
                assert sync_res.status_code == 400
                assert "ElevenLabs API Key is not configured" in sync_res.json()["detail"]
            finally:
                settings.ELEVENLABS_API_KEY = orig_key

    asyncio.run(_test())



# ---------------------------------------------------------------------------
# Regression tests for the voice-cloning pipeline fix
# ---------------------------------------------------------------------------

async def _register(client, prefix):
    email = f"{prefix}_{os.urandom(4).hex()}@example.com"
    r = await client.post("/api/auth/register", json={"email": email, "password": "Pass123!456", "full_name": prefix})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}, r.json()["user"]["id"]


def _insert_profile(user_id, provider, provider_voice_id, status="ready"):
    from backend.app.database import SessionLocal
    from backend.app.models.voice import VoiceProfile
    db = SessionLocal()
    try:
        v = VoiceProfile(user_id=user_id, voice_name="Legacy", provider=provider,
                         provider_voice_id=provider_voice_id, supported_languages=["en"], status=status)
        db.add(v)
        db.commit()
        return v.id
    finally:
        db.close()


def test_legacy_free_neural_profile_is_never_synthesized():
    """The old engine played a stock Edge voice. Such profiles must error, not play a default voice."""
    async def _test():
        async with make_client() as client:
            headers, uid = await _register(client, "legacy")
            vid = _insert_profile(uid, "free_neural", "free_voice_abc123")
            res = await client.post(f"/api/voices/{vid}/preview", headers=headers)
            assert res.status_code == 409
            assert "did not clone" in res.json()["detail"]
            tts = await client.post("/api/tts/generate", headers=headers,
                                    json={"voice_profile_id": vid, "input_text": "hello", "language": "en"})
            assert tts.status_code == 409
            listed = (await client.get("/api/voices", headers=headers)).json()
            assert listed[0]["is_genuine_clone"] is False
    asyncio.run(_test())


def test_sandbox_voice_blocked_outside_test_mode(monkeypatch):
    async def _test():
        async with make_client() as client:
            headers, uid = await _register(client, "sbx")
            vid = _insert_profile(uid, "sandbox", "sandbox_voice_x")
            monkeypatch.setattr(settings, "ALLOW_SANDBOX_PROVIDER", False)
            res = await client.post(f"/api/voices/{vid}/preview", headers=headers)
            assert res.status_code == 409
            assert "SANDBOX" in res.json()["detail"]
    asyncio.run(_test())


def test_clone_rejects_paths_outside_voice_storage():
    async def _test():
        async with make_client() as client:
            headers, _ = await _register(client, "path")
            res = await client.post("/api/voices/clone", headers=headers, data={
                "voice_name": "x", "audio_file_path": os.path.abspath(__file__), "provider_name": "sandbox",
                "declaration_text": "I own this voice and authorize cloning."})
            assert res.status_code == 400
    asyncio.run(_test())


def test_clone_rejects_silence():
    async def _test():
        async with make_client() as client:
            headers, _ = await _register(client, "silence")
            wav = os.path.join(_TEST_ROOT, "silence.wav")
            subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "8", wav],
                           check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            with open(wav, "rb") as f:
                up = await client.post("/api/voices/upload", headers=headers,
                                       files={"file": ("silence.wav", f.read(), "audio/wav")})
            res = await client.post("/api/voices/clone", headers=headers, data={
                "voice_name": "Silent", "audio_file_path": up.json()["file_path"], "provider_name": "sandbox",
                "declaration_text": "I own this voice and authorize cloning."})
            assert res.status_code == 422
            assert "speech" in res.json()["detail"].lower()
    asyncio.run(_test())


# ---- ElevenLabs provider contract tests (HTTP mocked, no network) ----

def _tone_mp3(freq):
    out = os.path.join(_TEST_ROOT, f"tone_{freq}.mp3")
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"sine=frequency={freq}:duration=0.5", out],
                   check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    with open(out, "rb") as f:
        return f.read()


def _mock_elevenlabs(monkeypatch, handler):
    import backend.app.services.voice_providers.elevenlabs as el
    real = _REAL_ASYNC_CLIENT  # captured at import; never a previously patched lambda
    monkeypatch.setattr(el.httpx, "AsyncClient",
                        lambda *a, **kw: real(transport=httpx.MockTransport(handler), timeout=kw.get("timeout")))


def test_elevenlabs_clone_submits_real_audio_and_verifies(monkeypatch, tmp_path):
    from backend.app.services.voice_providers.elevenlabs import ElevenLabsProvider
    audio = tmp_path / "me.mp3"
    audio.write_bytes(b"ID3-real-recording-bytes")
    seen = {}

    def handler(request):
        if request.method == "POST" and request.url.path == "/v1/voices/add":
            seen["body"] = request.content
            return httpx.Response(200, json={"voice_id": "cloned123"})
        if request.method == "GET" and request.url.path == "/v1/voices/cloned123":
            return httpx.Response(200, json={"voice_id": "cloned123", "category": "cloned"})
        return httpx.Response(500)

    _mock_elevenlabs(monkeypatch, handler)
    vid = asyncio.run(ElevenLabsProvider("k").create_voice("Shashi", str(audio)))
    assert vid == "cloned123"
    assert b"ID3-real-recording-bytes" in seen["body"]


def test_elevenlabs_missing_permission_is_reported(monkeypatch, tmp_path):
    from backend.app.services.voice_providers.elevenlabs import ElevenLabsProvider
    from backend.app.services.voice_providers.errors import ProviderAuthError
    audio = tmp_path / "me.mp3"
    audio.write_bytes(b"x")
    _mock_elevenlabs(monkeypatch, lambda r: httpx.Response(401, json={"detail": {
        "status": "missing_permissions", "message": "missing the permission voices_write"}}))
    with pytest.raises(ProviderAuthError, match="Voices: Write"):
        asyncio.run(ElevenLabsProvider("k").create_voice("x", str(audio)))


def test_elevenlabs_telugu_uses_capable_model_and_same_voice_for_every_chunk(monkeypatch):
    import json as _json
    from backend.app.services.voice_providers.elevenlabs import ElevenLabsProvider
    calls = []
    tones = [_tone_mp3(300), _tone_mp3(500), _tone_mp3(700)]

    def handler(request):
        calls.append((request.url.path, _json.loads(request.content)))
        return httpx.Response(200, content=tones[min(len(calls) - 1, 2)], headers={"content-type": "audio/mpeg"})

    _mock_elevenlabs(monkeypatch, handler)
    prov = ElevenLabsProvider("k", model_id="eleven_multilingual_v2")  # no Telugu support
    sentence = "ఇది ఒక పొడవైన తెలుగు వాక్యం, ఇది చంక్‌లుగా విభజించబడాలి. "
    text = sentence * 120  # ~7000 chars -> several chunks
    audio = asyncio.run(prov.generate_speech("cloned123", text, "te"))

    assert len(calls) >= 3
    for path, body in calls:
        assert path == "/v1/text-to-speech/cloned123"
        assert body["model_id"] == "eleven_v4"
        assert body["language_code"] == "te"
        assert body["seed"] == calls[0][1]["seed"]
    joined = "".join(b["text"] for _, b in calls).replace(" ", "")
    assert joined == text.replace(" ", "")  # nothing lost, order preserved
    assert len(audio) > max(len(t) for t in tones)


def test_elevenlabs_deleted_voice_is_reported(monkeypatch):
    from backend.app.services.voice_providers.elevenlabs import ElevenLabsProvider
    from backend.app.services.voice_providers.errors import ProviderVoiceNotFoundError
    _mock_elevenlabs(monkeypatch, lambda r: httpx.Response(404, json={"detail": {
        "status": "voice_not_found", "message": "A voice with the voice_id gone was not found."}}))
    with pytest.raises(ProviderVoiceNotFoundError):
        asyncio.run(ElevenLabsProvider("k").generate_speech("gone", "hello", "en"))


# ---- OmniVoice local provider contract tests (engine mocked, no model needed) ----

def _mock_engine(monkeypatch, handler):
    import backend.app.services.voice_providers.omnivoice_local as ov
    real = _REAL_ASYNC_CLIENT  # captured at import; never a previously patched lambda
    monkeypatch.setattr(ov.httpx, "AsyncClient",
                        lambda *a, **kw: real(transport=httpx.MockTransport(handler), timeout=kw.get("timeout")))


def _tone_wav():
    out = os.path.join(_TEST_ROOT, "engine_out.wav")
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=220:duration=1", "-ar", "24000", out],
                   check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    with open(out, "rb") as f:
        return f.read()


def test_omnivoice_clone_sends_recording_and_verifies(monkeypatch, tmp_path):
    import json as _json
    from backend.app.services.voice_providers.omnivoice_local import OmniVoiceLocalProvider
    audio = tmp_path / "me.mp3"
    audio.write_bytes(b"x")
    seen = {}

    def handler(request):
        if request.method == "POST" and request.url.path == "/voices":
            seen.update(_json.loads(request.content))
            return httpx.Response(200, json={"voice_id": seen["voice_id"], "reference_seconds": 12.0,
                                             "source_seconds": 142.0, "reference_text": "namaskaram"})
        if request.method == "GET" and request.url.path.startswith("/voices/omni_"):
            return httpx.Response(200, json={"voice_id": request.url.path.split("/")[-1], "category": "cloned"})
        return httpx.Response(500)

    _mock_engine(monkeypatch, handler)
    vid = asyncio.run(OmniVoiceLocalProvider("http://engine").create_voice("Shashi", str(audio)))
    assert vid.startswith("omni_") and seen["voice_id"] == vid
    assert seen["audio_path"] == os.path.abspath(str(audio))


def test_omnivoice_synthesis_uses_saved_voice_and_returns_mp3(monkeypatch):
    import json as _json
    from backend.app.services.voice_providers.omnivoice_local import OmniVoiceLocalProvider
    wav, calls = _tone_wav(), []

    def handler(request):
        calls.append(_json.loads(request.content))
        return httpx.Response(200, content=wav, headers={"content-type": "audio/wav", "X-Chunks": "1"})

    _mock_engine(monkeypatch, handler)
    mp3 = asyncio.run(OmniVoiceLocalProvider("http://engine").generate_speech("omni_abc123abc123", "నమస్కారం", "te"))
    assert calls[0]["voice_id"] == "omni_abc123abc123" and calls[0]["language"] == "te"
    assert mp3[:3] == b"ID3" or mp3[:2] == b"\xff\xfb"


def test_omnivoice_missing_voice_and_engine_down(monkeypatch):
    from backend.app.services.voice_providers.omnivoice_local import OmniVoiceLocalProvider
    from backend.app.services.voice_providers.errors import ProviderVoiceNotFoundError, VoiceProviderError
    _mock_engine(monkeypatch, lambda r: httpx.Response(404, json={"detail": "not found"}))
    with pytest.raises(ProviderVoiceNotFoundError):
        asyncio.run(OmniVoiceLocalProvider("http://engine").generate_speech("omni_abc123abc123", "hi", "en"))

    def down(request):
        raise httpx.ConnectError("refused")
    _mock_engine(monkeypatch, down)
    with pytest.raises(VoiceProviderError, match="start_voice_engine.bat"):
        asyncio.run(OmniVoiceLocalProvider("http://engine").generate_speech("omni_abc123abc123", "hi", "en"))


# ---- Video audio-track mixing ----

def _probe(path):
    import json as _json
    out = subprocess.run(["ffprobe", "-v", "quiet", "-print_format", "json", "-show_streams", "-show_format", path],
                         capture_output=True, text=True).stdout
    d = _json.loads(out)
    return float(d["format"]["duration"]), {s["codec_type"] for s in d["streams"]}


def test_video_track_mixing_and_full_length(tmp_path):
    async def _test():
        async with make_client() as client:
            headers, _ = await _register(client, "mix")
            vid = tmp_path / "long.mp4"
            subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=blue:s=320x240:d=12",
                            "-f", "lavfi", "-i", "sine=frequency=500:duration=12", "-c:v", "libx264",
                            "-pix_fmt", "yuv420p", "-c:a", "aac", str(vid)], check=True, capture_output=True)
            with open(vid, "rb") as f:
                pid = (await client.post("/api/video/upload", headers=headers,
                                         files={"file": ("long.mp4", f.read(), "video/mp4")})).json()["project_id"]
            wav = tmp_path / "v.wav"
            subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i",
                            "aevalsrc='0.6*sin(2*PI*200*t)*max(0,sin(2*PI*3*t))':s=44100:d=6", str(wav)],
                           check=True, capture_output=True)
            with open(wav, "rb") as f:
                ap = (await client.post("/api/voices/upload", headers=headers,
                                        files={"file": ("v.wav", f.read(), "audio/wav")})).json()["file_path"]
            voice_id = (await client.post("/api/voices/clone", headers=headers, data={
                "voice_name": "Mix", "audio_file_path": ap, "provider_name": "sandbox",
                "declaration_text": "I own this voice and authorize cloning."})).json()["id"]

            # Short narration (~2 s) over a 12 s video must NOT truncate the video
            r = (await client.post("/api/video/replace-narration", headers=headers, json={
                "project_id": pid, "voice_profile_id": voice_id, "replacement_text": "Short line.",
                "language": "en", "mix_background_audio": True})).json()
            assert r["narration_audio_url"] and r["original_audio_url"]
            final = os.path.join(settings.STORAGE_DIR, r["final_video_url"].replace("/api/media/", ""))
            dur, streams = _probe(final)
            assert abs(dur - 12.0) < 0.6, f"video truncated to {dur}s"
            assert streams == {"video", "audio"}

            for orig, narr, expect_audio in [(False, True, True), (True, False, True), (False, False, False), (True, True, True)]:
                m = await client.post("/api/video/remix", headers=headers, json={
                    "project_id": pid, "include_original": orig, "include_narration": narr})
                assert m.status_code == 200, m.text
                out = os.path.join(settings.STORAGE_DIR, m.json()["final_video_url"].replace("/api/media/", ""))
                dur, streams = _probe(out)
                assert abs(dur - 12.0) < 0.6
                assert ("audio" in streams) == expect_audio, (orig, narr, streams)

            proj = (await client.get(f"/api/video/projects/{pid}", headers=headers)).json()
            assert proj["narration_audio_url"] and proj["original_audio_url"] and proj["final_video_url"]
    asyncio.run(_test())


# ---- Narration correctness regressions ----

SCRIPT = ("Thoroughly audit the entire Prep365.ai application, including every page, button, link, form, feature, "
          "dashboard, workflow, and user role. Test all functionality end to end, identify UI issues, broken features, "
          "errors, and security problems. Do not modify or deploy anything without my approval.")


def test_script_verification_rejects_the_real_broken_export():
    from backend.app.services.narration_pipeline import verify_script
    # What the MEGA export actually said (6.6 s for a ~25 s script):
    bad = verify_script(SCRIPT, "Including every page. When the chikiti test, you really need to delay.")
    assert bad["passed"] is False and bad["sentences_spoken"] < bad["sentences_total"]
    good = verify_script(SCRIPT, SCRIPT.replace("Prep365.ai", "Prep 365 AI").replace(",", ""))
    assert good["passed"] is True and not good["missing_sentences"]
    one_missing = verify_script(SCRIPT, SCRIPT.rsplit(".", 2)[0])
    assert one_missing["passed"] is False and one_missing["missing_sentences"]


def test_transcript_validator_catches_whisper_loop():
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "robust_asr", os.path.join(os.path.dirname(__file__), "..", "..", "voice_engine", "robust_asr.py"))
    R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
    loop = "King Nag is the same thing. " + "He is the same thing. " * 70
    assert R.validate_transcript(loop, 8.82)[0] is False
    assert R.validate_transcript("code review agent i built for a practical exercise", 4.0)[0] is True
    assert R.validate_transcript("a b c d e f g he is the same thing he is the same thing he is the same thing", 5.0)[0] is False


def test_long_narration_extends_video_instead_of_cutting(tmp_path):
    from backend.app.services.video_service import VideoService
    vid, narr, out = tmp_path / "v.mp4", tmp_path / "n.mp3", tmp_path / "o.mp4"
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=red:s=320x240:d=5", "-f", "lavfi", "-i",
                    "sine=frequency=300:duration=5", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(vid)],
                   check=True, capture_output=True)
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=500:duration=9", str(narr)],
                   check=True, capture_output=True)
    r = VideoService.render_mix(str(vid), str(out), narration_audio_path=str(narr), include_narration=True,
                                fit_mode="extend")
    info = VideoService.verify_mp4(str(out), expect_audio=True)
    assert r["extended_by"] > 3.5 and info["duration"] >= 9.0, (r, info)
    r2 = VideoService.render_mix(str(vid), str(out), narration_audio_path=str(narr), include_narration=True,
                                 fit_mode="trim")
    assert r2["extended_by"] == 0 and abs(VideoService.verify_mp4(str(out), True)["duration"] - 5.0) < 0.3


def test_replace_narration_job_runs_to_completion(tmp_path):
    """The UI's job endpoint must actually run (it previously failed: no event loop in a sync endpoint)."""
    async def _test():
        async with make_client() as client:
            headers, _ = await _register(client, "job")
            vid = tmp_path / "j.mp4"
            subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=blue:s=320x240:d=6", "-f", "lavfi", "-i",
                            "sine=frequency=500:duration=6", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                            str(vid)], check=True, capture_output=True)
            with open(vid, "rb") as f:
                pid = (await client.post("/api/video/upload", headers=headers,
                                         files={"file": ("j.mp4", f.read(), "video/mp4")})).json()["project_id"]
            wav = tmp_path / "v.wav"
            subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i",
                            "aevalsrc='0.6*sin(2*PI*200*t)*max(0,sin(2*PI*3*t))':s=44100:d=6", str(wav)],
                           check=True, capture_output=True)
            with open(wav, "rb") as f:
                ap = (await client.post("/api/voices/upload", headers=headers,
                                        files={"file": ("v.wav", f.read(), "audio/wav")})).json()["file_path"]
            voice_id = (await client.post("/api/voices/clone", headers=headers, data={
                "voice_name": "Actor", "audio_file_path": ap, "provider_name": "sandbox",
                "declaration_text": "I own this voice and authorize cloning."})).json()["id"]
            s = await client.post("/api/video/replace-narration/start", headers=headers, json={
                "project_id": pid, "voice_profile_id": voice_id, "replacement_text": "First line. Second line.",
                "language": "en"})
            assert s.status_code == 200, s.text
            for _ in range(120):
                await asyncio.sleep(0.5)
                j = (await client.get(f"/api/jobs/{s.json()['job_id']}", headers=headers)).json()
                if j["status"] in ("completed", "failed"):
                    break
            assert j["status"] == "completed", j
            meta = j["result_data"]["narration_meta"]
            assert meta["voice_profile_id"] == voice_id and meta["script"] == "First line. Second line."
            assert j["result_data"]["final_video_url"].endswith(".mp4")
    asyncio.run(_test())


def test_remix_same_mix_is_idempotent(tmp_path):
    """Requesting the mix the current MP4 already has must not re-render or delete the playing file."""
    async def _test():
        async with make_client() as client:
            headers, _ = await _register(client, "idem")
            vid = tmp_path / "i.mp4"
            subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=blue:s=320x240:d=5", "-f", "lavfi", "-i",
                            "sine=frequency=500:duration=5", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                            str(vid)], check=True, capture_output=True)
            with open(vid, "rb") as f:
                pid = (await client.post("/api/video/upload", headers=headers,
                                         files={"file": ("i.mp4", f.read(), "video/mp4")})).json()["project_id"]
            wav = tmp_path / "v.wav"
            subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i",
                            "aevalsrc='0.6*sin(2*PI*200*t)*max(0,sin(2*PI*3*t))':s=44100:d=6", str(wav)],
                           check=True, capture_output=True)
            with open(wav, "rb") as f:
                ap = (await client.post("/api/voices/upload", headers=headers,
                                        files={"file": ("v.wav", f.read(), "audio/wav")})).json()["file_path"]
            vid_id = (await client.post("/api/voices/clone", headers=headers, data={
                "voice_name": "A", "audio_file_path": ap, "provider_name": "sandbox",
                "declaration_text": "I own this voice and authorize cloning."})).json()["id"]
            await client.post("/api/video/replace-narration", headers=headers, json={
                "project_id": pid, "voice_profile_id": vid_id, "replacement_text": "Hello there.", "language": "en"})
            mix = dict(include_narration=True, include_music=False, include_original=True,
                       narration_volume=1.0, music_volume=0.3, original_volume=0.5, duck_music=True)
            first = (await client.post("/api/video/remix", headers=headers, json={"project_id": pid, **mix})).json()
            again = (await client.post("/api/video/remix", headers=headers, json={"project_id": pid, **mix})).json()
            assert again.get("unchanged") is True and again["final_video_url"] == first["final_video_url"]
            path = os.path.join(settings.STORAGE_DIR, first["final_video_url"].replace("/api/media/", ""))
            assert os.path.exists(path)
    asyncio.run(_test())


def test_verifier_catches_garbled_repeat_and_missing_space():
    from backend.app.services.narration_pipeline import verify_script, split_sentences
    s = ("This is the replacement narration synchronized with the visual presentation."
         "This is the replacement narration synchronized with the visual presentation.")
    assert len(split_sentences(s)) == 2
    assert split_sentences("Audit Prep365.ai now. Done.") == ["Audit Prep365.ai now.", "Done."]
    garbled = ("At this talk of videos, I got a small video because I got the first Vengdadesh and I just got the "
               "narration synchronization replaced with the visual presentation. This is the replacement narration "
               "synchronized with the visual presentation.")
    assert verify_script(s, garbled)["passed"] is False
    assert verify_script(s, s.replace(".This", ". This"))["passed"] is True


def test_script_language_overrides_mismatched_selection():
    from backend.app.services.voice_synthesis import resolve_language
    assert resolve_language("నమస్కారం! ఇది తెలుగు వాక్యం.", "en") == "te"
    assert resolve_language("नमस्ते, यह हिंदी है।", "en") == "hi"
    assert resolve_language("नमस्कार, हे मराठी आहे.", "mr") == "mr"      # Devanagari keeps hi/mr choice
    assert resolve_language("Hello there, this is English.", "en") == "en"
    assert resolve_language("Audit the Prep365.ai app నమస్కారం", "en") == "en"  # mostly Latin: keep choice


# ---- Studio features: upload validation, sections, timing, regeneration, recovery, retries ----

def test_upload_rejects_fake_and_oversized_video(tmp_path, monkeypatch):
    async def _test():
        async with make_client() as client:
            headers, _ = await _register(client, "upl")
            vdir = os.path.join(settings.STORAGE_DIR, "video")
            before = set(os.listdir(vdir)) if os.path.isdir(vdir) else set()
            r = await client.post("/api/video/upload", headers=headers,
                                  files={"file": ("fake.mp4", b"this is not a video" * 100, "video/mp4")})
            assert r.status_code == 400 and "not a readable video" in r.json()["detail"]
            monkeypatch.setattr(settings, "MAX_VIDEO_UPLOAD_SIZE_MB", 1)
            r = await client.post("/api/video/upload", headers=headers,
                                  files={"file": ("big.mp4", os.urandom(2 * 1024 * 1024), "video/mp4")})
            assert r.status_code == 413
            after = set(os.listdir(vdir)) if os.path.isdir(vdir) else set()
            assert after == before, f"partial files left behind: {after - before}"
    asyncio.run(_test())


def test_sections_and_timeline_planning():
    from backend.app.services.narration_pipeline import split_sections, plan_timeline
    s = split_sections("First paragraph. Still first.\n\nSecond paragraph here!\nThird line?")
    assert s == ["First paragraph. Still first.", "Second paragraph here!", "Third line?"]
    long = " ".join(f"Sentence number {i} is here." for i in range(30))
    assert all(len(x) <= 220 for x in split_sections(long)) and "".join(split_sections(long)).replace(" ", "") == long.replace(" ", "")
    t = plan_timeline([2.0, 3.0, 1.0], offset=1.0, gap=0.5, requested_starts=[None, 2.0, 10.0])
    assert t[0]["start"] == 1.0
    assert t[1]["start"] == 3.5 and t[1]["adjusted"] is True      # 2.0 would overlap section 1 -> pushed
    assert t[2]["start"] == 10.0 and t[2]["adjusted"] is False


def test_sections_timing_and_single_section_regeneration(tmp_path):
    async def _test():
        async with make_client() as client:
            headers, _ = await _register(client, "sec")
            vid = tmp_path / "s.mp4"
            subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=blue:s=320x240:d=20", "-f", "lavfi", "-i",
                            "sine=frequency=500:duration=20", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                            str(vid)], check=True, capture_output=True)
            with open(vid, "rb") as f:
                up = (await client.post("/api/video/upload", headers=headers,
                                        files={"file": ("s.mp4", f.read(), "video/mp4")})).json()
            assert up["media_info"]["width"] == 320 and up["media_info"]["has_audio"] is True
            pid = up["project_id"]
            wav = tmp_path / "v.wav"
            subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i",
                            "aevalsrc='0.6*sin(2*PI*200*t)*max(0,sin(2*PI*3*t))':s=44100:d=6", str(wav)],
                           check=True, capture_output=True)
            with open(wav, "rb") as f:
                ap = (await client.post("/api/voices/upload", headers=headers,
                                        files={"file": ("v.wav", f.read(), "audio/wav")})).json()["file_path"]
            voice_id = (await client.post("/api/voices/clone", headers=headers, data={
                "voice_name": "Narrator", "audio_file_path": ap, "provider_name": "sandbox",
                "declaration_text": "I own this voice and authorize cloning."})).json()["id"]
            r = await client.post("/api/video/replace-narration", headers=headers, json={
                "project_id": pid, "voice_profile_id": voice_id, "language": "en", "speed": 1.1,
                "replacement_text": "Opening section words here.\n\nClosing section words here."})
            assert r.status_code == 200, r.text
            meta = r.json()["narration_meta"]
            assert len(meta["sections"]) == 2 and all("file" not in s for s in meta["sections"])
            assert all(s["audio_url"] for s in meta["sections"])

            t = await client.post(f"/api/video/projects/{pid}/timing", headers=headers,
                                  json={"start_offset": 2.0, "section_gap": 1.0})
            assert t.status_code == 200, t.text
            s0, s1 = t.json()["narration_meta"]["sections"]
            assert s0["start"] == 2.0 and abs(s1["start"] - (s0["end"] + 1.0)) < 0.01

            g = await client.post(f"/api/video/projects/{pid}/sections/1/regenerate", headers=headers,
                                  json={"text": "Edited closing words."})
            assert g.status_code == 200, g.text
            for _ in range(120):
                await asyncio.sleep(0.5)
                j = (await client.get(f"/api/jobs/{g.json()['job_id']}", headers=headers)).json()
                if j["status"] in ("completed", "failed"):
                    break
            assert j["status"] == "completed", j
            m = j["result_data"]["narration_meta"]
            assert m["sections"][1]["text"] == "Edited closing words."
            assert m["sections"][0]["text"] == "Opening section words here."
            proj = (await client.get(f"/api/video/projects/{pid}", headers=headers)).json()
            assert proj["narration_draft"]["script"].startswith("Opening") and proj["media_info"]["width"] == 320
    asyncio.run(_test())


def test_interrupted_jobs_are_recovered_on_startup():
    from backend.app.database import SessionLocal
    from backend.app.models.job import GenerationJob
    from backend.app.services.maintenance import recover_interrupted_jobs
    db = SessionLocal()
    try:
        users = db.execute(__import__("sqlalchemy").text("select id from users limit 1")).fetchone()
        job = GenerationJob(user_id=users[0], job_type="video_replace", status="processing", progress=40)
        db.add(job); db.commit(); jid = job.id
    finally:
        db.close()
    recover_interrupted_jobs(SessionLocal)
    db = SessionLocal()
    try:
        j = db.query(GenerationJob).filter(GenerationJob.id == jid).first()
        assert j.status == "failed" and "restart" in j.error_message
    finally:
        db.close()


def test_elevenlabs_retries_rate_limits(monkeypatch):
    from backend.app.services.voice_providers.elevenlabs import ElevenLabsProvider
    calls = []
    tone = _tone_mp3(400)

    def handler(request):
        calls.append(1)
        if len(calls) < 3:
            return httpx.Response(429, headers={"retry-after": "0"}, json={"detail": {"status": "rate_limited"}})
        return httpx.Response(200, content=tone, headers={"content-type": "audio/mpeg"})

    _mock_elevenlabs(monkeypatch, handler)
    audio = asyncio.run(ElevenLabsProvider("k").generate_speech("v1", "hello there", "en"))
    assert len(calls) == 3 and len(audio) > 0


def test_closing_quote_does_not_fail_verification_and_directions_are_not_spoken():
    from backend.app.services.narration_pipeline import split_sections, split_sentences, strip_directions, verify_script
    script = ('"Welcome back to Prep365!\n\nIn this video, we\'ll explore three useful features of Prep365: Recordings, '
              'Score Predictor, and Leaderboard.\n\nLet\'s understand how to use each feature and how they can help '
              'improve your SAT preparation."\n\nVisual: Show the Prep365 logo, dashboard, and the three feature names.')
    narration, notes = strip_directions(script)
    assert notes == ["Visual: Show the Prep365 logo, dashboard, and the three feature names."]
    secs = split_sections(narration)
    assert len(secs) == 3 and "Visual" not in " ".join(secs)
    # The real failure: a perfect take of section 3 was rejected because the closing quote became a "sentence"
    heard = "Let's understand how to use each feature and how they can help improve your SAT preparation."
    assert verify_script(secs[2], heard)["passed"] is True
    assert split_sentences('He said "stop." Then left.') == ['He said "stop."', 'Then left.']
    assert strip_directions("[B-roll: city at night]\nHello there.\nSFX: whoosh")[1] == ["[B-roll: city at night]", "SFX: whoosh"]
    assert strip_directions("Note the score: it's high.")[1] == []  # "Note the ..." is narration, not a "Note:" line


def test_second_backend_process_does_not_fail_running_jobs(tmp_path, monkeypatch):
    import sys
    """A second process (e.g. start_all.bat clicked twice) must not run startup recovery."""
    from backend.app.services import maintenance
    monkeypatch.setattr(maintenance.settings, "STORAGE_DIR", str(tmp_path))
    monkeypatch.setattr(maintenance, "_primary_lock_handle", None)
    assert maintenance.acquire_primary_lock() is True           # first process becomes the primary
    code = ("import os,sys; sys.path.insert(0, os.getcwd());"
            "from backend.app.config import settings; settings.STORAGE_DIR = sys.argv[1];"
            "from backend.app.services.maintenance import acquire_primary_lock; print(acquire_primary_lock())")
    out = subprocess.run([sys.executable, "-c", code, str(tmp_path)], capture_output=True, text=True,
                         cwd=os.path.join(os.path.dirname(__file__), "..", ".."),
                         env={**os.environ, "PYTHONPATH": os.path.join(os.path.dirname(__file__), "..", "..")}).stdout.strip()
    assert out.endswith("False"), out                           # the second one must not become primary
    maintenance._primary_lock_handle.close()


def test_brand_names_with_digits_match_however_the_recogniser_splits_them():
    from backend.app.services.narration_pipeline import verify_script
    s = '"Welcome back to Prep365!'
    for heard in ("Welcome back to PREP 365.", "Welcome back to Prep365.", "welcome back to prep-365"):
        assert verify_script(s, heard)["passed"] is True, heard
    full = "Test Prep365.ai and the SAT2 score."
    assert verify_script(full, "Test prep 365 AI and the SAT 2 score.")["passed"] is True
    # still catches real garbage
    assert verify_script(s, "Like video clip about something else entirely")["passed"] is False


def test_superseded_export_survives_grace_period_and_is_cleaned_later(tmp_path, monkeypatch):
    """The 404 bug: a re-render deleted the previous export while a browser was still playing it."""
    import time as _time
    from backend.app.services import narration_pipeline as np_, maintenance
    monkeypatch.setattr(maintenance.settings, "STORAGE_DIR", str(tmp_path))
    vdir = tmp_path / "video"; vdir.mkdir()
    old, new, upload = vdir / "narr_old.mp4", vdir / "narr_new.mp4", vdir / "vid_original.mp4"
    for f in (old, new, upload):
        f.write_bytes(b"x")
    np_.remove_replaced(str(old), str(new))
    assert old.exists(), "a just-superseded export must stay available to a player that still holds it"
    from backend.app.database import SessionLocal
    assert maintenance.cleanup_superseded_videos(SessionLocal, max_age_s=3600) == 0      # too recent
    long_ago = _time.time() - 7200
    os.utime(old, (long_ago, long_ago)); os.utime(upload, (long_ago, long_ago))
    assert maintenance.cleanup_superseded_videos(SessionLocal, max_age_s=3600) == 2 - 1   # only narr_old goes
    assert not old.exists() and new.exists() and upload.exists(), "uploads and current exports are never removed"


def test_concurrent_remixes_do_not_delete_each_others_output(tmp_path):
    async def _test():
        async with make_client() as client:
            headers, _ = await _register(client, "race")
            vid = tmp_path / "r.mp4"
            subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=blue:s=320x240:d=5", "-f", "lavfi", "-i",
                            "sine=frequency=500:duration=5", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                            str(vid)], check=True, capture_output=True)
            with open(vid, "rb") as f:
                pid = (await client.post("/api/video/upload", headers=headers,
                                         files={"file": ("r.mp4", f.read(), "video/mp4")})).json()["project_id"]
            wav = tmp_path / "v.wav"
            subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i",
                            "aevalsrc='0.6*sin(2*PI*200*t)*max(0,sin(2*PI*3*t))':s=44100:d=6", str(wav)],
                           check=True, capture_output=True)
            with open(wav, "rb") as f:
                ap = (await client.post("/api/voices/upload", headers=headers,
                                        files={"file": ("v.wav", f.read(), "audio/wav")})).json()["file_path"]
            vid_id = (await client.post("/api/voices/clone", headers=headers, data={
                "voice_name": "R", "audio_file_path": ap, "provider_name": "sandbox",
                "declaration_text": "I own this voice and authorize cloning."})).json()["id"]
            await client.post("/api/video/replace-narration", headers=headers, json={
                "project_id": pid, "voice_profile_id": vid_id, "replacement_text": "Hello there.", "language": "en"})
            base = dict(project_id=pid, include_narration=True, include_music=False, narration_volume=1.0,
                        music_volume=0.3, duck_music=True)
            results = await asyncio.gather(*[
                client.post("/api/video/remix", headers=headers,
                            json={**base, "include_original": i % 2 == 0, "original_volume": 0.1 + 0.1 * i})
                for i in range(4)])
            assert all(r.status_code == 200 for r in results), [r.text for r in results]
            for r in results:  # every URL a client was handed must still be playable
                path = os.path.join(settings.STORAGE_DIR, r.json()["final_video_url"].split("?")[0].replace("/api/media/", ""))
                assert os.path.exists(path), f"{path} was deleted while its URL was in use"
    asyncio.run(_test())


def test_admin_only_settings_and_account_updates():
    async def _test():
        async with make_client() as client:
            # Admin is seeded from ADMIN_EMAIL / ADMIN_PASSWORD; there is no demo account.
            demo = await client.post("/api/auth/login", json={"email": "demo@voiceverse.ai", "password": "DemoPass123!"})
            assert demo.status_code == 401
            r = await client.post("/api/auth/login", json={"email": "admin-test@example.com", "password": "admin-test-pw"})
            assert r.status_code == 200 and r.json()["user"]["is_admin"] is True
            admin_h = {"Authorization": "Bearer " + r.json()["access_token"]}

            email = f"plain_{os.urandom(3).hex()}@example.com"
            r = await client.post("/api/auth/register", json={"email": email, "password": "Plain-pass-1", "full_name": "Plain"})
            assert r.status_code in (200, 201) and r.json()["user"]["is_admin"] is False
            user_h = {"Authorization": "Bearer " + r.json()["access_token"]}

            # Provider / key / database settings: admin only
            assert (await client.get("/api/settings", headers=user_h)).status_code == 403
            assert (await client.post("/api/settings", headers=user_h, json={"provider": "elevenlabs"})).status_code == 403
            assert (await client.post("/api/settings/test-db", headers=user_h, json={"database_url": "sqlite://"})).status_code == 403
            assert (await client.get("/api/settings", headers=admin_h)).status_code == 200

            # Public health reveals no provider details
            h = (await client.get("/api/health")).json()
            assert set(h) == {"status", "service", "version"}

            # Admin changes own email + password (needs current password), then logs in with the new ones
            bad = await client.put("/api/auth/me", headers=admin_h, json={"new_password": "new-secret-1"})
            assert bad.status_code == 400
            ok = await client.put("/api/auth/me", headers=admin_h, json={
                "email": "new-admin@example.com", "current_password": "admin-test-pw", "new_password": "new-secret-1"})
            assert ok.status_code == 200 and ok.json()["email"] == "new-admin@example.com"
            assert (await client.post("/api/auth/login", json={"email": "admin-test@example.com", "password": "admin-test-pw"})).status_code == 401
            assert (await client.post("/api/auth/login", json={"email": "new-admin@example.com", "password": "new-secret-1"})).status_code == 200

            # Re-running start-up never recreates the old admin once an admin exists
            init_db()
            assert (await client.post("/api/auth/login", json={"email": "admin-test@example.com", "password": "admin-test-pw"})).status_code == 401

    asyncio.run(_test())
