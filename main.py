import json
import sys
from pathlib import Path

from fcpxml_builder import build_fcpxml
from media_utils import get_audio_duration, get_video_info
from models import load_clips


def _collect_audio_durations(clips, media_folder: Path) -> dict:
    """Get audio duration for each unique file from the actual audio file."""
    durations = {}
    for clip in clips:
        if clip.filename in durations:
            continue
        clip_path = media_folder / clip.filename
        if clip_path.exists():
            durations[clip.filename] = get_audio_duration(str(clip_path))
        else:
            durations[clip.filename] = 0.0
    return durations


def _validate(video_path: Path, json_path: Path, clips, media_folder: Path):
    errors = []
    if not video_path.exists():
        errors.append(f"Video file not found: {video_path}")
    if not json_path.exists():
        errors.append(f"JSON file not found: {json_path}")
    for e in errors:
        print(f"ERROR: {e}", file=sys.stderr)
    if errors:
        sys.exit(1)

    for clip in clips:
        if not (media_folder / clip.filename).exists():
            print(f"WARNING: Audio file not found: {media_folder / clip.filename}", file=sys.stderr)


def main():
    config_path = Path(__file__).parent / "config.json"
    if not config_path.exists():
        print(f"ERROR: config.json not found at {config_path}", file=sys.stderr)
        sys.exit(1)

    with config_path.open(encoding="utf-8") as f:
        config = json.load(f)

    media_folder = Path(config["folder"]).resolve()
    video_path   = (media_folder / config["video"]).resolve()
    json_path    = media_folder / "db.json"
    output_path  = media_folder / "output.fcpxml"

    print("Loading clips...")
    clips = load_clips(str(json_path))
    _validate(video_path, json_path, clips, media_folder)

    print("Reading video metadata...")
    video_duration, fps_num, fps_den, width, height = get_video_info(str(video_path))
    print(f"  {width}x{height}  |  {fps_num}/{fps_den} fps  |  {video_duration:.2f}s")

    print("Reading audio metadata...")
    audio_durations = _collect_audio_durations(clips, media_folder)

    print(f"Building FCPXML ({len(clips)} clip(s))...")
    content = build_fcpxml(
        video_path=video_path,
        clips=clips,
        media_folder=media_folder,
        video_duration=video_duration,
        fps_num=fps_num,
        fps_den=fps_den,
        width=width,
        height=height,
        audio_durations=audio_durations,
    )

    output_path.write_text(content, encoding="utf-8")
    print(f"\nWritten to: {output_path}")
    print(f"Tracks:     {len(clips)} audio clip(s) on {len(clips)} track(s)")
    print("\nIn DaVinci Resolve: File > Import > Timeline… > select the .fcpxml")


if __name__ == "__main__":
    main()