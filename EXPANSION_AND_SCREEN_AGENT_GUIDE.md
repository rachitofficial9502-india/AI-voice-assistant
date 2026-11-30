# Expansion Guide: Continuous Mode, App Actions & Screen-Watching Agent

This document explains how to upgrade **Nova** from its current push-to-talk + app-launcher setup into:
1. **Continuous hands-free conversation**
2. **Smart app & website actions** (e.g., searching YouTube videos, operating Calculator)
3. **A Screen-Watching & Action Agent** (separate multimodal vision + GUI control module)

---

## 1. Updating to Continuous Working (Hands-Free Voice Mode)

Right now, `VoiceRecorder` in `frontend/script.js` records only while you manually click **Speak** and **Stop**. To make it work continuously like ChatGPT Voice Mode:

### How the Loop Works
```text
[Auto-Listen ON]
      |
      v
Mic Stream (AnalyserNode / VAD)
  |-- Silence ------------------> stay in IDLE / LISTENING (ring buffer)
  |-- Speech detected ----------> start MediaRecorder chunk capture
  |-- Silence for ~1.2s --------> stop & POST /api/voice -> PROCESSING -> SPEAKING
  |-- User speaks mid-playback -> stopSpeaking() immediately (Barge-in) & listen
```

### Exact Changes Needed

1. **Frontend UI (`frontend/index.html`, `frontend/style.css`)**
   - Add an **Auto-Listen** toggle button next to `Speak` (e.g., `#autoListenBtn`).
   - Add an indicator state when hands-free mode is armed (waiting quietly for speech).

2. **Frontend Audio & VAD (`frontend/script.js`)**
   - Keep a single `navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } })` stream open while Auto-Listen is active.
   - **Option A (Minimal, Zero External Libraries)**:
     - Inside `VoiceRecorder`, inspect `analyser.getByteTimeDomainData(...)` every animation frame to compute RMS volume.
     - When RMS exceeds a calibration threshold for `> 150ms`, start recording (`MediaRecorder`).
     - When RMS stays below threshold for `1200ms`, stop `MediaRecorder`, send the blob to `/api/voice`, and pause mic capture (or wait for barge-in threshold) while `PROCESSING`.
   - **Option B (Higher Accuracy in Noisy Rooms)**:
     - Load `@ricky0123/vad-web` (Silero VAD in WebAssembly) in `frontend/index.html`.
     - Trigger `onSpeechStart` (also call `stopSpeaking()` for instant interruption!) and `onSpeechEnd(audioFloat32)` -> encode to WAV and upload to `/api/voice`.

3. **Backend Interruptibility & Lower Latency (`backend/api/routes.py`)**
   - Keep `POST /api/voice` working for push-to-talk, or add a WebSocket endpoint `@router.websocket("/ws/voice")` so audio upload, STT, LLM, and TTS happen over one persistent connection with cancellation support if the user interrupts mid-response.
   - Allow `AbortController` on `fetch("/api/voice", { signal })` in `frontend/script.js` so interrupting cancels stale UI updates.

---

## 2. Expanding Capabilities: YouTube Search & Operating Apps (e.g. Calculator)

Right now:
- `backend/tools/browser.py` only opens `https://www.youtube.com` or a DuckDuckGo search page.
- `backend/tools/applications.py` only launches `calc.exe` via `subprocess.Popen([exe], shell=False)`.

### A. Open YouTube & Search (or Auto-Play) a Requested Video
Edit `backend/tools/browser.py`:

1. **Add `search_youtube(query: str, play_first: bool = False)`**:
   - **Search Results Page (Zero dependencies)**:
     ```python
     url = f"https://www.youtube.com/results?search_query={quote_plus(query)}"
     webbrowser.open(url)
     ```
   - **Open/Play the Top Video Directly (Optional)**:
     - Add `yt-dlp` to `requirements.txt` and resolve the first search result ID without downloading video:
       - Run `yt-dlp "ytsearch1:{query}" --get-id --no-warnings` (or use `yt_dlp.YoutubeDL({"quiet": True, "extract_flat": True})` in `asyncio.to_thread`), then open `https://www.youtube.com/watch?v={video_id}` via `webbrowser.open`.
