/** @type {import('tailwindcss').Config} */
//
// Design tokens for MeetingAssistant.
//
// Identity: "office daylight" — a calm, cool-lit workspace for reviewing
// bilingual meeting records. White cards on a faint gray-blue day surface,
// slate text, hairline grid rules, and ONE deep bottle-green accent that
// carries actions and success states. Red is reserved strictly for errors
// and the LIVE/REC signal; ochre marks the 中文 side of the bilingual pair
// (teal-green marks EN), so language never fights with brand green.
// Fonts pair a characterful serif display (Fraunces) with a humanist sans
// body (Inter + Noto Sans SC for parity CJK weight) and a mono for
// instrument-style timestamps (JetBrains).
//
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        // backgrounds
        ink: "#F6F8FA", // page — cool daylight white
        carbon: "#FFFFFF", // surface / card, floats off the day-gray page
        soot: "#EDF0F3", // raised surface / hover fill
        // text
        bone: "#24292F", // primary text — slate, near-black
        ash: "#6A737D", // secondary text, labels, timestamps
        // accents (used with restraint)
        ember: "#166E4D", // bottle green — primary action, active, focus
        "ember-dim": "#DCEBE2", // resting / tinted state of the green
        jade: "#0F766E", // teal — translations, EN language, success
        // semantics
        alert: "#C2402A", // errors + LIVE/REC recording signal (only)
        ochre: "#B45309", // 中文 language marker (paired with jade for EN)
        // lines
        rule: "#E1E5EA", // hairline dividers / grid lines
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
