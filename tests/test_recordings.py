"""Local media, export and streaming regressions. No network or audio device."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import wave

import numpy as np
from PySide6.QtWidgets import QApplication

from app.audio.media import media_frames
from app.audio.resample import StreamResampler
from app.export.writers import to_json, to_vtt
from app.stt.engine import Recognition
from app.stt.pipeline import Pipeline
from app.stt.vad import FRAME
from app.types import Segment
from app.ui.theme import DARK
from app.ui.transcript_view import TranscriptView


class RecordingTests(unittest.TestCase):
    def test_stream_and_tail(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.wav"
            with wave.open(str(path), "wb") as output:
                output.setparams((2, 2, 48000, 0, "NONE", ""))
                output.writeframes(bytes(48000 * 4))
            frames = list(media_frames(path, lambda: False))
            self.assertEqual(sum(valid for _, valid, _ in frames), 16000)
            self.assertTrue(all(frame.shape == (FRAME,) for frame, _, _ in frames))
            self.assertEqual(frames[-1][2], 1)
            self.assertEqual(list(media_frames(path, lambda: True)), [])
            path.write_bytes(b"invalid recording")
            with self.assertRaises(ValueError):
                list(media_frames(path, lambda: False))

    def test_resampling_odd_chunks(self):
        audio = np.arange(48000, dtype=np.float32)
        for rate in (44100, 48000, 8000):
            stream = StreamResampler(rate)
            actual = np.concatenate([stream.process(a) for a in np.array_split(audio, 397)])
            expected = StreamResampler(rate).process(audio)
            np.testing.assert_array_equal(actual, expected)

    def test_file_offset_final_only_and_flush(self):
        pipe = Pipeline()
        pipe.clock.advance(7)
        pipe._mode = "file"
        pipe.engine = Mock()
        pipe.engine.transcribe.return_value = Recognition("A test phrase", "en")
        vad = Mock()
        vad.probability.return_value = 1
        received = []
        pipe.segment_ready.connect(received.append)
        frames = [(np.ones(FRAME, np.float32), FRAME, 3.2)] * 100
        with patch("app.stt.pipeline.media_frames", return_value=frames):
            pipe._import_file(Path("sample.wav"), vad)
        pipe.engine.transcribe.assert_called_once()
        self.assertAlmostEqual(received[0].end, 10.2)
        self.assertAlmostEqual(pipe.clock.now(), 10.2)
        self.assertEqual(received[0].mode, "file")

    def test_exports(self):
        line = Segment(0.5, 1.2, "a < b & 日本語", "ja", "file")
        body = to_vtt([line])
        self.assertTrue(body.startswith("WEBVTT\n\n00:00:00.500 --> 00:00:01.200"))
        self.assertIn("a &lt; b &amp; 日本語", body)
        self.assertEqual(json.loads(to_json([line])), [vars(line)])

    def test_incremental_view(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        app = QApplication.instance() or QApplication([])
        view = TranscriptView()
        view.set_palette(DARK)
        opts = dict(timestamps=True, modes=True, languages=True, autoscroll=True)
        view.show_transcript([Segment(0, 1, "First", "en", "pc")], interim="", query="", **opts)
        view.append_line(Segment(1, 2, "Second", "en", "file"), **opts)
        text = view.browser.toPlainText()
        self.assertIn("File", text)
        self.assertLess(text.index("First"), text.index("Second"))
        view.close()
