import { useCallback, useEffect, useRef, useState } from "react";

/**
 * useAudioCapture — captures audio and emits 16kHz mono PCM frames.
 *
 * Can capture mic and/or system (tab) audio simultaneously. When both are
 * active, their streams are mixed at the MediaStream level (via a
 * MediaStreamAudioDestinationNode) before processing — so the backend
 * receives a single interleaved stream covering all sources.
 *
 * Returns:
 *   start(sources)  — request permission and begin streaming
 *   stop()          — stop and release
 *   status          — "idle" | "requesting" | "active" | "denied" | "error"
 *   error           — last error message, if any
 *   level           — input level 0–1 for the meter
 *   sources         — which sources are currently active
 */

export type AudioSource = "mic" | "display";

export function useAudioCapture(onFrame: (pcm: ArrayBuffer) => void) {
  const [status, setStatus] = useState<
    "idle" | "requesting" | "active" | "denied" | "error"
  >("idle");
  const [error, setError] = useState<string | null>(null);
  const [level, setLevel] = useState(0);
  const [sources, setSources] = useState<AudioSource[]>([]);

  const ctxRef = useRef<AudioContext | null>(null);
  const streamsRef = useRef<MediaStream[]>([]);
  const nodesRef = useRef<MediaStreamAudioSourceNode[]>([]);
  const procRef = useRef<ScriptProcessorNode | null>(null);
  const onFrameRef = useRef(onFrame);
  useEffect(() => {
    onFrameRef.current = onFrame;
  }, [onFrame]);

  const start = useCallback(async (requested: AudioSource[] = ["mic"]) => {
    if (ctxRef.current) return; // already running
    setStatus("requesting");
    setError(null);

    const acquired: MediaStream[] = [];
    try {
      if (requested.includes("mic")) {
        const micStream = await navigator.mediaDevices.getUserMedia({
          audio: {
            channelCount: 1,
            echoCancellation: true,
            noiseSuppression: true,
          },
        });
        acquired.push(micStream);
      }
      if (requested.includes("display")) {
        const displayStream = await navigator.mediaDevices.getDisplayMedia({
          audio: {
            echoCancellation: false,
            noiseSuppression: false,
            autoGainControl: false,
          },
          video: true,
        });
        if (displayStream.getAudioTracks().length === 0) {
          displayStream.getTracks().forEach((t) => t.stop());
          throw new Error(
            "No tab audio — check 'Share tab audio' when prompted."
          );
        }
        displayStream.getVideoTracks().forEach((t) => {
          t.stop();
          displayStream.removeTrack(t);
        });
        acquired.push(displayStream);
      }

      streamsRef.current = acquired;
      const activeSources: AudioSource[] = [];
      if (requested.includes("mic") && acquired.length > 0) activeSources.push("mic");
      // display stream is the last acquired if both
      if (requested.includes("display")) activeSources.push("display");
      setSources(activeSources.filter((_, i) => acquired[i] || acquired[i - 1]));

      const ctx = new AudioContext();
      ctxRef.current = ctx;

      // Mix all source streams into one destination, then capture from there.
      const dest = ctx.createMediaStreamDestination();
      for (const stream of acquired) {
        const node = ctx.createMediaStreamSource(stream);
        node.connect(dest);
        nodesRef.current.push(node);
      }

      // Process from the mixed stream.
      const mixedSource = ctx.createMediaStreamSource(dest.stream);
      const proc = ctx.createScriptProcessor(4096, 1, 1);
      procRef.current = proc;
      proc.onaudioprocess = (e) => {
        const input = e.inputBuffer.getChannelData(0);
        let sum = 0;
        for (let i = 0; i < input.length; i++) sum += input[i] * input[i];
        const rms = Math.sqrt(sum / input.length);
        setLevel(Math.min(1, rms * 3));
        const frame = resampleTo16kPcm(input, ctx.sampleRate);
        onFrameRef.current(frame);
      };
      mixedSource.connect(proc);
      proc.connect(ctx.destination);

      setStatus("active");
    } catch (e) {
      const err = e as DOMException;
      // Clean up any partially acquired streams.
      acquired.forEach((s) => s.getTracks().forEach((t) => t.stop()));
      if (err.name === "NotAllowedError" || err.name === "SecurityError") {
        setStatus("denied");
        setError(err.message || "Permission denied.");
      } else {
        setStatus("error");
        setError(err.message || String(e));
      }
    }
  }, []);

  const stop = useCallback(() => {
    procRef.current?.disconnect();
    nodesRef.current.forEach((n) => n.disconnect());
    nodesRef.current = [];
    streamsRef.current.forEach((s) => s.getTracks().forEach((t) => t.stop()));
    streamsRef.current = [];
    ctxRef.current?.close();
    ctxRef.current = null;
    procRef.current = null;
    setStatus("idle");
    setLevel(0);
    setSources([]);
  }, []);

  useEffect(() => {
    return () => {
      streamsRef.current.forEach((s) => s.getTracks().forEach((t) => t.stop()));
      ctxRef.current?.close();
    };
  }, []);

  return { start, stop, status, error, level, sources };
}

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
