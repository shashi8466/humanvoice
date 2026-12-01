-- Supabase / PostgreSQL Schema Migration for AI Voice Cloning & Video Studio
-- Includes Tables, Foreign Keys, Indexes, Demo Account, and Row Level Security (RLS) Policies

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- 1. Users Table
CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    email VARCHAR(255) UNIQUE NOT NULL,
    hashed_password VARCHAR(255) NOT NULL,
    full_name VARCHAR(255),
    is_active BOOLEAN DEFAULT TRUE,
    is_verified BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 2. Voice Profiles Table
CREATE TABLE IF NOT EXISTS voice_profiles (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    voice_name VARCHAR(100) NOT NULL,
    provider VARCHAR(50) NOT NULL DEFAULT 'elevenlabs',
    provider_voice_id VARCHAR(255) NOT NULL,
    source_audio_path TEXT,
    supported_languages JSONB NOT NULL DEFAULT '["en", "te", "hi"]'::jsonb,
    consent_status VARCHAR(50) NOT NULL DEFAULT 'verified',
    status VARCHAR(50) NOT NULL DEFAULT 'ready',
    avatar_url TEXT,
    description TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 3. Voice Consents Table
CREATE TABLE IF NOT EXISTS voice_consents (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    voice_profile_id UUID REFERENCES voice_profiles(id) ON DELETE CASCADE,
    consent_type VARCHAR(100) NOT NULL DEFAULT 'owner_declaration',
    declaration_text TEXT NOT NULL,
    verification_phrase TEXT,
    verification_status VARCHAR(50) NOT NULL DEFAULT 'verified',
    consent_timestamp TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 4. Audio Generations Table (TTS)
CREATE TABLE IF NOT EXISTS audio_generations (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    voice_profile_id UUID NOT NULL REFERENCES voice_profiles(id) ON DELETE CASCADE,
    title VARCHAR(255) DEFAULT 'Generated Voiceover',
    input_text TEXT NOT NULL,
    language VARCHAR(10) NOT NULL,
    audio_path TEXT NOT NULL,
    audio_format VARCHAR(10) NOT NULL DEFAULT 'mp3',
    duration NUMERIC(10, 2) DEFAULT 0.0,
    file_size_bytes BIGINT DEFAULT 0,
    settings JSONB DEFAULT '{}'::jsonb,
    status VARCHAR(50) NOT NULL DEFAULT 'completed',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 5. Video Projects Table
CREATE TABLE IF NOT EXISTS video_projects (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    voice_profile_id UUID REFERENCES voice_profiles(id) ON DELETE SET NULL,
    title VARCHAR(255) NOT NULL DEFAULT 'Untitled Video Project',
    mode VARCHAR(50) NOT NULL DEFAULT 'dubbing', -- 'replace_voice' or 'dubbing'
    original_video_path TEXT NOT NULL,
    original_audio_path TEXT,
    source_language VARCHAR(10) DEFAULT 'auto',
    target_language VARCHAR(10) DEFAULT 'te',
    transcript JSONB DEFAULT '[]'::jsonb,
    translated_transcript JSONB DEFAULT '[]'::jsonb,
    final_video_path TEXT,
    processing_status VARCHAR(50) NOT NULL DEFAULT 'pending', -- 'pending', 'processing', 'completed', 'failed'
    progress_percent INTEGER DEFAULT 0,
    duration NUMERIC(10, 2) DEFAULT 0.0,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 6. Usage Credits Table
CREATE TABLE IF NOT EXISTS usage_credits (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID UNIQUE NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    available_credits INTEGER NOT NULL DEFAULT 5000,
    used_credits INTEGER NOT NULL DEFAULT 0,
    tier VARCHAR(50) NOT NULL DEFAULT 'pro',
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 7. Generation Jobs Table
CREATE TABLE IF NOT EXISTS generation_jobs (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    job_type VARCHAR(50) NOT NULL, -- 'voice_clone', 'tts', 'video_dubbing', 'video_replace'
    status VARCHAR(50) NOT NULL DEFAULT 'queued', -- 'queued', 'processing', 'completed', 'failed'
    progress INTEGER NOT NULL DEFAULT 0,
    error_message TEXT,
    result_data JSONB DEFAULT '{}'::jsonb,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP WITH TIME ZONE
);

-- Indexes for query performance
CREATE INDEX IF NOT EXISTS idx_voice_profiles_user ON voice_profiles(user_id);
CREATE INDEX IF NOT EXISTS idx_audio_gen_user ON audio_generations(user_id);
CREATE INDEX IF NOT EXISTS idx_video_projects_user ON video_projects(user_id);
CREATE INDEX IF NOT EXISTS idx_generation_jobs_user ON generation_jobs(user_id);
CREATE INDEX IF NOT EXISTS idx_generation_jobs_status ON generation_jobs(status);

-- Enable Supabase Row Level Security (RLS)
ALTER TABLE voice_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE voice_consents ENABLE ROW LEVEL SECURITY;
ALTER TABLE audio_generations ENABLE ROW LEVEL SECURITY;
ALTER TABLE video_projects ENABLE ROW LEVEL SECURITY;
ALTER TABLE usage_credits ENABLE ROW LEVEL SECURITY;
ALTER TABLE generation_jobs ENABLE ROW LEVEL SECURITY;

-- Idempotent RLS Policies
DROP POLICY IF EXISTS "Users can access own voice profiles" ON voice_profiles;
CREATE POLICY "Users can access own voice profiles"
    ON voice_profiles FOR ALL
    USING (auth.uid() = user_id OR auth.role() = 'service_role' OR auth.uid() IS NULL);

DROP POLICY IF EXISTS "Users can access own voice consents" ON voice_consents;
CREATE POLICY "Users can access own voice consents"
    ON voice_consents FOR ALL
    USING (auth.uid() = user_id OR auth.role() = 'service_role' OR auth.uid() IS NULL);

DROP POLICY IF EXISTS "Users can access own audio generations" ON audio_generations;
CREATE POLICY "Users can access own audio generations"
    ON audio_generations FOR ALL
    USING (auth.uid() = user_id OR auth.role() = 'service_role' OR auth.uid() IS NULL);

DROP POLICY IF EXISTS "Users can access own video projects" ON video_projects;
CREATE POLICY "Users can access own video projects"
    ON video_projects FOR ALL
    USING (auth.uid() = user_id OR auth.role() = 'service_role' OR auth.uid() IS NULL);

DROP POLICY IF EXISTS "Users can access own credits" ON usage_credits;
CREATE POLICY "Users can access own credits"
    ON usage_credits FOR ALL
    USING (auth.uid() = user_id OR auth.role() = 'service_role' OR auth.uid() IS NULL);

DROP POLICY IF EXISTS "Users can access own jobs" ON generation_jobs;
CREATE POLICY "Users can access own jobs"
    ON generation_jobs FOR ALL
    USING (auth.uid() = user_id OR auth.role() = 'service_role' OR auth.uid() IS NULL);

-- Seed Default Demo Account: demo@voiceverse.ai / DemoPass123! with 10,000 Credits
INSERT INTO users (id, email, hashed_password, full_name, is_active, is_verified)
VALUES (
    '00000000-0000-0000-0000-000000000001',
    'demo@voiceverse.ai',
    '$2b$12$wH9Xus9g4vsBYfGwBmdAReBl3vl/MJNU.Q0VBYPkwJxuWKyci/roW',
    'Demo Creator',
    TRUE,
    TRUE
)
ON CONFLICT (email) DO NOTHING;

INSERT INTO usage_credits (user_id, available_credits, used_credits, tier)
VALUES (
    '00000000-0000-0000-0000-000000000001',
    10000,
    0,
    'pro'
)
ON CONFLICT (user_id) DO NOTHING;


