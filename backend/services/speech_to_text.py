"""Local Speech-to-Text service powered by faster-whisper."""

import asyncio
import logging
import os
from pathlib import Path
import tempfile
from typing import Any

from faster_whisper import WhisperModel

from backend import config

logger = logging.getLogger(__name__)


class STTError(Exception):
    """Raised when audio transcription fails or input audio is invalid."""


class SpeechToTextService:
    """Thread-safe lazy loader for faster-whisper transcription."""

    def __init__(self) -> None:
        self._model: WhisperModel | None = None
        self._lock = asyncio.Lock()

    def _resolve_device_and_compute(self) -> tuple[str, str]:
        preferred = config.STT_DEVICE.lower()
        if preferred == "cuda":
            return "cuda", "float16"
        if preferred == "cpu":
            return "cpu", "int8"

        try:
            import ctypes
            import ctranslate2

            if ctranslate2.get_cuda_device_count() > 0:
                if os.name == "nt":
                    ctypes.WinDLL("cublas64_12.dll")
                return "cuda", "float16"
        except Exception:
            pass
        return "cpu", "int8"

    def _load_model_sync(self) -> WhisperModel:
        if self._model is not None:
            return self._model

        device, compute_type = self._resolve_device_and_compute()
        try:
            logger.info("Loading faster-whisper '%s' on %s (%s)", config.STT_MODEL, device, compute_type)
            self._model = WhisperModel(
                config.STT_MODEL,
                device=device,
                compute_type=compute_type,
            )
        except Exception as exc:
            if device == "cuda":
                logger.warning("CUDA STT init failed (%s); falling back to CPU int8.", exc)
                self._model = WhisperModel(
                    config.STT_MODEL,
                    device="cpu",
                    compute_type="int8",
                )
            else:
                raise STTError(f"Failed to load Whisper model '{config.STT_MODEL}': {exc}") from exc
        return self._model

    def _pick_allowed_language(self, info: Any) -> str:
        """Choose the best language strictly from config.ALLOWED_LANGUAGES ('en', 'hi')."""
        allowed = config.ALLOWED_LANGUAGES
        detected = getattr(info, "language", None)
        if detected in allowed:
            return detected
        # Spoken Urdu and Hindi share audio acoustics; force Hindi Devanagari when Urdu is detected.
        if detected == "ur" and "hi" in allowed:
            return "hi"

        probs = dict(getattr(info, "all_language_probs", None) or [])
        if probs:
            best = max(allowed, key=lambda lang: probs.get(lang, 0.0))
            if probs.get(best, 0.0) > 0.0:
                return best

        return config.DEFAULT_LANGUAGE if config.DEFAULT_LANGUAGE in allowed else allowed[0]

    def _run_whisper(self, model: WhisperModel, audio_path: str, language: str | None) -> tuple[str, str]:
        target_lang = language
        if target_lang is None and config.STT_LANGUAGE in config.ALLOWED_LANGUAGES:
            target_lang = config.STT_LANGUAGE

        segments, info = model.transcribe(
            audio_path,
            language=target_lang,
            vad_filter=True,
            beam_size=1,
            condition_on_previous_text=False,
        )
        seg_list = list(segments)

        detected = getattr(info, "language", None)
        if target_lang is None and detected not in config.ALLOWED_LANGUAGES:
            chosen = self._pick_allowed_language(info)
            logger.info("Restricted STT language '%s' -> '%s'", detected, chosen)
            segments, info = model.transcribe(
                audio_path,
                language=chosen,
                vad_filter=True,
                beam_size=1,
                condition_on_previous_text=False,
            )
            seg_list = list(segments)
            detected = chosen

        text = " ".join(
            seg.text.strip()
            for seg in seg_list
            if getattr(seg, "no_speech_prob", 0.0) <= 0.75
        ).strip()
        final_lang = detected if detected in config.ALLOWED_LANGUAGES else self._pick_allowed_language(info)
        if not text:
            raise STTError("No clear English or Hindi speech detected in the recording.")
        return text, final_lang

    def _transcribe_sync(self, audio_bytes: bytes, suffix: str, language: str | None) -> tuple[str, str]:
        if not audio_bytes or len(audio_bytes) < 200:
            raise STTError("Recorded audio is empty or too short.")

        model = self._load_model_sync()
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                tmp.write(audio_bytes)
                tmp_path = tmp.name

            return self._run_whisper(model, tmp_path, language)
        except STTError:
            raise
        except Exception as exc:
            # If CUDA fails mid-inference (missing cublas/cudnn DLLs), retry once on CPU.
            err_msg = str(exc).lower()
            if self._model is not None and ("cuda" in err_msg or "cublas" in err_msg or "cudnn" in err_msg):
                logger.warning("CUDA transcription error (%s); reloading on CPU int8.", exc)
                self._model = WhisperModel(config.STT_MODEL, device="cpu", compute_type="int8")
                return self._run_whisper(self._model, tmp_path, language)
            raise STTError(f"Transcription failed: {exc}") from exc
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

    async def transcribe(
        self,
        audio_bytes: bytes,
        filename: str = "audio.webm",
        language: str | None = None,
    ) -> tuple[str, str]:
        """Transcribe uploaded audio bytes without persisting files to disk."""
        ext = Path(filename).suffix.lower()
        if ext not in {".webm", ".wav", ".ogg", ".mp3", ".m4a", ".mp4"}:
            ext = ".webm"
        async with self._lock:
            return await asyncio.to_thread(self._transcribe_sync, audio_bytes, ext, language)


stt_service = SpeechToTextService()
