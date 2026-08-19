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
  const [serverTitle, setServerTitle] = useState<string | null>(null);
  const [status, setStatus] = useState<StreamStatus>("idle");
  const [error, setError] = useState<string | null>(null);

  const wsRef = useRef<WebSocket | null>(null);
  // Reconnect bookkeeping: a live session that drops mid-meeting resumes the
  // same meeting automatically instead of forcing the user to notice + resume.
  const intentionalCloseRef = useRef(false);
  const retriesRef = useRef(0);
  const meetingIdRef = useRef<number | null>(null);

  const connect = useCallback((resumeMeetingId?: number, seriesId?: number | null) => {
    if (wsRef.current) return;
    intentionalCloseRef.current = false;
    setStatus("connecting");
    setError(null);
    let params: string;
    if (resumeMeetingId) {
      params = `meeting_id=${resumeMeetingId}`;
    } else {
      params = `title=${encodeURIComponent(title)}`;
      if (seriesId) params += `&series_id=${seriesId}`;
    }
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
          meetingIdRef.current = msg.meeting_id;
          retriesRef.current = 0; // healthy connection — reset retry budget
          if (msg.title) setServerTitle(msg.title);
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
    };
    ws.onclose = () => {
      wsRef.current = null;
      // Auto-resume: an unexpected drop mid-session reconnects to the same
      // meeting (server continues utterance numbering) up to 3 times.
      if (
        !intentionalCloseRef.current &&
        meetingIdRef.current !== null &&
        retriesRef.current < 3
      ) {
        retriesRef.current += 1;
        setStatus("connecting");
        setError(`连接中断 — 正在重连 (${retriesRef.current}/3)…`);
        const mid = meetingIdRef.current;
        setTimeout(() => {
          if (!intentionalCloseRef.current) connect(mid ?? undefined);
        }, 1500);
      } else {
        setStatus("closed");
      }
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
    intentionalCloseRef.current = true;
    wsRef.current?.close();
    wsRef.current = null;
    setStatus("idle");
  }, []);

  // Clean up on unmount — mark intentional so no reconnect timer fires.
  useEffect(() => {
    return () => {
      intentionalCloseRef.current = true;
      wsRef.current?.close();
      wsRef.current = null;
    };
  }, []);

  return {
    finals,
    partial,
    meetingId,
    serverTitle,
    status,
    error,
    connect,
    disconnect,
    sendAudio,
    setTranslationEnabled,
  };
}
