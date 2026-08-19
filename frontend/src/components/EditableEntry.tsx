import { useEffect, useRef, useState } from "react";
import type { Speaker, Utterance } from "../lib/api";
import { api } from "../lib/api";

/**
 * EditableEntry — a transcript row in the meeting detail view.
 *
 * Same visual language as the live TranscriptEntry (sequence no. + language
 * rule + original-over-translation), but each text field is click-to-edit.
 * The speaker can be reassigned from a dropdown (populated from the Speakers
 * page) without entering edit mode.
 */

const LANG_LABEL: Record<string, string> = {
  zh: "中文",
  en: "EN",
  mixed: "EN/中文",
  unknown: "—",
};

const RULE_BY_LANG: Record<string, string> = {
  zh: "bg-ochre",
  en: "bg-jade",
  mixed: "bg-gradient-to-b from-ochre to-jade",
  unknown: "bg-ash",
};

interface Props {
  utterance: Utterance;
  index: number;
  speakers: Speaker[];
  onChange: (updated: Utterance) => void;
  /** Bulk-apply a rename: all utterances with oldLabel become newLabel. */
  onBulkRename?: (oldLabel: string, newLabel: string) => void;
}

export default function EditableEntry({
  utterance,
  index,
  speakers,
  onChange,
  onBulkRename,
}: Props) {
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(utterance.text);
  const [translation, setTranslation] = useState(utterance.translation ?? "");
  const [saving, setSaving] = useState(false);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  // Keep local state in sync if the parent refetches.
  useEffect(() => {
    if (!editing) {
      setText(utterance.text);
      setTranslation(utterance.translation ?? "");
    }
  }, [utterance, editing]);

  // Focus the textarea when entering edit mode.
  useEffect(() => {
    if (editing) textareaRef.current?.focus();
  }, [editing]);

  const startEdit = () => setEditing(true);

  const cancel = () => {
    setText(utterance.text);
    setTranslation(utterance.translation ?? "");
    setEditing(false);
  };

  const save = async () => {
    setSaving(true);
    try {
      const updated = await api.updateUtterance(utterance.id, {
        text,
        translation: translation || null,
      });
      onChange(updated);
      setEditing(false);
    } finally {
      setSaving(false);
    }
  };

  const reassignSpeaker = async (name: string) => {
    const updated = await api.updateUtterance(utterance.id, {
      speaker_label: name || null,
    });
    onChange(updated);
  };

  // Editable speaker field — pick from known speakers (datalist) or type a
  // new name. Committing a name on a row that carries a diarization label
  // (e.g. speaker_0) renames that label across the WHOLE meeting, since all
  // rows with the same label are the same recognized speaker.
  const [nameDraft, setNameDraft] = useState<string | null>(null);
  const commitName = async () => {
    if (nameDraft === null) return;
    const newVal = nameDraft.trim();
    const oldVal = utterance.speaker_label ?? "";
    setNameDraft(null);
    if (newVal === oldVal) return; // unchanged
    if (!newVal) {
      // Cleared → clear this row only (never wipe a whole cluster blindly).
      await reassignSpeaker("");
    } else if (oldVal && onBulkRename) {
      onBulkRename(oldVal, newVal);
    } else {
      await reassignSpeaker(newVal);
    }
  };

  // Find the color of the assigned speaker (if any).
  const speakerColor = utterance.speaker_label
    ? speakers.find((s) => s.name === utterance.speaker_label)?.color
    : undefined;

  return (
    <li className="group flex gap-4 py-4">
      <div className="w-8 shrink-0 pt-0.5 select-none">
        <span className="font-mono text-2xs text-ash tabular-nums">
          {String(index).padStart(2, "0")}
        </span>
      </div>

      {/* rule: speaker color if assigned, else language color */}
      <div className="w-1 shrink-0 self-stretch">
        <div
          className={`h-full w-1 rounded-full ${
            speakerColor ? "" : RULE_BY_LANG[utterance.lang] ?? RULE_BY_LANG.unknown
          }`}
          style={speakerColor ? { backgroundColor: speakerColor } : undefined}
        />
      </div>

      <div className="flex-1 min-w-0">
        {editing ? (
          <div className="space-y-2">
            <textarea
              ref={textareaRef}
              value={text}
              onChange={(e) => setText(e.target.value)}
              rows={2}
              className="w-full bg-carbon border border-rule focus:border-ember rounded px-2 py-1.5 text-bone focus:outline-none resize-y"
            />
            <textarea
              value={translation}
              onChange={(e) => setTranslation(e.target.value)}
              placeholder="translation"
              rows={2}
              className="w-full bg-carbon border border-rule focus:border-ember rounded px-2 py-1.5 text-ash focus:outline-none resize-y"
            />
            <div className="flex gap-2">
              <button
                onClick={save}
                disabled={saving}
                className="rounded bg-ember px-3 py-1 text-xs font-medium text-ink hover:brightness-110 disabled:opacity-50"
              >
                {saving ? "Saving…" : "Save"}
              </button>
              <button
                onClick={cancel}
                disabled={saving}
                className="rounded border border-rule px-3 py-1 text-xs text-ash hover:text-bone disabled:opacity-50"
              >
                Cancel
              </button>
            </div>
          </div>
        ) : (
          // Read mode — click anywhere on the text to edit.
          <div onClick={startEdit} className="cursor-text">
            {utterance.speaker_label && (
              <div className="flex items-center gap-1.5 mb-0.5">
                {speakerColor && (
                  <span
                    className="inline-block h-2 w-2 rounded-full"
                    style={{ backgroundColor: speakerColor }}
                    aria-hidden
                  />
                )}
                <span className="text-2xs font-mono text-ash">{utterance.speaker_label}</span>
              </div>
            )}
            <p className="text-bone">{utterance.text}</p>
            <p className="mt-1 text-ash">
              {utterance.translation || (
                <span className="italic text-ash/50 opacity-0 group-hover:opacity-100 transition-opacity">
                  no translation — click to add
                </span>
              )}
            </p>
            <span className="instrument mt-1.5 inline-block text-ash/40 opacity-0 group-hover:opacity-100 transition-opacity">
              click to edit
            </span>
          </div>
        )}
      </div>

      <div className="shrink-0 pt-1 flex flex-col items-end gap-1.5">
        <input
          list="speaker-name-options"
          value={nameDraft ?? utterance.speaker_label ?? ""}
          placeholder="none"
          onChange={(e) => setNameDraft(e.target.value)}
          onBlur={commitName}
          onKeyDown={(e) => {
            if (e.key === "Enter") (e.target as HTMLInputElement).blur();
            if (e.key === "Escape") setNameDraft(null);
          }}
          className="w-24 text-right text-2xs font-mono text-jade bg-transparent border border-rule rounded px-1 py-0.5 placeholder:text-ash/40 focus:border-ember focus:outline-none transition"
          title={
            utterance.speaker_label
              ? "Rename — applies to every row of this speaker"
              : "Assign a speaker to this row"
          }
        />
        <span className="instrument">{LANG_LABEL[utterance.lang] ?? "—"}</span>
      </div>
    </li>
  );
}
