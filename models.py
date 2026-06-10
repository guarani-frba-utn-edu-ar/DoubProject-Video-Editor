from dataclasses import dataclass
from typing import List
import json


@dataclass
class ClipEntry:
    order: int
    start_tc: str   # "hh:mm:ss"
    filename: str   # MP3 filename


def load_clips(json_path: str) -> List[ClipEntry]:
    """Load and sort clip entries from the JSON file."""
    with open(json_path, encoding="utf-8") as f:
        data = json.load(f)

    clips = []
    for item in data["fragments"]:
        if item["VTV"]:  # Only include entries with a valid audio filename
            clips.append(ClipEntry(
                order=item["order"],
                start_tc=item["start"],
                filename=item["VTV"],
            ))
        else:
            print(f"WARNING: Skipping entry with missing audio filename: {item["order"]}")
    return sorted(clips, key=lambda c: c.order)