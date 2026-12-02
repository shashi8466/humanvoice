-- VoiceVerse AI - database schema for Supabase (PostgreSQL).
-- Paste this whole file into Supabase > SQL Editor > New query > Run. Safe to run more than once.
-- Row Level Security is switched on for every table with no public policies, so the public (anon) API key
-- cannot read or write any data. The backend connects with the database password and is unaffected.

CREATE TABLE IF NOT EXISTS users (
	id VARCHAR(36) NOT NULL, 
	email VARCHAR(255) NOT NULL, 
	hashed_password VARCHAR(255) NOT NULL, 
	full_name VARCHAR(255), 
	is_active BOOLEAN, 
	is_verified BOOLEAN, 
	is_admin BOOLEAN DEFAULT FALSE NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE, 
	updated_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id)
);

CREATE UNIQUE INDEX IF NOT EXISTS ix_users_email ON users (email);

CREATE TABLE IF NOT EXISTS generation_jobs (
	id VARCHAR(36) NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	job_type VARCHAR(50) NOT NULL, 
	status VARCHAR(50), 
	progress INTEGER, 
	error_message TEXT, 
	result_data JSON, 
	created_at TIMESTAMP WITHOUT TIME ZONE, 
	completed_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS ix_generation_jobs_status ON generation_jobs (status);
CREATE INDEX IF NOT EXISTS ix_generation_jobs_user_id ON generation_jobs (user_id);

CREATE TABLE IF NOT EXISTS usage_credits (
	id VARCHAR(36) NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	available_credits INTEGER NOT NULL, 
	used_credits INTEGER NOT NULL, 
	tier VARCHAR(50) NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id), 
	UNIQUE (user_id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);


CREATE TABLE IF NOT EXISTS voice_profiles (
	id VARCHAR(36) NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	voice_name VARCHAR(100) NOT NULL, 
	provider VARCHAR(50) NOT NULL, 
	provider_voice_id VARCHAR(255) NOT NULL, 
	source_audio_path TEXT, 
	supported_languages JSON NOT NULL, 
	consent_status VARCHAR(50) NOT NULL, 
	status VARCHAR(50) NOT NULL, 
	avatar_url TEXT, 
	description TEXT, 
	accuracy_report JSON, 
	created_at TIMESTAMP WITHOUT TIME ZONE, 
	updated_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS ix_voice_profiles_user_id ON voice_profiles (user_id);

CREATE TABLE IF NOT EXISTS audio_generations (
	id VARCHAR(36) NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	voice_profile_id VARCHAR(36) NOT NULL, 
	title VARCHAR(255), 
	input_text TEXT NOT NULL, 
	language VARCHAR(10) NOT NULL, 
	audio_path TEXT NOT NULL, 
	audio_format VARCHAR(10), 
	duration FLOAT, 
	file_size_bytes BIGINT, 
	settings JSON, 
	status VARCHAR(50), 
	created_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(voice_profile_id) REFERENCES voice_profiles (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS ix_audio_generations_user_id ON audio_generations (user_id);

CREATE TABLE IF NOT EXISTS video_projects (
	id VARCHAR(36) NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	voice_profile_id VARCHAR(36), 
	title VARCHAR(255), 
	mode VARCHAR(50), 
	original_video_path TEXT NOT NULL, 
	original_audio_path TEXT, 
	source_language VARCHAR(10), 
	target_language VARCHAR(10), 
	transcript JSON, 
	translated_transcript JSON, 
	final_video_path TEXT, 
	narration_audio_path TEXT, 
	music_audio_path TEXT, 
	narration_meta JSON, 
	media_info JSON, 
	narration_draft JSON, 
	processing_status VARCHAR(50), 
	progress_percent INTEGER, 
	duration FLOAT, 
	created_at TIMESTAMP WITHOUT TIME ZONE, 
	updated_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(voice_profile_id) REFERENCES voice_profiles (id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS ix_video_projects_user_id ON video_projects (user_id);

CREATE TABLE IF NOT EXISTS voice_consents (
	id VARCHAR(36) NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	voice_profile_id VARCHAR(36), 
	consent_type VARCHAR(100) NOT NULL, 
	declaration_text TEXT NOT NULL, 
	verification_phrase TEXT, 
	verification_status VARCHAR(50) NOT NULL, 
	consent_timestamp TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(voice_profile_id) REFERENCES voice_profiles (id) ON DELETE CASCADE
);


-- Columns added after the first release (no-ops on a fresh database)
ALTER TABLE users ADD COLUMN IF NOT EXISTS is_admin BOOLEAN NOT NULL DEFAULT FALSE;

-- Lock the tables away from the public API
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE generation_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE usage_credits ENABLE ROW LEVEL SECURITY;
ALTER TABLE voice_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE audio_generations ENABLE ROW LEVEL SECURITY;
ALTER TABLE video_projects ENABLE ROW LEVEL SECURITY;
ALTER TABLE voice_consents ENABLE ROW LEVEL SECURITY;
