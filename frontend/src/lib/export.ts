import type { Meeting, Utterance } from "./api";

/**
 * Export utilities — turn a meeting + its utterances into downloadable text.
 *
 * Four formats, each tuned to a real use:
 *   TXT  — plain bilingual lines, paste anywhere
 *   MD   — readable doc with headers, good for notes/wiki
 *   SRT  — subtitle file, drive the audio/video with the transcript
 *   JSON — raw structured data, for re-import or other tools
 */

function fmtTs(seconds: number | null): string {
  if (seconds == null) return "";
  // For human-readable formats: [MM:SS]
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  return `[${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}]`;
}

// SRT needs HH:MM:SS,mmm
function srtTs(seconds: number | null, offset = 0): string {
  const t = Math.max(0, (seconds ?? 0) + offset);
  const h = Math.floor(t / 3600);
  const m = Math.floor((t % 3600) / 60);
  const s = Math.floor(t % 60);
  const ms = Math.floor((t - Math.floor(t)) * 1000);
  return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:${String(
    s
  ).padStart(2, "0")},${String(ms).padStart(3, "0")}`;
}

const LANG_LABEL: Record<string, string> = {
  zh: "中文",
  en: "EN",
  mixed: "EN/中文",
  unknown: "",
};

export type ExportFormat = "txt" | "md" | "srt" | "json";

export function buildExport(
  format: ExportFormat,
  meeting: Meeting,
  utterances: Utterance[]
): string {
  switch (format) {
    case "txt":
      return toTxt(meeting, utterances);
    case "md":
      return toMd(meeting, utterances);
    case "srt":
      return toSrt(meeting, utterances);
    case "json":
      return JSON.stringify({ meeting, utterances }, null, 2);
  }
}

export function exportFilename(meeting: Meeting, format: ExportFormat): string {
  // slugify title, fallback to id
  const slug =
    meeting.title
      .toLowerCase()
      .replace(/[^\w\u4e00-\u9fff]+/g, "-")
      .replace(/^-+|-+$/g, "")
      .slice(0, 40) || `meeting-${meeting.id}`;
  return `${slug}.${format}`;
}

function toTxt(meeting: Meeting, utterances: Utterance[]): string {
  const lines: string[] = [meeting.title, ""];
  for (const u of utterances) {
    const ts = fmtTs(u.start_ts);
    const lang = LANG_LABEL[u.lang] ? ` (${LANG_LABEL[u.lang]})` : "";
    lines.push(`${ts}${lang} ${u.text}`);
    if (u.translation) lines.push(`${" ".repeat(8)}${u.translation}`);
    lines.push("");
  }
  return lines.join("\n");
}

function toMd(meeting: Meeting, utterances: Utterance[]): string {
  const date = new Date(meeting.started_at).toLocaleString();
  const lines: string[] = [
    `# ${meeting.title}`,
    "",
    `> ${date} · ${utterances.length} utterances`,
    "",
  ];
  if (meeting.summary) {
    lines.push(`## Summary`, "", meeting.summary, "");
  }
  for (const u of utterances) {
    const lang = LANG_LABEL[u.lang] ? ` **${LANG_LABEL[u.lang]}**` : "";
    lines.push(`### ${fmtTs(u.start_ts)}${lang}`);
    lines.push("");
    lines.push(u.text);
    if (u.translation) {
      lines.push("");
      lines.push(`> ${u.translation}`);
    }
    lines.push("");
  }
  return lines.join("\n");
}

function toSrt(_meeting: Meeting, utterances: Utterance[]): string {
  // Each utterance → one cue. Use start_ts → end_ts (fallback +3s).
  return utterances
    .map((u, i) => {
      const start = srtTs(u.start_ts);
      const end = srtTs(u.end_ts ?? (u.start_ts ?? 0) + 3);
      const block = [u.text];
      if (u.translation) block.push(u.translation);
      return `${i + 1}\n${start} --> ${end}\n${block.join("\n")}\n`;
    })
    .join("\n");
}

/** Trigger a browser download of the given content. */
export function downloadFile(filename: string, content: string, mime: string): void {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

const MIME_BY_FORMAT: Record<ExportFormat, string> = {
  txt: "text/plain;charset=utf-8",
  md: "text/markdown;charset=utf-8",
  srt: "application/x-subrip;charset=utf-8",
  json: "application/json;charset=utf-8",
};

export function downloadExport(
  format: ExportFormat,
  meeting: Meeting,
  utterances: Utterance[]
): void {
  const content = buildExport(format, meeting, utterances);
  downloadFile(exportFilename(meeting, format), content, MIME_BY_FORMAT[format]);
}
