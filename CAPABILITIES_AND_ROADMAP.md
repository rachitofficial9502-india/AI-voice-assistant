# Capabilities & Future Roadmap

This guide explains **what the assistant can do right now**, its current limitations, and **what you can build next along with the exact files/settings to change**.

---

## 1. What the Assistant Can Do Right Now

### Voice & Conversation
- **Push-to-Talk Voice Input**: Click **Speak** in the browser (`frontend/script.js`), talk in **English or Hindi**, and click **Stop** to transcribe locally with `faster-whisper`.
- **Language Guard (English & Hindi Only)**: STT restricts recognition to English (`en`) and Hindi (`hi`) (remapping Urdu/other misdetections cleanly), and the system prompt keeps replies in English or Hindi only.
- **Text Chat Fallback**: Type directly into the input box if you don't want to use the microphone.
- **Contextual Memory**: Remembers the last `MAX_CONVERSATION_HISTORY` (default `20`) messages in memory across follow-up questions (`backend/services/conversation.py`).
- **Conversation Reset**: Click **Reset** to clear conversation history immediately.

### Multiple AI Providers (One-Line Switch)
Change `AI_PROVIDER` in `backend/config.py` (or `.env`) without modifying application logic:
- **`groq`**: Fast cloud free-tier inference (default `llama-3.3-70b-versatile`) with full tool-calling support.
- **`ollama`**: 100% local offline inference (default `phi`, no API key needed).
- **`openai`**: Official OpenAI API (`gpt-4o-mini`) with tool calling.
- **`gemini`**: Official Google Gemini API (`gemini-2.5-flash`) with tool calling.

### Local Speech Output & Animated UI
- **Local Text-to-Speech**: Uses `pyttsx3` (Windows SAPI5 voices) out of the box, or `kokoro-onnx` automatically when model files are present (`backend/services/text_to_speech.py`).
- **Stop Speaking**: Immediately halts audio playback at any time.
- **6-State Audio-Reactive Orb** (`frontend/style.css`, `frontend/script.js`): Visualizes `IDLE`, `LISTENING` (live mic meter), `PROCESSING`, `SPEAKING` (live playback meter), `EXECUTING`, and `ERROR`.

### Built-in Tools & Windows Actions (`backend/tools/`)
When using a tool-capable model (`groq`, `openai`, `gemini`, or Ollama `qwen2.5`/`llama3.2`):
- **Internet Search** (`search_internet`): Opens DuckDuckGo results in your browser and fetches instant summary snippets when available.
- **Open Websites** (`open_website`): Opens shortcuts (`youtube`, `github`, `google`, `chatgpt`, `duckduckgo`, `wikipedia`, `gmail`) or validated `https://` URLs.
- **Open Windows Apps** (`open_application`): Safely launches allowlisted apps (`vscode`, `notepad`, `calculator`, `explorer`, `chrome`, `edge`, `paint`).
- **System Operations** (`get_current_datetime`, `open_folder`): Tells local date/time and opens allowlisted folders (`desktop`, `documents`, `downloads`, `pictures`, `music`, `home`, `project`).

---

## 2. Current Limitations

- **Push-to-talk only**: Requires clicking Speak/Stop (no continuous hands-free wake-word or auto-silence detection yet).
- **In-memory history**: Chat history resets when the FastAPI server restarts.
- **TTS voice quality & Hindi audio**: Out-of-the-box `pyttsx3` uses Windows' installed SAPI5 voice (usually English-only unless you install a Windows Hindi voice pack). `kokoro-onnx` is ready in code, but its model files are not bundled in `models/`.
- **Local `phi` model**: Ollama's `phi:latest` does not support native function/tool calling (so it chats locally, while tool calls require `qwen2.5`/`llama3.2` in Ollama or `groq`/`openai`/`gemini`).
- **Latency**: Each turn waits for full STT + full LLM response + full WAV synthesis before playback starts (not streamed chunk-by-chunk).

---

## 3. Future Roadmap & What Needs to Be Changed

### A. Enable High-Quality Kokoro Neural TTS
- **Goal**: Replace robotic Windows SAPI5 audio with natural Kokoro neural speech.
- **What to change**:
  1. Download `kokoro-v1.0.onnx` and `voices-v1.0.bin` into a `models/` folder in the project root.
  2. Set `TTS_PROVIDER = "kokoro"` and choose a voice (`TTS_VOICE = "af_heart"` or `"hf_alpha"` for Hindi if supported by your voice pack) in `backend/config.py`.
  3. Update `lang=` in `backend/services/text_to_speech.py` (`_synthesize_kokoro`) if switching to Hindi voices.

### B. Full Tool Calling Locally (Without Any Cloud API)
- **Goal**: Open apps, search, and run tools 100% offline with Ollama.
- **What to change**:
  1. Pull a lightweight tool-capable model that fits your 4 GB VRAM RTX 2050:
     ```powershell
     ollama pull qwen2.5:3b
     ```
  2. In `backend/config.py` (or `.env`), change `OLLAMA_MODEL = "qwen2.5:3b"` and `AI_PROVIDER = "ollama"`.

### C. Continuous Hands-Free Conversation (Phase 10 Stretch Goal)
- **Goal**: Speak naturally without clicking buttons, with auto-stop on silence and voice interruption.
- **What to change**:
  1. `frontend/script.js`: Extend `VoiceRecorder` using Web Audio `AnalyserNode` volume thresholds (or `@ricky0123/vad-web`) to detect speech start/end automatically, auto-call `stop()` after ~1.2s of silence, and call `stopSpeaking()` when user speech starts mid-playback.
  2. `frontend/index.html` & `frontend/style.css`: Add a simple `Auto-Listen` toggle button next to `Speak`.

### D. Persistent Conversation Memory Across Restarts
- **Goal**: Keep chat history after closing or restarting the server.
- **What to change**:
  1. `backend/services/conversation.py`: Save/load `self._history` using Python's built-in `sqlite3` (or a JSON file) on append/reset instead of keeping only an in-memory list.
  2. `backend/api/routes.py`: Optionally add session IDs to `/api/chat`, `/api/voice`, and `/api/history`.

### E. Real Web Page Scraping & Summarization for Search
- **Goal**: Summarize live search results (news, docs, weather) instead of relying only on DuckDuckGo's Instant Answer JSON.
- **What to change**:
  1. `requirements.txt`: Add `ddgs` (or `duckduckgo-search`) and `beautifulsoup4`.
  2. `backend/tools/browser.py`: Update `search_internet()` to fetch top 3–5 search snippets and return them to the LLM for summarization.

### F. Streaming Voice & Lower Latency
- **Goal**: Start hearing the assistant speak the first sentence while the rest is still generating.
- **What to change**:
  1. `backend/services/llm/base.py` and providers: Add an `async def stream_chat(...)` generator yielding text chunks.
  2. `backend/api/routes.py` & `frontend/script.js`: Stream sentence-by-sentence audio over WebSockets (`/ws/voice`) or Server-Sent Events (SSE) and queue `Audio` chunks sequentially in the browser.

### G. More Windows Tools & Safety Confirmations
- **Goal**: Control volume, take screenshots, read clipboard, or delete/move files safely.
- **What to change**:
  1. `backend/tools/`: Add new `ToolSpec` definitions and register them in `backend/tools/__init__.py`.
  2. `backend/services/conversation.py` & `frontend/script.js`: For tools with `requires_confirmation=True`, pause execution and return a confirmation prompt to the UI before running the action.
