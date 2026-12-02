import os
import re
from typing import Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
import httpx
from sqlalchemy import create_engine, text
from backend.app.config import settings
from backend.app.utils.security import require_admin
from backend.app.models.user import User
from backend.app.database import configure_database

router = APIRouter(prefix="/settings", tags=["Settings"])


class SettingsUpdateRequest(BaseModel):
    provider: Optional[str] = None
    elevenlabs_api_key: Optional[str] = None
    elevenlabs_model_id: Optional[str] = None
    supabase_url: Optional[str] = None
    supabase_project_id: Optional[str] = None
    supabase_anon_key: Optional[str] = None
    supabase_service_role_key: Optional[str] = None
    database_url: Optional[str] = None


class TestKeyRequest(BaseModel):
    api_key: str


class TestSupabaseRequest(BaseModel):
    supabase_url: Optional[str] = None
    api_key: str


class TestDatabaseRequest(BaseModel):
    database_url: str


def mask_key(key: str) -> str:
    if not key or len(key) < 8:
        return ""
    return f"{key[:4]}••••••••{key[-4:]}"


def mask_database_url(url: str) -> str:
    if not url:
        return ""
    # Mask password in URL: scheme://user:password@host
    return re.sub(r":([^:@/]+)@", r":••••••••@", url)


def update_env_file(key: str, value: str):
    env_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), ".env")
    if not os.path.exists(env_path):
        env_path = os.path.abspath(".env")

    content = ""
    if os.path.exists(env_path):
        with open(env_path, "r", encoding="utf-8") as f:
            content = f.read()

    pattern = rf"^{re.escape(key)}=.*$"
    replacement = f"{key}={value}"

    if re.search(pattern, content, flags=re.MULTILINE):
        new_content = re.sub(pattern, replacement, content, flags=re.MULTILINE)
    else:
        new_content = content + f"\n{key}={value}\n"

    try:
        with open(env_path, "w", encoding="utf-8") as f:
            f.write(new_content)
    except OSError:
        # Read-only deployment (e.g. Vercel): the new value still applies to this running instance via
        # `settings`, but it cannot be persisted - set it as an environment variable in the host's dashboard.
        pass


async def verify_elevenlabs_key(api_key: str) -> Dict[str, Any]:
    headers = {"xi-api-key": api_key.strip()}
    async with httpx.AsyncClient(timeout=15.0) as client:
        # First, attempt to fetch user info & subscription details
        try:
            res_user = await client.get("https://api.elevenlabs.io/v1/user", headers=headers)
            if res_user.status_code == 200:
                data = res_user.json()
                sub = data.get("subscription", {})
                return {
                    "valid": True,
                    "tier": sub.get("tier", "creator"),
                    "character_count": sub.get("character_count", 0),
                    "character_limit": sub.get("character_limit", 10000),
                    "can_clone_voices": sub.get("can_use_instant_voice_cloning", True),
                }
        except Exception:
            pass

        # If user endpoint lacks user_read permission, verify via voices API
        try:
            res_voices = await client.get("https://api.elevenlabs.io/v1/voices", headers=headers)
            if res_voices.status_code == 200:
                data = res_voices.json()
                voices_list = data.get("voices", [])
                return {
                    "valid": True,
                    "tier": "active key",
                    "character_count": 0,
                    "character_limit": 0,
                    "can_clone_voices": None,
                    "message": (f"ElevenLabs API Key is valid ({len(voices_list)} voices accessible). "
                                "Subscription/cloning permission could not be read because the key lacks "
                                "'User: Read'; cloning will report a clear error if 'Voices: Write' is missing.")
                }
            else:
                detail = res_voices.text
                try:
                    err_json = res_voices.json()
                    detail = err_json.get("detail", {}).get("message", res_voices.text)
                except Exception:
                    pass
                return {
                    "valid": False,
                    "error": f"ElevenLabs authentication failed ({res_voices.status_code}): {detail}"
                }
        except Exception as e:
            return {
                "valid": False,
                "error": f"Could not reach ElevenLabs API: {str(e)}"
            }


async def verify_supabase_connection(supabase_url: str, api_key: str) -> Dict[str, Any]:
    base = supabase_url.rstrip('/')
    headers = {
        "apikey": api_key.strip(),
        "Authorization": f"Bearer {api_key.strip()}"
    }
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            # Try auth settings endpoint (accepts anon and service_role)
            res = await client.get(f"{base}/auth/v1/settings", headers=headers)
            if res.status_code == 200:
                return {"valid": True, "message": "Supabase API connection verified successfully!"}

            # Fallback to REST endpoint
            res2 = await client.get(f"{base}/rest/v1/", headers=headers)
            if res2.status_code in [200, 204]:
                return {"valid": True, "message": "Supabase API connection verified successfully!"}

            return {"valid": False, "error": f"Supabase API returned {res.status_code}: {res.text}"}
        except Exception as e:
            return {"valid": False, "error": f"Could not reach Supabase endpoint: {str(e)}"}


def verify_database_url_connection(db_url: str) -> Dict[str, Any]:
    try:
        connect_args = {}
        if db_url.startswith("sqlite"):
            connect_args = {"check_same_thread": False}
        else:
            connect_args = {"connect_timeout": 5}

        test_engine = create_engine(db_url, connect_args=connect_args)
        with test_engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"valid": True, "message": "Successfully connected to PostgreSQL database!"}
    except Exception as e:
        return {"valid": False, "error": f"Database connection error: {str(e)}"}


