import json
import subprocess


# DaVinci Resolve / FCP supported frame rates (num, den)
_STANDARD_RATES = [
    (24000, 1001), (24, 1), (25, 1),
    (30000, 1001), (30, 1),
    (48000, 1001), (48, 1), (50, 1),
    (60000, 1001), (60, 1),
]


def _normalize_fps(fps_num: int, fps_den: int) -> tuple:
    """Snap a detected frame rate to the nearest supported standard rate."""
    fps = fps_num / fps_den if fps_den != 0 else 30.0
    return min(_STANDARD_RATES, key=lambda s: abs(fps - s[0] / s[1]))


def _run_ffprobe(filepath: str) -> dict:
    """Run ffprobe on a file and return parsed JSON output."""
    cmd = [
        "ffprobe",
        "-v", "quiet",
        "-print_format", "json",
        "-show_streams",
        "-show_format",
        filepath,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe failed for '{filepath}':\n{result.stderr}")
    return json.loads(result.stdout)


def get_video_info(filepath: str) -> tuple:
    """
    Returns (duration_seconds, fps_numerator, fps_denominator, width, height).
    fps_num / fps_den = frames per second (e.g. 30000/1001 for 29.97 fps).
    """
    info = _run_ffprobe(filepath)

    video_stream = next(
        (s for s in info["streams"] if s["codec_type"] == "video"), None
    )
    if video_stream is None:
        raise ValueError(f"No video stream found in '{filepath}'")

    duration = float(info["format"]["duration"])
    width = int(video_stream["width"])
    height = int(video_stream["height"])

    # avg_frame_rate is the actual playback rate; r_frame_rate can be an
    # artefact of the codec time-base and is often non-standard (e.g. 55 fps).
    raw_rate = (
        video_stream.get("avg_frame_rate")
        or video_stream.get("r_frame_rate", "30/1")
    )
    raw_num, raw_den = map(int, raw_rate.split("/"))
    fps_num, fps_den = _normalize_fps(raw_num, raw_den)

    return duration, fps_num, fps_den, width, height


def get_audio_duration(filepath: str) -> float:
    """Return the duration in seconds of an audio file."""
    info = _run_ffprobe(filepath)
    return float(info["format"]["duration"])