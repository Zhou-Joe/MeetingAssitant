// REST client. Thin fetch wrapper — keeps things explicit and dependency-free.

export interface Meeting {
  id: number;
  title: string;
  started_at: string;
  ended_at: string | null;
  status: string;
  summary?: string | null;
  audio_path?: string | null;
  series_id?: number | null;
}

export type SeriesFrequency = "weekly" | "biweekly" | "monthly";

export interface MeetingSeries {
  id: number;
  title: string;
  description: string | null;
  summary: string | null;
  frequency?: SeriesFrequency | null;
  created_at: string;
  meeting_count?: number;
}

export interface SeriesDetail extends MeetingSeries {
  meetings: {
    id: number;
    title: string;
    started_at: string | null;
    status: string;
    summary: string | null;
  }[];
}

export interface Utterance {
  id: number;
  meeting_id: number;
  seq: number;
  start_ts: number | null;
  end_ts: number | null;
  text: string;
  lang: string;
  translation: string | null;
  speaker_label: string | null;
  is_final: boolean;
}

export interface Speaker {
  id: number;
  name: string;
  color: string;
  voiceprint_count?: number;
}

export interface DiarizeResult {
  meeting_id: number;
  utterances_labeled: number;
  speakers: string[];
}

export interface SearchHit {
  meeting_id: number;
  title: string;
  started_at: string;
  matches: {
    utterance_id: number;
    seq: number;
    text: string;
    translation: string | null;
    speaker_label: string | null;
    lang: string;
  }[];
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    throw new Error(`${res.status} ${res.statusText}: ${await res.text()}`);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

/**
 * Consume an SSE endpoint emitting `data: {"delta": "..."}` frames and a
 * final `data: {"done": true, "summary": "..."}`. Invokes onDelta per chunk;
 * resolves to the full text (null if nothing streamed).
 */
async function sseStream(
  path: string,
  onDelta: (delta: string) => void
): Promise<string | null> {
  const res = await fetch(path, { method: "POST" });
  if (!res.ok || !res.body) {
    // Surface the server's reason (e.g. "No utterances to summarize"),
    // not just the bare status line.
    let detail = "";
    try {
      const body = await res.text();
      try {
        const j = JSON.parse(body);
        detail = j.detail ?? body;
      } catch {
        detail = body;
      }
    } catch {
      // ignore — fall back to status text
    }
    throw new Error(detail ? `${res.status}: ${detail}` : `${res.status} ${res.statusText}`);
  }
  const reader = res.body.getReader();
  const dec = new TextDecoder();
  let buf = "";
  let full = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let idx: number;
    while ((idx = buf.indexOf("\n\n")) !== -1) {
      const frame = buf.slice(0, idx);
      buf = buf.slice(idx + 2);
      if (!frame.startsWith("data: ")) continue;
      try {
        const msg = JSON.parse(frame.slice(6));
        if (msg.delta) {
          full += msg.delta;
          onDelta(msg.delta);
        }
        if (msg.done && typeof msg.summary === "string" && msg.summary) {
          full = msg.summary;
        }
      } catch {
        // malformed frame — skip
      }
    }
  }
  return full.trim() ? full : null;
}

export interface AppSettings {
  asr_backend: string;
  funasr_ws_url: string;
  translator_enabled: boolean;
  translator_base_url: string;
  translator_model: string;
  translator_api_key: string;
}

export interface TestResult {
  ok: boolean;
  detail: string;
  sample?: string | null;
}

