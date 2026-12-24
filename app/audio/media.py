"""Stream a local recording into uniform mono speech frames."""
from pathlib import Path

import av
import numpy as np

from app.stt.vad import FRAME, RATE


def media_frames(path: Path, cancelled):
    """Yield (frame, valid sample count, estimated duration) without loading the file."""
    if not path.is_file():
        raise ValueError("Choose a local audio or video file.")
    # Use a file handle and disable secondary protocol opens (e.g. playlists).
    with path.open("rb") as source, av.open(source, options={"protocol_whitelist": "none"}) as media:
        if not media.streams.audio:
            raise ValueError("This recording has no audio track.")
        track = media.streams.audio[0]
        duration = float(track.duration * track.time_base) if track.duration else (
            (media.duration or 0) / av.time_base
        )
        converter = av.AudioResampler(format="flt", layout="mono", rate=RATE, frame_size=FRAME)
        from itertools import chain
        found = False
        for packet in chain(media.decode(track), [None]):
            if cancelled():
                return
            for frame in converter.resample(packet):
                if cancelled():
                    return
                found = True
                samples = frame.to_ndarray().reshape(-1)
                size = samples.size
                if size < FRAME:
                    samples = np.pad(samples, (0, FRAME - size))
                yield samples, size, duration
        if not found:
            raise ValueError("The audio track is empty.")
