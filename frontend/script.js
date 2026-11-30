const orb = document.getElementById("orb");
const statusLabel = document.getElementById("statusLabel");
const statusHint = document.getElementById("statusHint");
const providerBadge = document.getElementById("providerBadge");
const transcript = document.getElementById("transcript");
const micBtn = document.getElementById("micBtn");
const micText = document.getElementById("micText");
const stopBtn = document.getElementById("stopBtn");
const resetBtn = document.getElementById("resetBtn");
const textForm = document.getElementById("textForm");
const textInput = document.getElementById("textInput");
const sendBtn = document.getElementById("sendBtn");

const STATES = ["IDLE", "LISTENING", "PROCESSING", "SPEAKING", "EXECUTING", "ERROR"];
let currentState = "IDLE";
let currentAudio = null;
let audioCtx = null;
let meterRaf = null;

function setState(nextState, hint = "") {
  currentState = STATES.includes(nextState) ? nextState : "IDLE";
  orb.className = `orb state-${currentState.toLowerCase()}`;
  statusLabel.textContent = currentState;
  if (hint) statusHint.textContent = hint;

  const busy = currentState === "PROCESSING" || currentState === "EXECUTING";
  sendBtn.disabled = busy;
  micBtn.disabled = busy;
  micBtn.classList.toggle("recording", currentState === "LISTENING");
  micText.textContent = currentState === "LISTENING" ? "Stop" : "Speak";
  stopBtn.classList.toggle("hidden", currentState !== "SPEAKING");

  if (currentState !== "LISTENING" && currentState !== "SPEAKING") {
    stopMeter();
  }
}

function appendMessage(role, text) {
  const empty = transcript.querySelector(".empty-note");
  if (empty) empty.remove();
  const div = document.createElement("div");
  div.className = `msg ${role}`;
  div.textContent = text;
  transcript.appendChild(div);
  transcript.scrollTop = transcript.scrollHeight;
}

function appendToolEvents(events) {
  if (!Array.isArray(events) || events.length === 0) return;
  for (const ev of events) {
    const pill = document.createElement("div");
    pill.className = "tool-pill";
    const ok = ev.result && ev.result.ok ? "✓" : "!";
    pill.textContent = `${ok} ${ev.name}`;
    transcript.appendChild(pill);
  }
  transcript.scrollTop = transcript.scrollHeight;
}

function ensureAudioContext() {
  if (!audioCtx) {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    audioCtx = new Ctx();
  }
  if (audioCtx.state === "suspended") {
    audioCtx.resume().catch(() => {});
  }
  return audioCtx;
}

function startMeter(analyser) {
  stopMeter();
  const data = new Uint8Array(analyser.frequencyBinCount);
  const tick = () => {
    analyser.getByteFrequencyData(data);
    let sum = 0;
    for (let i = 0; i < data.length; i++) sum += data[i];
    const avg = sum / data.length / 255;
    const scale = 1 + Math.min(0.28, avg * 0.55);
    document.documentElement.style.setProperty("--orb-scale", scale.toFixed(3));
    meterRaf = requestAnimationFrame(tick);
  };
  tick();
}

function stopMeter() {
  if (meterRaf) {
    cancelAnimationFrame(meterRaf);
    meterRaf = null;
  }
  document.documentElement.style.setProperty("--orb-scale", "1");
}

function stopSpeaking() {
  if (currentAudio) {
    currentAudio.pause();
    currentAudio.currentTime = 0;
    currentAudio = null;
  }
  stopMeter();
  if (currentState === "SPEAKING") {
    setState("IDLE", "Playback stopped.");
  }
}

function playBase64Audio(b64, mime = "audio/wav") {
  stopSpeaking();
  if (!b64) {
    setState("IDLE", "Ready.");
    return;
  }
  const binary = atob(b64);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
  const blob = new Blob([bytes], { type: mime });
  const url = URL.createObjectURL(blob);

  const audio = new Audio(url);
  currentAudio = audio;
  setState("SPEAKING", "Playing response...");

  try {
    const ctx = ensureAudioContext();
    const src = ctx.createMediaElementSource(audio);
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 128;
    src.connect(analyser);
    analyser.connect(ctx.destination);
    startMeter(analyser);
  } catch {
    // Fallback cleanly without reactive meter if AudioContext blocks
  }

  audio.onended = () => {
    URL.revokeObjectURL(url);
    currentAudio = null;
    setState("IDLE", "Ready.");
  };
  audio.onerror = () => {
    URL.revokeObjectURL(url);
    currentAudio = null;
    setState("ERROR", "Failed to play generated audio.");
  };
  audio.play().catch(() => {
    setState("IDLE", "Audio autoplay blocked by browser.");
  });
}

