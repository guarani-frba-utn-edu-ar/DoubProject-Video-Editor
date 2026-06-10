import uuid
import xml.etree.ElementTree as ET
from math import gcd
from pathlib import Path
from typing import Dict, List
from xml.dom.minidom import parseString

from models import ClipEntry


# ---------------------------------------------------------------------------
# Time helpers
# ---------------------------------------------------------------------------

def timecode_to_seconds(tc: str) -> float:
    """
    Convert 'hh:mm:ss' or 'hh:mm:ss.mmm' (or comma-separated milliseconds)
    to total seconds.
    """
    tc = tc.replace(",", ".")
    h, m, s = tc.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def rational_time(seconds: float, fps_num: int, fps_den: int) -> str:
    """
    Convert seconds to a frame-accurate FCPXML rational time string.

    Frame rate  = fps_num / fps_den  (e.g. 30000/1001 → 29.97 fps)
    Frame dur   = fps_den / fps_num  seconds per frame
    """
    total_frames = round(seconds * fps_num / fps_den)
    numerator = total_frames * fps_den
    denominator = fps_num
    common = gcd(abs(numerator), abs(denominator))
    n, d = numerator // common, denominator // common
    return f"{n}s" if d == 1 else f"{n}/{d}s"


# ---------------------------------------------------------------------------
# XML helpers
# ---------------------------------------------------------------------------

def _sub(parent: ET.Element, tag: str, **attribs) -> ET.Element:
    el = ET.SubElement(parent, tag)
    for key, value in attribs.items():
        el.set(key, str(value))
    return el


def _uid() -> str:
    return uuid.uuid4().hex.upper()


def _file_uri(path: Path) -> str:
    return path.resolve().as_uri()


# ---------------------------------------------------------------------------
# FCPXML builder
# ---------------------------------------------------------------------------

def build_fcpxml(
    video_path: Path,
    clips: List[ClipEntry],
    media_folder: Path,
    video_duration: float,
    fps_num: int,
    fps_den: int,
    width: int,
    height: int,
    audio_durations: Dict[str, float],
) -> str:
    """
    Build a FCPXML 1.9 document and return it as a formatted string.

    The primary video occupies the spine; each audio clip is attached as a
    connected clip on a unique negative lane, which maps to a separate audio
    track when imported into DaVinci Resolve.
    """
    rt = lambda s: rational_time(s, fps_num, fps_den)

    root = ET.Element("fcpxml")
    root.set("version", "1.9")

    # ── resources ────────────────────────────────────────────────────────────
    resources = _sub(root, "resources")

    _sub(
        resources, "format",
        id="r1",
        name=f"FFVideoFormat{height}p",
        frameDuration=f"{fps_den}/{fps_num}s",
        width=str(width),
        height=str(height),
    )

    # Main video asset
    video_src = _file_uri(video_path)
    video_asset = _sub(
        resources, "asset",
        id="r2",
        name=video_path.stem,
        uid=_uid(),
        start="0s",
        duration=rt(video_duration),
        hasVideo="1",
        hasAudio="1",
        src=video_src,
    )
    _sub(video_asset, "media-rep", kind="original-media", src=video_src)

    # Audio assets — deduplicated; same file reused across multiple clips
    audio_asset_map: Dict[str, str] = {}
    resource_counter = 3

    for clip in clips:
        if clip.filename in audio_asset_map:
            continue

        asset_id = f"r{resource_counter}"
        resource_counter += 1
        audio_asset_map[clip.filename] = asset_id

        audio_path = (media_folder / clip.filename).resolve()
        audio_src = _file_uri(audio_path)
        clip_dur = audio_durations.get(clip.filename, 0.0)

        audio_asset = _sub(
            resources, "asset",
            id=asset_id,
            name=Path(clip.filename).stem,
            uid=_uid(),
            start="0s",
            duration=rt(clip_dur),
            hasAudio="1",
            src=audio_src,
        )
        _sub(audio_asset, "media-rep", kind="original-media", src=audio_src)

    # ── library / event / project / sequence ─────────────────────────────────
    library  = _sub(root, "library")
    event    = _sub(library, "event", name="VTV Project")
    project  = _sub(event, "project", name="VTV Timeline")
    sequence = _sub(
        project, "sequence",
        format="r1",
        duration=rt(video_duration),
        tcStart="0s",
        tcFormat="NDF",
    )
    spine = _sub(sequence, "spine")

    # Primary video clip (full duration, lane 0)
    primary_clip = _sub(
        spine, "asset-clip",
        ref="r2",
        name=video_path.stem,
        offset="0s",
        duration=rt(video_duration),
        start="0s",
        format="r1",
        audioRole="dialogue",
    )

    # Connected audio clips — each on its own negative lane → separate tracks
    for index, clip in enumerate(clips):
        start_sec = timecode_to_seconds(clip.start_tc)
        clip_dur  = audio_durations.get(clip.filename, 0.0)

        _sub(
            primary_clip, "asset-clip",
            ref=audio_asset_map[clip.filename],
            name=Path(clip.filename).stem,
            lane=str(-(index + 1)),   # -1 → A1, -2 → A2, etc.
            offset=rt(start_sec),
            duration=rt(clip_dur),
            start="0s",
            role="dialogue",
        )

    # ── pretty-print with correct FCPXML header ───────────────────────────────
    raw_xml = ET.tostring(root, encoding="unicode")
    pretty  = parseString(raw_xml).toprettyxml(indent="    ")
    header  = '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n'
    return header + "".join(pretty.splitlines(keepends=True)[1:])