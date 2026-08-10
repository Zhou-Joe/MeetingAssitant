/** @type {import('tailwindcss').Config} */
//
// Design tokens for MeetingAssistant.
//
// Identity: a bilingual meeting "tape deck" — a focused, warm-dark workbench
// borrowed from the world of reel-to-reel recorders and interpreter booths.
// Colors are warm (not neutral zinc) on purpose; the ember accent is the
// recorder-LED warm amber, jade a quiet secondary. Fonts pair a characterful
// serif display (Fraunces) with a humanist sans body (Inter + Noto Sans SC for
// parity CJK weight) and a mono for instrument-style timestamps (JetBrains).
//
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        // backgrounds
        ink: "#171614", // page — warm near-black, not zinc
        carbon: "#26241f", // surface / card, floats off ink
        soot: "#322e28", // raised surface / hover
        // text
        bone: "#E8E4DA", // primary text — bone-white, low glare
        ash: "#8B8579", // secondary text, labels, timestamps
        // accents (used with restraint)
        ember: "#E89B4C", // recorder-LED amber — recording, focus, primary action
        "ember-dim": "#7a5428", // resting state of ember
        jade: "#6FAE8A", // translation-success marker, secondary accent
        // lines
        rule: "#3a3631", // hairline dividers
      },
      fontFamily: {
        display: ['Fraunces', 'Georgia', 'serif'],
        sans: ['Inter', '"Noto Sans SC"', 'system-ui', 'sans-serif'],
        mono: ['"JetBrains Mono Variable"', '"JetBrains Mono"', 'ui-monospace', 'monospace'],
      },
      fontSize: {
        // tightened scale for a transcription tool — readability over hierarchy drama
        "2xs": ["0.6875rem", { lineHeight: "1rem" }],
      },
      letterSpacing: {
        tightish: "-0.01em",
        instrument: "0.14em", // for ALL-CAPS instrument-style labels
      },
      maxWidth: {
        transcript: "46rem", // ~736px — comfortable column for bilingual reading
      },
      keyframes: {
        "ember-pulse": {
          "0%, 100%": { opacity: "1" },
          "50%": { opacity: "0.35" },
        },
        "cursor-blink": {
          "0%, 100%": { opacity: "1" },
          "50%": { opacity: "0" },
        },
      },
      animation: {
        "ember-pulse": "ember-pulse 1.6s ease-in-out infinite",
        "cursor-blink": "cursor-blink 1.1s step-end infinite",
      },
    },
  },
  plugins: [],
};
