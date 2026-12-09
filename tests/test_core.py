"""Tests that do not need a microphone, a GPU, or a model download."""

from __future__ import annotations

import unittest

import numpy as np

from app.audio.convert import float_interleaved_to_mono, frames_to_mono, pcm16_interleaved_to_mono
from app.audio.errors import empty_device_hint, hint_for_capture_error
from app.audio.resample import StreamResampler
from app.export.writers import copy_text, to_markdown, to_srt, to_txt
from app.stt.hallucination import acceptable_transcript
from app.stt.languages import LANGUAGES, RTL_CODES, get_language, mms_code, search_languages
from app.stt.models import WHISPER_MODELS, format_bytes
from app.stt.segmenter import Segmenter
from app.types import Segment, format_srt_time
from app.ui.main_window import _word_count


class LanguageTests(unittest.TestCase):
    def test_inventory_is_multilingual(self) -> None:
        codes = [lang.code for lang in LANGUAGES]
        self.assertGreaterEqual(len(codes), 99)
        self.assertEqual(len(codes), len(set(codes)))
        self.assertNotIn("en.en", codes)
        self.assertTrue(all(not code.endswith(".en") for code in codes))
        for code in ("en", "zh", "yue", "ja", "ko", "es", "fr", "de", "ar", "hi", "pt", "ru"):
            self.assertIn(code, codes)

    def test_search_and_direction(self) -> None:
        self.assertEqual(search_languages("canton")[0].code, "yue")
        self.assertEqual(search_languages("日本")[0].code, "ja")
        self.assertEqual(search_languages("mandarin")[0].code, "zh")
        self.assertTrue(get_language("ar").rtl)
        self.assertIn("ar", RTL_CODES)
        self.assertFalse(get_language("en").rtl)
        self.assertEqual(mms_code("ja"), "jpn")
        self.assertEqual(mms_code("xyz"), "xyz")
        self.assertIsNone(mms_code("auto"))

    def test_every_language_has_an_mms_code(self) -> None:
        self.assertTrue(all(len(lang.mms) == 3 for lang in LANGUAGES))


class ModelCatalogTests(unittest.TestCase):
    def test_catalog_skips_english_only_models(self) -> None:
        ids = [spec.id for spec in WHISPER_MODELS]
        self.assertEqual(
            ids,
            ["tiny", "base", "small", "medium", "large-v3-turbo", "large-v3"],
        )
        self.assertTrue(all(".en" not in spec.id for spec in WHISPER_MODELS))
        self.assertTrue(any(spec.recommended and spec.id == "large-v3-turbo" for spec in WHISPER_MODELS))

    def test_format_bytes(self) -> None:
        self.assertEqual(format_bytes(512), "512 B")
        self.assertEqual(format_bytes(1536), "1.5 KB")


class AudioTests(unittest.TestCase):
    def test_downmix(self) -> None:
        stereo = np.array([1, 3, 1, 3], dtype=np.float32)
        mono = float_interleaved_to_mono(stereo, 2)
        self.assertTrue(np.allclose(mono, [2, 2]))
        pcm = np.array([32767, -32768], dtype=np.int16)
        self.assertAlmostEqual(float(pcm16_interleaved_to_mono(pcm, 1)[0]), 32767 / 32768, places=4)
        block = np.array([[0.5, 1.5], [0.0, 1.0]], dtype=np.float32)
        self.assertTrue(np.allclose(frames_to_mono(block), [1.0, 0.5]))

    def test_resampler_constant_and_chunks(self) -> None:
        resampler = StreamResampler(48000, 16000)
        output = resampler.process(np.ones(48000, dtype=np.float32))
        self.assertLess(abs(output.size - 16000), 8)
        self.assertTrue(np.allclose(output, 1.0, atol=1e-5))
        chunked = StreamResampler(48000, 16000)
        parts = [chunked.process(np.full(480, 0.25, dtype=np.float32)) for _ in range(100)]
        joined = np.concatenate(parts)
        self.assertLess(abs(joined.size - 16000), 40)
        self.assertTrue(np.allclose(joined, 0.25, atol=1e-4))

    def test_permission_hints(self) -> None:
        mac = hint_for_capture_error("TCC permission denied", "pc", "darwin")
        self.assertIn("Screen", mac)
        mic = hint_for_capture_error("not authorized", "mic", "darwin")
        self.assertIn("Microphone", mic)
        windows = empty_device_hint("mic", "win32")
        self.assertIn("microphone", windows.lower())


