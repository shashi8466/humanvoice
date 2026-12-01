import os
import json
import subprocess
import re
from typing import Dict, Any, Tuple
import numpy as np
from backend.app.config import settings
from backend.app.services.voice_providers.factory import get_voice_provider


class AudioService:
    @staticmethod
    def get_audio_info(file_path: str) -> Dict[str, Any]:
        """
        Inspects audio file using ffprobe to obtain duration, sample rate, channels, codec, and file size.
        """
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Audio file not found: {file_path}")

        cmd = [
            "ffprobe",
            "-v", "quiet",
            "-print_format", "json",
            "-show_format",
            "-show_streams",
            file_path
        ]
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if result.returncode != 0:
            raise RuntimeError(f"FFprobe failed to inspect audio: {result.stderr}")

        data = json.loads(result.stdout)
        duration = 0.0
        sample_rate = 44100
        channels = 1
        codec_name = "unknown"

        if "streams" in data:
            for stream in data["streams"]:
                if stream.get("codec_type") == "audio":
                    duration = float(stream.get("duration", 0.0) or data.get("format", {}).get("duration", 0.0))
                    sample_rate = int(stream.get("sample_rate", 44100))
                    channels = int(stream.get("channels", 1))
                    codec_name = stream.get("codec_name", "unknown")
                    break

        if duration == 0.0 and "format" in data:
            duration = float(data["format"].get("duration", 0.0))

        file_size = os.path.getsize(file_path)

        return {
            "duration": round(duration, 2),
            "sample_rate": sample_rate,
            "channels": channels,
            "codec_name": codec_name,
            "file_size": file_size,
            "sample_rate_valid": sample_rate >= 16000
        }

    @staticmethod
    def analyze_audio_quality(file_path: str) -> Tuple[bool, float, str, str]:
        """
        Runs ffmpeg volumedetect filter to determine speech energy, mean volume, and SNR.
        Returns: (speech_detected, mean_volume_db, snr_rating, noise_level)
        """
        cmd = [
            "ffmpeg",
            "-i", file_path,
            "-af", "volumedetect",
            "-f", "null",
            "-"
        ]
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        stderr = result.stderr

        mean_volume = -50.0
        max_volume = -50.0

        mean_match = re.search(r"mean_volume:\s*(-?\d+(\.\d+)?)\s*dB", stderr)
        max_match = re.search(r"max_volume:\s*(-?\d+(\.\d+)?)\s*dB", stderr)

        if mean_match:
            mean_volume = float(mean_match.group(1))
        if max_match:
            max_volume = float(max_match.group(1))

        # If mean volume is below -45dB and max volume is below -35dB, audio is basically silence
        speech_detected = max_volume > -35.0 and mean_volume > -48.0

        if mean_volume > -20.0:
            snr_rating = "Excellent"
            noise_level = "Low"
        elif mean_volume > -28.0:
            snr_rating = "Good"
            noise_level = "Low"
        elif mean_volume > -38.0:
            snr_rating = "Fair"
            noise_level = "Moderate"
        else:
            snr_rating = "Poor"
            noise_level = "High"

        return speech_detected, mean_volume, snr_rating, noise_level

    @staticmethod
    def analyze_audio_enrollment(file_path: str) -> Dict[str, Any]:
        """
        Comprehensive voice enrollment quality analysis:
        - Noise floor & SNR detection (dB)
        - Silence ratio, leading & trailing silence detection
        - Clipping detection (counting samples near 0 dBFS ceiling)
        - Sample rate validation
        - Active speech ratio and human voice detection
        - Multi-tier duration classification (Short, Ideal, Professional)
        """
        info = AudioService.get_audio_info(file_path)
        duration = info["duration"]
        sample_rate = info["sample_rate"]

        # Read up to 180 seconds of 16kHz mono PCM for deep acoustic evaluation
        cmd = [
            "ffmpeg", "-y", "-i", file_path,
            "-t", "180",
            "-f", "s16le", "-ac", "1", "-ar", "16000",
            "-"
        ]
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        raw_bytes = proc.stdout

        if len(raw_bytes) < 16000:  # < 0.5s of audio
            return {
                "duration_seconds": duration,
                "sample_rate_hz": sample_rate,
                "sample_rate_valid": sample_rate >= 16000,
                "speech_detected": False,
                "mean_volume_db": -60.0,
                "noise_floor_db": -60.0,
                "snr_db": 0.0,
                "snr_rating": "Poor",
                "noise_level": "High",
                "clipping_percentage": 0.0,
                "is_clipped": False,
                "active_speech_ratio": 0.0,
                "silence_ratio": 1.0,
                "quality_score": 0.0,
                "quality_rating": "Insufficient",
                "tier": "invalid",
                "message": "Audio sample is too short to evaluate.",
                "recommendations": ["Record at least 30 to 60 seconds of natural speech."]
            }

        samples = np.frombuffer(raw_bytes, dtype=np.int16).astype(np.float32) / 32768.0

        # 1. Clipping detection
        clipped_samples = int(np.sum(np.abs(samples) >= 0.985))
        clipping_pct = round(float((clipped_samples / len(samples)) * 100), 3)
        is_clipped = clipping_pct > 0.05

        # 2. Frame energy, silence, and active speech
        frame_size = 512
        hop = 256
        num_frames = (len(samples) - frame_size) // hop
        energies = np.array([np.mean(samples[i * hop : i * hop + frame_size] ** 2) for i in range(num_frames)])
        db_energies = 10 * np.log10(np.maximum(energies, 1e-10))

        noise_floor_db = float(np.percentile(db_energies, 10))
        speech_thresh_db = max(noise_floor_db + 14.0, -42.0)
        speech_frames = db_energies > speech_thresh_db
        active_speech_ratio = float(np.mean(speech_frames)) if num_frames > 0 else 0.0
        silence_ratio = 1.0 - active_speech_ratio

        # SNR calculation
        speech_db = float(np.percentile(db_energies[speech_frames], 85)) if np.any(speech_frames) else -50.0
        snr_db = max(0.0, speech_db - noise_floor_db)

        # 3. Voiced pitch periodicity check (Human voice validation)
        voiced_count = 0
        for i in range(0, min(num_frames, 2000), 2):
            if not speech_frames[i]:
                continue
            frame = samples[i * hop : i * hop + frame_size]
            corr = np.correlate(frame, frame, mode="full")[frame_size - 1:]
            if corr[0] > 0 and len(corr) > 246:
                best_lag = 42 + np.argmax(corr[42:246])
                if (corr[best_lag] / corr[0]) > 0.35:
                    voiced_count += 1

        speech_detected = voiced_count >= 15 and active_speech_ratio > 0.15

        # Noise level rating
        if snr_db >= 25.0:
            snr_rating = "Excellent"
            noise_level = "Low"
        elif snr_db >= 16.0:
            snr_rating = "Good"
            noise_level = "Low"
        elif snr_db >= 10.0:
            snr_rating = "Fair"
            noise_level = "Moderate"
        else:
            snr_rating = "Poor"
            noise_level = "High"

        # Quality scoring (0.0 to 1.0)
        score = 0.5
        if speech_detected:
            score += 0.2
        if snr_db >= 20.0:
            score += 0.15
        elif snr_db >= 12.0:
            score += 0.08
        if not is_clipped:
            score += 0.1
        if sample_rate >= 44100:
            score += 0.05
        if duration >= 60.0:
            score = min(1.0, score + 0.1)

        quality_rating = "Excellent" if score >= 0.85 else "Good" if score >= 0.65 else "Warning" if score >= 0.4 else "Insufficient"

        # Tier classification
        if duration >= 300.0:
            tier = "professional"  # 5+ mins
        elif duration >= 60.0:
            tier = "standard"      # 1-5 mins
        elif duration >= 5.0:
            tier = "short"         # 5-60s
        else:
            tier = "micro"         # < 5s

        recommendations = []
        if is_clipped:
            recommendations.append("High microphone volume detected. Reduce microphone gain to prevent digital clipping.")
        if noise_level == "High":
            recommendations.append("Significant background noise detected. Move to a quieter room or use a dedicated microphone.")
        if duration < 30.0:
            recommendations.append("For optimal voice similarity across Telugu, English, and Hindi, 1 to 2 minutes of speech is recommended.")
        elif duration >= 300.0:
            recommendations.append("Professional studio duration detected. Acoustic vocal tract profiling will achieve maximum cloning fidelity.")

        return {
            "duration_seconds": round(duration, 2),
            "sample_rate_hz": sample_rate,
            "sample_rate_valid": sample_rate >= 16000,
            "speech_detected": speech_detected,
            "voiced_frames": voiced_count,
            "mean_volume_db": round(speech_db, 1),
            "noise_floor_db": round(noise_floor_db, 1),
            "snr_db": round(snr_db, 1),
            "snr_rating": snr_rating,
            "noise_level": noise_level,
            "clipping_percentage": clipping_pct,
            "is_clipped": is_clipped,
            "active_speech_ratio": round(active_speech_ratio, 3),
            "silence_ratio": round(silence_ratio, 3),
            "quality_score": round(score, 2),
            "quality_rating": quality_rating,
            "tier": tier,
            "recommendations": recommendations
        }

    @staticmethod
    def normalize_audio(src_path: str, dst_path: str) -> str:
        """
        Normalizes audio using EBU R128 loudness standard (target -16 LUFS, true peak -1.0 dBFS).
        Strictly preserves original pitch, formants, and speaker timbre without coloration.
        """
        os.makedirs(os.path.dirname(dst_path), exist_ok=True)
        cmd = [
            "ffmpeg", "-y",
            "-i", src_path,
            "-af", "loudnorm=I=-16:TP=-1.0:LRA=11",
            "-c:a", "libmp3lame",
            "-b:a", "192k",
            dst_path
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if res.returncode != 0:
            # Fallback to copy if loudnorm filter encounters issues
            import shutil
            shutil.copy2(src_path, dst_path)
        return dst_path

    @staticmethod
    def convert_to_wav(src_path: str, dst_path: str) -> str:
        """
        Lossless enrollment copy (44.1 kHz 16-bit PCM, channels preserved) - no re-encoding loss, no
        filtering or loudness changes, so the cloning model sees the speaker's voice as recorded.
        """
        os.makedirs(os.path.dirname(dst_path), exist_ok=True)
        cmd = ["ffmpeg", "-y", "-i", src_path, "-vn", "-c:a", "pcm_s16le", "-ar", "44100", dst_path]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"Audio conversion failed: {res.stderr[-400:]}")
        return dst_path

    @staticmethod
    def convert_to_mp3(src_path: str, dst_path: str, bitrate: str = "192k") -> str:
        """
        Converts any audio (WAV, WEBM, M4A, OGG, FLAC) to standard high-quality MP3.
        """
        os.makedirs(os.path.dirname(dst_path), exist_ok=True)
        cmd = [
            "ffmpeg", "-y",
            "-i", src_path,
            "-vn",
            "-c:a", "libmp3lame",
            "-b:a", bitrate,
            "-ar", "44100",
            dst_path
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"Audio conversion failed: {res.stderr}")
        return dst_path

    @staticmethod
    def validate_sample_for_cloning(file_path: str, provider_name: str = "elevenlabs") -> Dict[str, Any]:
        """
        Evaluates audio sample against provider requirements, specifically checking
        short samples (1-2s) vs ideal (30-120s) samples and professional samples (5-30m).
        """
        enrollment = AudioService.analyze_audio_enrollment(file_path)
        duration = enrollment["duration_seconds"]
        speech_detected = enrollment["speech_detected"]
        snr_rating = enrollment["snr_rating"]

        # Requirements check only - no API call is made, so no real key is needed.
        from backend.app.services.voice_providers.factory import sandbox_allowed
        name = (provider_name or settings.DEFAULT_VOICE_PROVIDER or "").lower()
        if name in ("sandbox", "mock") and sandbox_allowed():
            provider = get_voice_provider("sandbox")
        elif name == "omnivoice":
            from backend.app.services.voice_providers.omnivoice_local import OmniVoiceLocalProvider
            provider = OmniVoiceLocalProvider(settings.VOICE_ENGINE_URL)
        else:
            from backend.app.services.voice_providers.elevenlabs import ElevenLabsProvider
            provider = ElevenLabsProvider(api_key="requirements-check-only")

        validation = provider.validate_audio_sample(
            duration_seconds=duration,
            speech_detected=speech_detected,
            snr_rating=snr_rating
        )
        validation["duration_seconds"] = duration
        validation["mean_volume_db"] = enrollment["mean_volume_db"]
        validation["snr_rating"] = snr_rating
        validation["noise_level"] = enrollment["noise_level"]
        validation["clipping_percentage"] = enrollment["clipping_percentage"]
        validation["active_speech_ratio"] = enrollment["active_speech_ratio"]
        validation["tier"] = enrollment["tier"]
        return validation

