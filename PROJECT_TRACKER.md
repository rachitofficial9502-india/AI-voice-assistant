# Project Tracker: Personal AI Voice Assistant

This file tracks hardware inspection, architecture decisions, dependencies, phase progress, and verification results.

---

## 1. Environment & Hardware Inspection

| Component | Detected Specification | Notes |
|---|---|---|
| OS | Windows (10.0.26200) | Windows 11 |
| CPU | 12th Gen Intel Core i5-12450HX | Modern x64 CPU |
| RAM | ~11.71 GB | Keep local models lightweight (<= 4B params) |
| GPU | NVIDIA GeForce RTX 2050 (4096 MiB VRAM) + Intel UHD Graphics | 4 GB VRAM; `ctranslate2` detects CUDA (`float16`), with automatic CPU `int8` fallback |
| Python | 3.13.7 (default), 3.12.10, 3.11.9 | Using **Python 3.12.10** in `.venv` for full prebuilt wheel compatibility |
| Ollama | Installed (`v0.32.3`), `phi:latest` present locally | Fits 4 GB VRAM / 11.7 GB RAM |
| Git | Installed | — |
| FFmpeg | Not on PATH | Handled via `faster-whisper`'s bundled `av` (PyAV) wheel |

---

## 2. Implemented File Structure (Minimal & Modular)

- `backend/config.py` — Central configuration (`AI_PROVIDER`, model names, `.env` API keys, STT/TTS settings).
- `backend/main.py` — FastAPI app + static frontend serving.
- `backend/api/schemas.py` — Pydantic request/response models.
- `backend/api/routes.py` — `/api/health`, `/api/chat`, `/api/voice`, `/api/reset`, `/api/history`.
- `backend/services/llm/`:
  - `base.py` — Common `BaseLLMProvider` interface + normalized `LLMMessage`, `LLMResponse`, `ToolCall`, `LLMError`, and shared OpenAI-compatible helpers.
  - `ollama_provider.py` — Local Ollama `/api/chat` provider (with automatic non-tool fallback for lightweight models like `phi`).
  - `openai_provider.py` — Official `openai` async provider.
  - `groq_provider.py` — Official `groq` async provider (free-tier cloud inference).
  - `gemini_provider.py` — Official `google-genai` async provider.
  - `factory.py` — `create_llm_provider()` reading `config.AI_PROVIDER`.
- `backend/services/speech_to_text.py` — Local `faster-whisper` transcription with CUDA -> CPU `int8` fallback and temp file cleanup.
- `backend/services/text_to_speech.py` — `kokoro-onnx` primary (when `models/kokoro-v1.0.onnx` & `models/voices-v1.0.bin` exist) with automatic `pyttsx3` Windows SAPI5 fallback (`CoInitialize` safe).
- `backend/services/conversation.py` — Provider-independent `ConversationManager` with history cap, reset, and tool-call execution loop.
- `backend/tools/`:
  - `registry.py` — Central `ToolRegistry` with parameter validation.
  - `browser.py` — `search_internet` (DuckDuckGo) and `open_website` (allowlisted shortcuts + strict `http`/`https` validation).
  - `applications.py` — `open_application` allowlisted Windows launcher (`notepad`, `calculator`, `explorer`, `paint`, `chrome`, `edge`, `vscode`, `shell=False`).
  - `system.py` — `get_current_datetime` and allowlisted `open_folder`.
- `frontend/`:
  - `index.html`, `style.css`, `script.js` — Minimal animated orb UI (`IDLE`, `LISTENING`, `PROCESSING`, `SPEAKING`, `EXECUTING`, `ERROR`), Web Audio mic & playback reactivity, push-to-talk `VoiceRecorder`, stop-speaking, reset, and transcript.
- `tests/`:
  - `test_providers.py` — Provider factory + normalized response/tool-call tests for Ollama, OpenAI, Gemini, and Groq.
  - `test_tools_and_conversation.py` — Tool validation/security checks, conversation context + tool loop, and FastAPI route tests.
- `.env.example`, `.gitignore`, `requirements.txt`, `README.md`, `CAPABILITIES_AND_ROADMAP.md`, `EXPANSION_AND_SCREEN_AGENT_GUIDE.md`.

---

## 3. Phase Progress

- [x] Phase 0: Environment & hardware inspection
- [x] Phase 1: Foundation (`.venv`, `config.py`, FastAPI skeleton, basic frontend)
- [x] Phase 2: Provider Architecture (`ollama`, `openai`, `gemini`, `groq` + factory + tests)
- [x] Phase 3 & 4: Voice Recording & Local STT (`faster-whisper`)
- [x] Phase 5: AI Conversation Manager + Context
- [x] Phase 6: Speech Generation (`kokoro-onnx` / `pyttsx3` fallback) + Stop Speaking
- [x] Phase 7 & 8: Complete Voice Experience + Animated Orb UI
- [x] Phase 9: Assistant Tools & Actions (Search, Websites, Windows Apps, System Info)
- [x] Verification & Documentation

---

## 4. Verification Log

1. **Dependencies (`.venv`, Python 3.12.10)**: Installed `fastapi`, `uvicorn[standard]`, `python-dotenv`, `python-multipart`, `httpx`, `pydantic`, `openai`, `google-genai`, `groq`, `faster-whisper`, `kokoro-onnx`, `pyttsx3`, `soundfile`, `pytest`, `pytest-asyncio`.
2. **Phase 1 Smoke Test**: `GET /api/health` returned `200` (`provider='ollama'`, `model='phi'`); `GET /` returned `200`.
3. **Security Fix Caught by Tests**: `open_website` originally prefixed `https://` onto `javascript:alert(1)` because it lacked `://`. Fixed scheme check to reject any colon-prefixed string not starting with `http://` or `https://` and verified spaces/missing hostnames are rejected.
4. **Full Pytest Suite**: `7 passed in 2.48s` (`tests/test_providers.py` + `tests/test_tools_and_conversation.py` with mocked LLM/STT/TTS calls for deterministic CI).
5. **Local Audio Check**: Verified `tts_service.synthesize('Voice engine ready.')` produced `74542 bytes` of WAV audio via `pyttsx3`; verified `SpeechToTextService._resolve_device_and_compute()` detected `('cuda', 'float16')` on the RTX 2050.
6. **Live Voice Bug Fix (`av` & CUDA DLL)**:
   - `faster-whisper==1.2.1` calls `av.open(..., metadata_errors="ignore")`, which broke under `av==19.0.2`. Downgraded to `av==16.1.0` and pinned `av>=11.0.0,<17.0.0` in `requirements.txt`.
   - Added `cublas64_12.dll` availability check in `SpeechToTextService._resolve_device_and_compute()` so Windows machines without CUDA 12 runtime go straight to CPU `int8` without a failed CUDA load first.
   - Verified `models--Systran--faster-whisper-small` is cached locally and real TTS -> STT round-trip returned `'Hello Nova, what time is it?'` (`lang: en`).
