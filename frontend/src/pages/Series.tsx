import { useEffect, useState } from "react";
import { Link, useParams, useNavigate } from "react-router-dom";
import { api, type MeetingSeries, type SeriesDetail } from "../lib/api";

/**
 * Series — manage recurring meeting groups and view cross-meeting overviews.
 *
 * Two modes in one page:
 *   /series       → list all series cards
 *   /series/:id   → detail: meetings in the series + series-level AI overview
 */
export default function Series() {
  const { id } = useParams();
  if (id) return <SeriesDetail seriesId={Number(id)} />;
  return <SeriesList />;
}

function SeriesList() {
  const [series, setSeries] = useState<MeetingSeries[]>([]);
  const [loading, setLoading] = useState(true);
  const [showCreate, setShowCreate] = useState(false);
  const [newTitle, setNewTitle] = useState("");
  const [newDesc, setNewDesc] = useState("");
  const [newFreq, setNewFreq] = useState<"" | "weekly" | "biweekly" | "monthly">("");

  const load = () =>
    api.listSeries().then(setSeries).finally(() => setLoading(false));

  useEffect(() => {
    load();
  }, []);

  const create = async () => {
    if (!newTitle.trim()) return;
    await api.createSeries(
      newTitle.trim(),
      newDesc.trim() || undefined,
      newFreq || null
    );
    setNewTitle("");
    setNewDesc("");
    setNewFreq("");
    setShowCreate(false);
    load();
  };

  return (
    <div className="mx-auto max-w-transcript w-full px-6 py-8">
      <header className="flex items-end justify-between mb-6 gap-4">
        <div>
          <h1 className="font-display text-3xl tracking-tightish">Series</h1>
          <p className="instrument mt-1 text-ash">
            group recurring meetings · track progress across sessions
          </p>
        </div>
        <button
          onClick={() => setShowCreate(true)}
          className="inline-flex shrink-0 items-center gap-2 rounded-md bg-ember px-4 py-2 text-sm font-medium text-ink hover:brightness-110 transition"
        >
          + New series
        </button>
      </header>

      {showCreate && (
        <div className="mb-6 rounded-md border border-rule bg-carbon/50 p-4">
          <input
            autoFocus
            value={newTitle}
            onChange={(e) => setNewTitle(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && create()}
            placeholder="Series title (e.g. Weekly Standup)"
            className="w-full bg-carbon border border-rule focus:border-ember rounded px-3 py-2 text-sm text-bone placeholder:text-ash/50 focus:outline-none mb-2"
          />
          <input
            value={newDesc}
            onChange={(e) => setNewDesc(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && create()}
            placeholder="Description (optional)"
            className="w-full bg-carbon border border-rule focus:border-ember rounded px-3 py-2 text-sm text-bone placeholder:text-ash/50 focus:outline-none mb-3"
          />
          <div className="mb-3">
            <span className="instrument block mb-1">Frequency — sets the auto title suffix</span>
            <div className="flex gap-2 flex-wrap">
              {([
                ["", "不定期 · MM-DD"],
                ["weekly", "每周 · W##"],
                ["biweekly", "每两周 · B##"],
                ["monthly", "每月 · YYYY-MM"],
              ] as const).map(([v, label]) => (
                <button
                  key={v}
                  onClick={() => setNewFreq(v)}
                  className={`rounded-md px-3 py-1.5 text-sm transition ${
                    newFreq === v
                      ? "bg-ember text-ink font-medium"
                      : "border border-rule bg-carbon text-ash hover:text-bone"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>
          <div className="flex gap-2">
            <button onClick={create} className="rounded bg-ember px-3 py-1.5 text-sm font-medium text-ink hover:brightness-110">
              Create
            </button>
            <button onClick={() => setShowCreate(false)} className="rounded border border-rule px-3 py-1.5 text-sm text-ash hover:text-bone">
              Cancel
            </button>
          </div>
        </div>
      )}

      {loading && <p className="text-ash">Loading…</p>}

      {!loading && series.length === 0 && (
        <div className="py-16 text-center border border-dashed border-rule rounded-md">
          <p className="font-display italic text-lg text-ash">No series yet.</p>
          <p className="instrument mt-2 text-ash/70">
            create a series, then assign meetings to it
          </p>
        </div>
      )}

      <div className="space-y-3">
        {series.map((s) => (
          <Link
            key={s.id}
            to={`/series/${s.id}`}
            className="block rounded-md border border-rule bg-carbon/40 p-4 hover:bg-carbon/70 transition group"
          >
            <div className="flex items-baseline justify-between">
              <span className="font-display text-lg text-bone group-hover:text-ember transition-colors">
                {s.title}
              </span>
              <span className="instrument text-ash">
                {s.meeting_count ?? 0} meeting{(s.meeting_count ?? 0) === 1 ? "" : "s"}
              </span>
            </div>
            {s.description && (
              <p className="text-sm text-ash mt-1">{s.description}</p>
            )}
            {s.summary && (
              <p className="text-sm text-ash/60 mt-2 line-clamp-2">
                {s.summary.replace(/[*#\n]/g, " ").trim().slice(0, 120)}
                {s.summary.length > 120 ? "…" : ""}
              </p>
            )}
          </Link>
        ))}
      </div>
    </div>
  );
}

function SeriesDetail({ seriesId }: { seriesId: number }) {
  const navigate = useNavigate();
  const [detail, setDetail] = useState<SeriesDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [summarizing, setSummarizing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getSeries(seriesId)
      .then(setDetail)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, [seriesId]);

  const runOverview = async () => {
    setSummarizing(true);
    setDetail((d) => (d ? { ...d, summary: "" } : d));
    try {
      const full = await api.summarizeSeriesStream(seriesId, (d) =>
        setDetail((prev) => (prev ? { ...prev, summary: (prev.summary ?? "") + d } : prev))
      );
      if (!full) throw new Error("Overview unavailable — is the translator endpoint enabled?");
    } catch (e: any) {
      setError(e.message || "Overview failed");
    } finally {
      setSummarizing(false);
    }
  };

  const remove = async () => {
    if (!confirm("Delete this series? Meetings will be kept but ungrouped.")) return;
    await api.deleteSeries(seriesId);
    navigate("/series");
  };

  // Rename the series title.
  const [editingTitle, setEditingTitle] = useState(false);
  const [titleDraft, setTitleDraft] = useState("");
  const saveTitle = async () => {
    const t = titleDraft.trim();
    setEditingTitle(false);
    if (!t || t === detail?.title) return;
    const updated = await api.updateSeries(seriesId, { title: t });
    setDetail((d) => (d ? { ...d, title: updated.title } : d));
  };

  // Manual overview replacement (e.g. paste a better one from company Copilot)
  const [editingSummary, setEditingSummary] = useState(false);
  const [summaryDraft, setSummaryDraft] = useState("");
  const [savingSummary, setSavingSummary] = useState(false);

  const saveSummary = async () => {
    setSavingSummary(true);
    try {
      await api.updateSeries(seriesId, { summary: summaryDraft });
      setDetail((d) => (d ? { ...d, summary: summaryDraft } : d));
      setEditingSummary(false);
    } finally {
      setSavingSummary(false);
    }
  };

  if (loading) return <div className="mx-auto max-w-transcript w-full px-6 py-8"><p className="text-ash">Loading…</p></div>;
  if (error || !detail)
    return (
      <div className="mx-auto max-w-transcript w-full px-6 py-8">
        <Link to="/series" className="instrument text-ash hover:text-bone">← all series</Link>
        <p className="mt-4 text-alert">{error || "Not found"}</p>
      </div>
    );

  return (
    <div className="mx-auto max-w-transcript w-full px-6 py-8">
      <Link to="/series" className="instrument text-ash hover:text-bone transition">
        ← all series
      </Link>

      <header className="mt-4 mb-6 group/hdr">
        {editingTitle ? (
          <input
            autoFocus
            value={titleDraft}
            onChange={(e) => setTitleDraft(e.target.value)}
            onBlur={saveTitle}
            onKeyDown={(e) => {
              if (e.key === "Enter") (e.target as HTMLInputElement).blur();
              if (e.key === "Escape") setEditingTitle(false);
            }}
            className="w-full bg-transparent border-b border-ember font-display text-3xl tracking-tightish text-bone focus:outline-none py-1"
          />
        ) : (
          <h1
            onClick={() => {
              setTitleDraft(detail.title);
              setEditingTitle(true);
            }}
            className="font-display text-3xl tracking-tightish cursor-text"
            title="Click to rename"
          >
            {detail.title}
          </h1>
        )}
        {detail.description && (
          <p className="text-ash mt-1">{detail.description}</p>
        )}
        <p className="instrument mt-2 text-ash">
          {detail.meetings.length} meeting{detail.meetings.length === 1 ? "" : "s"}
          {detail.frequency && (
            <span className="text-jade/80">
              {" · "}
              {{ weekly: "每周 weekly", biweekly: "每两周 bi-weekly", monthly: "每月 monthly" }[
                detail.frequency
              ] ?? detail.frequency}
            </span>
          )}
          <span className="opacity-0 group-hover/hdr:opacity-100 transition-opacity">
            {" · "}click title to rename
          </span>
        </p>
      </header>

      {/* Series-level AI overview */}
      {(editingSummary || detail.summary !== null || summarizing) && (
        <section className="mb-6 rounded-md border border-jade/30 bg-carbon/50 p-4">
          <div className="flex items-center gap-2 mb-2">
            <h2 className="instrument text-jade">📊 Progress Overview</h2>
            <span className="instrument text-ash/60">series-level · {detail.meetings.length} meetings</span>
            {summarizing && (
              <span className="instrument text-ember animate-ember-pulse">generating…</span>
            )}
            {!summarizing && !editingSummary && (
              <button
                onClick={() => {
                  setSummaryDraft(detail.summary ?? "");
                  setEditingSummary(true);
                }}
                className="ml-auto instrument text-ash hover:text-ember transition"
                title="Replace this overview — paste a better one from anywhere"
              >
                ✎ replace
              </button>
            )}
          </div>
          {editingSummary ? (
            <div className="space-y-2">
              <textarea
                value={summaryDraft}
                onChange={(e) => setSummaryDraft(e.target.value)}
                rows={10}
                placeholder="Paste or write the series overview…"
                autoFocus
                className="w-full bg-carbon border border-rule focus:border-ember rounded px-2 py-1.5 text-sm text-bone placeholder:text-ash/50 focus:outline-none resize-y"
              />
              <div className="flex gap-2">
                <button
                  onClick={saveSummary}
                  disabled={savingSummary}
                  className="rounded bg-ember px-3 py-1 text-xs font-medium text-ink hover:brightness-110 disabled:opacity-50"
                >
                  {savingSummary ? "Saving…" : "Save"}
                </button>
                <button
                  onClick={() => setEditingSummary(false)}
                  disabled={savingSummary}
                  className="rounded border border-rule px-3 py-1 text-xs text-ash hover:text-bone disabled:opacity-50"
                >
                  Cancel
                </button>
              </div>
            </div>
          ) : (
            <div className="text-sm text-bone whitespace-pre-wrap leading-relaxed">
              {detail.summary}
              {summarizing && (
                <span className="inline-block w-2 h-4 ml-0.5 bg-ember animate-cursor-blink align-text-bottom" />
              )}
            </div>
          )}
        </section>
      )}

      <div className="flex gap-2 mb-6">
        <button
          onClick={runOverview}
          disabled={summarizing || detail.meetings.length === 0}
          className="rounded bg-ember px-4 py-2 text-sm font-medium text-ink hover:brightness-110 disabled:opacity-50 transition"
        >
          {summarizing ? "Analyzing…" : detail.summary ? "Regenerate overview" : "📊 Generate overview"}
        </button>
        <button
          onClick={remove}
          className="rounded border border-rule bg-carbon px-3 py-2 text-sm text-ash hover:text-ember transition"
        >
          Delete series
        </button>
      </div>

      {/* Meetings in this series */}
      <h2 className="instrument text-ash mb-3">Meetings</h2>
      <ul className="divide-y divide-rule border-t border-b border-rule">
        {detail.meetings.map((m) => (
          <li key={m.id}>
            <Link
              to={`/meetings/${m.id}`}
              className="group flex items-baseline gap-4 py-4 hover:bg-carbon/40 -mx-2 px-2 rounded-sm transition"
            >
              <span className="font-mono text-2xs text-ash tabular-nums w-12 shrink-0">
                #{String(m.id).padStart(3, "0")}
              </span>
              <span className="flex-1 min-w-0">
                <span className="block text-bone group-hover:text-ember transition truncate">
                  {m.title}
                </span>
                <span className="block instrument mt-0.5 text-ash">
                  {m.started_at ? new Date(m.started_at).toLocaleDateString() : "—"}
                </span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
      {detail.meetings.length === 0 && (
        <p className="py-8 text-center text-ash">
          No meetings assigned to this series yet.
        </p>
      )}
    </div>
  );
}
