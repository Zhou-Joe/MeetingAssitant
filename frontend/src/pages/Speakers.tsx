import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, type Speaker } from "../lib/api";

/**
 * Speakers — manage known speakers and enroll their voiceprints.
 *
 * Each speaker has a name, a color, and one or more enrolled voiceprints
 * (audio clips whose ERes2NetV2 embeddings are stored). When diarization runs,
 * clusters are matched against these embeddings to label "speaker_0" → "Alice".
 */
export default function Speakers() {
  const [speakers, setSpeakers] = useState<Speaker[]>([]);
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<number | null>(null); // speakerId being enrolled

  const load = () =>
    api.listSpeakers().then(setSpeakers).catch((e) => setError(e.message));

  useEffect(() => {
    load();
  }, []);

  const add = async () => {
    if (!name.trim()) return;
    setError(null);
    try {
      await api.createSpeaker(name.trim());
      setName("");
      load();
    } catch (e: any) {
      setError(e.message);
    }
  };

  const remove = async (id: number) => {
    if (!confirm("Delete this speaker and their voiceprints?")) return;
    await api.deleteSpeaker(id);
    load();
  };

  const enroll = async (speakerId: number, file: File) => {
    setBusy(speakerId);
    setError(null);
    try {
      await api.enrollVoiceprint(speakerId, file);
      load();
    } catch (e: any) {
      setError(e.message || "Enrollment failed");
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="mx-auto max-w-transcript w-full px-6 py-8">
      <Link to="/" className="instrument text-ash hover:text-bone transition">
        ← all meetings
      </Link>
      <h1 className="font-display text-3xl tracking-tightish mt-4">Speakers</h1>
      <p className="instrument mt-1 text-ash">
        enroll voiceprints so diarization can name speakers automatically
      </p>

      {error && <p className="mt-4 text-alert">{error}</p>}

      {/* Add new speaker */}
      <div className="mt-6 flex gap-2">
        <input
          type="text"
          value={name}
          onChange={(e) => setName(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && add()}
          placeholder="Speaker name (e.g. Alice, 张三)"
          className="flex-1 bg-carbon border border-rule focus:border-ember rounded px-3 py-2 text-sm text-bone placeholder:text-ash/50 focus:outline-none"
        />
        <button
          onClick={add}
          className="rounded bg-ember px-4 py-2 text-sm font-medium text-ink hover:brightness-110"
        >
          Add
        </button>
      </div>

      {/* Speaker list */}
      <ul className="mt-6 divide-y divide-rule border-t border-b border-rule">
        {speakers.map((s) => (
          <SpeakerRow
            key={s.id}
            speaker={s}
            busy={busy === s.id}
            onEnroll={(f) => enroll(s.id, f)}
            onDelete={() => remove(s.id)}
          />
        ))}
      </ul>

      {speakers.length === 0 && (
        <div className="py-16 text-center border border-dashed border-rule rounded-md mt-6">
          <p className="font-display italic text-lg text-ash">No speakers yet.</p>
          <p className="instrument mt-2 text-ash/70">
            add a speaker above, then enroll a 5-10s clip of their voice
          </p>
        </div>
      )}
    </div>
  );
}

function SpeakerRow({
  speaker,
  busy,
  onEnroll,
  onDelete,
}: {
  speaker: Speaker;
  busy: boolean;
  onEnroll: (file: File) => void;
  onDelete: () => void;
}) {
  const fileRef = useRef<HTMLInputElement>(null);
  return (
    <li className="flex items-center gap-4 py-4">
      <span
        className="inline-block h-3 w-3 rounded-full shrink-0"
        style={{ backgroundColor: speaker.color }}
        aria-hidden
      />
      <div className="flex-1 min-w-0">
        <span className="block text-bone">{speaker.name}</span>
        <span className="instrument text-ash">
          {speaker.voiceprint_count ?? 0} voiceprint
          {(speaker.voiceprint_count ?? 0) === 1 ? "" : "s"}
        </span>
      </div>
      <input
        ref={fileRef}
        type="file"
        accept="audio/*"
        className="hidden"
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) onEnroll(f);
          e.target.value = "";
        }}
      />
      <button
        onClick={() => fileRef.current?.click()}
        disabled={busy}
        className="rounded border border-rule bg-carbon px-3 py-1.5 text-sm text-bone hover:bg-soot disabled:opacity-50 transition"
      >
        {busy ? "Enrolling…" : "+ Enroll voice"}
      </button>
      <button
        onClick={onDelete}
        className="rounded border border-rule bg-carbon px-2 py-1.5 text-sm text-ash hover:text-ember transition"
        aria-label="Delete speaker"
      >
        ✕
      </button>
    </li>
  );
}
