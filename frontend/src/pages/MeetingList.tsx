import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api, type Meeting, type MeetingSeries } from "../lib/api";

/**
 * MeetingList — the landing page.
 *
 * All meetings, newest → oldest. Meetings that belong to a series collapse
 * into one group row (collapsed by default — expand on click). Hovering any
 * meeting row reveals its minutes (AI summary) as a floating card, so the
 * list itself stays quiet and scannable.
 */

interface SeriesInfo {
  id: number;
  title: string;
  summary: string | null;
}

type Item =
  | { kind: "meeting"; meeting: Meeting }
  | { kind: "series"; series: SeriesInfo; meetings: Meeting[] };

function ts(m: Meeting): number {
  return new Date(m.started_at).getTime() || 0;
}

export default function MeetingList() {
  const [meetings, setMeetings] = useState<Meeting[]>([]);
  const [allSeries, setAllSeries] = useState<SeriesInfo[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  // Series groups start collapsed; searching auto-expands matches.
  const [openSeries, setOpenSeries] = useState<Set<number>>(new Set());

  useEffect(() => {
    Promise.all([api.listMeetings(), api.listSeries()])
      .then(([ms, srs]) => {
        setMeetings(ms);
        setAllSeries(srs.map((s: MeetingSeries) => ({ id: s.id, title: s.title, summary: s.summary ?? null })));
      })
      .catch((e) => setError(e.message || String(e)))
      .finally(() => setLoading(false));
  }, []);

  const searching = query.trim().length > 0;

  const items = useMemo<Item[]>(() => {
    const q = query.trim().toLowerCase();
    const matches = (m: Meeting) =>
      !q ||
      m.title.toLowerCase().includes(q) ||
      (m.summary ?? "").toLowerCase().includes(q);

    // Split into standalone meetings and per-series buckets, newest first.
    const standalone: Meeting[] = [];
    const buckets = new Map<number, Meeting[]>();
    for (const m of meetings) {
      if (m.series_id == null) standalone.push(m);
      else {
        const b = buckets.get(m.series_id) ?? [];
        b.push(m);
        buckets.set(m.series_id, b);
      }
    }

    const combined: Item[] = standalone
      .filter(matches)
      .sort((a, b) => ts(b) - ts(a))
      .map((m) => ({ kind: "meeting", meeting: m }));

    for (const [sid, ms] of buckets) {
      const series = allSeries.find((s) => s.id === sid);
      if (!series) continue;
      const filtered = ms.filter(matches).sort((a, b) => ts(b) - ts(a));
      if (filtered.length) combined.push({ kind: "series", series, meetings: filtered });
    }

    // Order everything by its newest activity (a series counts as its
    // latest meeting) — newest → oldest.
    const keyOf = (it: Item) =>
      it.kind === "meeting" ? ts(it.meeting) : ts(it.meetings[0]);
    return combined.sort((a, b) => keyOf(b) - keyOf(a));
  }, [meetings, allSeries, query]);

  const toggleSeries = (id: number) =>
    setOpenSeries((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  // Delete straight from the list — handy for clearing out test sessions.
  const removeMeeting = async (m: Meeting) => {
    if (!confirm(`Delete “${m.title}”?\nThis removes its transcript and audio permanently.`))
      return;
    await api.deleteMeeting(m.id);
    setMeetings((prev) => prev.filter((x) => x.id !== m.id));
  };

  return (
    <div className="mx-auto max-w-transcript w-full px-6 py-8">
      <header className="flex items-end justify-between mb-6 gap-4">
        <div className="min-w-0">
          <h1 className="font-display text-3xl tracking-tightish">Meetings</h1>
          <p className="instrument mt-1 text-ash">
            {meetings.length > 0
              ? `${meetings.length} session${meetings.length === 1 ? "" : "s"} · hover a row for minutes`
              : "archive of recorded sessions"}
          </p>
        </div>
        <Link
          to="/live"
          className="inline-flex shrink-0 items-center gap-2 rounded-md bg-ember px-4 py-2 text-sm font-medium text-ink hover:brightness-110 transition"
        >
          <span className="inline-block h-2 w-2 rounded-full bg-ink" aria-hidden />
          New session
        </Link>
      </header>

      {meetings.length > 0 && (
        <input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search by title or summary…"
          className="w-full mb-4 bg-carbon border border-rule focus:border-ember rounded px-3 py-1.5 text-sm text-bone placeholder:text-ash/50 focus:outline-none"
        />
      )}

      {loading && <p className="text-ash">Loading…</p>}
      {error && (
        <p className="text-alert">
          Couldn’t load meetings — {error}. Is the backend running on :7860?
        </p>
      )}

      {!loading && meetings.length === 0 && (
        <div className="py-20 text-center border border-dashed border-rule rounded-md">
          <p className="font-display italic text-xl text-ash">No meetings yet.</p>
          <p className="instrument mt-2 text-ash/70">
            press <span className="text-ember">new session</span> to record your first
          </p>
        </div>
      )}

      {!loading && meetings.length > 0 && items.length === 0 && (
        <p className="py-12 text-center text-ash">
          No meetings match “{query}”.
        </p>
      )}

      {!loading && items.length > 0 && (
        <ul className="border-t border-b border-rule">
          {items.map((it) =>
            it.kind === "meeting" ? (
              <MeetingRow
                key={`m-${it.meeting.id}`}
                meeting={it.meeting}
                indent={false}
                onDelete={removeMeeting}
              />
            ) : (
              <li key={`s-${it.series.id}`} className="border-b border-rule last:border-b-0">
                {/* Series group header — collapsed by default */}
                <button
                  onClick={() => toggleSeries(it.series.id)}
                  className="w-full flex items-baseline gap-3 py-3 px-2 -mx-2 rounded-sm text-left hover:bg-carbon/40 transition-colors"
                >
                  <span
                    className={`text-ash text-xs transition-transform ${
                      openSeries.has(it.series.id) || searching ? "rotate-90" : ""
                    }`}
                    aria-hidden
                  >
                    ▶
                  </span>
                  <span className="flex-1 min-w-0">
                    <span className="block text-jade group-hover:text-bone transition-colors truncate">
                      ▸ {it.series.title}
                    </span>
                    <span className="block instrument mt-0.5 text-ash">
                      series · {it.meetings.length} meeting
                      {it.meetings.length === 1 ? "" : "s"} · latest{" "}
                      {new Date(it.meetings[0].started_at).toLocaleDateString(undefined, {
                        dateStyle: "medium",
                      })}
                    </span>
                  </span>
                </button>

                {(openSeries.has(it.series.id) || searching) && (
                  <ul className="mb-2">
                    {it.meetings.map((m) => (
                      <MeetingRow key={m.id} meeting={m} indent onDelete={removeMeeting} />
                    ))}
                  </ul>
                )}
              </li>
            )
          )}
        </ul>
      )}
    </div>
  );
}

/** One meeting row; hover reveals delete + the minutes card. */
function MeetingRow({
  meeting: m,
  indent,
  onDelete,
}: {
  meeting: Meeting;
  indent: boolean;
  onDelete: (m: Meeting) => void;
}) {
  return (
    <li className={`relative group/row border-b border-rule last:border-b-0 ${indent ? "ml-6" : ""}`}>
      <Link
        to={`/meetings/${m.id}`}
        className="flex items-baseline gap-4 py-3 pl-2 pr-10 -mx-2 rounded-sm hover:bg-carbon/40 transition-colors"
      >
        <span className="font-mono text-2xs text-ash tabular-nums w-12 shrink-0">
          #{String(m.id).padStart(3, "0")}
        </span>
        <span className="flex-1 min-w-0">
          <span className="block text-bone group-hover/row:text-ember transition-colors truncate">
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

      {/* Delete — revealed on hover, outside the Link so it never navigates */}
      <button
        onClick={() => onDelete(m)}
        title="Delete this meeting"
        aria-label={`Delete ${m.title}`}
        className="absolute right-2 top-1/2 -translate-y-1/2 z-40 rounded p-1 text-ash opacity-0 group-hover/row:opacity-100 hover:text-alert transition focus-visible:opacity-100"
      >
        ✕
      </button>

      {/* Meeting minutes on hover (right-10 keeps clear of the ✕) */}
      {m.summary && (
        <div className="pointer-events-none absolute right-10 top-1 z-30 hidden w-96 group-hover/row:block">
          <div className="rounded-md border border-rule bg-soot shadow-xl p-3">
            <span className="instrument block mb-1 text-ash">meeting minutes</span>
            <p className="text-sm text-bone whitespace-pre-wrap leading-relaxed max-h-56 overflow-y-auto">
              {m.summary}
            </p>
          </div>
        </div>
      )}
    </li>
  );
}

function StatusBadge({ status }: { status: string }) {
  // Map backend status to a small instrument label + dot.
  const map: Record<string, { label: string; dot: string }> = {
    live: { label: "LIVE", dot: "bg-alert animate-ember-pulse" },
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
