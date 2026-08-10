import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, Meeting } from "../lib/api";

export default function MeetingList() {
  const [meetings, setMeetings] = useState<Meeting[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.listMeetings().then(setMeetings).catch(setError).finally(() => setLoading(false));
  }, []);

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-xl font-semibold">Meetings</h1>
        <Link
          to="/live"
          className="rounded-md bg-neutral-900 px-4 py-2 text-sm font-medium text-white hover:bg-neutral-700"
        >
          Start new
        </Link>
      </div>

      {loading && <p className="text-neutral-500">Loading…</p>}
      {error && <p className="text-red-600">Error: {error}</p>}

      {!loading && meetings.length === 0 && (
        <p className="text-neutral-500">No meetings yet. Start a new one.</p>
      )}

      <ul className="divide-y divide-neutral-200 rounded-lg border border-neutral-200">
        {meetings.map((m) => (
          <li key={m.id} className="flex items-center justify-between px-4 py-3">
            <Link to={`/meetings/${m.id}`} className="hover:underline">
              <span className="font-medium">{m.title}</span>
              <span className="ml-3 text-sm text-neutral-500">
                {new Date(m.started_at).toLocaleString()}
              </span>
            </Link>
            <span className="text-xs uppercase tracking-wide text-neutral-400">{m.status}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