2. **Register in `BROWSER_TOOLS`** inside `backend/tools/browser.py` (automatically picked up by `backend/tools/__init__.py` and exposed to Groq/OpenAI/Gemini/tool-capable Ollama models).

### B. Perform Operations Inside Calculator (and Other Desktop Apps)
Depending on whether you want **accurate math + visible Calculator** or **true GUI button clicking**:

1. **Approach 1 — Windows UI Automation (`pywinauto`) for Real App Control**
   - Install `pywinauto` in `.venv` (`pip install pywinauto`) and add it to `requirements.txt`.
   - Create a dedicated tool (e.g., `use_calculator(expression: str)` in `backend/tools/applications.py`):
     - Ensure Calculator is open (`subprocess.Popen(["calc.exe"])` or attach if already running).
     - Connect using Windows UI Automation backend:
       ```python
       from pywinauto import Desktop
       calc = Desktop(backend="uia").window(title="Calculator")
       ```
     - Map characters (`0-9`, `+`, `-`, `*`, `/`, `=`, `C`) to Calculator UIA button names or `type_keys`, click them visibly on screen, and read the `CalculatorResults` text element back to return `{"expression": expression, "result": result}` to the LLM!
   - **Note**: Standard Windows 11 Calculator is a UWP app whose `calc.exe` spawns `CalculatorApp.exe`, so `Desktop(backend="uia").window(title="Calculator")` is much more reliable than `Application().connect(path="calc.exe")`.

2. **Approach 2 — Safe Local Math Tool (`calculate_math`) + Optional Display**
   - If you just want reliable math results spoken aloud, parse expressions safely with Python's `ast` module (allowing only numbers and `+ - * / ** % ()`)—never `eval()`—and optionally open Calculator only when asked.

3. **Security Rule to Keep**
   - Keep `ToolRegistry` allowlist validation in `backend/tools/registry.py`. Every new app action (`use_calculator`, `media_play_pause`, `search_youtube`) must be a strictly typed `ToolSpec`, never free-form shell or arbitrary `type_keys` on unverified windows.

---

## 3. Separate Module: Watching Your Screen & Performing Actions

Making the assistant **see your screen** and **click/type where you ask** is a separate **Screen-Watching Vision Agent**. Treat it as an explicit mode you turn ON/OFF for privacy and safety.

### Architecture Overview
```text
User Voice/Text ("Click the Submit button" / "What error is on my screen?")
      |
      v
[1. Screen Capture] -> mss + Pillow (resize to ~1280px wide, JPEG/PNG base64)
      |
      v
[2. Multimodal LLM] -> Receives screenshot + user request + screen tools
      |
      v
[3. Grounding & Safety Gate] -> Checks coordinates / asks confirmation if risky
      |
      v
[4. GUI Executor] -> pyautogui / pywinauto clicks, types, scrolls, or hotkeys
      |
      v
[5. Verify] -> Optional follow-up screenshot to confirm the action succeeded
```

### Step-by-Step Implementation Plan

#### Step 1: Install Vision & GUI Control Dependencies
Add to `requirements.txt`:
- `mss` (ultra-fast multi-monitor Windows screen capture)
- `pillow` (resize/compress screenshots before sending to LLM)
- `pyautogui` (mouse move, click, double-click, scroll, keyboard typing, hotkeys)
- `uiautomation` or `pywinauto` (optional: inspect Windows UI element bounding boxes so clicks are exact instead of guessing pixel coordinates)

#### Step 2: Add Image Support to the LLM Abstraction (`backend/services/llm/`)
- **`backend/services/llm/base.py`**:
  - Add `images: list[dict[str, str]] = field(default_factory=list)` (e.g., `{"mime": "image/jpeg", "data": "<base64>"}`) to `LLMMessage`.