@router.get("")
async def get_settings_status(user: User = Depends(require_admin)):
    api_key = settings.ELEVENLABS_API_KEY.strip()
    status_str = "unconfigured"
    user_info = None
    error_msg = None

    if api_key:
        verification = await verify_elevenlabs_key(api_key)
        if verification.get("valid"):
            status_str = "connected"
            user_info = verification
        else:
            status_str = "invalid_key"
            error_msg = verification.get("error")

    db_type = "postgresql" if "postgresql" in settings.DATABASE_URL.lower() else "sqlite"

    return {
        "provider": settings.DEFAULT_VOICE_PROVIDER,
        "elevenlabs_api_key_configured": bool(api_key),
        "elevenlabs_api_key_masked": mask_key(api_key),
        "elevenlabs_model_id": settings.ELEVENLABS_MODEL_ID,
        "connection_status": status_str,
        "user_info": user_info,
        "error_message": error_msg,
        "supabase_url": settings.SUPABASE_URL,
        "supabase_project_id": settings.SUPABASE_PROJECT_ID,
        "supabase_anon_key_configured": bool(settings.SUPABASE_ANON_KEY),
        "supabase_anon_key_masked": mask_key(settings.SUPABASE_ANON_KEY),
        "supabase_service_role_key_configured": bool(settings.SUPABASE_SERVICE_ROLE_KEY),
        "database_type": db_type,
        "database_url_masked": mask_database_url(settings.DATABASE_URL),
        "file_storage": __import__("backend.app.services.supabase_storage", fromlist=["status"]).status(),
    }


@router.post("")
async def update_settings(
    req: SettingsUpdateRequest,
    user: User = Depends(require_admin)
):
    changed = False

    if req.elevenlabs_api_key is not None:
        raw_key = req.elevenlabs_api_key.strip()
        if raw_key:
            # Validate key with ElevenLabs
            verification = await verify_elevenlabs_key(raw_key)
            if not verification.get("valid"):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=verification.get("error", "Invalid ElevenLabs API Key.")
                )
            settings.ELEVENLABS_API_KEY = raw_key
            update_env_file("ELEVENLABS_API_KEY", raw_key)
            changed = True
        else:
            settings.ELEVENLABS_API_KEY = ""
            update_env_file("ELEVENLABS_API_KEY", "")
            changed = True

    if req.provider:
        allowed = {"omnivoice", "elevenlabs"} | ({"sandbox"} if settings.ALLOW_SANDBOX_PROVIDER else set())
        if req.provider not in allowed:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Provider '{req.provider}' cannot clone voices. Supported: {', '.join(sorted(allowed))}."
            )
        settings.DEFAULT_VOICE_PROVIDER = req.provider
        update_env_file("DEFAULT_VOICE_PROVIDER", req.provider)
        changed = True

    if req.elevenlabs_model_id:
        settings.ELEVENLABS_MODEL_ID = req.elevenlabs_model_id
        update_env_file("ELEVENLABS_MODEL_ID", req.elevenlabs_model_id)
        changed = True

    if req.supabase_url:
        settings.SUPABASE_URL = req.supabase_url.strip()
        update_env_file("SUPABASE_URL", settings.SUPABASE_URL)
        changed = True

    if req.supabase_project_id:
        settings.SUPABASE_PROJECT_ID = req.supabase_project_id.strip()
        update_env_file("SUPABASE_PROJECT_ID", settings.SUPABASE_PROJECT_ID)
        changed = True

    if req.supabase_anon_key is not None:
        settings.SUPABASE_ANON_KEY = req.supabase_anon_key.strip()
        update_env_file("SUPABASE_ANON_KEY", settings.SUPABASE_ANON_KEY)
        changed = True

    if req.supabase_service_role_key is not None:
        settings.SUPABASE_SERVICE_ROLE_KEY = req.supabase_service_role_key.strip()
        update_env_file("SUPABASE_SERVICE_ROLE_KEY", settings.SUPABASE_SERVICE_ROLE_KEY)
        changed = True

    if req.database_url is not None and req.database_url.strip():
        new_db_url = req.database_url.strip()
        db_check = verify_database_url_connection(new_db_url)
        if not db_check.get("valid"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=db_check.get("error", "Cannot connect to the provided Database URL.")
            )
        settings.DATABASE_URL = new_db_url
        update_env_file("DATABASE_URL", new_db_url)
        configure_database(new_db_url)
        changed = True

    return {
        "message": "Settings updated successfully.",
        "provider": settings.DEFAULT_VOICE_PROVIDER,
        "elevenlabs_api_key_configured": bool(settings.ELEVENLABS_API_KEY),
        "elevenlabs_api_key_masked": mask_key(settings.ELEVENLABS_API_KEY),
        "elevenlabs_model_id": settings.ELEVENLABS_MODEL_ID,
        "supabase_url": settings.SUPABASE_URL,
        "supabase_project_id": settings.SUPABASE_PROJECT_ID,
        "supabase_anon_key_configured": bool(settings.SUPABASE_ANON_KEY),
        "database_type": "postgresql" if "postgresql" in settings.DATABASE_URL.lower() else "sqlite",
        "database_url_masked": mask_database_url(settings.DATABASE_URL),
    }


@router.post("/test-key")
async def test_key(req: TestKeyRequest, user: User = Depends(require_admin)):
    res = await verify_elevenlabs_key(req.api_key)
    return res


@router.post("/test-supabase")
async def test_supabase(req: TestSupabaseRequest, user: User = Depends(require_admin)):
    target_url = req.supabase_url or settings.SUPABASE_URL
    res = await verify_supabase_connection(target_url, req.api_key)
    return res


@router.post("/test-db")
def test_db_connection(req: TestDatabaseRequest, user: User = Depends(require_admin)):
    return verify_database_url_connection(req.database_url)

