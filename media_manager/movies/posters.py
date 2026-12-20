"""Posters for Movies & TV's poster view (no Qt): the picture files Plex reads beside a video, else a frame
taken from the video with ffmpeg (kept in the cache)."""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

IMAGE_EXTS = (".jpg", ".jpeg", ".png")
FOLDER_NAMES = ("poster", "folder", "cover", "movie", "default")  # a movie's own folder (one video in it)
SHOW_NAMES = ("poster", "folder", "show", "cover")                # a TV show's folder
SEASON = re.compile(r"^(season|series|specials?)\b", re.IGNORECASE)
FRAME_AT = (60, 5, 0)  # seconds into the video tried for a frame (a short video has no minute)
FRAME_WIDTH = 480


def _in(folder: str, stems: tuple[str, ...] | list[str]) -> str | None:
    """The first picture named <stem>.jpg/.jpeg/.png in folder (any case), in the order of stems."""
    try:
        names = {n.casefold(): n for n in os.listdir(folder)}
    except OSError:
        return None
    for stem in stems:
        for ext in IMAGE_EXTS:
            found = names.get((stem + ext).casefold())
            if found:
                return os.path.join(folder, found)
    return None


def poster_for(video: str, kind: str = "movies", alone: bool = True) -> str | None:
    """The poster picture for a video: "<name>-poster", "<name>" beside it; then, when it's the only video in
    its folder (alone), that folder's poster/folder/cover; for TV, the show's folder (above a Season folder)."""
    folder, name = os.path.split(video)
    stem = os.path.splitext(name)[0]
    own = [stem + "-poster", stem + "-cover"] + ([] if kind == "tv" else [stem])  # an episode's <name>.jpg is a still
    found = _in(folder, own)
    if found:
        return found
    if kind == "tv":
        if SEASON.match(os.path.basename(folder)):  # the season's own poster, else the show's
            return _in(folder, ("poster", "folder")) or _in(os.path.dirname(folder), SHOW_NAMES)
        return _in(folder, SHOW_NAMES)
    if alone:
        return _in(folder, FOLDER_NAMES)
    return None


def frame_key(video: str, size: int, mtime: float) -> str:
    return hashlib.sha1(f"{os.path.normcase(video)}|{size}|{int(mtime)}".encode()).hexdigest()[:20] + ".jpg"


def frame_for(video: str, cache: Path, ffmpeg: str | None) -> str | None:
    """A frame from the video (a minute in, else near the start), kept in cache by path + size + date."""
    try:
        st = os.stat(video)
    except OSError:
        return None
    out = cache / frame_key(video, st.st_size, st.st_mtime)
    if out.is_file():
        return str(out)
    if not ffmpeg:
        return None
    from media_manager.photo_library import online_only

    if online_only(st):  # never download a whole movie for a thumbnail
        return None
    from music_manager.core.ffmpeg import run

    cache.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp.jpg")
    for at in FRAME_AT:
        try:
            run(ffmpeg, ["-y", "-ss", str(at), "-i", video, "-frames:v", "1", "-vf", f"scale={FRAME_WIDTH}:-2",
                         "-q:v", "4", str(tmp)], timeout=60)
        except Exception:  # noqa: BLE001 - a broken video just gets no frame
            continue
        if tmp.is_file() and tmp.stat().st_size > 0:
            os.replace(tmp, out)
            return str(out)
    return None
