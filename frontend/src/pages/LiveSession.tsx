import { useState } from "react";
import { Link } from "react-router-dom";
import { useAudioCapture } from "../hooks/useAudioCapture";
import { useLiveTranscript } from "../hooks/useLiveTranscript";

export default function LiveSession() {
  const [title, setTitle] = useState("Live session");

  const { finals, partial, meetingId, status, error, connect, disconnect, sendAudio } =
    useLiveTranscript(title);

  // Audio frames flow straight into the WS.
  const { start: startMic, stop: stopMic, status: micStatus, error: micError } =
    useAudioCapture(sendAudio);

  // Once the user starts, open the WS and the mic together.
  const begin = async () => {
    connect();
    // Give the WS a beat to open before we start streaming audio.
    setTimeout(() => void startMic(), 300);
  };
  const end = () => {
    stopMic();
    disconnect();
  };

  const running = status === "live" || status === "connecting";

  return (
    <div className="max-w-3xl mx-auto">
      <div className="flex items-center justify-between mb-4">
        <h1 className="text-xl font-semibold">Live session</h1>
        {meetingId && (
          <Link
            to={`/meetings/${meetingId}`}
            className="text-sm text-blue-600 hover:underline"
          >
            View saved meeting →
          </Link>
        )}
      </div>

      {/* Setup / controls */}
      <div className="mb-6 rounded-lg border border-neutral-200 p-4 bg-white">
        <label className="block text-sm font-medium text-neutral-700 mb-1">
          Meeting title
        </label>
        <input
          type="text"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          disabled={running}
          className="w-full rounded-md border border-neutral-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-neutral-900 disabled:bg-neutral-100"
        />

        <div className="mt-4 flex items-center gap-3">
          {!running ? (
            <button
              onClick={begin}
              className="rounded-md bg-red-600 px-5 py-2 text-sm font-medium text-white hover:bg-red-700"
            >
              ● Start recording
            </button>
          ) : (
            <button
              onClick={end}
              className="rounded-md bg-neutral-900 px-5 py-2 text-sm font-medium text-white hover:bg-neutral-700"
            >
              ■ Stop
            </button>
          )}
          <span className="text-sm text-neutral-500">
            {status === "connecting" && "Connecting…"}
            {status === "live" && (
              <span className="flex items-center gap-1.5">
                <span className="inline-block h-2 w-2 rounded-full bg-red-500 animate-pulse" />
                Live
                {micStatus === "active" && " · mic on"}
              </span>
            )}
            {status === "closed" && "Stopped"}
          </span>
        </div>

        {(error || micError) && (
          <p className="mt-3 text-sm text-red-600">
            {error || micError}
            {micStatus === "denied" &&
              " — allow microphone access in your browser."}
          </p>
        )}
        {micStatus === "denied" && (
          <p className="mt-1 text-xs text-neutral-500">
            Tip: the demo can still show transcript if you keep mic denied — but
            on a dev machine with the stub ASR, audio content is ignored anyway.
          </p>
        )}
      </div>

      {/* Live transcript */}
      <div className="rounded-lg border border-neutral-200 bg-white p-4 min-h-[300px]">
        <h2 className="text-sm font-medium text-neutral-500 mb-3">Transcript</h2>

        {finals.length === 0 && !partial && (
          <p className="text-neutral-400 text-sm">
            Transcript will appear here once the session starts.
          </p>
        )}

        <ul className="space-y-3">
          {finals.map((u) => (
            <li key={u.utterance_id} className="border-l-2 border-neutral-200 pl-3">
              <div className="text-neutral-900">{u.text}</div>
              {u.translation && (
                <div className="text-neutral-500 text-sm mt-0.5">
                  {u.translation}
                </div>
              )}
              <span className="inline-block mt-1 text-[10px] uppercase tracking-wide text-neutral-400">
                {u.lang}
              </span>
            </li>
          ))}
        </ul>

        {/* In-flight partial */}
        {partial && (
          <div className="mt-3 pl-3 border-l-2 border-blue-400">
            <span className="text-neutral-700 italic">{partial.text}</span>
            <span className="ml-2 inline-block h-4 w-0.5 bg-blue-400 align-middle animate-pulse" />
          </div>
        )}
      </div>
    </div>
  );
}
