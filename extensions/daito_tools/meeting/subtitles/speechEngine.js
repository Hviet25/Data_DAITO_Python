// =========================================================
// VI -> JA Subtitles — Speech Engine (Web Speech API)
// =========================================================
// Wraps SpeechRecognition as an EventTarget so the UI only listens to events:
//   "interim" { id, text }   partial Vietnamese text, changes while speaking
//   "final"   { id, text }   utterance finished (text may be "" = discard)
//   "status"  { state, message }   state: listening | restarting | stopped | error
//
// Chrome ends continuous recognition on its own (silence, ~60s limit, network
// blips), so the engine restarts itself until stop() is called.

const SpeechRecognitionCtor = window.SpeechRecognition || window.webkitSpeechRecognition;

const FATAL_ERRORS = {
  "not-allowed": "Microphone bị chặn. Cho phép micro cho extension này rồi thử lại.",
  "service-not-allowed": "Dịch vụ nhận diện giọng nói bị chặn trong trình duyệt.",
  "audio-capture": "Không tìm thấy micro.",
  "language-not-supported": "Trình duyệt không hỗ trợ nhận diện tiếng Việt.",
};

export class SpeechEngine extends EventTarget {
  constructor(lang = "vi-VN") {
    super();
    this.lang = lang;
    this.recognition = null;
    this.wanted = false; // user wants the mic on
    this.utteranceId = 0;
    this.pendingInterim = "";
    this.recentRestarts = [];
    this.hadFatalError = false;
  }

  static get isSupported() {
    return !!SpeechRecognitionCtor;
  }

  async start() {
    if (!SpeechRecognitionCtor) {
      this._status("error", "Trình duyệt không hỗ trợ Web Speech API (hãy dùng Google Chrome).");
      return;
    }
    if (this.wanted) return;
    this.wanted = true;
    this.hadFatalError = false;

    // Ask for the mic explicitly first: clearer permission prompt and errors
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      stream.getTracks().forEach((t) => t.stop());
    } catch (e) {
      this.wanted = false;
      this._status("error", FATAL_ERRORS["not-allowed"]);
      return;
    }
    if (!this.wanted) return; // stopped while the prompt was open

    this._startRecognition();
  }

  stop() {
    this.wanted = false;
    this._finalizePending();
    try {
      this.recognition?.abort();
    } catch (e) {}
    this.recognition = null;
    this._status("stopped", "Đã tắt micro");
  }

  _emit(type, detail) {
    this.dispatchEvent(new CustomEvent(type, { detail }));
  }

  _status(state, message) {
    this._emit("status", { state, message });
  }

  _finalizePending() {
    if (!this.pendingInterim) return;
    this._emit("final", { id: this.utteranceId, text: this.pendingInterim });
    this.pendingInterim = "";
    this.utteranceId++;
  }

  _startRecognition() {
    const rec = new SpeechRecognitionCtor();
    rec.lang = this.lang;
    rec.continuous = true;
    rec.interimResults = true;
    rec.maxAlternatives = 1;

    rec.onstart = () => this._status("listening", "Đang nghe tiếng Việt...");

    rec.onresult = (event) => {
      let interim = "";
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const result = event.results[i];
        if (result.isFinal) {
          this.pendingInterim = "";
          this._emit("final", { id: this.utteranceId, text: result[0].transcript.trim() });
          this.utteranceId++;
        } else {
          interim += result[0].transcript;
        }
      }
      interim = interim.replace(/\s+/g, " ").trim();
      if (interim && interim !== this.pendingInterim) {
        this.pendingInterim = interim;
        this._emit("interim", { id: this.utteranceId, text: interim });
      }
    };

    rec.onerror = (event) => {
      if (event.error === "no-speech" || event.error === "aborted") return;
      const fatal = FATAL_ERRORS[event.error];
      if (fatal) {
        this.wanted = false;
        this.hadFatalError = true;
        this._status("error", fatal);
      } else {
        this._status("restarting", `Lỗi nhận diện (${event.error}), đang kết nối lại...`);
      }
    };

    rec.onend = () => {
      if (this.recognition !== rec) return; // superseded by stop()/restart
      // Chrome drops unfinished interim text when a session ends; keep it
      this._finalizePending();
      this.recognition = null;
      if (!this.wanted) {
        // After a fatal error keep its message on screen instead of "stopped"
        if (!this.hadFatalError) this._status("stopped", "Đã tắt micro");
        return;
      }
      this._scheduleRestart();
    };

    this.recognition = rec;
    try {
      rec.start();
    } catch (e) {
      this.recognition = null;
      this._scheduleRestart();
    }
  }

  _scheduleRestart() {
    // Restart instantly, but back off if Chrome keeps ending sessions right away
    const now = Date.now();
    this.recentRestarts = this.recentRestarts.filter((t) => now - t < 10000);
    this.recentRestarts.push(now);
    const delay = this.recentRestarts.length > 5 ? 2000 : 0;
    setTimeout(() => {
      if (this.wanted && !this.recognition) this._startRecognition();
    }, delay);
  }
}
