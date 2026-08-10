import { useCallback, useEffect, useRef, useState } from "react";

/**
 * useLiveTranscript — opens the /ws/stream WebSocket, sends PCM audio frames,
 * and exposes the growing transcript as state.
 *
 * Server → client messages (see backend routers/stream.py):
 *   {type: "ready", meeting_id, session_id}
 *   {type: "partial", text, lang, start_ts, end_ts}
 *   {type: "final", utterance_id, text, lang, translation, start_ts, end_ts}
 *   {type: "error", message}
 *
 * State:
 *   finals   — committed utterances (oldest → newest)
 *   partial  — the in-flight partial text (replaced on each partial msg)
 *   meetingId — set once the server confirms
 *   status   — "idle" | "connecting" | "live" | "closed" | "error"
 */

export interface FinalUtterance {
  utterance_id: number;
  text: string;
  lang: string;
  translation: string | null;
  start_ts: number | null;
  end_ts: number | null;
}

export type StreamStatus =
  | "idle"
  | "connecting"
  | "live"
  | "closed"
  | "error";

export function useLiveTranscript(title: string) {
  const [finals, setFinals] = useState<FinalUtterance[]>([]);
  const [partial, setPartial] = useState<{
    text: string;
    lang: string;
  } | null>(null);
  const [meetingId, setMeetingId] = useState<number | null>(null);
  const [status, setStatus] = useState<StreamStatus>("idle");
  const [error, setError] = useState<string | null>(null);

  const wsRef = useRef<WebSocket | null>(null);

  const connect = useCallback((resumeMeetingId?: number) => {
    if (wsRef.current) return;
    setStatus("connecting");
    setError(null);
    const params = resumeMeetingId
      ? `meeting_id=${resumeMeetingId}`
      : `title=${encodeURIComponent(title)}`;
    const url = `${location.protocol === "https:" ? "wss" : "ws"}://${
      location.host
    }/ws/stream?${params}`;
    const ws = new WebSocket(url);
    ws.binaryType = "arraybuffer";
    wsRef.current = ws;

    ws.onopen = () => setStatus("live");
    ws.onmessage = (e) => {
      let msg: any;
      try {
        msg = JSON.parse(e.data);
      } catch {
        return;
      }
      switch (msg.type) {
        case "ready":
          setMeetingId(msg.meeting_id);
          break;
        case "partial":
          setPartial({ text: msg.text, lang: msg.lang });
          break;
        case "final":
          setPartial(null);
          setFinals((prev) => [
            ...prev,
            {
              utterance_id: msg.utterance_id,
              text: msg.text,
              lang: msg.lang,
              translation: msg.translation,
              start_ts: msg.start_ts,
              end_ts: msg.end_ts,
            },
          ]);
          break;
        case "translation":
          // A delayed translation for an already-shown utterance.
          setFinals((prev) =>
            prev.map((u) =>
              u.utterance_id === msg.utterance_id
                ? { ...u, translation: msg.translation }
                : u
            )
          );
          break;
        case "error":
          setError(msg.message);
          setStatus("error");
          break;
      }
    };
    ws.onerror = () => {
      setError("WebSocket error.");
      setStatus("error");
    };
    ws.onclose = () => {
      setStatus("closed");
      wsRef.current = null;
    };
  }, [title]);

  const sendAudio = useCallback((frame: ArrayBuffer) => {
    // ReadyState 1 = OPEN. Silent skip while connecting/closing.
    if (wsRef.current?.readyState === 1) {
      wsRef.current.send(frame);
    }
  }, []);

  const setTranslationEnabled = useCallback((enabled: boolean) => {
    if (wsRef.current?.readyState === 1) {
      wsRef.current.send(JSON.stringify({ type: "translate", enabled }));
    }
  }, []);

  const disconnect = useCallback(() => {
    wsRef.current?.close();
    wsRef.current = null;
    setStatus("idle");
  }, []);

  // Clean up on unmount.
  useEffect(() => {
    return () => {
      wsRef.current?.close();
      wsRef.current = null;
    };
  }, []);

  return {
    finals,
    partial,
    meetingId,
    status,
    error,
    connect,
    disconnect,
    sendAudio,
    setTranslationEnabled,
  };
}
