import io
import threading

from faster_whisper import WhisperModel

_whisper_model: WhisperModel | None = None
_model_lock = threading.Lock()

def get_whisper_model() -> WhisperModel:
    """Lazily load and return a single shared faster-whisper base.en model instance."""
    global _whisper_model
    if _whisper_model is None:
        with _model_lock:
            if _whisper_model is None:
                _whisper_model = WhisperModel(
                    "base.en",
                    device="cpu",
                    compute_type="int8",
                )

    return _whisper_model

def transcribe_audio(audio_bytes: bytes) -> str:
    """Lazily load and return a single shared faster-whisper base.en model instance"""
    model = get_whisper_model()
    audio_stream = io.BytesIO(audio_bytes)

    segments, _ = model.transcribe(
        audio_stream,
        language="en",
        vad_filter=True,
    )

    parts = [segment.text.strip() for segment in segments if segment.text.strip()]
    return " ".join(parts)
