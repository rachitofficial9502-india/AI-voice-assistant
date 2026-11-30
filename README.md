# Nova — Personal AI Voice Assistant (Windows)

A minimal, modular, provider-independent AI voice assistant built with FastAPI, local `faster-whisper` STT, local `kokoro-onnx` / `pyttsx3` TTS, and an animated voice orb UI.

## Supported AI Providers
Switch providers in one place (`backend/config.py` or `.env`):
- **Groq** (`groq`) — fast free-tier cloud models (e.g. `llama-3.3-70b-versatile`)
- **Ollama** (`ollama`) — 100% local, zero paid APIs (e.g. `phi`, `llama3.2`, `qwen2.5`)
- **OpenAI** (`openai`) — official OpenAI API
- **Google Gemini** (`gemini`) — official Gemini API

## Quick Setup (Windows)

1. **Create and activate the Python 3.12 virtual environment** (already set up in `.venv`):
   ```powershell
   py -3.12 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

2. **Configure environment variables**:
   Copy `.env.example` to `.env` and set your preferred `AI_PROVIDER` and API key (for `groq`, `openai`, or `gemini`; not needed for `ollama`):
   ```powershell
   Copy-Item .env.example .env
   ```

3. **Run the server**:
   ```powershell
   .\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload
   ```
   Open [http://127.0.0.1:8000](http://127.0.0.1:8000) in Chrome or Edge.

## Optional: Enable Kokoro Neural TTS
If `models/kokoro-v1.0.onnx` and `models/voices-v1.0.bin` are placed in `models/`, `kokoro-onnx` is used automatically; otherwise the assistant falls back to Windows `pyttsx3` (SAPI5) with zero extra setup.

## Running Tests
```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
