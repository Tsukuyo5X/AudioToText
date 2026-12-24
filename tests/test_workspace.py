"""Desktop workflows and streaming regressions without capture or downloads."""

import os
import unittest
from unittest.mock import patch

import numpy as np
from PySide6.QtCore import Qt, QMimeData, QUrl
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from app.audio.resample import StreamResampler
from app.settings_store import DEFAULTS
from app.types import Segment
from app.ui.language_picker import LanguagePicker
from app.ui.main_window import MainWindow


class WorkspaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        for obj, method in (
            (MainWindow, "_detect_compute"),
            (MainWindow, "_save"),
            (MainWindow, "refresh_devices"),
        ):
            mock = patch.object(obj, method)
            mock.start()
            self.addCleanup(mock.stop)
        with patch("app.ui.main_window.load_settings", return_value=dict(DEFAULTS)):
            self.win = MainWindow()
        self.addCleanup(self.win.close)

    def test_search_and_stream(self):
        w = self.win
        w.search.setText("first")
        for i in range(6):
            w._on_segment(Segment(i, i + 1, "First" if i % 2 else "Second", "en", "file"))
        self.assertIn("3 of 6", w.count_label.text())
        self.assertNotIn("Second", w.transcript.browser.toPlainText())
        self.assertEqual(w.transcript.browser.toPlainText().count("First"), 3)
        w.search.clear()
        w._render()
        self.assertIn("6 words", w.count_label.text())
        self.assertTrue(w.save_button.isEnabled())

    def test_speed_meter_and_shortcuts(self):
        w = self.win
        self.assertFalse(w.meter_timer.isActive())
        w.speed._buttons["fast"].click()
        self.assertTrue(w.settings["fast"])
        w._on_status("Listening")
        self.assertTrue(w.meter_timer.isActive())
        self.assertFalse(w.speed._buttons["balanced"].isEnabled())
        w._on_status("Paused")
        self.assertFalse(w.meter_timer.isActive())
        w._on_session_ended()
        self.assertTrue(w.speed._buttons["balanced"].isEnabled())
        w.pipeline.fast = True
        self.assertEqual(w.pipeline._final_beam(), 1)
        w.pipeline.fast = False
        self.assertGreater(w.pipeline._final_beam(), 1)

    def test_language_search_and_pin(self):
        picker = LanguagePicker("auto", [], [], self.win)
        choices = []
        picker.chosen.connect(choices.append)
        picker.search.setText("日本")
        self.assertEqual(picker._code(), "ja")
        picker.pin.click()
        self.assertIn("ja", picker._pinned)
        QTest.keyClick(picker.search, Qt.Key_Return)
        self.assertEqual(choices, ["ja"])

    def test_local_drop_only_when_idle(self):
        from unittest.mock import Mock

        data = QMimeData()
        event = Mock()
        event.mimeData.return_value = data
        data.setUrls([QUrl("https://example.org/a.wav")])
        self.assertFalse(self.win._drop_path(event))
        data.setUrls([QUrl.fromLocalFile("demo.wav")])
        self.assertEqual(self.win._drop_path(event), "demo.wav")
        self.win._state = "listening"
        self.assertFalse(self.win._drop_path(event))

    def test_scroll_limit_keeps_export(self):
        w = self.win
        for i in range(3002):
            w._on_segment(Segment(i, i + 1, f"Phrase {i}", "en", "mic"))
        self.assertEqual(len(w._visible_segments()), 3002)
        self.assertIn("Phrase 3001", w.transcript.browser.toPlainText())
        self.assertNotIn("Phrase 0\n", w.transcript.browser.toPlainText())
        self.assertLessEqual(w.transcript.browser.document().blockCount(), 6000)


class AudioTests(unittest.TestCase):
    def test_integer_rates_arbitrary_boundaries(self):
        samples = np.arange(1001, dtype=np.float32)
        for n in (2, 3, 6):
            stream = StreamResampler(n * 16000)
            chunks = [stream.process(chunk) for chunk in np.array_split(samples, 79)]
            np.testing.assert_array_equal(np.concatenate(chunks), samples[::n])

    def test_fast_path_reuses_only_matching_encoding(self):
        from app.stt.compute import detect_compute

        detect_compute()
        from app.stt.whisper import PhraseModel, WhisperModel

        model = PhraseModel.__new__(PhraseModel)
        frame = np.ones((80, 12), np.float32)
        with patch.object(WhisperModel, "encode", side_effect=[1, 2, 3]) as encode:
            model._detecting = True
            self.assertEqual(model.encode(frame), 1)
            model._detecting = False
            self.assertEqual(model.encode(frame.copy()), 1)
            self.assertIsNone(model.cached)
            model._detecting = True
            self.assertEqual(model.encode(frame), 2)
            model._detecting = False
            self.assertEqual(model.encode(frame * 2), 3)
            self.assertEqual(encode.call_count, 3)

    def test_failed_phrase_releases_encoder_cache(self):
        from app.stt.engine import FasterWhisperRecognizer
        from unittest.mock import Mock

        recognizer = FasterWhisperRecognizer.__new__(FasterWhisperRecognizer)
        recognizer.model = Mock()
        recognizer.model.transcribe.side_effect = RuntimeError("test failure")
        with self.assertRaises(RuntimeError):
            recognizer.transcribe(np.ones(16000), None, beam_size=1)
        self.assertFalse(recognizer.model.single_pass)
        self.assertIsNone(recognizer.model.cached)
