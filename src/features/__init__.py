"""Feature extractors. Pure functions over already-decoded data.

Each extractor takes the cheapest possible input — parsed turns for speech,
raw keyframes for video, a numpy array for audio — and returns a pydantic model.
None of them do I/O, which is what makes them testable without a fixture video.
"""

from src.features.audio import extract_audio_features
from src.features.speech import extract_speech_features
from src.features.video import extract_video_features

__all__ = [
    "extract_audio_features",
    "extract_speech_features",
    "extract_video_features",
]
