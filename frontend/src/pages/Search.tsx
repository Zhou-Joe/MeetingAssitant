import { useState } from "react";
import { Link } from "react-router-dom";
import { api, type SearchHit } from "../lib/api";

/**
 * Search — find utterances across ALL meetings.
 *
 * Searches both original text and translation. Results grouped by meeting;
 * each match links to the meeting detail page.
 */
export default function Search() {
  const [q, setQ] = useState("");
  const [results, setResults] = useState<SearchHit[]>([]);
  const [searched, setSearched] = useState(false);
  const [loading, setLoading] = useState(false);

  const run = async () => {
    if (!q.trim()) return;
    setLoading(true);
    setSearched(true);
    try {
      const res = await api.searchAll(q);
      setResults(res.results);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="mx-auto max-w-transcript w-full px-6 py-8">
      <Link to="/" className="instrument text-ash hover:text-bone transition">
        ← all meetings
      </Link>
      <h1 className="font-display text-3xl tracking-tightish mt-4">Search</h1>
      <p className="instrument mt-1 text-ash">
        find any utterance across all recorded meetings
      </p>

      <div className="flex gap-2 mt-6">
        <input
          type="search"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && run()}
          placeholder="Search transcript or translation…"
          autoFocus
          className="flex-1 bg-carbon border border-rule focus:border-ember rounded px-3 py-2 text-sm text-bone placeholder:text-ash/50 focus:outline-none"
        />
        <button
          onClick={run}
          disabled={loading || !q.trim()}
          className="rounded bg-ember px-4 py-2 text-sm font-medium text-ink hover:brightness-110 disabled:opacity-50"
        >
          {loading ? "…" : "Search"}
        </button>
      </div>

      {searched && !loading && results.length === 0 && (
        <p className="py-12 text-center text-ash">
          No matches for “{q}”.
        </p>
      )}

      <div className="mt-6 space-y-6">
        {results.map((hit) => (
          <div key={hit.meeting_id}>
            <Link
              to={`/meetings/${hit.meeting_id}`}
              className="font-display text-lg text-bone hover:text-ember transition-colors"
            >
              {hit.title}
            </Link>
            <span className="instrument ml-3 text-ash">
              {new Date(hit.started_at).toLocaleDateString()} · {hit.matches.length} match
              {hit.matches.length === 1 ? "" : "es"}
            </span>
            <ul className="mt-2 space-y-2">
              {hit.matches.map((m) => (
                <li key={m.utterance_id} className="border-l-2 border-rule pl-3">
                  <p className="text-bone">{highlight(m.text, q)}</p>
                  {m.translation && (
                    <p className="text-ash text-sm mt-0.5">{highlight(m.translation, q)}</p>
                  )}
                  {m.speaker_label && (
                    <span className="text-2xs font-mono text-jade mr-2">{m.speaker_label}</span>
                  )}
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </div>
  );
}

/** Wrap the query term in a highlight span within the text. */
function highlight(text: string, query: string): React.ReactNode {
  if (!query.trim()) return text;
  const idx = text.toLowerCase().indexOf(query.toLowerCase());
  if (idx < 0) return text;
  return (
    <>
      {text.slice(0, idx)}
      <mark className="bg-ember/30 text-bone rounded px-0.5">
        {text.slice(idx, idx + query.length)}
      </mark>
      {text.slice(idx + query.length)}
    </>
  );
}
