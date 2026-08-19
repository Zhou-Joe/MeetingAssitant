import type { FinalUtterance } from "../hooks/useLiveTranscript";

/**
 * One committed utterance, rendered as the signature "bilingual bar":
 *
 *   ▎01  大家好，我们开始今天的会议              zh
 *   ▎    Let's all get started with today's meeting
 *
 * The original text sits on top (larger, full opacity), the translation is
 * indented underneath (slightly dimmer). A thin ember/jade rule on the left
 * encodes the spoken language. The sequence number is mono, instrument-style.
 *
 * When the translation is still pending (null), show a quiet placeholder so
 * the layout doesn't jump when it arrives.
 */

const LANG_LABEL: Record<string, string> = {
  zh: "中文",
  en: "EN",
  mixed: "EN/中文",
  unknown: "—",
};

// Left rule color encodes the *spoken* language.
const RULE_BY_LANG: Record<string, string> = {
  zh: "bg-ochre",
  en: "bg-jade",
  mixed: "bg-gradient-to-b from-ochre to-jade",
  unknown: "bg-ash",
};

interface Props {
  utterance: FinalUtterance;
  index: number; // 1-based display index
  showTranslation?: boolean;
}

export default function TranscriptEntry({ utterance, index, showTranslation = true }: Props) {
  const { text, lang, translation } = utterance;
  return (
    <li className="group flex gap-4 py-4">
      {/* sequence number — instrument style, sits in the gutter */}
      <div className="w-8 shrink-0 pt-0.5 select-none">
        <span className="font-mono text-2xs text-ash tabular-nums">
          {String(index).padStart(2, "0")}
        </span>
      </div>

      {/* language rule */}
      <div className="w-px shrink-0 self-stretch">
        <div className={`h-full w-px ${RULE_BY_LANG[lang] ?? RULE_BY_LANG.unknown}`} />
      </div>

      {/* content */}
      <div className="flex-1 min-w-0">
        <p className="text-bone">{text}</p>
        {showTranslation && (
          translation ? (
            <p className="mt-1 text-ash">{translation}</p>
          ) : (
            <p className="mt-1 text-ash/50 italic text-sm">
              translating…
            </p>
          )
        )}
      </div>

      {/* language tag, right-aligned */}
      <div className="shrink-0 pt-1">
        <span className="instrument">{LANG_LABEL[lang] ?? "—"}</span>
      </div>
    </li>
  );
}
