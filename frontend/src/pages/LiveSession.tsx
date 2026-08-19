import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useAudioCapture } from "../hooks/useAudioCapture";
import { useLiveTranscript } from "../hooks/useLiveTranscript";
import { api, type MeetingSeries } from "../lib/api";
import TranscriptEntry from "../components/TranscriptEntry";

/**
 * LiveSession — the recording booth.
 *
 * Layout: a centered column. A tape-deck-style control strip up top (REC
 * indicator + elapsed timer + start/stop), then the bilingual transcript
 * stream below. The whole job of this page is "watch two languages arrive".
 */

/** Mirror of the backend's suffix logic, for the live title preview. */
function suffixFor(frequency?: string | null): string {
  const d = new Date();
  if (frequency === "weekly" || frequency === "biweekly") {
    // ISO week number
    const t = new Date(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()));
    const day = t.getUTCDay() || 7;
    t.setUTCDate(t.getUTCDate() + 4 - day);
    const yearStart = new Date(Date.UTC(t.getUTCFullYear(), 0, 1));
    const week = Math.ceil(((t.getTime() - yearStart.getTime()) / 86400000 + 1) / 7);
    return frequency === "weekly" ? `W${week}` : `B${Math.ceil(week / 2)}`;
  }
  if (frequency === "monthly") {
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
  }
  return `${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

export default function LiveSession() {
  const [title, setTitle] = useState("");
  const [elapsed, setElapsed] = useState(0); // seconds
  const [enableMic, setEnableMic] = useState(true);
  const [enableDisplay, setEnableDisplay] = useState(false);
  const [showTranslation, setShowTranslation] = useState(true);
  // Pre-roll: optionally start the meeting inside an existing series, so it
  // gets grouped + titled (W## / B## / YYYY-MM) by the series' recurrence.
  const [allSeries, setAllSeries] = useState<MeetingSeries[]>([]);
  const [seriesId, setSeriesId] = useState<number | null>(null);
  // Post-session: title editing + summary
  const [savedTitle, setSavedTitle] = useState("");
  const [editingTitle, setEditingTitle] = useState(false);
  const [titleDraft, setTitleDraft] = useState("");
  const [summary, setSummary] = useState<string | null>(null);
  const [summarizing, setSummarizing] = useState(false);

  const { finals, partial, meetingId, serverTitle, status, error, connect, disconnect, sendAudio, setTranslationEnabled } =
    useLiveTranscript(title || "Untitled session");

  useEffect(() => {
    api.listSeries().then(setAllSeries).catch(() => {});
  }, []);

  const selectedSeries = allSeries.find((s) => s.id === seriesId) ?? null;
  const titleSuffix = suffixFor(selectedSeries?.frequency);

  const { start: startCapture, stop: stopCapture, status: micStatus, error: micError, level, sources: activeSources } =
    useAudioCapture(sendAudio);

  const running = status === "live" || status === "connecting";

  // Adopt the server-side title (with the auto-appended date) for display
  // once the meeting exists.
  useEffect(() => {
    if (serverTitle) {
      setSavedTitle(serverTitle);
    }
  }, [serverTitle]);

  // Elapsed timer — runs only while live.
  useEffect(() => {
    if (status !== "live") return;
    const id = setInterval(() => setElapsed((s) => s + 1), 1000);
    return () => clearInterval(id);
  }, [status]);
  useEffect(() => {
    if (!running) setElapsed(0);
  }, [running]);

  const begin = (resumeMeetingId?: number) => {
    connect(resumeMeetingId, seriesId);
    // Build the list of sources to capture based on checkboxes.
    const srcs: ("mic" | "display")[] = [];
    if (enableMic) srcs.push("mic");
    if (enableDisplay) srcs.push("display");
    if (srcs.length === 0) srcs.push("mic"); // fallback
    setTimeout(() => void startCapture(srcs), 300);
  };
  const end = () => {
    stopCapture();
    disconnect();
    setSavedTitle(serverTitle || title || "Untitled session");
  };

  // Post-session: rename the meeting.
  const saveTitle = async () => {
    if (!meetingId || titleDraft.trim() === savedTitle) {
      setEditingTitle(false);
      return;
    }
    try {
      await api.updateMeeting(meetingId, { title: titleDraft.trim() });
      setSavedTitle(titleDraft.trim());
      setTitle(titleDraft.trim());
    } catch {
      setTitleDraft(savedTitle);
    }
    setEditingTitle(false);
  };

  // Post-session: generate summary.
  const runSummary = async () => {
    if (!meetingId) return;
    setSummarizing(true);
    setSummary("");
    try {
      const full = await api.summarizeMeetingStream(meetingId, (d) =>
        setSummary((s) => (s ?? "") + d)
      );
      if (!full) throw new Error();
    } catch {
      setSummary("Summary failed — is the translator endpoint configured?");
    } finally {
      setSummarizing(false);
    }
  };

  // Reset everything for a new recording.
  const reset = () => {
    setSummary(null);
    setSavedTitle("");
    setEditingTitle(false);
    // Reload to clear hook state (finals, WS) cleanly.
    window.location.reload();
  };

  // Resume an existing meeting — fetch the list, let user pick.
  const [resumeList, setResumeList] = useState<{id: number; title: string}[] | null>(null);
  const openResume = async () => {
    const meetings = await api.listMeetings();
    setResumeList(meetings.map((m) => ({ id: m.id, title: m.title })));
  };
  const resumeMeeting = (id: number, mt: string) => {
    setResumeList(null);
    setTitle(mt);
    setSavedTitle(mt);
    begin(id);
  };

  // Autoscroll the transcript to the latest entry as it arrives.
  const bottomRef = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [finals.length, partial]);

  return (
    <div className="mx-auto max-w-transcript w-full px-6 py-8">
      {/* ── Header: title input (pre-roll) or session summary (live) ── */}
      <header className="mb-6">
        {!running ? (
          <>
            <label className="block">
              <span className="instrument block mb-2">Session title</span>
              <div className="flex items-baseline gap-2 border-b border-rule focus-within:border-ember py-2 transition-colors">
                <input
                  type="text"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  className="flex-1 min-w-0 bg-transparent font-display text-2xl placeholder:text-ash/50 focus:outline-none"
                />
                <span className="font-display text-2xl text-ash shrink-0">
                  · {titleSuffix}
                </span>
              </div>
            </label>

            {/* Part of a series? — recurrence drives the suffix above */}
            {allSeries.length > 0 && (
              <div className="mt-3">
                <span className="instrument block mb-1">Part of series (optional)</span>
                <select
                  value={seriesId ?? ""}
                  onChange={(e) => setSeriesId(e.target.value ? Number(e.target.value) : null)}
                  className="bg-carbon border border-rule focus:border-ember rounded px-2 py-1.5 text-sm text-bone focus:outline-none"
                >
                  <option value="">— none —</option>
                  {allSeries.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.title}
                      {s.frequency ? ` · ${s.frequency}` : ""}
                    </option>
                  ))}
                </select>
                {selectedSeries?.frequency && (
                  <span className="instrument ml-3 text-jade/80">
                    {selectedSeries.frequency} · title becomes “{title.trim() || "Untitled session"} · {titleSuffix}”
                  </span>
                )}
              </div>
            )}

            {/* Audio source — can enable both at once */}
            <div className="mt-4">
              <span className="instrument block mb-2">Audio source</span>
              <div className="flex gap-2 flex-wrap">
                <button
                  onClick={() => setEnableMic((v) => !v)}
                  className={`rounded-md px-3 py-1.5 text-sm transition ${
                    enableMic
                      ? "bg-ember text-ink font-medium"
                      : "border border-rule bg-carbon text-ash hover:text-bone"
                  }`}
                >
                  🎙 Microphone {enableMic ? "✓" : ""}
                </button>
                <button
                  onClick={() => setEnableDisplay((v) => !v)}
                  className={`rounded-md px-3 py-1.5 text-sm transition ${
                    enableDisplay
                      ? "bg-ember text-ink font-medium"
                      : "border border-rule bg-carbon text-ash hover:text-bone"
                  }`}
                >
                  🖥 Tab / system {enableDisplay ? "✓" : ""}
                </button>
              </div>
              {enableDisplay && (
                <p className="instrument mt-2 text-ash/70">
                  pick the tab playing audio · check "share tab audio" when prompted
                </p>
              )}
              {enableMic && enableDisplay && (
                <p className="instrument mt-1 text-jade/70">
                  both sources active — your voice + meeting audio will be mixed
                </p>
              )}
            </div>
          </>
        ) : (
          <div>
            <h1 className="font-display text-2xl tracking-tightish">
              {serverTitle || title || "Untitled session"}
            </h1>
            <p className="instrument mt-1 text-ash">
              {meetingId ? `meeting #${meetingId}` : "starting…"}
            </p>
          </div>
        )}
      </header>

      {/* ── Tape-deck control strip ── */}
      <div className="sticky top-0 z-10 -mx-6 px-6 py-3 mb-6 bg-ink/90 backdrop-blur-sm border-b border-rule">
        <div className="flex items-center gap-4">
          {/* REC indicator */}
          <div className="flex items-center gap-2">
            <span
              className={`inline-block h-2.5 w-2.5 rounded-full ${
                running ? "bg-alert animate-ember-pulse" : "bg-alert/30"
              }`}
              aria-hidden
            />
            <span className="instrument text-bone">
              {running ? "REC" : "READY"}
            </span>
          </div>

          {/* Elapsed timer */}
          <span className="font-mono text-sm tabular-nums text-ash">
            {formatElapsed(elapsed)}
          </span>

          {/* Mic state + input level meter */}
          <span className="instrument text-ash/70 hidden sm:inline">
            {micStatus === "active"
              ? activeSources.includes("mic") && activeSources.includes("display")
                ? "mic + tab"
                : activeSources.includes("display")
                  ? "tab audio"
                  : "mic on"
              : micStatus === "denied"
                ? "permission denied"
                : micStatus === "requesting"
                  ? "requesting…"
                  : ""}
          </span>
          {/* Level meter — shows if the mic is actually receiving audio */}
          {running && micStatus === "active" && (
            <div className="flex items-center gap-1.5">
              <div className="flex items-end gap-px h-3">
                {[0.15, 0.3, 0.45, 0.6, 0.75].map((thresh) => (
                  <span
                    key={thresh}
                    className={`w-1 rounded-sm transition-colors ${
                      level >= thresh
                        ? thresh > 0.6
                          ? "bg-ember"
                          : "bg-jade"
                        : "bg-soot"
                    }`}
                    style={{ height: `${(thresh + 0.25) * 100}%` }}
                  />
                ))}
              </div>
            </div>
          )}

          {/* Translation toggle — also tells the backend to skip LLM calls when off */}
          <button
            onClick={() => {
              const next = !showTranslation;
              setShowTranslation(next);
              setTranslationEnabled(next);
            }}
            className={`rounded px-2 py-1 text-xs font-medium transition ${
              showTranslation
                ? "bg-jade/20 text-jade border border-jade/40"
                : "border border-rule text-ash hover:text-bone"
            }`}
            title="Show/hide translations"
          >
            {showTranslation ? "译 ON" : "译 OFF"}
          </button>

          <div className="flex-1" />

          {/* Primary action */}
          {!running ? (
            <div className="flex items-center gap-2">
              <button
                onClick={() => begin()}
                className="inline-flex items-center gap-2 rounded-md bg-ember px-4 py-2 text-sm font-medium text-ink hover:brightness-110 transition"
              >
                <span className="inline-block h-2 w-2 rounded-full bg-ink" aria-hidden />
                Start recording
              </button>
              <button
                onClick={openResume}
                className="inline-flex items-center gap-2 rounded-md border border-rule bg-carbon px-3 py-2 text-sm text-ash hover:text-bone transition"
              >
                Resume existing
              </button>
            </div>
          ) : (
            <button
              onClick={end}
              className="inline-flex items-center gap-2 rounded-md border border-rule bg-carbon px-4 py-2 text-sm font-medium text-bone hover:bg-soot transition"
            >
              <span className="inline-block h-2.5 w-2.5 bg-bone" aria-hidden />
              Stop
            </button>
          )}
        </div>

        {(error || micError) && (
          <p className="mt-2 text-sm text-alert">
            {error || micError}
            {micStatus === "denied" &&
              " — allow microphone access in your browser settings."}
          </p>
        )}
      </div>

      {/* ── Transcript stream ── */}
      <section
        aria-label="Transcript"
        className="min-h-[40vh]"
      >
        {finals.length === 0 && !partial && (
          <EmptyState running={running} />
        )}

        {/* Show only the latest 10 to keep the page from growing unbounded. */}
        {finals.length > 10 && (
          <p className="instrument text-ash/60 pb-2">
            showing latest 10 of {finals.length} · stop to see the full transcript
          </p>
        )}
        <ol>
          {finals.slice(-10).map((u, i) => (
            <TranscriptEntry
              key={u.utterance_id}
              utterance={u}
              index={finals.length - 10 + i + 1}
              showTranslation={showTranslation}
            />
          ))}
        </ol>

        {/* In-flight partial — the live writing cursor */}
        {partial && (
          <div className="flex gap-4 py-4">
            <div className="w-8 shrink-0" />
            <div className="w-px shrink-0 self-stretch">
              <div className="h-full w-px bg-ember/60" />
            </div>
            <p className="flex-1 text-bone/80 italic">
              {partial.text}
              <span className="ml-0.5 inline-block w-[2px] h-[1.1em] -mb-[0.15em] bg-ember animate-cursor-blink align-middle" />
            </p>
            <span className="instrument shrink-0">…</span>
          </div>
        )}

        {/* Listening indicator — shows between utterances so the screen isn't dead */}
        {running && (
          <div className="flex items-center gap-2 py-3 text-ash/50">
            <span className="inline-block h-1.5 w-1.5 rounded-full bg-ember animate-ember-pulse" />
            <span className="instrument">listening</span>
          </div>
        )}
        <div ref={bottomRef} />
      </section>

      {/* ── Post-session panel: playback, rename, summary ── */}
      {meetingId && !running && finals.length > 0 && (
        <div className="mt-8 pt-6 border-t border-rule">
          <div className="rounded-md border border-rule bg-carbon/50 p-4">
            <div className="flex items-center justify-between mb-3">
              <span className="instrument text-jade">● Recording complete</span>
              <span className="instrument text-ash">meeting #{meetingId}</span>
            </div>

            {/* Editable title */}
            <div className="mb-3">
              {editingTitle ? (
                <input
                  autoFocus
                  value={titleDraft}
                  onChange={(e) => setTitleDraft(e.target.value)}
                  onBlur={saveTitle}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") saveTitle();
                    if (e.key === "Escape") {
                      setTitleDraft(savedTitle);
                      setEditingTitle(false);
                    }
                  }}
                  className="w-full bg-transparent border-b border-ember font-display text-xl focus:outline-none py-1"
                />
              ) : (
                <button
                  onClick={() => {
                    setTitleDraft(savedTitle);
                    setEditingTitle(true);
                  }}
                  className="font-display text-xl text-bone hover:text-ember transition text-left"
                  title="Click to rename"
                >
                  {savedTitle} <span className="text-ash text-sm">✎</span>
                </button>
              )}
            </div>

            {/* Audio playback */}
            <audio
              controls
              preload="none"
              src={`/api/audio/${meetingId}`}
              className="w-full mb-3"
            />

            {/* Summary */}
            {(summary || summarizing) && (
              <div className="mb-3 rounded bg-ink/50 p-3">
                <span className="instrument text-ash block mb-1">
                  Summary{summarizing ? " · generating…" : ""}
                </span>
                <p className="text-sm text-bone whitespace-pre-wrap">
                  {summary}
                  {summarizing && (
                    <span className="inline-block w-2 h-4 ml-0.5 bg-ember animate-cursor-blink align-text-bottom" />
                  )}
                </p>
              </div>
            )}

            {/* Actions */}
            <div className="flex flex-wrap items-center gap-2">
              <button
                onClick={runSummary}
                disabled={summarizing}
                className="rounded border border-rule bg-carbon px-3 py-1.5 text-sm text-bone hover:bg-soot disabled:opacity-50 transition"
              >
                {summarizing ? "Summarizing…" : summary ? "Re-summarize" : "Summarize"}
              </button>
              <button
                onClick={reset}
                className="rounded bg-ember px-3 py-1.5 text-sm font-medium text-ink hover:brightness-110 transition"
              >
                ● New recording
              </button>
              <Link
                to={`/meetings/${meetingId}`}
                className="ml-auto text-sm text-jade hover:text-bone transition"
              >
                Full detail view →
              </Link>
            </div>
          </div>
        </div>
      )}

      {/* Resume existing meeting modal */}
      {resumeList && (
        <div
          className="fixed inset-0 z-50 bg-ink/80 flex items-center justify-center p-4"
          onClick={() => setResumeList(null)}
        >
          <div
            className="bg-carbon border border-rule rounded-md max-w-md w-full max-h-[60vh] overflow-y-auto p-4"
            onClick={(e) => e.stopPropagation()}
          >
            <h2 className="font-display text-lg mb-3">Resume a meeting</h2>
            {resumeList.length === 0 ? (
              <p className="text-ash text-sm">No existing meetings.</p>
            ) : (
              <ul className="divide-y divide-rule">
                {resumeList.map((m) => (
                  <li key={m.id}>
                    <button
                      onClick={() => resumeMeeting(m.id, m.title)}
                      className="w-full text-left py-2.5 hover:text-ember transition"
                    >
                      <span className="font-mono text-2xs text-ash mr-2">#{String(m.id).padStart(3, "0")}</span>
                      {m.title}
                    </button>
                  </li>
                ))}
              </ul>
            )}
            <button
              onClick={() => setResumeList(null)}
              className="mt-4 text-sm text-ash hover:text-bone transition"
            >
              Cancel
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

function EmptyState({ running }: { running: boolean }) {
  if (running) {
    return (
      <div className="py-16 text-center">
        {/* pulsing mic indicator — shows the app is alive and listening */}
        <div className="flex items-center justify-center gap-1.5 mb-4">
          <span className="inline-block h-2 w-2 rounded-full bg-ember animate-ember-pulse" />
          <span className="inline-block h-2 w-2 rounded-full bg-ember/60 animate-ember-pulse [animation-delay:200ms]" />
          <span className="inline-block h-2 w-2 rounded-full bg-ember/30 animate-ember-pulse [animation-delay:400ms]" />
        </div>
        <p className="font-display italic text-lg text-ash">Listening…</p>
        <p className="instrument mt-2 text-ash/70">
          speak naturally — text appears after each pause
        </p>
      </div>
    );
  }
  return (
    <div className="py-16 text-center">
      <p className="font-display italic text-lg text-ash">Nothing recorded yet.</p>
      <p className="instrument mt-2 text-ash/70">
        set a title and press start
      </p>
    </div>
  );
}

function formatElapsed(total: number): string {
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  const mm = String(m).padStart(2, "0");
  const ss = String(s).padStart(2, "0");
  return h > 0 ? `${h}:${mm}:${ss}` : `${mm}:${ss}`;
}
