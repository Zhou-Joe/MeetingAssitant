import { useCallback, useEffect, useRef, useState } from "react";

export type AudioSource = "mic" | "display";

/**
 * useAudioCapture — captures audio and emits 16kHz mono PCM frames.
 *
 * Two sources:
 *   "mic"     — getUserMedia (microphone). Good for in-person meetings.
 *   "display" — getDisplayMedia with audio. Captures a browser TAB's audio
 *               output (or the whole screen's). This is how you transcribe
 *               a video call / YouTube video / any tab playing audio, without
 *   FunASR expects 16kHz mono 16-bit PCM. The browser usually gives 44.1/48kHz
 *   stereo float; we resample.
 *
 * Returns:
 *   start(source) — request permission and begin streaming
 *   stop()        — stop and release
 *   status        — "idle" | "requesting" | "active" | "denied" | "error"
 *   error         — last error message, if any
 *   level         — input level 0–1 for the meter
 *   source        — current active source (or null)
 */
export function useAudioCapture(onFrame: (pcm: ArrayBuffer) => void) {
  const [status, setStatus] = useState<
    "idle" | "requesting" | "active" | "denied" | "error"
  >("idle");
  const [error, setError] = useState<string | null>(null);
  const [level, setLevel] = useState(0);
  const [source, setSource] = useState<AudioSource | null>(null);

  const ctxRef = useRef<AudioContext | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const sourceRef = useRef<MediaStreamAudioSourceNode | null>(null);
  const nodeRef = useRef<ScriptProcessorNode | null>(null);
  const onFrameRef = useRef(onFrame);
  useEffect(() => {
    onFrameRef.current = onFrame;
  }, [onFrame]);

  const start = useCallback(async (src: AudioSource = "mic") => {
    if (ctxRef.current) return; // already running
    setStatus("requesting");
    setError(null);
    try {
      let stream: MediaStream;
      if (src === "display") {
        // getDisplayMedia: user picks a tab/window/screen to share.
        // { audio: true } asks for the tab's audio. Works in Chrome/Edge.
        // Firefox only captures audio for "whole screen"; Safari support varies.
        stream = await navigator.mediaDevices.getDisplayMedia({
          audio: {
            // suppress noise config can strip tab audio on some browsers — keep minimal
            echoCancellation: false,
            noiseSuppression: false,
            autoGainControl: false,
          },
          video: true, // required — browsers won't share audio without video
        });
        // Check we actually got audio tracks; user may have unchecked "share audio".
        if (stream.getAudioTracks().length === 0) {
          stream.getTracks().forEach((t) => t.stop());
          throw new Error(
            "No tab audio — when sharing, check 'Share tab audio' (Chrome) or 'Share system audio'."
          );
        }
        // Discard video tracks — we only want audio.
        stream.getVideoTracks().forEach((t) => {
          t.stop();
          stream.removeTrack(t);
        });
      } else {
        stream = await navigator.mediaDevices.getUserMedia({
          audio: {
            channelCount: 1,
            echoCancellation: true,
            noiseSuppression: true,
          },
        });
      }
      streamRef.current = stream;
      setSource(src);

      const ctx = new AudioContext();
      ctxRef.current = ctx;
      const node = ctx.createMediaStreamSource(stream);
      sourceRef.current = node;

      const proc = ctx.createScriptProcessor(4096, 1, 1);
      nodeRef.current = proc;

      proc.onaudioprocess = (e) => {
        const input = e.inputBuffer.getChannelData(0);
        let sum = 0;
        for (let i = 0; i < input.length; i++) sum += input[i] * input[i];
        const rms = Math.sqrt(sum / input.length);
        setLevel(Math.min(1, rms * 3));
        const frame = resampleTo16kPcm(input, ctx.sampleRate);
        onFrameRef.current(frame);
      };

      node.connect(proc);
      proc.connect(ctx.destination);
      setStatus("active");
    } catch (e) {
      const err = e as DOMException;
      if (err.name === "NotAllowedError" || err.name === "SecurityError") {
        setStatus("denied");
        setError(
          src === "display"
            ? "Screen/tab share was cancelled or denied."
            : "Microphone permission denied."
        );
      } else {
        setStatus("error");
        setError(err.message || String(e));
      }
    }
  }, []);

  const stop = useCallback(() => {
    nodeRef.current?.disconnect();
    sourceRef.current?.disconnect();
    streamRef.current?.getTracks().forEach((t) => t.stop());
    ctxRef.current?.close();
    nodeRef.current = null;
    sourceRef.current = null;
    streamRef.current = null;
    ctxRef.current = null;
    setStatus("idle");
    setLevel(0);
    setSource(null);
  }, []);

  useEffect(() => {
    return () => {
      streamRef.current?.getTracks().forEach((t) => t.stop());
      ctxRef.current?.close();
    };
  }, []);

  return { start, stop, status, error, level, source };
}

/**
 * Resample Float32 PCM at `srcRate` to 16kHz mono Int16 PCM.
 */
function resampleTo16kPcm(input: Float32Array, srcRate: number): ArrayBuffer {
  const targetRate = 16000;
  let samples: Float32Array;
  if (srcRate === targetRate) {
    samples = input;
  } else {
    const ratio = srcRate / targetRate;
    const newLen = Math.round(input.length / ratio);
    samples = new Float32Array(newLen);
    for (let i = 0; i < newLen; i++) {
      const srcIdx = i * ratio;
      const lo = Math.floor(srcIdx);
      const hi = Math.min(lo + 1, input.length - 1);
      const frac = srcIdx - lo;
      samples[i] = input[lo] * (1 - frac) + input[hi] * frac;
    }
  }
  const buf = new Int16Array(samples.length);
  for (let i = 0; i < samples.length; i++) {
    const s = Math.max(-1, Math.min(1, samples[i]));
    buf[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
  }
  return buf.buffer;
}
