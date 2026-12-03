import shutil
import os
import json
import subprocess
import tempfile
import uuid
from typing import Dict, Any, List, Optional


class MediaToolsMissing(RuntimeError):
    """FFmpeg/FFprobe is not available where the backend runs (for example on Vercel)."""


class VideoService:
    @staticmethod
    def get_video_info(video_path: str) -> Dict[str, Any]:
        """
        Inspects video file using ffprobe.
        """
        if not os.path.exists(video_path):
            raise FileNotFoundError(f"Video file not found: {video_path}")
        if not shutil.which("ffprobe"):
            raise MediaToolsMissing("FFprobe/FFmpeg is not installed on this server.")

        cmd = [
            "ffprobe",
            "-v", "quiet",
            "-print_format", "json",
            "-show_format",
            "-show_streams",
            video_path
        ]
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                stdin=subprocess.DEVNULL)
        if result.returncode != 0 or not result.stdout.strip():
            raise RuntimeError(f"FFprobe failed to inspect video: {result.stderr[-300:]}")

        data = json.loads(result.stdout)
        fmt = data.get("format", {}) or {}
        v = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"
                  and not (s.get("disposition") or {}).get("attached_pic")), None)
        a = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)

        def _fps(rate: str) -> float:
            try:
                n, d = (rate or "0/1").split("/")
                return round(float(n) / float(d), 2) if float(d) else 0.0
            except Exception:
                return 0.0

        duration = float((v or {}).get("duration") or fmt.get("duration") or 0.0)
        return {
            "duration": round(duration, 2),
            "has_video": v is not None,
            "width": int((v or {}).get("width") or 0),
            "height": int((v or {}).get("height") or 0),
            "fps": _fps((v or {}).get("avg_frame_rate") or (v or {}).get("r_frame_rate")),
            "video_codec": (v or {}).get("codec_name"),
            "has_audio": a is not None,
            "audio_codec": (a or {}).get("codec_name"),
            "audio_sample_rate": int((a or {}).get("sample_rate") or 0),
            "audio_channels": int((a or {}).get("channels") or 0),
            "container": fmt.get("format_name"),
            "bit_rate": int(fmt.get("bit_rate") or 0),
            "file_size": os.path.getsize(video_path),
        }

    @staticmethod
    def extract_audio(video_path: str, output_audio_path: str) -> str:
        """
        Extracts original audio track from video to MP3 or WAV.
        """
        os.makedirs(os.path.dirname(output_audio_path), exist_ok=True)
        cmd = [
            "ffmpeg", "-y",
            "-i", video_path,
            "-vn",
            "-c:a", "libmp3lame",
            "-b:a", "192k",
            output_audio_path
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if res.returncode != 0:
            # If video has no audio track, generate a short silent audio track so pipeline does not crash
            silent_cmd = [
                "ffmpeg", "-y",
                "-f", "lavfi",
                "-i", "anullsrc=r=44100:cl=stereo",
                "-t", "5",
                "-c:a", "libmp3lame",
                output_audio_path
            ]
            subprocess.run(silent_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return output_audio_path

    @staticmethod
    def generate_srt_subtitles(segments: List[Dict[str, Any]], srt_path: str) -> str:
        """
        Writes timed segments into SubRip (.srt) subtitle file.
        """
        def format_timestamp(seconds: float) -> str:
            hrs = int(seconds // 3600)
            mins = int((seconds % 3600) // 60)
            secs = int(seconds % 60)
            millis = int(round((seconds - int(seconds)) * 1000))
            return f"{hrs:02d}:{mins:02d}:{secs:02d},{millis:03d}"

        with open(srt_path, "w", encoding="utf-8") as f:
            for idx, seg in enumerate(segments, start=1):
                start_str = format_timestamp(float(seg.get("start", 0.0)))
                end_str = format_timestamp(float(seg.get("end", 0.0)))
                text = seg.get("text", "").strip()
                f.write(f"{idx}\n{start_str} --> {end_str}\n{text}\n\n")

        return srt_path

    @staticmethod
    def media_duration(path: str) -> float:
        out = subprocess.run(["ffprobe", "-v", "quiet", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                             capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout.strip()
        try:
            return float(out)
        except ValueError:
            return 0.0

    @staticmethod
    def max_volume_db(path: str, stream: str = "a:0") -> float:
        """Peak level of an audio stream in dBFS (-91 = digital silence)."""
        err = subprocess.run(["ffmpeg", "-v", "info", "-i", path, "-map", f"0:{stream}", "-af", "volumedetect",
                              "-f", "null", "-"], capture_output=True, text=True, stdin=subprocess.DEVNULL).stderr
        import re as _re
        m = _re.search(r"max_volume:\s*(-?[\d.]+) dB", err)
        return float(m.group(1)) if m else -91.0

    @staticmethod
    def verify_mp4(path: str, expect_audio: bool) -> Dict[str, Any]:
        """FFprobe verification of a rendered MP4: streams, codecs, duration, audible audio."""
        out = subprocess.run(["ffprobe", "-v", "quiet", "-print_format", "json", "-show_streams", "-show_format", path],
                             capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout
        if not out:
            raise RuntimeError("Rendered file is not a readable MP4.")
        data = json.loads(out)
        streams = data.get("streams", [])
        video = [s for s in streams if s.get("codec_type") == "video"]
        audio = [s for s in streams if s.get("codec_type") == "audio"]
        info = {
            "duration": round(float(data.get("format", {}).get("duration", 0) or 0), 2),
            "video_codec": video[0].get("codec_name") if video else None,
            "audio_codec": audio[0].get("codec_name") if audio else None,
            "file_size": os.path.getsize(path),
        }
        if not video:
            raise RuntimeError("Rendered MP4 has no video stream.")
        if expect_audio:
            if not audio:
                raise RuntimeError("Rendered MP4 has no audio stream.")
            info["audio_peak_db"] = VideoService.max_volume_db(path)
            if info["audio_peak_db"] < -50:
                raise RuntimeError("Rendered MP4's audio track is silent.")
        return info

    @staticmethod
    def render_mix(
        video_path: str,
        output_video_path: str,
        original_audio_path: Optional[str] = None,
        narration_audio_path: Optional[str] = None,
        include_original: bool = False,
        include_narration: bool = True,
        original_volume: float = 0.2,
        narration_volume: float = 1.0,
        music_audio_path: Optional[str] = None,
        include_music: bool = False,
        music_volume: float = 0.3,
        duck_music: bool = True,
        fit_mode: str = "extend",
    ) -> Dict[str, Any]:
        """
        Renders the final MP4 with any combination of three audio tracks:
          narration  - generated cloned-voice narration
          music      - original background music/effects with the original speech REMOVED (Demucs)
          original   - untouched original audio (includes the original dialogue)
        Music is ducked (sidechain-compressed) while the narration speaks.
        Length: the full video is always kept. If the narration is longer than the video and
        fit_mode == "extend", the last frame is held so no narration is cut; "trim" cuts at video end.
        Returns {"output": path, "duration": s, "extended_by": s}.
        """
        os.makedirs(os.path.dirname(output_video_path), exist_ok=True)
        has = lambda p: bool(p) and os.path.exists(p)
        use_narr = include_narration and has(narration_audio_path)
        use_music = include_music and has(music_audio_path)
        use_orig = include_original and has(original_audio_path)
        video_dur = VideoService.get_video_info(video_path)["duration"]
        narr_dur = VideoService.media_duration(narration_audio_path) if use_narr else 0.0

        target = video_dur
        extend_by = 0.0
        if use_narr and fit_mode == "extend" and narr_dur > video_dur + 0.05:
            target = narr_dur + 0.4
            extend_by = target - video_dur

        cmd = ["ffmpeg", "-y", "-i", video_path]
        filters, labels = [], []
        idx = 1
        if use_narr:
            cmd += ["-i", narration_audio_path]
            if use_music and duck_music:
                filters.append(f"[{idx}:a]volume={float(narration_volume):.3f},asplit=2[narr][narrkey]")
            else:
                filters.append(f"[{idx}:a]volume={float(narration_volume):.3f}[narr]")
            labels.append("[narr]")
            idx += 1
        if use_music:
            cmd += ["-i", music_audio_path]
            if use_narr and duck_music:
                filters.append(f"[{idx}:a]volume={float(music_volume):.3f}[mus0]")
                filters.append("[mus0][narrkey]sidechaincompress=threshold=0.02:ratio=10:attack=15:release=350[mus]")
            else:
                filters.append(f"[{idx}:a]volume={float(music_volume):.3f}[mus]")
            labels.append("[mus]")
            idx += 1
        if use_orig:
            cmd += ["-i", original_audio_path]
            filters.append(f"[{idx}:a]volume={float(original_volume):.3f}[orig]")
            labels.append("[orig]")
            idx += 1

        dur = f"{max(0.1, target):.3f}"
        # Pad/trim audio to EXACTLY the target length inside the graph (a bare `apad` never ends).
        fit = f"apad=whole_dur={dur},atrim=0:{dur}"
        if extend_by > 0:
            # Hold the last frame so the full narration fits (re-encode needed for tpad).
            filters.insert(0, f"[0:v]tpad=stop_mode=clone:stop_duration={extend_by:.3f}[vout]")
            vmap, vcodec = "[vout]", ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p"]
        else:
            vmap, vcodec = "0:v:0", ["-c:v", "copy"]

        if labels:
            mixed = f"{''.join(labels)}amix=inputs={len(labels)}:duration=longest:normalize=0,{fit}[aout]" \
                if len(labels) > 1 else f"{labels[0]}{fit}[aout]"
            filters.append(mixed)
            cmd += ["-filter_complex", ";".join(filters), "-map", vmap, "-map", "[aout]", *vcodec,
                    "-c:a", "aac", "-b:a", "192k"]
        else:
            if extend_by > 0:
                cmd += ["-filter_complex", ";".join(filters), "-map", vmap, *vcodec, "-an"]
            else:
                cmd += ["-map", vmap, *vcodec, "-an"]
        cmd += ["-t", dur, "-movflags", "+faststart", output_video_path]

        # stdin=DEVNULL: ffmpeg must never wait on console input; timeout as a last-resort guard.
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                             text=True, timeout=max(180, int(target * 6) + 120))
        if res.returncode != 0:
            raise RuntimeError(f"FFmpeg audio mix render failed: {res.stderr[-800:]}")
        return {"output": output_video_path, "duration": round(target, 2), "extended_by": round(extend_by, 2),
                "narration_seconds": round(narr_dur, 2), "video_seconds": round(video_dur, 2)}

    @staticmethod
    def replace_narration(
        video_path: str,
        new_audio_path: str,
        original_audio_path: Optional[str],
        output_video_path: str,
        mix_background: bool = True,
        bg_volume: float = 0.2,
        voice_volume: float = 1.0
    ) -> str:
        """Mode A (legacy signature): narration over the video, optionally with the original audio underneath."""
        VideoService.render_mix(
            video_path, output_video_path,
            original_audio_path=original_audio_path, narration_audio_path=new_audio_path,
            include_original=mix_background, include_narration=True,
            original_volume=bg_volume, narration_volume=voice_volume,
        )
        return output_video_path

    @staticmethod
    def dub_video_with_segments(
        video_path: str,
        segment_audio_files: List[Dict[str, Any]],  # [{'path': str, 'start': float, 'end': float}]
        original_audio_path: Optional[str],
        output_video_path: str,
        preserve_background: bool = True,
        bg_volume: float = 0.2,
        voice_volume: float = 1.0,
        subtitles_srt: Optional[str] = None,
        voice_track_out: Optional[str] = None,
    ) -> str:
        """
        Mode B: Builds a combined dubbed audio track with each segment placed at its correct
        timestamp, mixes with optional ducked original background, and renders final MP4.
        If `voice_track_out` is given, the composite dubbed voice track is kept there so the
        project can later be re-exported with a different audio mix.
        """
        os.makedirs(os.path.dirname(output_video_path), exist_ok=True)
        video_info = VideoService.get_video_info(video_path)
        total_duration = max(1.0, video_info["duration"])

        # 1. First build composite dubbed voiceover audio track
        temp_dir = tempfile.gettempdir()
        combined_voice_path = voice_track_out or os.path.join(temp_dir, f"dubbed_voice_{uuid.uuid4().hex}.wav")

        try:
            if not segment_audio_files:
                # If no segments, fallback to silent or original
                if original_audio_path and os.path.exists(original_audio_path):
                    combined_voice_path = original_audio_path
                else:
                    cmd_silence = [
                        "ffmpeg", "-y",
                        "-f", "lavfi",
                        "-i", f"anullsrc=r=44100:cl=stereo",
                        "-t", str(total_duration),
                        combined_voice_path
                    ]
                    subprocess.run(cmd_silence, check=True)
            else:
                # Build ffmpeg adelay and amix for each segment
                # ffmpeg -i seg1.mp3 -i seg2.mp3 -filter_complex "[0]adelay=1000|1000[s0]; [1]adelay=4000|4000[s1]; [s0][s1]amix=inputs=2" ...
                inputs = []
                delay_filters = []
                mix_inputs = []

                for i, seg in enumerate(segment_audio_files):
                    inputs.extend(["-i", seg["path"]])
                    delay_ms = int(max(0, float(seg.get("start", 0.0))) * 1000)
                    delay_filters.append(f"[{i}:a]adelay={delay_ms}|{delay_ms}[d{i}]")
                    mix_inputs.append(f"[d{i}]")

                filter_script = ";".join(delay_filters) + f";{''.join(mix_inputs)}amix=inputs={len(segment_audio_files)}:duration=longest:dropout_transition=0,volume={voice_volume}[voice_out]"

                mix_cmd = [
                    "ffmpeg", "-y",
                    *inputs,
                    "-filter_complex", filter_script,
                    "-map", "[voice_out]",
                    "-c:a", "pcm_s16le",
                    combined_voice_path
                ]
                subprocess.run(mix_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)

            # 2. Render final video: dubbed voice + optional original audio underneath.
            # (voice_volume was already applied while building the composite track.)
            return VideoService.render_mix(
                video_path, output_video_path,
                original_audio_path=original_audio_path, narration_audio_path=combined_voice_path,
                include_original=preserve_background, include_narration=True,
                original_volume=bg_volume, narration_volume=1.0,
            )
        finally:
            if (os.path.exists(combined_voice_path) and combined_voice_path != original_audio_path
                    and combined_voice_path != voice_track_out):
                try:
                    os.remove(combined_voice_path)
                except Exception:
                    pass

