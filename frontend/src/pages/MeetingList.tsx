import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, type Meeting } from "../lib/api";

/**
 * MeetingList — the landing page.
 *
 * A quiet archive of past sessions. The "start new" CTA is the one ember
 * accent on the page; everything else stays in the bone/ash register so the
 * list itself reads as a calm library, not a dashboard.
 */
export default function MeetingList() {
  const [meetings, setMeetings] = useState<Meeting[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .listMeetings()
      .then(setMeetings)
      .catch(setError)
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="mx-auto max-w-transcript w-full px-6 py-8">
      <header className="flex items-end justify-between mb-8">
        <div>
          <h1 className="font-display text-3xl tracking-tightish">Meetings</h1>
          <p className="instrument mt-1 text-ash">
            {meetings.length > 0
              ? `${meetings.length} session${meetings.length === 1 ? "" : "s"}`
              : "archive of recorded sessions"}
          </p>
        </div>
        <Link
          to="/live"
          className="inline-flex items-center gap-2 rounded-md bg-ember px-4 py-2 text-sm font-medium text-ink hover:brightness-110 transition"
        >
          <span className="inline-block h-2 w-2 rounded-full bg-ink" aria-hidden />
          New session
        </Link>
      </header>

      {loading && <p className="text-ash">Loading…</p>}
      {error && (
        <p className="text-ember">
          Couldn’t load meetings — {error}. Is the backend running on :7860?
        </p>
      )}

      {!loading && meetings.length === 0 && <EmptyArchive />}

      {!loading && meetings.length > 0 && (
        <ul className="divide-y divide-rule border-t border-b border-rule">
          {meetings.map((m) => (
            <li key={m.id}>
              <Link
                to={`/meetings/${m.id}`}
                className="group flex items-baseline gap-4 py-4 hover:bg-carbon/40 transition-colors -mx-2 px-2 rounded-sm"
              >
                <span className="font-mono text-2xs text-ash tabular-nums w-12 shrink-0">
                  #{String(m.id).padStart(3, "0")}
                </span>
                <span className="flex-1 min-w-0">
                  <span className="block text-bone group-hover:text-ember transition-colors truncate">
                    {m.title}
                  </span>
                  <span className="block instrument mt-0.5 text-ash">
                    {new Date(m.started_at).toLocaleString(undefined, {
                      dateStyle: "medium",
                      timeStyle: "short",
                    })}
                  </span>
                </span>
                <StatusBadge status={m.status} />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function StatusBadge({ status }: { status: string }) {
  // Map backend status to a small instrument label + dot.
  const map: Record<string, { label: string; dot: string }> = {
    live: { label: "LIVE", dot: "bg-ember animate-ember-pulse" },
    processing: { label: "PROCESSING", dot: "bg-jade" },
    done: { label: "DONE", dot: "bg-ash" },
  };
  const cfg = map[status] ?? { label: status.toUpperCase(), dot: "bg-ash" };
  return (
    <span className="shrink-0 flex items-center gap-1.5">
      <span className={`inline-block h-1.5 w-1.5 rounded-full ${cfg.dot}`} aria-hidden />
      <span className="instrument">{cfg.label}</span>
    </span>
  );
}

function EmptyArchive() {
  return (
    <div className="py-20 text-center border border-dashed border-rule rounded-md">
      <p className="font-display italic text-xl text-ash">No meetings yet.</p>
      <p className="instrument mt-2 text-ash/70">
        press <span className="text-ember">new session</span> to record your first
      </p>
    </div>
  );
}