class SegmenterTests(unittest.TestCase):
    def test_pause_emits_one_final_and_ignores_a_blip(self) -> None:
        clock = {"now": 0.0}
        segmenter = Segmenter(lambda: clock["now"])
        frame = np.zeros(512, dtype=np.float32)
        jobs = []
        for _ in range(5):
            jobs.extend(segmenter.push(frame, False))
        for _ in range(20):
            clock["now"] += 512 / 16000
            jobs.extend(segmenter.push(frame, True))
        for _ in range(19):
            clock["now"] += 512 / 16000
            jobs.extend(segmenter.push(frame, False))
        finals = [job for job in jobs if job.kind == "final"]
        self.assertEqual(len(finals), 1)
        self.assertGreater(finals[0].audio.size, 8000)

        short = Segmenter(lambda: 0.0)
        short_jobs = []
        for _ in range(2):
            short_jobs.extend(short.push(frame, True))
        for _ in range(19):
            short_jobs.extend(short.push(frame, False))
        self.assertEqual(short_jobs, [])
        self.assertIsNone(short.flush())

    def test_interim_while_speech_continues(self) -> None:
        segmenter = Segmenter(lambda: 1.0)
        frame = np.ones(512, dtype=np.float32)
        jobs = []
        for _ in range(100):
            jobs.extend(segmenter.push(frame, True))
        self.assertTrue(any(job.kind == "interim" for job in jobs))
        self.assertFalse(any(job.kind == "final" for job in jobs))
        flushed = segmenter.flush()
        self.assertIsNotNone(flushed)
        self.assertEqual(flushed.kind, "final")


class TranscriptTests(unittest.TestCase):
    def test_exports_are_utf8_text(self) -> None:
        segments = [
            Segment(1.25, 2.5, "Hello 世界", "en", "pc"),
            Segment(3.0, 4.0, "مرحبا", "ar", "mic"),
        ]
        text = to_txt(segments)
        self.assertIn("[PC]", text)
        self.assertIn("[AR]", text)
        self.assertIn("Hello 世界", text)
        markdown = to_markdown(segments)
        self.assertIn("## ", markdown)
        self.assertIn("مرحبا", markdown)
        srt = to_srt(segments)
        self.assertIn("00:00:01,250 --> 00:00:02,500", srt)
        self.assertTrue(srt.startswith("1\n"))
        copied = copy_text(segments, timestamps=False, modes=True, languages=False)
        self.assertNotIn("00:", copied)
        self.assertIn("[Mic]", copied)
        self.assertEqual(format_srt_time(3661.009), "01:01:01,009")

    def test_hallucinations_and_counts(self) -> None:
        self.assertFalse(acceptable_transcript("Thanks for watching!"))
        self.assertFalse(acceptable_transcript("Subtitles by the Amara.org community"))
        self.assertTrue(acceptable_transcript("Thanks for watching the launch with me today."))
        self.assertFalse(acceptable_transcript("..."))
        self.assertFalse(
            acceptable_transcript(
                "maybe",
                no_speech_prob=0.9,
                avg_logprob=-1.4,
                compression_ratio=1.2,
            )
        )
        self.assertEqual(_word_count("hello world"), 2)
        self.assertEqual(_word_count("hello 世界"), 3)


if __name__ == "__main__":
    unittest.main()
