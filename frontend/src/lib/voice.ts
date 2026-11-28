"use client";
// Microphone capture with a simple level-based voice activity check:
// recording stops by itself after the speaker pauses, or when the mic is tapped again.
import { useCallback, useEffect, useRef, useState } from "react";

export type MicState = "idle" | "requesting" | "listening" | "processing";

export interface Transcript {
  text: string;
  language_code: string | null;
  provider: string;
  demo: boolean;
}

const SPEECH_RMS = 0.035; // above this counts as speech
const QUIET_RMS = 0.018; // below this counts as a pause
const END_AFTER_MS = 1300; // pause length that ends the turn
const NO_SPEECH_MS = 7000; // give up if nobody speaks
const MAX_MS = 25000;

export class VoiceError extends Error {
  constructor(message: string, public code: string) {
    super(message);
  }
}

export async function transcribe(audio: Blob): Promise<Transcript> {
  let res: Response;
  try {
    res = await fetch("/api/voice/transcribe", {
      method: "POST",
      body: audio,
      headers: { "Content-Type": audio.type || "audio/webm" },
      cache: "no-store",
    });
  } catch {
    throw new VoiceError("Can't reach VoicePay right now. You can type instead.", "network");
  }
  if (!res.ok) {
    let message = "I couldn't understand that. Please try again or type it.";
    let code = "unclear";
    try {
      const d = (await res.json()).detail;
      if (typeof d === "string") message = d;
      else if (d?.message) ({ message, code } = d);
    } catch {
      /* not JSON */
    }
    throw new VoiceError(message, code);
  }
  return res.json();
}

/** Records one spoken turn. `onAudio` gets the recording once the speaker stops. */
export function useRecorder(onAudio: (audio: Blob) => void, onError: (message: string) => void) {
  const [state, setState] = useState<MicState>("idle");
  const [level, setLevel] = useState(0);
  const stopRef = useRef<(() => void) | null>(null);
  const cb = useRef({ onAudio, onError });
  cb.current = { onAudio, onError };

  const stop = useCallback(() => stopRef.current?.(), []);

  const start = useCallback(async () => {
    if (stopRef.current) return;
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      cb.current.onError("This browser can't record audio. Please type instead.");
      return;
    }
    setState("requesting");
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
    } catch (e) {
      setState("idle");
      const denied = e instanceof DOMException && (e.name === "NotAllowedError" || e.name === "SecurityError");
      cb.current.onError(
        denied
          ? "Microphone access is off. Allow it in your browser settings, or type instead."
          : "No microphone found. Please type instead.",
      );
      return;
    }

    const ctx = new AudioContext();
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 1024;
    ctx.createMediaStreamSource(stream).connect(analyser);
    const buf = new Float32Array(analyser.fftSize);
    const mime = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg"].find((m) => MediaRecorder.isTypeSupported(m));
    const rec = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
    const chunks: Blob[] = [];
    rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);

    const began = performance.now();
    let heard = false;
    let quietSince = 0;
    let raf = 0;
    let done = false;

    const finish = (send: boolean) => {
      if (done) return;
      done = true;
      cancelAnimationFrame(raf);
      stopRef.current = null;
      rec.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        ctx.close().catch(() => undefined);
        setLevel(0);
        if (!send) return setState("idle");
        if (!heard) {
          setState("idle");
          cb.current.onError("I didn't hear anything. Tap the mic and speak, or type instead.");
          return;
        }
        setState("processing");
        cb.current.onAudio(new Blob(chunks, { type: rec.mimeType || "audio/webm" }));
      };
      rec.state !== "inactive" ? rec.stop() : rec.onstop?.(new Event("stop"));
    };

    const tick = () => {
      analyser.getFloatTimeDomainData(buf);
      let sum = 0;
      for (let i = 0; i < buf.length; i++) sum += buf[i] * buf[i];
      const rms = Math.sqrt(sum / buf.length);
      setLevel(Math.min(1, rms * 8));
      const now = performance.now();
      if (rms > SPEECH_RMS) {
        heard = true;
        quietSince = 0;
      } else if (heard && rms < QUIET_RMS) {
        quietSince ||= now;
        if (now - quietSince > END_AFTER_MS) return finish(true);
      }
      if (!heard && now - began > NO_SPEECH_MS) return finish(true);
      if (now - began > MAX_MS) return finish(true);
      raf = requestAnimationFrame(tick);
    };

    stopRef.current = () => finish(true);
    rec.start(250);
    setState("listening");
    raf = requestAnimationFrame(tick);
  }, []);

  /** Call when the transcript (or an error) has come back. */
  const settle = useCallback(() => setState("idle"), []);

  useEffect(() => () => stopRef.current?.(), []);
  return { state, level, start, stop, settle };
}
