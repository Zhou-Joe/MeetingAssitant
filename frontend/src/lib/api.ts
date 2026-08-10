// REST client. Thin fetch wrapper — keeps things explicit and dependency-free.

export interface Meeting {
  id: number;
  title: string;
  started_at: string;
  ended_at: string | null;
  status: string;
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

export const api = {
  health: () => request<{ status: string }>("/api/health"),
  listMeetings: () => request<Meeting[]>("/api/meetings"),
  createMeeting: (title: string) =>
    request<Meeting>("/api/meetings", {
      method: "POST",
      body: JSON.stringify({ title }),
    }),
  getMeeting: (id: number) => request<Meeting>(`/api/meetings/${id}`),
  deleteMeeting: (id: number) =>
    request<void>(`/api/meetings/${id}`, { method: "DELETE" }),
};
