import type { Meeting, Utterance } from "./api";

/**
 * Export utilities — turn a meeting + its utterances into downloadable text.
 *
 * Five formats, each tuned to a real use:
 *   TXT  — plain bilingual lines, paste anywhere
 *   MD   — readable doc with headers + speaker labels, good for notes/wiki
 *   HTML — styled transcript page with color-coded speakers, open in a browser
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

export type ExportFormat = "txt" | "md" | "html" | "srt" | "json";

/** Display name for an utterance's speaker, falling back gracefully. */
function speakerOf(u: Utterance): string {
  return u.speaker_label?.trim() || "Speaker";
}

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
    case "html":
      return toHtml(meeting, utterances);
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
    const spk = ` ${speakerOf(u)}:`;
    lines.push(`${ts}${lang}${spk} ${u.text}`);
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

  // Group consecutive utterances by speaker so each speaker's run reads as
  // one block, with the speaker name as a bolded header. A new block starts
  // whenever the speaker changes.
  let curSpeaker = "";
  for (const u of utterances) {
    const spk = speakerOf(u);
    if (spk !== curSpeaker) {
      curSpeaker = spk;
      lines.push(`---`, "");
      lines.push(`### ${spk}`);
      lines.push("");
    }
    const lang = LANG_LABEL[u.lang] ? ` **${LANG_LABEL[u.lang]}**` : "";
    lines.push(`${fmtTs(u.start_ts)}${lang} ${u.text}`);
    if (u.translation) {
      lines.push(`> ${u.translation}`);
    }
    lines.push("");
  }
  return lines.join("\n");
}

/**
 * Distinct speaker list in order of first appearance. Used to assign each a
 * stable color in the HTML export.
 */
function speakerPalette(utterances: Utterance[]): string[] {
  const seen: string[] = [];
  for (const u of utterances) {
    const spk = speakerOf(u);
    if (!seen.includes(spk)) seen.push(spk);
  }
  return seen;
}

// A small, high-contrast palette for speaker color-coding in the HTML export.
const _HTML_COLORS = [
  "#166E4D", // bottle green (brand)
  "#B45309", // ochre
  "#6B8FCB", // blue
  "#C97B9E", // rose
  "#8B7EC8", // violet
  "#D4A53A", // amber
  "#4FAEB8", // teal
  "#B8763E", // bronze
];

function toHtml(meeting: Meeting, utterances: Utterance[]): string {
  const date = new Date(meeting.started_at).toLocaleString();
  const speakers = speakerPalette(utterances);
  const colorOf = (spk: string): string =>
    _HTML_COLORS[speakers.indexOf(spk) % _HTML_COLORS.length];

  const esc = (s: string): string =>
    s
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");

  // Build the dialogue blocks, grouping consecutive same-speaker utterances.
  const blocks: string[] = [];
  let curSpeaker = "";
  let body: string[] = [];
  const flush = () => {
    if (curSpeaker && body.length) {
      const color = colorOf(curSpeaker);
      blocks.push(
        `      <div class="turn">` +
          `<span class="name" style="color:${color}">${esc(
            curSpeaker
          )}</span>` +
          `<div class="lines">\n${body.join("\n")}\n      </div></div>`
      );
    }
    body = [];
  };

  for (const u of utterances) {
    const spk = speakerOf(u);
    if (spk !== curSpeaker) {
      flush();
      curSpeaker = spk;
    }
    const ts = fmtTs(u.start_ts);
    const lang = LANG_LABEL[u.lang] ? ` · ${esc(LANG_LABEL[u.lang])}` : "";
    body.push(
      `        <p class="line"><span class="ts">${esc(ts)}</span><span class="lang">${lang}</span> ${esc(
        u.text
      )}</p>`
    );
    if (u.translation) {
      body.push(`        <p class="trans">${esc(u.translation)}</p>`);
    }
  }
  flush();

  const summaryHtml = meeting.summary
    ? `<section class="summary"><h2>Summary</h2>${esc(
        meeting.summary
      ).replace(/\n/g, "<br>")}</section>`
    : "";

  return `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${esc(meeting.title)}</title>
<style>
  :root {
    --bg: #F6F8FA; --panel: #FFFFFF; --ink: #24292F; --muted: #6A737D;
    --rule: #E1E5EA; --trans: #0F766E;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; background: var(--bg); color: var(--ink);
    font: 15px/1.6 "Inter", "Noto Sans SC", -apple-system, sans-serif;
    -webkit-font-smoothing: antialiased;
  }
  .wrap { max-width: 760px; margin: 0 auto; padding: 48px 24px 80px; }
  header h1 { font: 600 28px/1.2 "Fraunces", Georgia, serif; margin: 0 0 6px; }
  header .meta { color: var(--muted); font-size: 13px; margin-bottom: 8px; }
  .legend { display: flex; flex-wrap: wrap; gap: 14px; margin: 20px 0 28px;
            padding-bottom: 20px; border-bottom: 1px solid var(--rule); }
  .legend span { font-size: 13px; font-weight: 600; }
  .legend i { display: inline-block; width: 10px; height: 10px; border-radius: 50%;
              margin-right: 6px; vertical-align: middle; }
  .summary { background: var(--panel); border: 1px solid var(--rule);
             border-radius: 8px; padding: 18px 22px; margin-bottom: 36px;
             box-shadow: 0 1px 2px rgba(36, 41, 47, 0.05); }
  .summary h2 { font: 600 16px "Inter", sans-serif; margin: 0 0 8px; color: var(--muted); }
  .turn { margin-bottom: 26px; }
  .turn .name { font-weight: 700; font-size: 14px; display: block; margin-bottom: 6px; }
  .turn .lines { border-left: 3px solid var(--rule); padding-left: 16px; }
  .line { margin: 0 0 2px; }
  .ts { color: var(--muted); font: 12px "JetBrains Mono", monospace; margin-right: 6px; }
  .lang { color: var(--muted); font-size: 11px; }
  .trans { color: var(--trans); font-size: 14px; margin: 2px 0 8px; font-style: italic; }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>${esc(meeting.title)}</h1>
    <div class="meta">${esc(date)} · ${utterances.length} utterances · ${
    speakers.length
  } speaker${speakers.length === 1 ? "" : "s"}</div>
  </header>

${summaryHtml}

  <div class="legend">
${speakers
  .map(
    (s) =>
      `    <span style="color:${colorOf(
        s
      )}"><i style="background:${colorOf(s)}"></i>${esc(s)}</span>`
  )
  .join("\n")}
  </div>

${blocks.join("\n\n")}
</div>
</body>
</html>`;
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
  html: "text/html;charset=utf-8",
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
