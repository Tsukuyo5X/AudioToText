"""Reuse Whisper's encoder for short, automatically detected speech clips."""

import numpy as np
from faster_whisper import WhisperModel


class PhraseModel(WhisperModel):
    # Each recognizer is used serially by its session worker.
    single_pass = False
    cached = None

    def detect_language(self, *args, **kwargs):
        features = kwargs.get("features")
        if (
            self.single_pass
            and features is not None
            and 1 < features.shape[-1] < self.feature_extractor.nb_max_frames
        ):
            # Match the decoder's content window, which excludes the trailing
            # feature frame. Only Fast and interim recognition use this path.
            kwargs["features"] = features[..., :-1]
            self._detecting = True
            try:
                return super().detect_language(*args, **kwargs)
            finally:
                self._detecting = False
        return super().detect_language(*args, **kwargs)

    def encode(self, features):
        if self.cached is not None:
            previous, encoded = self.cached
            self.cached = None
            if np.array_equal(previous, features):
                return encoded
        encoded = super().encode(features)
        if getattr(self, "_detecting", False):
            self.cached = (features.copy(), encoded)
        return encoded