// Reusable Push-to-Talk Recorder (structured so continuous VAD can plug in later)
class VoiceRecorder {
  constructor() {
    this.mediaRecorder = null;
    this.stream = null;
    this.chunks = [];
  }

  get isRecording() {
    return this.mediaRecorder && this.mediaRecorder.state === "recording";
  }

  async start() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      throw new Error("Microphone API is unavailable in this browser.");
    }
    this.stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const ctx = ensureAudioContext();
    const source = ctx.createMediaStreamSource(this.stream);
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 128;
    source.connect(analyser);
    startMeter(analyser);

    const mimeType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
      ? "audio/webm;codecs=opus"
      : "";
    this.chunks = [];
    this.mediaRecorder = mimeType
      ? new MediaRecorder(this.stream, { mimeType })
      : new MediaRecorder(this.stream);

    this.mediaRecorder.ondataavailable = (e) => {
      if (e.data && e.data.size > 0) this.chunks.push(e.data);
    };
    this.mediaRecorder.start();
  }

  stop() {
    return new Promise((resolve, reject) => {
      if (!this.mediaRecorder) return reject(new Error("Recorder not active."));
      this.mediaRecorder.onstop = () => {
        const type = this.mediaRecorder.mimeType || "audio/webm";
        const blob = new Blob(this.chunks, { type });
        this.cleanup();
        resolve(blob);
      };
      this.mediaRecorder.onerror = (e) => {
        this.cleanup();
        reject(e.error || new Error("Recording error."));
      };
      this.mediaRecorder.stop();
    });
  }

  cleanup() {
    stopMeter();
    if (this.stream) {
      this.stream.getTracks().forEach((t) => t.stop());
      this.stream = null;
    }
  }
}

const recorder = new VoiceRecorder();

async function handleResponseData(data) {
  if (data.tool_events && data.tool_events.length > 0) {
    setState("EXECUTING", `Ran ${data.tool_events.map((t) => t.name).join(", ")}`);
    appendToolEvents(data.tool_events);
  }
  appendMessage("assistant", data.reply);
  if (data.audio_base64) {
    playBase64Audio(data.audio_base64, data.audio_mime || "audio/wav");
  } else {
    setState("IDLE", "Ready.");
  }
}

async function sendAudioBlob(blob) {
  if (!blob || blob.size < 250) {
    setState("ERROR", "Recording was empty. Try speaking a bit longer.");
    return;
  }
  setState("PROCESSING", "Transcribing and thinking...");
  const form = new FormData();
  form.append("audio", blob, "recording.webm");
  form.append("speak", "true");

  try {
    const res = await fetch("/api/voice", { method: "POST", body: form });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Voice request failed.");
    appendMessage("user", data.user_text);
    await handleResponseData(data);
  } catch (err) {
    appendMessage("error", err.message);
    setState("ERROR", err.message);
  }
}

async function sendTextMessage(message) {
  stopSpeaking();
  appendMessage("user", message);
  setState("PROCESSING", "Thinking...");
  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message, speak: true }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Chat request failed.");
    await handleResponseData(data);
  } catch (err) {
    appendMessage("error", err.message);
    setState("ERROR", err.message);
  }
}

micBtn.addEventListener("click", async () => {
  stopSpeaking();
  if (!recorder.isRecording) {
    try {
      await recorder.start();
      setState("LISTENING", "Listening... click Stop when done.");
    } catch (err) {
      appendMessage("error", err.message);
      setState("ERROR", err.message);
    }
  } else {
    try {
      const blob = await recorder.stop();
      await sendAudioBlob(blob);
    } catch (err) {
      appendMessage("error", err.message);
      setState("ERROR", err.message);
    }
  }
});

stopBtn.addEventListener("click", stopSpeaking);

resetBtn.addEventListener("click", async () => {
  stopSpeaking();
  await fetch("/api/reset", { method: "POST" });
  transcript.innerHTML = '<div class="empty-note">Conversation reset.</div>';
  setState("IDLE", "Conversation cleared.");
});

textForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const msg = textInput.value.trim();
  if (!msg) return;
  textInput.value = "";
  await sendTextMessage(msg);
});

async function loadHealth() {
  try {
    const res = await fetch("/api/health");
    const data = await res.json();
    providerBadge.textContent = `${data.provider} · ${data.model}`;
    setState("IDLE", "Click Speak to talk, or type below.");
  } catch {
    providerBadge.textContent = "Disconnected";
    setState("ERROR", "Cannot reach backend server.");
  }
}

loadHealth();
