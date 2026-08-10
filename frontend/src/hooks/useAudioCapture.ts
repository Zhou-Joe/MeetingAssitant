import { useCallback, useEffect, useRef, useState } from "react";

/**
 * useAudioCapture — captures microphone audio, resamples to 16kHz mono PCM,
 * and emits Int16 frames on each processing quantum (~100ms).
 *
 * FunASR expects 16kHz mono 16-bit PCM. The browser mic is usually 44.1/48kHz
 * stereo float, so we route through an OfflineAudioContext / AudioWorklet to
 * resample. We use a ScriptProcessorNode here for simplicity and broad browser
 * support; an AudioWorklet is the modern replacement (TODO in a later phase).
 *
 * Returns:
 *   start()  — request mic permission and begin streaming
 *   stop()   — stop and release the mic
 *   status   — "idle" | "requesting" | "active" | "denied" | "error"
 *   error    — last error message, if any
 */
export function useAudioCapture(onFrame: (pcm: ArrayBuffer) => void) {
  const [status, setStatus] = useState<
    "idle" | "requesting" | "active" | "denied" | "error"
  >("idle");
  const [error, setError] = useState<string | null>(null);

  const ctxRef = useRef<AudioContext | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const sourceRef = useRef<MediaStreamAudioSourceNode | null>(null);
  const nodeRef = useRef<ScriptProcessorNode | null>(null);
  // Keep the latest callback in a ref so the audio loop always calls current.
  const onFrameRef = useRef(onFrame);
  useEffect(() => {
    onFrameRef.current = onFrame;
  }, [onFrame]);

  const start = useCallback(async () => {
    if (ctxRef.current) return; // already running
    setStatus("requesting");
    setError(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true,
        },
      });
      streamRef.current = stream;

      // Use the mic's native rate; we resample to 16k on send.
      const ctx = new AudioContext();
      ctxRef.current = ctx;
      const source = ctx.createMediaStreamSource(stream);
      sourceRef.current = source;

      // ScriptProcessor with 4096-sample buffer (~85ms at 48kHz).
      // Deprecated but universally supported; worklet migration is a TODO.
      const node = ctx.createScriptProcessor(4096, 1, 1);
      nodeRef.current = node;

      node.onaudioprocess = (e) => {
        const input = e.inputBuffer.getChannelData(0); // Float32, native rate
        const frame = resampleTo16kPcm(input, ctx.sampleRate);
        onFrameRef.current(frame);
      };

      // Connect source → processor → destination (destination needed to keep
      // the node alive in some browsers; we don't actually play it back).
      source.connect(node);
      node.connect(ctx.destination);
      setStatus("active");
    } catch (e) {
      const err = e as DOMException;
      if (err.name === "NotAllowedError" || err.name === "SecurityError") {
        setStatus("denied");
        setError("Microphone permission denied.");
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
  }, []);

  // Cleanup on unmount.
  useEffect(() => {
    return () => {
      streamRef.current?.getTracks().forEach((t) => t.stop());
      ctxRef.current?.close();
    };
  }, []);

  return { start, stop, status, error };
}

/**
 * Resample Float32 PCM at `srcRate` to 16kHz mono Int16 PCM.
 * Returns an ArrayBuffer of little-endian Int16 samples.
 *
 * Linear interpolation is adequate for speech — no need for a higher-quality
 * filter at this stage.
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
  // Float32 [-1, 1] → Int16 [-32768, 32767]
  const buf = new Int16Array(samples.length);
  for (let i = 0; i < samples.length; i++) {
    const s = Math.max(-1, Math.min(1, samples[i]));
    buf[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
  }
  return buf.buffer;
}
