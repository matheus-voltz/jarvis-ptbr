// Audio capture and level analysis (Web Audio API). Knows nothing about the orb.
// Two sources feed one level: the microphone (listening) and the TTS playback (speaking).

export class JarvisAudio {
  constructor() {
    this.ctx = null;
    this.micAnalyser = null;
    this.ttsAnalyser = null;
    this.micStream = null;
    this._micBuf = null;
    this._ttsBuf = null;
  }

  _ensureContext() {
    if (!this.ctx) this.ctx = new (window.AudioContext || window.webkitAudioContext)();
    if (this.ctx.state === 'suspended') this.ctx.resume();
    return this.ctx;
  }

  /** Ask for the microphone. Must follow a user gesture in most browsers. */
  async startMic() {
    const ctx = this._ensureContext();
    this.micStream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true },
    });
    const src = ctx.createMediaStreamSource(this.micStream);
    this.micAnalyser = ctx.createAnalyser();
    this.micAnalyser.fftSize = 512;
    src.connect(this.micAnalyser); // analyser only, never routed to speakers
    this._micBuf = new Float32Array(this.micAnalyser.fftSize);
  }

  stopMic() {
    if (this.micStream) this.micStream.getTracks().forEach((t) => t.stop());
    this.micStream = null;
    this.micAnalyser = null;
  }

  /** Analyse a TTS <audio> element so the orb pulses with the spoken voice. */
  attachTtsElement(el) {
    const ctx = this._ensureContext();
    const src = ctx.createMediaElementSource(el); // element can only be wrapped once
    this.ttsAnalyser = ctx.createAnalyser();
    this.ttsAnalyser.fftSize = 512;
    src.connect(this.ttsAnalyser);
    this.ttsAnalyser.connect(ctx.destination); // keep the sound audible
    this._ttsBuf = new Float32Array(this.ttsAnalyser.fftSize);
  }

  /** RMS of an analyser, mapped to 0..1 with a gentle curve. */
  _rms(analyser, buf) {
    if (!analyser) return 0;
    analyser.getFloatTimeDomainData(buf);
    let sum = 0;
    for (let i = 0; i < buf.length; i++) sum += buf[i] * buf[i];
    const rms = Math.sqrt(sum / buf.length);
    return Math.min(1, Math.pow(rms * 4.0, 0.7));
  }

  /** Current level 0..1 from whichever source is active (max of mic and TTS). */
  level() {
    return Math.max(this._rms(this.micAnalyser, this._micBuf), this._rms(this.ttsAnalyser, this._ttsBuf));
  }
}
