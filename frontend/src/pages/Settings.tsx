import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, type AppSettings, type TestResult } from "../lib/api";

/**
 * Settings — configure the ASR + translation backends.
 *
 * Three groups: translation (LM Studio / vLLM, OpenAI-compatible), ASR
 * (stub / FunASR WS / FunASR CPU), and reset. Saved to the backend's
 * persistent settings table and applied live (no restart).
 */
const DEFAULTS: AppSettings = {
  asr_backend: "stub",
  funasr_ws_url: "ws://localhost:10095",
  translator_enabled: true,
  translator_base_url: "http://192.168.1.16:1234/v1",
  translator_model: "lfm2.5-2.6b-mlx",
  translator_api_key: "not-needed",
};

const ASR_OPTIONS = [
  { value: "stub", label: "Stub (fake transcript, no GPU)" },
  { value: "funasr_cpu", label: "SenseVoice on CPU (real, local — recommended for this Mac)" },
  { value: "funasr", label: "FunASR via WebSocket server (GPU host)" },
];

export default function Settings() {
  const [s, setS] = useState<AppSettings>(DEFAULTS);
  const [loaded, setLoaded] = useState(false);
  const [saving, setSaving] = useState(false);
  const [savedFlash, setSavedFlash] = useState(false);
  const [testing, setTesting] = useState(false);
  const [test, setTest] = useState<TestResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getSettings()
      .then((cfg) => {
        setS(cfg);
        setLoaded(true);
      })
      .catch((e) => setError(e.message || String(e)));
  }, []);

  const field = <K extends keyof AppSettings>(key: K) => ({
    value: String(s[key]),
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
      setS((prev) => {
        const next = { ...prev };
        // booleans come from a checkbox-style select; keep types honest
        if (key === "translator_enabled") {
          (next as any)[key] = e.target.value === "true";
        } else {
          (next as any)[key] = e.target.value;
        }
        return next;
      }),
  });

  const save = async () => {
    setSaving(true);
    setError(null);
    try {
      const updated = await api.updateSettings(s);
      setS(updated);
      setSavedFlash(true);
      setTimeout(() => setSavedFlash(false), 1500);
    } catch (e: any) {
      setError(e.message || String(e));
    } finally {
      setSaving(false);
    }
  };

  const reset = async () => {
    if (!confirm("Reset all settings to defaults?")) return;
    const updated = await api.resetSettings();
    setS(updated);
    setTest(null);
  };

  const runTest = async () => {
    setTesting(true);
    setTest(null);
    try {
      // Save first so the test hits the just-typed config.
      const updated = await api.updateSettings(s);
      setS(updated);
      const result = await api.testTranslator();
      setTest(result);
    } catch (e: any) {
      setTest({ ok: false, detail: e.message || String(e) });
    } finally {
      setTesting(false);
    }
  };

  if (!loaded) {
    return (
      <div className="mx-auto max-w-transcript w-full px-6 py-8">
        <p className="text-ash">Loading…</p>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-transcript w-full px-6 py-8">
      <Link to="/" className="instrument text-ash hover:text-bone transition">
        ← all meetings
      </Link>
      <h1 className="font-display text-3xl tracking-tightish mt-4">Settings</h1>
      <p className="instrument mt-1 text-ash">
        configure transcription & translation backends · saved automatically
      </p>

      {error && <p className="mt-4 text-ember">{error}</p>}

      {/* ── Translation ── */}
      <Section title="Translation" hint="OpenAI-compatible endpoint — LM Studio or vLLM">
        <Field label="Endpoint URL">
          <input
            type="text"
            {...field("translator_base_url")}
            placeholder="http://192.168.1.16:1234/v1"
            className={inputCls}
          />
        </Field>
        <Field label="Model name">
          <input
            type="text"
            {...field("translator_model")}
            placeholder="lfm2.5-2.6b-mlx"
            className={inputCls}
          />
        </Field>
        <Field label="API key" hint="usually ignored by local servers">
          <input
            type="text"
            {...field("translator_api_key")}
            className={inputCls}
          />
        </Field>
        <Field label="Enabled">
          <select {...field("translator_enabled")} className={inputCls}>
            <option value="true">On — use the endpoint above</option>
            <option value="false">Off — use stub (canned translations)</option>
          </select>
        </Field>

        <div className="flex items-center gap-3 mt-2">
          <button
            onClick={runTest}
            disabled={testing}
            className="rounded border border-rule bg-carbon px-3 py-1.5 text-sm text-bone hover:bg-soot disabled:opacity-50 transition"
          >
            {testing ? "Testing…" : "Test connection"}
          </button>
          {test && (
            <span
              className={`text-sm ${test.ok ? "text-jade" : "text-ember"}`}
            >
              {test.ok ? "✓ " : "✗ "}
              {test.detail}
              {test.sample && (
                <span className="text-ash"> — “{test.sample}”</span>
              )}
            </span>
          )}
        </div>
      </Section>

      {/* ── ASR ── */}
      <Section
        title="Speech recognition"
        hint="Stub needs no GPU · CPU mode is slow · WS mode needs the FunASR server"
      >
        <Field label="Backend">
          <select {...field("asr_backend")} className={inputCls}>
            {ASR_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </Field>
        <Field
          label="FunASR WebSocket URL"
          hint="only used when backend = FunASR via WebSocket"
        >
          <input
            type="text"
            {...field("funasr_ws_url")}
            placeholder="ws://localhost:10095"
            className={inputCls}
          />
        </Field>
      </Section>

      {/* ── Actions ── */}
      <div className="flex items-center gap-3 mt-8 pt-6 border-t border-rule">
        <button
          onClick={save}
          disabled={saving}
          className="rounded bg-ember px-4 py-2 text-sm font-medium text-ink hover:brightness-110 disabled:opacity-50 transition"
        >
          {saving ? "Saving…" : "Save settings"}
        </button>
        {savedFlash && (
          <span className="text-sm text-jade">✓ saved</span>
        )}
        <div className="flex-1" />
        <button
          onClick={reset}
          className="rounded border border-rule bg-carbon px-3 py-1.5 text-sm text-ash hover:text-bone transition"
        >
          Reset to defaults
        </button>
      </div>
    </div>
  );
}

const inputCls =
  "w-full bg-carbon border border-rule focus:border-ember rounded px-3 py-1.5 text-sm text-bone placeholder:text-ash/50 focus:outline-none transition-colors";

function Section({
  title,
  hint,
  children,
}: {
  title: string;
  hint?: string;
  children: React.ReactNode;
}) {
  return (
    <section className="mt-8">
      <h2 className="font-display text-xl tracking-tightish">{title}</h2>
      {hint && <p className="instrument text-ash mt-0.5 mb-4">{hint}</p>}
      <div className="space-y-4">{children}</div>
    </section>
  );
}

function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: React.ReactNode;
}) {
  return (
    <label className="block">
      <span className="text-sm text-bone">{label}</span>
      {hint && <span className="text-2xs text-ash/70 ml-2">· {hint}</span>}
      <div className="mt-1">{children}</div>
    </label>
  );
}