export const api = {
  health: () => request<{ status: string }>("/api/health"),

  // Meetings
  listMeetings: () => request<Meeting[]>("/api/meetings"),
  searchAll: (q: string) =>
    request<{ query: string; results: SearchHit[] }>(`/api/meetings/search/all?q=${encodeURIComponent(q)}`),
  createMeeting: (title: string) =>
    request<Meeting>("/api/meetings", {
      method: "POST",
      body: JSON.stringify({ title }),
    }),
  getMeeting: (id: number) => request<Meeting>(`/api/meetings/${id}`),
  updateMeeting: (id: number, payload: Partial<Pick<Meeting, "title" | "status" | "summary" | "series_id">>) =>
    request<Meeting>(`/api/meetings/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteMeeting: (id: number) =>
    request<void>(`/api/meetings/${id}`, { method: "DELETE" }),

  // Utterances
  listUtterances: (meetingId: number) =>
    request<Utterance[]>(`/api/meetings/${meetingId}/utterances`),
  updateUtterance: (
    id: number,
    payload: Partial<Pick<Utterance, "text" | "translation" | "speaker_label" | "lang">>
  ) =>
    request<Utterance>(`/api/utterances/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  // Diarization
  diarizeMeeting: (meetingId: number) =>
    request<DiarizeResult>(`/api/meetings/${meetingId}/diarize`, {
      method: "POST",
    }),
  summarizeMeeting: (meetingId: number) =>
    request<{ meeting_id: number; summary: string }>(
      `/api/meetings/${meetingId}/summarize`,
      { method: "POST" }
    ),
  // Streaming summarize — calls onDelta as text arrives; resolves to the
  // full summary (or null if the stream produced nothing / failed).
  summarizeMeetingStream: async (
    meetingId: number,
    onDelta: (delta: string) => void
  ): Promise<string | null> =>
    sseStream(`/api/meetings/${meetingId}/summarize/stream`, onDelta),
  reprocessMeeting: (meetingId: number, translate = false) =>
    request<{
      meeting_id: number;
      segments_found: number;
      utterances_created: number;
      speakers: string[];
    }>(`/api/meetings/${meetingId}/reprocess?diarize=true&translate=${translate}`, {
      method: "POST",
    }),
  renameSpeaker: (meetingId: number, oldLabel: string, newLabel: string) =>
    request<{ meeting_id: number; old_label: string; new_label: string; updated: number }>(
      `/api/meetings/${meetingId}/rename-speaker?old_label=${encodeURIComponent(oldLabel)}&new_label=${encodeURIComponent(newLabel)}`,
      { method: "POST" }
    ),
  enrollFromMeeting: (meetingId: number, speakerLabel: string, speakerName: string) =>
    request<{ speaker_id: number; speaker_name: string; audio_seconds: number; segments_used: number }>(
      `/api/speakers/enroll-from-meeting/${meetingId}?speaker_label=${encodeURIComponent(speakerLabel)}&speaker_name=${encodeURIComponent(speakerName)}&color=%23166E4D`,
      { method: "POST" }
    ),

  // Speakers + voiceprint enrollment
  listSpeakers: () => request<Speaker[]>("/api/speakers"),
  createSpeaker: (name: string, color?: string) =>
    request<Speaker>("/api/speakers", {
      method: "POST",
      body: JSON.stringify({ name, color }),
    }),
  deleteSpeaker: (id: number) =>
    request<void>(`/api/speakers/${id}`, { method: "DELETE" }),
  enrollVoiceprint: (speakerId: number, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return fetch(`/api/speakers/${speakerId}/enroll`, { method: "POST", body: form }).then(
      (r) => {
        if (!r.ok) throw new Error(`${r.status}`);
        return r.json() as Promise<Speaker>;
      }
    );
  },

  // Meeting Series
  listSeries: () => request<MeetingSeries[]>("/api/series"),
  createSeries: (title: string, description?: string, frequency?: SeriesFrequency | null) =>
    request<MeetingSeries>("/api/series", {
      method: "POST",
      body: JSON.stringify({ title, description, frequency: frequency ?? null }),
    }),
  getSeries: (id: number) => request<SeriesDetail>(`/api/series/${id}`),
  updateSeries: (id: number, payload: Partial<Pick<MeetingSeries, "title" | "description" | "summary" | "frequency">>) =>
    request<MeetingSeries>(`/api/series/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteSeries: (id: number) =>
    request<void>(`/api/series/${id}`, { method: "DELETE" }),
  summarizeSeries: (id: number) =>
    request<{ series_id: number; summary: string; meetings_analyzed: number }>(
      `/api/series/${id}/summarize`,
      { method: "POST" }
    ),
  summarizeSeriesStream: async (
    id: number,
    onDelta: (delta: string) => void
  ): Promise<string | null> => sseStream(`/api/series/${id}/summarize/stream`, onDelta),

  // Settings
  getSettings: () => request<AppSettings>("/api/settings"),
  updateSettings: (payload: Partial<AppSettings>) =>
    request<AppSettings>("/api/settings", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  resetSettings: () =>
    request<AppSettings>("/api/settings/reset", { method: "POST" }),
  testTranslator: () =>
    request<TestResult>("/api/settings/test-translator", { method: "POST" }),
};