- **Provider updates**:
  - `gemini_provider.py`: Convert each image into `types.Part.from_bytes(data=base64.b64decode(...), mime_type=...)` (works great with `gemini-2.5-flash`).
  - `openai_provider.py`: Send `"content": [{"type": "text", ...}, {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}}]`.
  - `groq_provider.py`: Same OpenAI multimodal format; set `GROQ_VISION_MODEL` in `backend/config.py` (e.g., a Groq Llama 4 vision model) when images are attached.
  - `ollama_provider.py`: Attach `"images": [b64, ...]` on the message dict for local vision models (note: with 4 GB VRAM, use a small vision model or stick to Gemini/Groq for screen vision).

#### Step 3: Build the Screen Service & Tools (`backend/services/screen.py` & `backend/tools/screen_agent.py`)
1. **`capture_screen()`**:
   - Capture the primary monitor with `mss`, note original resolution `(orig_w, orig_h)` vs resized `(scaled_w, scaled_h)`, and return the base64 image + scale factors `scale_x = orig_w / scaled_w`, `scale_y = orig_h / scaled_h`.
2. **Coordinate-Scaled Actions** (using `pyautogui` with `pyautogui.FAILSAFE = True` so moving the mouse to `(0, 0)` aborts instantly):
   - `screen_click(x: int, y: int, button: str = "left", double: bool = False)` — multiplies `(x, y)` by `(scale_x, scale_y)` before clicking.
   - `screen_type(text: str, press_enter: bool = False)` — types into the currently focused field.
   - `screen_scroll(clicks: int)` — scrolls up/down.
   - `screen_hotkey(keys: list[str])` — restricted to an allowlist of safe shortcuts (e.g. `ctrl+c`, `ctrl+v`, `ctrl+f`, `alt+tab`, blocking destructive combos like `alt+f4` unless confirmed).
3. **Optional Precision Upgrade (Set-of-Mark / UIA Boxes)**:
   - Draw numbered boxes around clickable Windows UI elements (via `uiautomation`) or a coordinate grid onto the screenshot before sending it to the LLM. Asking the LLM `"click box #12"` is far more accurate than asking it to guess raw `(x, y)` pixels.

#### Step 4: Separate "Screen Watch" Mode & Confirmation Gate
- **Privacy Controls**:
  - Add a **Watch Screen** toggle in `frontend/index.html` (`OFF` by default) and `SCREEN_WATCH_ENABLED` in `backend/config.py`.
  - Capture screenshots **on demand** (when you ask a screen-related question or give a screen command) rather than streaming your desktop constantly.
- **Safety Confirmation Flow**:
  - In `backend/tools/registry.py`, `ToolSpec.requires_confirmation` already exists. Set `requires_confirmation = True` for `screen_click`, `screen_type`, and `screen_hotkey` when interacting outside safe read-only observation.
  - Update `backend/services/conversation.py` and `frontend/script.js` so actions requiring confirmation pause and ask *"Click Submit at (640, 480)?"* before executing.
- **Separate Agent Loop (Multi-Step Tasks)**:
  - For tasks like *"Open YouTube, search lo-fi beats, and click the first video"*, run a bounded loop (e.g., max 5 steps):
    `capture_screen()` → `LLM decides next action` → `execute action` → `wait 0.8s` → `capture_screen()` → repeat until done or user says Stop.

---

## 4. Summary Checklist of Files to Add or Update

| Feature | Files to Modify | New Files to Create | New Packages |
|---|---|---|---|
| Continuous Voice Mode | `frontend/index.html`, `frontend/style.css`, `frontend/script.js`, `backend/api/routes.py` | — | Optional `@ricky0123/vad-web` |
| YouTube Search & Calculator Control | `backend/tools/browser.py`, `backend/tools/applications.py`, `requirements.txt` | — | `yt-dlp` (optional), `pywinauto` |
| Screen Watching & Actions | `backend/config.py`, `backend/services/llm/*.py`, `backend/services/conversation.py`, `frontend/*`, `requirements.txt` | `backend/services/screen.py`, `backend/tools/screen_agent.py` | `mss`, `pillow`, `pyautogui`, `uiautomation` |
