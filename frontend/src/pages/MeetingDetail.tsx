import { useEffect, useMemo, useState } from "react";
import { Link, useParams, useNavigate } from "react-router-dom";
import { api, type Meeting, type Utterance, type DiarizeResult, type Speaker, type MeetingSeries } from "../lib/api";
import { downloadExport, type ExportFormat } from "../lib/export";
import EditableEntry from "../components/EditableEntry";

/**
 * MeetingDetail — review, edit, and export a saved meeting.
 *
 * Layout mirrors the rest of the app: a centered max-w-transcript column.
 * Header carries the (editable) title + metadata + actions; below it flows
 * the transcript with click-to-edit rows. Export lives in a small dropdown.
 */

export default function MeetingDetail() {
  const { id } = useParams();
  const meetingId = Number(id);
  const navigate = useNavigate();

  const [meeting, setMeeting] = useState<Meeting | null>(null);
  const [utterances, setUtterances] = useState<Utterance[]>([]);
  const [speakers, setSpeakers] = useState<Speaker[]>([]);
  const [allSeries, setAllSeries] = useState<MeetingSeries[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Title inline-edit
  const [editingTitle, setEditingTitle] = useState(false);
  const [titleDraft, setTitleDraft] = useState("");

  // Export menu
  const [exportOpen, setExportOpen] = useState(false);
  // Diarization
  const [diarizing, setDiarizing] = useState(false);
  const [diarizeMsg, setDiarizeMsg] = useState<string | null>(null);
  // Summary
  const [summarizing, setSummarizing] = useState(false);
  // Live-streamed summary text (shown while generating; also used to keep a
  // freshly generated series overview visible on this page)
  const [streamSummary, setStreamSummary] = useState<string | null>(null);
  const [streamKind, setStreamKind] = useState<"meeting" | "series" | null>(null);
  // Manual summary replacement (e.g. paste a better summary from company Copilot)
  const [editingSummary, setEditingSummary] = useState(false);
  const [summaryDraft, setSummaryDraft] = useState("");
  const [savingSummary, setSavingSummary] = useState(false);

  const startSummaryEdit = () => {
    setSummaryDraft(meeting?.summary ?? "");
    setEditingSummary(true);
  };

  const saveSummary = async () => {
    setSavingSummary(true);
    try {
      const updated = await api.updateMeeting(meetingId, { summary: summaryDraft });
      setMeeting(updated);
      // A manually saved meeting summary replaces any stale stream display.
      setStreamSummary(null);
      setStreamKind(null);
      setEditingSummary(false);
    } finally {
      setSavingSummary(false);
    }
  };
  // Reprocess
  const [reprocessing, setReprocessing] = useState(false);
  const [reprocessMsg, setReprocessMsg] = useState<string | null>(null);
  // Series assignment
  const [seriesOpen, setSeriesOpen] = useState(false);

  const assignToSeries = async (seriesId: number | null) => {
    setSeriesOpen(false);
    const updated = await api.updateMeeting(meetingId, { series_id: seriesId });
    setMeeting(updated);
  };

  const createAndAssignSeries = async () => {
    const name = prompt("New series name:");
    if (!name?.trim()) return;
    const s = await api.createSeries(name.trim());
    setAllSeries((prev) => [...prev, s]);
    await assignToSeries(s.id);
  };

  // Summary mode
  const [summaryOpen, setSummaryOpen] = useState(false);

  const runSeriesSummary = async () => {
    setSummaryOpen(false);
    if (!meeting?.series_id) return;
    setSummarizing(true);
    setStreamKind("series");
    setStreamSummary("");
    try {
      const full = await api.summarizeSeriesStream(meeting.series_id, (d) =>
        setStreamSummary((s) => s + d)
      );
      if (!full) throw new Error("Series overview unavailable — is the translator endpoint enabled?");
    } catch (e: any) {
      setDiarizeMsg(e.message || "Series overview failed");
      setStreamSummary(null);
      setStreamKind(null);
    } finally {
      setSummarizing(false);
    }
  };

  // Search within this meeting's transcript
  const [query, setQuery] = useState("");

  useEffect(() => {
    if (!Number.isFinite(meetingId)) {
      setError("Invalid meeting id.");
      setLoading(false);
      return;
    }
    Promise.all([
      api.getMeeting(meetingId),
      api.listUtterances(meetingId),
      api.listSpeakers(),
      api.listSeries(),
    ])
      .then(([m, us, spks, srs]) => {
        setMeeting(m);
        setTitleDraft(m.title);
        setUtterances(us);
        setSpeakers(spks);
        setAllSeries(srs);
      })
      .catch((e) => setError(e.message || String(e)))
      .finally(() => setLoading(false));
  }, [meetingId]);

  const filtered = useMemo(() => {
    if (!query.trim()) return utterances;
    const q = query.trim().toLowerCase();
    return utterances.filter(
      (u) =>
        u.text.toLowerCase().includes(q) ||
        (u.translation ?? "").toLowerCase().includes(q)
    );
  }, [utterances, query]);

  const saveTitle = async () => {
    if (!meeting || titleDraft.trim() === meeting.title) {
      setEditingTitle(false);
      return;
    }
    try {
      const updated = await api.updateMeeting(meeting.id, { title: titleDraft.trim() });
      setMeeting(updated);
    } catch {
      setTitleDraft(meeting.title);
    }
    setEditingTitle(false);
  };

  const deleteMeeting = async () => {
    if (!meeting) return;
    if (!confirm(`Delete "${meeting.title}"? This cannot be undone.`)) return;
    await api.deleteMeeting(meeting.id);
    navigate("/");
  };

  const onUtteranceChange = (updated: Utterance) => {
    setUtterances((prev) =>
      prev.map((u) => (u.id === updated.id ? updated : u))
    );
  };

  const doExport = (format: ExportFormat) => {
    if (meeting) downloadExport(format, meeting, utterances);
    setExportOpen(false);
  };

  const runDiarize = async () => {
    setDiarizing(true);
    setDiarizeMsg(null);
    try {
      const result: DiarizeResult = await api.diarizeMeeting(meetingId);
      setDiarizeMsg(
        `Labeled ${result.utterances_labeled} utterances · speakers: ${result.speakers.join(", ")}`
      );
      // Reload utterances to show the new speaker labels.
      const us = await api.listUtterances(meetingId);
      setUtterances(us);
    } catch (e: any) {
      setDiarizeMsg(e.message || "Diarization failed");
    } finally {
      setDiarizing(false);
    }
  };

  const runSummarize = async () => {
    setSummarizing(true);
    setStreamKind("meeting");
    setStreamSummary("");
    try {
      const full = await api.summarizeMeetingStream(meetingId, (d) =>
        setStreamSummary((s) => s + d)
      );
      if (!full) throw new Error("Summary unavailable — is the translator endpoint enabled?");
      setMeeting((m) => (m ? { ...m, summary: full } : m));
      setStreamSummary(null);
      setStreamKind(null);
    } catch (e: any) {
      setDiarizeMsg(e.message || "Summary failed");
      setStreamSummary(null);
      setStreamKind(null);
    } finally {
      setSummarizing(false);
    }
  };

  const runReprocess = async () => {
    if (
      !confirm(
        "Reprocess will re-segment the full audio, re-transcribe everything, " +
          "and re-identify speakers. Existing transcript will be replaced. Continue?"
      )
    )
      return;
    setReprocessing(true);
    setReprocessMsg(null);
    try {
      const res = await api.reprocessMeeting(meetingId);
      setReprocessMsg(
        `${res.utterances_created} utterances · speakers: ${res.speakers.join(", ") || "none"}`
      );
      // Reload everything.
      const [m, us] = await Promise.all([
        api.getMeeting(meetingId),
        api.listUtterances(meetingId),
      ]);
      setMeeting(m);
      setUtterances(us);
    } catch (e: any) {
      setReprocessMsg(e.message || "Reprocess failed");
    } finally {
      setReprocessing(false);
    }
  };

  // Compute distinct speaker labels from utterances.
  const speakerLabels = useMemo(() => {
    const labels = utterances
      .map((u) => u.speaker_label)
      .filter((l): l is string => l != null && l.length > 0);
    return [...new Set(labels)];
  }, [utterances]);

  const [renaming, setRenaming] = useState<string | null>(null); // which label is being renamed
  const [renameDraft, setRenameDraft] = useState("");

  // Rename a diarization label across every utterance in this meeting.
  const bulkRename = async (oldLabel: string, newName: string) => {
    if (!newName || newName === oldLabel) return;
    try {
      await api.renameSpeaker(meetingId, oldLabel, newName);
      setUtterances((prev) =>
        prev.map((u) => (u.speaker_label === oldLabel ? { ...u, speaker_label: newName } : u))
      );
    } catch (e: any) {
      setDiarizeMsg(e.message || "Rename failed");
    }
  };

  const doRename = async (oldLabel: string) => {
    const newName = renameDraft.trim();
    if (!newName || newName === oldLabel) {
      setRenaming(null);
      return;
    }
    await bulkRename(oldLabel, newName);
    setRenaming(null);
  };

  if (loading) {
    return (
      <div className="mx-auto max-w-transcript w-full px-6 py-8">
        <p className="text-ash">Loading…</p>
      </div>
    );
  }
  if (error || !meeting) {
    return (
      <div className="mx-auto max-w-transcript w-full px-6 py-8">
        <Link to="/" className="instrument text-ash hover:text-bone transition">
          ← all meetings
        </Link>
        <p className="mt-4 text-alert">{error || "Meeting not found."}</p>
      </div>
    );
  }

  const dateLabel = new Date(meeting.started_at).toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });

  return (
    <div className="mx-auto max-w-transcript w-full px-6 py-8">
      <Link to="/" className="instrument text-ash hover:text-bone transition">
        ← all meetings
      </Link>

      {/* ── Header ── */}
      <header className="mt-4 mb-2">
        {editingTitle ? (
          <input
            value={titleDraft}
            onChange={(e) => setTitleDraft(e.target.value)}
            onBlur={saveTitle}
            onKeyDown={(e) => {
              if (e.key === "Enter") saveTitle();
              if (e.key === "Escape") {
                setTitleDraft(meeting.title);
                setEditingTitle(false);
              }
            }}
            className="w-full bg-transparent border-b border-ember font-display text-3xl tracking-tightish focus:outline-none py-1"
          />
        ) : (
          <h1
            onClick={() => setEditingTitle(true)}
            className="font-display text-3xl tracking-tightish cursor-text hover:text-jade transition-colors"
            title="Click to rename"
          >
            {meeting.title}
          </h1>
        )}
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 mt-2">
          <span className="instrument text-ash">#{String(meeting.id).padStart(3, "0")}</span>
          <span className="instrument text-ash">{dateLabel}</span>
          <span className="instrument text-ash">
            {utterances.length} utterance{utterances.length === 1 ? "" : "s"}
          </span>
          <span className="instrument text-ash uppercase">{meeting.status}</span>
        </div>
      </header>

      {/* ── Summary (streaming / generated / manually replaced) ── */}
      {(editingSummary || streamSummary !== null || meeting.summary) && (
        <section className="mt-4 mb-2 rounded-md border border-rule bg-carbon/50 p-4">
          <div className="flex items-center gap-2 mb-2">
            <h2 className="instrument text-ash">Summary</h2>
            {streamKind === "series" ? (
              <span className="instrument text-jade/70">📊 series overview</span>
            ) : (
              <span className="instrument text-jade/70">📝 this meeting</span>
            )}
            {summarizing && (
              <span className="instrument text-ember animate-ember-pulse">generating…</span>
            )}
            {/* Manual replace — edit button on the right */}
            {!summarizing && !editingSummary && streamKind !== "series" && (
              <button
                onClick={startSummaryEdit}
                className="ml-auto instrument text-ash hover:text-ember transition"
                title="Replace this summary — paste a better one from anywhere"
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
                placeholder="Paste or write the meeting minutes…"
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
              {streamSummary !== null ? streamSummary : meeting.summary}
              {summarizing && streamSummary !== null && (
                <span className="inline-block w-2 h-4 ml-0.5 bg-ember animate-cursor-blink align-text-bottom" />
              )}
            </div>
          )}
        </section>
      )}

      {/* ── Audio playback ── */}
      <audio
        controls
        preload="none"
        src={`/api/audio/${meeting.id}`}
        className="mt-4 w-full"
      />

      {/* ── Speaker legend + rename ── */}
      {speakerLabels.length > 0 && (
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <span className="instrument text-ash">Speakers:</span>
          {speakerLabels.map((label) => (
            <span key={label} className="inline-flex items-center gap-1">
              {renaming === label ? (
                <input
                  autoFocus
                  value={renameDraft}
                  onChange={(e) => setRenameDraft(e.target.value)}
                  onBlur={() => doRename(label)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") doRename(label);
                    if (e.key === "Escape") setRenaming(null);
                  }}
                  className="bg-carbon border border-ember rounded px-2 py-0.5 text-sm text-bone focus:outline-none w-28"
                />
              ) : (
                <button
                  onClick={() => {
                    setRenameDraft(label);
                    setRenaming(label);
                  }}
                  className="inline-flex items-center gap-1.5 rounded border border-rule bg-carbon px-2 py-0.5 text-sm text-bone hover:border-ember/50 transition"
                  title="Click to rename this speaker"
                >
                  <span
                    className="inline-block h-2 w-2 rounded-full"
                    style={{
                      backgroundColor:
                        speakers.find((s) => s.name === label)?.color ?? "#6A737D",
                    }}
                  />
                  {label}
                  <span className="text-ash text-xs">✎</span>
                </button>
              )}
              {/* Register voiceprint from this meeting's audio */}
              <button
                onClick={async () => {
                  try {
                    const res = await api.enrollFromMeeting(meetingId, label, label);
                    alert(
                      `✓ Voiceprint registered for "${res.speaker_name}"\n` +
                        `${res.audio_seconds}s of audio from ${res.segments_used} segments.\n` +
                        `Future meetings will auto-identify this speaker.`
                    );
                    // Reload speakers list
                    const spks = await api.listSpeakers();
                    setSpeakers(spks);
                  } catch (e: any) {
                    alert("Registration failed: " + (e.message || e));
                  }
                }}
                className="text-2xs text-jade/70 hover:text-jade transition border border-jade/20 rounded px-1 py-0.5"
                title="Register this speaker's voiceprint from the meeting audio"
              >
                🔊 register
              </button>
            </span>
          ))}
        </div>
      )}

      {/* ── Action bar: search + export + delete ── */}
      <div className="flex flex-wrap items-center gap-3 py-3 mb-2 border-y border-rule sticky top-0 bg-ink/90 backdrop-blur-sm z-10">
        <input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search transcript…"
          className="flex-1 min-w-[12rem] bg-carbon border border-rule focus:border-ember rounded px-3 py-1.5 text-sm text-bone placeholder:text-ash/50 focus:outline-none"
        />

        {/* Export dropdown */}
        <div className="relative">
          <button
            onClick={() => setExportOpen((v) => !v)}
            className="rounded border border-rule bg-carbon px-3 py-1.5 text-sm text-bone hover:bg-soot transition"
          >
            Export ▾
          </button>
          {exportOpen && (
            <>
              {/* click-away catcher */}
              <div
                className="fixed inset-0 z-10"
                onClick={() => setExportOpen(false)}
              />
              <div className="absolute right-0 mt-1 z-20 w-44 rounded border border-rule bg-carbon shadow-lg overflow-hidden">
                {([
                  ["html", "HTML · speakers"],
                  ["md", "Markdown · speakers"],
                  ["txt", "TXT"],
                  ["srt", "SRT subtitles"],
                  ["json", "JSON"],
                ] as [ExportFormat, string][]).map(([f, label]) => (
                  <button
                    key={f}
                    onClick={() => doExport(f)}
                    className="block w-full text-left px-3 py-2 text-sm text-bone hover:bg-soot transition"
                  >
                    {label}
                  </button>
                ))}
              </div>
            </>
          )}
        </div>

        <button
          onClick={runDiarize}
          disabled={diarizing}
          className="rounded border border-jade/50 bg-carbon px-3 py-1.5 text-sm text-jade hover:bg-soot disabled:opacity-50 transition"
          title="Segment audio, cluster speakers, label each utterance"
        >
          {diarizing ? "Diarizing…" : "Identify speakers"}
        </button>

        {/* Summarize dropdown: this meeting or series overview */}
        <div className="relative">
          <button
            onClick={() => setSummaryOpen((v) => !v)}
            disabled={summarizing}
            className="rounded border border-rule bg-carbon px-3 py-1.5 text-sm text-bone hover:bg-soot disabled:opacity-50 transition"
          >
            {summarizing ? "Summarizing…" : "Summarize ▾"}
          </button>
          {summaryOpen && (
            <>
              <div className="fixed inset-0 z-10" onClick={() => setSummaryOpen(false)} />
              <div className="absolute right-0 mt-1 z-20 w-48 rounded border border-rule bg-carbon shadow-lg overflow-hidden">
                <button
                  onClick={() => { setSummaryOpen(false); runSummarize(); }}
                  className="block w-full text-left px-3 py-2 text-sm text-bone hover:bg-soot transition"
                >
                  📝 This meeting
                </button>
                <button
                  onClick={runSeriesSummary}
                  disabled={!meeting?.series_id}
                  className="block w-full text-left px-3 py-2 text-sm text-bone hover:bg-soot disabled:opacity-40 disabled:cursor-not-allowed transition"
                >
                  📊 Series overview
                  {!meeting?.series_id && <span className="text-ash text-xs"> (assign series first)</span>}
                </button>
              </div>
            </>
          )}
        </div>

        {/* Assign to series */}
        <div className="relative">
          <button
            onClick={() => setSeriesOpen((v) => !v)}
            className="rounded border border-rule bg-carbon px-3 py-1.5 text-sm text-bone hover:bg-soot transition"
          >
            {meeting?.series_id ? (
              <Link to={`/series/${meeting.series_id}`} onClick={(e) => e.stopPropagation()}>
                {allSeries.find((s) => s.id === meeting.series_id)?.title ?? "Series"} ✓
              </Link>
            ) : (
              "Add to series ▾"
            )}
          </button>
          {seriesOpen && (
            <>
              <div className="fixed inset-0 z-10" onClick={() => setSeriesOpen(false)} />
              <div className="absolute right-0 mt-1 z-20 w-52 rounded border border-rule bg-carbon shadow-lg overflow-hidden">
                {allSeries.map((s) => (
                  <button
                    key={s.id}
                    onClick={() => assignToSeries(s.id)}
                    className={`block w-full text-left px-3 py-2 text-sm hover:bg-soot transition ${
                      meeting?.series_id === s.id ? "text-ember" : "text-bone"
                    }`}
                  >
                    {s.title} ({s.meeting_count ?? 0})
                  </button>
                ))}
                <button
                  onClick={createAndAssignSeries}
                  className="block w-full text-left px-3 py-2 text-sm text-jade hover:bg-soot transition border-t border-rule"
                >
                  + Create new series…
                </button>
                {meeting?.series_id && (
                  <button
                    onClick={() => assignToSeries(null)}
                    className="block w-full text-left px-3 py-2 text-sm text-ash hover:bg-soot transition border-t border-rule"
                  >
                    Remove from series
                  </button>
                )}
              </div>
            </>
          )}
        </div>

        <button
          onClick={runReprocess}
          disabled={reprocessing}
          className="rounded border border-ember/40 bg-carbon px-3 py-1.5 text-sm text-ember hover:bg-soot disabled:opacity-50 transition"
          title="Re-segment full audio + re-transcribe + re-identify speakers (global view)"
        >
          {reprocessing ? "Reprocessing…" : "↻ Reprocess"}
        </button>

        <button
          onClick={deleteMeeting}
          className="rounded border border-rule bg-carbon px-3 py-1.5 text-sm text-ash hover:text-ember hover:border-ember/50 transition"
        >
          Delete
        </button>
      </div>

      {diarizeMsg && (
        <p className={`text-sm mb-2 ${diarizeMsg.includes("failed") ? "text-alert" : "text-jade"}`}>
          {diarizeMsg}
        </p>
      )}
      {reprocessMsg && (
        <p className={`text-sm mb-2 ${reprocessMsg.includes("failed") ? "text-alert" : "text-jade"}`}>
          ↻ Reprocessed: {reprocessMsg}
        </p>
      )}

      {/* ── Transcript (own scroll region; header/actions stay put) ── */}
      {utterances.length === 0 ? (
        <div className="py-20 text-center">
          <p className="font-display italic text-lg text-ash">
            This meeting has no transcript.
          </p>
          <p className="instrument mt-2 text-ash/70">
            it may have been stopped before any speech was captured
          </p>
        </div>
      ) : filtered.length === 0 ? (
        <p className="py-12 text-center text-ash">
          No utterances match “{query}”.
        </p>
      ) : (
        <div className="mt-2 max-h-[65vh] overflow-y-auto overscroll-contain rounded-md border border-rule bg-carbon/30 px-4">
          <ol className="divide-y divide-rule">
            {filtered.map((u, i) => (
              <EditableEntry
                key={u.id}
                utterance={u}
                index={i + 1}
                speakers={speakers}
                onChange={onUtteranceChange}
                onBulkRename={bulkRename}
              />
            ))}
          </ol>
        </div>
      )}

      {/* Shared datalist for the per-row speaker inputs (pick or type). */}
      <datalist id="speaker-name-options">
        {speakers.map((s) => (
          <option key={s.id} value={s.name} />
        ))}
      </datalist>
    </div>
  );
}
