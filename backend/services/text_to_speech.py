"""Local Text-to-Speech service: Kokoro ONNX primary with pyttsx3 Windows SAPI5 fallback."""

import asyncio
import io
import logging
import os
from pathlib import Path
import tempfile

import soundfile as sf

from backend import config

logger = logging.getLogger(__name__)

MODELS_DIR = config.BASE_DIR / "models"
KOKORO_MODEL_PATH = MODELS_DIR / "kokoro-v1.0.onnx"
KOKORO_VOICES_PATH = MODELS_DIR / "voices-v1.0.bin"


class TTSError(Exception):
    """Raised when all TTS engines fail to synthesize audio."""


class TextToSpeechService:
    """Synthesizes speech audio bytes locally, independent of the LLM provider."""

    def __init__(self) -> None:
        self._kokoro = None
        self._lock = asyncio.Lock()

    def _get_kokoro(self):
        if self._kokoro is not None:
            return self._kokoro
        if not (KOKORO_MODEL_PATH.exists() and KOKORO_VOICES_PATH.exists()):
            return None
        try:
            from kokoro_onnx import Kokoro

            self._kokoro = Kokoro(str(KOKORO_MODEL_PATH), str(KOKORO_VOICES_PATH))
            return self._kokoro
        except Exception as exc:
            logger.warning("Kokoro TTS unavailable (%s); using pyttsx3 fallback.", exc)
            return None

    def _synthesize_kokoro(self, text: str) -> bytes:
        kokoro = self._get_kokoro()
        if kokoro is None:
            raise RuntimeError("Kokoro model files not found")
        samples, sample_rate = kokoro.create(
            text,
            voice=config.TTS_VOICE,
            speed=1.0,
            lang="en-us",
        )
        buf = io.BytesIO()
        sf.write(buf, samples, sample_rate, format="WAV")
        return buf.getvalue()

    def _synthesize_pyttsx3(self, text: str) -> bytes:
        import pyttsx3

        co_initialized = False
        try:
            import pythoncom

            pythoncom.CoInitialize()
            co_initialized = True
        except Exception:
            pass

        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
                tmp_path = tmp.name

            engine = pyttsx3.init()
            engine.setProperty("rate", 185)
            engine.save_to_file(text, tmp_path)
            engine.runAndWait()
            engine.stop()

            data = Path(tmp_path).read_bytes()
            if not data:
                raise TTSError("pyttsx3 produced empty audio.")
            return data
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
            if co_initialized:
                try:
                    import pythoncom

                    pythoncom.CoUninitialize()
                except Exception:
                    pass

    def _synthesize_sync(self, text: str) -> tuple[bytes, str]:
        cleaned = (text or "").strip()
        if not cleaned:
            raise TTSError("Cannot synthesize empty text.")

        if config.TTS_PROVIDER == "kokoro":
            try:
                return self._synthesize_kokoro(cleaned), "kokoro"
            except Exception as exc:
                logger.info("Kokoro skipped (%s); falling back to pyttsx3.", exc)

        try:
            return self._synthesize_pyttsx3(cleaned), "pyttsx3"
        except Exception as exc:
            raise TTSError(f"TTS synthesis failed: {exc}") from exc

    async def synthesize(self, text: str) -> tuple[bytes, str]:
        """Return (wav_bytes, engine_name) asynchronously without blocking the event loop."""
        async with self._lock:
            return await asyncio.to_thread(self._synthesize_sync, text)


tts_service = TextToSpeechService()
