import io
import threading

from faster_whisper import WhisperModel

_whisper_model: WhisperModel | None = None
_model_lock = threading.Lock()


class STTModelLoadError(RuntimeError):
    """Raised when the Whisper model cannot be initialized or downloaded."""


def get_whisper_model() -> WhisperModel:
    # Lazily load and return a single shared faster-whisper base.en model instance.
    global _whisper_model
    if _whisper_model is None:
        with _model_lock:
            if _whisper_model is None:
                try:
                    _whisper_model = WhisperModel(
                        "base.en",
                        device="cpu",
                        compute_type="int8",
                    )
                except Exception as exc:
                    raise STTModelLoadError(
                        "Failed to load speech-to-text model."
                    ) from exc

    return _whisper_model


def transcribe_audio(audio_bytes: bytes) -> str:
    # Transcribe in-memory audio bytes to English text using the shared Whisper model.
    model = get_whisper_model()
    audio_stream = io.BytesIO(audio_bytes)

    segments, _ = model.transcribe(
        audio_stream,
        language="en",
    )

    parts = [segment.text.strip() for segment in segments if segment.text.strip()]
    return " ".join(parts)