import asyncio
import tempfile
from pathlib import Path
from typing import Optional, Tuple

from app.logging_conf import get_logger

logger = get_logger(__name__)

FFMPEG_TIMEOUT_SECONDS = 30
MAX_AUDIO_SECONDS = 180


async def extract_frame_and_audio(video_bytes: bytes) -> Tuple[Optional[bytes], Optional[bytes]]:
    """Best-effort extraction via ffmpeg: a representative JPEG frame (fed
    into the existing image-analysis pipeline as input_image_bytes) and the
    audio track as MP3 (fed into the existing speech-to-text pipeline, same
    as a voice note). Returns (None, None) if ffmpeg isn't on PATH or the
    video can't be decoded - the caller falls back to the message caption
    alone rather than dropping the whole message."""
    with tempfile.TemporaryDirectory() as tmp:
        video_path = Path(tmp) / "input.mp4"
        frame_path = Path(tmp) / "frame.jpg"
        audio_path = Path(tmp) / "audio.mp3"
        video_path.write_bytes(video_bytes)

        # -nostdin + file-only protocols: this is untrusted input, so never let
        # a crafted container make ffmpeg fetch URLs or read other files.
        base = ["ffmpeg", "-nostdin", "-y", "-protocol_whitelist", "file"]
        frame_bytes = await _run_ffmpeg(
            base + ["-ss", "00:00:00.5", "-i", str(video_path), "-vframes", "1", str(frame_path)],
            frame_path,
        )
        # Cap the transcribed audio: longer tracks only cost more STT and
        # overflow the reply; the opening minutes carry the claim.
        audio_bytes = await _run_ffmpeg(
            base + ["-i", str(video_path), "-t", str(MAX_AUDIO_SECONDS), "-vn", "-ac", "1",
                    "-b:a", "48k", "-acodec", "libmp3lame", str(audio_path)],
            audio_path,
        )
        return frame_bytes, audio_bytes


async def _run_ffmpeg(command: list, output_path: Path) -> Optional[bytes]:
    try:
        proc = await asyncio.create_subprocess_exec(
            *command, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL
        )
        try:
            await asyncio.wait_for(proc.wait(), timeout=FFMPEG_TIMEOUT_SECONDS)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            logger.warning("ffmpeg_timed_out")
            return None
    except FileNotFoundError:
        logger.warning("ffmpeg_not_available")
        return None
    if not output_path.exists() or output_path.stat().st_size == 0:
        return None
    return output_path.read_bytes()
